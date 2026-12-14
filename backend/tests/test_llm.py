"""The Gemini client: retries, backup model, quota cooldown, bad key. No network."""
import pytest

from app.db.config import settings
from app.services import llm


class FakeResponse:
    def __init__(self, status, text="", message=""):
        self.status_code = status
        self._text = text
        self._message = message
        self.text = message

    def json(self):
        if self.status_code == 200:
            return {"candidates": [{"content": {"parts": [{"text": self._text}]}}]}
        return {"error": {"message": self._message}}


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    llm._skip_until.clear()
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "gemini_model", "main-model")
    monkeypatch.setattr(settings, "gemini_model_backup", "backup-one, backup-two")
    yield
    llm._skip_until.clear()


def script(monkeypatch, replies):
    """replies: dict model -> list of FakeResponse, used in order."""
    calls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        model = url.split("/models/")[1].split(":")[0]
        calls.append(model)
        return replies[model].pop(0)

    monkeypatch.setattr(llm.httpx, "post", fake_post)
    return calls


def test_models_list_handles_commas_and_duplicates(monkeypatch):
    monkeypatch.setattr(settings, "gemini_model_backup", "main-model, backup-one ,, backup-two")
    assert llm._models() == ["main-model", "backup-one", "backup-two"]


def test_503_is_retried_on_the_same_model(monkeypatch):
    calls = script(monkeypatch, {"main-model": [FakeResponse(503, message="high demand"), FakeResponse(200, "Hello")]})
    assert llm.generate("s", "u") == ("Hello", "main-model")
    assert calls == ["main-model", "main-model"]


def test_falls_through_to_the_backup_models(monkeypatch):
    calls = script(
        monkeypatch,
        {
            "main-model": [FakeResponse(503), FakeResponse(503)],
            "backup-one": [FakeResponse(404, message="no such model")],
            "backup-two": [FakeResponse(200, "From the third")],
        },
    )
    assert llm.generate("s", "u") == ("From the third", "backup-two")
    assert calls == ["main-model", "main-model", "backup-one", "backup-two"]


def test_quota_used_up_sets_a_cooldown_and_is_not_hammered(monkeypatch):
    script(
        monkeypatch,
        {
            "main-model": [FakeResponse(429, message="quota")],
            "backup-one": [FakeResponse(429)],
            "backup-two": [FakeResponse(429)],
        },
    )
    with pytest.raises(llm.LLMUnavailable):
        llm.generate("s", "u")
    # now every model is cooling down: no HTTP call is made at all
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: pytest.fail("should not call Google"))
    with pytest.raises(llm.LLMUnavailable, match="cooling"):
        llm.generate("s", "u")


def test_bad_key_stops_immediately(monkeypatch):
    calls = script(monkeypatch, {"main-model": [FakeResponse(403, message="bad key")]})
    with pytest.raises(llm.LLMUnavailable):
        llm.generate("s", "u")
    assert calls == ["main-model"]


def test_missing_key_means_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")
    with pytest.raises(llm.LLMUnavailable, match="not set"):
        llm.generate("s", "u")


def test_a_slow_google_can_never_hold_the_page_longer_than_the_budget(monkeypatch):
    clock = {"now": 1000.0}
    monkeypatch.setattr(llm.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(llm.time, "sleep", lambda s: clock.__setitem__("now", clock["now"] + s))

    def hanging_post(url, headers=None, json=None, timeout=None):
        clock["now"] += timeout  # the request used up its whole timeout
        raise llm.httpx.ReadTimeout("slow")

    monkeypatch.setattr(llm.httpx, "post", hanging_post)
    start = clock["now"]
    with pytest.raises(llm.LLMUnavailable):
        llm.generate("s", "u")
    assert clock["now"] - start <= llm.TOTAL_BUDGET_SECONDS + 1
