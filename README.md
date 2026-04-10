# US Canada Patent Analysis and Retrieval System (UC-PARS)

<!-- ![Schulich School of Engineering](schulich-engineering.png) -->

**Coded by:** Kareem Youssef
**Contributors:** Dr. Joule Bergerson, Dr. Mostafa Farrokhabadi, Julia Yuan
**Institution:** University of Calgary — Schulich School of Engineering

---

## Overview

UC-PARS is an automated, LLM-enhanced patent analysis pipeline built to support greenhouse gas (GHG) mitigation research. The system collects patent data from two national intellectual-property offices: the **United States Patent and Trademark Office (USPTO)** and the **Canadian Intellectual Property Office (CIPO)**. It cleans and stores patent data in a shared SQLite database, and applies large-language-model (LLM) classification to identify, categorise, and trend the technologies being patented in the GHG mitigation space.

While designed for GHG research, the pipeline is general-purpose and can be re-targeted to any patent domain by changing search queries and classification prompts.

---

## Pipeline Status

| Stage                                     | Page                      | Status   |
| ----------------------------------------- | ------------------------- | -------- |
| 1A — USPTO Metadata Search                | `1_USPTO_Metadata_Search` | Complete |
| 1B — USPTO Bulk Full-Text Download        | `2_Bulk_Text_Download`    | Complete |
| 1C — CIPO Advanced Search Scraper         | `3_CIPO_Launcher`         | Complete |
| 1D — Database Manager                     | `4_Database_Manager`      | Complete |
| 2 — Preliminary Filtering                 | `5_Filtering`             | Complete |
| 3A — LLM Classification Setup             | `6_AI_Classification`     | Complete |
| 3B — Single-Patent Classification Preview | `6_AI_Classification`     | Complete |
| 3C — Batch Classification                 | `6_AI_Classification`     | Complete |
| 3D — Validation & Correction              | `6_AI_Classification`     | Complete |
| 4 — Trend Analysis & Visualisation        | `7_Trend_Analysis`        | Complete |

---

## Repository Structure

```
UC-PARS/
├── main.py                        # App entry point — home page
├── db.py                          # Shared SQLite database module
├── cipo_scrapper.py               # CIPO Selenium advanced-search scraper (module)
├── utils.py                       # Shared design system (CSS, page headers, badges)
├── requirements.txt               # Python dependencies
├── .env                           # API keys (not tracked by git)
├── schulich-engineering.png       # Schulich logo
├── patents.db                     # SQLite database (auto-created)
├── filter_definitions.json        # Saved filter definitions (auto-created)
│
├── streamlit_pages/
│   ├── 0_Home.py                  # Landing page with DB status dashboard
│   ├── 1_USPTO_Metadata_Search.py # Stage 1A — USPTO API search UI
│   ├── 2_Bulk_Text_Download.py    # Stage 1B — USPTO bulk XML download & parse
│   ├── 3_CIPO_Launcher.py         # Stage 1C — CIPO advanced scraper UI
│   ├── 4_Database_Manager.py      # Stage 1D — DB browse / import / export
│   ├── 5_Filtering.py             # Stage 2  — Keyword & IPC filtering
│   ├── 6_AI_Classification.py     # Stage 3  — OpenAI classification & validation
│   └── 7_Trend_Analysis.py        # Stage 4  — Trend charts & visualisation
│
├── .streamlit/
│   └── config.toml                # Streamlit theme (Carbon Black dark theme)
│
└── uspto_saved_json/              # Auto-saved USPTO API payloads & responses
```

---

## Installation

**Requirements:** Python 3.10+, Chrome/Chromium (for CIPO scraper only)

```bash
# Clone the repository
git clone <repo-url>
cd UC-PARS

# Install dependencies
pip install -r requirements.txt

# Create a file and name it '.env', this is where you store your API keys
# for example, add:
USPTO_API_KEY=...
OPENAI_API_KEY=...
```

---

## Running the App

# While in the UC-PARS folder, run:

```bash
streamlit run main.py
```

This should automatically open the App, if it doesn't, then enter `http://localhost:8501` in your browser.

---

## Pipeline Walkthrough

### Stage 1A — USPTO Metadata Search

Uses the [USPTO Open Data Portal Search API](https://developer.uspto.gov) to retrieve patent metadata.

- Build keyword queries with pre-built GHG templates (Methane Reduction, Carbon Capture, Fugitive Emissions, GHG General) or write your own using OpenSearch DSL syntax
- Filter by application type, status, entity size, date ranges, and CPC classification codes
- Response fields include: application number, filing date, grant date, patent number, inventors, applicants, CPC codes, publication date, PCT publication number
- Automatic pagination up to a configurable result cap
- **Save to Database** button — inserts metadata directly from the results table without requiring the full bulk-text run
- Results also saved to `uspto_saved_json/` as JSON for reproducibility

> **Note:** A free USPTO API key is required — register at [developer.uspto.gov](https://developer.uspto.gov). Store it as `USPTO_API_KEY` in `.env`.

---

### Stage 1B — USPTO Bulk Full-Text Download

Downloads weekly USPTO patent application XML archives to extract full text (abstract, description, claims) for patents already identified in Stage 1A.

- Automatically identifies the correct weekly bulk file(s) using `earliestPublicationDate` from Stage 1A metadata
- Downloads only the targeted weekly ZIP files (~120–215 MB each)
- Parses each ZIP and cross-references against Stage 1A application numbers
- Extracts abstract, description, and claims for matched patents only
- Deletes the raw ZIP files after parsing to conserve disk space
- Saves full text to the database keyed by application number

> **Data source:** `https://api.uspto.gov/api/v1/datasets/products/appxml`

---

### Stage 1C — CIPO Advanced Search Scraper

Selenium-based scraper targeting the [CIPO Advanced Search](https://www.ic.gc.ca/opic-cipo/cpd/eng/search/advanced.html) interface.

- **Up to 3 text filter rows** — each with a field-type dropdown: Title, Abstract, Claims, Description, Inventor, Current Owner, Owners on Record, Applicant, IPC, PCT Filing No., Intl Pub No.
- **Date filter** — choose from Issue Date, File Date, Examination Request Date, Open to Public Inspection Date, Priority Date, National Entry Date, or Green Technology Granted Date, with a from/to date range
- **Additional filters:** inventor country (30+ countries), document type (PCT / Non-PCT / All), language (English / French / Both), application/patent status multi-select
- Headless or visible Chrome mode (configurable in sidebar)
- Results displayed in-page as a DataFrame after scraping
- **Save to Database** and **Download CSV** buttons on results
- Existing CIPO CSV files can be imported directly via the Import section

> **Requires:** Chrome/Chromium and `chromedriver` on PATH.

---

### Stage 1D — Database Manager

Central interface for the shared `patents.db` SQLite database.

- Browse all patents with filters: source (USPTO / CIPO), has full text, classified only, **validated only**
- Search by title or applicant keyword
- **Validated** column displays patents reviewed and confirmed in Stage 3D
- Import data from CIPO CSV, USPTO CSV, or USPTO JSON response files
- Export the full database or a filtered subset to CSV
- Delete individual records or wipe the entire database (danger zone)

---

### Stage 2 — Preliminary Filtering

Applies keyword and IPC/CPC code filters to carve the full dataset into named subsets.

- **Pre-built GHG keyword templates:** Methane Mitigation · CO₂/Carbon Capture · Fugitive Emissions · GHG General · N₂O/Other GHGs
- **Pre-built IPC templates:** Y02C · Y02E · B01D53 · C10L · All GHG-relevant codes
- Configurable match modes: ANY keyword (OR) / ALL keywords (AND)
- Combine keyword and IPC filters with AND/OR/keyword-only/IPC-only logic
- Named subsets show per-source breakdown (USPTO vs CIPO) and filing year range
- Subset overlap calculator (when ≥ 2 subsets defined)
- Export each subset as CSV or write `subset_tag` labels back to the database
- Filter definitions saved to `filter_definitions.json` for reproducibility

---

### Stage 3 — AI Classification (OpenAI)

Uses the OpenAI Chat Completions API to classify each patent by GHG type, mitigation mechanism, sector, and confidence.

**3A — Setup**

- Reads `OPENAI_API_KEY` from `.env` or accepts a manual override in the UI
- Model selector: gpt-5, gpt-4o (default), gpt-4o-mini, gpt-4-turbo, and others
- Configurable temperature, max tokens, and request timeout
- One-click connection test

**3B — Single-patent preview**

- Pick any patent with full text from the database
- Classifies it immediately and displays GHG Type, Mitigation Mechanism, Sector, Confidence, and a plain-English summary
- Download result as JSON or save directly to the database

**3C — Batch processing**

- Scope selector: unclassified only / all with full text / re-classify all
- Optional result cap and configurable inter-request delay
- Start / Pause / Resume / Stop controls with live progress bar
- Per-patent processing log and error expander
- Downloadable error log on completion

**3D — Validation & Correction**

- Draw a configurable random sample (up to 200) from classified patents
- Per-patent review cards showing AI labels alongside the patent abstract
- Mark each classification as **Correct** or **Incorrect**
- For incorrect classifications: correction dropdowns for all four fields (GHG type, mechanism, sector, confidence) plus a summary text area
- Save corrections to the database individually or in bulk via **Save all reviewed**
- Validation summary showing reviewed count, correct/incorrect counts, overall accuracy %, and per-field correction breakdown
- Saving a reviewed patent sets the `validated = 1` flag in the database, visible in Stage 1D

---

### Stage 4 — Trend Analysis & Visualisation

Visual exploration of the classified patent dataset. Sidebar filters (source, year range, subset tag, classified-only toggle) apply to all charts simultaneously.

**4A — Summary Statistics** — headline metrics: total patents, with full text, classified, validated, source(s), filing year span

**4B — Annual Filing Trend** — line chart of patent filings per year with amber fill

**4C — GHG Type Distribution** — vertical bar chart of CO₂, CH₄, N₂O, HFC, etc. counts

**4D — Mitigation Mechanism Breakdown** — horizontal bar chart: capture, avoidance, conversion, substitution, treatment, monitoring, other

**4E — Sector Distribution** — vertical bar chart across oil & gas, agriculture, power generation, waste, industrial, transportation, other

**4F — GHG × Mechanism Heatmap** — seaborn heatmap showing patent count at each GHG type / mitigation mechanism intersection

**4G — Top Inventors** — horizontal bar chart of most prolific inventors; adjustable via a slider (5–30 names); parses both JSON and comma-separated inventor storage formats

**4H — USPTO vs CIPO Over Time** — stacked area + line chart comparing annual filing volumes by source (amber = USPTO, teal = CIPO)

Every chart has a **Download PNG** button. A **Download filtered patents as CSV** export is available at the bottom of the page.

> **Dependencies:** `matplotlib>=3.8.0`, `seaborn>=0.13.0` (both included in `requirements.txt`)

---

## Database Schema

All patent data is stored in a single `patents` table in `patents.db`:

| Column                 | Description                                     |
| ---------------------- | ----------------------------------------------- |
| `patent_id`            | Primary key — application number                |
| `title`                | Patent title                                    |
| `filing_date`          | Filing date (YYYY-MM-DD)                        |
| `grant_date`           | Grant / publication date (YYYY-MM-DD)           |
| `status`               | Application status                              |
| `applicant`            | First applicant name                            |
| `inventors`            | Inventor list (JSON)                            |
| `ipc_codes`            | IPC/CPC classification codes (JSON)             |
| `pct_number`           | PCT publication number                          |
| `pct_date`             | PCT publication date                            |
| `source`               | `"USPTO"` or `"CIPO"`                           |
| `abstract`             | Patent abstract text                            |
| `description`          | Patent description text                         |
| `claims`               | Patent claims text                              |
| `ghg_type`             | AI classification — GHG type                    |
| `mitigation_mechanism` | AI classification — mitigation approach         |
| `sector`               | AI classification — industry sector             |
| `summary`              | AI classification — plain-English summary       |
| `confidence`           | AI classification — confidence level            |
| `validated`            | `1` if reviewed and saved in Stage 3D, else `0` |
| `scraped_at`           | Timestamp when record was inserted              |
| `classified_at`        | Timestamp when AI classification was written    |

---

## Environment Variables

| Variable         | Required     | Description                    |
| ---------------- | ------------ | ------------------------------ |
| `OPENAI_API_KEY` | For Stage 3  | OpenAI API key                 |
| `USPTO_API_KEY`  | For Stage 1A | USPTO Open Data Portal API key |

Store both in a `.env` file in the project root — `python-dotenv` loads it automatically on startup. The `.env` file is excluded from version control via `.gitignore`.

---

## Key GHG IPC/CPC Codes

| Code     | Description                                                     |
| -------- | --------------------------------------------------------------- |
| `Y02C`   | Capture, storage, sequestration or disposal of greenhouse gases |
| `Y02E`   | Reduction of greenhouse gas emissions in energy generation      |
| `B01D53` | Gas separation; gas treatment                                   |
| `C10L`   | Fuels; fuel additives; gas purification                         |

---

## Design System

All pages share a "Carbon Black" design system defined in `utils.py`:

- **Theme:** Deep dark background (`#0c0c14`), amber accent (`#f5a623`), slate text
- **Fonts:** Barlow Condensed (headings), Barlow (body), JetBrains Mono (metrics/code)
- **Components:** Page header cards with stage badges, section labels, colour-coded badges, styled metrics, amber progress bars
- Configured via `.streamlit/config.toml` for Streamlit's built-in theme engine, extended with injected CSS

---

## Contact

Reach out to kareim.youssef@ucalgary.ca
