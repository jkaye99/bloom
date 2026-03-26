from __future__ import annotations

from collections.abc import Callable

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


def _load_provider_class(module_path: str, class_name: str, error_message: str):
    try:
        module = __import__(f"{__package__}{module_path}", fromlist=[class_name])
    except ModuleNotFoundError as exc:
        raise ProviderConfigError(error_message) from exc
    return getattr(module, class_name)


def _create_gemini_provider(config: GeminiProviderConfig) -> ReviewerProvider:
    provider_class = _load_provider_class(
        ".gemini",
        "GeminiProvider",
        "Gemini support requires the Google GenAI package to be installed.",
    )
    try:
        return provider_class(
            model=config.model,
            api_key=config.api_key,
            json_mode=config.json_mode,
        )
    except ModuleNotFoundError as exc:
        raise ProviderConfigError(
            "Gemini support requires the Google GenAI package to be installed."
        ) from exc


def _create_ollama_provider(config: OllamaProviderConfig) -> ReviewerProvider:
    provider_class = _load_provider_class(
        ".ollama",
        "OllamaProvider",
        "Ollama support requires the ollama package to be installed.",
    )
    try:
        return provider_class(
            model=config.model,
            base_url=config.base_url,
            json_mode=config.json_mode,
        )
    except ModuleNotFoundError as exc:
        raise ProviderConfigError(
            "Ollama support requires the ollama package to be installed."
        ) from exc


def _create_openai_compatible_provider(
    config: OpenAICompatibleProviderConfig,
) -> ReviewerProvider:
    provider_class = _load_provider_class(
        ".openai_compatible",
        "OpenAICompatibleProvider",
        "OpenAI-compatible support requires the openai package to be installed.",
    )
    try:
        return provider_class(
            model=config.model,
            api_key=config.api_key,
            base_url=config.base_url,
            json_mode=config.json_mode,
        )
    except ModuleNotFoundError as exc:
        raise ProviderConfigError(
            "OpenAI-compatible support requires the openai package to be installed."
        ) from exc


_PROVIDER_BUILDERS: tuple[
    tuple[type[ProviderConfig], Callable[[ProviderConfig], ReviewerProvider]],
    ...,
] = (
    (GeminiProviderConfig, _create_gemini_provider),
    (OllamaProviderConfig, _create_ollama_provider),
    (OpenAICompatibleProviderConfig, _create_openai_compatible_provider),
)


def create_provider_from_config(config: ProviderConfig) -> ReviewerProvider:
    for config_type, builder in _PROVIDER_BUILDERS:
        if isinstance(config, config_type):
            return builder(config)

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
