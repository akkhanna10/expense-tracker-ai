"""Category endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from expensetracker import models
from expensetracker.database import get_db
from expensetracker.deps import get_current_user
from expensetracker.schemas import CategoryCreate, CategoryRead

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=list[CategoryRead], summary="List the user's categories")
def list_categories(
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> list[models.Category]:
    return list(
        db.execute(
            select(models.Category)
            .where(models.Category.user_id == user.id)
            .order_by(models.Category.type, models.Category.name)
        ).scalars()
    )


@router.post(
    "",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a custom category",
)
def create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
) -> models.Category:
    duplicate = db.execute(
        select(models.Category).where(
            models.Category.user_id == user.id,
            models.Category.name == payload.name,
            models.Category.type == payload.type,
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A {payload.type.value} category named '{payload.name}' already exists",
        )
    category = models.Category(
        user_id=user.id, name=payload.name, type=payload.type, icon=payload.icon
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return category
