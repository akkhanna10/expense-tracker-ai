"""Expense forecasting built on statsmodels, with graceful fallbacks."""

import math
import time
from datetime import date

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from expensetracker import models
from expensetracker.schemas import ForecastPoint, ForecastResponse
from expensetracker.utils.datetime_helpers import add_months, month_label

_NAIVE_MESSAGE = (
    "Not enough monthly history for statistical forecasting; "
    "using a simple trend projection. Add more months of data for better accuracy."
)

_cache: dict[str, tuple[float, ForecastResponse]] = {}
_CACHE_TTL_SECONDS = 6 * 60 * 60


def clear_cache() -> None:
    """Drop all cached forecasts (used by tests)."""
    _cache.clear()


def _cache_key(user_id: int) -> str:
    return f"forecast:{user_id}"


def _get_cached(user_id: int) -> ForecastResponse | None:
    entry = _cache.get(_cache_key(user_id))
    if entry is None:
        return None
    expires_at, response = entry
    if time.monotonic() - expires_at > _CACHE_TTL_SECONDS:
        _cache.pop(_cache_key(user_id), None)
        return None
    return response


def _set_cached(user_id: int, response: ForecastResponse) -> None:
    _cache[_cache_key(user_id)] = (time.monotonic(), response)


def _monthly_expense_series(db: Session, user: models.User) -> list[tuple[str, float]]:
    """Monthly expense totals for months up to and including the current one."""
    today = date.today()
    rows = db.execute(
        select(
            func.strftime("%Y-%m", models.Transaction.occurred_on).label("month"),
            func.sum(models.Transaction.amount).label("amount"),
        )
        .where(
            models.Transaction.user_id == user.id,
            models.Transaction.type == models.TxType.EXPENSE,
            models.Transaction.occurred_on <= today,
        )
        .group_by("month")
        .order_by("month")
    ).all()
    return [(row.month, float(row.amount or 0)) for row in rows]


def _forecast_with_statsmodels(values: list[float], periods: int) -> tuple[list[float], list[float], list[float], str]:
    """Fit a Holt-Winters / exponential smoothing model and return mean/lower/upper."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing, SimpleExpSmoothing

    n = len(values)
    series = [max(0.0, v) for v in values]

    if max(series) == min(series):
        base = series[0] if series else 0.0
        band = max(10.0, base * 0.1)
        return (
            [base] * periods,
            [base - band] * periods,
            [base + band] * periods,
            "constant",
        )

    fit = None
    model_name = "simple_exponential"
    if n >= 6:
        try:
            fit = ExponentialSmoothing(
                series, trend="add", seasonal=None, initialization_method="estimated"
            ).fit()
            model_name = "holtwinters"
        except Exception:
            fit = None
    if fit is None:
        try:
            fit = SimpleExpSmoothing(series).fit()
        except Exception:
            return _naive_forecast(series, periods)

    try:
        if hasattr(fit, "get_prediction"):
            pred = fit.get_prediction(start=n, end=n + periods - 1)
            mean_ = pred.predicted_mean
            conf = pred.conf_int(alpha=0.2)
            means = [max(0.0, float(v)) for v in mean_]
            lowers = [max(0.0, float(v)) for v in conf.iloc[:, 0]]
            uppers = [float(v) for v in conf.iloc[:, 1]]
        else:
            sims = fit.simulate(nsimulations=periods, repetitions=400, anchor=n)
            means = [max(0.0, float(np.median(sims[i]))) for i in range(periods)]
            lowers = [
                max(0.0, float(np.nanpercentile(sims[i], 10))) for i in range(periods)
            ]
            uppers = [float(np.nanpercentile(sims[i], 90)) for i in range(periods)]
    except Exception:
        return _naive_forecast(series, periods)

    return means, lowers, uppers, model_name


def _naive_forecast(series: list[float], periods: int) -> tuple[list[float], list[float], list[float], str]:
    """Trend extrapolation used when there is too little data for statsmodels."""
    last = series[-1] if series else 0.0
    if len(series) >= 3:
        diffs = [series[i] - series[i - 1] for i in range(1, len(series))]
        avg_delta = sum(diffs) / len(diffs)
    else:
        avg_delta = 0.0
    means = [max(0.0, last + avg_delta * (i + 1)) for i in range(periods)]
    width = max(10.0, last * 0.2)
    lowers = [max(0.0, m - width) for m in means]
    uppers = [m + width for m in means]
    return means, lowers, uppers, "naive_trend"


def forecast_expenses(
    db: Session, user: models.User, periods: int
) -> ForecastResponse:
    """Forecast monthly expenses for the next ``periods`` months."""
    periods = max(1, min(periods, 12))
    cached = _get_cached(user.id)
    if cached is not None:
        return cached

    series = _monthly_expense_series(db, user)
    if len(series) < 2 or sum(v for _, v in series) == 0:
        response = ForecastResponse(
            model_used="insufficient_data",
            points=[],
            message="Not enough expense history yet. Add transactions across at least two months.",
        )
        _set_cached(user.id, response)
        return response

    values = [v for _, v in series]
    try:
        means, lowers, uppers, model_name = _forecast_with_statsmodels(values, periods)
    except Exception:
        means, lowers, uppers, model_name = _naive_forecast(values, periods)

    last_label = series[-1][0]
    year, month = int(last_label[:4]), int(last_label[5:7])
    last_month = date(year, month, 1)
    start = add_months(last_month, 1)

    points = [
        ForecastPoint(
            month=month_label(add_months(start, i)),
            mean=_round(means[i]),
            lower=_round(lowers[i]),
            upper=_round(uppers[i]),
        )
        for i in range(periods)
    ]
    message = None
    if model_name in ("naive_trend", "constant"):
        message = _NAIVE_MESSAGE

    response = ForecastResponse(model_used=model_name, points=points, message=message)
    _set_cached(user.id, response)
    return response


def _round(value: float) -> float:
    if not math.isfinite(value):
        return 0.0
    return round(value, 2)
