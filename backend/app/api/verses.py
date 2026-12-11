import re
import threading

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.db.session import get_db
from app.models.verse import Surah, Verse, Tafsir
from app.services.verse_search import VerseIndex
from app.schemas.verse import SurahOut, VerseOut, VerseSearchResult, TafsirOut, JuzVerseOut

router = APIRouter(prefix="/api/v1", tags=["verses"])


@router.get("/surahs", response_model=list[SurahOut])
def list_surahs(db: Session = Depends(get_db)):
    return db.query(Surah).order_by(Surah.id).all()


@router.get("/surahs/{surah_id}/verses", response_model=list[VerseOut])
def get_surah_verses(surah_id: int, db: Session = Depends(get_db)):
    if not (1 <= surah_id <= 114):
        raise HTTPException(status_code=400, detail="surah_id must be between 1 and 114")
    verses = db.query(Verse).filter(Verse.surah_id == surah_id).order_by(Verse.ayah_number).all()
    if not verses:
        raise HTTPException(status_code=404, detail="Surah not found")
    return verses


@router.get("/juz/{juz_number}/verses", response_model=list[JuzVerseOut])
def get_juz_verses(juz_number: int, db: Session = Depends(get_db)):
    if not (1 <= juz_number <= 30):
        raise HTTPException(status_code=400, detail="juz_number must be between 1 and 30")

    verses = (
        db.query(Verse)
        .filter(Verse.juz_number == juz_number)
        .order_by(Verse.surah_id, Verse.ayah_number)
        .all()
    )
    if not verses:
        raise HTTPException(status_code=404, detail="Juz not found")

    return [
        JuzVerseOut(
            verse=VerseOut.model_validate(v),
            surah_name_english=v.surah.name_english,
            surah_name_transliteration=v.surah.name_transliteration,
        )
        for v in verses
    ]


@router.get("/verses/{verse_id}/tafsir", response_model=list[TafsirOut])
def get_verse_tafsir(verse_id: int, db: Session = Depends(get_db)):
    verse = db.get(Verse, verse_id)
    if verse is None:
        raise HTTPException(status_code=404, detail="Verse not found")
    return db.query(Tafsir).filter(Tafsir.verse_id == verse_id).order_by(Tafsir.source_name).all()


@router.get("/verses/search", response_model=list[VerseSearchResult])
def search_verses(
    q: str = Query(..., min_length=2, description="Search text (English translation)"),
    limit: int = Query(300, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    escaped = re.escape(q.strip())
    pg_word_boundary_pattern = rf"\m{escaped}\M"
    py_word_boundary_pattern = rf"\b{escaped}\b"

    matches = (
        db.query(Verse)
        .filter(Verse.text_translation_en.op("~*")(pg_word_boundary_pattern))
        .order_by(Verse.surah_id, Verse.ayah_number)
        .limit(limit)
        .all()
    )
    results = []
    for v in matches:
        match = re.search(py_word_boundary_pattern, v.text_translation_en, re.IGNORECASE)
        idx = match.start() if match else 0
        match_len = len(match.group()) if match else len(q)
        start = max(0, idx - 40)
        snippet = v.text_translation_en[start: idx + match_len + 40]
        results.append(
            VerseSearchResult(
                verse=VerseOut.model_validate(v),
                surah_name_english=v.surah.name_english,
                match_snippet=snippet,
            )
        )
    return results


# ---------------------------------------------------------------------------
# "Ask" search: type a question or topic, get the most relevant verses.
# No AI service involved, so nothing can expire or cost money. The ranking
# lives in app/services/verse_search.py (BM25 + stemming + related-word
# expansion). The index is built once, from the 6,236 verses already in the
# database, the first time someone asks, then reused.
# ---------------------------------------------------------------------------
_index_lock = threading.Lock()
_index: VerseIndex | None = None


def _get_index(db: Session) -> VerseIndex:
    global _index
    if _index is None:
        with _index_lock:
            if _index is None:
                rows = db.query(Verse.id, Verse.text_translation_en).all()
                _index = VerseIndex([(r.id, r.text_translation_en) for r in rows])
    return _index


def warm_up_search_index() -> None:
    from app.db.session import SessionLocal

    try:
        db = SessionLocal()
        try:
            _get_index(db)
        finally:
            db.close()
    except Exception as exc:  # never block startup because of this
        print(f"[search] warm-up skipped: {exc}")


@router.get("/verses/ask", response_model=list[VerseSearchResult])
def ask_verses(
    q: str = Query(..., min_length=3, max_length=200, description="A question or topic"),
    limit: int = Query(15, ge=1, le=50),
    db: Session = Depends(get_db),
):
    hits = _get_index(db).search(q, limit=limit)
    if not hits:
        return []

    verses = (
        db.query(Verse)
        .options(joinedload(Verse.surah))
        .filter(Verse.id.in_([h.verse_id for h in hits]))
        .all()
    )
    by_id = {v.id: v for v in verses}
    return [
        VerseSearchResult(
            verse=VerseOut.model_validate(by_id[h.verse_id]),
            surah_name_english=by_id[h.verse_id].surah.name_english,
            match_snippet=h.snippet,
        )
        for h in hits
        if h.verse_id in by_id
    ]
