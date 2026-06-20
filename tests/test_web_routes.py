from src.web import create_app


def test_strategy_lab_honours_drillthrough_selection():
    client = create_app().test_client()
    response = client.get("/strategy-lab?sym=EICHERMOT.NS&strategy=mean_reversion")
    assert response.status_code == 200
    assert b'value="EICHERMOT.NS" selected' in response.data
    assert b'value="mean_reversion" checked' in response.data


def test_alert_and_risk_apis_are_available():
    client = create_app().test_client()
    assert client.get("/api/alerts").status_code == 200
    assert client.get("/api/settings/risk").get_json()["risk_pct"] == .005
