from __future__ import annotations

import sys
from types import ModuleType

import pytest


if "lorekeeper" not in sys.modules:
    stub = ModuleType("lorekeeper")

    def _unconfigured(*args, **kwargs):
        raise RuntimeError("Test lorekeeper stub invoked without monkeypatching.")

    stub.PyAnalysisConfig = None
    stub.list_project_file_paths = _unconfigured
    stub.list_project_file_paths_with_config = _unconfigured
    stub.build_dependency_graph = _unconfigured
    stub.build_dependency_graph_with_config = _unconfigured
    stub.skeletonize = _unconfigured
    stub.gather_files = _unconfigured
    sys.modules["lorekeeper"] = stub


@pytest.fixture(autouse=True)
def isolate_environment(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("BLOOM_DEFAULT_LLM", raising=False)
    monkeypatch.delenv("BLOOM_SCOUT_LLM", raising=False)
    monkeypatch.delenv("BLOOM_SCHOLAR_LLM", raising=False)
    monkeypatch.delenv("BLOOM_SCRIBE_LLM", raising=False)
    monkeypatch.delenv("BLOOM_INCLUDE_LOCKFILES", raising=False)
    monkeypatch.delenv("BLOOM_JSON_OUT", raising=False)
    monkeypatch.delenv("BLOOM_MD_OUT", raising=False)
    monkeypatch.delenv("BLOOM_PACKET_OUT", raising=False)
    monkeypatch.delenv("BLOOM_DEBUG_LLM_OUT", raising=False)
    monkeypatch.delenv("BLOOM_PACKET_PROFILE", raising=False)
    monkeypatch.delenv("BLOOM_SETTINGS_RULES", raising=False)
    monkeypatch.delenv("BLOOM_ANALYSIS_EXCLUDE_ROOTS", raising=False)
    monkeypatch.delenv("BLOOM_ANALYSIS_EXCLUDE_GLOBS", raising=False)
    monkeypatch.delenv("BLOOM_SOURCE_ROOT_CANDIDATES", raising=False)
    monkeypatch.delenv("BLOOM_TEST_ROOT_CANDIDATES", raising=False)
    monkeypatch.delenv("BLOOM_GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("BLOOM_OLLAMA_BASE_URL", raising=False)
    monkeypatch.delenv("BLOOM_OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("BLOOM_OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    yield
