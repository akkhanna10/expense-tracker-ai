"""Analytics endpoints: summaries, breakdowns, trends, and insights."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from expensetracker import models
from expensetracker.database import get_db
from expensetracker.deps import get_current_user
from expensetracker.schemas import (
    CategorySpend,
    InsightsResponse,
    SummaryResponse,
    TrendPoint,
)
from expensetracker.services import analytics_service
from expensetracker.utils.datetime_helpers import last_n_months_endpoints

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get(
    "/summary",
    response_model=SummaryResponse,
    summary="High-level summary for a date range",
)
def summary(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> SummaryResponse:
    end = end_date or date.today()
    start = start_date or end.replace(day=1)
    totals = analytics_service.period_totals(db, user, start, end)
    breakdown = analytics_service.category_breakdown(db, user, start, end)
    expense_cats = [c for c in breakdown if c.type == models.TxType.EXPENSE]
    top = expense_cats[0] if expense_cats else None

    days = (end - start).days + 1
    return SummaryResponse(
        start_date=start,
        end_date=end,
        total_expenses=totals["expenses"],
        total_income=totals["income"],
        net_savings=totals["net"],
        avg_daily_expense=round(totals["expenses"] / days, 2) if days else 0.0,
        transaction_count=totals["transaction_count"],
        top_category=top.category_name if top else None,
        top_category_amount=top.amount if top else None,
    )


@router.get(
    "/categories",
    response_model=list[CategorySpend],
    summary="Spending breakdown by category",
)
def by_category(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> list[CategorySpend]:
    end = end_date or date.today()
    start = start_date or end.replace(day=1)
    return analytics_service.category_breakdown(db, user, start, end)


@router.get(
    "/trends",
    response_model=list[TrendPoint],
    summary="Monthly expense/income trend",
)
def trends(
    months: int = Query(default=6, ge=1, le=36),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> list[TrendPoint]:
    return analytics_service.monthly_series(
        db, user, last_n_months_endpoints(date.today(), months)
    )


@router.get(
    "/insights",
    response_model=InsightsResponse,
    summary="Rule-based spending habit insights",
)
def insights(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> InsightsResponse:
    end = end_date or date.today()
    start = start_date or end.replace(day=1)
    months = last_n_months_endpoints(end, 3)
    items = analytics_service.build_insights(db, user, start, end, months=months)
    return InsightsResponse(
        period_label=f"{start.isoformat()} → {end.isoformat()}",
        insights=items,
    )
