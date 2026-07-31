"""Password hashing and JWT utilities."""

from datetime import datetime, timedelta, timezone

import jwt
from passlib.context import CryptContext

from expensetracker.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(subject: int, expires_minutes: int | None = None) -> str:
    expire_minutes = expires_minutes or settings.jwt_access_token_expire_minutes
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(subject),
        "iat": now,
        "exp": now + timedelta(minutes=expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int:
    """Decode and validate a JWT, returning the user id (subject).

    Raises jwt.PyJWTError on invalid/expired tokens.
    """
    payload = jwt.decode(
        token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
    )
    subject = payload.get("sub")
    if subject is None:
        raise jwt.InvalidTokenError("Token has no subject")
    return int(subject)
