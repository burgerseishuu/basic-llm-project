import sqlite3
from pathlib import Path
from uuid import uuid4

import httpx
import streamlit as st
from ollama import chat, ResponseError

MODEL = "qwen3.5:4b"
DB = Path(__file__).with_name("chats.db")

st.set_page_config(page_title="MyGPT", page_icon="💬")
state = st.session_state
state.setdefault("current", uuid4().hex)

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

if prompt := st.chat_input("Message MyGPT"):
    messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    def stream():
        # think=False gives faster replies; remove it to let the model reason first.
        for chunk in chat(model=MODEL, messages=messages, stream=True, think=False):
            yield chunk.message.content

    with st.chat_message("assistant"):
        try:
            reply = st.write_stream(stream)
        except (ResponseError, ConnectionError, httpx.HTTPError) as error:
            st.error(f"Ollama error: {error}\n\nIs Ollama running? Try: `ollama pull {MODEL}`")
        else:
            with db:
                db.executemany(
                    "INSERT INTO messages (chat_id, role, content) VALUES (?, ?, ?)",
                    [(state.current, "user", prompt), (state.current, "assistant", reply)],
                )
            st.rerun()  # refresh the sidebar title
