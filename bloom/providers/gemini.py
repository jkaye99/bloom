from __future__ import annotations

from typing import Any

from google import genai

from .base import ReviewerProvider
from .errors import ProviderResponseError
from .json_utils import try_parse_json


class GeminiProvider(ReviewerProvider):
    def __init__(
        self,
        model: str = "gemini-3.1-flash-lite-preview",
        api_key: str | None = None,
    ) -> None:
        self.client = genai.Client(api_key=api_key) if api_key else genai.Client()
        self.model = model

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self.model

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        response = self.client.models.generate_content(
            model=self.model,
            contents=user_prompt,
            config=genai.types.GenerateContentConfig(
                system_instruction=system_prompt,
            ),
        )

        text = getattr(response, "text", None)
        if not text:
            raise ProviderResponseError("Gemini returned an empty response.")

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
            f"{text[:4000]}"
        )

        repaired_text = self.generate_text(
            system_prompt=system_prompt,
            user_prompt=repair_prompt,
        )
        repaired = try_parse_json(repaired_text)
        if repaired is not None:
            return repaired

        raise ProviderResponseError(
            "Failed to parse Gemini JSON response after retry.\n\n"
            f"First response:\n{text}\n\n"
            f"Retry response:\n{repaired_text}"
        )
