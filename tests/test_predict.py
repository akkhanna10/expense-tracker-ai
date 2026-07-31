"""Tests for expense forecasting."""

from tests.conftest import month_ym


def _seed_history(client, user, n_months=8):
    base = 300
    for offset in range(-(n_months - 1), 1):
        client.post(
            "/api/v1/transactions",
            headers=user,
            json={"type": "expense", "amount": base + offset * 15, "occurred_on": f"{month_ym(offset)}-10", "category_name": "Food & Dining"},
        )


def test_forecast_with_enough_history(client, user):
    _seed_history(client, user)
    response = client.get("/api/v1/predict/expenses?months=3", headers=user)
    assert response.status_code == 200
    body = response.json()
    assert len(body["points"]) == 3
    assert body["model_used"] in {"holtwinters", "simple_exponential", "naive_trend", "constant"}
    for point in body["points"]:
        assert point["lower"] <= point["mean"] <= point["upper"]
        assert point["mean"] > 0


def test_forecast_without_history(client, user):
    response = client.get("/api/v1/predict/expenses", headers=user)
    assert response.status_code == 200
    assert response.json()["model_used"] == "insufficient_data"
    assert response.json()["points"] == []


def test_forecast_clamps_months(client, user):
    _seed_history(client, user)
    too_many = client.get("/api/v1/predict/expenses?months=99", headers=user)
    assert too_many.status_code == 200
    assert len(too_many.json()["points"]) == 12

    invalid = client.get("/api/v1/predict/expenses?months=0", headers=user)
    assert invalid.status_code == 422


def test_forecast_is_cached(client, user):
    _seed_history(client, user)
    first = client.get("/api/v1/predict/expenses?months=2", headers=user).json()
    second = client.get("/api/v1/predict/expenses?months=2", headers=user).json()
    assert first == second
