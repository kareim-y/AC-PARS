"""
streamlit_pages/4_Database_Manager.py

View, import, export, and manage the shared patents database.
"""

import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db

st.set_page_config(page_title="Database Manager", layout="wide")

import utils
utils.apply_design()

_LOGO = Path(__file__).resolve().parents[1] / "schulich-engineering.png"
if _LOGO.exists():
    st.sidebar.image(str(_LOGO), use_container_width=True)

db.init_db()

# ==========
# Sidebar — live stats
# ==========
with st.sidebar:
    st.markdown("### Database Stats")
    s = db.stats()
    st.metric("Total patents", s["total"])
    st.metric("With full text", s["with_full_text"])
    st.metric("Classified", s["classified"])
    st.caption(f"`{db.DB_PATH.resolve()}`")

    st.markdown("---")
    if st.button("Refresh stats"):
        st.rerun()

# ========
# Main UI
# ========
utils.page_header(
    "Database Manager",
    subtitle="Browse, import, export and manage all patent records in the shared patents.db SQLite database.",
    stage="Stage 1D",
)

st.divider()

# Section 1: Browse
st.subheader("Browse Patents")

df_all = db.get_all()

if df_all.empty:
    st.info("Database is empty. Use the USPTO Metadata Search, Bulk Text Download, or CIPO Scraper pages to populate it.")
else:
    # Filter controls
    col_src, col_text_only, col_classified_only, col_validated_only, col_search = st.columns([1, 1, 1, 1, 3])
    with col_src:
        sources = ["All"] + sorted(df_all["source"].dropna().unique().tolist())
        src_filter = st.selectbox("Source", options=sources)
    with col_text_only:
        text_only = st.checkbox("Has full text", value=False)
    with col_classified_only:
        classified_only = st.checkbox("Classified only", value=False)
    with col_validated_only:
        validated_only = st.checkbox("Validated only", value=False)
    with col_search:
        search_q = st.text_input("Search title / applicant", placeholder="keyword…")

    df_view = df_all.copy()
    if src_filter != "All":
        df_view = df_view[df_view["source"] == src_filter]
    if text_only:
        df_view = df_view[df_view["abstract"].notna() & (df_view["abstract"] != "")]
    if classified_only:
        df_view = df_view[df_view["ghg_type"].notna() & (df_view["ghg_type"] != "")]
    if validated_only and "validated" in df_view.columns:
        df_view = df_view[df_view["validated"].astype(str).isin(["1", "True", "true", "1.0"])]
    if search_q.strip():
        q = search_q.strip().lower()
        mask = (
            df_view["title"].fillna("").str.lower().str.contains(q)
            | df_view["applicant"].fillna("").str.lower().str.contains(q)
        )
        df_view = df_view[mask]

    st.caption(f"Showing **{len(df_view)}** of **{len(df_all)}** patents.")

    # Display columns: show the most useful ones by default
    display_cols = [
        "patent_id", "title", "source", "filing_date", "grant_date",
        "status", "applicant", "pct_number", "ghg_type", "sector", "subset_tag", "validated",
    ]
    display_cols = [c for c in display_cols if c in df_view.columns]

    # Format validated as a readable label
    df_display = df_view[display_cols].copy()
    if "validated" in df_display.columns:
        df_display["validated"] = df_display["validated"].apply(
            lambda v: "Yes" if str(v) in ("1", "1.0", "True", "true") else ""
        )

    st.dataframe(df_display, use_container_width=True, hide_index=True)

    with st.expander("View full record"):
        patent_ids = df_view["patent_id"].tolist()
        if patent_ids:
            selected_id = st.selectbox("Select patent", options=patent_ids)
            row = df_view[df_view["patent_id"] == selected_id].iloc[0].to_dict()
            for field, val in row.items():
                if val and str(val).strip():
                    st.markdown(f"**{field}**")
                    st.write(val)
                    st.markdown("---")

st.divider()

# Section 2: Import
st.subheader("Import Data")

def load_records_from_json(data: Any) -> List[Dict[str, Any]]:
    """Extract a list of patent records from a Stage 1A response JSON structure."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("records", "patentdata", "patents", "results"):
            val = data.get(key)
            if isinstance(val, list):
                return val
    return []


imp_tab1, imp_tab2, imp_tab3 = st.tabs(["Import CIPO CSV", "Import USPTO CSV", "Import USPTO JSON"])

with imp_tab1:
    st.caption(
        "Import a CSV produced by `cipo_scrapper.py`. "
        "Columns are mapped automatically. Existing patents are updated, not duplicated."
    )
    cipo_file = st.file_uploader("CIPO CSV file", type=["csv"], key="imp_cipo")
    if cipo_file:
        preview_df = pd.read_csv(cipo_file, nrows=5)
        st.dataframe(preview_df, use_container_width=True)
        cipo_file.seek(0)
        if st.button("Import CIPO CSV", type="primary"):
            with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as tmp:
                tmp.write(cipo_file.read())
                tmp_path = Path(tmp.name)
            try:
                n = db.import_from_csv(tmp_path, source="CIPO")
                st.success(f"Imported **{n}** patents from CIPO CSV.")
                st.rerun()
            except Exception as e:
                st.error(f"Import failed: {e}")
            finally:
                tmp_path.unlink(missing_ok=True)

with imp_tab2:
    st.caption(
        "Import a CSV exported from this database or from Stage 1A. "
        "The `patent_id` column is used as the primary key."
    )
    uspt_file = st.file_uploader("USPTO CSV file", type=["csv"], key="imp_uspt")
    if uspt_file:
        preview_df = pd.read_csv(uspt_file, nrows=5)
        st.dataframe(preview_df, use_container_width=True)
        uspt_file.seek(0)
        if st.button("Import USPTO CSV", type="primary"):
            with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as tmp:
                tmp.write(uspt_file.read())
                tmp_path = Path(tmp.name)
            try:
                n = db.import_from_csv(tmp_path, source="USPTO")
                st.success(f"Imported **{n}** patents from USPTO CSV.")
                st.rerun()
            except Exception as e:
                st.error(f"Import failed: {e}")
            finally:
                tmp_path.unlink(missing_ok=True)

with imp_tab3:
    st.caption(
        "Import a `*_response.json` file saved by Stage 1A (USPTO Metadata Search). "
        "You can also select from previously saved files in `uspto_saved_json/`."
    )

    json_source = st.radio(
        "JSON source",
        ["Upload file", "Select from saved files"],
        horizontal=True,
        key="json_src",
    )

    raw_records: List[Dict[str, Any]] = []

    if json_source == "Upload file":
        json_upload = st.file_uploader("USPTO response JSON", type=["json"], key="imp_json")
        if json_upload:
            try:
                data = json.load(json_upload)
                raw_records = load_records_from_json(data)
                st.info(f"Found **{len(raw_records)}** records in uploaded file.")
            except Exception as e:
                st.error(f"Could not parse JSON: {e}")

    else:
        save_dir = Path("uspto_saved_json")
        saved_files = sorted(save_dir.glob("*_response.json"), reverse=True) if save_dir.exists() else []
        if not saved_files:
            st.warning(f"No `*_response.json` files found in `{save_dir}/`.")
        else:
            chosen = st.selectbox(
                "Select saved response file",
                options=[f.name for f in saved_files],
                key="json_file_select",
            )
            if st.button("Load", key="load_saved_json"):
                try:
                    with open(save_dir / chosen, encoding="utf-8") as f:
                        data = json.load(f)
                    raw_records = load_records_from_json(data)
                    st.session_state["db_mgr_json_records"] = raw_records
                except Exception as e:
                    st.error(f"Could not read file: {e}")
            raw_records = st.session_state.get("db_mgr_json_records", [])
            if raw_records:
                st.info(f"Loaded **{len(raw_records)}** records from `{chosen}`.")

    if raw_records:
        # Preview
        try:
            preview = pd.json_normalize(raw_records[:5])
            st.dataframe(preview, use_container_width=True)
        except Exception:
            pass

        if st.button("Import JSON into Database", type="primary", key="do_import_json"):
            try:
                n = db.insert_metadata(raw_records, source="USPTO")
                st.success(f"Imported **{n}** patents from JSON into the database.")
                st.session_state.pop("db_mgr_json_records", None)
                st.rerun()
            except Exception as e:
                st.error(f"Import failed: {e}")

st.divider()

# Section 3: Export
st.subheader("Export Data")

if df_all.empty:
    st.info("Nothing to export — database is empty.")
else:
    exp_col1, exp_col2 = st.columns(2)
    with exp_col1:
        st.markdown("**Full database export**")
        csv_bytes = df_all.to_csv(index=False).encode("utf-8")
        st.download_button(
            "Download all patents (CSV)",
            data=csv_bytes,
            file_name="patents_export.csv",
            mime="text/csv",
        )
    with exp_col2:
        st.markdown("**Export filtered view**")
        if not df_all.empty and "df_view" in dir():
            filt_bytes = df_view.to_csv(index=False).encode("utf-8")
            st.download_button(
                "Download filtered patents (CSV)",
                data=filt_bytes,
                file_name="patents_filtered.csv",
                mime="text/csv",
            )

st.divider()

# Section 4: Danger zone
with st.expander("Danger Zone — Delete Records"):
    st.warning("These actions are irreversible.")

    del_col1, del_col2 = st.columns(2)

    with del_col1:
        st.markdown("**Delete a single patent**")
        del_id = st.text_input("Patent ID to delete", placeholder="17637589")
        if st.button("Delete patent", disabled=not del_id.strip()):
            try:
                with db.get_connection() as conn:
                    conn.execute("DELETE FROM patents WHERE patent_id = ?", (del_id.strip(),))
                    conn.commit()
                st.success(f"Deleted `{del_id.strip()}`.")
                st.rerun()
            except Exception as e:
                st.error(f"Delete failed: {e}")

    with del_col2:
        st.markdown("**Clear full text only** (keep metadata)")
        if st.button("Clear all full text"):
            confirm = st.session_state.get("confirm_clear_text", False)
            st.session_state["confirm_clear_text"] = True
            if confirm:
                try:
                    with db.get_connection() as conn:
                        conn.execute("UPDATE patents SET abstract = NULL, description = NULL, claims = NULL")
                        conn.commit()
                    st.success("All full text cleared.")
                    st.session_state["confirm_clear_text"] = False
                    st.rerun()
                except Exception as e:
                    st.error(f"Failed: {e}")
            else:
                st.info("Click again to confirm.")

    st.markdown("---")
    st.markdown("**Delete ALL patents**")
    confirm_all = st.checkbox("I understand this will delete everything")
    if st.button("Delete all patents", disabled=not confirm_all):
        try:
            with db.get_connection() as conn:
                conn.execute("DELETE FROM patents")
                conn.commit()
            st.success("All patents deleted.")
            st.rerun()
        except Exception as e:
            st.error(f"Failed: {e}")
