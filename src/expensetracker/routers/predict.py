"""Prediction endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from expensetracker import models
from expensetracker.database import get_db
from expensetracker.deps import get_current_user
from expensetracker.schemas import ForecastResponse
from expensetracker.services import forecast_service

router = APIRouter(prefix="/predict", tags=["predict"])


@router.get(
    "/expenses",
    response_model=ForecastResponse,
    summary="Forecast future monthly expenses",
)
def predict_expenses(
    months: int = Query(default=3, ge=1),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> ForecastResponse:
    return forecast_service.forecast_expenses(db, user, months)
