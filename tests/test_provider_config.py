from __future__ import annotations

import pytest
from pydantic import ValidationError

from bloom.models import LlmTarget
from bloom.providers.config import (
    GeminiProviderConfig,
    NativeJsonMode,
    OllamaProviderConfig,
    OpenAICompatibleProviderConfig,
    PromptOnlyJsonMode,
    provider_config_for_target,
    provider_supports_native_json_mode,
    provider_uses_repair_prompt,
    validate_json_mode,
    validate_provider_config,
)


def test_validate_json_mode_accepts_both_supported_variants() -> None:
    prompt_only = validate_json_mode({"kind": "prompt_only_repair"})
    native = validate_json_mode({"kind": "native_json_mode"})

    assert prompt_only == PromptOnlyJsonMode(
        kind="prompt_only_repair",
        supports_native_json_mode=False,
        uses_repair_prompt=True,
    )
    assert native == NativeJsonMode(
        kind="native_json_mode",
        supports_native_json_mode=True,
        uses_repair_prompt=True,
    )


def test_provider_config_for_target_assigns_provider_specific_json_modes() -> None:
    gemini_config = provider_config_for_target(
        LlmTarget(provider="gemini", model="gemini-2.5-pro"),
        gemini_api_key="gem-key",
        ollama_base_url="http://ollama.internal:11434",
        openai_api_key="openai-key",
        openai_base_url="https://example.invalid/v1",
    )
    ollama_config = provider_config_for_target(
        LlmTarget(provider="ollama", model="qwen3-code:30b"),
        gemini_api_key="gem-key",
        ollama_base_url="http://ollama.internal:11434",
        openai_api_key="openai-key",
        openai_base_url="https://example.invalid/v1",
    )
    openai_config = provider_config_for_target(
        LlmTarget(provider="openai", model="gpt-4.1-mini"),
        gemini_api_key="gem-key",
        ollama_base_url="http://ollama.internal:11434",
        openai_api_key="openai-key",
        openai_base_url="https://example.invalid/v1",
    )

    assert gemini_config == GeminiProviderConfig(
        provider="gemini",
        model="gemini-2.5-pro",
        api_key="gem-key",
        json_mode=PromptOnlyJsonMode(),
    )
    assert ollama_config == OllamaProviderConfig(
        provider="ollama",
        model="qwen3-code:30b",
        base_url="http://ollama.internal:11434",
        json_mode=NativeJsonMode(),
    )
    assert openai_config == OpenAICompatibleProviderConfig(
        provider="openai_compatible",
        model="gpt-4.1-mini",
        api_key="openai-key",
        base_url="https://example.invalid/v1",
        json_mode=PromptOnlyJsonMode(),
    )


def test_provider_capability_helpers_reflect_json_mode_behavior() -> None:
    gemini_config = GeminiProviderConfig(
        provider="gemini",
        model="gemini-2.5-pro",
        api_key="gem-key",
    )
    ollama_config = OllamaProviderConfig(
        provider="ollama",
        model="qwen3-code:30b",
        base_url="http://ollama.internal:11434",
    )

    assert provider_supports_native_json_mode(gemini_config) is False
    assert provider_supports_native_json_mode(ollama_config) is True
    assert provider_uses_repair_prompt(gemini_config) is True
    assert provider_uses_repair_prompt(ollama_config) is True


def test_validate_provider_config_rejects_mismatched_json_mode_for_variant() -> None:
    with pytest.raises(ValidationError) as exc_info:
        validate_provider_config(
            {
                "provider": "ollama",
                "model": "qwen3-code:30b",
                "base_url": "http://ollama.internal:11434",
                "json_mode": {"kind": "prompt_only_repair"},
            }
        )

    assert "ollama.json_mode.kind" in str(exc_info.value)
