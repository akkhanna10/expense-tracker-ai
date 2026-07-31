"""Shared FastAPI dependencies."""

from collections.abc import Generator

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from expensetracker import models
from expensetracker.database import get_db
from expensetracker.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)

_DEFAULT_CATEGORIES = [
    ("Food & Dining", "expense", "🍔"),
    ("Transport", "expense", "🚗"),
    ("Housing", "expense", "🏠"),
    ("Utilities", "expense", "💡"),
    ("Shopping", "expense", "🛍️"),
    ("Entertainment", "expense", "🎬"),
    ("Health", "expense", "🏥"),
    ("Education", "expense", "📚"),
    ("Travel", "expense", "✈️"),
    ("Other", "expense", "📦"),
    ("Salary", "income", "💼"),
    ("Investment", "income", "📈"),
    ("Gift", "income", "🎁"),
]


def create_default_categories(db: Session, user: models.User) -> None:
    """Seed a fresh user with sensible default categories."""
    for name, kind, icon in _DEFAULT_CATEGORIES:
        db.add(
            models.Category(
                user_id=user.id,
                name=name,
                type=models.TxType(kind),
                icon=icon,
                is_default=True,
            )
        )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> models.User:
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise credentials_exc
    try:
        user_id = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        raise credentials_exc
    user = db.get(models.User, user_id)
    if user is None or not user.is_active:
        raise credentials_exc
    return user
