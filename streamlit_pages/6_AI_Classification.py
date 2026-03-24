"""
pages/6_AI_Classification.py — Stage 3: AI-Based Classification

3A  OpenAI setup (API key, model selector, connection test)  ← COMPLETE
3B  Classification prompt & single-patent preview             ← COMPLETE
3C  Batch processing with progress + pause/resume             ← STUB
3D  Validation sample & accuracy display                      ← STUB
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

import streamlit as st
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db

# ============
# Page config
# ============
st.set_page_config(page_title="AI Classification", layout="wide")

_LOGO = Path(__file__).resolve().parents[1] / "schulich-engineering.png"
if _LOGO.exists():
    st.sidebar.image(str(_LOGO), use_container_width=True)

load_dotenv()

# ============
# Available models (newest-first; add/remove as OpenAI releases updates)
# ============
AVAILABLE_MODELS = [
    "gpt-4o",
    "gpt-4o-mini",
    "gpt-4-turbo",
    "gpt-4",
    "gpt-3.5-turbo",
]
DEFAULT_MODEL = "gpt-4o"

# ============
# Session state defaults
# ============
if "openai_verified" not in st.session_state:
    st.session_state["openai_verified"] = False
if "openai_model" not in st.session_state:
    st.session_state["openai_model"] = DEFAULT_MODEL
if "openai_client" not in st.session_state:
    st.session_state["openai_client"] = None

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
st.title("AI Classification")
st.caption(
    "Use OpenAI to classify each patent by GHG type, mitigation mechanism, "
    "sector, and confidence level."
)
st.divider()

# ============
# Stage 3A — OpenAI Setup
# ============
st.subheader("3A — OpenAI Setup")

# API Key
env_key = os.getenv("OPENAI_API_KEY", "")
key_source = "environment variable `OPENAI_API_KEY`" if env_key else "not set in environment"
st.caption(f"API key source: {key_source}")

api_key_input = st.text_input(
    "OpenAI API key",
    value="",
    type="password",
    placeholder="sk-… (leave blank to use the environment variable)",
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
        "gpt-4o":       "Recommended — best accuracy, moderate cost.",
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
        min_value=0.0, max_value=1.0, value=0.0, step=0.05,
        help="0 = deterministic output (recommended for structured JSON responses).",
    )
    max_tokens = st.number_input(
        "Max tokens per response",
        min_value=100, max_value=2000, value=400, step=50,
        help="Keep this low — the classification JSON is short.",
    )
    request_timeout = st.number_input(
        "Request timeout (seconds)",
        min_value=5, max_value=120, value=30, step=5,
    )

# Store advanced options in session state so later sections can read them
st.session_state["openai_temperature"] = temperature
st.session_state["openai_max_tokens"] = int(max_tokens)
st.session_state["openai_timeout"] = int(request_timeout)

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
                    timeout=int(request_timeout),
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
# Stage 3C — Batch Processing (STUB)
# ============
st.subheader("3C — Batch Processing")

if not st.session_state["openai_verified"]:
    st.info("Connect to OpenAI first.")
else:
    st.info("Stage 3C (batch processing with progress bar + pause/resume) — coming soon.")

st.divider()

# ============
# Stage 3D — Validation (STUB)
# ============
st.subheader("3D — Validation")

if not st.session_state["openai_verified"]:
    st.info("Connect to OpenAI first.")
else:
    st.info("Stage 3D (random sample review + accuracy display) — coming soon.")
