"""
Tests for the LLM summary in ml/explain.py (issue #13).

httpx.post is replaced by a fake, so these tests never call a real API.
tests/conftest.py removes any API key from .env before each test.
"""

import httpx
import pytest

from ml import explain as explain_mod

DRIVERS = [
    {"feature": "amount", "value": 1250.0, "impact": 3.9},
    {"feature": "merchant_category", "value": "shopping_net", "impact": -1.2},
    {"feature": "is_night", "value": 1, "impact": 0.8},
]
SCORES = {"M": 92.5, "B": 70.1, "S": 20.0, "G": 0.0}
TEMPLATE = explain_mod._template_summary(DRIVERS, SCORES)


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("POST", "https://example.test")
            raise httpx.HTTPStatusError(
                "error", request=request, response=httpx.Response(self.status_code, request=request)
            )

    def json(self):
        return self.payload


def groq_reply(text):
    return FakeResponse({"choices": [{"message": {"content": text}}]})


def gemini_reply(text):
    return FakeResponse({"candidates": [{"content": {"parts": [{"text": text}]}}]})


@pytest.fixture
def calls(monkeypatch):
    """Record every httpx.post call; each test sets `calls.reply` to a function."""
    class Calls(list):
        reply = None

    recorded = Calls()

    def fake_post(url, **kwargs):
        recorded.append({"url": url, **kwargs})
        return recorded.reply(url)

    recorded.reply = lambda url: pytest.fail("unexpected HTTP call")
    monkeypatch.setattr(explain_mod.httpx, "post", fake_post)
    return recorded


def test_no_key_returns_template_without_network(calls):
    assert explain_mod.generate_llm_summary(DRIVERS, SCORES) == TEMPLATE
    assert calls == []


def test_groq_summary_is_returned(monkeypatch, calls):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    calls.reply = lambda url: groq_reply("  The large amount raised the score.\n It was at night. ")

    summary = explain_mod.generate_llm_summary(DRIVERS, SCORES)

    assert summary == "The large amount raised the score. It was at night."
    (call,) = calls
    assert call["url"] == explain_mod.GROQ_URL
    assert call["headers"]["Authorization"] == "Bearer test-key"
    assert call["timeout"] == 5
    assert call["json"]["model"] == explain_mod.DEFAULT_GROQ_MODEL


def test_prompt_uses_readable_drivers_and_scores(monkeypatch, calls):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    calls.reply = lambda url: groq_reply("ok")

    explain_mod.generate_llm_summary(DRIVERS, SCORES)

    prompt = calls[0]["json"]["messages"][1]["content"]
    assert "amount (USD) = 1250.0: raised the fraud score" in prompt
    assert "merchant category = shopping_net: lowered the fraud score" in prompt
    assert "category_" not in prompt and "amt" not in prompt
    # Only scores of 50 or more are listed as high (M = 92.5, B = 70.1).
    high = prompt.split("HIGH SCORES")[1]
    assert "fraud model = 92.5" in high and "anomaly" in high
    assert "velocity" not in high and "network" not in high


def test_prompt_says_none_when_no_score_is_high(monkeypatch, calls):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    calls.reply = lambda url: groq_reply("ok")

    explain_mod.generate_llm_summary(DRIVERS, {"M": 0.01, "B": 12.0, "S": 3.0, "G": 0.0})

    prompt = calls[0]["json"]["messages"][1]["content"]
    assert prompt.split("HIGH SCORES")[1].strip().endswith("- none")


def test_reasoning_effort_only_for_gpt_oss_models(monkeypatch, calls):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    calls.reply = lambda url: groq_reply("ok")

    explain_mod.generate_llm_summary(DRIVERS, SCORES)                 # default gpt-oss
    monkeypatch.setenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    explain_mod.generate_llm_summary(DRIVERS, SCORES)

    assert calls[0]["json"]["reasoning_effort"] == "low"
    assert "reasoning_effort" not in calls[1]["json"]


@pytest.mark.parametrize(
    "failure",
    [
        lambda url: (_ for _ in ()).throw(httpx.TimeoutException("slow")),
        lambda url: FakeResponse({}, status=429),
        lambda url: FakeResponse({"unexpected": "shape"}),
        lambda url: groq_reply("   "),
    ],
    ids=["timeout", "http-error", "bad-json", "empty-text"],
)
def test_groq_failure_falls_back_to_template(monkeypatch, calls, failure):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    calls.reply = failure
    assert explain_mod.generate_llm_summary(DRIVERS, SCORES) == TEMPLATE


def test_gemini_is_used_when_only_gemini_key_is_set(monkeypatch, calls):
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key")
    calls.reply = lambda url: gemini_reply("Gemini summary.")

    assert explain_mod.generate_llm_summary(DRIVERS, SCORES) == "Gemini summary."
    assert calls[0]["headers"]["x-goog-api-key"] == "gem-key"
    assert explain_mod.DEFAULT_GEMINI_MODEL in calls[0]["url"]


def test_gemini_is_tried_when_groq_fails(monkeypatch, calls):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key")
    calls.reply = lambda url: (
        FakeResponse({}, status=500) if url == explain_mod.GROQ_URL else gemini_reply("From Gemini.")
    )

    assert explain_mod.generate_llm_summary(DRIVERS, SCORES) == "From Gemini."
    assert len(calls) == 2


def test_long_summary_is_cut(monkeypatch, calls):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    calls.reply = lambda url: groq_reply("word " * 500)
    summary = explain_mod.generate_llm_summary(DRIVERS, SCORES)
    assert len(summary) <= explain_mod.MAX_SUMMARY_CHARS


def test_model_can_be_changed_in_env(monkeypatch, calls):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "other-model")
    calls.reply = lambda url: groq_reply("ok")
    explain_mod.generate_llm_summary(DRIVERS, SCORES)
    assert calls[0]["json"]["model"] == "other-model"
