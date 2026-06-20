#!/usr/bin/env python3
"""Generate dated research artifacts and actionable Slack alerts post-market."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
from src.data.universe import load_universe
from src.web import create_app
from src.web.services.research import STRATEGIES, build_recommendation, persist_recommendation
from src.web.services.alerts import create_alert
from src.web.services.research import Alert


def main(universe="nifty50"):
    app = create_app()
    rows = []
    with app.app_context():
        for symbol in load_universe(universe).yf_symbol:
            for strategy in STRATEGIES:
                try:
                    recommendation = build_recommendation(symbol, strategy)
                    persist_recommendation(recommendation)
                    row = recommendation.to_dict(); rows.append(row)
                    if recommendation.setup_state == "READY" and recommendation.actionable:
                        create_alert(Alert("READY", "INFO", symbol, recommendation.trade_plan.next_action, row))
                except Exception as exc:
                    print(f"Skipped {symbol}/{strategy}: {exc}")
        out = Path("data/processed/recommendations"); out.mkdir(parents=True, exist_ok=True)
        flat = pd.json_normalize(rows)
        data_date = flat["data_date"].max() if not flat.empty else pd.Timestamp.today().date().isoformat()
        flat.to_parquet(out / f"{data_date}.parquet", index=False)
        flat.to_parquet(out / "latest.parquet", index=False)
        ready = flat[(flat.setup_state == "READY") & (flat.actionable)] if not flat.empty else flat
        create_alert(Alert("DAILY_SUMMARY", "INFO", universe.upper(), f"Post-market scan complete: {len(ready)} actionable setups"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "nifty50")
