from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def isolate_environment(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("BLOOM_DEFAULT_LLM", raising=False)
    monkeypatch.delenv("BLOOM_SCOUT_LLM", raising=False)
    monkeypatch.delenv("BLOOM_SCHOLAR_LLM", raising=False)
    monkeypatch.delenv("BLOOM_SCRIBE_LLM", raising=False)
    monkeypatch.delenv("BLOOM_INCLUDE_LOCKFILES", raising=False)
    monkeypatch.delenv("BLOOM_REPO_AWARE_ANALYSIS_CONFIG", raising=False)
    monkeypatch.delenv("BLOOM_JSON_OUT", raising=False)
    monkeypatch.delenv("BLOOM_MD_OUT", raising=False)
    monkeypatch.delenv("BLOOM_PACKET_OUT", raising=False)
    monkeypatch.delenv("BLOOM_DEBUG_LLM_OUT", raising=False)
    monkeypatch.delenv("BLOOM_PACKET_PROFILE", raising=False)
    monkeypatch.delenv("BLOOM_GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("BLOOM_OLLAMA_BASE_URL", raising=False)
    monkeypatch.delenv("BLOOM_OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("BLOOM_OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    yield
