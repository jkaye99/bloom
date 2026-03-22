from __future__ import annotations

import builtins

import pytest

from bloom.providers.errors import ProviderConfigError
from bloom.providers.factory import create_provider


def test_create_provider_returns_gemini_provider() -> None:
    provider = create_provider(provider="gemini", model="gemini-3.1-pro-preview")
    assert provider.__class__.__name__ == "GeminiProvider"
    assert provider.provider_name == "gemini"
    assert provider.model_name == "gemini-3.1-pro-preview"


def test_create_provider_returns_ollama_provider() -> None:
    provider = create_provider(provider="ollama", model="llama3.1")
    assert provider.__class__.__name__ == "OllamaProvider"
    assert provider.provider_name == "ollama"
    assert provider.model_name == "llama3.1"


def test_create_provider_normalizes_provider_name() -> None:
    provider = create_provider(
        provider="  GeMiNi  ",
        model="gemini-3.1-flash-lite-preview",
    )
    assert provider.__class__.__name__ == "GeminiProvider"
    assert provider.provider_name == "gemini"
    assert provider.model_name == "gemini-3.1-flash-lite-preview"


def test_create_provider_accepts_openai_alias() -> None:
    provider = create_provider(provider="openai", model="gpt-4.1")
    assert provider.__class__.__name__ == "OpenAICompatibleProvider"
    assert provider.provider_name == "openai_compatible"
    assert provider.model_name == "gpt-4.1"


def test_create_provider_raises_for_unknown_provider() -> None:
    with pytest.raises(ProviderConfigError) as exc_info:
        create_provider(provider="gemnii", model="whatever")

    message = str(exc_info.value)
    assert "Unsupported provider" in message
    assert "gemnii" in message


def test_create_provider_missing_optional_dependency_raises_provider_config_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "bloom.providers.ollama" or (
            name == "ollama"
        ):
            raise ModuleNotFoundError("No module named 'ollama'")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    with pytest.raises(ProviderConfigError) as exc_info:
        create_provider(provider="ollama", model="llama3.1")

    assert "Ollama" in str(exc_info.value)
