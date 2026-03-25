from __future__ import annotations

from typing import TYPE_CHECKING

from .base import ReviewerProvider
from .errors import (
    ProviderConfigError,
    ProviderError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
)

if TYPE_CHECKING:
    from .factory import create_provider
    from .gemini import GeminiProvider
    from .ollama import OllamaProvider
    from .openai_compatible import OpenAICompatibleProvider

__all__ = [
    "ReviewerProvider",
    "GeminiProvider",
    "OllamaProvider",
    "OpenAICompatibleProvider",
    "create_provider",
    "ProviderError",
    "ProviderConfigError",
    "ProviderRequestError",
    "ProviderResponseError",
    "ProviderRateLimitError",
]


def __getattr__(name: str):
    if name == "create_provider":
        from .factory import create_provider
        return create_provider
    if name == "GeminiProvider":
        from .gemini import GeminiProvider
        return GeminiProvider
    if name == "OllamaProvider":
        from .ollama import OllamaProvider
        return OllamaProvider
    if name == "OpenAICompatibleProvider":
        from .openai_compatible import OpenAICompatibleProvider
        return OpenAICompatibleProvider
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
