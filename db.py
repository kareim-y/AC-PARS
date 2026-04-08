"""
db.py — SQLite database module for the patent analysis pipeline.

All patent data (metadata + full text + classifications) is stored in a single
`patents` table keyed by application number.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

DB_PATH = Path("patents.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the patents table if it does not exist, and migrate new columns."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS patents (
                patent_id              TEXT PRIMARY KEY,
                title                  TEXT,
                filing_date            TEXT,
                grant_date             TEXT,
                status                 TEXT,
                applicant              TEXT,
                inventors              TEXT,
                ipc_codes              TEXT,
                pct_number             TEXT,
                pct_date               TEXT,
                source                 TEXT,
                abstract               TEXT,
                description            TEXT,
                claims                 TEXT,
                ghg_type               TEXT,
                mitigation_mechanism   TEXT,
                sector                 TEXT,
                summary                TEXT,
                confidence             TEXT,
                validated              INTEGER DEFAULT 0,
                scraped_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                classified_at          TIMESTAMP
            )
        """)
        # Migrate existing databases that predate these columns
        existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(patents)").fetchall()}
        for col, definition in [
            ("pct_number", "TEXT"),
            ("pct_date",   "TEXT"),
            ("validated",  "INTEGER DEFAULT 0"),
        ]:
            if col not in existing_cols:
                conn.execute(f"ALTER TABLE patents ADD COLUMN {col} {definition}")
        conn.commit()


def insert_metadata(records: List[Dict[str, Any]], source: str = "USPTO") -> int:
    """
    Insert or update patent metadata rows (upsert — does not overwrite full text
    or classification fields if they are already populated).

    Returns the number of rows inserted/updated.
    """
    init_db()
    count = 0
    with get_connection() as conn:
        for rec in records:
            patent_id = (
                rec.get("applicationNumberText")
                or rec.get("patent_id")
                or rec.get("id")
            )
            if not patent_id:
                continue

            meta = rec.get("applicationMetaData", {}) or {}

            conn.execute("""
                INSERT INTO patents (
                    patent_id, title, filing_date, grant_date, status,
                    applicant, inventors, ipc_codes, pct_number, pct_date,
                    source, scraped_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(patent_id) DO UPDATE SET
                    title        = COALESCE(excluded.title, patents.title),
                    filing_date  = COALESCE(excluded.filing_date, patents.filing_date),
                    grant_date   = COALESCE(excluded.grant_date, patents.grant_date),
                    status       = COALESCE(excluded.status, patents.status),
                    applicant    = COALESCE(excluded.applicant, patents.applicant),
                    inventors    = COALESCE(excluded.inventors, patents.inventors),
                    ipc_codes    = COALESCE(excluded.ipc_codes, patents.ipc_codes),
                    pct_number   = COALESCE(excluded.pct_number, patents.pct_number),
                    pct_date     = COALESCE(excluded.pct_date, patents.pct_date),
                    source       = COALESCE(excluded.source, patents.source)
            """, (
                str(patent_id),
                meta.get("inventionTitle") or rec.get("title"),
                meta.get("filingDate") or rec.get("filing_date"),
                meta.get("grantDate") or rec.get("grant_date"),
                meta.get("applicationStatusDescriptionText") or rec.get("status"),
                meta.get("firstApplicantName") or rec.get("applicant"),
                _serialize(meta.get("inventorBag") or rec.get("inventors")),
                _serialize(meta.get("cpcClassificationBag") or rec.get("ipc_codes")),
                meta.get("pctPublicationNumber") or rec.get("pct_number"),
                meta.get("pctPublicationDate") or rec.get("pct_date"),
                source,
                datetime.utcnow().isoformat(),
            ))
            count += 1
        conn.commit()
    return count


def update_full_text(
    patent_id: str,
    abstract: str,
    description: str,
    claims: str,
) -> None:
    """
    Write abstract, description, and claims for a patent.
    Creates a minimal row if the patent_id does not exist yet (upsert).
    """
    init_db()
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO patents (patent_id, abstract, description, claims, scraped_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(patent_id) DO UPDATE SET
                abstract    = excluded.abstract,
                description = excluded.description,
                claims      = excluded.claims
        """, (patent_id, abstract, description, claims, datetime.utcnow().isoformat()))
        conn.commit()


def update_classification(
    patent_id: str,
    ghg_type: str,
    mitigation_mechanism: str,
    sector: str,
    summary: str,
    confidence: str,
    validated: bool = False,
) -> None:
    """Write AI classification results for a patent."""
    init_db()
    with get_connection() as conn:
        conn.execute("""
            UPDATE patents
            SET ghg_type = ?, mitigation_mechanism = ?, sector = ?,
                summary = ?, confidence = ?, classified_at = ?,
                validated = ?
            WHERE patent_id = ?
        """, (
            ghg_type, mitigation_mechanism, sector,
            summary, confidence, datetime.utcnow().isoformat(),
            1 if validated else 0,
            patent_id,
        ))
        conn.commit()


def get_unclassified(limit: int = 0) -> List[Dict[str, Any]]:
    """Return patents that have full text but no classification yet."""
    init_db()
    sql = """
        SELECT * FROM patents
        WHERE abstract IS NOT NULL AND abstract != ''
          AND (ghg_type IS NULL OR ghg_type = '')
        ORDER BY scraped_at ASC
    """
    if limit:
        sql += f" LIMIT {int(limit)}"
    with get_connection() as conn:
        rows = conn.execute(sql).fetchall()
    return [dict(r) for r in rows]


def get_all_ids() -> List[str]:
    """Return all patent_id values currently in the database."""
    init_db()
    with get_connection() as conn:
        rows = conn.execute("SELECT patent_id FROM patents").fetchall()
    return [r["patent_id"] for r in rows]


def get_all() -> pd.DataFrame:
    """Return all patents as a DataFrame."""
    init_db()
    with get_connection() as conn:
        return pd.read_sql_query("SELECT * FROM patents ORDER BY scraped_at DESC", conn)


def export_to_csv(path: Path) -> None:
    """Export the full patents table to a CSV file."""
    df = get_all()
    df.to_csv(path, index=False)


def import_from_csv(path: Path, source: str = "CIPO") -> int:
    """
    Import a CSV (e.g., from cipo_scrapper.py) into the patents table.
    Column mapping is done by best-effort matching of common header names.
    """
    df = pd.read_csv(path, dtype=str).fillna("")
    col = {c.lower().replace(" ", "_"): c for c in df.columns}

    def get(row: Any, *keys: str) -> str:
        for k in keys:
            if k in col:
                v = row[col[k]]
                return str(v) if v else ""
        return ""

    records = []
    for _, row in df.iterrows():
        records.append({
            "patent_id": get(row, "patent_id", "application_number", "patent_number", "application number"),
            "title": get(row, "title", "invention_title"),
            "filing_date": get(row, "filing_date", "date_filed"),
            "grant_date": get(row, "grant_date", "date_published", "date published"),
            "status": get(row, "status"),
            "applicant": get(row, "applicant", "applicants"),
            "inventors": get(row, "inventors", "inventor"),
            "ipc_codes": get(row, "ipc_codes", "ipc", "cpc", "international_patent_classification_(ipc)"),
            "pct_number": get(row, "pct_number", "international_publication_number"),
            "abstract": get(row, "abstract"),
            "claims": get(row, "claims"),
        })

    init_db()
    count = 0
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        for rec in records:
            if not rec["patent_id"]:
                continue
            conn.execute("""
                INSERT INTO patents (
                    patent_id, title, filing_date, grant_date, status,
                    applicant, inventors, ipc_codes, pct_number, source,
                    abstract, claims, scraped_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(patent_id) DO UPDATE SET
                    title       = COALESCE(excluded.title, patents.title),
                    filing_date = COALESCE(excluded.filing_date, patents.filing_date),
                    grant_date  = COALESCE(excluded.grant_date, patents.grant_date),
                    status      = COALESCE(excluded.status, patents.status),
                    applicant   = COALESCE(excluded.applicant, patents.applicant),
                    inventors   = COALESCE(excluded.inventors, patents.inventors),
                    ipc_codes   = COALESCE(excluded.ipc_codes, patents.ipc_codes),
                    pct_number  = COALESCE(excluded.pct_number, patents.pct_number),
                    abstract    = COALESCE(excluded.abstract, patents.abstract),
                    claims      = COALESCE(excluded.claims, patents.claims)
            """, (
                rec["patent_id"], rec["title"], rec["filing_date"], rec["grant_date"],
                rec["status"], rec["applicant"], rec["inventors"], rec["ipc_codes"],
                rec["pct_number"], source, rec["abstract"], rec["claims"], now,
            ))
            count += 1
        conn.commit()
    return count


def stats() -> Dict[str, int]:
    """Return row counts for dashboard display."""
    init_db()
    with get_connection() as conn:
        total = conn.execute("SELECT COUNT(*) FROM patents").fetchone()[0]
        with_text = conn.execute(
            "SELECT COUNT(*) FROM patents WHERE abstract IS NOT NULL AND abstract != ''"
        ).fetchone()[0]
        classified = conn.execute(
            "SELECT COUNT(*) FROM patents WHERE ghg_type IS NOT NULL AND ghg_type != ''"
        ).fetchone()[0]
    return {"total": total, "with_full_text": with_text, "classified": classified}


def _serialize(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(value)
