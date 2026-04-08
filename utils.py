"""
utils.py — Shared design system and utilities for UC-PARS.

Import in every page and call apply_design() after st.set_page_config().
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import streamlit as st

# ─────────────────────────────────────────────────────────────────────────────
# Design system CSS  ("Carbon Black" — deep industrial dark, amber precision)
# ─────────────────────────────────────────────────────────────────────────────

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@400;600;700;900&family=Barlow:wght@300;400;500;600&family=JetBrains+Mono:wght@400;500&display=swap');

/* ── Base ────────────────────────────────────────── */
html, body, .stApp {
    background-color: #0c0c14 !important;
    color: #e4e4f0;
}

p, li, label {
    font-family: 'Barlow', sans-serif !important;
    font-weight: 400;
    line-height: 1.65;
    color: #e4e4f0;
}

/* ── Headings ────────────────────────────────────── */
h1 {
    font-family: 'Barlow Condensed', sans-serif !important;
    font-weight: 900 !important;
    font-size: 2.5rem !important;
    letter-spacing: -0.01em !important;
    color: #e4e4f0 !important;
    line-height: 1.1 !important;
    padding-bottom: 0.5rem !important;
}

h2 {
    font-family: 'Barlow Condensed', sans-serif !important;
    font-weight: 700 !important;
    font-size: 1.5rem !important;
    letter-spacing: 0.06em !important;
    text-transform: uppercase !important;
    color: #e4e4f0 !important;
    margin-top: 1.5rem !important;
    padding-bottom: 0.4rem !important;
    border-bottom: 1px solid #2a2a42 !important;
}

h3 {
    font-family: 'Barlow', sans-serif !important;
    font-weight: 600 !important;
    font-size: 1.35rem !important;
    color: #e4e4f0 !important;
}

/* ── Sidebar ─────────────────────────────────────── */
[data-testid="stSidebar"] {
    background-color: #141420 !important;
    border-right: 1px solid #2a2a42 !important;
}

[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3 {
    font-family: 'Barlow Condensed', sans-serif !important;
    letter-spacing: 0.14em !important;
    text-transform: uppercase !important;
    font-size: 1rem !important;
    color: #e4e4f0 !important;
    font-weight: 700 !important;
    border-bottom: none !important;
    margin-top: 0 !important;
}

[data-testid="stSidebarNav"] a {
    font-family: 'Barlow', sans-serif !important;
    font-size: 0.875rem !important;
}

/* ── Metrics ─────────────────────────────────────── */
[data-testid="stMetricLabel"] p,
[data-testid="stMetricLabel"] {
    font-family: 'Barlow Condensed', sans-serif !important;
    font-size: 0.78rem !important;
    letter-spacing: 0.14em !important;
    text-transform: uppercase !important;
    color: #f5a623 !important;
    font-weight: 700 !important;
}

[data-testid="stMetricValue"],
[data-testid="stMetricValue"] > div {
    font-family: 'JetBrains Mono', monospace !important;
    font-weight: 500 !important;
    color: #f5a623 !important;
    font-size: 1.9rem !important;
}

/* ── Buttons ─────────────────────────────────────── */
[data-testid="baseButton-primary"] {
    background: #f5a623 !important;
    color: #0c0c14 !important;
    border: none !important;
    font-family: 'Barlow Condensed', sans-serif !important;
    font-weight: 700 !important;
    font-size: 0.88rem !important;
    letter-spacing: 0.07em !important;
    text-transform: uppercase !important;
    border-radius: 4px !important;
    transition: all 0.18s ease !important;
}

[data-testid="baseButton-primary"]:hover {
    background: #ffbe4f !important;
    box-shadow: 0 0 20px rgba(245, 166, 35, 0.35) !important;
    transform: translateY(-1px) !important;
}

[data-testid="baseButton-secondary"] {
    background: transparent !important;
    border: 1px solid #2a2a42 !important;
    color: #9090b8 !important;
    font-family: 'Barlow', sans-serif !important;
    font-size: 0.875rem !important;
    border-radius: 4px !important;
    transition: all 0.15s ease !important;
}

[data-testid="baseButton-secondary"]:hover {
    border-color: #f5a623 !important;
    color: #f5a623 !important;
}

/* ── Input fields ────────────────────────────────── */
input[type="text"],
input[type="number"],
input[type="password"],
textarea {
    background-color: #1c1c2e !important;
    border: 1px solid #2a2a42 !important;
    color: #e4e4f0 !important;
    font-family: 'Barlow', sans-serif !important;
    border-radius: 4px !important;
    transition: border-color 0.15s ease, box-shadow 0.15s ease !important;
}

input[type="text"]:focus,
input[type="password"]:focus,
textarea:focus {
    border-color: #f5a623 !important;
    box-shadow: 0 0 0 2px rgba(245, 166, 35, 0.18) !important;
    outline: none !important;
}

/* ── Selectbox / Multiselect ─────────────────────── */
[data-testid="stSelectbox"] > div > div {
    background-color: #1c1c2e !important;
    border: 1px solid #2a2a42 !important;
    border-radius: 4px !important;
    color: #e4e4f0 !important;
}

[data-testid="stMultiSelect"] > div {
    background-color: #1c1c2e !important;
    border: 1px solid #2a2a42 !important;
    border-radius: 4px !important;
}

/* ── Checkbox / Radio ────────────────────────────── */
[data-testid="stCheckbox"] label,
[data-testid="stRadio"] label {
    font-family: 'Barlow', sans-serif !important;
    color: #a0a0c0 !important;
}

/* ── Progress bar ────────────────────────────────── */
[data-testid="stProgress"] > div {
    background-color: #1c1c2e !important;
    border-radius: 2px !important;
}

[data-testid="stProgress"] > div > div {
    background: linear-gradient(90deg, #e08800, #f5a623, #ffcf70) !important;
    border-radius: 2px !important;
    transition: width 0.3s ease !important;
}

/* ── Expander ────────────────────────────────────── */
[data-testid="stExpander"] {
    border: 1px solid #2a2a42 !important;
    border-radius: 6px !important;
    background-color: #141420 !important;
    margin-bottom: 0.75rem !important;
}

[data-testid="stExpander"] summary {
    font-family: 'Barlow', sans-serif !important;
    font-weight: 600 !important;
    color: #c0c0d8 !important;
    padding: 0.6rem 1rem !important;
}

[data-testid="stExpander"] summary:hover {
    color: #f5a623 !important;
}

/* ── Divider ─────────────────────────────────────── */
hr {
    border: none !important;
    border-top: 1px solid #2a2a42 !important;
    margin: 1.5rem 0 !important;
}

/* ── Captions ────────────────────────────────────── */
[data-testid="stCaptionContainer"] p,
[data-testid="stCaptionContainer"] {
    color: #e4e4f0 !important;
    font-family: 'Barlow', sans-serif !important;
    font-size: 0.95rem !important;
}

/* ── Code ────────────────────────────────────────── */
code {
    font-family: 'JetBrains Mono', monospace !important;
    background-color: #1c1c2e !important;
    color: #60a8d8 !important;
    padding: 0.1em 0.35em !important;
    border-radius: 3px !important;
    font-size: 0.84em !important;
}

pre {
    background-color: #1c1c2e !important;
    border: 1px solid #2a2a42 !important;
    border-radius: 6px !important;
    font-family: 'JetBrains Mono', monospace !important;
    color: #a0c8e8 !important;
}

/* ── Tabs ────────────────────────────────────────── */
[data-testid="stTabs"] [role="tablist"] {
    border-bottom: 1px solid #2a2a42 !important;
    gap: 0 !important;
}

[data-testid="stTabs"] [role="tab"] {
    font-family: 'Barlow Condensed', sans-serif !important;
    font-weight: 600 !important;
    font-size: 0.82rem !important;
    letter-spacing: 0.08em !important;
    text-transform: uppercase !important;
    color: #6060a0 !important;
    border-bottom: 2px solid transparent !important;
    padding: 0.5rem 1.2rem !important;
    transition: all 0.15s ease !important;
}

[data-testid="stTabs"] [role="tab"]:hover {
    color: #c0c0d8 !important;
}

[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    color: #f5a623 !important;
    border-bottom-color: #f5a623 !important;
}

/* ── DataFrames ──────────────────────────────────── */
[data-testid="stDataFrame"],
[data-testid="stDataEditor"] {
    border: 1px solid #2a2a42 !important;
    border-radius: 6px !important;
    overflow: hidden !important;
}

/* ── Alerts ──────────────────────────────────────── */
[data-testid="stAlert"] {
    border-radius: 4px !important;
    border-left-width: 3px !important;
    font-family: 'Barlow', sans-serif !important;
    font-size: 0.9rem !important;
}

/* ── Forms ───────────────────────────────────────── */
[data-testid="stForm"] {
    border: 1px solid #2a2a42 !important;
    border-radius: 8px !important;
    padding: 1.5rem !important;
    background-color: #141420 !important;
}

/* ── Download button ─────────────────────────────── */
[data-testid="stDownloadButton"] button {
    background: transparent !important;
    border: 1px solid #2a2a42 !important;
    color: #9090b8 !important;
    font-family: 'Barlow', sans-serif !important;
    font-size: 0.875rem !important;
    border-radius: 4px !important;
    transition: all 0.15s ease !important;
}

[data-testid="stDownloadButton"] button:hover {
    border-color: #00c8a0 !important;
    color: #00c8a0 !important;
}

/* ── File uploader ───────────────────────────────── */
[data-testid="stFileUploader"] {
    border: 1px dashed #2a2a42 !important;
    border-radius: 6px !important;
    background-color: #141420 !important;
    transition: border-color 0.15s ease !important;
}

[data-testid="stFileUploader"]:hover {
    border-color: #f5a623 !important;
}

/* ── Slider ──────────────────────────────────────── */
[data-testid="stSlider"] [role="slider"] {
    background-color: #f5a623 !important;
}

/* ── Main content area ───────────────────────────── */
.main .block-container {
    padding-top: 1.75rem !important;
}

/* ── Custom UC-PARS components ───────────────────── */

.ucpars-page-header {
    background: linear-gradient(135deg, #141420 0%, #0f0f1a 100%);
    border: 1px solid #2a2a42;
    border-left: 4px solid #f5a623;
    border-radius: 6px;
    padding: 1.2rem 1.5rem 1.1rem;
    margin-bottom: 1.75rem;
}

.ucpars-stage-badge {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 0.8rem;
    font-weight: 700;
    letter-spacing: 0.16em;
    text-transform: uppercase;
    color: #f5a623;
    background: rgba(245, 166, 35, 0.1);
    border: 1px solid rgba(245, 166, 35, 0.28);
    border-radius: 3px;
    padding: 0.14rem 0.55rem;
    display: inline-block;
    margin-bottom: 0.45rem;
}

.ucpars-page-header-title {
    font-family: 'Barlow Condensed', sans-serif;
    font-weight: 900;
    font-size: 2.5rem;
    color: #e4e4f0;
    margin: 0;
    padding: 0;
    line-height: 1.1;
    letter-spacing: -0.01em;
}

.ucpars-page-header-subtitle {
    font-family: 'Barlow', sans-serif;
    font-size: 0.8rem;
    color: #6060a0;
    margin: 0.35rem 0 0 0;
    line-height: 1.5;
}

.ucpars-section-label {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 0.62rem;
    font-weight: 700;
    letter-spacing: 0.16em;
    text-transform: uppercase;
    color: #6060a0;
    display: block;
    margin-bottom: 0.5rem;
}

.ucpars-badge {
    display: inline-block;
    padding: 0.1rem 0.5rem;
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 0.62rem;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    border-radius: 3px;
    vertical-align: middle;
}

.ucpars-badge-amber {
    background: rgba(245, 166, 35, 0.1);
    color: #f5a623;
    border: 1px solid rgba(245, 166, 35, 0.28);
}

.ucpars-badge-teal {
    background: rgba(0, 200, 160, 0.08);
    color: #00c8a0;
    border: 1px solid rgba(0, 200, 160, 0.28);
}

.ucpars-badge-muted {
    background: rgba(96, 96, 160, 0.1);
    color: #8080a8;
    border: 1px solid rgba(96, 96, 160, 0.2);
}

.ucpars-badge-red {
    background: rgba(248, 113, 113, 0.08);
    color: #f87171;
    border: 1px solid rgba(248, 113, 113, 0.22);
}

.ucpars-stat-row {
    display: flex;
    gap: 1rem;
    margin: 0.75rem 0;
}

.ucpars-stat-cell {
    flex: 1;
    background: #1c1c2e;
    border: 1px solid #2a2a42;
    border-radius: 5px;
    padding: 0.75rem 1rem;
    min-width: 0;
}

.ucpars-stat-label {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 0.6rem;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: #6060a0;
    display: block;
    margin-bottom: 0.2rem;
}

.ucpars-stat-value {
    font-family: 'JetBrains Mono', monospace;
    font-size: 1.6rem;
    font-weight: 500;
    color: #f5a623;
    display: block;
    line-height: 1.1;
}
</style>
"""


# ─────────────────────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────────────────────

def apply_design() -> None:
    """Inject the UC-PARS global design system CSS into the current page."""
    st.markdown(_CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str = "", stage: str = "") -> None:
    """
    Render a styled page header card.

    Args:
        title:    Main page title.
        subtitle: Optional one-line description shown below the title.
        stage:    Optional badge label (e.g. "Stage 1A", "Step 2").
    """
    badge_html    = f'<div class="ucpars-stage-badge">{stage}</div>' if stage else ""
    subtitle_html = (
        f'<p class="ucpars-page-header-subtitle">{subtitle}</p>'
        if subtitle else ""
    )
    st.markdown(
        f"""
        <div class="ucpars-page-header">
          {badge_html}
          <div class="ucpars-page-header-title">{title}</div>
          {subtitle_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def section_label(text: str) -> None:
    """Render a small ALL-CAPS section label above a content block."""
    st.markdown(
        f'<span class="ucpars-section-label">{text}</span>',
        unsafe_allow_html=True,
    )


def badge(text: str, variant: str = "amber") -> str:
    """Return inline badge HTML (amber | teal | muted | red)."""
    return f'<span class="ucpars-badge ucpars-badge-{variant}">{text}</span>'


# ─────────────────────────────────────────────────────────────────────────────
# Shared helpers (used across multiple pages)
# ─────────────────────────────────────────────────────────────────────────────

def now_stamp() -> str:
    """Return a filesystem-safe timestamp string."""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def save_json_file(data: Any, path: Path) -> None:
    """Serialize *data* to a JSON file at *path*."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
