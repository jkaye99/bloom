from __future__ import annotations

from bloom.models import LlmTarget

from .base import ReviewerProvider
from .errors import ProviderConfigError


def create_provider(
    *,
    provider: str,
    model: str,
) -> ReviewerProvider:
    normalized = provider.strip().lower()

    if normalized == "gemini":
        try:
            from .gemini import GeminiProvider
        except ModuleNotFoundError as exc:
            raise ProviderConfigError(
                "Gemini support requires the Google GenAI package to be installed."
            ) from exc
        return GeminiProvider(model=model)

    if normalized == "ollama":
        try:
            from .ollama import OllamaProvider
        except ModuleNotFoundError as exc:
            raise ProviderConfigError(
                "Ollama support requires the ollama package to be installed."
            ) from exc
        return OllamaProvider(model=model)

    if normalized in {"openai_compatible", "openai-compatible", "openai"}:
        try:
            from .openai_compatible import OpenAICompatibleProvider
        except ModuleNotFoundError as exc:
            raise ProviderConfigError(
                "OpenAI-compatible support requires the openai package to be installed."
            ) from exc
        return OpenAICompatibleProvider(model=model)

    raise ProviderConfigError(
        "Unsupported provider: "
        f"{provider}. Supported providers: gemini, ollama, openai_compatible"
    )


def create_provider_for_target(target: LlmTarget) -> ReviewerProvider:
    return create_provider(
        provider=target.provider,
        model=target.model,
    )
