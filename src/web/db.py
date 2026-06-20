"""SQLite setup for watchlists, saved screens, and journal entries."""

import sqlite3
from pathlib import Path

_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "terminal.db"


def get_db():
    conn = sqlite3.connect(_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(app):
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS watchlist (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol  TEXT NOT NULL UNIQUE,
            company TEXT,
            added   TEXT DEFAULT (date('now'))
        );

        CREATE TABLE IF NOT EXISTS saved_screens (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL UNIQUE,
            preset      TEXT,
            filters_json TEXT,
            created     TEXT DEFAULT (date('now'))
        );

        CREATE TABLE IF NOT EXISTS journal (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol       TEXT NOT NULL,
            setup        TEXT,
            entry_date   TEXT,
            exit_date    TEXT,
            entry_price  REAL,
            exit_price   REAL,
            pl_pct       REAL,
            strategy_tag TEXT,
            notes        TEXT,
            emotion_tag  TEXT,
            created      TEXT DEFAULT (date('now'))
        );

        CREATE TABLE IF NOT EXISTS backtest_history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol      TEXT,
            strategy    TEXT,
            params_json TEXT,
            cagr        REAL,
            sharpe      REAL,
            max_dd      REAL,
            win_rate    REAL,
            run_at      TEXT DEFAULT (datetime('now'))
        );
    """)
    conn.commit()
    conn.close()
