from __future__ import annotations

import pytest

from bloom.providers.errors import ProviderConfigError
from bloom.providers.factory import create_provider
from bloom.providers.gemini import GeminiProvider
from bloom.providers.ollama import OllamaProvider


def test_create_provider_returns_gemini_provider() -> None:
    provider = create_provider(provider="gemini", model="gemini-3.1-pro-preview")
    assert isinstance(provider, GeminiProvider)
    assert provider.provider_name == "gemini"
    assert provider.model_name == "gemini-3.1-pro-preview"


def test_create_provider_returns_ollama_provider() -> None:
    provider = create_provider(provider="ollama", model="llama3.1")
    assert isinstance(provider, OllamaProvider)
    assert provider.provider_name == "ollama"
    assert provider.model_name == "llama3.1"


def test_create_provider_normalizes_provider_name() -> None:
    provider = create_provider(provider="  GeMiNi  ", model="gemini-3.1-flash-lite-preview")
    assert isinstance(provider, GeminiProvider)
    assert provider.provider_name == "gemini"
    assert provider.model_name == "gemini-3.1-flash-lite-preview"


def test_create_provider_raises_for_unknown_provider() -> None:
    with pytest.raises(ProviderConfigError) as exc_info:
        create_provider(provider="gemnii", model="whatever")

    message = str(exc_info.value)
    assert "Unsupported provider" in message
    assert "gemnii" in message
