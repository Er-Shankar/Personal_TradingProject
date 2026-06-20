"""Evidence, setup-state and position-sizing services used by UI and exports."""

from __future__ import annotations
from dataclasses import asdict, dataclass, field
from datetime import date
import importlib
import json
import math
import pandas as pd

METHODOLOGY_VERSION = "2.0"
STRATEGIES = {
    "ema_cross": ("EMA Cross", "src.backtest.strategies.ema_cross", {"bullish_trend", "low_volatility"}),
    "adx_ema_cross": ("ADX EMA Cross", "src.backtest.strategies.adx_ema_cross", {"bullish_trend"}),
    "supertrend": ("SuperTrend", "src.backtest.strategies.supertrend", {"bullish_trend", "high_volatility"}),
    "mean_reversion": ("Mean Reversion", "src.backtest.strategies.mean_reversion", {"range_bound", "bullish_trend"}),
    "zscore_reversion": ("Z-Score Reversion", "src.backtest.strategies.zscore_reversion", {"range_bound", "bullish_trend"}),
    "breakout": ("Breakout", "src.backtest.strategies.breakout", {"bullish_trend", "high_volatility"}),
    "donchian": ("Donchian", "src.backtest.strategies.donchian", {"bullish_trend", "high_volatility"}),
    "momentum_52w": ("52W Momentum", "src.backtest.strategies.momentum_52w", {"bullish_trend"}),
}


@dataclass
class ValidationResult:
    strategy: str
    eligible: bool
    total_trades: int
    oos_trades: int
    oos_sharpe: float
    oos_profit_factor: float
    oos_max_drawdown: float
    positive_fold_pct: float
    median_expectancy: float
    stable: bool
    folds: list[dict] = field(default_factory=list)
    rejection_reasons: list[str] = field(default_factory=list)
    methodology_version: str = METHODOLOGY_VERSION

    def to_dict(self): return asdict(self)


@dataclass
class PositionSizing:
    capital: float
    risk_pct: float
    risk_budget: float
    risk_per_share: float
    quantity: int
    capital_required: float
    max_loss: float
    allowed: bool
    reason: str = ""

    def to_dict(self): return asdict(self)


@dataclass
class TradePlan:
    symbol: str
    strategy: str
    setup_state: str
    signal_date: str
    entry_method: str
    estimated_entry: float | None
    stop_loss: float | None
    one_r: float | None
    two_r: float | None
    strategy_exit: str
    time_stop: str
    invalidation: list[str]
    sizing: PositionSizing
    next_action: str

    def to_dict(self):
        value = asdict(self)
        value["sizing"] = self.sizing.to_dict()
        return value


@dataclass
class Recommendation:
    symbol: str
    strategy: str
    setup_state: str
    actionable: bool
    regime: str
    data_date: str
    validation: ValidationResult
    trade_plan: TradePlan
    evidence: list[dict]
    market_context: dict
    methodology_version: str = METHODOLOGY_VERSION

    def to_dict(self):
        value = asdict(self)
        value["validation"] = self.validation.to_dict()
        value["trade_plan"] = self.trade_plan.to_dict()
        return value


@dataclass
class Alert:
    alert_type: str
    severity: str
    symbol: str
    message: str
    payload: dict = field(default_factory=dict)


def classify_regime(nifty: pd.DataFrame) -> str:
    if nifty.empty or len(nifty) < 200:
        return "unknown"
    close = nifty["close"]
    ema50 = close.ewm(span=50, adjust=False).mean().iloc[-1]
    ema200 = close.ewm(span=200, adjust=False).mean().iloc[-1]
    volatility = close.pct_change().tail(20).std() * math.sqrt(252)
    if volatility > 0.25:
        return "high_volatility"
    if close.iloc[-1] > ema50 > ema200:
        return "bullish_trend"
    if close.iloc[-1] < ema50 < ema200:
        return "bearish_trend"
    if volatility < 0.12:
        return "low_volatility"
    return "range_bound"


def position_size(entry: float | None, stop: float | None, capital=100_000, risk_pct=.005,
                  max_position_pct=.10) -> PositionSizing:
    budget = capital * risk_pct
    if not entry or not stop or entry <= stop:
        return PositionSizing(capital, risk_pct, budget, 0, 0, 0, 0, False, "No executable entry/stop")
    risk_share = entry - stop
    qty_risk = math.floor(budget / risk_share)
    qty_exposure = math.floor((capital * max_position_pct) / entry)
    qty = max(0, min(qty_risk, qty_exposure))
    return PositionSizing(capital, risk_pct, round(budget, 2), round(risk_share, 2), qty,
                          round(qty * entry, 2), round(qty * risk_share, 2), qty > 0,
                          "" if qty else "One share exceeds risk/exposure limit")


def _aggregate_oos(folds: list[dict]) -> tuple[int, float, float, float, float, float]:
    valid = [f for f in folds if f.get("trades", 0)]
    if not valid:
        return 0, 0, 0, 0, 0, 0
    trades = sum(f["trades"] for f in valid)
    return (trades, sum(f["sharpe"] * f["trades"] for f in valid) / trades,
            sum(f["profit_factor"] * f["trades"] for f in valid if math.isfinite(f["profit_factor"])) / max(1, sum(f["trades"] for f in valid if math.isfinite(f["profit_factor"]))),
            min(f["max_drawdown"] for f in valid),
            sum(f["total_return"] > 0 for f in valid) / len(valid) * 100,
            float(pd.Series([f["expectancy"] for f in valid]).median()))


def validate_strategy(df: pd.DataFrame, strategy_key: str) -> ValidationResult:
    from src.backtest.engine import run_backtest
    label, module_path, _ = STRATEGIES[strategy_key]
    fn = importlib.import_module(module_path).generate_signals
    full_metrics, _, _ = run_backtest(fn(df.copy()))
    folds = []
    first_year, last_year = int(df.date.dt.year.min()), int(df.date.dt.year.max())
    # Three-year context followed by an unseen calendar year; signals are calculated
    # with the context, while metrics count only the test slice.
    for test_year in range(first_year + 3, last_year + 1):
        context = df[(df.date >= pd.Timestamp(test_year - 3, 1, 1)) &
                     (df.date < pd.Timestamp(test_year + 1, 1, 1))].copy()
        if len(context) < 300:
            continue
        signalled = fn(context)
        test = signalled[signalled.date >= pd.Timestamp(test_year, 1, 1)].reset_index(drop=True)
        metrics, _, _ = run_backtest(test)
        if "error" not in metrics:
            folds.append({"year": test_year, "trades": metrics["total_trades"],
                          "sharpe": metrics["sharpe"], "profit_factor": metrics["profit_factor"],
                          "max_drawdown": metrics["max_drawdown"], "total_return": metrics["total_return"],
                          "expectancy": metrics["expectancy"]})
    oos_trades, sharpe, pf, maxdd, positive, expectancy = _aggregate_oos(folds)
    total = int(full_metrics.get("total_trades", 0))
    # Nearby-parameter robustness: at least two of three neighbouring variants
    # must remain profitable after costs. Strategies without exposed parameters
    # use fold stability as their robustness test.
    variants = {
        "mean_reversion": [{"oversold": 30, "overbought": 65}, {"oversold": 35, "overbought": 65}, {"oversold": 40, "overbought": 65}],
        "zscore_reversion": [{"period": 15}, {"period": 20}, {"period": 25}],
        "breakout": [{"vol_multiplier": 1.25}, {"vol_multiplier": 1.5}, {"vol_multiplier": 1.75}],
        "donchian": [{"entry_period": 15}, {"entry_period": 20}, {"entry_period": 25}],
    }.get(strategy_key, [])
    if variants:
        profitable = 0
        for params in variants:
            try:
                metrics, _, _ = run_backtest(fn(df.copy(), **params))
                profitable += metrics.get("total_return", 0) > 0
            except (TypeError, ValueError):
                pass
        stable = profitable >= 2
    else:
        stable = len(folds) >= 3 and positive >= 60
    checks = [(total >= 20, "Fewer than 20 total trades"), (oos_trades >= 10, "Fewer than 10 OOS trades"),
              (sharpe >= .5, "OOS Sharpe below 0.5"), (pf >= 1.3, "OOS profit factor below 1.3"),
              (maxdd >= -25, "OOS drawdown exceeds 25%"), (positive >= 60, "Fewer than 60% positive OOS folds"),
              (expectancy > 0, "Median OOS expectancy is not positive"), (stable, "Insufficient fold stability")]
    rejected = [reason for passed, reason in checks if not passed]
    return ValidationResult(label, not rejected, total, oos_trades, round(sharpe, 3), round(pf, 2),
                            round(maxdd, 2), round(positive, 1), round(expectancy, 2), stable, folds, rejected)


def _setup_state(signalled: pd.DataFrame, eligible: bool, stale: bool) -> tuple[str, bool, str]:
    if stale:
        return "INVALID", False, "Refresh stale market data"
    nonzero = signalled.index[signalled.signal != 0].tolist()
    if not nonzero:
        return "WAIT", False, "Wait for the strategy entry trigger"
    last_idx = nonzero[-1]
    active = signalled.loc[last_idx, "signal"] == 1
    latest_trigger = last_idx == signalled.index[-1]
    if active and latest_trigger:
        return "READY", eligible, "Enter at next session open if limits remain valid" if eligible else "Research only — validation gate failed"
    if active:
        return "ACTIVE", eligible, "Monitor strategy and protective exits" if eligible else "Research only — validation gate failed"
    return "WAIT", False, "Previous position exited; wait for a new entry trigger"


def build_recommendation(symbol: str, strategy_key: str, capital=100_000, risk_pct=.005) -> Recommendation:
    from src.data.downloader import load_symbol
    from src.analysis.indicators import add_all_indicators
    from src.signals.generator import load_latest_signals
    from .market import get_nifty
    data = add_all_indicators(load_symbol(symbol))
    data["date"] = pd.to_datetime(data["date"])
    validation = validate_strategy(data, strategy_key)
    label, module_path, regimes = STRATEGIES[strategy_key]
    signalled = importlib.import_module(module_path).generate_signals(data.copy())
    latest = signalled.iloc[-1]
    nifty = get_nifty(years=3)
    regime = classify_regime(nifty)
    freshness = (pd.Timestamp.today().normalize() - pd.Timestamp(latest.date).normalize()).days
    stale = freshness > 4
    compatible = regime in regimes
    if not compatible:
        validation.eligible = False
        validation.rejection_reasons.append(f"Strategy incompatible with {regime} regime")
    state, actionable, action = _setup_state(signalled, validation.eligible, stale)
    atr, entry = float(latest.get("atr_14", 0)), float(latest.close)
    stop = entry - 2 * atr if state in {"READY", "ACTIVE"} and atr else None
    sizing = position_size(entry if stop else None, stop, capital, risk_pct)
    profile = signalled.attrs.get("risk_profile", "none")
    exit_text = "RSI crosses above 65" if strategy_key == "mean_reversion" else "Strategy reversal signal"
    plan = TradePlan(symbol, label, state, str(pd.Timestamp(latest.date).date()),
                     "Next session open after entry trigger", round(entry, 2) if stop else None,
                     round(stop, 2) if stop else None, round(entry + (entry-stop), 2) if stop else None,
                     round(entry + 2*(entry-stop), 2) if stop else None, exit_text,
                     "90 trading days" if profile == "reversion" else "None",
                     ["Data becomes stale", "Validation gate fails", "Portfolio limit exceeded"], sizing, action)
    evidence = [{"label": "Price above EMA200", "passed": bool(latest.close > latest.ema_200),
                 "value": round(float(latest.close), 2), "threshold": round(float(latest.ema_200), 2)},
                {"label": "Liquidity", "passed": bool((signalled.close * signalled.volume).tail(20).median() > 10_000_000),
                 "value": round(float((signalled.close * signalled.volume).tail(20).median()), 0), "threshold": 10_000_000}]
    if len(signalled) >= 63 and len(nifty) >= 63:
        stock_return = float(signalled.close.iloc[-1] / signalled.close.iloc[-63] - 1) * 100
        nifty_return = float(nifty.close.iloc[-1] / nifty.close.iloc[-63] - 1) * 100
        evidence.append({"label": "63-day relative strength vs Nifty", "passed": stock_return > nifty_return,
                         "value": round(stock_return - nifty_return, 2), "threshold": 0})
    evidence.append({"label": "Data freshness", "passed": not stale, "value": freshness, "threshold": 4})
    context = {}
    try:
        signals = load_latest_signals(); match = signals[signals.yf_symbol == symbol]
        if not match.empty:
            row = match.iloc[0]; context = {"signal": row.signal, "score": int(row.score), "reasons": row.reasons}
    except Exception:
        pass
    return Recommendation(symbol, label, state, actionable and sizing.allowed, regime,
                          str(pd.Timestamp(latest.date).date()), validation, plan, evidence, context)


def dumps(value) -> str:
    return json.dumps(value.to_dict() if hasattr(value, "to_dict") else value, default=str, indent=2)


def persist_recommendation(recommendation: Recommendation) -> int:
    """Append an auditable recommendation, validation and plan snapshot."""
    from ..db import get_db
    r, v, p = recommendation, recommendation.validation, recommendation.trade_plan
    conn = get_db()
    conn.execute("INSERT INTO strategy_validations(symbol,strategy,methodology_version,eligible,metrics_json,rejection_reasons_json,data_date) VALUES(?,?,?,?,?,?,?)",
                 (r.symbol, r.strategy, r.methodology_version, int(v.eligible), json.dumps(v.to_dict(), default=str),
                  json.dumps(v.rejection_reasons), r.data_date))
    cur = conn.execute("INSERT INTO recommendations(symbol,strategy,regime,setup_state,actionable,score,evidence_json,methodology_version,data_date) VALUES(?,?,?,?,?,?,?,?,?)",
                       (r.symbol, r.strategy, r.regime, r.setup_state, int(r.actionable), r.market_context.get("score", 0),
                        json.dumps(r.evidence, default=str), r.methodology_version, r.data_date))
    recommendation_id = cur.lastrowid
    conn.execute("INSERT INTO trade_plans(recommendation_id,symbol,strategy,lifecycle_state,trigger_json,entry_price,stop_loss,exit_rules_json,quantity,risk_amount,payload_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                 (recommendation_id, r.symbol, r.strategy, r.setup_state, json.dumps({"signal_date": p.signal_date}),
                  p.estimated_entry, p.stop_loss, json.dumps({"strategy_exit": p.strategy_exit, "time_stop": p.time_stop}),
                  p.sizing.quantity, p.sizing.max_loss, json.dumps(p.to_dict(), default=str)))
    conn.commit(); conn.close()
    return recommendation_id
