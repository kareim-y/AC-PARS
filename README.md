# UC-PARS — US Canada Patent Analysis and Retrieval System

<!-- ![Schulich School of Engineering](schulich-engineering.png) -->

**Coded by:** Kareem Youssef
**Contributors:** Dr. Joule Bergerson, Dr. Julia Yuan
**Institution:** University of Calgary - Schulich School of Engineering

---

## Overview

UC-PARS is an automated, LLM-enhanced patent analysis pipeline built to support greenhouse gas (GHG) mitigation research. The system collects patent data from two national intellectual-property offices: the **United States Patent and Trademark Office (USPTO)** and the **Canadian Intellectual Property Office (CIPO)**. The system then cleans and stores it in a shared SQLite database, and applies large-language-model (LLM) classification to identify, categorise, and trend the technologies being patented in the GHG mitigation space.

While designed for GHG research, the pipeline is general-purpose and can be re-targeted to any patent domain by changing the search queries and classification prompts.

---

## Features

| Stage                              | Page                      | Status         |
| ---------------------------------- | ------------------------- | -------------- |
| 1A — USPTO Metadata Search         | `1_USPTO_Metadata_Search` | ✅ Complete    |
| 1B — USPTO Bulk Full-Text Download | `2_Bulk_Text_Download`    | ✅ Complete    |
| 1C — CIPO Scraper                  | `3_CIPO_Launcher`         | ✅ Complete    |
| 1D — Database Manager              | `4_Database_Manager`      | ✅ Complete    |
| 2 — Preliminary Filtering          | `5_Filtering`             | ✅ Complete    |
| 3A — LLM Classification Setup      | `6_AI_Classification`     | ✅ Complete    |
| 3B — LLM Classification Preview    | `6_AI_Classification`     | ✅ Complete    |
| 3C — Batch Classification          | `6_AI_Classification`     | 🔲 In Progress |
| 3D — Validation                    | `6_AI_Classification`     | 🔲 In Progress |
| 4 — Trend Analysis & Visualisation | `7_Trend_Analysis`        | 🔲 Planned     |

---

## Repository Structure

```
UC-PARS/
├── main.py                        # App entry point — home page
├── db.py                          # Shared SQLite database module
├── cpo_mainv2.py                  # CIPO Selenium scraper (CLI)
├── requirements.txt               # Python dependencies
├── schulich-engineering.png       # Schulich logo
├── patents.db                     # SQLite database (auto-created)
├── filter_definitions.json        # Saved filter definitions (auto-created)
│
├── pages/
│   ├── 1_USPTO_Metadata_Search.py # Stage 1A — USPTO API search UI
│   ├── 2_Bulk_Text_Download.py    # Stage 1B — USPTO bulk XML download & parse
│   ├── 3_CIPO_Launcher.py         # Stage 1C — CIPO scraper wrapper
│   ├── 4_Database_Manager.py      # Stage 1D — DB browse / import / export
│   ├── 5_Filtering.py             # Stage 2  — Keyword & IPC filtering
│   └── 6_AI_Classification.py     # Stage 3  — OpenAI classification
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

# (Optional) Create a .env file for API keys
echo "OPENAI_API_KEY=sk-..." > .env
```

---

## Running the App

```bash
streamlit run main.py
```

Then open `http://localhost:8501` in your browser.

---

## Pipeline Walkthrough

### Stage 1A — USPTO Metadata Search

Uses the [USPTO Open Data Portal Search API](https://developer.uspto.gov) to retrieve patent metadata.

- Build keyword queries with pre-built GHG templates (Methane Reduction, Carbon Capture, Fugitive Emissions, GHG General) or write your own using OpenSearch DSL syntax
- Filter by application type, status, entity size, date ranges, and CPC classification codes
- Response fields include: application number, filing date, grant date, patent number, inventors, applicants, CPC codes, publication date, **PCT publication number**, **PCT publication date**
- Automatic pagination up to a configurable result cap
- Results saved to `uspto_saved_json/` and inserted into the database

> **Note:** A USPTO API key is required (free registration at [developer.uspto.gov](https://developer.uspto.gov)).

---

### Stage 1B — USPTO Bulk Full-Text Download

Downloads weekly USPTO patent application XML archives to extract full text (abstract, description, claims) for patents already identified in Stage 1A.

- Automatically identifies the correct weekly bulk file(s) using the `earliestPublicationDate` from Stage 1A metadata
- Downloads only the targeted weekly ZIP files (~120–215 MB each)
- Parses each ZIP and cross-references against your Stage 1A application numbers
- Extracts abstract, description, and claims for matched patents only
- Deletes the raw ZIP files after parsing to conserve disk space
- Saves full text to the database keyed by application number

> **Data source:** `https://api.uspto.gov/api/v1/datasets/products/appxml`

---

### Stage 1C — CIPO Scraper

Wraps the included `cpo_mainv2.py` Selenium scraper for the [Canadian Patent Database](https://brevets-patents.ic.gc.ca).

- Configurable search query, result limit, and inter-request delay
- Runs headlessly (no visible browser window)
- Extracts: title, patent number, dates, inventors, abstract, claims, IPC codes, PCT info, URL
- Results are automatically imported into the shared database
- Existing CIPO CSV files can also be imported directly

> **Requires:** Chrome/Chromium and `chromedriver` installed and on PATH.

---

### Stage 1D — Database Manager

Central interface for the shared `patents.db` SQLite database.

- Browse and search all patents with source, full-text, and classification filters
- Import data from Stage 1A JSON response files or any external patent CSV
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
- Subset overlap calculator (when ≥ 2 subsets exist)
- Export each subset as CSV or write `subset_tag` labels back to the database
- Filter definitions saved to `filter_definitions.json` for reproducibility

---

### Stage 3 — AI Classification (OpenAI)

Uses the OpenAI Chat Completions API to classify each patent.

**3A — Setup**

- Reads `OPENAI_API_KEY` from environment or accepts a manual override
- Model selector: `gpt-4o` (default), `gpt-4o-mini`, `gpt-4-turbo`, `gpt-4`, `gpt-3.5-turbo`, or custom
- Configurable temperature, max tokens, and request timeout
- One-click connection test

**3B — Single-patent preview**

- Pick any patent with full text from the database
- Classifies it immediately and displays:
  - GHG Type (`CO2 | CH4 | N2O | HFC | Multiple | Other | Unclear`)
  - Mitigation Mechanism (`capture | avoidance | conversion | substitution | treatment | monitoring | other`)
  - Sector (`oil_and_gas | agriculture | power_generation | waste | industrial | transportation | other`)
  - Confidence (`high | medium | low`)
  - Plain-English 2–3 sentence summary
- Download result as JSON or save directly to the database

**3C/3D — Batch processing & validation** _(in progress)_

---

## Database Schema

All patent data is stored in a single `patents` table in `patents.db`:

| Column                 | Description                                  |
| ---------------------- | -------------------------------------------- |
| `patent_id`            | Primary key — application number             |
| `title`                | Patent title                                 |
| `filing_date`          | Filing date (YYYY-MM-DD)                     |
| `grant_date`           | Grant date (YYYY-MM-DD)                      |
| `status`               | Application status                           |
| `applicant`            | First applicant name                         |
| `inventors`            | Inventor list (JSON)                         |
| `ipc_codes`            | IPC/CPC classification codes (JSON)          |
| `source`               | `"USPTO"` or `"CIPO"`                        |
| `abstract`             | Patent abstract text                         |
| `description`          | Patent description text                      |
| `claims`               | Patent claims text                           |
| `ghg_type`             | AI classification — GHG type                 |
| `mitigation_mechanism` | AI classification — mitigation approach      |
| `sector`               | AI classification — industry sector          |
| `summary`              | AI classification — plain-English summary    |
| `confidence`           | AI classification — confidence level         |
| `scraped_at`           | Timestamp when record was inserted           |
| `classified_at`        | Timestamp when AI classification was written |

---

## Environment Variables

| Variable         | Required    | Description    |
| ---------------- | ----------- | -------------- |
| `OPENAI_API_KEY` | For Stage 3 | OpenAI API key |

Store in a `.env` file in the project root — `python-dotenv` loads it automatically on startup.

---

## Key GHG IPC/CPC Codes

| Code     | Description                                                     |
| -------- | --------------------------------------------------------------- |
| `Y02C`   | Capture, storage, sequestration or disposal of greenhouse gases |
| `Y02E`   | Reduction of greenhouse gas emissions in energy generation      |
| `B01D53` | Gas separation; gas treatment                                   |
| `C10L`   | Fuels; fuel additives; gas purification                         |

---

## Contact

Reach out to kareim.youssef@ucalgary.ca
