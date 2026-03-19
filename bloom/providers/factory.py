from __future__ import annotations

from .base import ReviewerProvider
from .errors import ProviderConfigError
from .gemini import GeminiProvider
from .ollama import OllamaProvider
from .openai_compatible import OpenAICompatibleProvider


def create_provider(
    *,
    provider: str,
    model: str,
) -> ReviewerProvider:
    normalized = provider.strip().lower()

    if normalized == "gemini":
        return GeminiProvider(model=model)

    if normalized == "ollama":
        return OllamaProvider(model=model)

    if normalized in {"openai_compatible", "openai-compatible", "openai"}:
        return OpenAICompatibleProvider(model=model)

    raise ProviderConfigError(
        "Unsupported provider: "
        f"{provider}. Supported providers: gemini, ollama, openai_compatible"
    )
