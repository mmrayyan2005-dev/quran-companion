"""
Written answers: helpers + the endpoint, with the AI and the source lookup
replaced by fakes (no network, no Postgres needed).
"""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import ask as ask_module
from app.core.security import create_access_token
from app.db.config import settings
from app.db.session import Base, get_db
from app.main import app
from app.models.user_data import User
from app.services import ask_service, llm
from app.services.ask_service import Source


# ------------------------------------------------------------ pure helpers --

def test_same_topic_different_wording_shares_a_cache_key():
    a = ask_service.cache_key("How to distribute inheritances?")
    b = ask_service.cache_key("distribute inheritance")
    assert a == b


def test_different_topics_have_different_keys():
    assert ask_service.cache_key("rules of inheritance") != ask_service.cache_key("rules of fasting")


def test_sanitize_removes_invented_citations_and_splits_groups():
    text = "Children inherit [V1, H2]. Spouses too [V9]. Also [H1]."
    clean, used = ask_service.sanitize_citations(text, {"V1", "H1", "H2"})
    assert "[V9]" not in clean
    assert "[V1][H2]" in clean
    assert used == ["V1", "H2", "H1"]


def test_sanitize_with_no_valid_citation_returns_empty_used():
    clean, used = ask_service.sanitize_citations("Nothing sourced [V7].", {"V1"})
    assert used == []
    assert "[V7]" not in clean


def test_build_tsquery_is_a_safe_or_query():
    typed, related = ask_service.query_words("how to distribute inheritances; DROP TABLE users")
    q = ask_service.build_tsquery(typed, related)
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
    typed, related = ask_service.query_words("inheritance shares")
    rows = [
        _hadith("Give the shares of the inheritance to those entitled to them.", number=1),
        _hadith("Pray at the right time.", number=2),
        _hadith("Distribute the inheritance fairly.", grade="Da'if", number=3),
    ]
    best = ask_service.rerank_hadith(rows, typed, related)
    assert [h.hadith_number for h in best] == [1]


def test_generic_words_are_dropped_from_the_hadith_search_when_others_exist():
    typed, _ = ask_service.query_words("rulings of inheritance in islam")
    assert typed == ["inheritance"]
    only_generic, _ = ask_service.query_words("laws")
    assert only_generic == ["laws"]  # kept: it is all the person typed


def test_misspelled_questions_are_caught_before_the_ai_is_called():
    sources = [Source("H1", "hadith", "Tirmidhi #2565", "Al-Hur Al-'Ein raise their voices")]
    assert not ask_service.enough_coverage("rukings of inheritenc ein islam", sources)
    good = [Source("V1", "verse", "An-Nisa (4:11)", "shares of inheritance for the rulings of heirs")]
    assert ask_service.enough_coverage("rulings of inheritance", good)
    assert ask_service.enough_coverage("patience", sources)  # short questions are never blocked


def test_prompt_contains_every_source_id_and_the_rules():
    sources = [
        Source("V1", "verse", "An-Nisa (4:11)", "Allah instructs you concerning your children"),
        Source("H1", "hadith", "Sahih al-Bukhari #1", "Give the shares", grade="Sahih"),
    ]
    system, user = ask_service.build_prompt("inheritance?", sources)
    assert "[V1]" in user and "[H1]" in user and "grade: Sahih" in user
    assert "ONLY" in system


def test_long_verses_reach_the_model_whole():
    long_text = "word " * 300 + "the mother's third condition is here."  # ~1,500 characters
    system, user = ask_service.build_prompt("q", [Source("V1", "verse", "An-Nisa (4:11)", long_text)])
    assert "condition is here" in user


def test_prompt_demands_conditions_and_a_not_covered_line():
    assert "condition" in ask_service.SYSTEM_PROMPT
    assert "Not covered in these sources" in ask_service.SYSTEM_PROMPT


def test_hadith_must_contain_a_typed_word_not_just_related_ones():
    typed, related = ask_service.query_words("how to be patient in hardship")
    rows = [
        _hadith("Wonderful is the affair of the believer, in hardship he is patient.", number=1),
        _hadith("There is relief after trial and distress.", number=2),  # only related words
    ]
    best = ask_service.rerank_hadith(rows, typed, related)
    assert [h.hadith_number for h in best] == [1]


def test_weakly_matching_hadith_below_the_floor_are_dropped():
    typed, related = ask_service.query_words("inheritance shares of children")
    rows = [
        _hadith("Give the shares of the inheritance to the children entitled to them.", number=1),
        _hadith("A long hadith about travel. " + "filler " * 150 + "someone mentions inheritance once.", number=2),
    ]
    best = ask_service.rerank_hadith(rows, typed, related)
    assert [h.hadith_number for h in best] == [1]


SRC = [
    {"id": "V1", "text_english": "for his mother is one third. For one's parents, each is a sixth. Two thirds for daughters; half for one."},
    {"id": "V2", "text_english": "for you is one fourth of what they leave"},
]


def test_figures_that_match_the_cited_source_are_not_flagged():
    answer = "The mother gets one-third [V1]. Daughters share two-thirds, or half if one [V1]. Husbands get a quarter [V2]."
    assert ask_service.check_figures(answer, SRC) == []


def test_an_invented_or_misattributed_figure_is_flagged():
    answer = "Wives receive one-eighth [V2]. Parents get a sixth [V1]."
    assert ask_service.check_figures(answer, SRC) == ["1/8"]


def test_sentences_without_citations_are_ignored():
    assert ask_service.check_figures("Some say a half is typical.", SRC) == []


def test_extract_text_skips_thought_parts():
    data = {"candidates": [{"content": {"parts": [{"text": "hidden", "thought": True}, {"text": "Visible answer."}]}}]}
    assert llm.extract_text(data) == "Visible answer."
    assert llm.extract_text({}) == ""


# ------------------------------------------------------------- the endpoint --

@pytest.fixture()
def client(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    db = Session()
    user = User(email="a@example.com", hashed_password="x", is_verified=True)
    db.add(user)
    db.commit()
    token = create_access_token(str(user.id))
    unverified = User(email="b@example.com", hashed_password="x", is_verified=False)
    db.add(unverified)
    db.commit()
    bad_token = create_access_token(str(unverified.id))
    db.close()

    sources = [
        Source("V1", "verse", "An-Nisa (4:11)", "Allah instructs you concerning your children", link="/surah/4?ayah=11"),
        Source("H1", "hadith", "Sahih al-Bukhari #6746", "Give the shares to those entitled", grade="Sahih", link="/hadith/bukhari"),
    ]
    monkeypatch.setattr(ask_service, "gather_sources", lambda db, q: list(sources))
    monkeypatch.setattr(settings, "ask_daily_limit", 2)

    calls = {"n": 0}

    def fake_generate(system, user_prompt):
        calls["n"] += 1
        return "Children receive fixed shares [V1], as the Prophet confirmed [H1]. Invented [V9].", "fake-model"

    monkeypatch.setattr(llm, "generate", fake_generate)
    tc = TestClient(app)
    tc.headers.update({"Authorization": f"Bearer {token}"})
    tc.calls = calls
    tc.bad_token = bad_token
    yield tc
    app.dependency_overrides.clear()


def test_requires_login():
    r = TestClient(app).post("/api/v1/ask", json={"question": "rules of inheritance"})
    assert r.status_code == 401


def test_unverified_account_is_refused(client):
    r = client.post("/api/v1/ask", json={"question": "rules of inheritance"}, headers={"Authorization": f"Bearer {client.bad_token}"})
    assert r.status_code == 401


def test_answer_is_written_cleaned_and_marks_cited_sources(client):
    r = client.post("/api/v1/ask", json={"question": "rules of inheritance in islam"})
    assert r.status_code == 200
    body = r.json()
    assert body["ai_used"] and not body["from_cache"]
    assert "[V9]" not in body["answer"]
    assert [s["cited"] for s in body["sources"]] == [True, True]
    assert body["remaining_today"] == 1
    assert "not a fatwa" in body["disclaimer"]


def test_repeat_question_is_served_from_saved_answers_for_free(client):
    client.post("/api/v1/ask", json={"question": "rules of inheritance in islam"})
    r = client.post("/api/v1/ask", json={"question": "Islam inheritance rules?"})
    assert r.json()["from_cache"] is True
    assert client.calls["n"] == 1
    assert r.json()["remaining_today"] == 1  # the cache hit cost nothing


def test_daily_limit_returns_sources_only_not_an_error(client):
    client.post("/api/v1/ask", json={"question": "rules of inheritance in islam"})
    client.post("/api/v1/ask", json={"question": "rules of fasting in ramadan"})
    r = client.post("/api/v1/ask", json={"question": "rules of prayer for travellers"})
    body = r.json()
    assert r.status_code == 200
    assert body["answer"] is None and len(body["sources"]) == 2
    assert "reset tomorrow" in body["notice"]
    assert client.calls["n"] == 2


def test_ai_down_falls_back_to_sources_and_refunds_the_use(client, monkeypatch):
    def boom(system, user_prompt):
        raise llm.LLMUnavailable("quota")

    monkeypatch.setattr(llm, "generate", boom)
    r = client.post("/api/v1/ask", json={"question": "rules of inheritance in islam"})
    body = r.json()
    assert r.status_code == 200 and body["answer"] is None and body["sources"]
    assert body["remaining_today"] == 2  # not charged


def test_answer_without_valid_citations_is_rejected_and_not_saved(client, monkeypatch):
    monkeypatch.setattr(llm, "generate", lambda s, u: ("Confident but unsourced [V7].", "fake-model"))
    r = client.post("/api/v1/ask", json={"question": "rules of inheritance in islam"})
    assert r.json()["answer"] is None
    # nothing was saved: the next try calls the AI again
    monkeypatch.setattr(llm, "generate", lambda s, u: ("Now sourced [V1].", "fake-model"))
    r2 = client.post("/api/v1/ask", json={"question": "rules of inheritance in islam"})
    assert r2.json()["answer"].startswith("Now sourced")


def test_no_sources_means_no_ai_call(client, monkeypatch):
    monkeypatch.setattr(ask_service, "gather_sources", lambda db, q: [])
    r = client.post("/api/v1/ask", json={"question": "something unrelated"})
    assert r.json()["answer"] is None and client.calls["n"] == 0


def test_unmatched_fraction_adds_a_gentle_notice_but_keeps_the_answer(client, monkeypatch):
    monkeypatch.setattr(llm, "generate", lambda s, u: ("Wives get one-eighth [V1].", "fake-model"))
    body = client.post("/api/v1/ask", json={"question": "rules of inheritance in islam"}).json()
    assert body["answer"] and "fractions" in body["notice"]
    # the saved copy shows the same notice
    again = client.post("/api/v1/ask", json={"question": "rules of inheritance in islam"}).json()
    assert again["from_cache"] and "fractions" in again["notice"]


def test_a_misspelled_question_gets_a_spelling_hint_and_costs_nothing(client, monkeypatch):
    r = client.post("/api/v1/ask", json={"question": "rukings of inheritenc ein islam"})
    body = r.json()
    assert body["answer"] is None and body["sources"] == []
    assert "spelling" in body["notice"]
    assert client.calls["n"] == 0
    assert body["remaining_today"] == 2
