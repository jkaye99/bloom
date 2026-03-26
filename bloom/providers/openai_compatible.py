from __future__ import annotations

import os
from types import SimpleNamespace
from typing import Any

try:
    import openai  # type: ignore
    from openai import OpenAI
except ModuleNotFoundError:  # pragma: no cover - exercised in tests via monkeypatch
    class _MissingOpenAIClient:
        def __init__(self, *args, **kwargs) -> None:
            raise ModuleNotFoundError("openai")

    openai = SimpleNamespace(
        RateLimitError=Exception,
        APIConnectionError=Exception,
        APIStatusError=Exception,
    )
    OpenAI = _MissingOpenAIClient

from .base import JsonModeProvider
from ..settings import DEFAULT_OPENAI_COMPATIBLE_BASE_URL
from .config import JsonMode, PromptOnlyJsonMode
from .errors import (
    ProviderConfigError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
)


MAX_REPAIR_RESPONSE_CHARS = 4000


class OpenAICompatibleProvider(JsonModeProvider):
    default_json_mode = PromptOnlyJsonMode()
    json_retry_failure_message = "Failed to parse JSON response after retry."

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        json_mode: JsonMode | None = None,
    ) -> None:
        resolved_api_key = api_key or os.environ.get("BLOOM_OPENAI_API_KEY")
        resolved_base_url = (
            base_url
            or os.environ.get("BLOOM_OPENAI_BASE_URL")
            or DEFAULT_OPENAI_COMPATIBLE_BASE_URL
        )

        self.model = model
        self.base_url = resolved_base_url.rstrip("/")
        self.client = OpenAI(
            api_key=resolved_api_key,
            base_url=self.base_url,
        )
        self.json_mode = self._resolve_json_mode(json_mode)

    @property
    def provider_name(self) -> str:
        return "openai_compatible"

    @property
    def model_name(self) -> str:
        return self.model

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_format: dict[str, str] | None = None,
    ) -> str:
        request_kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if response_format is not None:
            request_kwargs["response_format"] = response_format

        try:
            response = self.client.chat.completions.create(**request_kwargs)
        except openai.RateLimitError as exc:
            raise ProviderRateLimitError(
                str(exc).strip() or "Rate limited by provider."
            ) from exc
        except openai.APIConnectionError as exc:
            raise ProviderConfigError(
                f"Could not connect to {self.base_url}. "
                "Check the base URL, API key, and network access."
            ) from exc
        except openai.APIStatusError as exc:
            raise self._map_status_error(exc) from exc
        except Exception as exc:
            raise ProviderRequestError(f"Provider request failed: {exc}") from exc

        text = self._extract_text(response)
        if not text:
            raise ProviderResponseError("Provider returned an empty response.")

        return text.strip()

    def _generate_text_for_json(
        self,
        system_prompt: str,
        user_prompt: str,
        native_json_mode: bool,
    ) -> str:
        response_format = {"type": "json_object"} if native_json_mode else None
        return self.generate_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_format=response_format,
        )

    def _extract_text(self, response: Any) -> str | None:
        choices = getattr(response, "choices", None)
        if choices:
            first = choices[0]
            message = getattr(first, "message", None)
            if message is not None:
                content = getattr(message, "content", None)
                if isinstance(content, str):
                    return content

        if isinstance(response, dict):
            choices = response.get("choices")
            if isinstance(choices, list) and choices:
                first = choices[0]
                if isinstance(first, dict):
                    message = first.get("message")
                    if isinstance(message, dict):
                        content = message.get("content")
                        if isinstance(content, str):
                            return content

        return None

    def _map_status_error(self, exc: Exception) -> Exception:
        status_code = getattr(exc, "status_code", None)
        message = str(exc).strip()

        if status_code == 401:
            return ProviderConfigError(
                "Authentication failed for the OpenAI-compatible provider."
            )
        if status_code == 404:
            return ProviderConfigError(
                "The OpenAI-compatible endpoint or model was not found."
            )
        if status_code == 400:
            return ProviderRequestError(f"Provider rejected the request: {message}")

        return ProviderRequestError(f"Provider request failed: {message}")
