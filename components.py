import streamlit as st

ACCENT = "#4F46E5"
SUCCESS = "#10B981"
TEXT = "#0F172A"


def apply_styles():
    """Keep custom CSS small; the theme handles most of the appearance."""
    st.markdown("""
    <style>
    .block-container {max-width: 1440px; padding-top: 2rem; padding-bottom: 2rem;}
    [data-testid="stMetric"] {background: #FFFFFF; border-radius: 14px;}
    [data-testid="stMetricValue"] {font-size: clamp(1.4rem, 2.4vw, 2.1rem); font-weight: 700;}
    [data-testid="stVerticalBlockBorderWrapper"] {border-radius: 14px;}
    h1, h2, h3 {letter-spacing: -0.025em;}
    @media (max-width: 640px) {
        .block-container {padding-top: 1rem; padding-left: 1rem; padding-right: 1rem;}
    }
    </style>
    """, unsafe_allow_html=True)


def page_header(title, subtitle, eyebrow="UNIMIND / OVERVIEW"):
    st.caption(eyebrow)
    st.title(title)
    st.caption(subtitle)


def metric_card(label, value, help_text=None):
    st.metric(label=label, value=value, help=help_text, border=True)


def style_chart(fig, height=300):
    fig.update_layout(
        height=height,
        margin=dict(l=12, r=12, t=18, b=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Arial, sans-serif", color=TEXT, size=12),
        showlegend=False,
    )
    return fig
