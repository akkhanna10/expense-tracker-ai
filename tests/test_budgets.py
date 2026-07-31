"""Tests for budget management and status tracking."""

from tests.conftest import month_ym


def _create_budget(client, user, limit, month=None, category_id=None):
    payload = {"month": month or month_ym(), "limit_amount": limit}
    if category_id is not None:
        payload["category_id"] = category_id
    return client.post("/api/v1/budgets", headers=user, json=payload)


def test_create_and_list_budget(client, user):
    created = _create_budget(client, user, limit=500)
    assert created.status_code == 201
    assert created.json()["limit_amount"] == 500.0

    listed = client.get("/api/v1/budgets", headers=user)
    assert listed.status_code == 200
    assert len(listed.json()) == 1


def test_duplicate_budget_rejected(client, user):
    assert _create_budget(client, user, 500).status_code == 201
    assert _create_budget(client, user, 600).status_code == 409


def test_invalid_month_rejected(client, user):
    assert _create_budget(client, user, 500, month="not-a-month").status_code == 422


def test_status_over_budget(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 120, "occurred_on": f"{month_ym()}-01", "category_name": "Food & Dining"})
    _create_budget(client, user, limit=100)

    status = client.get("/api/v1/budgets/status", headers=user, params={"month": month_ym()}).json()
    item = status["items"][0]
    assert item["status"] == "over"
    assert item["spent"] == 120.0
    assert item["remaining"] == 0.0
    assert item["percent_used"] == 120.0


def test_status_warning_at_80_percent(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 80, "occurred_on": f"{month_ym()}-01", "category_name": "Food & Dining"})
    _create_budget(client, user, limit=100)

    status = client.get("/api/v1/budgets/status", headers=user, params={"month": month_ym()}).json()
    assert status["items"][0]["status"] == "warning"


def test_status_ok_and_category_scoped_budget(client, user):
    categories = client.get("/api/v1/categories", headers=user).json()
    food = next(c for c in categories if c["name"] == "Food & Dining")

    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 40, "occurred_on": f"{month_ym()}-01", "category_name": "Food & Dining"})
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 200, "occurred_on": f"{month_ym()}-02", "category_name": "Shopping"})

    _create_budget(client, user, limit=100, category_id=food["id"])
    status = client.get("/api/v1/budgets/status", headers=user, params={"month": month_ym()}).json()
    assert status["items"][0]["status"] == "ok"
    assert status["items"][0]["spent"] == 40.0
    assert status["total_spent"] == 40.0


def test_update_and_delete_budget(client, user):
    created = _create_budget(client, user, limit=500).json()
    updated = client.patch(f"/api/v1/budgets/{created['id']}", headers=user, json={"limit_amount": 900})
    assert updated.status_code == 200
    assert updated.json()["limit_amount"] == 900.0

    assert client.delete(f"/api/v1/budgets/{created['id']}", headers=user).status_code == 204
    assert client.get("/api/v1/budgets", headers=user).json() == []
