"""
Finds the Quran verses and hadith that best match a question or topic.

Pure retrieval, no AI and no account needed:
  * verses: the in-memory BM25 index (services/verse_search.py);
  * hadith: PostgreSQL full-text search, then a re-ranking step that keeps only hadith
    containing a word the person typed.

Each result is a Source carrying its reference, text and a link to read it in context.
"""
from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass

from app.services.verse_search import CONCEPTS, STOPWORDS, stem, tokenize

log = logging.getLogger(__name__)

MAX_VERSES = 8
MAX_HADITH = 5
HADITH_RELATIVE_FLOOR = 0.35  # keep hadith scoring at least 35% of the best one
HADITH_CANDIDATES = 60
VERSE_SCORE_FLOOR = 0.3  # keep verses scoring at least 30% of the best one
STRONG_COLLECTIONS = {"bukhari", "muslim"}
# Words that appear in thousands of hadith and say nothing about the topic.
# They are dropped from the hadith search when the question has other words.
GENERIC_WORDS = frozenset(
    "islam islamic muslim muslims quran quranic allah prophet hadith hadiths verse verses ruling rulings rule rules law laws".split()
)
HADITH_QUERY_SECONDS = 8  # give up on a slow hadith search instead of making everyone wait

WEAK_GRADE = re.compile(r"mawdu|fabricat|forged|da.?if|weak|munkar", re.IGNORECASE)

@dataclass
class Source:
    id: str  # V1.. for verses, H1.. for hadith (used as the list key)
    kind: str  # "verse" | "hadith"
    ref: str
    text_english: str
    text_arabic: str | None = None
    grade: str | None = None
    link: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- hadith ----

def query_words(question: str) -> tuple[list[str], list[str]]:
    """(typed words, related words) as plain lowercase words, for the hadith search."""
    typed: list[str] = []
    typed_stems: set[str] = set()
    for w in tokenize(question):
        w = w.replace("'", "")
        if w in STOPWORDS or len(w) < 3 or not w.isalpha():
            continue
        s = stem(w)
        if s not in typed_stems:
            typed_stems.add(s)
            typed.append(w)

    specific = [w for w in typed if w not in GENERIC_WORDS]
    if specific:
        typed = specific
        typed_stems = {stem(w) for w in typed}

    related: list[str] = []
    seen = set(typed_stems)
    for trigger_words, related_words in CONCEPTS:
        if any(stem(t) in typed_stems for t in trigger_words):
            for phrase in related_words:
                for w in tokenize(phrase):
                    w = w.replace("'", "")
                    if len(w) >= 3 and w.isalpha() and w not in STOPWORDS and stem(w) not in seen:
                        seen.add(stem(w))
                        related.append(w)
    return typed, related


def build_tsquery(typed: list[str], related: list[str], cap: int = 25) -> str | None:
    """'inherit | heir | bequest' - an OR query, safe to hand to Postgres."""
    words: list[str] = []
    for w in typed + related:
        w = re.sub(r"[^a-z]", "", w.lower())
        if len(w) >= 3 and w not in words:
            words.append(w)
    return " | ".join(words[:cap]) or None


def rerank_hadith(rows, typed: list[str], related: list[str], limit: int = MAX_HADITH) -> list:
    """
    Database gives candidates; this picks the best few. Typed words count most,
    covering all typed words doubles the score, very long texts are slightly
    penalised, and Bukhari/Muslim get a small boost. Weak or fabricated hadith
    are never used as a basis for an answer.
    """
    typed_stems = {stem(w) for w in typed}
    related_stems = {stem(w) for w in related} - typed_stems
    scored = []
    for h in rows:
        grade = (getattr(h, "grade", "") or "")
        if WEAK_GRADE.search(grade):
            continue
        tokens = tokenize(h.text_english or "")
        token_stems = {stem(t.replace("'", "")) for t in tokens}
        hit_typed = len(typed_stems & token_stems)
        hit_related = len(related_stems & token_stems)
        if hit_typed == 0 and (typed_stems or hit_related == 0):
            continue  # a hadith must contain at least one word the person typed
        score = hit_typed * 1.0 + hit_related * 0.45
        score *= 1 + (hit_typed / max(1, len(typed_stems)))
        score /= 1 + len(tokens) / 400
        key = getattr(getattr(h, "collection", None), "key", "")
        if key in STRONG_COLLECTIONS:
            score *= 1.25
        if "sahih" in grade.lower():
            score *= 1.1
        scored.append((score, h))
    scored.sort(key=lambda p: -p[0])
    if not scored:
        return []
    floor = scored[0][0] * HADITH_RELATIVE_FLOOR
    return [h for sc, h in scored if sc >= floor][:limit]


# ------------------------------------------------------------ DB lookups ----

def find_verse_sources(db, question: str) -> list[Source]:
    from sqlalchemy.orm import joinedload

    from app.api.verses import _get_index
    from app.models.verse import Verse

    hits = _get_index(db).search(question, limit=MAX_VERSES * 2)
    if not hits:
        return []
    top = hits[0].score
    hits = [h for h in hits if h.score >= top * VERSE_SCORE_FLOOR][:MAX_VERSES]
    rows = (
        db.query(Verse)
        .options(joinedload(Verse.surah))
        .filter(Verse.id.in_([h.verse_id for h in hits]))
        .all()
    )
    by_id = {v.id: v for v in rows}
    sources: list[Source] = []
    for h in hits:
        v = by_id.get(h.verse_id)
        if v is None:
            continue
        n = len(sources) + 1
        sources.append(
            Source(
                id=f"V{n}",
                kind="verse",
                ref=f"{v.surah.name_transliteration} ({v.surah_id}:{v.ayah_number})",
                text_english=v.text_translation_en,
                text_arabic=getattr(v, "text_arabic", None),
                link=f"/surah/{v.surah_id}?ayah={v.ayah_number}",
            )
        )
    return sources


def find_hadith_sources(db, question: str) -> list[Source]:
    from sqlalchemy import func, literal_column, text
    from sqlalchemy.exc import SQLAlchemyError
    from sqlalchemy.orm import joinedload

    from app.models.hadith import Hadith

    typed, related = query_words(question)
    ts = build_tsquery(typed, related)
    if ts is None:
        return []
    config = literal_column("'english'")
    vector = func.to_tsvector(config, Hadith.text_english)
    query = func.to_tsquery(config, ts)
    try:
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(text(f"SET LOCAL statement_timeout = '{HADITH_QUERY_SECONDS}s'"))
        rows = (
            db.query(Hadith)
            .options(joinedload(Hadith.collection), joinedload(Hadith.book))
            .filter(vector.op("@@")(query))
            .order_by(func.ts_rank_cd(vector, query).desc())
            .limit(HADITH_CANDIDATES)
            .all()
        )
    except SQLAlchemyError as exc:
        log.warning("hadith search skipped: %s", type(exc).__name__)
        db.rollback()
        return []
    best = rerank_hadith(rows, typed, related)
    sources: list[Source] = []
    for h in best:
        n = len(sources) + 1
        sources.append(
            Source(
                id=f"H{n}",
                kind="hadith",
                ref=f"{h.collection.name} #{h.hadith_number}",
                text_english=h.text_english,
                text_arabic=getattr(h, "text_arabic", None),
                grade=(h.grade or None),
                link=f"/hadith/{h.collection.key}",
            )
        )
    return sources


def enough_coverage(question: str, sources: list[Source]) -> bool:
    """
    For questions with 3+ topic words, at least one source must contain half of
    them. A misspelled question ('inheritenc ein') matches only stray words and
    returns unrelated hadith; better to ask for a retype than to answer from those.
    """
    typed, _ = query_words(question)
    if len(typed) < 3:
        return True
    typed_stems = {stem(w) for w in typed}
    for s in sources:
        have = {stem(t.replace("'", "")) for t in tokenize(s.text_english)}
        if len(typed_stems & have) / len(typed_stems) >= 0.5:
            return True
    return False


def gather_sources(db, question: str) -> list[Source]:
    return find_verse_sources(db, question) + find_hadith_sources(db, question)
