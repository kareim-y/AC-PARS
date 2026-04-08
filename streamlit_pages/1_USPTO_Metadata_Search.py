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

# Pre-built GHG query templates
GHG_TEMPLATES: Dict[str, Optional[str]] = {
    "Custom": None,
    "Methane Reduction": "methane reduction OR methane abatement OR methane mitigation",
    "Carbon Capture": "carbon capture OR CO2 capture OR carbon sequestration",
    "Fugitive Emissions": "fugitive emissions OR leak detection OR LDAR",
    "GHG General": "greenhouse gas OR GHG mitigation OR emission reduction",
}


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
        "ghg_template": "Custom",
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
    st.markdown("### GHG Query Templates")
    template_choice = st.selectbox(
        "Load Template",
        options=list(GHG_TEMPLATES.keys()),
        key="ghg_template",
    )
    if template_choice != "Custom" and st.button("Apply Template"):
        q_val = GHG_TEMPLATES[template_choice]
        if q_val:
            st.session_state["q"] = q_val
            st.rerun()

    st.markdown("---")
    st.markdown("### Authentication")
    api_key = st.text_input(
        "USPTO API Key",
        type="password",
        key="api_key",
        help="Required as of ~March 2026. Register free at developer.uspto.gov. Shared with the Bulk Download page.",
    )

    st.markdown("### Additional Headers (optional)")
    extra_headers_text = st.text_area(
        "Headers JSON",
        height=80,
        key="extra_headers_text",
        help='Extra headers as JSON, e.g. {"X-Custom-Header": "value"}',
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
# Run Search
# ======
run_request = st.button("Run USPTO Search", type="primary")

if run_request:
    headers = build_headers(extra_headers_text, api_key=api_key)
    stamp = now_stamp()
    initial_payload = build_payload(offset=int(st.session_state.get("offset", 0)))

    payload_path = SAVE_DIR / f"{stamp}_payload.json"
    save_json_file(initial_payload, payload_path)

    all_records: List[Dict[str, Any]] = []
    total_available = 0
    page_limit = int(st.session_state.get("limit", 25))
    max_rec = int(max_results)
    current_offset = int(st.session_state.get("offset", 0))
    fetch_error: Optional[str] = None

    progress_bar = st.progress(0, text="Sending request...")
    status_text = st.empty()

    try:
        # First request
        payload = build_payload(offset=current_offset)
        response = post_to_uspto(
            endpoint=endpoint,
            payload=payload,
            headers=headers,
            timeout_seconds=int(timeout_seconds),
        )

        meta = {
            "timestamp": stamp,
            "endpoint": endpoint,
            "status_code": response.status_code,
            "ok": response.ok,
            "headers_sent": {k: v for k, v in headers.items() if k != "X-Api-Key"},
            "response_headers": dict(response.headers),
        }
        meta_path = SAVE_DIR / f"{stamp}_meta.json"
        save_json_file(meta, meta_path)

        if not response.ok:
            st.error(f"HTTP {response.status_code}: {response.text[:500]}")
        else:
            try:
                response_json = response.json()
            except ValueError:
                response_json = None

            if response_json is None:
                st.warning("Response was not valid JSON.")
                st.text_area("Raw Response", response.text, height=200)
            else:
                records = extract_records(response_json)
                total_available = extract_total(response_json)  # may be 0 if API doesn't return it
                all_records.extend(records)
                current_offset += len(records)
                page_num = 1

                progress_bar.progress(
                    0.1,
                    text=f"Page {page_num} — {len(all_records)} records retrieved...",
                )

                # Paginate: continue while the page was full AND we're under the cap
                # (USPTO /search/download doesn't return a total count, so we infer
                #  "more pages exist" by whether the last page was a full page)
                while len(records) == page_limit and len(all_records) < max_rec:
                    time.sleep(1)  # rate limit
                    page_num += 1
                    next_payload = build_payload(offset=current_offset)
                    next_response = post_to_uspto(
                        endpoint=endpoint,
                        payload=next_payload,
                        headers=headers,
                        timeout_seconds=int(timeout_seconds),
                    )
                    if not next_response.ok:
                        status_text.warning(
                            f"Pagination stopped at page {page_num}: HTTP {next_response.status_code}"
                        )
                        break
                    try:
                        next_json = next_response.json()
                    except ValueError:
                        status_text.warning("Non-JSON response during pagination, stopping.")
                        break

                    records = extract_records(next_json)
                    if not records:
                        break
                    all_records.extend(records)
                    current_offset += len(records)

                    progress_bar.progress(
                        min(len(all_records) / max_rec, 0.99),
                        text=f"Page {page_num} — {len(all_records)} records retrieved...",
                    )

                progress_bar.progress(1.0, text="Done.")

                # Save consolidated response
                consolidated = {
                    "totalAvailable": total_available,
                    "fetched": len(all_records),
                    "records": all_records,
                }
                response_path = SAVE_DIR / f"{stamp}_response.json"
                save_json_file(consolidated, response_path)
                st.session_state["last_results"] = all_records
                st.session_state["last_total"] = total_available
                st.session_state["last_results_saved"] = False

                total_str = f" of {total_available} available" if total_available else ""
                st.success(
                    f"Retrieved {len(all_records)} records{total_str}. "
                    f"Saved to `{response_path.name}`."
                )

                # DataFrame preview
                if all_records:
                    df = flatten_results(all_records)
                    st.subheader("Results Preview")
                    st.dataframe(df, use_container_width=True)

                    act_col1, act_col2 = st.columns(2)

                    with act_col1:
                        csv_bytes = df.to_csv(index=False).encode("utf-8")
                        st.download_button(
                            "Download Results as CSV",
                            data=csv_bytes,
                            file_name=f"{stamp}_results.csv",
                            mime="text/csv",
                        )

                    with act_col2:
                        if st.session_state.get("last_results_saved"):
                            st.success(f"Saved to database.")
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

    except requests.RequestException as e:
        progress_bar.empty()
        st.error(f"Request failed: {e}")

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
