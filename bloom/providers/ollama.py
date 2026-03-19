from __future__ import annotations

import os
from typing import Any

import ollama

from .base import ReviewerProvider
from .errors import (
    ProviderConfigError,
    ProviderRequestError,
    ProviderResponseError,
)
from .json_utils import try_parse_json


DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
MAX_REPAIR_RESPONSE_CHARS = 4000


class OllamaProvider(ReviewerProvider):
    def __init__(
        self,
        model: str = "llama3.1",
        base_url: str | None = None,
    ) -> None:
        resolved_base_url = (
            base_url
            or os.environ.get("BLOOM_OLLAMA_BASE_URL")
            or DEFAULT_OLLAMA_BASE_URL
        )

        self.model = model
        self.base_url = resolved_base_url.rstrip("/")
        self.client = ollama.Client(host=self.base_url)

    @property
    def provider_name(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self.model

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        response = self._chat(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            format=None,
        )

        text = self._extract_message_text(response)
        if not text:
            raise ProviderResponseError("Ollama returned an empty response.")

        return text.strip()

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:
        response = self._chat(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            format="json",
        )

        text = self._extract_message_text(response)
        if not text:
            raise ProviderResponseError("Ollama returned an empty JSON response.")

        parsed = try_parse_json(text)
        if parsed is not None:
            return parsed

        repair_prompt = (
            "Reformat your previous response into valid JSON only.\n\n"
            "Do not include prose, markdown, headings, or code fences.\n"
            "Return exactly one JSON object.\n\n"
            "Previous response:\n"
            f"{text[:MAX_REPAIR_RESPONSE_CHARS]}"
        )

        repaired_text = self.generate_text(
            system_prompt=system_prompt,
            user_prompt=repair_prompt,
        )
        repaired = try_parse_json(repaired_text)
        if repaired is not None:
            return repaired

        raise ProviderResponseError(
            "Failed to parse Ollama JSON response after retry.\n\n"
            f"First response:\n{text}\n\n"
            f"Retry response:\n{repaired_text}"
        )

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

    def _map_response_error(self, exc: ollama.ResponseError) -> Exception:
        status_code = getattr(exc, "status_code", None)
        error_text = str(exc).strip()
        lowered = error_text.lower()

        if status_code == 404 and "model" in lowered:
            return ProviderConfigError(
                f"Ollama model '{self.model}' is not available at {self.base_url}."
            )

        if status_code == 404:
            return ProviderConfigError(
                f"Ollama endpoint was not found at {self.base_url}."
            )

        if status_code == 400:
            return ProviderRequestError(f"Ollama rejected the request: {error_text}")

        return ProviderRequestError(f"Ollama request failed: {error_text}")
