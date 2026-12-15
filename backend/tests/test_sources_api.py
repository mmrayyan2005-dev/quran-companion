"""GET /api/v1/sources: public, no AI, corrects typos, rate limited."""
import pytest
from fastapi.testclient import TestClient

from app.api import sources as sources_module
from app.db.session import get_db
from app.main import app
from app.services.rate_limit import SlidingWindowLimiter, limiter
from app.services.source_search import Source
from app.services.verse_search import VerseIndex

INDEX = VerseIndex([(1, "the share of two females and the inheritance of parents")])


@pytest.fixture()
def client(monkeypatch):
    app.dependency_overrides[get_db] = lambda: iter([None])
    monkeypatch.setattr(sources_module, "_get_index", lambda db: INDEX)
    limiter.clear()
    seen = []

    def fake_gather(db, question):
        seen.append(question)
        return [
            Source(id="V1", kind="verse", ref="An-Nisaa (4:11)", text_english="inheritance of parents and the share of two females", text_arabic="ar", link="/surah/4?ayah=11"),
            Source(id="H1", kind="hadith", ref="Sahih al-Bukhari #6501", text_english="hadith text", grade="Sahih", link="/hadith/bukhari"),
        ]

    monkeypatch.setattr(sources_module, "gather_sources", fake_gather)
    c = TestClient(app)
    c.seen = seen
    yield c
    app.dependency_overrides.clear()


def test_needs_no_login_and_returns_verses_and_hadith(client):
    r = client.get("/api/v1/sources", params={"q": "rulings of inheritance"})
    assert r.status_code == 200
    body = r.json()
    assert [s["kind"] for s in body["sources"]] == ["verse", "hadith"]
    assert body["sources"][0]["link"] == "/surah/4?ayah=11" and body["sources"][1]["grade"] == "Sahih"
    assert body["searched_as"] is None


def test_typos_are_corrected_and_the_correction_is_reported(client):
    r = client.get("/api/v1/sources", params={"q": "inheritenc of paerents"})
    assert r.json()["searched_as"] == "inheritance of parents"
    assert r.json()["query"] == "inheritenc of paerents"
    assert client.seen[-1] == "inheritance of parents"


def test_a_correct_question_reports_no_correction(client):
    r = client.get("/api/v1/sources", params={"q": "Inheritance of Parents?"})
    assert r.json()["searched_as"] is None


def test_nothing_matching_gives_a_helpful_note(client, monkeypatch):
    monkeypatch.setattr(sources_module, "gather_sources", lambda db, q: [])
    body = client.get("/api/v1/sources", params={"q": "zzzz qqqq"}).json()
    assert body["sources"] == [] and "spelling" in body["note"]


def test_results_that_only_match_stray_words_are_not_shown(client, monkeypatch):
    stray = [Source(id="H1", kind="hadith", ref="Tirmidhi #2565", text_english="Al-Hur Al-'Ein raise their voices")]
    monkeypatch.setattr(sources_module, "gather_sources", lambda db, q: stray)
    body = client.get("/api/v1/sources", params={"q": "inheritance parents shares"}).json()
    assert body["sources"] == [] and body["note"]


def test_query_length_is_validated(client):
    assert client.get("/api/v1/sources", params={"q": "hi"}).status_code == 422
    assert client.get("/api/v1/sources", params={"q": "x" * 201}).status_code == 422


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(sources_module, "REQUESTS_PER_MINUTE", 2)
    assert client.get("/api/v1/sources", params={"q": "patience"}).status_code == 200
    assert client.get("/api/v1/sources", params={"q": "patience"}).status_code == 200
    r = client.get("/api/v1/sources", params={"q": "patience"})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_sliding_window_limiter_frees_slots_over_time():
    lim = SlidingWindowLimiter()
    assert lim.check("k", 2, 60, now=0) == 0
    assert lim.check("k", 2, 60, now=1) == 0
    assert lim.check("k", 2, 60, now=2) > 0
    assert lim.check("k", 2, 60, now=61) == 0
