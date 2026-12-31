# Import standard libraries
import sqlite3 # Database for storing chat messages
import time
from pathlib import Path
from threading import Thread # Threading for background tasks
from uuid import uuid4 # Unique identifier for chat sessions
import streamlit as st
from ollama import chat, embed # Ollama API for chat and embeddings

# Set up constants and database path
MODEL = "qwen3.5:4b"
EMBED_MODEL = "nomic-embed-text"
DB = Path(__file__).with_name("chats.db")
DOC = Path(__file__).parent / "docs" / "handbook.md"
CHUNK_SIZE = 1000  # characters per chunk
CHUNK_OVERLAP = 200  # characters shared by neighbouring chunks
TOP_K = 4  # how many chunks to give the model per question

# Set up Streamlit page configuration and session state
st.set_page_config(page_title="MyGPT", page_icon="💬")
state = st.session_state
state.setdefault("current", uuid4().hex)


@st.cache_resource  # one dict that survives reruns: {chat_id: reply in progress}
def get_jobs():
    return {}


def chunk_text(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """Splits text into overlapping pieces so context isn't lost at the edges."""
    last_start = max(len(text) - overlap, 1)
    pieces = (text[i:i + size].strip() for i in range(0, last_start, size - overlap))
    return [piece for piece in pieces if piece]


@st.cache_resource(max_entries=1, show_spinner="Embedding handbook...")
def embed_document(path, modified):
    """Runs once, then again only when the file's modified time changes."""
    chunks = chunk_text(Path(path).read_text(encoding="utf-8"))
    if not chunks:
        return []
    # nomic-embed-text expects this prefix on text that will be searched
    inputs = [f"search_document: {chunk}" for chunk in chunks]
    vectors = embed(model=EMBED_MODEL, input=inputs).embeddings
    print(f"Embedded {len(chunks)} chunks from {Path(path).name}")
    return list(zip(chunks, vectors))  # [(chunk text, vector), ...]


def retrieve(question, index, k=TOP_K):
    """Returns the k chunks most similar to the question."""
    query = embed(model=EMBED_MODEL, input=f"search_query: {question}").embeddings[0]
    # Ollama returns unit-length vectors, so the dot product is the cosine similarity
    ranked = sorted(index, key=lambda item: sum(a * b for a, b in zip(query, item[1])), reverse=True)
    return [chunk for chunk, _ in ranked[:k]]


def generate(chat_id, history, job, jobs, index):
    """Runs in a background thread, so it must not call any st.* function."""
    try:
        if index:  # add handbook excerpts for this request only (not saved to the chat)
            chunks = retrieve(history[-1]["content"], index)
            print(f"Retrieved {len(chunks)} chunks for the question")
            context = "\n\n---\n\n".join(chunks)
            system = (
                "Answer questions using the handbook excerpts below. "
                "If the answer is not in them, say the excerpts don't cover it.\n\n"
                f"Handbook excerpts:\n{context}"
            )
            history = [{"role": "system", "content": system}, *history]
        for chunk in chat(model=MODEL, messages=history, stream=True, think=False):
            job["text"] += chunk.message.content
        db = sqlite3.connect(DB)  # a thread needs its own connection
        with db:  # saves only if the chat was not deleted meanwhile
            db.execute(
                "INSERT INTO messages (chat_id, role, content) SELECT ?, 'assistant', ? "
                "WHERE EXISTS (SELECT 1 FROM messages WHERE chat_id = ?)",
                (chat_id, job["text"], chat_id),
            )
        db.close()
        jobs.pop(chat_id, None)
    except Exception as error:  # keep it, so the page can show it
        job["error"] = str(error)


jobs = get_jobs()
db = sqlite3.connect(DB)
db.execute(
    "CREATE TABLE IF NOT EXISTS messages "
    "(id INTEGER PRIMARY KEY, chat_id TEXT, role TEXT, content TEXT)"
)

# Chunk and embed the handbook at startup
doc_index = []
if DOC.exists():
    try:
        doc_index = embed_document(str(DOC), DOC.stat().st_mtime)
    except Exception as error:  # the chat still works without embeddings
        st.error(f"Embedding error: {error}\n\nTry: `ollama pull {EMBED_MODEL}`")
else:
    st.warning(f"Document not found: {DOC}")

with st.sidebar:
    st.title("💬 MyGPT")
    if st.button("➕ New chat"):
        state.current = uuid4().hex
    if st.button("🗑️ Delete this chat"):
        with db:  # "with db" commits the change
            db.execute("DELETE FROM messages WHERE chat_id = ?", (state.current,))
        jobs.pop(state.current, None)
        state.current = uuid4().hex
    st.divider()
    # One row per chat: its first message is the title, newest chat on top.
    chats = db.execute(
        "SELECT chat_id, content, MIN(id) AS first FROM messages GROUP BY chat_id ORDER BY first DESC"
    ).fetchall()
    for chat_id, title, _ in chats:
        kind = "primary" if chat_id == state.current else "secondary"
        if st.button(title[:30], key=chat_id, type=kind):
            state.current = chat_id
            st.rerun()

job = jobs.get(state.current)  # read before the messages, so a finishing reply isn't missed
messages = [
    {"role": role, "content": content}
    for role, content in db.execute(
        "SELECT role, content FROM messages WHERE chat_id = ? ORDER BY id", (state.current,)
    )
]

if not messages:
    st.header("How can I help you today?")

for message in messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

busy = job is not None and "error" not in job
if prompt := st.chat_input("Message MyGPT", disabled=busy):
    with db:  # save the question right away
        db.execute(
            "INSERT INTO messages (chat_id, role, content) VALUES (?, 'user', ?)",
            (state.current, prompt),
        )
    messages.append({"role": "user", "content": prompt})
    job = jobs[state.current] = {"text": ""}
    Thread(target=generate, args=(state.current, messages, job, jobs, doc_index), daemon=True).start()
    st.rerun()

if job:
    with st.chat_message("assistant"):
        box = st.empty()
        # Only watches the thread. Switching chats stops this loop, not the thread.
        while "error" not in job and jobs.get(state.current) is job:
            box.markdown(job["text"] + "▌")
            time.sleep(0.1)
        if "error" in job:
            box.error(f"Ollama error: {job['error']}\n\nIs Ollama running? Try: `ollama pull {MODEL}`")
        else:
            st.rerun()