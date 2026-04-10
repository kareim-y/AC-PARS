import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

import pandas as pd
import requests
import streamlit as st

# =========================
# Config
# =========================
DEFAULT_ENDPOINT = "https://api.uspto.gov/api/v1/patent/applications/search/download"
SAVE_DIR = Path("uspto_saved_json")
SAVE_DIR.mkdir(exist_ok=True)

st.set_page_config(page_title="USPTO Metadata Search", layout="wide")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db
import utils
utils.apply_design()

_LOGO = Path(__file__).resolve().parents[1] / "schulich-engineering.png"
if _LOGO.exists():
    st.sidebar.image(str(_LOGO), use_container_width=True)

# =========================
# Field Mapping Dictionaries
# =========================
FILTER_FIELDS = {
    "Application Type": "applicationMetaData.applicationTypeLabelName",
    "Application Status": "applicationMetaData.applicationStatusDescriptionText",
    "Status Code": "applicationMetaData.applicationStatusCode",
    "Entity Status": "applicationMetaData.entityStatusData.businessEntityStatusCategory",
    "First Inventor to File": "applicationMetaData.firstInventorToFileIndicator",
    "CPC Classification": "applicationMetaData.cpcClassificationBag",
    "Custom...": "__custom__",
}

RANGE_FILTER_FIELDS = {
    "Filing Date": "applicationMetaData.filingDate",
    "Grant Date": "applicationMetaData.grantDate",
    "Status Date": "applicationMetaData.applicationStatusDate",
    "Status Code (range)": "applicationMetaData.applicationStatusCode",
    "Confirmation Number": "applicationMetaData.applicationConfirmationNumber",
    "Custom...": "__custom__",
}

SORT_FIELDS = {
    "Filing Date": "applicationMetaData.filingDate",
    "Grant Date": "applicationMetaData.grantDate",
    "Status Date": "applicationMetaData.applicationStatusDate",
    "Status Code": "applicationMetaData.applicationStatusCode",
    "Custom...": "__custom__",
}

RESPONSE_FIELDS = {
    "Application Number": "applicationNumberText",
    "Filing Date": "applicationMetaData.filingDate",
    "Grant Date": "applicationMetaData.grantDate",
    "Patent Number": "applicationMetaData.patentNumber",
    "Application Type": "applicationMetaData.applicationTypeLabelName",
    "Application Status": "applicationMetaData.applicationStatusDescriptionText",
    "Inventors": "applicationMetaData.inventorBag",
    "First Inventor Name": "applicationMetaData.firstInventorName",
    "Invention Title": "applicationMetaData.inventionTitle",
    "First Applicant": "applicationMetaData.firstApplicantName",
    "Examiner": "applicationMetaData.examinerNameText",
    "Correspondence Address": "correspondenceAddressBag",
    "CPC Classifications": "applicationMetaData.cpcClassificationBag",
    "Publication Date": "applicationMetaData.earliestPublicationDate",
    "Publication Category": "applicationMetaData.publicationCategoryBag",
    "PCT Publication Number": "applicationMetaData.pctPublicationNumber",
    "PCT Publication Date": "applicationMetaData.pctPublicationDate",
    "All Event Data": "eventDataBag",
    "Custom...": "__custom__",
}

FACET_FIELDS = {
    "Application Type": "applicationMetaData.applicationTypeLabelName",
    "Status Code": "applicationMetaData.applicationStatusCode",
    "Entity Status": "applicationMetaData.entityStatusData.businessEntityStatusCategory",
    "Custom...": "__custom__",
}

# Suggested values for known filter fields
FILTER_VALUE_SUGGESTIONS: Dict[str, List[str]] = {
    "applicationMetaData.applicationTypeLabelName": ["Utility", "Design", "Plant", "Re-Issue", "Provisional"],
    "applicationMetaData.applicationStatusDescriptionText": [
        "Patented Case", "Docketed New Case", "Abandoned", "Published"
    ],
    "applicationMetaData.firstInventorToFileIndicator": ["Y", "N"],
    "applicationMetaData.entityStatusData.businessEntityStatusCategory": [
        "Small", "Micro", "Regular Undiscounted"
    ],
}

TEMPLATES_FILE = Path(__file__).resolve().parents[1] / "uspto_query_templates.json"


def _load_templates() -> Dict[str, Any]:
    if TEMPLATES_FILE.exists():
        try:
            return json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_templates(templates: Dict[str, Any]) -> None:
    TEMPLATES_FILE.write_text(
        json.dumps(templates, indent=2, ensure_ascii=False), encoding="utf-8"
    )


# ========
# Helpers
# ========
def safe_json_loads(text: str, fallback: Any = None) -> Any:
    text = (text or "").strip()
    if not text:
        return fallback
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return fallback


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def save_json_file(data: Any, path: Path) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def build_headers(extra_headers_text: str, api_key: str = "") -> Dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if api_key:
        headers["X-Api-Key"] = api_key
    extra_headers = safe_json_loads(extra_headers_text, fallback={})
    if isinstance(extra_headers, dict):
        for k, v in extra_headers.items():
            headers[str(k)] = str(v)
    return headers


def resolve_field(mapping: Dict[str, str], label: str, custom_key: str) -> str:
    """Return the API field name for a selectbox label, falling back to custom input."""
    if label == "Custom...":
        return st.session_state.get(custom_key, "").strip()
    return mapping.get(label, "")


def init_session_state() -> None:
    defaults: Dict[str, Any] = {
        "filters_count": 1,
        "range_filters_count": 1,
        "sort_count": 1,
        "fields_labels": [
            "Invention Title",
            "Application Number",
            "Patent Number",
            "Filing Date",
            "Grant Date",
            "First Inventor Name",
            "Inventors",
            "First Applicant",
            "Application Status",
            "CPC Classifications",
            "Application Type",
            "Publication Date",
            "Publication Category",
            "PCT Publication Number",
            "PCT Publication Date",
        ],
        "q": "applicationMetaData.applicationTypeLabelName:Utility",
        "offset": 0,
        "limit": 25,
        "format": "json",
        "last_results": None,
        "last_total": 0,
        "last_results_saved": False,
        "api_key": os.getenv("USPTO_API_KEY", ""),
        "endpoint": DEFAULT_ENDPOINT,
        "timeout_seconds": 60,
        "max_results": 5000,
        "extra_headers_text": "{}",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


# =================
# Payload builders
# =================
def build_filters() -> List[Dict[str, Any]]:
    filters_list: List[Dict[str, Any]] = []
    for i in range(st.session_state.filters_count):
        label = st.session_state.get(f"filter_name_label_{i}", "Application Status")
        field = resolve_field(FILTER_FIELDS, label, f"filter_name_custom_{i}")
        if not field:
            continue

        # Values: multiselect (known fields) or text input (custom)
        if label != "Custom..." and field in FILTER_VALUE_SUGGESTIONS:
            raw_values: List[str] = st.session_state.get(f"filter_values_multi_{i}") or []
        else:
            raw_text = st.session_state.get(f"filter_values_text_{i}", "").strip()
            raw_values = [v.strip() for v in raw_text.split(",") if v.strip()]

        if field and raw_values:
            filters_list.append({"name": field, "value": raw_values})

    return filters_list


def build_range_filters() -> List[Dict[str, Any]]:
    range_filters_list: List[Dict[str, Any]] = []
    for i in range(st.session_state.range_filters_count):
        label = st.session_state.get(f"range_field_label_{i}", "Grant Date")
        field = resolve_field(RANGE_FILTER_FIELDS, label, f"range_field_custom_{i}")
        value_from = st.session_state.get(f"range_from_{i}", "").strip()
        value_to = st.session_state.get(f"range_to_{i}", "").strip()

        if field and (value_from or value_to):
            range_filters_list.append({
                "field": field,
                "valueFrom": value_from,
                "valueTo": value_to,
            })

    return range_filters_list


def build_sort() -> List[Dict[str, str]]:
    sort_list: List[Dict[str, str]] = []
    for i in range(st.session_state.sort_count):
        label = st.session_state.get(f"sort_field_label_{i}", "Filing Date")
        field = resolve_field(SORT_FIELDS, label, f"sort_field_custom_{i}")
        order = st.session_state.get(f"sort_order_{i}", "desc")

        if field and order:
            sort_list.append({"field": field, "order": order})

    return sort_list


def build_fields() -> List[str]:
    """Build list of response fields from the multiselect."""
    labels: List[str] = st.session_state.get("fields_labels", [])
    fields_list: List[str] = []
    for label in labels:
        if label == "Custom...":
            custom = st.session_state.get("fields_custom", "").strip()
            if custom:
                fields_list.append(custom)
        else:
            api_field = RESPONSE_FIELDS.get(label, "")
            if api_field and api_field != "__custom__":
                fields_list.append(api_field)
    return fields_list


def build_payload(offset: int = 0) -> Dict[str, Any]:
    limit = int(st.session_state.get("limit", 25))
    payload: Dict[str, Any] = {
        "q": st.session_state.get("q", "").strip(),
        "filters": build_filters(),
        "rangeFilters": build_range_filters(),
        "sort": build_sort(),
        "fields": build_fields(),
        "pagination": {
            "offset": offset,
            "limit": limit,
        },
        "format": st.session_state.get("format", "json"),
    }
    return payload


CPC_FIELD = "applicationMetaData.cpcClassificationBag"


def _get_cpc_splits() -> tuple:
    """If a CPC Classification filter has multiple comma-separated values,
    return (filter_index, [codes]). Otherwise return (-1, [])."""
    for i in range(st.session_state.get("filters_count", 0)):
        label = st.session_state.get(f"filter_name_label_{i}", "")
        if label == "CPC Classification":
            raw = st.session_state.get(f"filter_values_text_{i}", "").strip()
            codes = [c.strip() for c in raw.split(",") if c.strip()]
            if len(codes) > 1:
                return i, codes
    return -1, []


def _build_payload_single_cpc(cpc_code: str, offset: int = 0) -> Dict[str, Any]:
    """Build a payload identical to build_payload() but with the CPC filter
    replaced by a single value (used for per-code runs)."""
    base = build_payload(offset=offset)
    for f in base["filters"]:
        if f.get("name") == CPC_FIELD:
            f["value"] = [cpc_code]
            break
    return base


def _fetch_paginated(
    payload_fn,
    headers: Dict[str, str],
    endpoint: str,
    page_limit: int,
    max_rec: int,
    timeout_seconds: int,
    progress_bar,
    progress_prefix: str = "",
) -> tuple:
    """
    Run a paginated USPTO search using payload_fn(offset) -> dict.
    Returns (records: list, total_available: int, error: str | None).
    """
    all_records: List[Dict[str, Any]] = []
    total_available = 0
    current_offset = int(st.session_state.get("offset", 0))
    page_num = 0

    while True:
        page_num += 1
        payload = payload_fn(current_offset)
        try:
            resp = post_to_uspto(endpoint, payload, headers, timeout_seconds)
        except requests.RequestException as exc:
            return all_records, total_available, str(exc)

        if not resp.ok:
            return all_records, total_available, f"HTTP {resp.status_code}: {resp.text[:300]}"

        try:
            rj = resp.json()
        except ValueError:
            return all_records, total_available, "Non-JSON response from API."

        records = extract_records(rj)
        if page_num == 1:
            total_available = extract_total(rj)

        all_records.extend(records)
        current_offset += len(records)

        pct = min(len(all_records) / max_rec, 0.99) if max_rec else 0.5
        progress_bar.progress(
            pct,
            text=f"{progress_prefix}Page {page_num} — {len(all_records)} records...",
        )

        if len(records) < page_limit or len(all_records) >= max_rec:
            break
        time.sleep(1)

    return all_records, total_available, None


def post_to_uspto(
    endpoint: str,
    payload: Dict[str, Any],
    headers: Dict[str, str],
    timeout_seconds: int = 60,
) -> requests.Response:
    return requests.post(
        endpoint,
        headers=headers,
        json=payload,
        timeout=timeout_seconds,
    )


def extract_records(response_json: Any) -> List[Dict[str, Any]]:
    """Extract the list of patent records from a USPTO API response."""
    if isinstance(response_json, list):
        return response_json
    if isinstance(response_json, dict):
        # Confirmed key from USPTO /search/download endpoint
        for key in ("patentdata", "patentFileWrapperDataBag", "patents", "results", "hits", "data", "body"):
            val = response_json.get(key)
            if isinstance(val, list):
                return val
            if isinstance(val, dict):
                inner = val.get("hits") or val.get("results") or val.get("data")
                if isinstance(inner, list):
                    return inner
    return []


def extract_total(response_json: Any) -> int:
    """
    Extract the total result count from a USPTO API response.
    The /search/download endpoint does not return a total count field.

    Returns 0 in that case, pagination is handled by checking page fullness.
    """
    if isinstance(response_json, dict):
        for key in ("count", "total", "totalCount", "totalResults", "totalHits"):
            val = response_json.get(key)
            if isinstance(val, int):
                return val
        hits = response_json.get("hits", {})
        if isinstance(hits, dict):
            total = hits.get("total")
            if isinstance(total, int):
                return total
            if isinstance(total, dict):
                return int(total.get("value", 0))
    return 0


def flatten_results(records: List[Dict[str, Any]]) -> pd.DataFrame:
    """Flatten nested patent records into a DataFrame."""
    if not records:
        return pd.DataFrame()
    try:
        return pd.json_normalize(records, sep=".")
    except Exception:
        return pd.DataFrame(records)


# =============
# UI — Sidebar
# ==============
init_session_state()

with st.sidebar:
    st.header("API Settings")
    endpoint = st.text_input("Endpoint", key="endpoint")
    timeout_seconds = st.number_input(
        "Timeout (seconds)", min_value=10, max_value=300, step=5, key="timeout_seconds"
    )
    max_results = st.number_input(
        "Max Results (pagination cap)", min_value=1, max_value=10000, step=25, key="max_results"
    )

    st.markdown("---")

    # Saved templates — load section
    _templates = _load_templates()
    if _templates:
        st.markdown("### Saved Templates")
        selected_tpl = st.selectbox(
            "Load template",
            options=list(_templates.keys()),
            key="load_template_select",
            label_visibility="collapsed",
        )
        tpl_col1, tpl_col2 = st.columns(2)
        with tpl_col1:
            if st.button("Load", key="load_template_btn"):
                tpl = _templates[selected_tpl]
                for k, v in tpl.items():
                    st.session_state[k] = v
                st.rerun()
        with tpl_col2:
            if st.button("Delete", key="delete_template_btn"):
                del _templates[selected_tpl]
                _save_templates(_templates)
                st.rerun()
        st.markdown("---")

    st.markdown("### Authentication")
    api_key = st.text_input(
        "USPTO API Key",
        type="password",
        key="api_key",
        help="Required as of ~March 2026. Register free at developer.uspto.gov. Shared with the Bulk Download page.",
    )

    # Payload preview (collapsed by default)
    with st.expander("Payload Preview (debug)", expanded=False):
        preview_payload = build_payload()
        st.json(preview_payload)
        st.download_button(
            "Download Payload JSON",
            data=json.dumps(preview_payload, indent=2, ensure_ascii=False),
            file_name="payload.json",
            mime="application/json",
        )


# =================
# UI — Main Form (full width)
# =================
utils.page_header(
    "USPTO Metadata Search",
    subtitle="Build and execute patent application queries against the USPTO Open Data Portal API.",
    stage="Stage 1A",
)

if not api_key:
    st.warning(
        "**USPTO API key required.** The API now returns 403 without authentication. "
        "Register for a free key at [developer.uspto.gov](https://developer.uspto.gov) "
        "and enter it in the sidebar under **Authentication**.",
        icon="⚠️",
    )

# Query
st.subheader("Query")
st.text_input(
    "q",
    key="q",
    help='Supports boolean operators, wildcards (*), and exact phrases ("..."). '
         'Examples: "methane reduction", applicationMetaData.filingDate:[2020-01-01 TO 2024-12-31]',
)

st.divider()

# Filters
st.subheader("Filters")
fc1, fc2 = st.columns(2)
with fc1:
    if st.button("Add Filter"):
        st.session_state.filters_count += 1
with fc2:
    if st.button("Remove Filter") and st.session_state.filters_count > 0:
        st.session_state.filters_count -= 1

for i in range(st.session_state.filters_count):
    st.markdown(f"**Filter {i + 1}**")
    col_name, col_val = st.columns([1, 1])

    with col_name:
        label_options = list(FILTER_FIELDS.keys())
        default_label = "Application Status" if i == 0 else label_options[0]
        selected_label = st.selectbox(
            f"Filter Field {i + 1}",
            options=label_options,
            index=label_options.index(default_label) if default_label in label_options else 0,
            key=f"filter_name_label_{i}",
        )
        if selected_label == "Custom...":
            st.text_input(
                f"Custom Field Name {i + 1}",
                key=f"filter_name_custom_{i}",
                placeholder="e.g. applicationMetaData.examinerNameText",
            )

    with col_val:
        api_field = FILTER_FIELDS.get(selected_label, "")
        if selected_label != "Custom..." and api_field in FILTER_VALUE_SUGGESTIONS:
            suggestions = FILTER_VALUE_SUGGESTIONS[api_field]
            default_selection = [suggestions[0]] if i == 0 else []
            st.multiselect(
                f"Filter Values {i + 1}",
                options=suggestions,
                default=default_selection,
                key=f"filter_values_multi_{i}",
            )
        else:
            default_val = "Patented Case" if i == 0 and selected_label == "Application Status" else ""
            st.text_input(
                f"Filter Values {i + 1} (comma-separated)",
                key=f"filter_values_text_{i}",
                value=default_val,
                placeholder="value1, value2, ...",
            )

st.divider()

# Range Filters
st.subheader("Range Filters")
rc1, rc2 = st.columns(2)
with rc1:
    if st.button("Add Range Filter"):
        st.session_state.range_filters_count += 1
with rc2:
    if st.button("Remove Range Filter") and st.session_state.range_filters_count > 0:
        st.session_state.range_filters_count -= 1

for i in range(st.session_state.range_filters_count):
    st.markdown(f"**Range Filter {i + 1}**")
    rfc1, rfc2, rfc3 = st.columns([1.2, 1, 1])

    with rfc1:
        range_label_options = list(RANGE_FILTER_FIELDS.keys())
        default_range_label = "Grant Date" if i == 0 else range_label_options[0]
        selected_range_label = st.selectbox(
            f"Range Field {i + 1}",
            options=range_label_options,
            index=range_label_options.index(default_range_label)
            if default_range_label in range_label_options else 0,
            key=f"range_field_label_{i}",
        )
        if selected_range_label == "Custom...":
            st.text_input(
                f"Custom Range Field {i + 1}",
                key=f"range_field_custom_{i}",
                placeholder="e.g. applicationMetaData.filingDate",
            )

    with rfc2:
        st.text_input(
            f"From {i + 1}",
            key=f"range_from_{i}",
            value="2010-01-01" if i == 0 else "",
            placeholder="YYYY-MM-DD",
        )
    with rfc3:
        st.text_input(
            f"To {i + 1}",
            key=f"range_to_{i}",
            value="2025-12-31" if i == 0 else "",
            placeholder="YYYY-MM-DD",
        )

st.divider()

# Sort
st.subheader("Sort")
sc1, sc2 = st.columns(2)
with sc1:
    if st.button("Add Sort"):
        st.session_state.sort_count += 1
with sc2:
    if st.button("Remove Sort") and st.session_state.sort_count > 0:
        st.session_state.sort_count -= 1

for i in range(st.session_state.sort_count):
    sfc1, sfc2 = st.columns([1.5, 1])
    with sfc1:
        sort_label_options = list(SORT_FIELDS.keys())
        default_sort_label = "Filing Date" if i == 0 else sort_label_options[0]
        selected_sort_label = st.selectbox(
            f"Sort Field {i + 1}",
            options=sort_label_options,
            index=sort_label_options.index(default_sort_label)
            if default_sort_label in sort_label_options else 0,
            key=f"sort_field_label_{i}",
        )
        if selected_sort_label == "Custom...":
            st.text_input(
                f"Custom Sort Field {i + 1}",
                key=f"sort_field_custom_{i}",
                placeholder="e.g. applicationMetaData.grantDate",
            )
    with sfc2:
        st.selectbox(
            f"Sort Order {i + 1}",
            options=["asc", "desc"],
            key=f"sort_order_{i}",
            index=1 if i == 0 else 0,
        )

st.divider()

# Response Fields
st.subheader("Response Fields")
field_label_options = [k for k in RESPONSE_FIELDS.keys() if k != "Custom..."]
st.multiselect(
    "Select fields to include in response",
    options=field_label_options,
    key="fields_labels",
    help="Controls which fields are returned by the API.",
)
if "Custom..." in st.session_state.get("fields_labels", []):
    st.text_input(
        "Custom Field(s) (comma-separated)",
        key="fields_custom",
        placeholder="e.g. *Date*, *Continuity*",
    )

st.divider()

# ---- Pagination ----
st.subheader("Pagination")
pg1, pg2 = st.columns(2)
with pg1:
    st.number_input("Offset (starting record)", min_value=0, step=1, key="offset")
with pg2:
    st.number_input("Limit (per page)", min_value=1, max_value=200, step=1, key="limit")

st.selectbox("Format", options=["json"], key="format")

st.divider()

# ======
# Run Search  +  Save as Template
# ======
run_col, save_col, spacer_col = st.columns([2, 2, 4])
with run_col:
    run_request = st.button("Run USPTO Search", type="primary")
with save_col:
    save_tpl_clicked = st.button("Save as Template", key="save_template_btn")

if save_tpl_clicked:
    tpl_name = st.session_state.get("q", "").strip()[:40] or "Unnamed"
    # Snapshot the current form state (query, filters, range filters, sort, fields, pagination)
    snapshot: Dict[str, Any] = {"q": st.session_state.get("q", "")}
    for k in (
        "filters_count", "range_filters_count", "sort_count",
        "fields_labels", "offset", "limit",
    ):
        snapshot[k] = st.session_state.get(k)
    for i in range(st.session_state.get("filters_count", 0)):
        for suffix in (f"filter_name_label_{i}", f"filter_name_custom_{i}",
                       f"filter_values_multi_{i}", f"filter_values_text_{i}"):
            if suffix in st.session_state:
                snapshot[suffix] = st.session_state[suffix]
    for i in range(st.session_state.get("range_filters_count", 0)):
        for suffix in (f"range_field_label_{i}", f"range_field_custom_{i}",
                       f"range_from_{i}", f"range_to_{i}"):
            if suffix in st.session_state:
                snapshot[suffix] = st.session_state[suffix]
    for i in range(st.session_state.get("sort_count", 0)):
        for suffix in (f"sort_field_label_{i}", f"sort_field_custom_{i}", f"sort_order_{i}"):
            if suffix in st.session_state:
                snapshot[suffix] = st.session_state[suffix]

    # Prompt for a name via a text input that appears inline
    st.session_state["_pending_template"] = snapshot
    st.session_state["_pending_template_default_name"] = tpl_name

if st.session_state.get("_pending_template"):
    with st.form("save_template_form"):
        tpl_name_input = st.text_input(
            "Template name",
            value=st.session_state.get("_pending_template_default_name", ""),
            placeholder="e.g. Methane Reduction 2024",
        )
        submitted = st.form_submit_button("Confirm Save")
        if submitted and tpl_name_input.strip():
            templates = _load_templates()
            templates[tpl_name_input.strip()] = st.session_state["_pending_template"]
            _save_templates(templates)
            st.session_state.pop("_pending_template", None)
            st.session_state.pop("_pending_template_default_name", None)
            st.success(f"Template **{tpl_name_input.strip()}** saved.")
            st.rerun()

if run_request:
    headers   = build_headers("{}", api_key=api_key)
    stamp     = now_stamp()
    page_limit = int(st.session_state.get("limit", 25))
    max_rec    = int(max_results)
    timeout_s  = int(timeout_seconds)

    save_json_file(build_payload(), SAVE_DIR / f"{stamp}_payload.json")

    progress_bar = st.progress(0, text="Sending request…")

    cpc_filter_idx, cpc_codes = _get_cpc_splits()
    all_records: List[Dict[str, Any]] = []
    per_cpc_counts: Dict[str, int] = {}

    if cpc_codes:
        # ── Multi-CPC mode: one run per code ──────────────────────────────
        st.info(
            f"**{len(cpc_codes)} CPC codes detected** — running a separate search "
            f"for each: `{'`, `'.join(cpc_codes)}`"
        )
        seen_ids: set = set()

        for idx, code in enumerate(cpc_codes):
            progress_bar.progress(
                idx / len(cpc_codes),
                text=f"Running CPC {code} ({idx + 1}/{len(cpc_codes)})…",
            )
            records, _, err = _fetch_paginated(
                payload_fn=lambda off, c=code: _build_payload_single_cpc(c, offset=off),
                headers=headers,
                endpoint=endpoint,
                page_limit=page_limit,
                max_rec=max_rec,
                timeout_seconds=timeout_s,
                progress_bar=progress_bar,
                progress_prefix=f"[{code}] ",
            )
            if err:
                st.warning(f"CPC `{code}` — search error: {err}")
            # Deduplicate by applicationNumberText
            new_records = []
            for rec in records:
                pid = rec.get("applicationNumberText") or rec.get("patent_id") or id(rec)
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    new_records.append(rec)
            per_cpc_counts[code] = len(new_records)
            all_records.extend(new_records)

        progress_bar.progress(1.0, text="All CPC runs complete.")

        # Per-code breakdown
        st.markdown("**Results per CPC code (unique patents after deduplication):**")
        cols = st.columns(len(cpc_codes))
        for col, (code, cnt) in zip(cols, per_cpc_counts.items()):
            col.metric(f"`{code}`", cnt)

    else:
        # ── Standard single run ───────────────────────────────────────────
        records, total_available, err = _fetch_paginated(
            payload_fn=build_payload,
            headers=headers,
            endpoint=endpoint,
            page_limit=page_limit,
            max_rec=max_rec,
            timeout_seconds=timeout_s,
            progress_bar=progress_bar,
        )
        if err:
            progress_bar.empty()
            st.error(err)
            st.stop()
        all_records = records
        progress_bar.progress(1.0, text="Done.")
        total_str = f" of {total_available} available" if total_available else ""
        st.success(f"Retrieved **{len(all_records)}** records{total_str}.")

    # ── Save & display results ─────────────────────────────────────────────
    if all_records:
        consolidated = {"fetched": len(all_records), "records": all_records}
        response_path = SAVE_DIR / f"{stamp}_response.json"
        save_json_file(consolidated, response_path)
        st.session_state["last_results"] = all_records
        st.session_state["last_total"]   = len(all_records)
        st.session_state["last_results_saved"] = False

        df = flatten_results(all_records)
        st.subheader("Results Preview")
        st.dataframe(df, use_container_width=True)

        act_col1, act_col2 = st.columns(2)
        with act_col1:
            st.download_button(
                "Download Results as CSV",
                data=df.to_csv(index=False).encode("utf-8"),
                file_name=f"{stamp}_results.csv",
                mime="text/csv",
            )
        with act_col2:
            if st.session_state.get("last_results_saved"):
                st.success("Saved to database.")
            else:
                if st.button("Save Metadata to Database", type="primary", key="save_db_fresh"):
                    try:
                        db.init_db()
                        n = db.insert_metadata(all_records, source="USPTO")
                        st.session_state["last_results_saved"] = True
                        st.success(f"Saved **{n}** patent records to the database.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Database write failed: {exc}")
    else:
        st.info("No records returned. Try adjusting your query or filters.")

# Show previous results if available
elif st.session_state.get("last_results"):
    st.subheader("Previous Results")
    prev_records = st.session_state["last_results"]
    df = flatten_results(prev_records)
    st.caption(
        f"{len(prev_records)} records loaded "
        f"(total available: {st.session_state.get('last_total', '?')})"
    )
    st.dataframe(df, use_container_width=True)

    prev_col1, prev_col2 = st.columns(2)

    with prev_col1:
        csv_bytes = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "Download Results as CSV",
            data=csv_bytes,
            file_name="results.csv",
            mime="text/csv",
        )

    with prev_col2:
        if st.session_state.get("last_results_saved"):
            st.success("Saved to database.")
        else:
            if st.button("Save Metadata to Database", type="primary", key="save_db_prev"):
                try:
                    db.init_db()
                    n = db.insert_metadata(prev_records, source="USPTO")
                    st.session_state["last_results_saved"] = True
                    st.success(f"Saved **{n}** patent records to the database.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Database write failed: {exc}")
