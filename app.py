import os
import streamlit as st

from components import apply_styles, page_header
from dashboard import render_dashboard
from workspace import render_workspace
from activity import render_activity
from explorer import render_explorer
from history import render_history

st.set_page_config(
    page_title="UniMind AI | University Intelligence",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="auto",
)
apply_styles()

# Explicit source choice; neither source uses sample data.
LOCAL_DB_MODE = os.getenv("UNIMIND_LOCAL_DB", "0") == "1"
PAGES = ["Overview", "AI Workspace", "Agent Activity", "Query Explorer", "History"]

with st.sidebar:
    st.markdown("## 🎓 UniMind AI")
    st.caption("UNIVERSITY INTELLIGENCE")
    st.divider()
    st.caption("WORKSPACE")
    page = st.radio("Navigation", PAGES, key="navigation", label_visibility="collapsed")
    st.divider()
    if LOCAL_DB_MODE:
        st.caption("Local SQLite · read-only")
    else:
        st.caption("Backend mode · live data only")
    st.caption("YANTRIX 2026 · Alliance University")

if page == "Overview":
    render_dashboard(local_db_mode=LOCAL_DB_MODE)
elif page == "AI Workspace":
    render_workspace()
elif page == "Agent Activity":
    render_activity()
elif page == "Query Explorer":
    render_explorer()
elif page == "History":
    render_history()
