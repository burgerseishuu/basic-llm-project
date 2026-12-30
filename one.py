import json
from pathlib import Path

import httpx
import streamlit as st
from ollama import chat, ResponseError

MODEL = "qwen3.5:4b"
HISTORY = Path(__file__).with_name("chats.json")

st.set_page_config(page_title="MyGPT", page_icon="💬")
state = st.session_state

if "chats" not in state:
    try:
        state.chats = json.loads(HISTORY.read_text(encoding="utf-8")) or [[]]
    except (FileNotFoundError, json.JSONDecodeError):
        state.chats = [[]]
    state.current = len(state.chats) - 1


def save():
    HISTORY.write_text(json.dumps(state.chats), encoding="utf-8")


with st.sidebar:
    st.title("💬 MyGPT")
    if st.button("➕ New chat") and state.chats[state.current]:
        state.chats.append([])
        state.current = len(state.chats) - 1
    if st.button("🗑️ Delete this chat"):
        state.chats.pop(state.current)
        state.chats = state.chats or [[]]
        state.current = len(state.chats) - 1
        save()
    st.divider()
    for i in reversed(range(len(state.chats))):
        title = state.chats[i][0]["content"][:30] if state.chats[i] else "New chat"
        if st.button(title, key=f"chat{i}", type="primary" if i == state.current else "secondary"):
            state.current = i
            st.rerun()

messages = state.chats[state.current]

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
            messages.pop()
            st.error(f"Ollama error: {error}\n\nIs Ollama running? Try: `ollama pull {MODEL}`")
        else:
            messages.append({"role": "assistant", "content": reply})
            save()
            st.rerun()  # refresh the sidebar title