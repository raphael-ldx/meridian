"""Stockage local SQLite : un fichier sur la machine, rien d'autre."""

from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

import pandas as pd

from .biomarkers import Measurement, extract_measurements, extract_report_date
from .ingest import ExtractedDocument

SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY,
    file_name TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,
    report_date TEXT,
    ocr_pages INTEGER NOT NULL DEFAULT 0,
    unreadable_pages INTEGER NOT NULL DEFAULT 0,
    text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS measurements (
    report_id INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    biomarker TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    ref_low REAL,
    ref_high REAL,
    PRIMARY KEY (report_id, biomarker)
);
"""


class Store:
    def __init__(self, path: Path | str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)

    def add(self, doc: ExtractedDocument) -> tuple[int, list[Measurement]] | None:
        """Enregistre un compte rendu. Renvoie None s'il a déjà été importé (même contenu)."""
        if self.conn.execute("SELECT 1 FROM reports WHERE sha256 = ?", (doc.sha256,)).fetchone():
            return None
        report_date: date | None = extract_report_date(doc.text)
        measurements = extract_measurements(doc.text)
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO reports (file_name, sha256, report_date, ocr_pages, unreadable_pages, text) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (doc.file_name, doc.sha256, report_date.isoformat() if report_date else None,
                 doc.ocr_pages, doc.unreadable_pages, doc.text),
            )
            report_id = cur.lastrowid
            self.conn.executemany(
                "INSERT INTO measurements VALUES (?, ?, ?, ?, ?, ?)",
                [(report_id, m.biomarker, m.value, m.unit, m.ref_low, m.ref_high) for m in measurements],
            )
        return report_id, measurements

    def measurements(self) -> pd.DataFrame:
        df = pd.read_sql_query(
            "SELECT r.report_date AS date, r.file_name, m.biomarker, m.value, m.unit, m.ref_low, m.ref_high "
            "FROM measurements m JOIN reports r ON r.id = m.report_id "
            "WHERE r.report_date IS NOT NULL ORDER BY r.report_date",
            self.conn,
        )
        df["date"] = pd.to_datetime(df["date"])
        return df

    def reports(self) -> pd.DataFrame:
        return pd.read_sql_query(
            "SELECT r.id, r.report_date AS date, r.file_name, r.ocr_pages, r.unreadable_pages, "
            "COUNT(m.biomarker) AS valeurs FROM reports r LEFT JOIN measurements m ON m.report_id = r.id "
            "GROUP BY r.id ORDER BY r.report_date",
            self.conn,
        )

    def report_texts(self) -> list[tuple[str | None, str, str]]:
        return self.conn.execute("SELECT report_date, file_name, text FROM reports ORDER BY report_date").fetchall()

    def clear(self) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM measurements")
            self.conn.execute("DELETE FROM reports")
