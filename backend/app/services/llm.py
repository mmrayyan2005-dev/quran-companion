"""
Tiny Gemini client (plain HTTPS, no extra package).

Why it is its own file: if Google renames or retires a model, or you want to
switch provider, this is the only place that changes. Model names come from the
environment (GEMINI_MODEL, GEMINI_MODEL_BACKUP), not from code.

Behaviour that keeps the feature from breaking:
  * tries the main model, then the backup model(s) (GEMINI_MODEL_BACKUP may list
    several, separated by commas);
  * retries once when Google answers 'high demand' (503);
  * a model that says "quota used up" (429) is skipped for a while instead of
    being hammered;
  * the whole thing has a time budget (TOTAL_BUDGET_SECONDS), so a slow Google can
    never leave the page waiting for minutes;
  * any failure raises LLMUnavailable, and the caller falls back to showing
    just the sources.
"""
from __future__ import annotations

import logging
import time

import httpx

from app.db.config import settings

log = logging.getLogger(__name__)

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
QUOTA_COOLDOWN_SECONDS = 90
KEY_PROBLEM_COOLDOWN_SECONDS = 300
RETRY_STATUSES = {500, 502, 503, 504}  # Google-side hiccups: worth one more try
RETRY_WAIT_SECONDS = 3
ATTEMPTS_PER_MODEL = 2
TOTAL_BUDGET_SECONDS = 40  # the whole answer, all models and retries together
ATTEMPT_CAP_SECONDS = 25  # one single request to Google

_skip_until: dict[str, float] = {}


class LLMUnavailable(Exception):
    """No model could produce an answer right now."""


def _models() -> list[str]:
    seen: list[str] = []
    names = [settings.gemini_model] + (settings.gemini_model_backup or "").split(",")
    for name in names:
        name = (name or "").strip()
        if name and name not in seen:
            seen.append(name)
    return seen


def extract_text(data: dict) -> str:
    """Pull the answer text out of a generateContent response ('' if there is none)."""
    candidates = data.get("candidates") or []
    if not candidates:
        return ""
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    # skip "thought" parts: only the visible answer is wanted
    return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()


def _error_message(response: httpx.Response) -> str:
    try:
        return str((response.json().get("error") or {}).get("message", ""))[:200]
    except Exception:
        return response.text[:200]


class _KeyProblem(Exception):
    """The API key was refused: no model will work."""


def _try_model(model: str, headers: dict, body: dict, deadline: float) -> str | None:
    """One model, with a short retry when Google says 'high demand' (503)."""
    for attempt in range(ATTEMPTS_PER_MODEL):
        remaining = deadline - time.monotonic()
        if remaining < 3:
            return None  # out of time: stop trying
        last = attempt == ATTEMPTS_PER_MODEL - 1
        try:
            response = httpx.post(
                API_URL.format(model=model),
                headers=headers,
                json=body,
                timeout=min(settings.llm_timeout_seconds, ATTEMPT_CAP_SECONDS, remaining),
            )
        except httpx.HTTPError as exc:
            log.warning("Gemini %s: network problem (%s)", model, type(exc).__name__)
            if not last:
                time.sleep(RETRY_WAIT_SECONDS)
                continue
            return None

        if response.status_code == 200:
            text = extract_text(response.json())
            if not text:
                log.warning("Gemini %s: empty answer", model)
                return None
            return text

        log.warning("Gemini %s: HTTP %s %s", model, response.status_code, _error_message(response))
        if response.status_code in RETRY_STATUSES:
            if not last:
                time.sleep(RETRY_WAIT_SECONDS)
                continue
            return None
        if response.status_code == 429:
            _skip_until[model] = time.monotonic() + QUOTA_COOLDOWN_SECONDS
            return None
        if response.status_code in (401, 403):
            raise _KeyProblem()
        return None  # 400 / 404 etc.: this model cannot be used, try the next one
    return None


def generate(system: str, user: str) -> tuple[str, str]:
    """Returns (answer_text, model_used) or raises LLMUnavailable."""
    key = settings.gemini_api_key.strip()
    if not key:
        raise LLMUnavailable("GEMINI_API_KEY is not set")

    body = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 4096},
    }
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}

    deadline = time.monotonic() + TOTAL_BUDGET_SECONDS
    tried_any = False
    for model in _models():
        if _skip_until.get(model, 0) > time.monotonic():
            continue
        tried_any = True
        try:
            text = _try_model(model, headers, body, deadline)
        except _KeyProblem:
            for m in _models():
                _skip_until[m] = time.monotonic() + KEY_PROBLEM_COOLDOWN_SECONDS
            break
        if text:
            return text, model

    if not tried_any:
        raise LLMUnavailable("all models are cooling down")
    raise LLMUnavailable("no model answered")
