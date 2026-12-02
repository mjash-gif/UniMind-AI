"""Display recorded agent operations; never infer or invent execution steps."""
from collections.abc import Mapping
import math
import streamlit as st
from components import page_header, metric_card
from workspace import TURNS_KEY

STATUSES = {
    "pending": ("⚪", "Pending"),
    "running": ("🔵", "Running"),
    "completed": ("🟢", "Completed"),
    "failed": ("🔴", "Failed"),
}


def duration_text(value):
    if (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0):
        return f"{value / 1000:.2f} s"
    return "Not reported"


def extract_steps(result):
    """Normalize the backend's agreed step format, retaining unknown statuses."""
    raw = result.get("agent_steps")
    if not isinstance(raw, (list, tuple)):
        return []
    steps = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        name = item.get("step")
        if not isinstance(name, str) or not name.strip():
            continue
        status = item.get("status")
        status = status.strip().lower() if isinstance(status, str) else "unknown"
        if status not in STATUSES:
            status = "unknown"
        detail = item.get("detail")
        steps.append({"step": name, "status": status,
                      "detail": detail if isinstance(detail, str) else "",
                      "execution_time_ms": item.get("execution_time_ms")})
    return steps


def render_activity():
    page_header("Agent Activity", "Inspect the operations reported by the university intelligence agent.",
                eyebrow="UNIMIND / ACTIVITY")
    turns = st.session_state.get(TURNS_KEY, [])
    if not turns:
        st.info("No requests in this session yet. Open AI Workspace and submit a question.")
        return

    selected = st.selectbox("Select a request", list(range(len(turns) - 1, -1, -1)),
                            format_func=lambda i: f"#{i + 1} · {turns[i]['question'][:100]}",
                            key="activity_request")
    if selected is None or not 0 <= selected < len(turns):
        return
    turn = turns[selected]
    result = turn["result"]
    steps = extract_steps(result)
    completed = sum(s["status"] == "completed" for s in steps)
    failed = sum(s["status"] == "failed" for s in steps)

    with st.container(border=True):
        st.caption(f"REQUEST #{selected + 1}")
        st.text(turn["question"])
        if result.get("success") is True:
            st.success("Request answered")
        else:
            st.warning(result.get("ui_error", "The request did not complete."))

    cols = st.columns(4)
    for col, label, value in zip(cols,
            ["Reported steps", "Completed", "Failed", "Backend duration"],
            [len(steps), completed, failed, duration_text(result.get("execution_time_ms"))]):
        with col:
            metric_card(label, value)

    if not steps:
        st.info("No execution steps were reported for this request. A missing agent or a backend that returns no activity cannot produce a timeline.")
        return

    with st.container(border=True):
        st.subheader("Execution timeline")
        st.caption("Recorded backend operations, shown in the order returned. This is a post-request trace, not a live stream.")
        st.progress((completed + failed) / len(steps),
                    text=f"{completed + failed} of {len(steps)} reported steps finished")
        for i, step in enumerate(steps, 1):
            icon, label = STATUSES.get(step["status"], ("⚪", "Unknown"))
            with st.container(border=True):
                left, right = st.columns([3, 1])
                with left:
                    st.caption(f"STEP {i:02d}")
                    st.text(step["step"])
                with right:
                    st.text(f"{icon} {label}")
                    st.caption(duration_text(step["execution_time_ms"]))
                if step["detail"]:
                    st.text(step["detail"])
    st.caption("Only operational summaries returned by the backend are displayed. No model reasoning is exposed or generated here.")
