"""Tests for transaction tracking endpoints."""

from tests.conftest import month_ym


def test_create_expense_and_income(client, user):
    expense = client.post(
        "/api/v1/transactions",
        headers=user,
        json={"type": "expense", "amount": 25.5, "occurred_on": f"{month_ym()}-10", "category_name": "Food & Dining"},
    )
    assert expense.status_code == 201
    assert expense.json()["amount"] == 25.5
    assert expense.json()["category_name"] == "Food & Dining"

    income = client.post(
        "/api/v1/transactions",
        headers=user,
        json={"type": "income", "amount": 1000, "occurred_on": f"{month_ym()}-01", "category_name": "Salary"},
    )
    assert income.status_code == 201
    assert income.json()["type"] == "income"


def test_create_with_unknown_category_autocreates(client, user):
    response = client.post(
        "/api/v1/transactions",
        headers=user,
        json={"type": "expense", "amount": 10, "occurred_on": f"{month_ym()}-05", "category_name": "Gym"},
    )
    assert response.status_code == 201
    categories = client.get("/api/v1/categories", headers=user).json()
    assert any(c["name"] == "Gym" for c in categories)


def test_create_defaults_to_other_category(client, user):
    response = client.post(
        "/api/v1/transactions",
        headers=user,
        json={"type": "expense", "amount": 10, "occurred_on": f"{month_ym()}-05"},
    )
    assert response.status_code == 201
    assert response.json()["category_name"] == "Other"


def test_create_rejects_nonpositive_amount(client, user):
    response = client.post(
        "/api/v1/transactions",
        headers=user,
        json={"type": "expense", "amount": -5, "occurred_on": f"{month_ym()}-05"},
    )
    assert response.status_code == 422


def test_create_rejects_both_category_id_and_name(client, user):
    response = client.post(
        "/api/v1/transactions",
        headers=user,
        json={"type": "expense", "amount": 5, "occurred_on": f"{month_ym()}-05", "category_id": 1, "category_name": "X"},
    )
    assert response.status_code == 422


def test_list_filters_and_pagination(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 10, "occurred_on": f"{month_ym(0)}-01", "category_name": "Food & Dining"})
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 20, "occurred_on": f"{month_ym(-1)}-02", "category_name": "Shopping"})
    client.post("/api/v1/transactions", headers=user, json={"type": "income", "amount": 500, "occurred_on": f"{month_ym(0)}-03", "category_name": "Salary"})

    all_items = client.get("/api/v1/transactions", headers=user)
    assert all_items.json()["total"] == 3

    expenses = client.get("/api/v1/transactions?type=expense", headers=user)
    assert expenses.json()["total"] == 2

    month_only = client.get("/api/v1/transactions", headers=user, params={"start_date": f"{month_ym(0)}-01", "end_date": f"{month_ym(0)}-31"})
    assert month_only.json()["total"] == 2

    paged = client.get("/api/v1/transactions?limit=1&offset=1", headers=user)
    assert paged.json()["limit"] == 1
    assert len(paged.json()["items"]) == 1


def test_daily_summary(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 30, "occurred_on": f"{month_ym()}-12", "category_name": "Food & Dining"})
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 70, "occurred_on": f"{month_ym()}-12", "category_name": "Transport"})
    client.post("/api/v1/transactions", headers=user, json={"type": "income", "amount": 200, "occurred_on": f"{month_ym()}-12", "category_name": "Salary"})

    summary = client.get("/api/v1/transactions/daily", headers=user, params={"day": f"{month_ym()}-12"}).json()
    assert summary["expenses"] == 100.0
    assert summary["income"] == 200.0
    assert summary["net"] == 100.0
    assert summary["transaction_count"] == 3


def test_monthly_breakdown_returns_all_days(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 5, "occurred_on": f"{month_ym()}-15", "category_name": "Other"})
    breakdown = client.get("/api/v1/transactions/monthly", headers=user, params={"month": month_ym()}).json()
    assert len(breakdown) in (28, 29, 30, 31)
    day15 = next(d for d in breakdown if d["date"] == f"{month_ym()}-15")
    assert day15["expenses"] == 5.0


def test_period_stats(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 10, "occurred_on": f"{month_ym()}-01", "category_name": "Other"})
    stats = client.get("/api/v1/transactions/stats?period=monthly", headers=user).json()
    assert any(s["period"] == month_ym() and s["expenses"] == 10.0 for s in stats)


def test_update_and_delete(client, user):
    created = client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 10, "occurred_on": f"{month_ym()}-01", "category_name": "Other"}).json()
    txid = created["id"]

    updated = client.patch(f"/api/v1/transactions/{txid}", headers=user, json={"amount": 99, "description": "fixed"})
    assert updated.status_code == 200
    assert updated.json()["amount"] == 99.0
    assert updated.json()["description"] == "fixed"

    assert client.delete(f"/api/v1/transactions/{txid}", headers=user).status_code == 204
    assert client.get("/api/v1/transactions", headers=user).json()["total"] == 0


def test_cannot_access_another_users_transaction(client, user):
    created = client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 10, "occurred_on": f"{month_ym()}-01", "category_name": "Other"}).json()

    other = client.post("/api/v1/auth/register", json={"email": "other@example.com", "password": "password123"})
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}

    assert client.get("/api/v1/transactions", headers=other_headers).json()["total"] == 0
    assert client.patch(f"/api/v1/transactions/{created['id']}", headers=other_headers, json={"amount": 1}).status_code == 404
    assert client.delete(f"/api/v1/transactions/{created['id']}", headers=other_headers).status_code == 404
