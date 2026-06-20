# Changelog

All significant project changes are recorded here. Dates use Asia/Kolkata time.

## 2026-06-21 — Evidence-Based Swing-Trading Research Terminal

### Added

- Flask/HTMX/Plotly research terminal as the primary dashboard, while retaining the Streamlit dashboard as a legacy interface.
- Eight single-stock strategies: EMA Cross, ADX EMA Cross, SuperTrend, RSI Mean Reversion, Z-Score Reversion, 52-week Breakout, Donchian and 52-week Momentum.
- Stock Recommendations page with an opportunity funnel, strategy comparison, strict setup status and drill-through actions.
- Decision Dossier tracing market regime → stock evidence → strategy validation → current setup → trade plan → position size → monitoring and audit history.
- Strategy-specific states: `WAIT`, `READY`, `ACTIVE`, `EXIT` and `INVALID`.
- Rolling three-year/one-year walk-forward validation, strict eligibility rules and nearby-parameter stability checks.
- Market-regime classification, liquidity checks, 63-day relative strength versus Nifty and data-freshness checks.
- Default position sizing based on ₹1,00,000 capital, 0.5% risk and 10% maximum single-position exposure.
- SQLite persistence for validations, recommendations, trade plans, settings and deduplicated alerts.
- Dashboard Alert Center and optional Slack delivery through `SLACK_WEBHOOK_URL`.
- JSON/CSV Decision Dossier exports and JSON APIs for decisions, validation, trade plans, alerts and risk settings.
- Post-market `scripts/daily_research.py` job producing dated/latest Parquet research artifacts.
- Nifty 100 and Nifty 200 cached universes.
- Automated tests for ledger reconciliation, gap stops, idle cash, position sizing, Flask drill-through and EICHERMOT behavior.

### Changed

- Rebuilt the backtest engine as a daily cash/position ledger using next-open execution.
- Added configurable brokerage, STT and slippage, plus gross/net returns and total costs.
- Added ATR protective stops, gap-through-stop behavior, trailing stops and time stops based on strategy family.
- Added MAE, MFE and explicit exit reasons to completed trades.
- Corrected Strategy Lab query-string preselection and latest-first trade display.
- Separated the generic technical BUY/SELL score from strategy-specific live signals; it is now context only.
- Moved Flask secret configuration to `FLASK_SECRET_KEY`.
- Extended the weekday GitHub workflow to run validated research and optional Slack alerts after refreshing data/signals.
- Updated README and CLAUDE documentation for the new architecture and commands.

### Verified

- Eight automated tests pass under Python 3.11.
- Flask home, EICHERMOT Decision Dossier, validation, trade-plan and alert endpoints return HTTP 200.
- EICHERMOT RSI Mean Reversion correctly reports `WAIT`, not a fresh entry, after its June 2026 exit.
- Its generic technical `BUY` remains visible only as contrasting market context.

### Local operation

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run_web.py --no-debug
```

Dashboard: <http://127.0.0.1:5001>

### Known limitations / next work

- Historical tests still use current index constituents, so survivorship bias remains disclosed.
- Point-in-time constituents, full fundamental valuation analysis and broker execution are not implemented.
- The Flask server is a development server; production deployment needs a production WSGI server and authentication.
- Slack delivery requires a configured repository/environment secret and has not been exercised without a real webhook.
