import csv
import io
import json
from flask import Blueprint, Response, jsonify, render_template, request
from ..services.research import STRATEGIES, build_recommendation

bp = Blueprint("decision", __name__)


def _build(symbol, strategy):
    if strategy not in STRATEGIES:
        strategy = "mean_reversion"
    capital = float(request.args.get("capital", 100000))
    risk = float(request.args.get("risk_pct", .005))
    return build_recommendation(symbol, strategy, capital, risk), strategy


@bp.route("/decision/<symbol>/<strategy>")
def dossier(symbol, strategy):
    recommendation, key = _build(symbol, strategy)
    from ..db import get_db
    conn = get_db()
    history = [dict(row) for row in conn.execute(
        "SELECT setup_state,actionable,data_date,created_at FROM recommendations WHERE symbol=? AND strategy=? ORDER BY created_at DESC LIMIT 20",
        (symbol, recommendation.strategy)).fetchall()]
    conn.close()
    return render_template("decision.html", recommendation=recommendation, strategy_key=key, history=history)


@bp.route("/api/decision/<symbol>/<strategy>")
def decision_json(symbol, strategy):
    recommendation, _ = _build(symbol, strategy)
    return jsonify(recommendation.to_dict())


@bp.route("/api/validation/<symbol>/<strategy>")
def validation_json(symbol, strategy):
    recommendation, _ = _build(symbol, strategy)
    return jsonify(recommendation.validation.to_dict())


@bp.route("/api/trade-plan/<symbol>/<strategy>")
def trade_plan_json(symbol, strategy):
    recommendation, _ = _build(symbol, strategy)
    return jsonify(recommendation.trade_plan.to_dict())


@bp.route("/export/decision/<symbol>/<strategy>.<fmt>")
def export(symbol, strategy, fmt):
    recommendation, _ = _build(symbol, strategy)
    payload = recommendation.to_dict()
    if fmt == "json":
        return Response(json.dumps(payload, default=str, indent=2), mimetype="application/json",
                        headers={"Content-Disposition": f"attachment; filename={symbol}-{strategy}.json"})
    output = io.StringIO(); writer = csv.writer(output); writer.writerow(["field", "value"])
    for key, value in payload.items(): writer.writerow([key, json.dumps(value, default=str) if isinstance(value, (dict, list)) else value])
    return Response(output.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={symbol}-{strategy}.csv"})
