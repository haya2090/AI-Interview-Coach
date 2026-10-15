"""
theme.py
--------
The visual design system for AI Interview Coach: a restrained, dark,
technical look (not default Streamlit, not a colorful demo). Everything
here is CSS + small HTML/markdown helpers -- no visual claim is backed by
fake functionality, this module only affects presentation.

Usage: call inject_css() once near the top of app.py, then use the helper
functions (card, badge, stat_row, section_title) instead of raw st.markdown
headers/emoji.
"""

from __future__ import annotations

import streamlit as st

ACCENT = "#6C63FF"
ACCENT_SOFT = "#6C63FF22"
BG = "#0B0D12"
SURFACE = "#12151C"
BORDER = "#232733"
TEXT_PRIMARY = "#E7E9EE"
TEXT_SECONDARY = "#8B93A7"
SUCCESS = "#34D399"
WARNING = "#F5A524"
DANGER = "#F16063"


def inject_css() -> None:
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

        html, body, [class*="css"] {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        }}

        .stApp {{
            background: {BG};
            color: {TEXT_PRIMARY};
        }}

        #MainMenu, footer, header {{ visibility: hidden; }}
        div[data-testid="stDecoration"] {{ display: none; }}
        div[data-testid="stToolbar"] {{ display: none; }}

        .block-container {{
            padding-top: 2rem;
            padding-bottom: 3rem;
            max-width: 1100px;
        }}

        h1, h2, h3, h4 {{
            font-weight: 600;
            letter-spacing: -0.01em;
            color: {TEXT_PRIMARY};
        }}
        p, span, label, li {{ color: {TEXT_PRIMARY}; }}

        /* Sidebar */
        section[data-testid="stSidebar"] {{
            background: {SURFACE};
            border-right: 1px solid {BORDER};
        }}
        section[data-testid="stSidebar"] .block-container {{ padding-top: 1.5rem; }}
        section[data-testid="stSidebar"] button {{
            justify-content: flex-start !important;
            border-radius: 8px !important;
            font-weight: 500 !important;
        }}

        /* Buttons */
        .stButton button {{
            border-radius: 8px;
            border: 1px solid {BORDER};
            font-weight: 500;
            padding: 0.5rem 1rem;
        }}
        .stButton button[kind="primary"] {{
            background: {ACCENT};
            border: 1px solid {ACCENT};
        }}
        .stButton button[kind="primary"]:hover {{
            background: #5A52E0;
            border: 1px solid #5A52E0;
        }}

        /* Bordered containers -> cards */
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            background: {SURFACE};
            border: 1px solid {BORDER} !important;
            border-radius: 12px;
        }}

        /* Metrics */
        div[data-testid="stMetric"] {{
            background: {SURFACE};
            border: 1px solid {BORDER};
            border-radius: 12px;
            padding: 14px 16px;
        }}
        div[data-testid="stMetricLabel"] {{ color: {TEXT_SECONDARY}; }}

        /* Inputs */
        .stTextInput input, .stTextArea textarea, .stSelectbox div[data-baseweb="select"] > div {{
            background: {SURFACE} !important;
            border: 1px solid {BORDER} !important;
            color: {TEXT_PRIMARY} !important;
            border-radius: 8px !important;
        }}

        /* Progress bar */
        div[data-testid="stProgress"] > div > div {{ background: {ACCENT}; }}

        /* Tags */
        .aic-badge {{
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 12px;
            font-weight: 500;
            border: 1px solid {BORDER};
            margin-right: 6px;
        }}
        .aic-badge-accent {{ background: {ACCENT_SOFT}; color: {ACCENT}; border-color: {ACCENT}44; }}
        .aic-badge-success {{ background: #34D39922; color: {SUCCESS}; border-color: #34D39944; }}
        .aic-badge-warning {{ background: #F5A52422; color: {WARNING}; border-color: #F5A52444; }}
        .aic-badge-muted {{ background: transparent; color: {TEXT_SECONDARY}; }}

        .aic-caption {{ color: {TEXT_SECONDARY}; font-size: 13px; }}
        .aic-mono {{ font-family: 'JetBrains Mono', monospace; }}

        hr {{ border-color: {BORDER}; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def badge(text: str, kind: str = "muted") -> str:
    return f'<span class="aic-badge aic-badge-{kind}">{text}</span>'


def status_dot(is_on: bool) -> str:
    color = SUCCESS if is_on else TEXT_SECONDARY
    return f'<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:{color};margin-right:8px;"></span>'


def section_title(title: str, subtitle: str | None = None) -> None:
    st.markdown(f"### {title}")
    if subtitle:
        st.markdown(f'<div class="aic-caption">{subtitle}</div>', unsafe_allow_html=True)
    st.write("")


def hero(title: str, tagline: str, description: str) -> None:
    st.markdown(f"## {title}")
    st.markdown(f'<div style="color:{ACCENT};font-weight:500;margin-top:-8px;">{tagline}</div>',
                unsafe_allow_html=True)
    st.markdown(f'<div class="aic-caption" style="margin-top:8px;max-width:640px;">{description}</div>',
                unsafe_allow_html=True)
    st.write("")