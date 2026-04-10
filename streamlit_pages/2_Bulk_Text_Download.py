"""
streamlit_pages/2_Bulk_Text_Download.py — Stage 1B

Downloads weekly USPTO patent application XML bulk files, parses them for
patents matching a user-supplied target list, extracts full text
(abstract, description, claims), and saves results to the database.

File listing API:
  GET https://api.uspto.gov/api/v1/datasets/products/appxml
      ?fileDataFromDate=YYYY-MM-DD&fileDataToDate=YYYY-MM-DD&includeFiles=true
  Headers: x-api-key

File sizes: ~120–215 MB each (weekly ZIPs published Thursdays)
"""

import json
import os
import re
import sys
import tempfile
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

# ====
# Config
# ====
LISTING_ENDPOINT = "https://api.uspto.gov/api/v1/datasets/products/appxml"
SAVE_DIR = Path("uspto_saved_json")
DOWNLOAD_TIMEOUT = 600   # 10 min per file
PARSE_CHUNK = 50_000     # progress callback interval (fragments)

st.set_page_config(page_title="Bulk Text Download", layout="wide")

import utils
utils.apply_design()

_LOGO = Path(__file__).resolve().parents[1] / "schulich-engineering.png"
if _LOGO.exists():
    st.sidebar.image(str(_LOGO), use_container_width=True)


# ============
# Helpers — API
# ============
def api_headers(api_key: str) -> Dict[str, str]:
    h = {"Accept": "application/json", "Content-Type": "application/json"}
    if api_key:
        h["x-api-key"] = api_key
    return h


def fetch_file_listing(api_key: str, date_from: str, date_to: str) -> List[Dict[str, Any]]:
    """
    Return a deduplicated, newest-first list of data ZIP files for the given
    date range. 
    e.g. When both ipa260101.zip and ipa260101_r1.zip exist for the
    same date, only the latest revision is kept.
    """
    url = (
        f"{LISTING_ENDPOINT}"
        f"?fileDataFromDate={date_from}&fileDataToDate={date_to}&includeFiles=true"
    )
    resp = requests.get(url, headers=api_headers(api_key), timeout=30)
    resp.raise_for_status()

    products = resp.json().get("bulkDataProductBag", [])
    if not products:
        return []

    file_bag = products[0].get("productFileBag", {})
    all_files: List[Dict[str, Any]] = (
        file_bag.get("fileDataBag", []) if isinstance(file_bag, dict) else file_bag
    )

    # Keep only data ZIPs
    data_files = [f for f in all_files if f.get("fileTypeText") == "Data"]

    # Deduplicate: keep latest revision per date
    by_date: Dict[str, Dict[str, Any]] = {}
    for f in data_files:
        d = f.get("fileDataFromDate", "")
        existing = by_date.get(d)
        if existing is None:
            by_date[d] = f
        elif "_r" in f.get("fileName", "") or f.get("fileReleaseDate", "") > existing.get("fileReleaseDate", ""):
            by_date[d] = f

    return sorted(by_date.values(), key=lambda x: x.get("fileDataFromDate", ""), reverse=True)


# ===============
# Helpers — Date targeting
# ===============
def date_to_thursday(d: date) -> date:
    """Round a date back to the most recent Thursday (USPTO publishes on Thursdays)."""
    days_back = (d.weekday() - 3) % 7   # Thursday = weekday 3
    return d - timedelta(days=days_back)


def filing_date_to_pub_thursday(filing_date: date) -> date:
    """
    Approximate USPTO publication Thursday for an application filing date.
    Applications are published ~18 months (546 days) after filing.
    """
    pub_approx = filing_date + timedelta(days=546)
    return date_to_thursday(pub_approx)


def extract_targets_from_records(
    records: List[Dict[str, Any]],
    date_field: str,
) -> Tuple[Set[str], List[date]]:
    """
    Extract application numbers and target publication Thursdays from a list
    of Stage 1A patent records.

    date_field: dot-separated path into the record, e.g.
      "applicationMetaData.filingDate" or "applicationMetaData.grantDate"

    Returns:
      app_numbers: set of application number strings (original + lstripped)
      thursdays: sorted list of target Thursday dates
    """
    app_numbers: Set[str] = set()
    thursdays: Set[date] = set()
    parts = date_field.split(".")

    for rec in records:
        # Application number
        app_num = rec.get("applicationNumberText") or rec.get("patent_id")
        if app_num:
            s = str(app_num).strip()
            app_numbers.add(s)
            app_numbers.add(s.lstrip("0"))

        # Date for bulk file targeting
        val: Any = rec
        for p in parts:
            val = val.get(p) if isinstance(val, dict) else None
        if not val or not isinstance(val, str):
            continue
        try:
            d = datetime.strptime(val[:10], "%Y-%m-%d").date()
        except ValueError:
            continue

        # Use the Thursday of the publication week directly (earliestPublicationDate)
        thursdays.add(date_to_thursday(d))
        # if "filing" in date_field.lower():
        #     thursdays.add(filing_date_to_pub_thursday(d))
        # else:
        #     # publicationDate or grantDate — use the Thursday of that week directly
        #     thursdays.add(date_to_thursday(d))

    return app_numbers, sorted(thursdays)


# ==========
# Helpers — Saved JSON loader
# ==========
def list_saved_response_files() -> List[Path]:
    """Return all *_response.json files in the save directory, newest first."""
    if not SAVE_DIR.exists():
        return []
    return sorted(SAVE_DIR.glob("*_response.json"), reverse=True)


def load_records_from_response_json(path: Path) -> List[Dict[str, Any]]:
    """Load patent records from a saved page 1 response JSON file."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    # Handle both the consolidated format (with "records" key) and raw API format
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("records", "patentdata", "patents", "results"):
            val = data.get(key)
            if isinstance(val, list):
                return val
    return []


# =======
# Helpers — XML parsing
# =======
def fmt_size(n_bytes: int) -> str:
    return f"{n_bytes / 1_048_576:.1f} MB"


def get_text(element: Any) -> str:
    return " ".join(element.itertext()).strip()


def _build_fallback_lookups(
    loaded_records: List[Dict[str, Any]],
) -> Tuple[Dict[str, str], Dict[str, str]]:
    """
    Build case-insensitive lookup dicts from page 1 records for fallback matching.

    Returns:
      title_to_appnum: {lower-cased title -> application number}
      applicant_to_appnum: {lower-cased first applicant name -> application number}
    """
    title_to_appnum: Dict[str, str] = {}
    applicant_to_appnum: Dict[str, str] = {}
    for rec in loaded_records:
        app_num = str(rec.get("applicationNumberText") or rec.get("patent_id") or "").strip()
        if not app_num:
            continue
        meta = rec.get("applicationMetaData") or {}
        title = (meta.get("inventionTitle") or "").strip()
        if title:
            title_to_appnum[title.lower()] = app_num
        applicant = (meta.get("firstApplicantName") or "").strip()
        if applicant:
            applicant_to_appnum[applicant.lower()] = app_num
    return title_to_appnum, applicant_to_appnum


# XPaths to try when looking for the application number in the XML document
_APP_NUM_XPATHS = [
    ".//application-reference/document-id/doc-number",
    ".//us-bibliographic-data-application/application-reference/document-id/doc-number",
    ".//publication-reference/document-id/doc-number",
    ".//applicationNumberText",
    ".//doc-number",  # broad fallback
]

# XPaths for applicant org/person name
_APPLICANT_XPATHS = [
    ".//us-applicants/us-applicant/addressbook/orgname",
    ".//applicants/applicant/addressbook/orgname",
    ".//us-applicants/us-applicant/addressbook/last-name",
    ".//applicants/applicant/addressbook/last-name",
]


def parse_zip_for_targets(
    zip_path: Path,
    target_set: Set[str],
    loaded_records: Optional[List[Dict[str, Any]]] = None,
    progress_cb=None,
) -> Dict[str, Dict[str, str]]:
    """
    Parse a USPTO bulk XML ZIP and extract full text for patents that match
    the target list.  Matching is attempted in this order:
      1. Application number via multiple XPaths
      2. Invention title fallback (case-insensitive)
      3. First applicant name fallback (case-insensitive)

    Args:
      zip_path: path to the downloaded ZIP file
      target_set: set of application number strings (padded and unpadded)
      loaded_records: Stage 1A records used to build title/applicant lookups
      progress_cb: optional callable(idx, total) for progress reporting

    Returns: {app_number: {abstract, description, claims, title}}
    """
    try:
        from lxml import etree as ET
    except ImportError:
        import xml.etree.ElementTree as ET  # type: ignore

    results: Dict[str, Dict[str, str]] = {}
    title_to_appnum, applicant_to_appnum = _build_fallback_lookups(loaded_records or [])

    with zipfile.ZipFile(zip_path, "r") as zf:
        xml_names = [n for n in zf.namelist() if n.lower().endswith(".xml")]
        if not xml_names:
            return results

        for xml_name in xml_names:
            with zf.open(xml_name) as raw:
                content: bytes = raw.read()

            fragments = re.split(rb"(?=<\?xml)", content)
            total = len(fragments)

            for idx, frag in enumerate(fragments):
                if b"<us-patent-application" not in frag:
                    continue
                if progress_cb and idx % PARSE_CHUNK == 0:
                    progress_cb(idx, total)
                try:
                    root = ET.fromstring(frag)
                except Exception:
                    continue

                matched_key: Optional[str] = None

                # 1. Try application number via multiple XPaths
                for xpath in _APP_NUM_XPATHS:
                    el = root.find(xpath)
                    if el is not None and el.text:
                        raw_num = el.text.strip()
                        if raw_num in target_set:
                            matched_key = raw_num
                            break
                        stripped = raw_num.lstrip("0")
                        if stripped in target_set:
                            matched_key = stripped
                            break

                # 2. Fallback: invention title
                if matched_key is None and title_to_appnum:
                    title_el = root.find(".//invention-title")
                    if title_el is not None:
                        xml_title = get_text(title_el).lower()
                        if xml_title and xml_title in title_to_appnum:
                            matched_key = title_to_appnum[xml_title]

                # 3. Fallback: first applicant name 
                if matched_key is None and applicant_to_appnum:
                    for axpath in _APPLICANT_XPATHS:
                        app_el = root.find(axpath)
                        if app_el is not None and app_el.text:
                            xml_applicant = app_el.text.strip().lower()
                            if xml_applicant and xml_applicant in applicant_to_appnum:
                                matched_key = applicant_to_appnum[xml_applicant]
                                break

                if matched_key is None:
                    continue

                # Extract full text 
                title_el = root.find(".//invention-title")
                abstract_el = root.find(".//abstract")
                desc_el = root.find(".//description")
                claims_el = root.find(".//claims")

                results[matched_key] = {
                    "title":       get_text(title_el)    if title_el    is not None else "",
                    "abstract":    get_text(abstract_el) if abstract_el is not None else "",
                    "description": get_text(desc_el)     if desc_el     is not None else "",
                    "claims":      get_text(claims_el)   if claims_el   is not None else "",
                }

    return results


def download_file_streaming(
    url: str, api_key: str, dest: Path, progress_bar, file_size: int
) -> None:
    headers = api_headers(api_key)
    with requests.get(url, headers=headers, stream=True, timeout=DOWNLOAD_TIMEOUT) as r:
        r.raise_for_status()
        downloaded = 0
        with open(dest, "wb") as f:
            for chunk in r.iter_content(chunk_size=1_048_576):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    if file_size > 0:
                        progress_bar.progress(
                            min(downloaded / file_size, 1.0),
                            text=f"Downloading… {fmt_size(downloaded)} / {fmt_size(file_size)}",
                        )


# ==========
# Session state
# ==========
def init_state() -> None:
    defaults = {
        "bulk_file_listing": [],
        "bulk_selected_files": [],
        "bulk_target_ids": set(),
        "bulk_target_thursdays": [],
        "bulk_loaded_records": [],
        "bulk_results": {},
        "api_key": os.getenv("USPTO_API_KEY", ""),
        "bulk_target_source": "Saved response JSON (from page 1)",
        "bulk_file_mode": "Auto — only fetch the detected weekly files",
        "bulk_date_from": date.today() - timedelta(days=90),
        "bulk_date_to": date.today(),
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


init_state()
db.init_db()

# =======
# Sidebar
# =======
with st.sidebar:
    st.header("Authentication")
    api_key: str = st.text_input(
        "USPTO API Key",
        type="password",
        key="api_key",
        help="Same key used on the Metadata Search page.",
    )
    if not api_key:
        st.warning("API key required.")

    st.markdown("---")
    st.markdown("### Database")
    s = db.stats()
    st.metric("Total patents in DB", s["total"])
    st.metric("With full text", s["with_full_text"])
    st.metric("Classified", s["classified"])

# =======
# Main UI
# =======
utils.page_header(
    "Bulk Text Download",
    subtitle=(
        "Load Stage 1A results, identify the correct weekly bulk XML files, "
        "download and parse only matched patents, save full text to the database."
    ),
    stage="Stage 1B",
)

st.divider()

# Step 1: Load target application numbers
st.subheader("Step 1 — Load Target Application Numbers")

target_source = st.radio(
    "Source",
    [
        "Saved response JSON (from page 1)",
        "Current session results",
        "Metadata-only patents from database",
        "Enter manually",
    ],
    horizontal=True,
    key="bulk_target_source",
)

loaded_records: List[Dict[str, Any]] = []
target_ids: Set[str] = set()
date_field_used: str = ""

# ── Saved response JSON ──
if target_source == "Saved response JSON (from page 1)":
    response_files = list_saved_response_files()
    if not response_files:
        st.warning(f"No `*_response.json` files found in `{SAVE_DIR}/`. Run a metadata search first.")
    else:
        file_labels = [f.name for f in response_files]
        chosen_label = st.selectbox(
            "Select saved response file",
            options=file_labels,
            help="Files are listed newest first.",
        )
        chosen_path = SAVE_DIR / chosen_label

        if st.button("Load File"):
            recs = load_records_from_response_json(chosen_path)
            st.session_state["bulk_loaded_records"] = recs
            st.success(f"Loaded **{len(recs)}** records from `{chosen_label}`.")

        loaded_records = st.session_state.get("bulk_loaded_records", [])
        if loaded_records:
            # Always use earliestPublicationDate to target bulk files
            sample = loaded_records[0]
            meta = sample.get("applicationMetaData", {}) or {}

            if meta.get("earliestPublicationDate"):
                date_field_used = "applicationMetaData.earliestPublicationDate"
                st.caption("Using **Earliest Publication Date** to target weekly bulk files.")
            else:
                st.warning(
                    "No `earliestPublicationDate` found in these records. "
                    "Files will need to be selected manually in Step 2."
                )

            # -- Other date targeting methods commented out --
            # if meta.get("grantDate"):
            #     available_date_fields["Grant Date → Thursday of that week"] = \
            #         "applicationMetaData.grantDate"
            # if meta.get("filingDate"):
            #     available_date_fields["Filing Date → approx. publication (+18 months)"] = \
            #         "applicationMetaData.filingDate"

            # Extract app numbers now
            for rec in loaded_records:
                app_num = rec.get("applicationNumberText") or rec.get("patent_id")
                if app_num:
                    s = str(app_num).strip()
                    target_ids.add(s)
                    target_ids.add(s.lstrip("0"))

            st.info(f"**{len(loaded_records)}** records → **{len(target_ids)}** unique application IDs.")

# Session results
elif target_source == "Current session results":
    last_results = st.session_state.get("last_results") or []
    if last_results:
        loaded_records = last_results
        meta0 = (last_results[0].get("applicationMetaData") or {})

        # Always use earliestPublicationDate to target bulk files
        if meta0.get("earliestPublicationDate"):
            date_field_used = "applicationMetaData.earliestPublicationDate"
            st.caption("Using **Earliest Publication Date** to target weekly bulk files.")
        else:
            st.warning(
                "No `earliestPublicationDate` found in session results. "
                "Files will need to be selected manually in Step 2."
            )

        # if meta0.get("grantDate"):
        #     available["Grant Date → Thursday of that week"] = "applicationMetaData.grantDate"
        # if meta0.get("filingDate"):
        #     available["Filing Date → approx. publication (+18 months)"] = "applicationMetaData.filingDate"
        for rec in last_results:
            app_num = rec.get("applicationNumberText") or rec.get("patent_id")
            if app_num:
                s = str(app_num).strip()
                target_ids.add(s)
                target_ids.add(s.lstrip("0"))
        st.success(f"Loaded **{len(last_results)}** records from session → **{len(target_ids)}** unique IDs.")
    else:
        st.warning("No results in session. Run a metadata search on the USPTO Metadata Search page first.")

# Metadata-only patents from database
elif target_source == "Metadata-only patents from database":
    with db.get_connection() as _conn:
        _rows = _conn.execute("""
            SELECT patent_id, filing_date, grant_date
            FROM patents
            WHERE source = 'USPTO'
              AND (abstract IS NULL OR abstract = '')
        """).fetchall()

    if not _rows:
        st.warning(
            "No USPTO metadata-only patents found in the database. "
            "Run a USPTO Metadata Search (page 1) first, then return here."
        )
    else:
        st.success(
            f"Found **{len(_rows)}** USPTO patent(s) in the database with no full text yet."
        )

        # Build target ID set
        for _r in _rows:
            _pid = str(_r["patent_id"]).strip()
            target_ids.add(_pid)
            target_ids.add(_pid.lstrip("0"))

        # Derive target Thursdays from grant_date (preferred) or filing_date
        _thursdays_set: Set[date] = set()
        _no_date = 0
        for _r in _rows:
            _date_val = _r["grant_date"] or _r["filing_date"]
            if _date_val:
                try:
                    _d = datetime.strptime(str(_date_val)[:10], "%Y-%m-%d").date()
                    _thursdays_set.add(date_to_thursday(_d))
                except ValueError:
                    _no_date += 1
            else:
                _no_date += 1

        if _thursdays_set:
            st.session_state["bulk_target_thursdays"] = sorted(_thursdays_set)
            date_field_used = "__db_metadata__"
            st.caption(
                f"Using **grant date / filing date** from the database to target weekly bulk files. "
                f"{len(_thursdays_set)} unique publication week(s) identified."
            )
        else:
            st.warning(
                "No valid dates found in the database records — use manual date range in Step 2."
            )
        if _no_date:
            st.caption(f"{_no_date} patent(s) had no date and were skipped for week targeting.")

        st.info(f"**{len(target_ids) // 2}** unique application IDs loaded.")

# Manual entry
else:
    manual_text = st.text_area(
        "Paste application numbers (one per line or comma-separated)",
        height=100,
        placeholder="18123456\n18654321",
    )
    if manual_text.strip():
        for part in re.split(r"[\n,]+", manual_text):
            s = part.strip()
            if s:
                target_ids.add(s)
                target_ids.add(s.lstrip("0"))
        st.success(f"Loaded **{len(target_ids)}** unique IDs.")
        st.info("Date-based file targeting is not available for manual entry — use manual date range in Step 2.")

# Persist targets
st.session_state["bulk_target_ids"] = target_ids

st.divider()

# Step 2: Identify bulk files
st.subheader("Step 2 — Identify Weekly Bulk Files")

if target_ids and date_field_used:
    if date_field_used == "__db_metadata__":
        # Thursdays already derived and stored in session state by the metadata-only branch
        target_thursdays = st.session_state.get("bulk_target_thursdays", [])
    elif loaded_records:
        # Auto-derive target Thursdays from the loaded records
        _, target_thursdays = extract_targets_from_records(loaded_records, date_field_used)
        st.session_state["bulk_target_thursdays"] = target_thursdays
    else:
        target_thursdays = st.session_state.get("bulk_target_thursdays", [])

    n_unique = len(target_thursdays)
    if target_thursdays:
        d_min = target_thursdays[0]
        d_max = target_thursdays[-1]
        st.success(
            f"Detected **{n_unique} unique weekly file(s)** from patent dates "
            f"({d_min} → {d_max})."
        )
        with st.expander("Target Thursdays (publication weeks)"):
            st.write([str(t) for t in target_thursdays])

    file_mode = st.radio(
        "File selection mode",
        ["Auto — only fetch the detected weekly files", "Manual — enter a date range"],
        horizontal=True,
        key="bulk_file_mode",
    )
else:
    file_mode = "Manual — enter a date range"
    target_thursdays = []

if file_mode == "Auto — only fetch the detected weekly files" and target_thursdays:
    fetch_btn = st.button("Fetch Targeted Files", type="primary", disabled=not api_key)
    if fetch_btn:
        with st.spinner("Fetching file listing…"):
            try:
                # Use min/max Thursday ± 7 days as the query window
                q_from = (target_thursdays[0] - timedelta(days=7)).strftime("%Y-%m-%d")
                q_to = (target_thursdays[-1] + timedelta(days=7)).strftime("%Y-%m-%d")
                all_listed = fetch_file_listing(api_key, q_from, q_to)

                # Keep only files whose date falls on one of our target Thursdays
                thursday_strs = {t.strftime("%Y-%m-%d") for t in target_thursdays}
                targeted = [
                    f for f in all_listed
                    if f.get("fileDataFromDate", "") in thursday_strs
                ]
                # Auto-select all targeted files
                st.session_state["bulk_file_listing"] = targeted
                st.session_state["bulk_selected_files"] = targeted
            except requests.HTTPError as e:
                st.error(f"HTTP {e.response.status_code}: {e.response.text[:300]}")
            except Exception as e:
                st.error(f"Failed: {e}")

else:
    # Manual date range fallback
    col_from, col_to = st.columns(2)
    with col_from:
        date_from = st.date_input(
            "From",
            min_value=date(2001, 1, 1),
            max_value=date.today(),
            key="bulk_date_from",
        )
    with col_to:
        date_to = st.date_input(
            "To",
            min_value=date(2001, 1, 1),
            max_value=date.today(),
            key="bulk_date_to",
        )
    fetch_btn = st.button("Fetch Available Files", type="primary", disabled=not api_key)
    if fetch_btn:
        if date_from > date_to:
            st.error("'From' date must be before 'To' date.")
        else:
            with st.spinner("Fetching file listing…"):
                try:
                    files = fetch_file_listing(
                        api_key,
                        date_from.strftime("%Y-%m-%d"),
                        date_to.strftime("%Y-%m-%d"),
                    )
                    st.session_state["bulk_file_listing"] = files
                    st.session_state["bulk_selected_files"] = []
                except requests.HTTPError as e:
                    st.error(f"HTTP {e.response.status_code}: {e.response.text[:300]}")
                except Exception as e:
                    st.error(f"Failed: {e}")

listing: List[Dict[str, Any]] = st.session_state["bulk_file_listing"]

if listing:
    # Pre-select auto-targeted files; allow user to adjust
    auto_selected = {f["fileName"] for f in st.session_state.get("bulk_selected_files", [])}

    listing_df = pd.DataFrame([
        {
            "Select": f["fileName"] in auto_selected,
            "File": f["fileName"],
            "Date": f["fileDataFromDate"],
            "Size": fmt_size(f.get("fileSize", 0)),
            "Released": f.get("fileReleaseDate", "")[:10],
        }
        for f in listing
    ])

    st.info(f"Found **{len(listing)}** file(s). Adjust selection below if needed.")
    edited = st.data_editor(
        listing_df,
        column_config={"Select": st.column_config.CheckboxColumn("Select")},
        use_container_width=True,
        hide_index=True,
        key="bulk_file_table",
    )

    selected_names = set(edited.loc[edited["Select"], "File"].tolist())
    selected_files = [f for f in listing if f["fileName"] in selected_names]
    st.session_state["bulk_selected_files"] = selected_files

    total_mb = sum(f.get("fileSize", 0) for f in selected_files) / 1_048_576
    if selected_files:
        st.success(
            f"**{len(selected_files)} file(s) selected** — ~{total_mb:.0f} MB to download."
        )

st.divider()

# Step 3: Download & Parse
st.subheader("Step 3 — Download, Parse & Save to Database")

selected_files: List[Dict] = st.session_state.get("bulk_selected_files", [])
target_ids_final: Set[str] = st.session_state.get("bulk_target_ids", set())

if not selected_files:
    st.info("Select files in Step 2.")
if not target_ids_final:
    st.info("Load target application numbers in Step 1.")

run_bulk = st.button(
    f"Download & Parse {len(selected_files)} file(s)",
    type="primary",
    disabled=not (selected_files and target_ids_final and api_key),
)

if run_bulk:
    total_found = 0
    overall_bar = st.progress(0, text="Starting…")

    with tempfile.TemporaryDirectory(prefix="uspto_bulk_") as tmpdir:
        tmp = Path(tmpdir)

        for file_idx, file_info in enumerate(selected_files):
            fname = file_info["fileName"]
            fsize = file_info.get("fileSize", 0)
            url = file_info["fileDownloadURI"]
            dest_zip = tmp / fname

            st.markdown(f"**File {file_idx + 1}/{len(selected_files)}: `{fname}`** ({fmt_size(fsize)})")

            dl_bar = st.progress(0, text="Downloading…")
            try:
                download_file_streaming(url, api_key, dest_zip, dl_bar, fsize)
                dl_bar.progress(1.0, text=f"Downloaded {fmt_size(fsize)}")
            except Exception as e:
                st.error(f"Download failed for {fname}: {e}")
                continue

            parse_bar = st.progress(0, text="Parsing XML…")

            def _progress(idx: int, total: int) -> None:
                parse_bar.progress(
                    min(idx / max(total, 1), 0.99),
                    text=f"Parsing… {idx:,} / {total:,} fragments",
                )

            try:
                matches = parse_zip_for_targets(
                    dest_zip,
                    target_ids_final,
                    loaded_records=st.session_state.get("bulk_loaded_records") or [],
                    progress_cb=_progress,
                )
            except Exception as e:
                st.error(f"Parse failed for {fname}: {e}")
                dest_zip.unlink(missing_ok=True)
                continue

            parse_bar.progress(1.0, text=f"Done — {len(matches)} matching patents found.")

            saved = 0
            for app_num, text_fields in matches.items():
                # Upsert metadata stub so title is stored alongside full text
                db.insert_metadata(
                    [{"applicationNumberText": app_num,
                      "applicationMetaData": {"inventionTitle": text_fields.get("title", "")}}],
                    source="USPTO",
                )
                db.update_full_text(
                    app_num,
                    text_fields.get("abstract", ""),
                    text_fields.get("description", ""),
                    text_fields.get("claims", ""),
                )
                saved += 1

            total_found += len(matches)
            st.success(f"`{fname}`: **{len(matches)}** patents matched, **{saved}** saved to DB.")
            dest_zip.unlink(missing_ok=True)

            overall_bar.progress(
                (file_idx + 1) / len(selected_files),
                text=f"File {file_idx + 1}/{len(selected_files)} complete",
            )

    overall_bar.progress(1.0, text="All files processed.")
    st.session_state["bulk_results"] = {
        "total_found": total_found,
        "files_processed": len(selected_files),
    }

    st.divider()
    st.subheader("Summary")
    r = st.session_state["bulk_results"]
    c1, c2, c3 = st.columns(3)
    c1.metric("Files processed", r["files_processed"])
    c2.metric("Target IDs", len(target_ids_final) // 2)  # divided by 2 because we store both padded/unpadded
    c3.metric("Full text retrieved", r["total_found"])

    us = db.stats()
    st.info(
        f"Database: **{us['total']}** patents total, "
        f"**{us['with_full_text']}** with full text."
    )

elif st.session_state.get("bulk_results"):
    r = st.session_state["bulk_results"]
    st.divider()
    st.subheader("Last Run Summary")
    c1, c2, c3 = st.columns(3)
    c1.metric("Files processed", r["files_processed"])
    c2.metric("Full text retrieved", r["total_found"])
    us = db.stats()
    c3.metric("DB total w/ full text", us["with_full_text"])
