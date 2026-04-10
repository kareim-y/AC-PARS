"""
streamlit_pages/0_Home.py — Landing / home page for UC-PARS.
"""

import base64
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db
import utils

LOGO = Path(__file__).resolve().parents[1] / "schulich-engineering.png"

db.init_db()
utils.apply_design()

# Logo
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

utils.page_header(
    "UC - PARS",
    subtitle="US Canada - Patent Analysis and Retrieval System - University of Calgary",
    stage="GHG Research Pipeline",
)

st.markdown(
    """
**Coded by:** Kareem Youssef &nbsp;-&nbsp;
**Contributors:** Dr. Joule Bergerson, Dr. Mostafa Farrokhabadi and Julia Yuan
""",
    unsafe_allow_html=True,
)

st.divider()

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
| **1 - USPTO Metadata Search** | Search the USPTO Open Data Portal API for patent metadata (filing dates, applicants, IPC codes, PCT numbers, etc.) using keyword queries and pre-built GHG templates. Use the **Save to Database** button to store results directly — no bulk-text run required. |
| **2 - Bulk Text Download** | Download weekly USPTO bulk-XML archives for a chosen date range, cross-reference them against your Stage 1A metadata, and extract full patent text (abstract, description, claims) for matched records only. Large files are deleted after parsing to conserve disk space. |
| **3 - CIPO Advanced Search** | Search the Canadian Patent Database using the advanced search interface. Add up to 3 keyword filters (Title, Abstract, Claims, Inventor, IPC, and more), a date range filter, and additional filters for inventor country, document type (PCT/Non-PCT), language, and application/patent status. Results are shown on the page and can be saved to the database or downloaded as CSV. Requires Chrome/Chromium. |
| **4 - Database Manager** | Browse all patents with source, full-text, classified, and **validated** filters. Import from CIPO CSV, USPTO CSV, or USPTO JSON. Export the full database or a filtered view to CSV. |
| **5 - Filtering** | Apply keyword and IPC/CPC code filters to carve the full dataset into named subsets (e.g. "Methane Mitigation", "Carbon Capture"). Filter definitions are saved as JSON for reproducibility. |
| **6 - AI Classification** | Classify patents using OpenAI. **3B** previews a single patent. **3C** runs batch classification with pause/resume controls. **3D** lets you draw a random sample of classified patents, mark each as correct or incorrect, apply field-level corrections, and save results back to the database — setting a validated flag visible in the Database Manager. |
| **7 - Trend Analysis** | Visualise the classified dataset with 7 charts: annual filing trend, GHG type distribution, mitigation mechanism breakdown, sector distribution, GHG × mechanism heatmap, top inventors, and USPTO vs CIPO comparison over time. Filter by source, year range, and subset tag. Download any chart as PNG or export the filtered dataset as CSV. |

Start by running a **USPTO Metadata Search** (page 1) or an **Advanced CIPO Search** (page 3) to populate the database, then work through the pipeline stages in order.
"""
)

st.divider()

st.subheader("Database Status")
s = db.stats()
c1, c2, c3 = st.columns(3)
c1.metric("Total patents", s["total"])
c2.metric("With full text", s["with_full_text"])
c3.metric("Classified", s["classified"])
st.caption(f"Database: `{db.DB_PATH.resolve()}`")
