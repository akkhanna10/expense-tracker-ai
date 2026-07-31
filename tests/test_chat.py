"""Tests for the intelligent assistant (rule-based path, no API key)."""

from tests.conftest import month_ym


def test_greeting(client, user):
    reply = client.post("/api/v1/chat", headers=user, json={"message": "hello there"}).json()
    assert reply["source"] == "rules"
    assert reply["reply"]


def test_how_much_spent(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 123, "occurred_on": f"{month_ym()}-05", "category_name": "Food & Dining"})
    client.post("/api/v1/transactions", headers=user, json={"type": "income", "amount": 1000, "occurred_on": f"{month_ym()}-05", "category_name": "Salary"})

    reply = client.post("/api/v1/chat", headers=user, json={"message": "how much did I spend this month?"}).json()
    assert reply["source"] == "rules"
    assert "$123.00" in reply["reply"]


def test_predict_question(client, user):
    for offset in range(-6, 1):
        client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 200 + offset, "occurred_on": f"{month_ym(offset)}-10", "category_name": "Food & Dining"})

    reply = client.post("/api/v1/chat", headers=user, json={"message": "predict my future expenses"}).json()
    assert reply["source"] == "rules"
    assert reply["reply"]
    assert "project" in reply["reply"].lower()


def test_top_categories(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 80, "occurred_on": f"{month_ym()}-01", "category_name": "Shopping"})
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 20, "occurred_on": f"{month_ym()}-02", "category_name": "Food & Dining"})

    reply = client.post("/api/v1/chat", headers=user, json={"message": "what are my top spending categories?"}).json()
    assert reply["source"] == "rules"
    assert "Shopping" in reply["reply"]


def test_unknown_question_returns_snapshot(client, user):
    client.post("/api/v1/transactions", headers=user, json={"type": "expense", "amount": 5, "occurred_on": f"{month_ym()}-01", "category_name": "Other"})
    reply = client.post("/api/v1/chat", headers=user, json={"message": "tell me something interesting"}).json()
    assert reply["source"] == "rules"
    assert reply["reply"]


def test_empty_message_rejected(client, user):
    assert client.post("/api/v1/chat", headers=user, json={"message": ""}).status_code == 422
