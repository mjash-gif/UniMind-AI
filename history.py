"""Session history: reads existing requests without calling the backend."""
import streamlit as st
from components import page_header
from workspace import TURNS_KEY, render_turn


def render_history():
    page_header("Conversation History", "Review your questions and database-grounded answers from this session.", eyebrow="UNIMIND / HISTORY")
    turns = st.session_state.get(TURNS_KEY, [])
    successful = sum(t["result"].get("success") is True for t in turns)
    a, b, c = st.columns(3)
    a.metric("Total requests", len(turns), border=True)
    b.metric("Answered", successful, border=True)
    c.metric("Unsuccessful", len(turns) - successful, border=True)
    st.caption("History is session-only. Restarting or reloading the browser may reset it. Clearing the conversation removes the shared request history from all pages.")
    if not turns:
        st.info("No requests yet. Open AI Workspace and submit a question.")
        return
    left, right = st.columns([2, 1])
    with left:
        search = st.text_input("Search questions", placeholder="Search by keyword…", key="history_search")
    with right:
        status = st.selectbox("Status", ["All requests", "Answered", "Unsuccessful"], key="history_status")
    matches = []
    for index, turn in reversed(list(enumerate(turns, start=1))):
        ok = turn["result"].get("success") is True
        if search.strip().casefold() not in turn["question"].casefold():
            continue
        if status == "Answered" and not ok or status == "Unsuccessful" and ok:
            continue
        matches.append((index, turn, ok))
    st.caption(f"Showing {len(matches)} of {len(turns)} requests · newest first")
    if not matches:
        st.info("No matching requests. Try another search or filter.")
    for index, turn, ok in matches:
        label = "Answered" if ok else "Unsuccessful"
        question = " ".join(turn["question"].split())
        with st.expander(f"#{index} · {label} · {question[:110]}"):
            render_turn(turn)
    st.caption("For full SQL results and execution traces, use Query Explorer and Agent Activity.")
