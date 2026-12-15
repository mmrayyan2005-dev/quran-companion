"""Finding verses and hadith for a question (app/services/source_search.py): the pure helpers."""
from types import SimpleNamespace

from app.services import source_search
from app.services.source_search import Source


def test_build_tsquery_is_a_safe_or_query():
    typed, related = source_search.query_words("how to distribute inheritances; DROP TABLE users")
    q = source_search.build_tsquery(typed, related)
    assert " | " in q
    assert ";" not in q and "'" not in q


def _hadith(text, grade="Sahih", collection="bukhari", number=1):
    return SimpleNamespace(
        text_english=text,
        grade=grade,
        collection=SimpleNamespace(key=collection, name=collection.title()),
        hadith_number=number,
    )


def test_rerank_drops_weak_and_prefers_matching_text():
    typed, related = source_search.query_words("inheritance shares")
    rows = [
        _hadith("Give the shares of the inheritance to those entitled to them.", number=1),
        _hadith("Pray at the right time.", number=2),
        _hadith("Distribute the inheritance fairly.", grade="Da'if", number=3),
    ]
    best = source_search.rerank_hadith(rows, typed, related)
    assert [h.hadith_number for h in best] == [1]


def test_generic_words_are_dropped_from_the_hadith_search_when_others_exist():
    typed, _ = source_search.query_words("rulings of inheritance in islam")
    assert typed == ["inheritance"]
    only_generic, _ = source_search.query_words("laws")
    assert only_generic == ["laws"]  # kept: it is all the person typed


def test_questions_with_an_unfixable_typo_are_caught():
    sources = [Source("H1", "hadith", "Tirmidhi #2565", "Al-Hur Al-'Ein raise their voices")]
    assert not source_search.enough_coverage("rukings of inheritenc ein islam", sources)
    good = [Source("V1", "verse", "An-Nisa (4:11)", "shares of inheritance for the rulings of heirs")]
    assert source_search.enough_coverage("rulings of inheritance", good)
    assert source_search.enough_coverage("patience", sources)  # short questions are never blocked


def test_hadith_must_contain_a_typed_word_not_just_related_ones():
    typed, related = source_search.query_words("how to be patient in hardship")
    rows = [
        _hadith("Wonderful is the affair of the believer, in hardship he is patient.", number=1),
        _hadith("There is relief after trial and distress.", number=2),  # only related words
    ]
    best = source_search.rerank_hadith(rows, typed, related)
    assert [h.hadith_number for h in best] == [1]


def test_weakly_matching_hadith_below_the_floor_are_dropped():
    typed, related = source_search.query_words("inheritance shares of children")
    rows = [
        _hadith("Give the shares of the inheritance to the children entitled to them.", number=1),
        _hadith("A long hadith about travel. " + "filler " * 150 + "someone mentions inheritance once.", number=2),
    ]
    best = source_search.rerank_hadith(rows, typed, related)
    assert [h.hadith_number for h in best] == [1]


def test_source_converts_to_a_plain_dict():
    s = Source(id="V1", kind="verse", ref="An-Nisa (4:11)", text_english="t", link="/surah/4?ayah=11")
    assert s.as_dict()["ref"] == "An-Nisa (4:11)"
