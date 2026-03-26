from __future__ import annotations

import builtins
import sys
import types
from types import SimpleNamespace

import pytest

from bloom.models import LlmTarget
from bloom.providers.config import (
    GeminiProviderConfig,
    NativeJsonMode,
    OpenAICompatibleProviderConfig,
    PromptOnlyJsonMode,
    validate_provider_config,
)
from bloom.providers.errors import ProviderConfigError
from bloom.providers.factory import (
    create_provider,
    create_provider_for_target,
    create_provider_from_config,
)


def make_settings() -> SimpleNamespace:
    return SimpleNamespace(
        gemini=SimpleNamespace(api_key="gem-key"),
        ollama=SimpleNamespace(base_url="http://ollama.internal:11434"),
        openai_compatible=SimpleNamespace(
            api_key="openai-key",
            base_url="https://example.invalid/v1",
        ),
        provider_config_for=lambda target: validate_provider_config(
            {
                "provider": target.provider,
                "model": target.model,
                **(
                    {"api_key": "gem-key"}
                    if target.provider == "gemini"
                    else {"base_url": "http://ollama.internal:11434"}
                    if target.provider == "ollama"
                    else {
                        "api_key": "openai-key",
                        "base_url": "https://example.invalid/v1",
                    }
                ),
            }
        ),
    )


def test_create_provider_returns_gemini_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_module = types.ModuleType("bloom.providers.gemini")

    class FakeGeminiProvider:
        def __init__(self, *, model: str, api_key: str | None = None, json_mode=None) -> None:
            self.provider_name = "gemini"
            self.model_name = model
            self.api_key = api_key
            self.json_mode = json_mode

    fake_module.GeminiProvider = FakeGeminiProvider
    monkeypatch.setitem(sys.modules, "bloom.providers.gemini", fake_module)

    provider = create_provider(
        provider="gemini",
        model="gemini-3.1-pro-preview",
        settings=make_settings(),
    )

    assert isinstance(provider, FakeGeminiProvider)
    assert provider.provider_name == "gemini"
    assert provider.model_name == "gemini-3.1-pro-preview"
    assert provider.api_key == "gem-key"
    assert provider.json_mode == PromptOnlyJsonMode()


def test_create_provider_returns_ollama_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_module = types.ModuleType("bloom.providers.ollama")

    class FakeOllamaProvider:
        def __init__(self, *, model: str, base_url: str | None = None, json_mode=None) -> None:
            self.provider_name = "ollama"
            self.model_name = model
            self.base_url = base_url
            self.json_mode = json_mode

    fake_module.OllamaProvider = FakeOllamaProvider
    monkeypatch.setitem(sys.modules, "bloom.providers.ollama", fake_module)

    provider = create_provider(
        provider="ollama",
        model="llama3.1",
        settings=make_settings(),
    )

    assert isinstance(provider, FakeOllamaProvider)
    assert provider.provider_name == "ollama"
    assert provider.model_name == "llama3.1"
    assert provider.base_url == "http://ollama.internal:11434"
    assert provider.json_mode == NativeJsonMode()


def test_create_provider_normalizes_provider_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_module = types.ModuleType("bloom.providers.gemini")

    class FakeGeminiProvider:
        def __init__(self, *, model: str, api_key: str | None = None, json_mode=None) -> None:
            self.provider_name = "gemini"
            self.model_name = model
            self.api_key = api_key
            self.json_mode = json_mode

    fake_module.GeminiProvider = FakeGeminiProvider
    monkeypatch.setitem(sys.modules, "bloom.providers.gemini", fake_module)

    provider = create_provider(
        provider="  GeMiNi  ",
        model="gemini-3.1-flash-lite-preview",
        settings=make_settings(),
    )

    assert isinstance(provider, FakeGeminiProvider)
    assert provider.provider_name == "gemini"
    assert provider.model_name == "gemini-3.1-flash-lite-preview"
    assert provider.api_key == "gem-key"
    assert provider.json_mode == PromptOnlyJsonMode()


def test_create_provider_accepts_openai_alias(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_module = types.ModuleType("bloom.providers.openai_compatible")

    class FakeOpenAICompatibleProvider:
        def __init__(
            self,
            *,
            model: str,
            api_key: str | None = None,
            base_url: str | None = None,
            json_mode=None,
        ) -> None:
            self.provider_name = "openai_compatible"
            self.model_name = model
            self.api_key = api_key
            self.base_url = base_url
            self.json_mode = json_mode

    fake_module.OpenAICompatibleProvider = FakeOpenAICompatibleProvider
    monkeypatch.setitem(sys.modules, "bloom.providers.openai_compatible", fake_module)

    provider = create_provider(
        provider="openai",
        model="gpt-4.1",
        settings=make_settings(),
    )

    assert isinstance(provider, FakeOpenAICompatibleProvider)
    assert provider.provider_name == "openai_compatible"
    assert provider.model_name == "gpt-4.1"
    assert provider.api_key == "openai-key"
    assert provider.base_url == "https://example.invalid/v1"
    assert provider.json_mode == PromptOnlyJsonMode()


def test_create_provider_accepts_openai_compatible_alias(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_module = types.ModuleType("bloom.providers.openai_compatible")

    class FakeOpenAICompatibleProvider:
        def __init__(
            self,
            *,
            model: str,
            api_key: str | None = None,
            base_url: str | None = None,
            json_mode=None,
        ) -> None:
            self.provider_name = "openai_compatible"
            self.model_name = model
            self.api_key = api_key
            self.base_url = base_url
            self.json_mode = json_mode

    fake_module.OpenAICompatibleProvider = FakeOpenAICompatibleProvider
    monkeypatch.setitem(sys.modules, "bloom.providers.openai_compatible", fake_module)

    provider = create_provider(
        provider="openai_compatible",
        model="gpt-4.1-mini",
        settings=make_settings(),
    )

    assert isinstance(provider, FakeOpenAICompatibleProvider)
    assert provider.provider_name == "openai_compatible"
    assert provider.model_name == "gpt-4.1-mini"
    assert provider.api_key == "openai-key"
    assert provider.base_url == "https://example.invalid/v1"
    assert provider.json_mode == PromptOnlyJsonMode()


def test_create_provider_for_target_forwards_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bloom.providers.factory as factory_module

    captured: dict[str, object] = {}
    settings = make_settings()

    def fake_create_provider_from_config(config):
        captured["config"] = config
        return object()

    monkeypatch.setattr(factory_module, "create_provider_from_config", fake_create_provider_from_config)

    target = LlmTarget(provider="gemini", model="gemini-3.1-flash-lite-preview")
    provider = create_provider_for_target(target, settings=settings)

    assert provider is not None
    assert captured == {
        "config": GeminiProviderConfig(
            provider="gemini",
            model="gemini-3.1-flash-lite-preview",
            api_key="gem-key",
            json_mode=PromptOnlyJsonMode(),
        )
    }


def test_create_provider_from_config_dispatches_openai_compatible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_module = types.ModuleType("bloom.providers.openai_compatible")

    class FakeOpenAICompatibleProvider:
        def __init__(
            self,
            *,
            model: str,
            api_key: str | None = None,
            base_url: str | None = None,
            json_mode=None,
        ) -> None:
            self.provider_name = "openai_compatible"
            self.model_name = model
            self.api_key = api_key
            self.base_url = base_url
            self.json_mode = json_mode

    fake_module.OpenAICompatibleProvider = FakeOpenAICompatibleProvider
    monkeypatch.setitem(sys.modules, "bloom.providers.openai_compatible", fake_module)

    provider = create_provider_from_config(
        OpenAICompatibleProviderConfig(
            provider="openai_compatible",
            model="gpt-4.1-mini",
            api_key="openai-key",
            base_url="https://example.invalid/v1",
            json_mode=NativeJsonMode(),
        )
    )

    assert isinstance(provider, FakeOpenAICompatibleProvider)
    assert provider.model_name == "gpt-4.1-mini"
    assert provider.api_key == "openai-key"
    assert provider.base_url == "https://example.invalid/v1"
    assert provider.json_mode == NativeJsonMode()


def test_create_provider_raises_for_unknown_provider() -> None:
    with pytest.raises(ProviderConfigError) as exc_info:
        create_provider(provider="gemnii", model="whatever", settings=make_settings())

    message = str(exc_info.value)
    assert "Unsupported provider" in message
    assert "gemnii" in message


def test_validate_provider_config_normalizes_union_shape() -> None:
    config = validate_provider_config(
        {
            "provider": "gemini",
            "model": "gemini-2.5-pro",
            "api_key": "gem-key",
        }
    )

    assert config == GeminiProviderConfig(
        provider="gemini",
        model="gemini-2.5-pro",
        api_key="gem-key",
        json_mode=PromptOnlyJsonMode(),
    )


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
        create_provider(
            provider="gemini",
            model="gemini-3.1-pro-preview",
            settings=make_settings(),
        )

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
        create_provider(provider="ollama", model="llama3.1", settings=make_settings())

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
        create_provider(provider="openai", model="gpt-4.1", settings=make_settings())

    assert "OpenAI-compatible support requires" in str(exc_info.value)

