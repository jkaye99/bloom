from __future__ import annotations


class ProviderError(RuntimeError):
    """Base error for provider failures."""


class ProviderConfigError(ProviderError):
    """Configuration problem such as invalid setup or unsupported provider."""


class ProviderRequestError(ProviderError):
    """The request sent to the provider was invalid or rejected."""


class ProviderResponseError(ProviderError):
    """The provider returned an unusable or empty response."""


class ProviderRateLimitError(ProviderError):
    """The provider rejected the request due to rate limiting."""
