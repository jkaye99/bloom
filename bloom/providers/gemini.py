from __future__ import annotations

from types import SimpleNamespace

try:
    from google import genai  # type: ignore
except (ImportError, ModuleNotFoundError):  # pragma: no cover - exercised in tests via monkeypatch
    genai = SimpleNamespace(Client=None, types=SimpleNamespace(GenerateContentConfig=None))

from .base import JsonModeProvider
from .config import JsonMode, PromptOnlyJsonMode
from .errors import ProviderResponseError


class GeminiProvider(JsonModeProvider):
    default_json_mode = PromptOnlyJsonMode()
    json_retry_failure_message = "Failed to parse Gemini JSON response after retry."

    def __init__(
        self,
        model: str = "gemini-3.1-flash-lite-preview",
        api_key: str | None = None,
        json_mode: JsonMode | None = None,
    ) -> None:
        client_cls = getattr(genai, "Client", None)
        if client_cls is None:
            raise ModuleNotFoundError("google.genai")
        self.client = client_cls(api_key=api_key) if api_key else client_cls()
        self.model = model
        self.json_mode = self._resolve_json_mode(json_mode)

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

    def _generate_text_for_json(
        self,
        system_prompt: str,
        user_prompt: str,
        native_json_mode: bool,
    ) -> str:
        return self.generate_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
