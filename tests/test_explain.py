"""
Tests for LLM summary generation in ml/explain.py.
"""

import httpx

from ml import explain as explain_mod


def test_generate_llm_summary_without_key_makes_no_network_call(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    def fail_if_called(*args, **kwargs):
        raise AssertionError("httpx.post must not be called without an API key")

    monkeypatch.setattr(httpx, "post", fail_if_called)

    drivers = [{"feature": "amt", "value": 1250.0, "impact": 4.029}]
    scores = {"M": 95.0, "B": 65.0, "S": 10.0, "G": 0.0}
    summary = explain_mod.generate_llm_summary(drivers, scores)

    assert "amt" in summary
    assert "M=95.0" in summary
    assert "B=65.0" in summary


def test_generate_llm_summary_uses_groq_when_key_set(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": "The high transaction amount and late-night hour strongly pushed the fraud score up."
                        }
                    }
                ]
            }

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured["headers"] = kwargs.get("headers")
        captured["json"] = kwargs.get("json")
        captured["timeout"] = kwargs.get("timeout")
        return FakeResponse()

    monkeypatch.setattr(httpx, "post", fake_post)

    drivers = [
        {"feature": "amt", "value": 1250.0, "impact": 4.029},
        {"feature": "hour", "value": 2, "impact": 0.682},
    ]
    scores = {"M": 92.5, "B": 61.0, "S": 12.0, "G": 0.0}
    summary = explain_mod.generate_llm_summary(drivers, scores)

    assert "high transaction amount" in summary
    assert captured["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer test-groq-key"
    assert captured["timeout"] == 5.0
    assert "model" in captured["json"]
    user_msg = captured["json"]["messages"][-1]["content"]
    assert "amt" in user_msg
    assert "M=92.5" in user_msg


def test_generate_llm_summary_falls_back_on_groq_error(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    def fake_post(*args, **kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(httpx, "post", fake_post)

    drivers = [{"feature": "amt", "value": 1250.0, "impact": 4.029}]
    scores = {"M": 90.0, "B": 50.0, "S": 10.0, "G": 0.0}
    summary = explain_mod.generate_llm_summary(drivers, scores)

    assert "This transaction was scored mainly because of: amt." in summary


def test_generate_llm_summary_supports_gemini_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "Elevated amount drove the high fraud risk score."}
                            ]
                        }
                    }
                ]
            }

    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: FakeResponse())

    summary = explain_mod.generate_llm_summary(
        [{"feature": "amt", "value": 1250.0, "impact": 4.0}],
        {"M": 88.0, "B": 55.0, "S": 5.0, "G": 0.0},
    )
    assert summary == "Elevated amount drove the high fraud risk score."
