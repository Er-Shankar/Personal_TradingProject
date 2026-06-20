from src.web.services.research import position_size


def test_position_size_obeys_risk_and_exposure_caps():
    sizing = position_size(100, 95, capital=100_000, risk_pct=.005, max_position_pct=.10)
    assert sizing.quantity == 100
    assert sizing.max_loss == 500
    assert sizing.capital_required == 10_000


def test_missing_stop_is_not_actionable():
    assert not position_size(100, None).allowed


def test_eichermot_mean_reversion_is_wait_not_generic_buy():
    from pathlib import Path
    import pytest
    if not Path("data/raw/EICHERMOT.NS.parquet").exists():
        pytest.skip("EICHERMOT fixture not downloaded")
    from src.web import create_app
    from src.web.services.research import build_recommendation
    app = create_app()
    with app.app_context():
        result = build_recommendation("EICHERMOT.NS", "mean_reversion")
    assert result.setup_state == "WAIT"
    assert not result.actionable
    assert result.trade_plan.estimated_entry is None
    # The generic score is deliberately retained only as contrasting context.
    assert "signal" in result.market_context
