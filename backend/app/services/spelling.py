"""
Forgiving search: fixes typos in a question before it is searched.

"rukings of inheritenc ein islam" -> "rulings of inheritance islam"

Words are checked against every word that appears in the Quran translation plus
the topic words the search already knows. Only a word that is NOT known is
touched, and only when a very similar known word exists; otherwise it is left
alone. Very short unknown words ("ein", "ka") are dropped as noise, because they
otherwise match random hadith.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from app.services.verse_search import CONCEPTS, STOPWORDS, stem

_WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
CUTOFF = 0.78  # how similar a known word must be to replace an unknown one
CUTOFF_OTHER_FIRST_LETTER = 0.9  # a typo rarely changes the first letter, so ask for more proof

# Real words that are not in the Quran translation (hadith names, Arabic terms, ...).
# They must never be "corrected".
PROTECTED = frozenset(
    """islam islamic hadith hadiths bukhari muslim tirmidhi dawud daud majah nasai malik muwatta nawawi
    qudsi hurairah huraira aisha ayesha umar uthman ali abbas anas ibn abu bint sunnah sunan sahih hasan
    salah salat namaz zakat zakah hajj umrah riba halal haram dua fiqh fatwa tafsir surah ayah ayat wudu
    jannah jahannam shaitan tawheed tawhid iman taqwa sabr shukr tawbah nikah talaq faraid mirath
    wasiyyah kaaba makkah madinah ramadan eid jummah jumuah quranic quran""".split()
)


# Everyday words people use in questions that the translation itself may not contain.
EXTRA_WORDS = frozenset(
    """ruling rulings rule rules law laws regulation regulations permissible impermissible permitted
    allowed forbidden obligatory recommended disliked importance important benefits benefit virtue
    virtues meaning explanation difference relationship relationships conditions condition
    requirements requirement etiquette manners rights responsibilities duties punishment punishments
    reward rewards definition types guidance advice lesson lessons story stories narrated narration
    narrations married divorced pregnant pregnancy children inheritance parents neighbors neighbours
    financial finances business employment job jobs worker workers employer education students""".split()
)


class KnownWords(dict):
    """Word -> how common it is, plus `stems`: the roots of those words (correctly -> correct)."""

    stems: frozenset[str] = frozenset()


def known_words(index) -> KnownWords:
    """Built once per search index and cached on it."""
    cached = getattr(index, "_known_words", None)
    if cached is None:
        cached = KnownWords(index.vocab)
        for w in EXTRA_WORDS:
            cached.setdefault(w, 60)
        for typed, related in CONCEPTS:
            for w in typed + related:
                cached.setdefault(w.lower().replace("'", ""), 50)
        cached.stems = frozenset(stem(w) for w in cached)
        index._known_words = cached
    return cached


def _best_match(word: str, known: dict[str, int]) -> str | None:
    matcher = SequenceMatcher(None)
    matcher.set_seq2(word)
    best: tuple[float, int] | None = None
    best_word: str | None = None
    for cand, freq in known.items():
        if abs(len(cand) - len(word)) > 3:
            continue
        needed = CUTOFF if cand[0] == word[0] else CUTOFF_OTHER_FIRST_LETTER
        matcher.set_seq1(cand)
        if matcher.real_quick_ratio() < needed or matcher.quick_ratio() < needed:
            continue
        ratio = matcher.ratio()
        if ratio < needed:
            continue
        key = (round(ratio, 2), freq)  # near-ties go to the more common word
        if best is None or key > best:
            best, best_word = key, cand
    return best_word


def correct_question(question: str, known: dict[str, int]) -> str:
    """Returns the question with typos fixed (lower-case words joined by single spaces)."""
    out: list[str] = []
    for raw in _WORD.findall(question.lower()):
        word = raw.replace("'", "")
        if word in known or word in STOPWORDS or word in PROTECTED or stem(word) in getattr(known, "stems", ()):
            out.append(raw)  # a known word, or another form of one (correctly / correct)
            continue
        if len(word) <= 3:
            continue  # unknown and tiny: noise such as "ein"
        out.append(_best_match(word, known) or raw)
    return " ".join(out)
