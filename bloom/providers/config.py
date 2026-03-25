from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import Field, TypeAdapter

from bloom.models import LlmTarget
from bloom.schema import BloomModel


class PromptOnlyJsonMode(BloomModel):
    kind: Literal["prompt_only_repair"] = "prompt_only_repair"
    supports_native_json_mode: Literal[False] = False
    uses_repair_prompt: Literal[True] = True


class NativeJsonMode(BloomModel):
    kind: Literal["native_json_mode"] = "native_json_mode"
    supports_native_json_mode: Literal[True] = True
    uses_repair_prompt: Literal[True] = True


JsonMode: TypeAlias = Annotated[
    PromptOnlyJsonMode | NativeJsonMode,
    Field(discriminator="kind"),
]

_JSON_MODE_ADAPTER = TypeAdapter(JsonMode)


class GeminiProviderConfig(BloomModel):
    provider: Literal["gemini"] = "gemini"
    model: str
    api_key: str | None = None
    json_mode: PromptOnlyJsonMode = Field(default_factory=PromptOnlyJsonMode)


class OllamaProviderConfig(BloomModel):
    provider: Literal["ollama"] = "ollama"
    model: str
    base_url: str
    json_mode: NativeJsonMode = Field(default_factory=NativeJsonMode)


class OpenAICompatibleProviderConfig(BloomModel):
    provider: Literal["openai_compatible"] = "openai_compatible"
    model: str
    api_key: str | None = None
    base_url: str
    json_mode: PromptOnlyJsonMode = Field(default_factory=PromptOnlyJsonMode)


ProviderConfig: TypeAlias = Annotated[
    GeminiProviderConfig | OllamaProviderConfig | OpenAICompatibleProviderConfig,
    Field(discriminator="provider"),
]

_PROVIDER_CONFIG_ADAPTER = TypeAdapter(ProviderConfig)


def validate_json_mode(value: object) -> JsonMode:
    return _JSON_MODE_ADAPTER.validate_python(value)


def validate_provider_config(value: object) -> ProviderConfig:
    return _PROVIDER_CONFIG_ADAPTER.validate_python(value)


def provider_supports_native_json_mode(config: ProviderConfig) -> bool:
    return config.json_mode.supports_native_json_mode


def provider_uses_repair_prompt(config: ProviderConfig) -> bool:
    return config.json_mode.uses_repair_prompt


def provider_config_for_target(
    target: LlmTarget,
    *,
    gemini_api_key: str | None = None,
    ollama_base_url: str,
    openai_api_key: str | None = None,
    openai_base_url: str,
) -> ProviderConfig:
    if target.provider == "gemini":
        return GeminiProviderConfig(
            provider="gemini",
            model=target.model,
            api_key=gemini_api_key,
        )

    if target.provider == "ollama":
        return OllamaProviderConfig(
            provider="ollama",
            model=target.model,
            base_url=ollama_base_url,
        )

    return OpenAICompatibleProviderConfig(
        provider="openai_compatible",
        model=target.model,
        api_key=openai_api_key,
        base_url=openai_base_url,
    )
