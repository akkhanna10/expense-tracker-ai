"""Transaction endpoints: CRUD, daily/monthly tracking, and period stats."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from expensetracker import models
from expensetracker.database import get_db
from expensetracker.deps import get_current_user
from expensetracker.schemas import (
    DailySummary,
    PeriodStats,
    TransactionCreate,
    TransactionList,
    TransactionRead,
    TransactionUpdate,
)
from expensetracker.services import analytics_service
from expensetracker.utils.datetime_helpers import (
    end_of_month,
    month_range,
    parse_month,
)

router = APIRouter(prefix="/transactions", tags=["transactions"])


def _get_owned_transaction(
    db: Session, user: models.User, transaction_id: int
) -> models.Transaction:
    transaction = db.get(models.Transaction, transaction_id)
    if transaction is None or transaction.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found"
        )
    return transaction


def _get_owned_category(
    db: Session, user: models.User, category_id: int
) -> models.Category:
    category = db.get(models.Category, category_id)
    if category is None or category.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Category not found"
        )
    return category


def resolve_category(
    db: Session,
    user: models.User,
    tx_type: models.TxType,
    category_id: int | None = None,
    category_name: str | None = None,
) -> models.Category:
    """Resolve a category from an id, a name, or a default for the transaction type."""
    if category_id is not None:
        return _get_owned_category(db, user, category_id)
    if category_name:
        category = db.execute(
            select(models.Category).where(
                models.Category.user_id == user.id,
                models.Category.name == category_name,
                models.Category.type == tx_type,
            )
        ).scalar_one_or_none()
        if category is None:
            category = models.Category(
                user_id=user.id, name=category_name, type=tx_type
            )
            db.add(category)
            db.flush()
        return category
    category = db.execute(
        select(models.Category).where(
            models.Category.user_id == user.id,
            models.Category.name == "Other",
            models.Category.type == tx_type,
        )
    ).scalar_one_or_none()
    if category is None:
        category = models.Category(user_id=user.id, name="Other", type=tx_type)
        db.add(category)
        db.flush()
    return category


@router.post(
    "",
    response_model=TransactionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Record a transaction",
)
def create_transaction(
    payload: TransactionCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> models.Transaction:
    category = resolve_category(
        db, user, payload.type, payload.category_id, payload.category_name
    )
    transaction = models.Transaction(
        user_id=user.id,
        category_id=category.id,
        type=payload.type,
        amount=round(payload.amount, 2),
        description=payload.description,
        occurred_on=payload.occurred_on,
    )
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return transaction


@router.get("", response_model=TransactionList, summary="List transactions")
def list_transactions(
    start_date: date | None = None,
    end_date: date | None = None,
    type: models.TxType | None = None,
    category_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> TransactionList:
    conditions = [models.Transaction.user_id == user.id]
    if start_date:
        conditions.append(models.Transaction.occurred_on >= start_date)
    if end_date:
        conditions.append(models.Transaction.occurred_on <= end_date)
    if type:
        conditions.append(models.Transaction.type == type)
    if category_id:
        conditions.append(models.Transaction.category_id == category_id)

    stmt = select(models.Transaction).where(*conditions)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    transactions = db.execute(
        stmt.order_by(desc(models.Transaction.occurred_on), desc(models.Transaction.id))
        .limit(limit)
        .offset(offset)
    ).scalars().all()

    category_names = {
        c.id: c.name
        for c in db.execute(
            select(models.Category).where(
                models.Category.user_id == user.id,
                models.Category.id.in_({t.category_id for t in transactions}),
            )
        ).scalars()
    }
    return TransactionList(
        items=[
            TransactionRead(
                id=t.id,
                type=t.type,
                amount=float(t.amount),
                description=t.description,
                occurred_on=t.occurred_on,
                created_at=t.created_at,
                category_id=t.category_id,
                category_name=category_names.get(t.category_id),
            )
            for t in transactions
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/daily",
    response_model=DailySummary,
    summary="Summary for a single day",
)
def daily_summary(
    day: date = Query(default_factory=date.today),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> DailySummary:
    rows = analytics_service.daily_totals(db, user, day, day)
    row = rows[0] if rows else None
    return DailySummary(
        date=day,
        expenses=row["expenses"] if row else 0.0,
        income=row["income"] if row else 0.0,
        net=row["net"] if row else 0.0,
        transaction_count=row["transaction_count"] if row else 0,
    )


@router.get(
    "/monthly",
    response_model=list[DailySummary],
    summary="Daily breakdown for a month",
)
def monthly_breakdown(
    month: str = Query(default_factory=lambda: date.today().strftime("%Y-%m")),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> list[DailySummary]:
    first = parse_month(month)
    start, end = month_range(first)
    rows = analytics_service.daily_totals(db, user, start, end)
    by_day = {row["date"]: row for row in rows}
    return [
        DailySummary(
            date=day,
            expenses=by_day[day]["expenses"] if day in by_day else 0.0,
            income=by_day[day]["income"] if day in by_day else 0.0,
            net=by_day[day]["net"] if day in by_day else 0.0,
            transaction_count=by_day[day]["transaction_count"] if day in by_day else 0,
        )
        for day in _days_in_month(start)
    ]


def _days_in_month(first: date) -> list[date]:
    days: list[date] = []
    cursor = first
    while cursor <= end_of_month(first):
        days.append(cursor)
        cursor += timedelta(days=1)
    return days


@router.get(
    "/stats",
    response_model=list[PeriodStats],
    summary="Daily or monthly totals for a date range",
)
def period_stats(
    period: str = Query(default="monthly", pattern="^(daily|monthly)$"),
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> list[PeriodStats]:
    start = start_date or date(1970, 1, 1)
    end = end_date or date.today()
    raw = (
        analytics_service.daily_totals(db, user, start, end)
        if period == "daily"
        else analytics_service.monthly_totals(db, user, start, end)
    )
    return [
        PeriodStats(
            period=row["period"],
            expenses=row["expenses"],
            income=row["income"],
            net=row["net"],
            transaction_count=row["transaction_count"],
        )
        for row in raw
    ]


@router.patch(
    "/{transaction_id}",
    response_model=TransactionRead,
    summary="Update a transaction",
)
def update_transaction(
    transaction_id: int,
    payload: TransactionUpdate,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> models.Transaction:
    transaction = _get_owned_transaction(db, user, transaction_id)
    if payload.amount is not None:
        transaction.amount = round(payload.amount, 2)
    if payload.description is not None:
        transaction.description = payload.description
    if payload.occurred_on is not None:
        transaction.occurred_on = payload.occurred_on
    if payload.type is not None:
        transaction.type = payload.type
    if payload.category_id is not None:
        transaction.category_id = resolve_category(
            db, user, transaction.type, category_id=payload.category_id
        ).id
    elif payload.category_name is not None:
        transaction.category_id = resolve_category(
            db, user, transaction.type, category_name=payload.category_name
        ).id
    db.commit()
    db.refresh(transaction)
    return transaction


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> None:
    transaction = _get_owned_transaction(db, user, transaction_id)
    db.delete(transaction)
    db.commit()
