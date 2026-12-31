# Import standard libraries
import sqlite3 # Database for storing chat messages
import time
from pathlib import Path
from threading import Thread # Threading for background tasks
from uuid import uuid4 # Unique identifier for chat sessions
import streamlit as st
from ollama import chat # Ollama API for chat functionality

# Set up constants and database path
MODEL = "qwen3.5:4b"
DB = Path(__file__).with_name("chats.db")

# Set up Streamlit page configuration and session state
st.set_page_config(page_title="MyGPT", page_icon="💬")
state = st.session_state
state.setdefault("current", uuid4().hex)


@st.cache_resource  # one dict that survives reruns: {chat_id: reply in progress}
def get_jobs():
    return {}


def generate(chat_id, history, job, jobs):
    """Runs in a background thread, so it must not call any st.* function."""
    try:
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
    Thread(target=generate, args=(state.current, messages, job, jobs), daemon=True).start()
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