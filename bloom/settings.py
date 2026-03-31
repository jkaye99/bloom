from __future__ import annotations

from typing import Annotated

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from .models import LlmTarget, PacketProfile, ReviewLlmTargets
from .policy import ReviewPolicy, RoleRule, merge_policies
from .policy_defaults import builtin_default_policy
from .providers.config import ProviderConfig, provider_config_for_target


DEFAULT_LLM_TARGET = "gemini:gemini-3.1-flash-lite-preview"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OPENAI_COMPATIBLE_BASE_URL = "https://api.openai.com/v1"

LlmTargetSetting = Annotated[LlmTarget, NoDecode]
OptionalLlmTargetSetting = Annotated[LlmTarget | None, NoDecode]


class _BloomBaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        extra="ignore",
        env_file=".env",
        env_file_encoding="utf-8",
        populate_by_name=True,
    )


class GeminiSettings(_BloomBaseSettings):
    api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("BLOOM_GEMINI_API_KEY", "GEMINI_API_KEY"),
    )


class OllamaSettings(_BloomBaseSettings):
    base_url: str = Field(
        default=DEFAULT_OLLAMA_BASE_URL,
        validation_alias=AliasChoices("BLOOM_OLLAMA_BASE_URL"),
    )


class OpenAICompatibleSettings(_BloomBaseSettings):
    api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("BLOOM_OPENAI_API_KEY", "OPENAI_API_KEY"),
    )
    base_url: str = Field(
        default=DEFAULT_OPENAI_COMPATIBLE_BASE_URL,
        validation_alias=AliasChoices("BLOOM_OPENAI_BASE_URL", "OPENAI_BASE_URL"),
    )


class BloomSettings(_BloomBaseSettings):
    default_llm: LlmTargetSetting = Field(
        default_factory=lambda: LlmTarget.parse(DEFAULT_LLM_TARGET),
        validation_alias=AliasChoices("BLOOM_DEFAULT_LLM"),
    )
    scout_llm: OptionalLlmTargetSetting = Field(
        default=None,
        validation_alias=AliasChoices("BLOOM_SCOUT_LLM"),
    )
    scholar_llm: OptionalLlmTargetSetting = Field(
        default=None,
        validation_alias=AliasChoices("BLOOM_SCHOLAR_LLM"),
    )
    scribe_llm: OptionalLlmTargetSetting = Field(
        default=None,
        validation_alias=AliasChoices("BLOOM_SCRIBE_LLM"),
    )

    json_out: str = Field(
        default="review.json",
        validation_alias=AliasChoices("BLOOM_JSON_OUT"),
    )
    md_out: str = Field(
        default="review.md",
        validation_alias=AliasChoices("BLOOM_MD_OUT"),
    )
    packet_out: str = Field(
        default="review_packet.json",
        validation_alias=AliasChoices("BLOOM_PACKET_OUT"),
    )
    debug_llm_out: str = Field(
        default="review_llm_debug.json",
        validation_alias=AliasChoices("BLOOM_DEBUG_LLM_OUT"),
    )
    trace_out: str | None = Field(
        default=None,
        validation_alias=AliasChoices("BLOOM_TRACE_OUT"),
    )
    packet_profile: PacketProfile = Field(
        default="standard",
        validation_alias=AliasChoices("BLOOM_PACKET_PROFILE"),
    )
    settings_rules: list[RoleRule] = Field(
        default_factory=list,
        validation_alias=AliasChoices("BLOOM_SETTINGS_RULES"),
    )
    analysis_exclude_roots: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("BLOOM_ANALYSIS_EXCLUDE_ROOTS"),
    )
    analysis_exclude_globs: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("BLOOM_ANALYSIS_EXCLUDE_GLOBS"),
    )
    source_root_candidates: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("BLOOM_SOURCE_ROOT_CANDIDATES"),
    )
    test_root_candidates: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("BLOOM_TEST_ROOT_CANDIDATES"),
    )

    include_lockfiles: bool = Field(
        default=False,
        validation_alias=AliasChoices("BLOOM_INCLUDE_LOCKFILES"),
    )
    gemini: GeminiSettings = Field(default_factory=GeminiSettings)
    ollama: OllamaSettings = Field(default_factory=OllamaSettings)
    openai_compatible: OpenAICompatibleSettings = Field(
        default_factory=OpenAICompatibleSettings
    )

    @field_validator(
        "default_llm",
        "scout_llm",
        "scholar_llm",
        "scribe_llm",
        mode="before",
    )
    @classmethod
    def _parse_llm_target(cls, value):
        if value is None or isinstance(value, LlmTarget):
            return value
        if isinstance(value, str):
            return LlmTarget.parse(value)
        return value

    def review_llm_targets(self) -> ReviewLlmTargets:
        return ReviewLlmTargets.with_fallbacks(
            default=self.default_llm,
            scout=self.scout_llm,
            scholar=self.scholar_llm,
            scribe=self.scribe_llm,
        )

    def provider_config_for(self, target: LlmTarget) -> ProviderConfig:
        return provider_config_for_target(
            target,
            gemini_api_key=self.gemini.api_key,
            ollama_base_url=self.ollama.base_url,
            openai_api_key=self.openai_compatible.api_key,
            openai_base_url=self.openai_compatible.base_url,
        )

    def settings_policy_layer(self) -> ReviewPolicy:
        return ReviewPolicy(
            settings_rules=list(self.settings_rules),
            analysis_exclude_roots=list(self.analysis_exclude_roots),
            analysis_exclude_globs=list(self.analysis_exclude_globs),
            source_root_candidates=list(self.source_root_candidates),
            test_root_candidates=list(self.test_root_candidates),
        )

    def to_review_policy(self) -> ReviewPolicy:
        builtin = builtin_default_policy()
        return merge_policies(builtin, self.settings_policy_layer())


def load_settings() -> BloomSettings:
    return BloomSettings()
