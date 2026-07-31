"""Pydantic schemas for request/response validation."""

import math
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from expensetracker.models import TxType


class OrmModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _round_float(value: float | Decimal) -> float:
    if isinstance(value, Decimal):
        return float(value)
    if not math.isfinite(value):
        return 0.0
    return round(value, 2)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


class UserRead(OrmModel):
    id: int
    email: EmailStr
    full_name: str | None = None
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    type: TxType = TxType.EXPENSE
    icon: str | None = Field(default=None, max_length=50)


class CategoryRead(OrmModel):
    id: int
    name: str
    type: TxType
    icon: str | None = None
    is_default: bool


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------


class TransactionCreate(BaseModel):
    type: TxType = TxType.EXPENSE
    amount: float = Field(gt=0, le=100_000_000)
    description: str | None = Field(default=None, max_length=255)
    occurred_on: date
    category_id: int | None = None
    category_name: str | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def _exclusive_category(self) -> "TransactionCreate":
        if self.category_id is not None and self.category_name is not None:
            raise ValueError("Provide either category_id or category_name, not both")
        return self


class TransactionUpdate(BaseModel):
    amount: float | None = Field(default=None, gt=0, le=100_000_000)
    description: str | None = Field(default=None, max_length=255)
    occurred_on: date | None = None
    category_id: int | None = None
    category_name: str | None = None
    type: TxType | None = None


class TransactionRead(OrmModel):
    id: int
    type: TxType
    amount: float
    description: str | None = None
    occurred_on: date
    created_at: datetime
    category_id: int
    category_name: str | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def _amount_to_float(cls, value: Any) -> float:
        return _round_float(value)


class TransactionList(BaseModel):
    items: list[TransactionRead]
    total: int
    limit: int
    offset: int


class DailySummary(BaseModel):
    date: date
    expenses: float
    income: float
    net: float
    transaction_count: int


class PeriodStats(BaseModel):
    period: str
    expenses: float
    income: float
    net: float
    transaction_count: int


# ---------------------------------------------------------------------------
# Budgets
# ---------------------------------------------------------------------------


class BudgetCreate(BaseModel):
    month: str  # "YYYY-MM"
    limit_amount: float = Field(gt=0, le=100_000_000)
    category_id: int | None = None


class BudgetUpdate(BaseModel):
    limit_amount: float | None = Field(default=None, gt=0, le=100_000_000)
    month: str | None = None


class BudgetRead(OrmModel):
    id: int
    month: date
    limit_amount: float
    category_id: int | None = None
    category_name: str | None = None

    @field_validator("limit_amount", mode="before")
    @classmethod
    def _amount_to_float(cls, value: Any) -> float:
        return _round_float(value)


class BudgetStatusItem(BaseModel):
    budget_id: int
    category_id: int | None = None
    category_name: str | None = None
    month: date
    limit_amount: float
    spent: float
    remaining: float
    percent_used: float
    status: Literal["ok", "warning", "over"]


class BudgetStatus(BaseModel):
    month: date
    total_limit: float
    total_spent: float
    total_percent_used: float
    items: list[BudgetStatusItem]


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------


class CategorySpend(BaseModel):
    category_id: int
    category_name: str
    type: TxType
    amount: float
    percentage: float
    transaction_count: int


class TrendPoint(BaseModel):
    period: str  # YYYY-MM
    expenses: float
    income: float
    net: float
    transaction_count: int


class SummaryResponse(BaseModel):
    start_date: date
    end_date: date
    total_expenses: float
    total_income: float
    net_savings: float
    avg_daily_expense: float
    transaction_count: int
    top_category: str | None = None
    top_category_amount: float | None = None


class InsightItem(BaseModel):
    severity: Literal["info", "warning", "danger", "positive"]
    title: str
    detail: str


class InsightsResponse(BaseModel):
    period_label: str
    insights: list[InsightItem]


# ---------------------------------------------------------------------------
# Predictions
# ---------------------------------------------------------------------------


class ForecastPoint(BaseModel):
    month: str  # YYYY-MM
    mean: float
    lower: float
    upper: float


class ForecastResponse(BaseModel):
    model_used: str
    points: list[ForecastPoint]
    message: str | None = None


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class ChatResponse(BaseModel):
    reply: str
    data: dict[str, Any] = Field(default_factory=dict)
    source: Literal["llm", "rules"]


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
    llm_available: bool
