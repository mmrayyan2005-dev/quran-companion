"""
Password hashing and JWT token creation/verification.

Kept dependency-light on purpose: `bcrypt` for hashing (has solid
precompiled-wheel support across platforms/Python versions — a real
concern for us given the wheel issues we hit with other packages on
Python 3.14) and `pyjwt` for tokens (pure Python, no C extension at all).

These functions are pure (no DB, no FastAPI) so they're unit-testable
in isolation, same principle as the spaced repetition service.
"""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.db.config import settings


def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_access_token(subject: str, expires_delta: timedelta | None = None) -> str:
    """subject is typically the user's id (as a string) or email."""
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode = {"sub": subject, "exp": expire}
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> str | None:
    """Returns the subject (user id) if the token is a valid LOGIN token, else None."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        return None
    if "purpose" in payload:
        # e.g. an email-confirmation token: never valid as a login token
        return None
    return payload.get("sub")


EMAIL_VERIFY_PURPOSE = "verify_email"


def create_email_token(user_id: str, purpose: str = EMAIL_VERIFY_PURPOSE, expires_delta: timedelta | None = None) -> str:
    """Single-purpose, short-lived token put in the confirmation link."""
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(hours=settings.verification_token_hours)
    )
    payload = {"sub": user_id, "purpose": purpose, "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_email_token(token: str, purpose: str = EMAIL_VERIFY_PURPOSE) -> str | None:
    """Returns the user id if the token is valid, unexpired and made for this purpose."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        return None
    if payload.get("purpose") != purpose:
        return None
    return payload.get("sub")
