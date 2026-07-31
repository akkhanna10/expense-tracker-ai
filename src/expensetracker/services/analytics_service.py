"""Analytics engine: aggregations and rule-based spending insights."""

from collections import defaultdict
from datetime import date
from statistics import mean, pstdev
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from expensetracker import models
from expensetracker.schemas import CategorySpend, InsightItem, TrendPoint
from expensetracker.utils.datetime_helpers import end_of_month, month_label

_CATEGORY_JOIN = "category"


def _base_txns(user: models.User) -> Select[tuple[models.Transaction]]:
    return select(models.Transaction).where(models.Transaction.user_id == user.id)


def _category_selectors() -> tuple:
    return (
        models.Transaction.category_id,
        models.Category.name.label("category_name"),
        models.Category.type.label("category_type"),
    )


def daily_totals(
    db: Session, user: models.User, start: date, end: date
) -> list[dict[str, Any]]:
    """Per-day expense/income totals in [start, end]."""
    rows = db.execute(
        select(
            models.Transaction.occurred_on.label("day"),
            func.coalesce(
                func.sum(models.Transaction.amount).filter(
                    models.Transaction.type == models.TxType.EXPENSE
                ),
                0,
            ).label("expenses"),
            func.coalesce(
                func.sum(models.Transaction.amount).filter(
                    models.Transaction.type == models.TxType.INCOME
                ),
                0,
            ).label("income"),
            func.count(models.Transaction.id).label("count"),
        )
        .where(
            models.Transaction.user_id == user.id,
            models.Transaction.occurred_on >= start,
            models.Transaction.occurred_on <= end,
        )
        .group_by(models.Transaction.occurred_on)
        .order_by(models.Transaction.occurred_on)
    ).all()
    return [
        {
            "period": row.day.strftime("%Y-%m-%d"),
            "date": row.day,
            "expenses": float(row.expenses or 0),
            "income": float(row.income or 0),
            "net": float(row.income or 0) - float(row.expenses or 0),
            "transaction_count": row.count,
        }
        for row in rows
    ]


def monthly_totals(
    db: Session, user: models.User, start: date, end: date
) -> list[dict[str, Any]]:
    """Per-month expense/income totals in [start, end]."""
    month_expr = func.strftime("%Y-%m", models.Transaction.occurred_on).label("month")
    rows = db.execute(
        select(
            month_expr,
            func.coalesce(
                func.sum(models.Transaction.amount).filter(
                    models.Transaction.type == models.TxType.EXPENSE
                ),
                0,
            ).label("expenses"),
            func.coalesce(
                func.sum(models.Transaction.amount).filter(
                    models.Transaction.type == models.TxType.INCOME
                ),
                0,
            ).label("income"),
            func.count(models.Transaction.id).label("count"),
        )
        .where(
            models.Transaction.user_id == user.id,
            models.Transaction.occurred_on >= start,
            models.Transaction.occurred_on <= end,
        )
        .group_by("month")
        .order_by("month")
    ).all()
    return [
        {
            "period": row.month,
            "date": None,
            "expenses": float(row.expenses or 0),
            "income": float(row.income or 0),
            "net": float(row.income or 0) - float(row.expenses or 0),
            "transaction_count": row.count,
        }
        for row in rows
    ]


def period_totals(db: Session, user: models.User, start: date, end: date) -> dict[str, float]:
    """Total expenses, income, and counts for a date range."""
    rows = db.execute(
        select(
            func.coalesce(
                func.sum(models.Transaction.amount).filter(
                    models.Transaction.type == models.TxType.EXPENSE
                ),
                0,
            ).label("expenses"),
            func.coalesce(
                func.sum(models.Transaction.amount).filter(
                    models.Transaction.type == models.TxType.INCOME
                ),
                0,
            ).label("income"),
            func.count(models.Transaction.id).label("count"),
        ).where(
            models.Transaction.user_id == user.id,
            models.Transaction.occurred_on >= start,
            models.Transaction.occurred_on <= end,
        )
    ).one()
    return {
        "expenses": float(rows.expenses or 0),
        "income": float(rows.income or 0),
        "net": float(rows.income or 0) - float(rows.expenses or 0),
        "transaction_count": rows.count,
    }


def category_breakdown(
    db: Session, user: models.User, start: date, end: date
) -> list[CategorySpend]:
    """Spend/income grouped by category within a date range."""
    rows = db.execute(
        select(
            *_category_selectors(),
            func.sum(models.Transaction.amount).label("amount"),
            func.count(models.Transaction.id).label("count"),
        )
        .join(models.Category, models.Category.id == models.Transaction.category_id)
        .where(
            models.Transaction.user_id == user.id,
            models.Transaction.occurred_on >= start,
            models.Transaction.occurred_on <= end,
        )
        .group_by(models.Transaction.category_id, models.Category.name)
        .order_by(func.sum(models.Transaction.amount).desc())
    ).all()

    total = sum(float(row.amount or 0) for row in rows) or 0.0
    return [
        CategorySpend(
            category_id=row.category_id,
            category_name=row.category_name,
            type=models.TxType(row.category_type.value if hasattr(row.category_type, "value") else row.category_type),
            amount=float(row.amount or 0),
            percentage=round(float(row.amount or 0) / total * 100, 2) if total else 0.0,
            transaction_count=row.count,
        )
        for row in rows
    ]


def monthly_series(
    db: Session, user: models.User, months: list[date]
) -> list[TrendPoint]:
    """Trend of expenses/income across a list of month-start dates."""
    if not months:
        return []
    start = months[0]
    end = end_of_month(months[-1])
    raw = monthly_totals(db, user, start, end)
    by_period = {row["period"]: row for row in raw}
    return [
        TrendPoint(
            period=month_label(month),
            expenses=by_period[month_label(month)]["expenses"]
            if month_label(month) in by_period
            else 0.0,
            income=by_period[month_label(month)]["income"]
            if month_label(month) in by_period
            else 0.0,
            net=by_period[month_label(month)]["net"]
            if month_label(month) in by_period
            else 0.0,
            transaction_count=by_period[month_label(month)]["transaction_count"]
            if month_label(month) in by_period
            else 0,
        )
        for month in months
    ]


# ---------------------------------------------------------------------------
# Rule-based insights
# ---------------------------------------------------------------------------


def _detect_recurring(db: Session, user: models.User, start: date, end: date) -> list[str]:
    """Find expenses that recur with similar amounts month over month."""
    rows = db.execute(
        select(
            models.Category.name,
            func.round(models.Transaction.amount, 2).label("amount"),
            func.strftime("%Y-%m", models.Transaction.occurred_on).label("month"),
        )
        .join(models.Category, models.Category.id == models.Transaction.category_id)
        .where(
            models.Transaction.user_id == user.id,
            models.Transaction.type == models.TxType.EXPENSE,
            models.Transaction.occurred_on >= start,
            models.Transaction.occurred_on <= end,
        )
    ).all()

    groups: dict[tuple[str, str], set[str]] = defaultdict(set)
    for row in rows:
        groups[(row.name, str(row.amount))].add(row.month)

    findings: list[str] = []
    for (name, amount), months in groups.items():
        if len(months) >= 3:
            findings.append(
                f"{name} (${amount}) repeats {len(months)} times in distinct months -- looks like a fixed bill or subscription."
            )
    return findings


def build_insights(
    db: Session,
    user: models.User,
    start: date,
    end: date,
    months: list[date] | None = None,
) -> list[InsightItem]:
    """Generate rule-based, human-readable findings about spending habits."""
    insights: list[InsightItem] = []
    totals = period_totals(db, user, start, end)
    if totals["transaction_count"] == 0:
        insights.append(
            InsightItem(
                severity="info",
                title="No transactions yet",
                detail="Add your first transaction to start getting spending insights.",
            )
        )
        return insights

    expenses = totals["expenses"]
    income = totals["income"]
    if expenses > 0:
        insights.append(
            InsightItem(
                severity="info",
                title="Spending snapshot",
                detail=f"You spent ${expenses:,.2f} and earned ${income:,.2f} in this period "
                f"({totals['transaction_count']} transactions).",
            )
        )
        if income > 0:
            savings_rate = (income - expenses) / income * 100
            if savings_rate < 0:
                insights.append(
                    InsightItem(
                        severity="danger",
                        title="You are overspending",
                        detail=f"Expenses exceed income by ${abs(income - expenses):,.2f} "
                        f"({savings_rate:+.1f}% savings rate). Consider cutting back.",
                    )
                )
            elif savings_rate < 10:
                insights.append(
                    InsightItem(
                        severity="warning",
                        title="Thin savings buffer",
                        detail=f"Only {savings_rate:.1f}% of income is saved. Aim for at least 10%.",
                    )
                )
            else:
                insights.append(
                    InsightItem(
                        severity="positive",
                        title="Healthy savings rate",
                        detail=f"You save {savings_rate:.1f}% of income. Keep it up!",
                    )
                )

    breakdown = category_breakdown(db, user, start, end)
    expense_cats = [c for c in breakdown if c.type == models.TxType.EXPENSE and c.amount > 0]
    if expense_cats:
        top = expense_cats[0]
        share = top.percentage if top.percentage is not None else 0.0
        if share >= 40:
            insights.append(
                InsightItem(
                    severity="warning",
                    title="Heavy category concentration",
                    detail=f"{top.category_name} is {share:.1f}% of your spending "
                    f"(${top.amount:,.2f}). Diversifying could reduce risk.",
                )
            )
        else:
            insights.append(
                InsightItem(
                    severity="info",
                    title="Top category",
                    detail=f"{top.category_name} leads your spending at ${top.amount:,.2f} "
                    f"({share:.1f}% of the period total).",
                )
            )

    _anomalies(db, user, start, end, insights)
    _weekday_pattern(db, user, start, end, insights)
    _month_over_month(db, user, start, end, months, insights)
    insights.extend(
        InsightItem(
            severity="info",
            title="Recurring expense detected",
            detail=detail,
        )
        for detail in _detect_recurring(db, user, start, end)
    )
    _budget_insights(db, user, start, end, insights)
    return insights


def _anomalies(
    db: Session, user: models.User, start: date, end: date, insights: list[InsightItem]
) -> None:
    rows = db.execute(
        select(models.Transaction, models.Category.name)
        .join(models.Category, models.Category.id == models.Transaction.category_id)
        .where(
            models.Transaction.user_id == user.id,
            models.Transaction.type == models.TxType.EXPENSE,
            models.Transaction.occurred_on >= start,
            models.Transaction.occurred_on <= end,
        )
    ).all()
    amounts = [float(t.amount) for t, _ in rows]
    if len(amounts) < 5:
        return
    threshold = mean(amounts) + 2 * pstdev(amounts)
    flagged = [
        (float(t.amount), t.occurred_on, name, t.description)
        for t, name in rows
        if float(t.amount) > threshold
    ]
    for amount, day, name, description in sorted(flagged, reverse=True)[:3]:
        label = description or name
        insights.append(
            InsightItem(
                severity="danger",
                title="Spending spike detected",
                detail=f"${amount:,.2f} on {day} ({label}) is well above your normal level.",
            )
        )


def _weekday_pattern(
    db: Session, user: models.User, start: date, end: date, insights: list[InsightItem]
) -> None:
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    rows = db.execute(
        select(
            func.strftime("%w", models.Transaction.occurred_on).label("dow"),
            func.sum(models.Transaction.amount).label("amount"),
        )
        .where(
            models.Transaction.user_id == user.id,
            models.Transaction.type == models.TxType.EXPENSE,
            models.Transaction.occurred_on >= start,
            models.Transaction.occurred_on <= end,
        )
        .group_by("dow")
    ).all()
    if not rows:
        return
    amounts = {int(row.dow): float(row.amount) for row in rows}
    if len([v for v in amounts.values() if v > 0]) < 3:
        return
    top_dow = max(amounts, key=amounts.get)
    insights.append(
        InsightItem(
            severity="info",
            title="Weekday spending pattern",
            detail=f"{day_names[top_dow]} is your biggest spending day "
            f"(${amounts[top_dow]:,.2f}).",
        )
    )


def _month_over_month(
    db: Session,
    user: models.User,
    start: date,
    end: date,
    months: list[date] | None,
    insights: list[InsightItem],
) -> None:
    if not months or len(months) < 2:
        return
    series = monthly_series(db, user, months)
    recent = [p for p in series if p.expenses > 0]
    if len(recent) < 2:
        return
    current, previous = recent[-1].expenses, recent[-2].expenses
    if previous == 0:
        return
    change = (current - previous) / previous * 100
    if abs(change) < 5:
        return
    severity = "warning" if change > 0 else "positive"
    insights.append(
        InsightItem(
            severity=severity,
            title="Month-over-month spending",
            detail=f"Spending is {change:+.1f}% vs the prior month "
            f"(${previous:,.2f} → ${current:,.2f}).",
        )
    )


def _budget_insights(
    db: Session, user: models.User, start: date, end: date, insights: list[InsightItem]
) -> None:
    month_start = start.replace(day=1)
    budgets = db.execute(
        select(models.Budget).where(
            models.Budget.user_id == user.id,
            models.Budget.month == month_start,
        )
    ).scalars().all()
    if not budgets:
        return
    spent_by_cat: dict[int | None, float] = defaultdict(float)
    rows = db.execute(
        select(
            models.Transaction.category_id,
            func.sum(models.Transaction.amount).label("amount"),
        )
        .where(
            models.Transaction.user_id == user.id,
            models.Transaction.type == models.TxType.EXPENSE,
            models.Transaction.occurred_on >= start,
            models.Transaction.occurred_on <= end,
        )
        .group_by(models.Transaction.category_id)
    ).all()
    for row in rows:
        spent_by_cat[row.category_id] = float(row.amount or 0)

    for budget in budgets:
        limit = float(budget.limit_amount)
        spent = spent_by_cat.get(budget.category_id, 0.0)
        used = spent / limit * 100 if limit else 0.0
        name = budget.category.name if budget.category else "Overall"
        if used >= 100:
            insights.append(
                InsightItem(
                    severity="danger",
                    title="Budget exceeded",
                    detail=f"You've blown past your {name} budget: ${spent:,.2f} "
                    f"of ${limit:,.2f} ({used:.0f}%).",
                )
            )
        elif used >= 80:
            insights.append(
                InsightItem(
                    severity="warning",
                    title="Budget nearly exhausted",
                    detail=f"{name} budget is {used:.0f}% used "
                    f"(${spent:,.2f} of ${limit:,.2f}).",
                )
            )
