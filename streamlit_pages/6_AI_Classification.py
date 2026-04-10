"""
streamlit_pages/6_AI_Classification.py — Stage 3: AI-Based Classification

3A  OpenAI setup (API key, model selector, connection test)  -  COMPLETE
3B  Classification prompt & single-patent preview            -  COMPLETE
3C  Batch processing with progress + pause/resume            -  COMPLETE
3D  Validation sample & accuracy display                     -  COMPLETE
"""

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

import streamlit as st
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=True)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db

# ============
# Page config
# ============
st.set_page_config(page_title="AI Classification", layout="wide")

import utils
utils.apply_design()

_LOGO = Path(__file__).resolve().parents[1] / "schulich-engineering.png"
if _LOGO.exists():
    st.sidebar.image(str(_LOGO), use_container_width=True)

# ============
# Available models (newest-first; add/remove as OpenAI releases updates)
# ============
AVAILABLE_MODELS = [
    "gpt-5",
    "gpt-5.4",
    "gpt-5.4-mini",
    "gpt-5.4-nano",
    "gpt-4o",
    "gpt-4o-mini",
    "gpt-4-turbo",
    "gpt-4",
    "gpt-3.5-turbo",
]
DEFAULT_MODEL = "gpt-4o"

DEFAULT_SYSTEM_PROMPT = (
    "You are an expert patent analyst specialising in greenhouse gas (GHG) "
    "mitigation technologies. Classify the patent provided by the user and "
    "respond ONLY with a valid JSON object — no explanation, no markdown fences."
)

DEFAULT_USER_TEMPLATE = """\
Given this patent:
Title: {title}
Abstract: {abstract}
Claims: {claims}

Respond ONLY with JSON:
{{
  "summary": "2-3 sentence plain-English summary",
  "ghg_type": "CO2 | CH4 | N2O | HFC | Multiple | Other | Unclear",
  "mitigation_mechanism": "capture | avoidance | conversion | substitution | treatment | monitoring | other",
  "sector": "oil_and_gas | agriculture | power_generation | waste | industrial | transportation | other",
  "confidence": "high | medium | low"
}}"""

# ============
# Session state defaults
# ============
for _k, _v in [
    ("openai_verified",     False),
    ("openai_model",        DEFAULT_MODEL),
    ("openai_client",       None),
    ("openai_api_key_input", ""),
    ("openai_temperature",  0.0),
    ("openai_max_tokens",   400),
    ("openai_timeout",      30),
]:
    if _k not in st.session_state:
        st.session_state[_k] = _v

# ============
# Sidebar — database stats
# ============
with st.sidebar:
    st.markdown("### Database Stats")
    s = db.stats()
    st.metric("Total patents", s["total"])
    st.metric("With full text", s["with_full_text"])
    st.metric("Classified", s["classified"])
    st.caption(f"`{db.DB_PATH.resolve()}`")
    st.markdown("---")

    if st.session_state["openai_verified"]:
        st.success(f"OpenAI connected\n\n**Model:** `{st.session_state['openai_model']}`")
    else:
        st.warning("OpenAI not connected")

# ============
# Main title
# ============
utils.page_header(
    "AI Classification",
    subtitle="Use OpenAI to classify each patent by GHG type, mitigation mechanism, sector, and confidence level.",
    stage="Stage 3",
)
st.divider()

# ============
# Stage 3A — OpenAI Setup
# ============
st.subheader("3A — OpenAI Setup")

# API Key
env_key = os.getenv("OPENAI_API_KEY", "").strip()
key_source = "environment variable `OPENAI_API_KEY`" if env_key else "not set in environment"
st.caption(f"API key source: {key_source}")

api_key_input = st.text_input(
    "OpenAI API key",
    type="password",
    placeholder="sk-… (leave blank to use the environment variable)",
    key="openai_api_key_input",
    help=(
        "Enter your OpenAI API key here to override the environment variable. "
        "The key is never stored to disk — it lives only in the current session."
    ),
)

# Resolve which key to actually use
resolved_key = api_key_input.strip() if api_key_input.strip() else env_key

if resolved_key:
    masked = resolved_key[:7] + "…" + resolved_key[-4:] if len(resolved_key) > 11 else "***"
    st.caption(f"Using key: `{masked}`")
else:
    st.warning(
        "No API key available. Set the `OPENAI_API_KEY` environment variable "
        "or enter a key above."
    )

# Model selector
st.markdown("#### Model")
model_col, info_col = st.columns([2, 3])

with model_col:
    selected_model = st.selectbox(
        "Model",
        options=AVAILABLE_MODELS + ["Custom…"],
        index=AVAILABLE_MODELS.index(DEFAULT_MODEL),
        label_visibility="collapsed",
    )

if selected_model == "Custom…":
    selected_model = st.text_input(
        "Custom model name",
        placeholder="e.g. ft:gpt-4o-mini:my-org:…",
    )

with info_col:
    model_notes = {
        "gpt-5":        "Latest flagship — highest accuracy.",
        "gpt-5.4":      "GPT-5.4 — high accuracy, latest generation.",
        "gpt-5.4-mini": "GPT-5.4 Mini — fast and cost-efficient, great for large batches.",
        "gpt-5.4-nano": "GPT-5.4 Nano — fastest and cheapest GPT-5 variant.",
        "gpt-4o":       "GPT-4o — strong accuracy, moderate cost.",
        "gpt-4o-mini":  "Faster and cheaper; good for large batches.",
        "gpt-4-turbo":  "High accuracy; slightly older than gpt-4o.",
        "gpt-4":        "Stable; slower and more expensive.",
        "gpt-3.5-turbo":"Fastest and cheapest; lower accuracy on nuanced patents.",
    }
    note = model_notes.get(selected_model, "Custom model — ensure it supports chat completions.")
    st.info(note)

# Advanced options
with st.expander("Advanced options"):
    temperature = st.slider(
        "Temperature",
        min_value=0.0, max_value=1.0, step=0.05,
        key="openai_temperature",
        help="0 = deterministic output (recommended for structured JSON responses).",
    )
    max_tokens = st.number_input(
        "Max tokens per response",
        min_value=100, max_value=2000, step=50,
        key="openai_max_tokens",
        help="Keep this low — the classification JSON is short.",
    )
    request_timeout = st.number_input(
        "Request timeout (seconds)",
        min_value=5, max_value=120, step=5,
        key="openai_timeout",
    )

# Test connection
st.markdown("#### Test Connection")

test_col, status_col = st.columns([2, 5])

with test_col:
    test_clicked = st.button(
        "Test connection",
        type="primary",
        disabled=not bool(resolved_key) or not bool(selected_model),
    )

with status_col:
    status_placeholder = st.empty()

if test_clicked:
    if not resolved_key:
        status_placeholder.error("No API key provided.")
    elif not selected_model:
        status_placeholder.error("No model selected.")
    else:
        with st.spinner("Connecting to OpenAI…"):
            try:
                from openai import OpenAI  # deferred import to ensure installation

                client = OpenAI(
                    api_key=resolved_key,
                    timeout=int(st.session_state["openai_timeout"]),
                )

                # Minimal test: send a tiny chat completion
                test_response = client.chat.completions.create(
                    model=selected_model,
                    messages=[{"role": "user", "content": "Reply with the single word: ok"}],
                    max_tokens=5,
                    temperature=0,
                )
                reply = test_response.choices[0].message.content.strip().lower()

                # Store verified client and settings in session state
                st.session_state["openai_client"] = client
                st.session_state["openai_api_key"] = resolved_key
                st.session_state["openai_model"] = selected_model
                st.session_state["openai_verified"] = True

                status_placeholder.success(
                    f"Connected successfully. Model `{selected_model}` responded: *\"{reply}\"*"
                )

            except ImportError:
                status_placeholder.error(
                    "The `openai` package is not installed. Run:  \n"
                    "`pip install openai>=1.12.0`"
                )
                st.session_state["openai_verified"] = False

            except Exception as exc:
                err = str(exc)
                if "authentication" in err.lower() or "api key" in err.lower() or "401" in err:
                    status_placeholder.error(
                        "Authentication failed — check your API key."
                    )
                elif "model" in err.lower() or "404" in err:
                    status_placeholder.error(
                        f"Model `{selected_model}` not found or not accessible with this key."
                    )
                elif "rate" in err.lower() or "429" in err:
                    status_placeholder.warning(
                        "Rate limit hit during connection test. The key is likely valid — "
                        "try again in a moment."
                    )
                else:
                    status_placeholder.error(f"Connection error: {err}")
                st.session_state["openai_verified"] = False

st.divider()

# ============
# Stage 3B — Classification Prompt & Single-Patent Preview
# ============
st.subheader("3B — Classification Prompt")

if not st.session_state["openai_verified"]:
    st.info("Complete the OpenAI Setup above and click **Test connection** to unlock this section.")
else:
    # Default prompt template
    DEFAULT_SYSTEM_PROMPT = (
        "You are an expert patent analyst specialising in greenhouse gas (GHG) "
        "mitigation technologies. Classify the patent provided by the user and "
        "respond ONLY with a valid JSON object — no explanation, no markdown fences."
    )

    DEFAULT_USER_TEMPLATE = """\
Given this patent:
Title: {title}
Abstract: {abstract}
Claims: {claims}

Respond ONLY with JSON:
{{
  "summary": "2-3 sentence plain-English summary",
  "ghg_type": "CO2 | CH4 | N2O | HFC | Multiple | Other | Unclear",
  "mitigation_mechanism": "capture | avoidance | conversion | substitution | treatment | monitoring | other",
  "sector": "oil_and_gas | agriculture | power_generation | waste | industrial | transportation | other",
  "confidence": "high | medium | low"
}}"""

    # Prompt editor
    with st.expander("Edit prompt template", expanded=False):
        system_prompt = st.text_area(
            "System message",
            value=st.session_state.get("prompt_system", DEFAULT_SYSTEM_PROMPT),
            height=80,
            key="prompt_system_input",
            help="Sent as the system role. Sets the assistant's persona and output contract.",
        )
        user_template = st.text_area(
            "User message template",
            value=st.session_state.get("prompt_user_template", DEFAULT_USER_TEMPLATE),
            height=220,
            key="prompt_user_template_input",
            help=(
                "Use {title}, {abstract}, {claims} as placeholders. "
                "Double-brace the JSON braces {{ }} to escape them."
            ),
        )
        if st.button("Save prompt changes", key="save_prompt"):
            st.session_state["prompt_system"] = system_prompt
            st.session_state["prompt_user_template"] = user_template
            st.success("Prompt saved for this session.")
        else:
            # Read back from session if already saved, else use defaults
            system_prompt = st.session_state.get("prompt_system", DEFAULT_SYSTEM_PROMPT)
            user_template = st.session_state.get("prompt_user_template", DEFAULT_USER_TEMPLATE)

    # Helper: build and send one classification request
    def _classify_patent(
        patent: Dict[str, Any],
        client,
        model: str,
        sys_prompt: str,
        usr_template: str,
        temperature: float,
        max_tokens: int,
        timeout: int,
    ) -> Dict[str, Any]:
        """
        Send a single patent to OpenAI and return the parsed classification dict.
        Raises ValueError if the response cannot be parsed as JSON.
        """
        user_msg = usr_template.format(
            title=patent.get("title") or "(no title)",
            abstract=patent.get("abstract") or "(no abstract)",
            claims=patent.get("claims") or "(no claims)",
        )
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_msg},
            ],
            max_tokens=max_tokens,
            temperature=temperature,
            timeout=timeout,
        )
        raw = response.choices[0].message.content.strip()

        # Strip accidental markdown fences
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()

        try:
            result = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Model returned non-JSON: {raw[:300]}") from exc
        return result

    st.session_state["_classify_patent_fn"] = _classify_patent

    # Single-patent preview
    st.markdown("#### Single-patent test")
    st.caption(
        "Pick one patent from the database to preview classification output "
        "before running the full batch."
    )

    df_all = db.get_all()
    has_text = df_all[
        df_all["abstract"].notna() & (df_all["abstract"] != "")
    ] if not df_all.empty else df_all

    if has_text.empty:
        st.warning(
            "No patents with full text found in the database. "
            "Run the Bulk Text Download or CIPO scraper first."
        )
    else:
        # Build a display list: "app_number — title (truncated)"
        def _label(row) -> str:
            title = str(row.get("title") or "").strip()
            title_short = (title[:60] + "…") if len(title) > 63 else title
            return f"{row['patent_id']}  —  {title_short}" if title_short else str(row["patent_id"])

        options = has_text.apply(_label, axis=1).tolist()
        id_map = dict(zip(options, has_text["patent_id"].tolist()))

        preview_col, run_col = st.columns([4, 1])
        with preview_col:
            selected_label = st.selectbox(
                "Select a patent",
                options=options,
                label_visibility="collapsed",
            )
        with run_col:
            run_preview = st.button("Classify", type="primary", key="run_preview")

        selected_id = id_map[selected_label]
        patent_row = has_text[has_text["patent_id"] == selected_id].iloc[0].to_dict()

        # Show the patent's raw fields so the user can sanity-check the input
        with st.expander("Patent input fields"):
            for field in ("patent_id", "title", "abstract", "claims"):
                val = patent_row.get(field) or "(empty)"
                st.markdown(f"**{field}**")
                st.text(val[:800] + ("…" if len(str(val)) > 800 else ""))

        # When a new patent is selected, clear the stored result
        if st.session_state.get("preview_patent_id") != selected_id:
            st.session_state["preview_result"] = None
            st.session_state["preview_patent_id"] = selected_id
            st.session_state["preview_saved"] = False

        # Fire the API call
        if run_preview:
            client = st.session_state["openai_client"]
            model = st.session_state["openai_model"]
            temp = st.session_state.get("openai_temperature", 0.0)
            mtok = st.session_state.get("openai_max_tokens", 400)
            tout = st.session_state.get("openai_timeout", 30)

            with st.spinner(f"Classifying `{selected_id}` with `{model}`…"):
                try:
                    result = _classify_patent(
                        patent_row, client, model,
                        system_prompt, user_template,
                        temp, mtok, tout,
                    )
                    # Persist result so it survives subsequent button clicks
                    st.session_state["preview_result"] = result
                    st.session_state["preview_patent_id"] = selected_id
                    st.session_state["preview_saved"] = False

                except ValueError as exc:
                    st.error(f"Parse error: {exc}")
                    st.session_state["preview_result"] = None
                except Exception as exc:
                    err = str(exc)
                    if "429" in err or "rate" in err.lower():
                        st.warning("Rate limit hit. Wait a moment and try again.")
                    elif "401" in err or "authentication" in err.lower():
                        st.error("Authentication error — re-run the connection test in 3A.")
                    else:
                        st.error(f"API error: {err}")
                    st.session_state["preview_result"] = None

        # Display result (persists across reruns)
        result: Optional[Dict[str, Any]] = st.session_state.get("preview_result")
        if result is not None:
            st.success("Classification complete.")

            r1, r2, r3, r4 = st.columns(4)
            r1.metric("GHG Type", result.get("ghg_type", "—"))
            r2.metric("Mechanism", result.get("mitigation_mechanism", "—"))
            r3.metric("Sector", result.get("sector", "—"))
            r4.metric("Confidence", result.get("confidence", "—"))

            st.markdown("**Summary**")
            st.write(result.get("summary", "—"))

            with st.expander("Raw JSON response", expanded=True):
                st.json(result)

            # Action buttons
            btn_col1, btn_col2 = st.columns(2)

            with btn_col1:
                json_bytes = json.dumps(result, indent=2).encode()
                st.download_button(
                    label="Download JSON",
                    data=json_bytes,
                    file_name=f"classification_{selected_id}.json",
                    mime="application/json",
                    key="download_preview_json",
                )

            with btn_col2:
                already_saved = st.session_state.get("preview_saved", False)
                if already_saved:
                    st.success(f"Saved to database.")
                else:
                    if st.button("Save to database", key="save_preview_result"):
                        try:
                            db.update_classification(
                                patent_id=selected_id,
                                ghg_type=result.get("ghg_type", ""),
                                mitigation_mechanism=result.get("mitigation_mechanism", ""),
                                sector=result.get("sector", ""),
                                summary=result.get("summary", ""),
                                confidence=result.get("confidence", ""),
                            )
                            st.session_state["preview_saved"] = True
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Database write failed: {exc}")

st.divider()

# ============
# Stage 3C — Batch Processing
# ============
st.subheader("3C — Batch Processing")

if not st.session_state["openai_verified"]:
    st.info("Complete the OpenAI Setup above and click **Test connection** to unlock this section.")
else:
    # ── Session state init ──────────────────────────────────────────────────
    for _k, _v in [
        ("batch_patent_data", []),   # list of {patent_id, title, abstract, claims}
        ("batch_cursor",      0),    # next index to process
        ("batch_running",     False),
        ("batch_paused",      False),
        ("batch_complete",    False),
        ("batch_ok",          0),
        ("batch_err",         0),
        ("batch_errors",      []),
        ("batch_log",         []),
    ]:
        if _k not in st.session_state:
            st.session_state[_k] = _v

    is_running  = st.session_state["batch_running"]
    is_paused   = st.session_state["batch_paused"]
    is_complete = st.session_state["batch_complete"]
    total       = len(st.session_state["batch_patent_data"])
    cursor      = st.session_state["batch_cursor"]

    # ── Batch settings ──────────────────────────────────────────────────────
    st.markdown("#### Batch settings")
    cfg_col1, cfg_col2, cfg_col3 = st.columns(3)

    with cfg_col1:
        batch_scope = st.selectbox(
            "Patents to classify",
            options=["Unclassified only", "All with full text and unclassified", "All with full text", "Re-classify all"],
            disabled=is_running and not is_paused,
            help=(
                "'Unclassified only' — any patent not yet classified, with or without full text. "
                "'All with full text and unclassified' — patents that have an abstract and are not yet classified. "
                "'All with full text' — all patents with an abstract, including already-classified ones. "
                "'Re-classify all' — every patent in the database, with or without full text."
            ),
        )
    with cfg_col2:
        batch_delay = st.slider(
            "Delay between requests (s)",
            min_value=0.0, max_value=5.0, value=0.5, step=0.25,
            disabled=is_running and not is_paused,
            help="Sleep between API calls to avoid rate-limit errors.",
        )
    with cfg_col3:
        batch_limit = st.number_input(
            "Limit (0 = all)",
            min_value=0, max_value=50000, value=0, step=50,
            disabled=is_running and not is_paused,
            help="Cap the number of patents processed in this run. 0 means no cap.",
        )

    # ── Control buttons ─────────────────────────────────────────────────────
    st.markdown("####")
    btn_col1, btn_col2, btn_col3 = st.columns(3)

    with btn_col1:
        start_clicked = st.button(
            "▶  Start batch",
            type="primary",
            disabled=is_running and not is_paused,
        )
    with btn_col2:
        pause_clicked = st.button(
            "⏸  Pause",
            disabled=not is_running or is_paused or is_complete,
        )
        resume_clicked = st.button(
            "▶  Resume",
            disabled=not is_paused or is_complete,
        )
    with btn_col3:
        stop_clicked = st.button(
            "⏹  Stop",
            disabled=not is_running and not is_paused,
        )

    # ── Button handlers ─────────────────────────────────────────────────────
    if start_clicked:
        df_all = db.get_all()
        has_text = df_all["abstract"].notna() & (df_all["abstract"] != "")
        not_classified = df_all["ghg_type"].isna() | (df_all["ghg_type"] == "")
        if batch_scope == "Unclassified only":
            # Any unclassified patent — with or without full text
            mask = not_classified
        elif batch_scope == "All with full text and unclassified":
            # Must have full text (abstract) and not yet classified
            mask = has_text & not_classified
        elif batch_scope == "All with full text":
            # All patents with an abstract, including already-classified ones
            mask = has_text
        else:
            # "Re-classify all" — every patent in the database, regardless of full text
            mask = [True] * len(df_all)
        df_batch = df_all[mask][["patent_id", "title", "abstract", "claims"]]
        patent_data = df_batch.fillna("").to_dict("records")
        if int(batch_limit) > 0:
            patent_data = patent_data[:int(batch_limit)]

        if not patent_data:
            st.warning("No patents match the selected scope. Nothing to process.")
        else:
            st.session_state["batch_patent_data"] = patent_data
            st.session_state["batch_cursor"]      = 0
            st.session_state["batch_running"]     = True
            st.session_state["batch_paused"]      = False
            st.session_state["batch_complete"]    = False
            st.session_state["batch_ok"]          = 0
            st.session_state["batch_err"]         = 0
            st.session_state["batch_errors"]      = []
            st.session_state["batch_log"]         = []
            st.rerun()

    if pause_clicked:
        st.session_state["batch_paused"] = True
        st.rerun()

    if resume_clicked:
        st.session_state["batch_paused"] = False
        st.rerun()

    if stop_clicked:
        st.session_state["batch_running"]  = False
        st.session_state["batch_paused"]   = False
        st.session_state["batch_complete"] = True
        st.rerun()

    # ── Progress display ────────────────────────────────────────────────────
    total  = len(st.session_state["batch_patent_data"])
    cursor = st.session_state["batch_cursor"]

    if total > 0:
        progress_frac = cursor / total
        status_text   = (
            f"{'⏸ Paused — ' if is_paused else ''}"
            f"{cursor} / {total} processed"
        )
        st.progress(progress_frac, text=status_text)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Queued",    total)
        m2.metric("Processed", cursor)
        m3.metric("Succeeded", st.session_state["batch_ok"])
        m4.metric("Failed",    st.session_state["batch_err"])

        if st.session_state["batch_log"]:
            with st.expander("Processing log", expanded=is_running):
                st.code(
                    "\n".join(st.session_state["batch_log"][-30:]),
                    language="",
                )

        if st.session_state["batch_errors"]:
            with st.expander(f"Errors ({len(st.session_state['batch_errors'])})"):
                st.code(
                    "\n".join(st.session_state["batch_errors"][-30:]),
                    language="",
                )

        if is_complete and not is_running:
            ok  = st.session_state["batch_ok"]
            err = st.session_state["batch_err"]
            if err == 0:
                st.success(f"Batch complete — {ok} patent(s) classified.")
            else:
                st.warning(
                    f"Batch complete — {ok} succeeded, {err} failed. "
                    "See the Errors expander for details."
                )

            # Download error log if any
            if st.session_state["batch_errors"]:
                err_bytes = "\n".join(st.session_state["batch_errors"]).encode()
                st.download_button(
                    "Download error log",
                    data=err_bytes,
                    file_name="batch_errors.txt",
                    mime="text/plain",
                )

    # ── Processing loop — one patent per rerun ──────────────────────────────
    if st.session_state["batch_running"] and not st.session_state["batch_paused"]:
        if cursor < total:
            patent_row    = st.session_state["batch_patent_data"][cursor]
            patent_id     = patent_row["patent_id"]
            classify_fn   = st.session_state.get("_classify_patent_fn")
            client        = st.session_state["openai_client"]
            model         = st.session_state["openai_model"]
            temp          = st.session_state.get("openai_temperature", 0.0)
            mtok          = st.session_state.get("openai_max_tokens", 400)
            tout          = st.session_state.get("openai_timeout", 30)
            sys_p         = st.session_state.get("prompt_system", DEFAULT_SYSTEM_PROMPT)
            usr_t         = st.session_state.get("prompt_user_template", DEFAULT_USER_TEMPLATE)

            tag = f"[{cursor + 1}/{total}]"
            try:
                result = classify_fn(
                    patent_row, client, model,
                    sys_p, usr_t, temp, mtok, tout,
                )
                db.update_classification(
                    patent_id=patent_id,
                    ghg_type=result.get("ghg_type", ""),
                    mitigation_mechanism=result.get("mitigation_mechanism", ""),
                    sector=result.get("sector", ""),
                    summary=result.get("summary", ""),
                    confidence=result.get("confidence", ""),
                )
                st.session_state["batch_ok"] += 1
                st.session_state["batch_log"].append(
                    f"{tag} OK   {patent_id} → "
                    f"{result.get('ghg_type','?')} / "
                    f"{result.get('mitigation_mechanism','?')} / "
                    f"{result.get('sector','?')}  [{result.get('confidence','?')}]"
                )
            except Exception as exc:
                err_msg = f"{tag} ERR  {patent_id} — {str(exc)[:120]}"
                st.session_state["batch_err"] += 1
                st.session_state["batch_log"].append(err_msg)
                st.session_state["batch_errors"].append(err_msg)

            st.session_state["batch_cursor"] = cursor + 1

            if st.session_state["batch_cursor"] >= total:
                st.session_state["batch_running"]  = False
                st.session_state["batch_complete"] = True
            elif batch_delay > 0:
                time.sleep(batch_delay)

            st.rerun()
        else:
            st.session_state["batch_running"]  = False
            st.session_state["batch_complete"] = True
            st.rerun()

st.divider()

# ============
# Stage 3D — Validation
# ============
st.subheader("3D — Validation")

# Session state
for _k, _v in [
    ("val_sample",       []),
    ("val_verdicts",     {}),   # {patent_id: {"correct": bool, "overrides": {}}}
    ("val_saved_ids",    set()),
]:
    if _k not in st.session_state:
        st.session_state[_k] = _v

df_classified = db.get_all()
if not df_classified.empty:
    df_classified = df_classified[
        df_classified["ghg_type"].notna() & (df_classified["ghg_type"] != "")
    ]

if df_classified.empty:
    st.info("No classified patents yet. Run Stage 3C first.")
else:
    st.caption(
        f"**{len(df_classified)}** classified patent(s) available. "
        "Draw a random sample, review the AI labels, mark corrections, and save them back to the database."
    )

    # ── Sample controls ──────────────────────────────────────────────────────
    samp_col1, samp_col2, samp_col3 = st.columns([1.5, 1, 1])
    with samp_col1:
        sample_size = st.number_input(
            "Sample size",
            min_value=1,
            max_value=min(200, len(df_classified)),
            value=min(10, len(df_classified)),
            step=5,
            help="Number of randomly selected classified patents to review.",
        )
    with samp_col2:
        st.markdown("<br>", unsafe_allow_html=True)
        draw_btn = st.button("Draw Sample", type="primary", key="val_draw")
    with samp_col3:
        st.markdown("<br>", unsafe_allow_html=True)
        clear_btn = st.button("Clear", key="val_clear")

    if draw_btn:
        sample_df = df_classified.sample(n=int(sample_size), random_state=None)
        st.session_state["val_sample"]    = sample_df.fillna("").to_dict("records")
        st.session_state["val_verdicts"]  = {}
        st.session_state["val_saved_ids"] = set()
        st.rerun()

    if clear_btn:
        st.session_state["val_sample"]    = []
        st.session_state["val_verdicts"]  = {}
        st.session_state["val_saved_ids"] = set()
        st.rerun()

    sample: list = st.session_state["val_sample"]

    if not sample:
        st.info("Click **Draw Sample** to load patents for review.")
    else:
        GHG_OPTIONS   = ["CO2", "CH4", "N2O", "HFC", "Multiple", "Other", "Unclear"]
        MECH_OPTIONS  = ["capture", "avoidance", "conversion", "substitution", "treatment", "monitoring", "other"]
        SEC_OPTIONS   = ["oil_and_gas", "agriculture", "power_generation", "waste", "industrial", "transportation", "other"]
        CONF_OPTIONS  = ["high", "medium", "low"]

        st.markdown(f"**Reviewing {len(sample)} patents** — mark each classification as correct or incorrect.")
        st.divider()

        verdicts: dict = st.session_state["val_verdicts"]

        for i, pat in enumerate(sample):
            pid    = pat["patent_id"]
            title  = pat.get("title") or "(no title)"
            abstr  = pat.get("abstract") or "(no abstract)"

            ai_ghg   = pat.get("ghg_type", "")
            ai_mech  = pat.get("mitigation_mechanism", "")
            ai_sec   = pat.get("sector", "")
            ai_conf  = pat.get("confidence", "")
            ai_summ  = pat.get("summary", "")

            saved = pid in st.session_state["val_saved_ids"]
            verdict = verdicts.get(pid, {})
            is_correct = verdict.get("correct", None)

            header_icon = "✅" if is_correct is True else ("❌" if is_correct is False else "⬜")
            with st.expander(f"{header_icon}  [{i+1}/{len(sample)}]  {pid} — {title[:70]}", expanded=(is_correct is None)):

                # Patent text
                st.markdown("**Abstract**")
                st.caption(abstr[:600] + ("…" if len(abstr) > 600 else ""))

                st.markdown("**AI Classification**")
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("GHG Type",   ai_ghg  or "—")
                m2.metric("Mechanism",  ai_mech or "—")
                m3.metric("Sector",     ai_sec  or "—")
                m4.metric("Confidence", ai_conf or "—")
                if ai_summ:
                    st.caption(f"*Summary:* {ai_summ}")

                # Correct / Incorrect buttons
                btn_a, btn_b, _ = st.columns([1, 1, 4])
                correct_clicked   = btn_a.button("Correct",   key=f"val_ok_{pid}_{i}",  type="primary")
                incorrect_clicked = btn_b.button("Incorrect", key=f"val_bad_{pid}_{i}")

                if correct_clicked:
                    verdicts[pid] = {"correct": True, "overrides": {}}
                    st.session_state["val_verdicts"] = verdicts
                    st.rerun()

                if incorrect_clicked:
                    verdicts[pid] = verdicts.get(pid, {})
                    verdicts[pid]["correct"] = False
                    st.session_state["val_verdicts"] = verdicts
                    st.rerun()

                # If marked incorrect, show correction fields
                if is_correct is False:
                    st.markdown("**Corrections** *(leave unchanged if the original value is fine)*")
                    ov = verdict.get("overrides", {})

                    def _idx(opts, val):
                        v = (val or "").strip().lower()
                        for j, o in enumerate(opts):
                            if o.lower() == v:
                                return j
                        return 0

                    oc1, oc2, oc3, oc4 = st.columns(4)
                    with oc1:
                        new_ghg = st.selectbox("GHG Type", GHG_OPTIONS,
                            index=_idx(GHG_OPTIONS, ov.get("ghg_type", ai_ghg)),
                            key=f"ov_ghg_{pid}_{i}")
                    with oc2:
                        new_mech = st.selectbox("Mechanism", MECH_OPTIONS,
                            index=_idx(MECH_OPTIONS, ov.get("mitigation_mechanism", ai_mech)),
                            key=f"ov_mech_{pid}_{i}")
                    with oc3:
                        new_sec = st.selectbox("Sector", SEC_OPTIONS,
                            index=_idx(SEC_OPTIONS, ov.get("sector", ai_sec)),
                            key=f"ov_sec_{pid}_{i}")
                    with oc4:
                        new_conf = st.selectbox("Confidence", CONF_OPTIONS,
                            index=_idx(CONF_OPTIONS, ov.get("confidence", ai_conf)),
                            key=f"ov_conf_{pid}_{i}")

                    new_summ = st.text_area("Summary (optional)",
                        value=ov.get("summary", ai_summ),
                        height=80,
                        key=f"ov_summ_{pid}_{i}")

                    if st.button("Apply corrections", key=f"val_apply_{pid}_{i}"):
                        verdicts[pid]["overrides"] = {
                            "ghg_type":             new_ghg,
                            "mitigation_mechanism": new_mech,
                            "sector":               new_sec,
                            "confidence":           new_conf,
                            "summary":              new_summ,
                        }
                        st.session_state["val_verdicts"] = verdicts
                        st.rerun()

                # Save-to-DB button (per card)
                if is_correct is not None and not saved:
                    if st.button("Save to database", key=f"val_save_{pid}_{i}"):
                        try:
                            ov = verdict.get("overrides", {})
                            db.update_classification(
                                patent_id=pid,
                                ghg_type=ov.get("ghg_type", ai_ghg),
                                mitigation_mechanism=ov.get("mitigation_mechanism", ai_mech),
                                sector=ov.get("sector", ai_sec),
                                summary=ov.get("summary", ai_summ),
                                confidence=ov.get("confidence", ai_conf),
                                validated=True,
                            )
                            st.session_state["val_saved_ids"].add(pid)
                            st.success("Saved.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Save failed: {exc}")
                elif saved:
                    st.success("Saved to database.")

        # ── Accuracy summary ─────────────────────────────────────────────────
        reviewed = {pid: v for pid, v in verdicts.items() if v.get("correct") is not None}
        if reviewed:
            st.divider()
            st.markdown("### Validation Summary")

            n_reviewed = len(reviewed)
            n_correct  = sum(1 for v in reviewed.values() if v["correct"])
            n_incorrect = n_reviewed - n_correct
            accuracy   = n_correct / n_reviewed * 100 if n_reviewed else 0

            a1, a2, a3, a4 = st.columns(4)
            a1.metric("Reviewed",  n_reviewed)
            a2.metric("Correct",   n_correct)
            a3.metric("Incorrect", n_incorrect)
            a4.metric("Accuracy",  f"{accuracy:.0f}%")

            # Per-field accuracy (only for incorrect cards where overrides differ from AI)
            field_corrections = {"ghg_type": 0, "mitigation_mechanism": 0, "sector": 0, "confidence": 0}
            for pid, v in reviewed.items():
                if not v["correct"]:
                    pat = next((p for p in sample if p["patent_id"] == pid), {})
                    ov  = v.get("overrides", {})
                    for fld in field_corrections:
                        if ov.get(fld) and ov[fld] != pat.get(fld, ""):
                            field_corrections[fld] += 1

            if any(field_corrections.values()):
                st.markdown("**Fields corrected in incorrect samples**")
                fc1, fc2, fc3, fc4 = st.columns(4)
                fc1.metric("GHG Type",   field_corrections["ghg_type"])
                fc2.metric("Mechanism",  field_corrections["mitigation_mechanism"])
                fc3.metric("Sector",     field_corrections["sector"])
                fc4.metric("Confidence", field_corrections["confidence"])

            # Bulk save all reviewed (corrected + confirmed correct)
            unsaved_reviewed = [
                pid for pid in reviewed
                if pid not in st.session_state["val_saved_ids"]
            ]
            if unsaved_reviewed:
                st.markdown(f"**{len(unsaved_reviewed)}** reviewed patent(s) not yet saved.")
                if st.button("Save all reviewed to database", type="primary", key="val_save_all"):
                    saved_count = 0
                    for pid in unsaved_reviewed:
                        v   = reviewed[pid]
                        pat = next((p for p in sample if p["patent_id"] == pid), {})
                        ov  = v.get("overrides", {})
                        try:
                            db.update_classification(
                                patent_id=pid,
                                ghg_type=ov.get("ghg_type", pat.get("ghg_type", "")),
                                mitigation_mechanism=ov.get("mitigation_mechanism", pat.get("mitigation_mechanism", "")),
                                sector=ov.get("sector", pat.get("sector", "")),
                                summary=ov.get("summary", pat.get("summary", "")),
                                confidence=ov.get("confidence", pat.get("confidence", "")),
                                validated=True,
                            )
                            st.session_state["val_saved_ids"].add(pid)
                            saved_count += 1
                        except Exception as exc:
                            st.error(f"Failed to save {pid}: {exc}")
                    st.success(f"Saved {saved_count} record(s) to the database.")
                    st.rerun()
            else:
                st.success("All reviewed patents saved to the database.")
