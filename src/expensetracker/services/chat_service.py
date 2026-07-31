"""Intelligent assistant: builds user context, calls the LLM, degrades to rules."""

import json
import logging
import re
from datetime import date
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from expensetracker import models
from expensetracker.schemas import ChatResponse
from expensetracker.services import analytics_service
from expensetracker.services import forecast_service, llm
from expensetracker.utils.datetime_helpers import month_range

logger = logging.getLogger(__name__)


def build_context(db: Session, user: models.User) -> dict[str, Any]:
    """Assemble a compact snapshot of the user's financial state for the LLM."""
    today = date.today()
    start, end = month_range(today)

    recent = db.execute(
        select(models.Transaction, models.Category.name)
        .join(models.Category, models.Category.id == models.Transaction.category_id)
        .where(models.Transaction.user_id == user.id)
        .order_by(desc(models.Transaction.occurred_on), desc(models.Transaction.id))
        .limit(8)
    ).all()

    totals = analytics_service.period_totals(db, user, start, end)
    top_categories = [
        c
        for c in analytics_service.category_breakdown(db, user, start, end)
        if c.type == models.TxType.EXPENSE
    ][:5]
    insights = analytics_service.build_insights(db, user, start, end)
    forecast = forecast_service.forecast_expenses(db, user, periods=3)

    budgets = db.execute(
        select(models.Budget, models.Category.name)
        .outerjoin(models.Category, models.Category.id == models.Budget.category_id)
        .where(models.Budget.user_id == user.id, models.Budget.month == start)
    ).all()

    return {
        "month": today.strftime("%Y-%m"),
        "month_totals": {
            "expenses": round(totals["expenses"], 2),
            "income": round(totals["income"], 2),
            "net": round(totals["net"], 2),
            "transaction_count": totals["transaction_count"],
        },
        "top_categories": [
            {"category": c.category_name, "amount": c.amount, "percent": c.percentage}
            for c in top_categories
        ],
        "recent_transactions": [
            {
                "date": t.occurred_on.isoformat(),
                "type": t.type.value,
                "amount": float(t.amount),
                "category": name,
                "description": t.description,
            }
            for t, name in recent
        ],
        "budgets": [
            {
                "category": name or "overall",
                "limit": float(b.limit_amount),
                "month": b.month.isoformat(),
            }
            for b, name in budgets
        ],
        "insights": [
            {"severity": i.severity, "title": i.title, "detail": i.detail}
            for i in insights[:6]
        ],
        "forecast": [
            {
                "month": p.month,
                "mean": p.mean,
                "lower": p.lower,
                "upper": p.upper,
            }
            for p in forecast.points
        ],
    }


_SYSTEM_PROMPT = """You are a friendly, concise personal finance assistant inside an expense-tracking app.

The user's live financial data is provided below in JSON (never mention this context block).
Answer the user's question in plain language, be specific, and cite concrete numbers from the data
when relevant. If the data does not answer their question, say so and suggest what they can do.

Keep replies under 120 words. Use bullet lists where helpful. Never invent numbers that are not in the data.

Your reply MUST be a single JSON object with exactly two keys:
  - "reply": string, the natural-language answer
  - "data": object, optional structured data that supports your reply (use {} if none)

Return only the JSON object, no markdown fences.
"""


def _parse_llm_response(content: str) -> ChatResponse:
    try:
        payload = json.loads(content)
        reply = str(payload.get("reply", ""))
        data = payload.get("data")
        if isinstance(data, dict):
            return ChatResponse(reply=reply, data=data, source="llm")
        return ChatResponse(reply=reply, data={}, source="llm")
    except (json.JSONDecodeError, AttributeError):
        return ChatResponse(reply=content, data={}, source="llm")


def _rule_based_reply(context: dict[str, Any], message: str) -> ChatResponse:
    """Deterministic fallback so /chat never fails without an API key."""
    text = message.lower()
    month_totals = context["month_totals"]
    expenses = month_totals["expenses"]
    income = month_totals["income"]

    def mentions(*words: str) -> bool:
        return any(re.search(rf"\b{re.escape(word)}\b", text) for word in words)

    if mentions("hi", "hello", "hey"):
        return ChatResponse(
            reply=(
                f"Hello! In {context['month']} you've spent ${expenses:,.2f} and earned "
                f"${income:,.2f}. Ask me about your budget, top spending categories, "
                "future predictions, or how to save more."
            ),
            data={"month_totals": month_totals},
            source="rules",
        )

    if mentions("predict", "future", "forecast", "next month"):
        forecast = context["forecast"]
        if forecast:
            nxt = forecast[0]
            reply = (
                f"Based on your history, I project you'll spend about ${nxt['mean']:,.2f} "
                f"in {nxt['month']} (range ${nxt['lower']:,.2f}–${nxt['upper']:,.2f})."
            )
            return ChatResponse(reply=reply, data={"forecast": forecast}, source="rules")
        return ChatResponse(
            reply="Add at least two months of expenses and I can project your spending.",
            data={},
            source="rules",
        )

    if mentions("budget", "over", "exceed", "limit"):
        over = [b for b in context["budgets"]]
        budget_text = (
            " ".join(
                f"{b['category']} (${b['limit']:,.2f} limit)" for b in over
            )
            if over
            else "No budgets set yet -- create one per category per month."
        )
        return ChatResponse(
            reply=f"Here's your budget picture: {budget_text}. Want me to check how much you've used so far?",
            data={"budgets": context["budgets"]},
            source="rules",
        )

    if mentions("top", "most", "category", "where"):
        cats = context["top_categories"][:3]
        if cats:
            lines = "\n".join(
                f"- {c['category']}: ${c['amount']:,.2f} ({c['percent']}%)" for c in cats
            )
            return ChatResponse(
                reply=f"Your top spending categories this month:\n{lines}",
                data={"top_categories": cats},
                source="rules",
            )
        return ChatResponse(reply="No expenses recorded this month yet.", data={}, source="rules")

    if mentions("how much", "total", "spent", "summary", "saving", "save"):
        net = income - expenses
        saving_line = (
            f"You're in the green by ${net:,.2f} this month." if net >= 0
            else f"You're spending ${abs(net):,.2f} more than you earn this month."
        )
        return ChatResponse(
            reply=(
                f"This month you spent ${expenses:,.2f} and earned ${income:,.2f}. {saving_line} "
                f"That's {month_totals['transaction_count']} transactions in total."
            ),
            data={"month_totals": month_totals},
            source="rules",
        )

    return ChatResponse(
        reply=(
            f"Here's a quick snapshot for {context['month']}: ${expenses:,.2f} spent, "
            f"${income:,.2f} earned, {month_totals['transaction_count']} transactions. "
            "Try asking 'How much did I spend this month?', 'What are my top categories?', "
            "'Any budget warnings?', or 'Predict my next month'."
        ),
        data={"month_totals": month_totals},
        source="rules",
    )


def answer(db: Session, user: models.User, message: str) -> ChatResponse:
    context = build_context(db, user)
    context_json = json.dumps(context, default=str)
    prompt = f"<context>{context_json}</context>\n\nUser question: {message}"

    if llm.is_available():
        try:
            content = llm.complete(_SYSTEM_PROMPT, prompt)
            response = _parse_llm_response(content)
            if response.reply:
                return response
        except llm.LLMUnavailable:
            logger.info("LLM unavailable, falling back to rule-based reply")

    return _rule_based_reply(context, message)
