"""
streamlit_pages/5_Filtering.py — Stage 2: Preliminary Filtering

Loads patents from the database (or an uploaded CSV), applies keyword-based
and IPC code prefix filters, lets the user create named subsets, and exports
results or writes subset tags back to the database.
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db

# ===========
# Page config
# ===========
st.set_page_config(page_title="Preliminary Filtering", layout="wide")

import utils
utils.apply_design()

_LOGO = Path(__file__).resolve().parents[1] / "schulich-engineering.png"
if _LOGO.exists():
    st.sidebar.image(str(_LOGO), use_container_width=True)

# ============
# Pre-built keyword groups aligned with the project's GHG focus
# ============
KEYWORD_TEMPLATES: Dict[str, List[str]] = {
    "Methane Mitigation": [
        "methane reduction", "methane abatement", "methane mitigation",
        "methane capture", "methane oxidation", "methane destruction",
        "coal mine methane", "landfill gas",
    ],
    "CO₂ / Carbon Capture": [
        "carbon capture", "CO2 capture", "carbon sequestration",
        "carbon dioxide capture", "post-combustion capture",
        "pre-combustion capture", "direct air capture", "DAC",
    ],
    "Fugitive Emissions": [
        "fugitive emissions", "leak detection", "LDAR",
        "venting reduction", "flaring reduction", "blowdown",
    ],
    "GHG General": [
        "greenhouse gas", "GHG mitigation", "emission reduction",
        "carbon footprint", "climate change mitigation",
    ],
    "N₂O / Other GHGs": [
        "nitrous oxide", "N2O reduction", "HFC", "hydrofluorocarbon",
        "perfluorocarbon", "sulfur hexafluoride", "SF6",
    ],
}

# Relevant IPC / CPC code prefixes from CLAUDE.md
IPC_TEMPLATES: Dict[str, List[str]] = {
    "Y02C — Capture / Storage of GHGs": ["Y02C"],
    "Y02E — GHG-friendly energy": ["Y02E"],
    "B01D53 — Gas / air separation": ["B01D53"],
    "C10L — Fuels / gas purification": ["C10L"],
    "All GHG-relevant codes": ["Y02C", "Y02E", "B01D53", "C10L"],
}

# Column that receives subset tags written back to the DB
SUBSET_TAG_COLUMN = "subset_tag"

# ============
# Helpers
# ============

def _load_db() -> pd.DataFrame:
    """Load all patents from the shared database."""
    db.init_db()
    return db.get_all()


def _load_csv(uploaded) -> pd.DataFrame:
    return pd.read_csv(uploaded, dtype=str).fillna("")


def _add_subset_tag_column(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure the working DataFrame has a subset_tag column."""
    if SUBSET_TAG_COLUMN not in df.columns:
        df[SUBSET_TAG_COLUMN] = ""
    return df


def _text_columns(df: pd.DataFrame) -> List[str]:
    """Return available text columns to search in."""
    candidates = ["title", "abstract", "claims", "description"]
    return [c for c in candidates if c in df.columns]


def _apply_keyword_filter(
    df: pd.DataFrame,
    keywords: List[str],
    columns: List[str],
    match_mode: str,  # "any" | "all"
    case_sensitive: bool,
) -> pd.Series:
    """Return a boolean mask where rows match the keyword criteria."""
    if not keywords or not columns:
        return pd.Series(True, index=df.index)

    flags = 0 if case_sensitive else re.IGNORECASE
    col_text = df[columns].fillna("").astype(str).agg(" ".join, axis=1)

    masks = []
    for kw in keywords:
        try:
            masks.append(col_text.str.contains(re.escape(kw.strip()), flags=flags))
        except re.error:
            masks.append(col_text.str.contains(re.escape(kw.strip())))

    if not masks:
        return pd.Series(True, index=df.index)

    combined = masks[0]
    if match_mode == "all":
        for m in masks[1:]:
            combined = combined & m
    else:
        for m in masks[1:]:
            combined = combined | m
    return combined


def _apply_ipc_filter(df: pd.DataFrame, prefixes: List[str]) -> pd.Series:
    """Return a boolean mask where ipc_codes starts with any of the given prefixes."""
    if not prefixes or "ipc_codes" not in df.columns:
        return pd.Series(True, index=df.index)
    ipc_col = df["ipc_codes"].fillna("").astype(str)
    mask = pd.Series(False, index=df.index)
    for prefix in prefixes:
        prefix = prefix.strip()
        if prefix:
            mask = mask | ipc_col.str.contains(re.escape(prefix), flags=re.IGNORECASE)
    return mask


def _now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _write_subset_tags(tag: str, patent_ids: List[str]) -> None:
    """Write subset_tag values back to the database (best-effort)."""
    if not patent_ids:
        return
    db.init_db()
    with db.get_connection() as conn:
        # Add column if it doesn't exist yet
        existing = [
            r[1] for r in conn.execute("PRAGMA table_info(patents)").fetchall()
        ]
        if SUBSET_TAG_COLUMN not in existing:
            conn.execute(f"ALTER TABLE patents ADD COLUMN {SUBSET_TAG_COLUMN} TEXT")
        conn.executemany(
            f"UPDATE patents SET {SUBSET_TAG_COLUMN} = ? WHERE patent_id = ?",
            [(tag, pid) for pid in patent_ids],
        )
        conn.commit()


# ============
# Saved filter definitions (JSON sidecar)
# ============
FILTER_DEFS_PATH = Path(__file__).resolve().parents[1] / "filter_definitions.json"


def _load_filter_defs() -> Dict[str, Any]:
    if FILTER_DEFS_PATH.exists():
        try:
            return json.loads(FILTER_DEFS_PATH.read_text())
        except json.JSONDecodeError:
            return {}
    return {}


def _save_filter_def(name: str, definition: Dict[str, Any]) -> None:
    defs = _load_filter_defs()
    defs[name] = {**definition, "saved_at": _now_stamp()}
    FILTER_DEFS_PATH.write_text(json.dumps(defs, indent=2))


def _delete_filter_def(name: str) -> None:
    defs = _load_filter_defs()
    defs.pop(name, None)
    FILTER_DEFS_PATH.write_text(json.dumps(defs, indent=2))


# ============
# Session state initialisation
# ============
for _k, _v in [
    ("filter_df",           None),
    ("filter_results",      {}),
    ("data_source",         "database"),
    ("filt_subset_name",    "my_subset"),
    ("filt_kw_template",    "(none — custom keywords)"),
    ("filt_kw_match",       "Any keyword (OR)"),
    ("filt_kw_case",        False),
    ("filt_kw_text",        ""),
    ("filt_ipc_template",   "(none — custom prefixes)"),
    ("filt_ipc_text",       ""),
    ("filt_combine_mode",   "Keyword match OR IPC match (broader)"),
]:
    if _k not in st.session_state:
        st.session_state[_k] = _v

# ============
# Sidebar — stats & data source
# ============
with st.sidebar:
    st.markdown("### Database Stats")
    s = db.stats()
    st.metric("Total patents", s["total"])
    st.metric("With full text", s["with_full_text"])
    st.metric("Classified", s["classified"])
    st.caption(f"`{db.DB_PATH.resolve()}`")
    st.markdown("---")

    st.markdown("### Data Source")
    data_source = st.radio(
        "Load patents from:",
        ["Database", "Upload CSV"],
        index=0,
        key="data_source_radio",
    )

    if data_source == "Database":
        if st.button("Load / Refresh from Database"):
            df = _load_db()
            df = _add_subset_tag_column(df)
            st.session_state["filter_df"] = df
            st.session_state["filter_results"] = {}
            st.success(f"Loaded {len(df):,} patents from database.")
    else:
        uploaded = st.file_uploader("Upload CSV", type=["csv"], key="csv_uploader")
        if uploaded is not None:
            df = _load_csv(uploaded)
            df = _add_subset_tag_column(df)
            st.session_state["filter_df"] = df
            st.session_state["filter_results"] = {}
            st.success(f"Loaded {len(df):,} rows from CSV.")

    st.markdown("---")
    st.markdown("### Saved Filter Definitions")
    filter_defs = _load_filter_defs()
    if filter_defs:
        for fname in list(filter_defs.keys()):
            col_a, col_b = st.columns([3, 1])
            col_a.caption(fname)
            if col_b.button("✕", key=f"del_{fname}", help="Delete"):
                _delete_filter_def(fname)
                st.rerun()
        with st.expander("View raw JSON"):
            st.json(filter_defs)
        st.download_button(
            "Download filter_definitions.json",
            data=json.dumps(filter_defs, indent=2),
            file_name="filter_definitions.json",
            mime="application/json",
        )
    else:
        st.caption("No saved filter definitions yet.")

# ============
# Main area
# ============
utils.page_header(
    "Preliminary Filtering",
    subtitle="Apply keyword and IPC/CPC code filters to carve named GHG-relevant subsets. Export or tag results for downstream classification.",
    stage="Stage 2",
)

df: pd.DataFrame | None = st.session_state.get("filter_df")

if df is None:
    st.info("Use the sidebar to load patents from the database or upload a CSV to begin.")
    st.stop()

st.markdown(f"**Working dataset:** {len(df):,} patents total")
st.divider()

# ============
# Section 1 — Build a Filter
# ============
st.subheader("Build a Filter")

with st.form("filter_form"):
    filter_name = st.text_input(
        "Subset name",
        key="filt_subset_name",
        help="Used as the CSV filename and the tag written back to the database.",
    )

    # Keyword settings
    st.markdown("#### Keyword Filter")
    kw_template_col, kw_mode_col, kw_case_col = st.columns([3, 2, 2])

    with kw_template_col:
        kw_template = st.selectbox(
            "Keyword template",
            options=["(none — custom keywords)"] + list(KEYWORD_TEMPLATES.keys()),
            key="filt_kw_template",
        )

    with kw_mode_col:
        kw_match = st.selectbox(
            "Match mode",
            options=["Any keyword (OR)", "All keywords (AND)"],
            key="filt_kw_match",
        )

    with kw_case_col:
        kw_case = st.checkbox("Case sensitive", key="filt_kw_case")

    kw_text = st.text_area(
        "Keywords (comma-separated)",
        key="filt_kw_text",
        height=80,
        help="Separate multiple keywords with commas. Regex special characters are escaped automatically.",
    )

    text_cols_available = _text_columns(df)
    kw_cols = st.multiselect(
        "Search in columns",
        options=text_cols_available,
        default=[c for c in ["title", "abstract", "claims"] if c in text_cols_available],
        key="filt_kw_cols",
    )

    st.markdown("#### IPC / CPC Code Filter")
    ipc_template_col, ipc_custom_col = st.columns([2, 3])

    with ipc_template_col:
        ipc_template = st.selectbox(
            "IPC template",
            options=["(none — custom prefixes)"] + list(IPC_TEMPLATES.keys()),
            key="filt_ipc_template",
        )

    with ipc_custom_col:
        ipc_text = st.text_input(
            "IPC/CPC prefixes (comma-separated)",
            key="filt_ipc_text",
            help="e.g.  Y02C, B01D53, C10L  — matches any ipc_codes field containing this prefix.",
        )

    st.markdown("#### Combine Filters")
    combine_mode = st.radio(
        "A patent is included when:",
        options=[
            "Keyword match OR IPC match (broader)",
            "Keyword match AND IPC match (narrower)",
            "Keyword match only (ignore IPC)",
            "IPC match only (ignore keywords)",
        ],
        horizontal=True,
        key="filt_combine_mode",
    )

    submitted = st.form_submit_button("Apply Filter", type="primary")

# ============
# Run the filter
# ============
if submitted:
    filter_name = st.session_state.get("filt_subset_name", "").strip()
    kw_text     = st.session_state.get("filt_kw_text", "")
    ipc_text    = st.session_state.get("filt_ipc_text", "")
    kw_match    = st.session_state.get("filt_kw_match", "Any keyword (OR)")
    kw_case     = st.session_state.get("filt_kw_case", False)
    combine_mode = st.session_state.get("filt_combine_mode", "Keyword match OR IPC match (broader)")
    kw_cols     = st.session_state.get("filt_kw_cols", [])

    if not filter_name:
        st.error("Please enter a subset name.")
        st.stop()

    keywords = [k.strip() for k in kw_text.split(",") if k.strip()]
    ipc_prefixes = [p.strip() for p in ipc_text.split(",") if p.strip()]
    match_mode_str = "all" if "AND" in kw_match else "any"

    kw_mask = _apply_keyword_filter(df, keywords, kw_cols, match_mode_str, kw_case)
    ipc_mask = _apply_ipc_filter(df, ipc_prefixes)

    if combine_mode.startswith("Keyword match OR"):
        final_mask = kw_mask | ipc_mask
    elif combine_mode.startswith("Keyword match AND"):
        final_mask = kw_mask & ipc_mask
    elif combine_mode.startswith("Keyword match only"):
        final_mask = kw_mask
    else:  # IPC only
        final_mask = ipc_mask

    filtered = df[final_mask].copy()
    filtered[SUBSET_TAG_COLUMN] = filter_name.strip()

    st.session_state["filter_results"][filter_name.strip()] = filtered

    # Save filter definition for reproducibility
    _save_filter_def(filter_name.strip(), {
        "keywords": keywords,
        "keyword_columns": kw_cols,
        "match_mode": match_mode_str,
        "case_sensitive": kw_case,
        "ipc_prefixes": ipc_prefixes,
        "combine_mode": combine_mode,
    })

    st.success(
        f"Subset **{filter_name.strip()}**: {len(filtered):,} of {len(df):,} patents matched "
        f"({len(filtered)/len(df)*100:.1f}%)."
    )

st.divider()

# ============
# Section 2 — Active Subsets
# ============
st.subheader("Active Subsets")

results: Dict[str, pd.DataFrame] = st.session_state.get("filter_results", {})

if not results:
    st.caption("No subsets created yet. Run a filter above.")
else:
    for subset_name, sdf in results.items():
        with st.expander(
            f"**{subset_name}** — {len(sdf):,} patents",
            expanded=True,
        ):
            # Quick stats row
            stat_cols = st.columns(4)
            stat_cols[0].metric("Patents", len(sdf))
            if "source" in sdf.columns:
                src_counts = sdf["source"].value_counts()
                stat_cols[1].metric("USPTO", src_counts.get("USPTO", 0))
                stat_cols[2].metric("CIPO", src_counts.get("CIPO", 0))
            if "filing_date" in sdf.columns:
                years = pd.to_datetime(sdf["filing_date"], errors="coerce").dt.year
                valid_years = years.dropna()
                if not valid_years.empty:
                    stat_cols[3].metric(
                        "Year range",
                        f"{int(valid_years.min())} – {int(valid_years.max())}",
                    )

            # Preview table — only show key columns if available
            display_cols = [
                c for c in [
                    "patent_id", "title", "filing_date", "source",
                    "ipc_codes", SUBSET_TAG_COLUMN,
                ]
                if c in sdf.columns
            ]
            st.dataframe(sdf[display_cols].head(50), use_container_width=True)
            if len(sdf) > 50:
                st.caption(f"Showing first 50 of {len(sdf):,} rows.")

            # Export row
            exp_col1, exp_col2, exp_col3 = st.columns(3)

            csv_bytes = sdf.to_csv(index=False).encode()
            exp_col1.download_button(
                label="Download subset CSV",
                data=csv_bytes,
                file_name=f"{subset_name}_{_now_stamp()}.csv",
                mime="text/csv",
                key=f"dl_{subset_name}",
            )

            if exp_col2.button(
                "Write tags to database",
                key=f"tag_{subset_name}",
                help="Sets subset_tag column in the database for these patents.",
            ):
                if "patent_id" in sdf.columns:
                    ids = sdf["patent_id"].dropna().tolist()
                    try:
                        _write_subset_tags(subset_name, ids)
                        st.success(f"Tagged {len(ids):,} patents as '{subset_name}' in the database.")
                    except Exception as exc:
                        st.error(f"Failed to write tags: {exc}")
                else:
                    st.warning("No `patent_id` column found — cannot write tags.")

            if exp_col3.button(
                "Remove subset",
                key=f"rm_{subset_name}",
            ):
                del st.session_state["filter_results"][subset_name]
                st.rerun()

st.divider()

# ============
# Section 3 — Compare Subsets
# ============
if len(results) >= 2:
    st.subheader("Compare Subsets")
    compare_data = {
        name: len(sdf) for name, sdf in results.items()
    }
    compare_df = pd.DataFrame(
        {"Subset": list(compare_data.keys()), "Count": list(compare_data.values())}
    )
    compare_df["% of total"] = (compare_df["Count"] / len(df) * 100).round(1)
    st.dataframe(compare_df, use_container_width=True, hide_index=True)

    overlap_a, overlap_b = st.columns(2)
    subset_names = list(results.keys())
    name_a = overlap_a.selectbox("Subset A", options=subset_names, index=0, key="ov_a")
    name_b = overlap_b.selectbox("Subset B", options=subset_names, index=min(1, len(subset_names)-1), key="ov_b")

    if name_a != name_b and "patent_id" in results[name_a].columns and "patent_id" in results[name_b].columns:
        ids_a = set(results[name_a]["patent_id"].dropna())
        ids_b = set(results[name_b]["patent_id"].dropna())
        overlap = ids_a & ids_b
        st.info(
            f"Overlap between **{name_a}** and **{name_b}**: "
            f"**{len(overlap):,}** patents in both subsets."
        )

    st.divider()

# ============
# Section 4 — Export all subsets as a bundle
# ============
if results:
    st.subheader("Export All Subsets")
    all_tagged = pd.concat(list(results.values()), ignore_index=True)
    bundle_csv = all_tagged.to_csv(index=False).encode()
    st.download_button(
        "Download all subsets (combined CSV)",
        data=bundle_csv,
        file_name=f"all_subsets_{_now_stamp()}.csv",
        mime="text/csv",
    )
