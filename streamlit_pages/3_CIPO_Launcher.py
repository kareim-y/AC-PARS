"""
pages/3_CIPO_Launcher.py

UI wrapper around cpo_mainv2.py (the CIPO Selenium scraper).
Runs the scraper as a subprocess so the Streamlit process is not blocked,
streams stdout to the UI, and imports the resulting CSV into the shared database.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db

st.set_page_config(page_title="CIPO Scraper", layout="wide")

_LOGO = Path(__file__).resolve().parents[1] / "schulich-engineering.png"
if _LOGO.exists():
    st.sidebar.image(str(_LOGO), use_container_width=True)

db.init_db()

# ========
# Sidebar — DB stats
# ========
with st.sidebar:
    st.markdown("### Database")
    s = db.stats()
    st.metric("Total patents", s["total"])
    st.metric("With full text", s["with_full_text"])
    st.metric("Classified", s["classified"])

# =======
# Main UI
# =======
st.title("CIPO Patent Scraper")
st.caption(
    "Runs the Canadian Patent Database (CIPO) Selenium scraper "
    "(`cpo_mainv2.py`) and imports results into the shared database."
)

st.info(
    "**Requires:** Chrome/Chromium and `chromedriver` installed. "
    "The scraper navigates the live CIPO website — keep the delay setting "
    "generous to avoid being rate-limited."
)

st.divider()

# Scraper config
st.subheader("Scraper Settings")

col_q, col_pages = st.columns([3, 1])
with col_q:
    query = st.text_input(
        "Search query",
        value="methane reduction",
        help='Passed as -q to cpo_mainv2.py. Example: "methane reduction OR methane abatement"',
    )
with col_pages:
    max_pages = st.number_input(
        "Max pages",
        min_value=1,
        max_value=500,
        value=5,
        help="Number of CIPO result pages to scrape (-l flag).",
    )

col_delay, col_headless = st.columns(2)
with col_delay:
    delay = st.slider(
        "Delay between requests (seconds)",
        min_value=1.0,
        max_value=10.0,
        value=2.0,
        step=0.5,
        help="Sleep time between patent page requests (-s flag).",
    )
with col_headless:
    headless = st.checkbox("Headless mode", value=True, help="Run Chrome without a visible window (--headless).")

st.divider()

# Import existing CSV
st.subheader("Import Existing CIPO CSV")
st.caption("Already have a CSV from a previous run? Import it directly.")

uploaded_csv = st.file_uploader("Upload CIPO CSV", type=["csv"])
if uploaded_csv:
    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as tmp:
        tmp.write(uploaded_csv.read())
        tmp_path = Path(tmp.name)
    if st.button("Import CSV into Database"):
        with st.spinner("Importing…"):
            try:
                n = db.import_from_csv(tmp_path, source="CIPO")
                st.success(f"Imported **{n}** patents from `{uploaded_csv.name}` into the database.")
                st.rerun()
            except Exception as e:
                st.error(f"Import failed: {e}")
            finally:
                tmp_path.unlink(missing_ok=True)

st.divider()

# Run scraper
st.subheader("Run Scraper")

if not query.strip():
    st.warning("Enter a search query before running.")
else:
    run_btn = st.button("Run CIPO Scraper", type="primary")

    if run_btn:
        scraper_path = Path(__file__).resolve().parents[1] / "cpo_mainv2.py"
        if not scraper_path.exists():
            st.error(f"`cpo_mainv2.py` not found at `{scraper_path}`.")
        else:
            with tempfile.TemporaryDirectory(prefix="cipo_run_") as tmpdir:
                out_csv = Path(tmpdir) / "cipo_output.csv"

                cmd = [
                    sys.executable,
                    str(scraper_path),
                    "-q", query,
                    "-l", str(int(max_pages)),
                    "-s", str(delay),
                    "-o", str(out_csv),
                ]
                if headless:
                    cmd.append("--headless")

                st.markdown(f"**Command:** `{' '.join(cmd)}`")
                log_box = st.empty()
                log_lines: list[str] = []

                try:
                    proc = subprocess.Popen(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        bufsize=1,
                    )
                    for line in proc.stdout:  # type: ignore[union-attr]
                        log_lines.append(line.rstrip())
                        log_box.code("\n".join(log_lines[-40:]), language="")
                    proc.wait()
                except FileNotFoundError:
                    st.error("Python executable not found. Check your environment.")
                    st.stop()
                except Exception as e:
                    st.error(f"Failed to start scraper: {e}")
                    st.stop()

                if proc.returncode != 0:
                    st.error(f"Scraper exited with code {proc.returncode}.")
                elif out_csv.exists():
                    st.success("Scraper finished. Importing results into database…")
                    try:
                        n = db.import_from_csv(out_csv, source="CIPO")
                        st.success(f"Imported **{n}** patents into the database.")
                    except Exception as e:
                        st.error(f"DB import failed: {e}")

                    # Offer CSV download before temp dir is cleaned up
                    with open(out_csv, "rb") as f:
                        st.download_button(
                            "Download raw CSV",
                            data=f,
                            file_name=f"cipo_{query[:30].replace(' ', '_')}.csv",
                            mime="text/csv",
                        )
                else:
                    st.warning("Scraper finished but produced no output file.")
