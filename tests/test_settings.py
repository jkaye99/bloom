from __future__ import annotations

from bloom.models import LlmTarget, ReviewLlmTargets
from bloom.providers.config import (
    GeminiProviderConfig,
    NativeJsonMode,
    OllamaProviderConfig,
    OpenAICompatibleProviderConfig,
    PromptOnlyJsonMode,
)
from bloom.settings import BloomSettings, load_settings


def test_bloom_settings_parses_llm_targets_from_init_strings() -> None:
    settings = BloomSettings(
        default_llm="gemini:gemini-2.5-flash",
        scout_llm="gemini:gemini-2.5-flash-lite",
        scholar_llm="openai_compatible:gpt-4.1-mini",
        scribe_llm="ollama:qwen3-code:30b",
    )

    assert settings.default_llm == LlmTarget(provider="gemini", model="gemini-2.5-flash")
    assert settings.scout_llm == LlmTarget(provider="gemini", model="gemini-2.5-flash-lite")
    assert settings.scholar_llm == LlmTarget(provider="openai_compatible", model="gpt-4.1-mini")
    assert settings.scribe_llm == LlmTarget(provider="ollama", model="qwen3-code:30b")


def test_bloom_settings_builds_review_llm_targets_with_fallbacks() -> None:
    settings = BloomSettings(
        default_llm="gemini:gemini-2.5-flash",
        scholar_llm="gemini:gemini-2.5-pro",
    )

    assert settings.review_llm_targets() == ReviewLlmTargets(
        scout=LlmTarget(provider="gemini", model="gemini-2.5-flash"),
        scholar=LlmTarget(provider="gemini", model="gemini-2.5-pro"),
        scribe=LlmTarget(provider="gemini", model="gemini-2.5-flash"),
    )


def test_bloom_settings_reads_provider_specific_env(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key")
    monkeypatch.setenv("BLOOM_OLLAMA_BASE_URL", "http://ollama.internal:11434")
    monkeypatch.setenv("BLOOM_OPENAI_API_KEY", "openai-key")
    monkeypatch.setenv("BLOOM_OPENAI_BASE_URL", "https://example.invalid/v1")

    settings = BloomSettings()

    assert settings.gemini.api_key == "gem-key"
    assert settings.ollama.base_url == "http://ollama.internal:11434"
    assert settings.openai_compatible.api_key == "openai-key"
    assert settings.openai_compatible.base_url == "https://example.invalid/v1"


def test_bloom_settings_reads_top_level_env(monkeypatch) -> None:
    monkeypatch.setenv("BLOOM_DEFAULT_LLM", "gemini:gemini-2.5-flash")
    monkeypatch.setenv("BLOOM_INCLUDE_LOCKFILES", "true")
    monkeypatch.setenv("BLOOM_JSON_OUT", "custom-review.json")
    monkeypatch.setenv("BLOOM_TRACE_OUT", "review-trace.json")
    monkeypatch.setenv("BLOOM_SOURCE_ROOT_CANDIDATES", '["services"]')
    monkeypatch.setenv("BLOOM_TEST_ROOT_CANDIDATES", '["spec"]')

    settings = BloomSettings()

    assert settings.default_llm == LlmTarget(provider="gemini", model="gemini-2.5-flash")
    assert settings.include_lockfiles is True
    assert settings.json_out == "custom-review.json"
    assert settings.trace_out == "review-trace.json"
    assert settings.source_root_candidates == ["services"]
    assert settings.test_root_candidates == ["spec"]


def test_bloom_settings_builds_variant_provider_configs() -> None:
    settings = BloomSettings(
        gemini={"api_key": "gem-key"},
        ollama={"base_url": "http://ollama.internal:11434"},
        openai_compatible={
            "api_key": "openai-key",
            "base_url": "https://example.invalid/v1",
        },
    )

    assert settings.provider_config_for(
        LlmTarget(provider="gemini", model="gemini-2.5-pro")
    ) == GeminiProviderConfig(
        provider="gemini",
        model="gemini-2.5-pro",
        api_key="gem-key",
        json_mode=PromptOnlyJsonMode(),
    )
    assert settings.provider_config_for(
        LlmTarget(provider="ollama", model="qwen3-code:30b")
    ) == OllamaProviderConfig(
        provider="ollama",
        model="qwen3-code:30b",
        base_url="http://ollama.internal:11434",
        json_mode=NativeJsonMode(),
    )
    assert settings.provider_config_for(
        LlmTarget(provider="openai", model="gpt-4.1-mini")
    ) == OpenAICompatibleProviderConfig(
        provider="openai_compatible",
        model="gpt-4.1-mini",
        api_key="openai-key",
        base_url="https://example.invalid/v1",
        json_mode=PromptOnlyJsonMode(),
    )


def test_load_settings_reads_environment_fresh_each_time(monkeypatch) -> None:
    monkeypatch.setenv("BLOOM_JSON_OUT", "first.json")
    first = load_settings()

    monkeypatch.setenv("BLOOM_JSON_OUT", "second.json")
    second = load_settings()

    assert first.json_out == "first.json"
    assert second.json_out == "second.json"
    assert first != second


def test_bloom_settings_builds_review_policy_with_settings_overlays() -> None:
    settings = BloomSettings(
        settings_rules=[
            {"match_type": "glob", "pattern": "services/**", "role": "domain_logic"},
        ],
        analysis_exclude_roots=["tmp", "coverage"],
        analysis_exclude_globs=["**/*.snap"],
        source_root_candidates=["services"],
        test_root_candidates=["spec"],
    )

    policy = settings.to_review_policy()

    assert [rule.role for rule in policy.settings_rules] == ["domain_logic"]
    assert "coverage" in policy.analysis_exclude_roots
    assert policy.analysis_exclude_roots[-1] == "tmp"
    assert policy.analysis_exclude_globs == ["**/*.snap"]
    assert policy.source_root_candidates[:3] == ["src", "app", "lib"]
    assert policy.source_root_candidates[-1] == "services"
    assert policy.test_root_candidates == ["tests", "test", "spec"]
    assert policy.builtin_rules


def test_bloom_settings_exposes_settings_policy_layer_without_builtins() -> None:
    settings = BloomSettings(
        settings_rules=[
            {"match_type": "glob", "pattern": "services/**", "role": "domain_logic"},
        ],
        analysis_exclude_roots=["tmp"],
        source_root_candidates=["services"],
    )

    policy = settings.settings_policy_layer()

    assert [rule.role for rule in policy.settings_rules] == ["domain_logic"]
    assert policy.analysis_exclude_roots == ["tmp"]
    assert policy.source_root_candidates == ["services"]
    assert policy.builtin_rules == []
