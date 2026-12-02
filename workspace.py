"""AI Workspace UI. Calls the teammate's agent; never generates mock answers."""
from collections.abc import Mapping
from importlib.util import find_spec

import pandas as pd
import streamlit as st

from components import page_header

TURNS_KEY = "unimind_turns"
INPUT_KEY = "unimind_question"
SUGGESTIONS = {
    "Student distribution": "How many students are in each department?",
    "Attendance analysis": "Compare the attendance rates of each department.",
    "Academic insights": "Compare average exam marks across courses.",
    "Fee overview": "Which department has the highest outstanding fees?",
}


def build_history(turns):
    """Send only successfully answered earlier turns to the backend."""
    history = []
    for turn in turns:
        result = turn["result"]
        if result.get("success") is True:
            history.extend([
                {"role": "user", "content": turn["question"]},
                {"role": "assistant", "content": result["answer"]},
            ])
    return history


def failure(message):
    return {"success": False, "answer": "", "ui_error": message}


def agent_file_exists():
    # Checking the module's presence does not prove its API is configured.
    try:
        return find_spec("agent") is not None
    except (ImportError, ValueError):
        return False


def call_agent(question, history):
    """Lazy import: the dashboard still starts before agent.py is delivered."""
    try:
        from agent import process_question
    except ImportError:
        return failure("Agent not available. Add your teammate's agent.py and install its dependencies.")
    except Exception:
        return failure("Agent could not initialize. Check its configuration with your backend teammate.")

    try:
        response = process_question(question, conversation_history=history)
    except Exception:
        # Do not expose raw exception details or API credentials to the UI.
        return failure("The agent encountered an error. Check the backend configuration and logs.")

    if not isinstance(response, Mapping) or not isinstance(response.get("success"), bool):
        return failure("Unexpected backend response. Confirm the agreed response format with your teammate.")
    result = dict(response)  # Keep SQL, queries and agent_steps for later pages.
    if not result["success"]:
        result["ui_error"] = "The backend could not answer this question. Try rephrasing it or check the backend logs."
        return result
    if not isinstance(result.get("answer"), str) or not result["answer"].strip():
        return failure("The backend returned no answer. Check the integration contract.")
    return result


def result_frame(result):
    """Convert the agreed columns/rows contract to a displayable DataFrame."""
    columns = result.get("columns")
    rows = result.get("rows")
    if columns is None and rows is None:
        return None
    if not isinstance(columns, (list, tuple)) or not isinstance(rows, (list, tuple)):
        raise ValueError("Expected lists of columns and rows.")
    if not all(isinstance(c, str) and c.strip() for c in columns):
        raise ValueError("Expected named columns.")
    if len(set(columns)) != len(columns):
        raise ValueError("SQL result columns must have unique names.")
    if not all(isinstance(r, (list, tuple)) and len(r) == len(columns) for r in rows):
        raise ValueError("Result rows do not match the returned columns.")
    if not columns:
        if rows:
            raise ValueError("Rows were returned without column names.")
        return None
    return pd.DataFrame(rows, columns=columns)


def render_turn(turn):
    with st.chat_message("user"):
        st.text(turn["question"])
    with st.chat_message("assistant", avatar="🎓"):
        result = turn["result"]
        if not result.get("success"):
            st.warning(result.get("ui_error", "The request did not complete."))
            return
        st.markdown(result["answer"])
        elapsed = result.get("execution_time_ms")
        if isinstance(elapsed, (int, float)) and not isinstance(elapsed, bool) and elapsed >= 0:
            st.caption(f"Backend-reported execution time: {elapsed / 1000:.2f} s")
        try:
            df = result_frame(result)
        except ValueError:
            st.warning("The query result format is invalid. Please check the backend contract.")
            df = None
        if df is not None:
            with st.expander(f"Query result preview · {len(df):,} returned rows"):
                if df.empty:
                    st.info("The query returned no rows.")
                else:
                    st.dataframe(df.head(200), hide_index=True, width="stretch")
                    if len(df) > 200:
                        st.caption("Showing the first 200 returned rows.")
                if result.get("truncated") is True:
                    st.caption("The backend limited the returned rows.")
        sql = result.get("sql")
        if isinstance(sql, str) and sql.strip():
            with st.expander("SQL reported by the agent"):
                st.code(sql, language="sql")


def fill_question(question):
    # Streamlit runs the callback before widgets are rendered on the next rerun.
    st.session_state[INPUT_KEY] = question


def clear_conversation():
    st.session_state[TURNS_KEY] = []
    st.session_state[INPUT_KEY] = ""


def render_workspace():
    page_header("AI Query Workspace", "Turn university data into meaningful insights.",
                eyebrow="UNIMIND / WORKSPACE")
    if TURNS_KEY not in st.session_state:
        st.session_state[TURNS_KEY] = []
    turns = st.session_state[TURNS_KEY]
    chat_col, tools_col = st.columns([3, 1.4], gap="medium")

    with tools_col:
        with st.container(border=True):
            st.markdown("**Suggested questions**")
            st.caption("Select a question to fill the input, then press Enter.")
            for i, (label, question) in enumerate(SUGGESTIONS.items()):
                st.button(label, key=f"suggest_{i}", help=question,
                          on_click=fill_question, args=(question,), width="stretch")
        with st.container(border=True):
            st.markdown("**Session overview**")
            st.metric("Questions submitted", len(turns))
            st.metric("Successfully answered", sum(t["result"].get("success") is True for t in turns))
            if agent_file_exists():
                st.caption("Agent module found · readiness verified when a question is submitted")
            else:
                st.warning("Agent integration pending")
            st.button("Clear conversation", key="clear_unimind", on_click=clear_conversation,
                      disabled=not turns, width="stretch")
        st.caption("Ask aggregate questions where possible. Avoid entering personal student details.")

    with chat_col:
        with st.container(border=True):
            st.markdown("**Conversation**")
            if not turns:
                st.info("Explore students, courses, attendance, assessments and fees. Choose a suggested question or enter your own.")
            for turn in turns:
                render_turn(turn)
            prompt = st.chat_input("Ask a question about university data…", key=INPUT_KEY, max_chars=2000)
            if prompt and prompt.strip():
                question = prompt.strip()
                with st.chat_message("user"):
                    st.text(question)
                with st.spinner("Contacting the university intelligence agent…"):
                    result = call_agent(question, build_history(turns))
                turns.append({"question": question, "result": result})
                # Refresh the conversation and session counters together.
                st.rerun()
