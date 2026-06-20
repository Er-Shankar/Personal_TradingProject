"""JSON API endpoints — called by client-side JS."""

from flask import Blueprint, jsonify, request
from ..services import market

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.route("/signals")
def signals():
    sig  = market.get_signals()
    sig_filter = request.args.get("signal", "")
    if sig_filter and not sig.empty:
        sig = sig[sig["signal"] == sig_filter.upper()]
    return jsonify(sig.head(200).to_dict(orient="records") if not sig.empty else [])


@bp.route("/universe")
def universe():
    index = request.args.get("index", "nifty500")
    u = market.get_universe(index)
    return jsonify(u[["symbol","yf_symbol","company_name","sector"]].to_dict(orient="records"))


@bp.route("/watchlist", methods=["GET","POST","DELETE"])
def watchlist():
    from ..db import get_db
    conn = get_db()
    if request.method == "GET":
        rows = conn.execute("SELECT * FROM watchlist").fetchall()
        conn.close()
        return jsonify([dict(r) for r in rows])
    elif request.method == "POST":
        body = request.get_json()
        conn.execute("INSERT OR IGNORE INTO watchlist(symbol,company) VALUES(?,?)",
                     (body.get("symbol",""), body.get("company","")))
        conn.commit()
        conn.close()
        return jsonify({"ok": True})
    body = request.get_json()
    conn.execute("DELETE FROM watchlist WHERE symbol=?", (body.get("symbol", ""),))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@bp.route("/alerts")
def alerts():
    from ..services.alerts import list_alerts
    return jsonify(list_alerts(request.args.get("unread") == "1"))


@bp.route("/alerts/<int:alert_id>/ack", methods=["POST"])
def alert_ack(alert_id):
    from ..services.alerts import acknowledge
    acknowledge(alert_id)
    return jsonify({"ok": True})


@bp.route("/settings/risk", methods=["GET", "PUT"])
def risk_settings():
    import json
    from ..db import get_db
    conn = get_db()
    if request.method == "PUT":
        value = request.get_json(force=True)
        conn.execute("INSERT OR REPLACE INTO settings(key,value_json,updated_at) VALUES('risk',?,datetime('now'))", (json.dumps(value),))
        conn.commit()
    row = conn.execute("SELECT value_json FROM settings WHERE key='risk'").fetchone(); conn.close()
    return jsonify(json.loads(row[0]))
