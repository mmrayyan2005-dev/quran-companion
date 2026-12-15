from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.verses import _get_index
from app.db.session import get_db
from app.schemas.sources import SourcesOut, SourceOut
from app.services.rate_limit import limiter
from app.services.source_search import enough_coverage, gather_sources
from app.services.spelling import correct_question, known_words

router = APIRouter(prefix="/api/v1", tags=["sources"])

REQUESTS_PER_MINUTE = 40
NO_MATCH_NOTE = "I couldn't find good matches for that. Please check the spelling or try simpler words."


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.get("/sources", response_model=SourcesOut)
def find_sources(
    request: Request,
    q: str = Query(..., min_length=3, max_length=200, description="A question or topic"),
    db: Session = Depends(get_db),
):
    """Quran verses and hadith that best match the question. No login, no AI."""
    wait = limiter.check(f"sources:{_client_ip(request)}", REQUESTS_PER_MINUTE, 60)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You're searching very fast. Please wait a moment.",
            headers={"Retry-After": str(wait)},
        )

    original = " ".join(q.split())
    fixed = correct_question(original, known_words(_get_index(db))) or original
    results = gather_sources(db, fixed)
    changed = fixed.lower() != " ".join(original.lower().split()).strip(" ?!.")

    note = None
    if results and not enough_coverage(fixed, results):
        results = []  # stray-word matches only: almost certainly a typo we could not fix
    if not results:
        note = NO_MATCH_NOTE

    return SourcesOut(
        query=original,
        searched_as=fixed if changed else None,
        note=note,
        sources=[SourceOut(**s.as_dict()) for s in results],
    )
