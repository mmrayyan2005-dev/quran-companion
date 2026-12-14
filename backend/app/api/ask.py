"""
POST /api/v1/ask - a written answer to a question, built from Quran verses and
hadith ("open-book exam": the AI may only use the sources we hand it).

Protections, so the free AI quota is never a problem:
  * login required (email-verified accounts only);
  * saved answers: a repeated question is served from the database for free;
  * a daily limit of fresh answers per user (ASK_DAILY_LIMIT);
  * if the AI is unavailable or out of quota, the person still gets the
    sources, with a short notice, never an error page.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.config import settings
from app.db.session import get_db
from app.models.ask import AskAnswer, AskUsage
from app.models.user_data import User
from app.services import ask_service, llm

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/ask", tags=["ask"])

_oauth2 = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def current_user(token: str | None = Depends(_oauth2), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Please log in to use written answers.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise unauthorized
    subject = decode_access_token(token)
    if not subject or not str(subject).isdigit():
        raise unauthorized
    user = db.get(User, int(subject))
    if user is None or not user.is_verified:
        raise unauthorized
    return user


class AskIn(BaseModel):
    question: str = Field(min_length=5, max_length=300)


class SourceOut(BaseModel):
    id: str
    kind: str
    ref: str
    text_english: str
    text_arabic: str | None = None
    grade: str | None = None
    link: str = ""
    cited: bool = False


class AskOut(BaseModel):
    question: str
    answer: str | None
    sources: list[SourceOut]
    disclaimer: str = ask_service.DISCLAIMER
    from_cache: bool = False
    ai_used: bool = False
    notice: str | None = None
    remaining_today: int = 0


def _today():
    return datetime.now(timezone.utc).date()


def _usage_row(db: Session, user: User) -> AskUsage:
    row = db.query(AskUsage).filter(AskUsage.user_id == user.id, AskUsage.used_on == _today()).first()
    if row is None:
        row = AskUsage(user_id=user.id, used_on=_today(), count=0)
        db.add(row)
        try:
            db.commit()
        except IntegrityError:  # two requests created it at once
            db.rollback()
            row = db.query(AskUsage).filter(AskUsage.user_id == user.id, AskUsage.used_on == _today()).one()
    return row


def _remaining(row: AskUsage) -> int:
    return max(0, settings.ask_daily_limit - row.count)


def _sources_out(sources: list[dict], cited: list[str] | None) -> list[SourceOut]:
    cited_set = set(cited or [])
    return [SourceOut(**{**s, "cited": s["id"] in cited_set}) for s in sources]


@router.post("", response_model=AskOut)
def ask(payload: AskIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    question = " ".join(payload.question.split())
    usage = _usage_row(db, user)

    # 1) saved answer: free, does not use the daily limit
    key = ask_service.cache_key(question)
    saved = db.query(AskAnswer).filter(AskAnswer.question_key == key).first()
    if saved is not None:
        data = json.loads(saved.sources_json)
        flagged = ask_service.check_figures(saved.answer, data["sources"])
        return AskOut(
            question=question,
            answer=saved.answer,
            sources=_sources_out(data["sources"], data["cited"]),
            from_cache=True,
            ai_used=True,
            notice=ask_service.FIGURES_NOTICE if flagged else None,
            remaining_today=_remaining(usage),
        )

    # 2) find the sources
    sources = ask_service.gather_sources(db, question)
    if sources and not ask_service.enough_coverage(question, sources):
        sources = []  # almost certainly a typo: do not answer from unrelated texts
    as_dicts = [s.as_dict() for s in sources]
    if not sources:
        return AskOut(
            question=question,
            answer=None,
            sources=[],
            notice="I couldn't find good matches for that. Please check the spelling or try simpler words.",
            remaining_today=_remaining(usage),
        )

    def sources_only(notice: str) -> AskOut:
        return AskOut(
            question=question,
            answer=None,
            sources=_sources_out(as_dicts, None),
            notice=notice,
            remaining_today=_remaining(usage),
        )

    # 3) daily limit
    if usage.count >= settings.ask_daily_limit:
        return sources_only(
            f"You've used your {settings.ask_daily_limit} written answers for today. "
            "Here are the sources I found; written answers reset tomorrow."
        )

    # 4) ask the AI (reserve the use first, give it back if nothing came out)
    usage.count += 1
    db.commit()

    def refund() -> None:
        usage.count = max(0, usage.count - 1)
        db.commit()

    system, user_prompt = ask_service.build_prompt(question, sources)
    try:
        text, model = llm.generate(system, user_prompt)
    except llm.LLMUnavailable as exc:
        log.warning("written answer unavailable: %s", exc)
        refund()
        return sources_only("The writing assistant is busy right now, so here are just the sources I found.")

    clean, cited = ask_service.sanitize_citations(text, {s.id for s in sources})
    if not cited:
        log.warning("answer rejected: no valid citations")
        refund()
        return sources_only("I couldn't write a properly sourced answer, so here are the sources I found.")

    # 5) save it for next time
    try:
        db.add(
            AskAnswer(
                question_key=key,
                question=question[:400],
                answer=clean,
                sources_json=json.dumps({"sources": as_dicts, "cited": cited}),
                model=model,
            )
        )
        db.commit()
    except IntegrityError:
        db.rollback()

    flagged = ask_service.check_figures(clean, as_dicts)
    return AskOut(
        question=question,
        answer=clean,
        sources=_sources_out(as_dicts, cited),
        ai_used=True,
        notice=ask_service.FIGURES_NOTICE if flagged else None,
        remaining_today=_remaining(usage),
    )
