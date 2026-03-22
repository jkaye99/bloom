from __future__ import annotations

import builtins
import sys
import types

import pytest

from bloom.providers.errors import ProviderConfigError
from bloom.providers.factory import create_provider


def test_create_provider_returns_gemini_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_module = types.ModuleType("bloom.providers.gemini")

    class FakeGeminiProvider:
        def __init__(self, *, model: str) -> None:
            self.provider_name = "gemini"
            self.model_name = model

    fake_module.GeminiProvider = FakeGeminiProvider
    monkeypatch.setitem(sys.modules, "bloom.providers.gemini", fake_module)

    provider = create_provider(provider="gemini", model="gemini-3.1-pro-preview")

    assert isinstance(provider, FakeGeminiProvider)
    assert provider.provider_name == "gemini"
    assert provider.model_name == "gemini-3.1-pro-preview"


def test_create_provider_returns_ollama_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_module = types.ModuleType("bloom.providers.ollama")

    class FakeOllamaProvider:
        def __init__(self, *, model: str) -> None:
            self.provider_name = "ollama"
            self.model_name = model

    fake_module.OllamaProvider = FakeOllamaProvider
    monkeypatch.setitem(sys.modules, "bloom.providers.ollama", fake_module)

    provider = create_provider(provider="ollama", model="llama3.1")

    assert isinstance(provider, FakeOllamaProvider)
    assert provider.provider_name == "ollama"
    assert provider.model_name == "llama3.1"


def test_create_provider_normalizes_provider_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_module = types.ModuleType("bloom.providers.gemini")

    class FakeGeminiProvider:
        def __init__(self, *, model: str) -> None:
            self.provider_name = "gemini"
            self.model_name = model

    fake_module.GeminiProvider = FakeGeminiProvider
    monkeypatch.setitem(sys.modules, "bloom.providers.gemini", fake_module)

    provider = create_provider(
        provider="  GeMiNi  ",
        model="gemini-3.1-flash-lite-preview",
    )

    assert isinstance(provider, FakeGeminiProvider)
    assert provider.provider_name == "gemini"
    assert provider.model_name == "gemini-3.1-flash-lite-preview"


def test_create_provider_accepts_openai_alias(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_module = types.ModuleType("bloom.providers.openai_compatible")

    class FakeOpenAICompatibleProvider:
        def __init__(self, *, model: str) -> None:
            self.provider_name = "openai_compatible"
            self.model_name = model

    fake_module.OpenAICompatibleProvider = FakeOpenAICompatibleProvider
    monkeypatch.setitem(sys.modules, "bloom.providers.openai_compatible", fake_module)

    provider = create_provider(provider="openai", model="gpt-4.1")

    assert isinstance(provider, FakeOpenAICompatibleProvider)
    assert provider.provider_name == "openai_compatible"
    assert provider.model_name == "gpt-4.1"


def test_create_provider_accepts_openai_compatible_alias(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_module = types.ModuleType("bloom.providers.openai_compatible")

    class FakeOpenAICompatibleProvider:
        def __init__(self, *, model: str) -> None:
            self.provider_name = "openai_compatible"
            self.model_name = model

    fake_module.OpenAICompatibleProvider = FakeOpenAICompatibleProvider
    monkeypatch.setitem(sys.modules, "bloom.providers.openai_compatible", fake_module)

    provider = create_provider(provider="openai_compatible", model="gpt-4.1-mini")

    assert isinstance(provider, FakeOpenAICompatibleProvider)
    assert provider.provider_name == "openai_compatible"
    assert provider.model_name == "gpt-4.1-mini"


def test_create_provider_raises_for_unknown_provider() -> None:
    with pytest.raises(ProviderConfigError) as exc_info:
        create_provider(provider="gemnii", model="whatever")

    message = str(exc_info.value)
    assert "Unsupported provider" in message
    assert "gemnii" in message


def test_create_provider_raises_config_error_when_gemini_sdk_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delitem(sys.modules, "bloom.providers.gemini", raising=False)

    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "google" or name.startswith("google."):
            raise ModuleNotFoundError("No module named 'google'")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    with pytest.raises(ProviderConfigError) as exc_info:
        create_provider(provider="gemini", model="gemini-3.1-pro-preview")

    assert "Gemini support requires" in str(exc_info.value)


def test_create_provider_raises_config_error_when_ollama_sdk_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delitem(sys.modules, "bloom.providers.ollama", raising=False)

    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "ollama" or name.startswith("ollama."):
            raise ModuleNotFoundError("No module named 'ollama'")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    with pytest.raises(ProviderConfigError) as exc_info:
        create_provider(provider="ollama", model="llama3.1")

    assert "Ollama support requires" in str(exc_info.value)


def test_create_provider_raises_config_error_when_openai_sdk_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delitem(sys.modules, "bloom.providers.openai_compatible", raising=False)

    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "openai" or name.startswith("openai."):
            raise ModuleNotFoundError("No module named 'openai'")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    with pytest.raises(ProviderConfigError) as exc_info:
        create_provider(provider="openai", model="gpt-4.1")

    assert "OpenAI-compatible support requires" in str(exc_info.value)
