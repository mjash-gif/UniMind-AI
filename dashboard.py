from collections.abc import Mapping

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from components import ACCENT, SUCCESS, metric_card, page_header, style_chart

COLUMNS = ["department", "students", "faculty", "attendance", "classes_attended", "total_classes"]


def load_dashboard_data(local_db_mode=False):
    if local_db_mode:
        from dashboard_data import get_dashboard_data
    else:
        from database import get_dashboard_data
    return get_dashboard_data()


def prepare_data(payload):
    """Validate the proposed aggregate dashboard contract."""
    if not isinstance(payload, Mapping) or "departments" not in payload:
        raise ValueError("Expected a mapping containing 'departments'.")
    df = pd.DataFrame(payload["departments"])
    if df.empty:
        return pd.DataFrame(columns=COLUMNS)
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Missing dashboard fields: {', '.join(sorted(missing))}")
    df = df[COLUMNS].copy()
    if df.drop(columns="attendance").isna().any().any():
        raise ValueError("Dashboard data contains missing values.")
    df["department"] = df["department"].astype(str).str.strip()
    if df["department"].eq("").any() or df["department"].duplicated().any():
        raise ValueError("Expected one row per department with a unique name.")
    for col in ("students", "faculty", "attendance", "classes_attended", "total_classes"):
        df[col] = pd.to_numeric(df[col], errors="raise")
    for col in ("students", "faculty", "classes_attended", "total_classes"):
        if (df[col] < 0).any() or (df[col] % 1 != 0).any():
            raise ValueError(f"{col} must contain non-negative whole numbers.")
    if (df["classes_attended"] > df["total_classes"]).any():
        raise ValueError("Attended classes exceed total classes.")
    # Recalculate percentages from counts; missing attendance is not zero.
    df["attendance"] = 100 * df["classes_attended"] / df["total_classes"].where(df["total_classes"] > 0)
    return df


def render_dashboard(local_db_mode=False):
    page_header("University Overview", "Institutional performance at a glance")
    st.caption("Source: supplied university database · live aggregates")

    try:
        with st.spinner("Loading dashboard..."):
            df = prepare_data(load_dashboard_data(local_db_mode))
    except Exception as exc:
        st.error("Dashboard data could not be loaded. Check the backend connection and data format.")
        if local_db_mode:
            st.caption(f"Development error: {exc}")
        return

    if df.empty:
        st.info("No department records available.")
        return

    left, right = st.columns([3, 1])
    with left:
        departments = st.multiselect(
            "Filter by department", df["department"].tolist(),
            placeholder="All departments",
        )
    with right:
        st.button("Refresh data", width="stretch", help="Reload data from the selected source.")

    filtered = df[df["department"].isin(departments)] if departments else df
    total_classes = int(filtered["total_classes"].sum())
    attendance = 100 * filtered["classes_attended"].sum() / total_classes if total_classes else None
    attendance_label = f"{attendance:.1f}%" if attendance is not None else "N/A"

    cards = st.columns(4)
    for column, label, value, note in zip(
        cards,
        ["Total students", "Faculty (by dept.)", "Departments", "Attendance rate"],
        [f"{filtered['students'].sum():,.0f}", f"{filtered['faculty'].sum():,.0f}",
         str(len(filtered)), attendance_label],
        ["Sum of department student counts", "Sum of distinct faculty names per department; shared names may be counted twice",
         "Number of selected departments", "Classes attended divided by total class opportunities"],
    ):
        with column:
            metric_card(label, value, note)

    st.write("")
    left_chart, right_chart = st.columns([3, 2])
    with left_chart:
        with st.container(border=True):
            st.markdown("**Students by department**")
            ordered = filtered.sort_values("students", ascending=False)
            fig = px.bar(ordered, x="department", y="students", text="students",
                         labels={"department": "Department", "students": "Students"},
                         color_discrete_sequence=[ACCENT])
            fig.update_traces(textposition="auto", marker_line_width=0)
            fig.update_yaxes(rangemode="tozero", gridcolor="#E2E8F0")
            st.plotly_chart(style_chart(fig), width="stretch", config={"displaylogo": False}, key="student_chart")
    with right_chart:
        with st.container(border=True):
            st.markdown("**Attendance overview**")
            if attendance is None:
                st.info("No attendance records available for this selection.")
            else:
                fig = go.Figure(go.Pie(
                    labels=["Attendance rate", "Remaining to 100%"],
                    values=[attendance, 100 - attendance], hole=0.76,
                    marker=dict(colors=[SUCCESS, "#E2E8F0"]), sort=False,
                    textinfo="none", hovertemplate="%{label}: %{value:.1f}%<extra></extra>",
                ))
                fig.add_annotation(text=f"<b>{attendance:.1f}%</b>", x=0.5, y=0.5,
                                   showarrow=False, font=dict(size=27))
                st.plotly_chart(style_chart(fig), width="stretch", config={"displayModeBar": False}, key="attendance_chart")
                st.caption("Total attended classes / total class opportunities")

    with st.container(border=True):
        st.markdown("**Department performance**")
        st.dataframe(
            filtered[["department", "students", "faculty", "attendance"]], hide_index=True, width="stretch",
            column_config={
                "department": "Department",
                "students": st.column_config.NumberColumn("Students", format="%d"),
                "faculty": st.column_config.NumberColumn("Faculty", format="%d"),
                "attendance": st.column_config.NumberColumn("Attendance (%)", format="%.1f%%"),
            },
        )
        st.download_button("Download department data (CSV)", filtered.to_csv(index=False).encode("utf-8"),
                           file_name="department_summary.csv", mime="text/csv")
