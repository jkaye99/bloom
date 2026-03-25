from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from bloom.models import LlmTarget
from bloom.settings import BloomSettings, load_settings

from .base import ReviewerProvider
from .config import (
    GeminiProviderConfig,
    OllamaProviderConfig,
    OpenAICompatibleProviderConfig,
    ProviderConfig,
)
from .errors import ProviderConfigError


_PROVIDER_SPECS: tuple[
    tuple[type[ProviderConfig], str, str, str, tuple[str, ...]],
    ...,
] = (
    (
        GeminiProviderConfig,
        ".gemini",
        "GeminiProvider",
        "Gemini support requires the Google GenAI package to be installed.",
        ("model", "api_key", "json_mode"),
    ),
    (
        OllamaProviderConfig,
        ".ollama",
        "OllamaProvider",
        "Ollama support requires the ollama package to be installed.",
        ("model", "base_url", "json_mode"),
    ),
    (
        OpenAICompatibleProviderConfig,
        ".openai_compatible",
        "OpenAICompatibleProvider",
        "OpenAI-compatible support requires the openai package to be installed.",
        ("model", "api_key", "base_url", "json_mode"),
    ),
)


def _load_provider_class(module_path: str, class_name: str, error_message: str):
    try:
        module = __import__(f"{__package__}{module_path}", fromlist=[class_name])
    except ModuleNotFoundError as exc:
        raise ProviderConfigError(error_message) from exc
    return getattr(module, class_name)


def _provider_kwargs(config: ProviderConfig, names: tuple[str, ...]) -> dict[str, Any]:
    return {name: getattr(config, name) for name in names}


def create_provider_from_config(config: ProviderConfig) -> ReviewerProvider:
    for config_type, module_path, class_name, error_message, arg_names in _PROVIDER_SPECS:
        if isinstance(config, config_type):
            provider_class = _load_provider_class(module_path, class_name, error_message)
            return provider_class(**_provider_kwargs(config, arg_names))

    raise ProviderConfigError(f"Unsupported provider config: {config}")


def create_provider(
    *,
    provider: str,
    model: str,
    settings: BloomSettings | None = None,
) -> ReviewerProvider:
    resolved_settings = settings or load_settings()
    try:
        target = LlmTarget(provider=provider, model=model)
    except ValidationError as exc:
        raise ProviderConfigError(
            "Unsupported provider: "
            f"{provider}. Supported providers: gemini, ollama, openai_compatible"
        ) from exc

    config = resolved_settings.provider_config_for(target)
    return create_provider_from_config(config)


def create_provider_for_target(
    target: LlmTarget,
    *,
    settings: BloomSettings | None = None,
) -> ReviewerProvider:
    resolved_settings = settings or load_settings()
    config = resolved_settings.provider_config_for(target)
    return create_provider_from_config(config)
