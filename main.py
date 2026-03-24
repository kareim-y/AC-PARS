"""
main.py — Entry point for UC-PARS (US Canada - Patent Analysis and Retrieval System).

Run with:  streamlit run main.py
"""

import base64
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db

LOGO = Path(__file__).resolve().parent / "schulich-engineering.png"

st.set_page_config(page_title="UC-PARS", layout="wide")

db.init_db()

# ── Logo (centred, above title — white background so black text shows in dark mode) ──
if LOGO.exists():
    b64 = base64.b64encode(LOGO.read_bytes()).decode()
    st.markdown(
        f"""
        <div style="display:flex; justify-content:center; margin-bottom:0.5rem;">
          <div style="background-color:#ffffff; border-radius:10px; padding:16px 32px;">
            <img src="data:image/png;base64,{b64}"
                 style="display:block; max-width:400px; width:100%;">
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# ── Title ────────────────────────────────────────────────────────────────────
# st.title("US Canada — Patent Analysis and Retrieval System (UC-PARS)")
st.subheader("US Canada — Patent Analysis and Retrieval System (UC-PARS)")

st.divider()

# ── Credits ──────────────────────────────────────────────────────────────────
st.markdown(
    """
**Coded By:** Kareem Youssef\n
**Contributors:** Dr. Joule Bergerson and Dr. Julia Yuan
"""
)

st.divider()

# ── Welcome & intro ──────────────────────────────────────────────────────────
st.markdown(
    """
### Welcome to UC-PARS

UC-PARS is an automated, LLM-enhanced patent analysis pipeline built to support
greenhouse gas (GHG) mitigation research at the University of Calgary. UC-PARS can also
be utilized for other patent analysis research.
The system collects patent data from two national intellectual-property offices:
the **United States Patent and Trademark Office (USPTO)** and the
**Canadian Intellectual Property Office (CIPO)**. The system then cleans and stores the patents 
in a shared database, and then applies large-language-model (LLM) classification to identify,
categorise, and trend the technologies being patented.

#### How to use this tool

Navigate between the pipeline stages using the **sidebar** on the left:

| Page | Purpose |
|---|---|
| **1 · USPTO Metadata Search** | Search the USPTO Open Data Portal API for patent metadata (filing dates, applicants, IPC codes, PCT numbers, etc.) using keyword queries and pre-built GHG templates. Results are saved to the database automatically. |
| **2 · Bulk Text Download** | Download weekly USPTO bulk-XML archives for a chosen date range, cross-reference them against your metadata results, and extract full patent text (abstract, description, claims) for matched records only. Large files are deleted after parsing to conserve disk space. |
| **3 · CIPO Scraper** | Run the Selenium-based Canadian Patent Database scraper with custom keywords and result limits. Output is imported directly into the shared database. |
| **4 · Database Manager** | Browse, filter, import, and export to the `patents.db` SQLite database. Import CIPO CSV exports or any external patent CSV here. |
| **5 · Filtering** | Apply keyword and IPC/CPC code filters to carve the full dataset into named subsets (e.g. "Methane Mitigation", "Carbon Capture"). Filter definitions are saved as JSON for reproducibility. |
| **6 · AI Classification** | Use the OpenAI API to classify each patent by GHG type, mitigation mechanism, sector, and confidence level. Supports single-patent preview and full batch processing with progress tracking. |

Start by running a **USPTO Metadata Search** or importing a **CIPO CSV** to populate the database, then work through the pipeline stages in order.
"""
)

st.divider()

# ── Live database stats ──────────────────────────────────────────────────────
st.subheader("Database Status")
s = db.stats()
c1, c2, c3 = st.columns(3)
c1.metric("Total patents", s["total"])
c2.metric("With full text", s["with_full_text"])
c3.metric("Classified", s["classified"])
st.caption(f"Database: `{db.DB_PATH.resolve()}`")
