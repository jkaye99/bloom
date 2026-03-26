from __future__ import annotations

import os
from types import SimpleNamespace
from typing import Any

try:
    import ollama  # type: ignore
except ModuleNotFoundError:  # pragma: no cover - exercised in tests via monkeypatch
    class _MissingClient:
        def __init__(self, *args, **kwargs) -> None:
            raise ModuleNotFoundError("ollama")

    ollama = SimpleNamespace(Client=_MissingClient, ResponseError=Exception)

from .base import JsonModeProvider
from .config import JsonMode, NativeJsonMode
from .errors import (
    ProviderConfigError,
    ProviderRequestError,
    ProviderResponseError,
)


DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
MAX_REPAIR_RESPONSE_CHARS = 4000


class OllamaProvider(JsonModeProvider):
    default_json_mode = NativeJsonMode()
    json_retry_failure_message = "Failed to parse Ollama JSON response after retry."

    def __init__(
        self,
        model: str = "llama3.1",
        base_url: str | None = None,
        json_mode: JsonMode | None = None,
    ) -> None:
        resolved_base_url = (
            base_url
            or os.environ.get("BLOOM_OLLAMA_BASE_URL")
            or DEFAULT_OLLAMA_BASE_URL
        )

        self.model = model
        self.base_url = resolved_base_url.rstrip("/")
        self.client = ollama.Client(host=self.base_url)
        self.json_mode = self._resolve_json_mode(json_mode)

    @property
    def provider_name(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self.model

    def _generate_text_for_json(
        self,
        system_prompt: str,
        user_prompt: str,
        native_json_mode: bool,
    ) -> str:
        response = self._chat(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            format="json" if native_json_mode else None,
        )

        text = self._extract_message_text(response)
        if not text:
            if native_json_mode:
                raise ProviderResponseError("Ollama returned an empty JSON response.")
            raise ProviderResponseError("Ollama returned an empty response.")

        return text.strip()

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        return self._generate_text_for_json(system_prompt, user_prompt, False)

    def _chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        format: str | None,
    ) -> Any:
        try:
            kwargs: dict[str, Any] = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            if format is not None:
                kwargs["format"] = format

            return self.client.chat(**kwargs)
        except ollama.ResponseError as exc:
            raise self._map_response_error(exc) from exc
        except ModuleNotFoundError:
            raise
        except Exception as exc:
            raise ProviderConfigError(
                f"Could not connect to Ollama at {self.base_url}. "
                "Make sure the Ollama server is running and reachable."
            ) from exc

    def _extract_message_text(self, response: Any) -> str | None:
        message = getattr(response, "message", None)
        if message is not None:
            content = getattr(message, "content", None)
            if isinstance(content, str):
                return content

        if isinstance(response, dict):
            message_dict = response.get("message")
            if isinstance(message_dict, dict):
                content = message_dict.get("content")
                if isinstance(content, str):
                    return content

        return None

    def _map_response_error(self, exc: Exception) -> Exception:
        status_code = getattr(exc, "status_code", None)
        message = str(exc).strip()

        if status_code == 404:
            return ProviderRequestError(
                f"Ollama model '{self.model}' was not found at {self.base_url}."
            )

        return ProviderRequestError(f"Ollama request failed: {message}")
