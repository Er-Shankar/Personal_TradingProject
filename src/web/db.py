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

        CREATE TABLE IF NOT EXISTS strategy_validations (
            id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL,
            strategy TEXT NOT NULL, methodology_version TEXT NOT NULL,
            eligible INTEGER NOT NULL, metrics_json TEXT NOT NULL,
            rejection_reasons_json TEXT, data_date TEXT, created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS recommendations (
            id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL,
            strategy TEXT NOT NULL, regime TEXT, setup_state TEXT NOT NULL,
            actionable INTEGER NOT NULL, score REAL, evidence_json TEXT,
            methodology_version TEXT NOT NULL, data_date TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS trade_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT, recommendation_id INTEGER,
            symbol TEXT NOT NULL, strategy TEXT NOT NULL, lifecycle_state TEXT NOT NULL,
            trigger_json TEXT, entry_price REAL, stop_loss REAL, exit_rules_json TEXT,
            quantity INTEGER, risk_amount REAL, payload_json TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(recommendation_id) REFERENCES recommendations(id)
        );
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, dedupe_key TEXT NOT NULL UNIQUE,
            alert_type TEXT NOT NULL, severity TEXT NOT NULL, symbol TEXT,
            message TEXT NOT NULL, payload_json TEXT, delivered INTEGER DEFAULT 0,
            acknowledged INTEGER DEFAULT 0, created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at TEXT DEFAULT (datetime('now'))
        );
        INSERT OR IGNORE INTO settings(key, value_json) VALUES
            ('risk', '{"capital":100000,"risk_pct":0.005,"max_position_pct":0.10,"max_sector_pct":0.25,"max_positions":8}');
    """)
    conn.commit()
    conn.close()
