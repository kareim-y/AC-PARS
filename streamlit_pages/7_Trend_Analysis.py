"""
streamlit_pages/7_Trend_Analysis.py — Stage 4: Trend Analysis & Visualisation

Charts:
  4A  Summary statistics dashboard
  4B  Annual filing trend (line)
  4C  GHG type distribution (bar)
  4D  Mitigation mechanism breakdown (horizontal bar)
  4E  Sector distribution (bar)
  4F  Heatmap: GHG type × Mitigation mechanism
  4G  Top inventors (bar)
  4H  Source comparison: USPTO vs CIPO over time (stacked area)
"""

import io
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import seaborn as sns
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db
import utils

# ─────────────────────────────────────────────────────────────────────────────
# Page config
# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(page_title="Trend Analysis", layout="wide")
utils.apply_design()

_LOGO = Path(__file__).resolve().parents[1] / "schulich-engineering.png"
if _LOGO.exists():
    st.sidebar.image(str(_LOGO), use_container_width=True)

db.init_db()

# ─────────────────────────────────────────────────────────────────────────────
# Design constants
# ─────────────────────────────────────────────────────────────────────────────
BG       = "#0c0c14"
PANEL    = "#141420"
BORDER   = "#2a2a42"
TEXT     = "#e4e4f0"
MUTED    = "#6060a0"
AMBER    = "#f5a623"
TEAL     = "#00c8a0"
RED      = "#f87171"

PALETTE_CATEGORICAL = [
    "#f5a623", "#00c8a0", "#60a8d8", "#c084fc",
    "#f87171", "#34d399", "#fb923c", "#a78bfa",
    "#38bdf8", "#f472b6",
]

plt.rcParams.update({
    "figure.facecolor":  BG,
    "axes.facecolor":    PANEL,
    "axes.edgecolor":    BORDER,
    "axes.labelcolor":   TEXT,
    "axes.titlecolor":   TEXT,
    "xtick.color":       MUTED,
    "ytick.color":       MUTED,
    "text.color":        TEXT,
    "grid.color":        BORDER,
    "grid.linewidth":    0.6,
    "legend.facecolor":  PANEL,
    "legend.edgecolor":  BORDER,
    "font.family":       "sans-serif",
    "font.size":         10,
})

# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _fig_to_bytes(fig: plt.Figure) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    buf.seek(0)
    return buf.read()


def _dl_button(fig: plt.Figure, filename: str, key: str) -> None:
    st.download_button(
        "Download PNG",
        data=_fig_to_bytes(fig),
        file_name=filename,
        mime="image/png",
        key=key,
    )


def _extract_year(date_str: str) -> int | None:
    if not date_str or str(date_str).strip() in ("", "nan", "None"):
        return None
    try:
        return int(str(date_str).strip()[:4])
    except (ValueError, TypeError):
        return None


def _parse_inventors(raw) -> list[str]:
    """Return a flat list of inventor name strings from various storage formats."""
    if not raw or str(raw).strip() in ("", "nan", "None"):
        return []
    s = str(raw).strip()
    # JSON list of strings
    if s.startswith("["):
        try:
            items = json.loads(s)
            names = []
            for item in items:
                if isinstance(item, str):
                    names.append(item.strip())
                elif isinstance(item, dict):
                    # USPTO inventorBag format: {"inventorNameText": "Last, First"}
                    name = (
                        item.get("inventorNameText")
                        or item.get("name")
                        or item.get("fullName")
                        or item.get("firstName", "") + " " + item.get("lastName", "")
                    )
                    if name.strip():
                        names.append(name.strip())
            return [n for n in names if n]
        except (json.JSONDecodeError, TypeError):
            pass
    # Comma-separated plain text
    return [n.strip() for n in s.split(",") if n.strip()]


# ─────────────────────────────────────────────────────────────────────────────
# Load data
# ─────────────────────────────────────────────────────────────────────────────
df_raw = db.get_all()

# ─────────────────────────────────────────────────────────────────────────────
# Sidebar — filters
# ─────────────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### Database")
    s = db.stats()
    st.metric("Total patents",   s["total"])
    st.metric("With full text",  s["with_full_text"])
    st.metric("Classified",      s["classified"])
    st.divider()

    st.markdown("### Filters")

    # Source
    sources_avail = ["All"] + sorted(df_raw["source"].dropna().unique().tolist()) if not df_raw.empty else ["All"]
    src_filter = st.selectbox("Source", sources_avail)

    # Classified only
    classified_only = st.checkbox("Classified patents only", value=True,
        help="Only show patents that have been AI-classified.")

    # Subset tag
    subset_tags = []
    if not df_raw.empty and "subset_tag" in df_raw.columns:
        tags = sorted(df_raw["subset_tag"].dropna().unique().tolist())
        tags = [t for t in tags if t.strip()]
        if tags:
            subset_tags = st.multiselect("Subset tag", options=tags,
                help="Filter to patents tagged by the Filtering stage.")

    # Date range
    if not df_raw.empty:
        df_raw["_year"] = df_raw["filing_date"].apply(_extract_year)
        years_valid = df_raw["_year"].dropna().astype(int)
        if not years_valid.empty:
            yr_min, yr_max = int(years_valid.min()), int(years_valid.max())
            if yr_min < yr_max:
                year_range = st.slider("Filing year range",
                    min_value=yr_min, max_value=yr_max,
                    value=(yr_min, yr_max))
            else:
                year_range = (yr_min, yr_max)
                st.caption(f"Filing year: {yr_min}")
        else:
            year_range = (1900, 2100)
    else:
        year_range = (1900, 2100)

# ─────────────────────────────────────────────────────────────────────────────
# Page header
# ─────────────────────────────────────────────────────────────────────────────
utils.page_header(
    "Trend Analysis",
    subtitle="Visual exploration of patent filing trends, GHG classifications, mechanisms, sectors, and inventors.",
    stage="Stage 4",
)

if df_raw.empty:
    st.warning("No patents in the database. Complete Stages 1–3 first.")
    st.stop()

# ─────────────────────────────────────────────────────────────────────────────
# Apply filters
# ─────────────────────────────────────────────────────────────────────────────
df = df_raw.copy()

if src_filter != "All":
    df = df[df["source"] == src_filter]

if classified_only:
    df = df[df["ghg_type"].notna() & (df["ghg_type"] != "")]

if subset_tags:
    df = df[df["subset_tag"].isin(subset_tags)]

if "_year" not in df.columns:
    df["_year"] = df["filing_date"].apply(_extract_year)

df = df[
    df["_year"].isna() |
    (df["_year"].between(year_range[0], year_range[1]))
]

if df.empty:
    st.warning("No patents match the current filters. Adjust the sidebar settings.")
    st.stop()

# ─────────────────────────────────────────────────────────────────────────────
# 4A — Summary statistics
# ─────────────────────────────────────────────────────────────────────────────
st.subheader("4A — Summary Statistics")

n_total      = len(df)
n_classified = (df["ghg_type"].notna() & (df["ghg_type"] != "")).sum()
n_validated  = int(df["validated"].astype(str).isin(["1", "1.0", "True", "true"]).sum()) if "validated" in df.columns else 0
n_with_text  = (df["abstract"].notna() & (df["abstract"] != "")).sum()
sources_str  = " / ".join(df["source"].dropna().unique().tolist()) if "source" in df.columns else "—"
year_span    = f"{int(df['_year'].min())} – {int(df['_year'].max())}" if df["_year"].notna().any() else "—"

m1, m2, m3, m4, m5, m6 = st.columns(6)
m1.metric("Patents",      n_total)
m2.metric("With text",    n_with_text)
m3.metric("Classified",   n_classified)
m4.metric("Validated",    n_validated)
m5.metric("Source(s)",    sources_str)
m6.metric("Year span",    year_span)

st.divider()

# ─────────────────────────────────────────────────────────────────────────────
# 4B — Annual filing trend
# ─────────────────────────────────────────────────────────────────────────────
st.subheader("4B — Annual Filing Trend")

df_years = df[df["_year"].notna()].copy()
df_years["_year"] = df_years["_year"].astype(int)

if df_years.empty:
    st.info("No patents with parseable filing dates.")
else:
    yearly = df_years.groupby("_year").size().reset_index(name="count")
    yearly = yearly.sort_values("_year")

    fig_b, ax = plt.subplots(figsize=(10, 4))
    ax.plot(yearly["_year"], yearly["count"], color=AMBER, linewidth=2.5, marker="o",
            markersize=5, markerfacecolor=AMBER, markeredgecolor=BG)
    ax.fill_between(yearly["_year"], yearly["count"],
                    alpha=0.15, color=AMBER)
    ax.set_xlabel("Filing Year")
    ax.set_ylabel("Number of Patents")
    ax.set_title("Annual Patent Filings")
    ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=True))
    ax.yaxis.set_major_locator(mticker.MaxNLocator(integer=True))
    ax.grid(True, axis="y")
    fig_b.tight_layout()

    st.pyplot(fig_b, use_container_width=True)
    _dl_button(fig_b, "annual_filing_trend.png", "dl_4b")
    plt.close(fig_b)

st.divider()

# ─────────────────────────────────────────────────────────────────────────────
# 4C — GHG type distribution  &  4D — Mechanism breakdown
# ─────────────────────────────────────────────────────────────────────────────
col_c, col_d = st.columns(2)

with col_c:
    st.subheader("4C — GHG Type Distribution")
    df_ghg = df[df["ghg_type"].notna() & (df["ghg_type"] != "")]
    if df_ghg.empty:
        st.info("No classified patents in current filter.")
    else:
        ghg_counts = df_ghg["ghg_type"].value_counts()
        fig_c, ax = plt.subplots(figsize=(5, 4))
        bars = ax.bar(ghg_counts.index, ghg_counts.values,
                      color=PALETTE_CATEGORICAL[:len(ghg_counts)],
                      edgecolor=BG, linewidth=0.5)
        ax.set_xlabel("GHG Type")
        ax.set_ylabel("Number of Patents")
        ax.set_title("GHG Type Distribution")
        ax.tick_params(axis="x", rotation=30)
        ax.yaxis.set_major_locator(mticker.MaxNLocator(integer=True))
        ax.grid(True, axis="y")
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 0.3,
                    str(int(h)), ha="center", va="bottom", fontsize=8, color=TEXT)
        fig_c.tight_layout()
        st.pyplot(fig_c, use_container_width=True)
        _dl_button(fig_c, "ghg_type_distribution.png", "dl_4c")
        plt.close(fig_c)

with col_d:
    st.subheader("4D — Mitigation Mechanism")
    df_mech = df[df["mitigation_mechanism"].notna() & (df["mitigation_mechanism"] != "")]
    if df_mech.empty:
        st.info("No classified patents in current filter.")
    else:
        mech_counts = df_mech["mitigation_mechanism"].value_counts()
        fig_d, ax = plt.subplots(figsize=(5, 4))
        bars = ax.barh(mech_counts.index[::-1], mech_counts.values[::-1],
                       color=PALETTE_CATEGORICAL[:len(mech_counts)],
                       edgecolor=BG, linewidth=0.5)
        ax.set_xlabel("Number of Patents")
        ax.set_title("Mitigation Mechanism Breakdown")
        ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=True))
        ax.grid(True, axis="x")
        for bar in bars:
            w = bar.get_width()
            ax.text(w + 0.2, bar.get_y() + bar.get_height() / 2,
                    str(int(w)), ha="left", va="center", fontsize=8, color=TEXT)
        fig_d.tight_layout()
        st.pyplot(fig_d, use_container_width=True)
        _dl_button(fig_d, "mitigation_mechanism.png", "dl_4d")
        plt.close(fig_d)

st.divider()

# ─────────────────────────────────────────────────────────────────────────────
# 4E — Sector distribution
# ─────────────────────────────────────────────────────────────────────────────
st.subheader("4E — Sector Distribution")

df_sec = df[df["sector"].notna() & (df["sector"] != "")]
if df_sec.empty:
    st.info("No classified patents in current filter.")
else:
    sec_counts = df_sec["sector"].value_counts()
    fig_e, ax = plt.subplots(figsize=(10, 4))
    bars = ax.bar(sec_counts.index, sec_counts.values,
                  color=PALETTE_CATEGORICAL[:len(sec_counts)],
                  edgecolor=BG, linewidth=0.5)
    ax.set_xlabel("Sector")
    ax.set_ylabel("Number of Patents")
    ax.set_title("Industry Sector Distribution")
    ax.tick_params(axis="x", rotation=25)
    ax.yaxis.set_major_locator(mticker.MaxNLocator(integer=True))
    ax.grid(True, axis="y")
    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 0.3,
                str(int(h)), ha="center", va="bottom", fontsize=8, color=TEXT)
    fig_e.tight_layout()
    st.pyplot(fig_e, use_container_width=True)
    _dl_button(fig_e, "sector_distribution.png", "dl_4e")
    plt.close(fig_e)

st.divider()

# ─────────────────────────────────────────────────────────────────────────────
# 4F — Heatmap: GHG type × Mitigation mechanism
# ─────────────────────────────────────────────────────────────────────────────
st.subheader("4F — GHG Type × Mitigation Mechanism Heatmap")

df_heat = df[
    df["ghg_type"].notna() & (df["ghg_type"] != "") &
    df["mitigation_mechanism"].notna() & (df["mitigation_mechanism"] != "")
]
if df_heat.empty:
    st.info("Need classified patents to render the heatmap.")
else:
    pivot = df_heat.pivot_table(
        index="mitigation_mechanism", columns="ghg_type",
        aggfunc="size", fill_value=0,
    )

    fig_f, ax = plt.subplots(figsize=(max(8, len(pivot.columns) * 1.2),
                                      max(4, len(pivot.index) * 0.8)))
    sns.heatmap(
        pivot, ax=ax, annot=True, fmt="d", linewidths=0.5,
        linecolor=BORDER,
        cmap=sns.light_palette(AMBER, as_cmap=True),
        cbar_kws={"shrink": 0.7},
    )
    ax.set_title("Patent Count: GHG Type × Mitigation Mechanism")
    ax.set_xlabel("GHG Type")
    ax.set_ylabel("Mitigation Mechanism")
    ax.tick_params(axis="x", rotation=30)
    ax.tick_params(axis="y", rotation=0)
    fig_f.tight_layout()
    st.pyplot(fig_f, use_container_width=True)
    _dl_button(fig_f, "ghg_mechanism_heatmap.png", "dl_4f")
    plt.close(fig_f)

st.divider()

# ─────────────────────────────────────────────────────────────────────────────
# 4G — Top inventors
# ─────────────────────────────────────────────────────────────────────────────
st.subheader("4G — Top Inventors")

top_n_inventors = st.slider("Number of inventors to show", 5, 30, 15, key="top_inv_n")

df_inv = df[df["inventors"].notna() & (df["inventors"] != "")]
if df_inv.empty:
    st.info("No inventor data available in the current filter.")
else:
    from collections import Counter
    inventor_counter: Counter = Counter()
    for raw in df_inv["inventors"]:
        for name in _parse_inventors(raw):
            if name:
                inventor_counter[name] += 1

    if not inventor_counter:
        st.info("Could not parse inventor names from the stored format.")
    else:
        top_inventors = inventor_counter.most_common(top_n_inventors)
        names  = [t[0] for t in top_inventors][::-1]
        counts = [t[1] for t in top_inventors][::-1]

        fig_g, ax = plt.subplots(figsize=(10, max(4, len(names) * 0.45)))
        bars = ax.barh(names, counts,
                       color=TEAL, edgecolor=BG, linewidth=0.5)
        ax.set_xlabel("Number of Patents")
        ax.set_title(f"Top {top_n_inventors} Inventors by Patent Count")
        ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=True))
        ax.grid(True, axis="x")
        for bar in bars:
            w = bar.get_width()
            ax.text(w + 0.1, bar.get_y() + bar.get_height() / 2,
                    str(int(w)), ha="left", va="center", fontsize=8, color=TEXT)
        fig_g.tight_layout()
        st.pyplot(fig_g, use_container_width=True)
        _dl_button(fig_g, "top_inventors.png", "dl_4g")
        plt.close(fig_g)

st.divider()

# ─────────────────────────────────────────────────────────────────────────────
# 4H — Source comparison: USPTO vs CIPO over time
# ─────────────────────────────────────────────────────────────────────────────
st.subheader("4H — USPTO vs CIPO Filings Over Time")

df_src = df[df["_year"].notna() & df["source"].notna()].copy()
df_src["_year"] = df_src["_year"].astype(int)

if df_src.empty or df_src["source"].nunique() < 1:
    st.info("Need patents from at least one source with filing dates.")
else:
    src_year = (
        df_src.groupby(["_year", "source"])
        .size()
        .reset_index(name="count")
        .pivot(index="_year", columns="source", values="count")
        .fillna(0)
        .astype(int)
        .sort_index()
    )

    fig_h, ax = plt.subplots(figsize=(10, 4))
    src_colors = {"USPTO": AMBER, "CIPO": TEAL}
    for col in src_year.columns:
        color = src_colors.get(col, PALETTE_CATEGORICAL[0])
        ax.fill_between(src_year.index, src_year[col],
                        alpha=0.25, color=color)
        ax.plot(src_year.index, src_year[col],
                label=col, color=color, linewidth=2.5,
                marker="o", markersize=4, markeredgecolor=BG)

    ax.set_xlabel("Filing Year")
    ax.set_ylabel("Number of Patents")
    ax.set_title("Annual Patent Filings by Source")
    ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=True))
    ax.yaxis.set_major_locator(mticker.MaxNLocator(integer=True))
    ax.legend()
    ax.grid(True, axis="y")
    fig_h.tight_layout()
    st.pyplot(fig_h, use_container_width=True)
    _dl_button(fig_h, "source_comparison.png", "dl_4h")
    plt.close(fig_h)

st.divider()

# ─────────────────────────────────────────────────────────────────────────────
# Raw data export
# ─────────────────────────────────────────────────────────────────────────────
st.subheader("Export Filtered Data")
st.caption(f"Current filter contains **{len(df)}** patents.")

export_cols = [c for c in [
    "patent_id", "title", "source", "filing_date", "grant_date",
    "applicant", "inventors", "ipc_codes", "ghg_type",
    "mitigation_mechanism", "sector", "confidence", "summary",
    "subset_tag", "validated",
] if c in df.columns]

csv_bytes = df[export_cols].to_csv(index=False).encode("utf-8")
st.download_button(
    "Download filtered patents as CSV",
    data=csv_bytes,
    file_name="uc_pars_filtered_patents.csv",
    mime="text/csv",
    key="dl_export_csv",
)
