"""
Tests for the Ask search engine (app/services/verse_search.py).

The corpus below is a small made-up set of sentences written in the general
style of a translation. It is NOT real Quran text: these tests check how the
ranking behaves (rare words, related words, coverage), not scripture.
"""
from app.services.verse_search import VerseIndex, build_query, stem, tokenize

CORPUS = [
    (1, "So be patient, and your patience is only through your Lord, and do not grieve over them."),
    (2, "Those who endure hardship with steadfast hearts will be given their reward without measure."),
    (3, "Indeed, with every hardship comes ease, so after difficulty relief will come."),
    (4, "Be kind to your parents, and when one of them grows old, never say a harsh word to them."),
    (5, "The believers spend of their wealth in charity to the poor and the needy and the orphan."),
    (6, "Do not despair of the mercy of your Lord; He forgives all sins and is the Forgiving, the Merciful."),
    (7, "Fear not, and do not grieve, for those who believe will have no sorrow."),
    (8, "Those who remember their Lord, their hearts find tranquility in remembrance."),
    (9, "Establish prayer at the two ends of the day and in the early hours of the night."),
    (10, "The earth and the heavens were created in truth, and the night and the day follow in succession."),
    (11, "Whoever lies about his Lord has gone astray, and liars will never succeed."),
    (12, "Be just, for justice is nearer to righteousness, and never let hatred stop you from being fair."),
    (13, "Mother and father deserve your gratitude, and you should honor them in humility."),
    (14, "Seek help through patience and prayer; it is hard except for the humble."),
    (15, "And the people of the garden will dwell in paradise forever, with rivers flowing beneath them."),
    (16, "Whoever fears his Lord, He will make a way out for him and provide for him from where he does not expect."),
    (17, "Indeed Allah is with the patient."),
    (18, "The day they see what they were promised, it will be as if they had stayed only an hour of a day."),
    (19, "Do not follow the whispers of Satan, for he is a clear enemy to you."),
    (20, "Spend in the cause of your Lord and do not be wasteful, for the wasteful are brothers of the devils."),
]


def make_index() -> VerseIndex:
    return VerseIndex(CORPUS)


def ids(hits):
    return [h.verse_id for h in hits]


# ---- query building -------------------------------------------------------

def test_question_words_are_dropped():
    terms = {t.stem for t in build_query("What does the Quran say about patience?")}
    assert stem("patience") in terms
    assert "what" not in terms and "quran" not in terms and "say" not in terms


def test_typed_words_outweigh_related_words():
    terms = {t.stem: t for t in build_query("anxiety")}
    assert terms[stem("anxiety")].weight == 1.0 and terms[stem("anxiety")].typed
    assert terms[stem("comfort")].weight < 1.0 and not terms[stem("comfort")].typed


def test_empty_or_stopword_only_query_returns_nothing():
    assert make_index().search("what is the") == []
    assert make_index().search("") == []


def test_tokenize_handles_curly_apostrophes_and_hyphens():
    assert tokenize("Allah’s oft-forgiving") == ["allah's", "oft", "forgiving"]


# ---- ranking quality ------------------------------------------------------

def test_patience_question_finds_patience_verses_first():
    top = ids(make_index().search("how to be patient", limit=5))
    assert top[0] in {1, 17, 14}
    assert {1, 17}.issubset(set(top))


def test_feeling_anxious_finds_comfort_verses_even_without_the_word():
    top = ids(make_index().search("I feel anxious and worried", limit=5))
    assert 7 in top[:3] or 8 in top[:3]  # "fear not / grieve" or "tranquility"


def test_kindness_to_parents_prefers_the_parent_verses():
    top = ids(make_index().search("kindness to my parents", limit=3))
    assert top[0] == 4
    assert 13 in top


def test_related_word_matching_finds_mother_father_for_parents():
    assert 13 in ids(make_index().search("parents", limit=5))


def test_charity_topic():
    assert ids(make_index().search("giving money to the poor", limit=3))[0] == 5


def test_hardship_finds_ease_verse():
    top = ids(make_index().search("I am going through a difficult time", limit=4))
    assert 3 in top


def test_despair_and_forgiveness():
    top = ids(make_index().search("will God forgive me?", limit=3))
    assert top[0] == 6


def test_coverage_prefers_verse_with_all_topic_words():
    # Verse 14 has both patience and prayer; verse 17 has only patience.
    top = ids(make_index().search("patience and prayer", limit=5))
    assert top.index(14) < top.index(17)


def test_unrelated_topic_is_not_returned():
    assert ids(make_index().search("space rockets", limit=5)) == []


def test_rare_word_beats_common_word():
    # "satan" appears once; "lord" appears in many verses
    assert ids(make_index().search("satan lord", limit=3))[0] == 19


def test_limit_is_respected():
    assert len(make_index().search("patience hardship mercy prayer", limit=3)) == 3


def test_snippet_is_around_the_matching_word():
    hit = make_index().search("charity", limit=1)[0]
    assert "charity" in hit.snippet.lower()


def test_feedback_never_adds_verses_that_did_not_match():
    idx = make_index()
    with_fb = set(ids(idx.search("patience", limit=20, feedback=True)))
    without_fb = set(ids(idx.search("patience", limit=20, feedback=False)))
    assert with_fb == without_fb


def test_results_are_deterministic():
    idx = make_index()
    assert idx.search("mercy and forgiveness") == idx.search("mercy and forgiveness")


# ---- behaviours found by testing on the full text -------------------------

def test_phrase_bonus_finds_verse_that_never_uses_the_typed_word():
    idx = VerseIndex([
        (1, "Unquestionably, by the remembrance of the Lord hearts are assured."),
        (2, "The merchants measured grain in the market."),
        (3, "Mountains stand firm upon the earth."),
    ])
    assert ids(idx.search("I feel anxious")) == [1]


def test_opening_letters_are_not_searchable_but_the_rest_of_the_verse_is():
    idx = VerseIndex([
        (1, "Alif, Lam, Meem, Sad"),
        (2, "Sad. By the Book containing a reminder"),
        (3, "Be not sad, for your Lord is near"),
    ])
    assert ids(idx.search("sad")) == [3]
    assert 2 in ids(idx.search("reminder"))


def test_feel_and_treat_are_not_topic_words():
    terms = {t.stem for t in build_query("how should I treat people when I feel angry")}
    assert stem("treat") not in terms and stem("feel") not in terms
    assert stem("angry") in terms


def test_god_is_ignored_when_there_is_a_real_topic_but_kept_when_alone():
    with_topic = {t.stem for t in build_query("will God forgive me")}
    assert "god" not in with_topic
    assert "god" in {t.stem for t in build_query("who is God")}


def test_every_phrase_trigger_and_phrase_is_well_formed():
    from app.services.verse_search import PHRASES

    for typed, phrases in PHRASES:
        assert typed
        for phrase, bonus in phrases:
            assert len(tokenize(phrase)) >= 2, phrase
            assert 0 < bonus <= 10, phrase
