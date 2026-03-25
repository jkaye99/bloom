from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from .config import JsonMode
from .json_utils import generate_json_with_repair


class ReviewerProvider(ABC):
    """Abstract interface Bloom uses to talk to model providers."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def model_name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        raise NotImplementedError

    @abstractmethod
    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:
        raise NotImplementedError


class JsonModeProvider(ReviewerProvider, ABC):
    """Provider base for shared JSON generation + repair behavior."""

    default_json_mode: JsonMode
    json_retry_failure_message: str

    def _resolve_json_mode(self, json_mode: JsonMode | None) -> JsonMode:
        return json_mode or self.default_json_mode

    @abstractmethod
    def _generate_text_for_json(
        self,
        system_prompt: str,
        user_prompt: str,
        native_json_mode: bool,
    ) -> str:
        raise NotImplementedError

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:
        json_mode = getattr(self, "json_mode", self.default_json_mode)
        return generate_json_with_repair(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            json_mode=json_mode,
            generate_text=self._generate_text_for_json,
            retry_failure_message=self.json_retry_failure_message,
        )
