"""Budget endpoints: CRUD plus per-month status and alerts."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from expensetracker import models
from expensetracker.database import get_db
from expensetracker.deps import get_current_user
from expensetracker.schemas import (
    BudgetCreate,
    BudgetRead,
    BudgetStatus,
    BudgetStatusItem,
    BudgetUpdate,
)
from expensetracker.utils.datetime_helpers import month_range, parse_month

router = APIRouter(prefix="/budgets", tags=["budgets"])

WARNING_THRESHOLD = 80.0


def _get_owned_budget(
    db: Session, user: models.User, budget_id: int
) -> models.Budget:
    budget = db.get(models.Budget, budget_id)
    if budget is None or budget.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found")
    return budget


def _check_category_ownership(
    db: Session, user: models.User, category_id: int | None
) -> None:
    if category_id is None:
        return
    category = db.get(models.Category, category_id)
    if category is None or category.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")


@router.post(
    "",
    response_model=BudgetRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a budget for a category (or overall) for a month",
)
def create_budget(
    payload: BudgetCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> models.Budget:
    month = parse_month(payload.month)
    _check_category_ownership(db, user, payload.category_id)
    duplicate = db.execute(
        select(models.Budget).where(
            models.Budget.user_id == user.id,
            models.Budget.month == month,
            models.Budget.category_id == payload.category_id,
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A budget already exists for this category and month",
        )
    budget = models.Budget(
        user_id=user.id,
        category_id=payload.category_id,
        month=month,
        limit_amount=round(payload.limit_amount, 2),
    )
    db.add(budget)
    db.commit()
    db.refresh(budget)
    return budget


@router.get("", response_model=list[BudgetRead], summary="List budgets")
def list_budgets(
    month: str | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> list[models.Budget]:
    stmt = select(models.Budget).where(models.Budget.user_id == user.id)
    if month:
        stmt = stmt.where(models.Budget.month == parse_month(month))
    budgets = db.execute(stmt.order_by(models.Budget.month)).scalars().all()
    return list(budgets)


@router.get(
    "/status",
    response_model=BudgetStatus,
    summary="Spent vs budget for a month, with alerts",
)
def budget_status(
    month: str = Query(default_factory=lambda: date.today().strftime("%Y-%m")),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> BudgetStatus:
    first = parse_month(month)
    start, end = month_range(first)

    budgets = db.execute(
        select(models.Budget).where(
            models.Budget.user_id == user.id, models.Budget.month == first
        )
    ).scalars().all()

    spent_by_category: dict[int, float] = {}
    overall_spent = 0.0
    rows = db.execute(
        select(
            models.Transaction.category_id,
            func.sum(models.Transaction.amount),
        )
        .where(
            models.Transaction.user_id == user.id,
            models.Transaction.type == models.TxType.EXPENSE,
            models.Transaction.occurred_on >= start,
            models.Transaction.occurred_on <= end,
        )
        .group_by(models.Transaction.category_id)
    ).all()
    for category_id, amount in rows:
        spent_by_category[category_id] = float(amount or 0)
        overall_spent += float(amount or 0)
    category_names = {
        c.id: c.name
        for c in db.execute(
            select(models.Category).where(
                models.Category.user_id == user.id,
                models.Category.id.in_(
                    {b.category_id for b in budgets if b.category_id is not None}
                ),
            )
        ).scalars()
    }

    items: list[BudgetStatusItem] = []
    total_limit = 0.0
    total_spent = 0.0
    for budget in budgets:
        limit = float(budget.limit_amount)
        spent = (
            spent_by_category.get(budget.category_id, 0.0)
            if budget.category_id is not None
            else overall_spent
        )
        percent = spent / limit * 100 if limit else 0.0
        status_value = "over" if percent >= 100 else (
            "warning" if percent >= WARNING_THRESHOLD else "ok"
        )
        items.append(
            BudgetStatusItem(
                budget_id=budget.id,
                category_id=budget.category_id,
                category_name=(
                    category_names.get(budget.category_id) if budget.category_id is not None else None
                ),
                month=first,
                limit_amount=limit,
                spent=spent,
                remaining=max(0.0, round(limit - spent, 2)),
                percent_used=round(percent, 2),
                status=status_value,
            )
        )
        total_limit += limit
        total_spent += spent

    return BudgetStatus(
        month=first,
        total_limit=round(total_limit, 2),
        total_spent=round(total_spent, 2),
        total_percent_used=round(total_spent / total_limit * 100, 2) if total_limit else 0.0,
        items=items,
    )


@router.patch("/{budget_id}", response_model=BudgetRead, summary="Update a budget")
def update_budget(
    budget_id: int,
    payload: BudgetUpdate,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> models.Budget:
    budget = _get_owned_budget(db, user, budget_id)
    if payload.limit_amount is not None:
        budget.limit_amount = round(payload.limit_amount, 2)
    if payload.month is not None:
        budget.month = parse_month(payload.month)
    db.commit()
    db.refresh(budget)
    return budget


@router.delete("/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(
    budget_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> None:
    budget = _get_owned_budget(db, user, budget_id)
    db.delete(budget)
    db.commit()
