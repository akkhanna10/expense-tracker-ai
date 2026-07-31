"""Shared pytest fixtures: an isolated in-memory app per test."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from expensetracker.config import settings
from expensetracker.database import Base, get_db
from expensetracker.main import create_app
from expensetracker.services import forecast_service

settings.auto_create_tables = False
settings.openai_api_key = None


@pytest.fixture()
def engine():
    forecast_service.clear_cache()
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(engine):
    testing_session = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    def override_get_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def user(client) -> dict:
    """Register a fresh user and return auth headers."""
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "user@example.com", "password": "password123", "full_name": "Test User"},
    )
    assert response.status_code == 201
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def month_of(offset: int = 0) -> str:
    """First day of the month offset months from today, as ISO string."""
    from datetime import date

    today = date.today()
    total = today.year * 12 + (today.month - 1) + offset
    return f"{total // 12:04d}-{total % 12 + 1:02d}-01"


def month_ym(offset: int = 0) -> str:
    return month_of(offset)[:7]


@pytest.fixture()
def seed_transactions(client, user):
    """Seed several expense/income transactions and return created ids."""

    def add(amount, category, day=15, kind="expense", month_offset=0):
        ym = month_ym(month_offset)
        response = client.post(
            "/api/v1/transactions",
            headers=user,
            json={
                "type": kind,
                "amount": amount,
                "occurred_on": f"{ym}-{day:02d}",
                "category_name": category,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    return add
