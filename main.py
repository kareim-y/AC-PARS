"""
main.py — Entry point for UC-PARS (US Canada - Patent Analysis and Retrieval System).

Run with:  streamlit run main.py
"""

from pathlib import Path

import streamlit as st

PAGES_DIR = Path(__file__).resolve().parent / "streamlit_pages"

st.set_page_config(page_title="UC-PARS", layout="wide")

pg = st.navigation(
    [
        st.Page(str(PAGES_DIR / "0_Home.py"),                  title="Home"),
        st.Page(str(PAGES_DIR / "1_USPTO_Metadata_Search.py"), title="1 · USPTO Metadata Search"),
        st.Page(str(PAGES_DIR / "2_Bulk_Text_Download.py"),    title="2 · Bulk Text Download"),
        st.Page(str(PAGES_DIR / "3_CIPO_Launcher.py"),         title="3 · CIPO Scraper"),
        st.Page(str(PAGES_DIR / "4_Database_Manager.py"),      title="4 · Database Manager"),
        st.Page(str(PAGES_DIR / "5_Filtering.py"),             title="5 · Filtering"),
        st.Page(str(PAGES_DIR / "6_AI_Classification.py"),     title="6 · AI Classification"),
        st.Page(str(PAGES_DIR / "7_Trend_Analysis.py"),        title="7 · Trend Analysis"),
    ],
    position="sidebar",
)
pg.run()
