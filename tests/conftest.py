"""
Shared test setup.

Tests must never call a real LLM: .env may contain a real API key, and
ml/explain.py loads it on import. Every test starts with no key, so the
summary is the template sentence. Tests that need a key set one themselves
and mock the HTTP call.
"""

import pytest


@pytest.fixture(autouse=True)
def no_llm_api_keys(monkeypatch):
    for name in ("GROQ_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
