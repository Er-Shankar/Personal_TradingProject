"""Persistent dashboard alerts and optional Slack delivery."""
import hashlib
import json
import os
import requests
from ..db import get_db
from .research import Alert


def create_alert(alert: Alert) -> bool:
    key = hashlib.sha256(f"{alert.alert_type}|{alert.symbol}|{alert.message}".encode()).hexdigest()
    conn = get_db()
    try:
        cur = conn.execute("INSERT OR IGNORE INTO alerts(dedupe_key,alert_type,severity,symbol,message,payload_json) VALUES(?,?,?,?,?,?)",
                           (key, alert.alert_type, alert.severity, alert.symbol, alert.message, json.dumps(alert.payload, default=str)))
        conn.commit()
        created = cur.rowcount > 0
    finally:
        conn.close()
    if created:
        deliver_slack(alert, key)
    return created


def deliver_slack(alert: Alert, dedupe_key: str = "") -> bool:
    webhook = os.getenv("SLACK_WEBHOOK_URL")
    if not webhook:
        return False
    try:
        response = requests.post(webhook, json={"text": f"[{alert.severity}] {alert.symbol} — {alert.message}"}, timeout=10)
        response.raise_for_status()
        if dedupe_key:
            conn = get_db(); conn.execute("UPDATE alerts SET delivered=1 WHERE dedupe_key=?", (dedupe_key,)); conn.commit(); conn.close()
        return True
    except requests.RequestException:
        return False


def list_alerts(unread_only=False):
    conn = get_db()
    sql = "SELECT * FROM alerts" + (" WHERE acknowledged=0" if unread_only else "") + " ORDER BY created_at DESC"
    rows = [dict(r) for r in conn.execute(sql).fetchall()]
    conn.close()
    return rows


def acknowledge(alert_id: int):
    conn = get_db(); conn.execute("UPDATE alerts SET acknowledged=1 WHERE id=?", (alert_id,)); conn.commit(); conn.close()
