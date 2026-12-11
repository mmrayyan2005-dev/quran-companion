from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_email_token,
    decode_email_token,
)
from app.db.config import settings
from app.db.session import get_db
from app.models.user_data import User
from app.schemas.auth import UserSignup, MessageOut, EmailRequest, VerifyRequest, Token
from app.services.email_service import EmailSendError, check_email_address, send_verification_email

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

CHECK_INBOX = "We sent a confirmation link to {email}. Open it to activate your account (check spam too)."


def _find_user(db: Session, email: str) -> User | None:
    # Emails are case-insensitive: Ali@x.com and ali@x.com are the same person.
    return db.query(User).filter(func.lower(User.email) == email.lower()).first()


def _send_confirmation(db: Session, user: User) -> None:
    """Sends the link and records when. Raises EmailSendError if sending fails."""
    send_verification_email(user.email, create_email_token(str(user.id)))
    user.verification_sent_at = datetime.now(timezone.utc)
    db.commit()


def _cooldown_left(user: User) -> int:
    if user.verification_sent_at is None:
        return 0
    sent = user.verification_sent_at
    if sent.tzinfo is None:
        sent = sent.replace(tzinfo=timezone.utc)
    left = settings.resend_cooldown_seconds - (datetime.now(timezone.utc) - sent).total_seconds()
    return int(left) + 1 if left > 0 else 0


@router.post("/signup", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
def signup(payload: UserSignup, db: Session = Depends(get_db)):
    try:
        email = check_email_address(payload.email)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    existing = _find_user(db, email)
    if existing is not None and existing.is_verified:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    if existing is not None:
        # Signed up before but never confirmed: let them try again with a new
        # password instead of being stuck with an account they can't open.
        left = _cooldown_left(existing)
        if left:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"A confirmation email was just sent. Please wait {left}s before trying again.",
            )
        existing.hashed_password = hash_password(payload.password)
        db.commit()
        try:
            _send_confirmation(db, existing)
        except EmailSendError as exc:
            print(f"[auth] confirmation email failed: {exc}")
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                                detail="We couldn't send the confirmation email. Please try again shortly.")
        return MessageOut(message=CHECK_INBOX.format(email=email))

    user = User(email=email, hashed_password=hash_password(payload.password), is_verified=False)
    db.add(user)
    db.commit()
    db.refresh(user)
    try:
        _send_confirmation(db, user)
    except EmailSendError as exc:
        # No account without a working confirmation email.
        print(f"[auth] confirmation email failed: {exc}")
        db.query(User).filter(User.id == user.id).delete()
        db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="We couldn't send the confirmation email, so the account wasn't created. Please try again shortly.")
    return MessageOut(message=CHECK_INBOX.format(email=email))


@router.post("/verify", response_model=Token)
def verify_email(payload: VerifyRequest, db: Session = Depends(get_db)):
    user_id = decode_email_token(payload.token)
    user = db.get(User, int(user_id)) if user_id and user_id.isdigit() else None
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="This confirmation link is invalid or has expired. Request a new one from the log in page.")
    if not user.is_verified:
        user.is_verified = True
        user.verified_at = datetime.now(timezone.utc)
        db.commit()
    return Token(access_token=create_access_token(subject=str(user.id)))


@router.post("/resend-verification", response_model=MessageOut)
def resend_verification(payload: EmailRequest, db: Session = Depends(get_db)):
    # Same answer whether or not the address has an account, so this can't be
    # used to find out who is registered.
    generic = MessageOut(message="If that address has an unconfirmed account, a new confirmation link is on its way.")
    user = _find_user(db, payload.email)
    if user is None or user.is_verified:
        return generic
    left = _cooldown_left(user)
    if left:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail=f"Please wait {left}s before asking for another email.")
    try:
        _send_confirmation(db, user)
    except EmailSendError as exc:
        print(f"[auth] confirmation email failed: {exc}")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="We couldn't send the email. Please try again shortly.")
    return generic


@router.post("/login", response_model=Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # OAuth2PasswordRequestForm uses 'username' as the field name by spec —
    # we treat that field as the user's email.
    user = _find_user(db, form_data.username)
    if user is None or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please confirm your email first. We sent you a link when you signed up.",
        )

    access_token = create_access_token(subject=str(user.id))
    return Token(access_token=access_token)
