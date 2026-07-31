"""Tests for the auth module."""


def test_register_and_login_flow(client, user):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "password123"},
    )
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


def test_me_returns_profile(client, user):
    response = client.get("/api/v1/auth/me", headers=user)
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "user@example.com"
    assert body["full_name"] == "Test User"


def test_duplicate_email_is_rejected(client, user):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "user@example.com", "password": "password123"},
    )
    assert response.status_code == 409


def test_login_wrong_password(client, user):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_short_password_rejected(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "x@y.com", "password": "short"},
    )
    assert response.status_code == 422


def test_bad_token_is_rejected(client):
    response = client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-valid-token"}
    )
    assert response.status_code == 401


def test_protected_route_requires_auth(client):
    assert client.get("/api/v1/transactions").status_code == 401
    assert client.get("/api/v1/analytics/summary").status_code == 401
    assert client.get("/api/v1/predict/expenses").status_code == 401
    assert client.post("/api/v1/chat", json={"message": "hi"}).status_code == 401


def test_default_categories_are_seeded(client, user):
    categories = client.get("/api/v1/categories", headers=user)
    assert categories.status_code == 200
    names = {c["name"] for c in categories.json()}
    assert {"Food & Dining", "Transport", "Salary"}.issubset(names)
