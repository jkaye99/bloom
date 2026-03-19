from __future__ import annotations

import os
from typing import Any

import openai
from openai import OpenAI

from .base import ReviewerProvider
from .errors import (
    ProviderConfigError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
)
from .json_utils import try_parse_json


DEFAULT_OPENAI_COMPATIBLE_BASE_URL = "https://api.openai.com/v1"
MAX_REPAIR_RESPONSE_CHARS = 4000


class OpenAICompatibleProvider(ReviewerProvider):
    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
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
    ) -> str:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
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

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:
        text = self.generate_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )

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
            "Failed to parse JSON response after retry.\n\n"
            f"First response:\n{text}\n\n"
            f"Retry response:\n{repaired_text}"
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

    def _map_status_error(self, exc: openai.APIStatusError) -> Exception:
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
