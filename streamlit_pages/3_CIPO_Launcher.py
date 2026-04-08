"""
streamlit_pages/3_CIPO_Launcher.py

UI wrapper around cipo_scrapper.py (Advanced Search).
Calls scrape_cpd_advanced() directly from the Streamlit process.
"""

import io
import sys
import tempfile
from pathlib import Path
from datetime import date

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db
import utils
from cipo_scrapper import (
    SEARCH_FIELDS,
    DATE_SEARCH_TYPES,
    INVENTOR_COUNTRIES,
    PCT_TYPES,
    LANGUAGES,
    STATUS_OPTIONS,
    scrape_cpd_advanced,
)

st.set_page_config(page_title="CIPO Scraper", layout="wide")
utils.apply_design()

_LOGO = Path(__file__).resolve().parents[1] / "schulich-engineering.png"
if _LOGO.exists():
    st.sidebar.image(str(_LOGO), use_container_width=True)

db.init_db()

# ──────────────────────────────────────────────────────────────────────────────
# Session state defaults
# ──────────────────────────────────────────────────────────────────────────────
_DEFAULTS = {
    "cipo_filter_count":    1,
    "cipo_max_pages":       5,
    "cipo_delay":           2.0,
    "cipo_headless":        True,
    "cipo_results_df":      None,
    "cipo_results_saved":   False,
    "cipo_date_type":       "",
    "cipo_inventor_country": "",
    "cipo_pct_type":        "",
    "cipo_language":        "",
    "cipo_statuses":        [],
}
for k, v in _DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v

# ──────────────────────────────────────────────────────────────────────────────
# Sidebar — DB stats
# ──────────────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### Database")
    s = db.stats()
    st.metric("Total patents", s["total"])
    st.metric("With full text", s["with_full_text"])
    st.metric("Classified", s["classified"])
    st.divider()
    st.markdown("### Scraper settings")
    st.session_state["cipo_max_pages"] = st.number_input(
        "Max result pages",
        min_value=1,
        max_value=500,
        value=st.session_state["cipo_max_pages"],
        help="Number of CIPO result pages to scrape.",
    )
    st.session_state["cipo_delay"] = st.slider(
        "Delay between pages (s)",
        min_value=1.0,
        max_value=10.0,
        step=0.5,
        value=float(st.session_state["cipo_delay"]),
    )
    st.session_state["cipo_headless"] = st.checkbox(
        "Headless mode",
        value=st.session_state["cipo_headless"],
        help="Run Chrome without a visible window.",
    )

# ──────────────────────────────────────────────────────────────────────────────
# Page header
# ──────────────────────────────────────────────────────────────────────────────
utils.page_header(
    "CIPO Advanced Patent Search",
    subtitle="Search the Canadian Patent Database using the advanced search interface and import results into the shared database.",
    stage="Stage 1C",
)

st.info(
    "**Requires:** Chrome/Chromium and `chromedriver` installed. "
    "Keep the delay setting generous to avoid being rate-limited by CIPO."
)

# ══════════════════════════════════════════════════════════════════════════════
# SECTION 1 — Text filters
# ══════════════════════════════════════════════════════════════════════════════
st.subheader("Text Filters")
st.caption("Add up to 3 keyword filters. Each filter searches within the selected field.")

field_labels = list(SEARCH_FIELDS.values())
field_keys   = list(SEARCH_FIELDS.keys())

text_filters: list[dict] = []

for i in range(st.session_state["cipo_filter_count"]):
    col_field, col_val, col_remove = st.columns([2, 4, 0.7])
    with col_field:
        selected_label = st.selectbox(
            f"Field {i + 1}",
            options=field_labels,
            index=0,
            key=f"cipo_field_{i}",
            label_visibility="collapsed",
        )
        field_key = field_keys[field_labels.index(selected_label)]
    with col_val:
        val = st.text_input(
            f"Keyword {i + 1}",
            placeholder="e.g. methane reduction",
            key=f"cipo_val_{i}",
            label_visibility="collapsed",
        )
    with col_remove:
        if st.session_state["cipo_filter_count"] > 1:
            if st.button("✕", key=f"remove_filter_{i}", help="Remove this filter"):
                st.session_state["cipo_filter_count"] -= 1
                st.rerun()
    if val.strip():
        text_filters.append({"field": field_key, "value": val.strip()})

col_add, _ = st.columns([1, 5])
with col_add:
    if st.session_state["cipo_filter_count"] < 3:
        if st.button("+ Add filter", key="add_filter"):
            st.session_state["cipo_filter_count"] += 1
            st.rerun()

# ══════════════════════════════════════════════════════════════════════════════
# SECTION 2 — Date filter
# ══════════════════════════════════════════════════════════════════════════════
st.divider()
st.subheader("Date Filter")

date_type_labels = list(DATE_SEARCH_TYPES.values())
date_type_keys   = list(DATE_SEARCH_TYPES.keys())

selected_date_label = st.selectbox(
    "Date field",
    options=date_type_labels,
    index=date_type_keys.index(st.session_state["cipo_date_type"])
    if st.session_state["cipo_date_type"] in date_type_keys
    else 0,
    key="cipo_date_type_select",
)
selected_date_key = date_type_keys[date_type_labels.index(selected_date_label)]
st.session_state["cipo_date_type"] = selected_date_key

date_from_str = ""
date_to_str   = ""

if selected_date_key:
    col_from, col_to = st.columns(2)
    with col_from:
        df_val = st.date_input(
            "From",
            value=date(2020, 1, 1),
            min_value=date(1900, 1, 1),
            max_value=date.today(),
            key="cipo_date_from",
        )
        date_from_str = df_val.strftime("%Y-%m-%d") if df_val else ""
    with col_to:
        dt_val = st.date_input(
            "To",
            value=date.today(),
            min_value=date(1900, 1, 1),
            max_value=date.today(),
            key="cipo_date_to",
        )
        date_to_str = dt_val.strftime("%Y-%m-%d") if dt_val else ""

# ══════════════════════════════════════════════════════════════════════════════
# SECTION 3 — Additional filters
# ══════════════════════════════════════════════════════════════════════════════
st.divider()
st.subheader("Additional Filters")

col_country, col_pct, col_lang = st.columns(3)

with col_country:
    country_labels = list(INVENTOR_COUNTRIES.values())
    country_keys   = list(INVENTOR_COUNTRIES.keys())
    sel_country_label = st.selectbox(
        "Inventor country",
        options=country_labels,
        index=country_keys.index(st.session_state["cipo_inventor_country"])
        if st.session_state["cipo_inventor_country"] in country_keys
        else 0,
        key="cipo_country_select",
    )
    st.session_state["cipo_inventor_country"] = country_keys[country_labels.index(sel_country_label)]

with col_pct:
    pct_labels = list(PCT_TYPES.values())
    pct_keys   = list(PCT_TYPES.keys())
    sel_pct_label = st.selectbox(
        "Document type",
        options=pct_labels,
        index=pct_keys.index(st.session_state["cipo_pct_type"])
        if st.session_state["cipo_pct_type"] in pct_keys
        else 0,
        key="cipo_pct_select",
    )
    st.session_state["cipo_pct_type"] = pct_keys[pct_labels.index(sel_pct_label)]

with col_lang:
    lang_labels = list(LANGUAGES.values())
    lang_keys   = list(LANGUAGES.keys())
    sel_lang_label = st.selectbox(
        "Language",
        options=lang_labels,
        index=lang_keys.index(st.session_state["cipo_language"])
        if st.session_state["cipo_language"] in lang_keys
        else 0,
        key="cipo_lang_select",
    )
    st.session_state["cipo_language"] = lang_keys[lang_labels.index(sel_lang_label)]

st.markdown("**Application / patent status**")
status_labels  = list(STATUS_OPTIONS.values())
status_values  = list(STATUS_OPTIONS.keys())
sel_status_labels = st.multiselect(
    "Status",
    options=status_labels,
    default=[STATUS_OPTIONS[s] for s in st.session_state["cipo_statuses"] if s in STATUS_OPTIONS],
    label_visibility="collapsed",
    key="cipo_status_select",
)
st.session_state["cipo_statuses"] = [
    status_values[status_labels.index(lbl)] for lbl in sel_status_labels
]

# ══════════════════════════════════════════════════════════════════════════════
# SECTION 4 — Run scraper
# ══════════════════════════════════════════════════════════════════════════════
st.divider()

has_filters = bool(text_filters) or bool(selected_date_key) or bool(sel_status_labels)

if not has_filters:
    st.warning("Add at least one text filter, a date range, or a status filter before running.")

run_btn = st.button(
    "Run CIPO Scraper",
    type="primary",
    disabled=not has_filters,
)

if run_btn:
    st.session_state["cipo_results_df"]   = None
    st.session_state["cipo_results_saved"] = False

    progress_bar = st.progress(0, text="Starting scraper…")
    status_box   = st.empty()

    def _progress(msg: str) -> None:
        progress_bar.progress(0.5, text=msg)

    try:
        with st.spinner("Chrome is running… this may take a few minutes."):
            df = scrape_cpd_advanced(
                text_filters=text_filters,
                max_pages=int(st.session_state["cipo_max_pages"]),
                delay=float(st.session_state["cipo_delay"]),
                headless=bool(st.session_state["cipo_headless"]),
                date_type=st.session_state["cipo_date_type"],
                date_from=date_from_str,
                date_to=date_to_str,
                inventor_country=st.session_state["cipo_inventor_country"],
                pct_type=st.session_state["cipo_pct_type"],
                statuses=st.session_state["cipo_statuses"],
                language=st.session_state["cipo_language"],
                progress_cb=_progress,
            )
        progress_bar.progress(1.0, text="Scraping complete.")
        status_box.empty()

        if df is None or df.empty:
            st.warning("The scraper returned no results. Try broadening your search criteria.")
        else:
            st.session_state["cipo_results_df"] = df
            st.success(f"Scraped **{len(df)}** patent records.")

    except Exception as exc:
        progress_bar.empty()
        st.error(f"Scraper error: {exc}")

# ══════════════════════════════════════════════════════════════════════════════
# SECTION 5 — Results display + actions
# ══════════════════════════════════════════════════════════════════════════════
df_result: pd.DataFrame | None = st.session_state.get("cipo_results_df")

if df_result is not None and not df_result.empty:
    st.divider()
    st.subheader("Results")

    st.dataframe(df_result, use_container_width=True, height=420)

    col_save, col_csv, col_spacer = st.columns([1.8, 1.8, 4])

    with col_save:
        if st.session_state["cipo_results_saved"]:
            st.success("Saved to database.")
        else:
            if st.button("Save to Database", type="primary", key="cipo_save_db"):
                try:
                    # Normalise columns to match db schema
                    save_df = df_result.copy()
                    rename_map = {
                        "International Patent Classification (IPC)": "ipc_codes",
                        "International Publication Number":          "pct_number",
                        "Patent Number":                             "patent_id",
                        "Title":                                     "title",
                        "Filing Date":                               "filing_date",
                        "Date Published":                            "grant_date",
                        "Inventors":                                 "inventors",
                        "Abstract":                                  "abstract",
                        "Claims":                                    "claims",
                        "URL":                                       "url",
                    }
                    save_df = save_df.rename(columns={k: v for k, v in rename_map.items() if k in save_df.columns})

                    # Write to a temp CSV and use db.import_from_csv
                    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False, mode="w", encoding="utf-8") as tmp:
                        save_df.to_csv(tmp, index=False)
                        tmp_path = Path(tmp.name)

                    n = db.import_from_csv(tmp_path, source="CIPO")
                    tmp_path.unlink(missing_ok=True)
                    st.session_state["cipo_results_saved"] = True
                    st.success(f"Saved **{n}** records to the database.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Save failed: {exc}")

    with col_csv:
        csv_bytes = df_result.to_csv(index=False).encode("utf-8")
        st.download_button(
            "Download CSV",
            data=csv_bytes,
            file_name="cipo_results.csv",
            mime="text/csv",
            key="cipo_dl_csv",
        )

# ══════════════════════════════════════════════════════════════════════════════
# SECTION 6 — Import existing CSV
# ══════════════════════════════════════════════════════════════════════════════
st.divider()
st.subheader("Import Existing CSV")
st.caption("Already have a CSV from a previous run? Import it directly into the database.")

uploaded_csv = st.file_uploader("Upload CIPO CSV", type=["csv"], key="cipo_upload_csv")
if uploaded_csv:
    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as tmp:
        tmp.write(uploaded_csv.read())
        tmp_path = Path(tmp.name)
    if st.button("Import CSV into Database", key="cipo_import_csv"):
        with st.spinner("Importing…"):
            try:
                n = db.import_from_csv(tmp_path, source="CIPO")
                st.success(f"Imported **{n}** patents from `{uploaded_csv.name}` into the database.")
                st.rerun()
            except Exception as exc:
                st.error(f"Import failed: {exc}")
            finally:
                tmp_path.unlink(missing_ok=True)
