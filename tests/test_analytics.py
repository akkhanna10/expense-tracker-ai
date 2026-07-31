"""Tests for analytics endpoints."""

from tests.conftest import month_ym


def test_summary(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 40, "occurred_on": f"{month_ym()}-01", "category_name": "Food & Dining"})
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 60, "occurred_on": f"{month_ym()}-02", "category_name": "Shopping"})
    client.post("/api/v1/transactions", headers=user, json={"type": "income", "amount": 1000, "occurred_on": f"{month_ym()}-03", "category_name": "Salary"})

    summary = client.get("/api/v1/analytics/summary", headers=user).json()
    assert summary["total_expenses"] == 100.0
    assert summary["total_income"] == 1000.0
    assert summary["net_savings"] == 900.0
    assert summary["transaction_count"] == 3
    assert summary["top_category"] == "Shopping"


def test_category_breakdown(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 30, "occurred_on": f"{month_ym()}-01", "category_name": "Food & Dining"})
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 70, "occurred_on": f"{month_ym()}-02", "category_name": "Shopping"})

    breakdown = client.get("/api/v1/analytics/categories", headers=user).json()
    shopping = next(c for c in breakdown if c["category_name"] == "Shopping")
    assert shopping["amount"] == 70.0
    assert shopping["percentage"] == 70.0
    assert shopping["type"] == "expense"


def test_trends_returns_requested_months(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 10, "occurred_on": f"{month_ym()}-01", "category_name": "Other"})
    trends = client.get("/api/v1/analytics/trends?months=6", headers=user).json()
    assert len(trends) == 6
    assert trends[-1]["expenses"] == 10.0


def test_insights_empty_user(client, user):
    insights = client.get("/api/v1/analytics/insights", headers=user).json()["insights"]
    assert any(i["title"] == "No transactions yet" for i in insights)


def test_insights_with_data(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 50, "occurred_on": f"{month_ym()}-01", "category_name": "Food & Dining"})
    client.post("/api/v1/transactions", headers=user, json={"type": "income", "amount": 1000, "occurred_on": f"{month_ym()}-01", "category_name": "Salary"})

    insights = client.get("/api/v1/analytics/insights", headers=user).json()["insights"]
    titles = {i["title"] for i in insights}
    assert "Spending snapshot" in titles
    assert "Healthy savings rate" in titles
    assert "Top category" in titles


def test_insights_detect_spending_spike(client, user):
    for day in range(1, 9):
        client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 10, "occurred_on": f"{month_ym()}-{day:02d}", "category_name": "Food & Dining"})
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 1000, "occurred_on": f"{month_ym()}-20", "category_name": "Shopping"})

    insights = client.get("/api/v1/analytics/insights", headers=user).json()["insights"]
    assert any(i["title"] == "Spending spike detected" for i in insights)
