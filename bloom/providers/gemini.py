from __future__ import annotations

from types import SimpleNamespace

try:
    from google import genai  # type: ignore
except (ImportError, ModuleNotFoundError):  # pragma: no cover - exercised in tests via monkeypatch
    genai = SimpleNamespace(Client=None, types=SimpleNamespace(GenerateContentConfig=None))

from .base import JsonModeProvider
from .config import JsonMode, PromptOnlyJsonMode
from .errors import (
    ProviderConfigError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
)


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
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=user_prompt,
                config=genai.types.GenerateContentConfig(
                    system_instruction=system_prompt,
                ),
            )
        except Exception as exc:
            raise self._map_request_error(exc) from exc

        text = getattr(response, "text", None)
        if not text:
            raise ProviderResponseError("Gemini returned an empty response.")

        return text.strip()

    def _map_request_error(self, exc: Exception) -> Exception:
        status_code = getattr(exc, "status_code", None)
        message = str(exc).strip() or exc.__class__.__name__
        exc_name = exc.__class__.__name__.lower()
        lowered = message.lower()

        if isinstance(exc, (ConnectionError, TimeoutError, OSError)):
            return ProviderConfigError(
                "Could not connect to Gemini. Check network access and API configuration."
            )

        if status_code in {401, 403} or "auth" in exc_name or "permission" in exc_name:
            return ProviderConfigError("Authentication failed for the Gemini provider.")

        if status_code == 429 or any(token in exc_name for token in ("ratelimit", "resourceexhausted")):
            return ProviderRateLimitError(message)
        if "quota" in lowered or "rate limit" in lowered or "resource exhausted" in lowered:
            return ProviderRateLimitError(message)

        if status_code in {400, 404} or any(token in exc_name for token in ("invalidargument", "badrequest")):
            return ProviderRequestError(f"Gemini request failed: {message}")

        return ProviderRequestError(f"Gemini request failed: {message}")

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
