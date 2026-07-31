"""Date/period helpers shared across routers and services."""

from datetime import date, timedelta

from fastapi import HTTPException, status

try:
    _UNPROCESSABLE = status.HTTP_422_UNPROCESSABLE_CONTENT
except AttributeError:
    _UNPROCESSABLE = status.HTTP_422_UNPROCESSABLE_ENTITY


def parse_month(value: str) -> date:
    """Parse 'YYYY-MM' into the first day of that month."""
    parts = value.split("-")
    if len(parts) != 2:
        raise HTTPException(
            status_code=_UNPROCESSABLE,
            detail="Month must be formatted as YYYY-MM",
        )
    try:
        year, month = int(parts[0]), int(parts[1])
        return date(year, month, 1)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=_UNPROCESSABLE,
            detail="Month must be formatted as YYYY-MM",
        )


def month_label(value: date) -> str:
    return value.strftime("%Y-%m")


def first_day_of_month(value: date) -> date:
    return value.replace(day=1)


def end_of_month(value: date) -> date:
    if value.month == 12:
        return date(value.year, 12, 31)
    return date(value.year, value.month + 1, 1) - timedelta(days=1)


def add_months(value: date, months: int) -> date:
    total = value.year * 12 + (value.month - 1) + months
    return date(total // 12, total % 12 + 1, 1)


def month_range(value: date) -> tuple[date, date]:
    """Return (start, end) covering the month containing ``value``."""
    return first_day_of_month(value), end_of_month(value)


def last_n_months_endpoints(current: date, n: int) -> list[date]:
    """First day of each of the last ``n`` months including the current month."""
    return [add_months(current, offset) for offset in range(-(n - 1), 1)]
