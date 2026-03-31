from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import Field, ValidationError, field_validator

from .roles import GENERAL_SOURCE, validate_known_file_role
from .schema import StrictBloomModel, StrictBloomMutableModel


ProviderName: TypeAlias = Literal["gemini", "ollama", "openai_compatible"]
ProviderNameInput: TypeAlias = Literal[
    "gemini",
    "ollama",
    "openai_compatible",
    "openai-compatible",
    "openai",
]
ChangeOrigin: TypeAlias = Literal["committed", "staged", "unstaged"]
AnalysisMode: TypeAlias = Literal["unknown", "skeleton", "raw_fallback", "unavailable"]
NeighborRelation: TypeAlias = Literal["same_component", "dependent", "dependency"]
FindingCategory: TypeAlias = Literal[
    "runtime_configuration",
    "correctness",
    "maintainability",
    "architecture",
    "api_contract",
    "testing",
]
RiskLevel: TypeAlias = Literal["low", "medium", "high"]
ConfidenceLevel: TypeAlias = Literal["low", "medium", "high"]
PacketProfile: TypeAlias = Literal["lean", "standard", "deep"]
TriageMode: TypeAlias = Literal["standard", "large_refactor"]
FileRole: TypeAlias = str
MemoryUpdatePolicy: TypeAlias = Literal["full", "hotspots_only", "skip"]
ChangeKind: TypeAlias = Literal[
    "behavior_update",
    "schema_only",
    "test_update",
    "rename_only",
    "compatibility_removal",
    "file_addition",
    "file_deletion",
    "structural_update",
    "unknown",
]


_PROVIDER_ALIASES: dict[str, ProviderName] = {
    "gemini": "gemini",
    "ollama": "ollama",
    "openai_compatible": "openai_compatible",
    "openai-compatible": "openai_compatible",
    "openai": "openai_compatible",
}


class LlmTarget(StrictBloomModel):
    provider: ProviderName
    model: str

    @field_validator("provider", mode="before")
    @classmethod
    def _normalize_provider(cls, value: str) -> ProviderName:
        provider = value.strip().lower()
        normalized = _PROVIDER_ALIASES.get(provider)
        if normalized is None:
            raise ValueError(
                "Unsupported provider. Supported providers: gemini, ollama, openai_compatible"
            )
        return normalized

    @field_validator("model")
    @classmethod
    def _normalize_model(cls, value: str) -> str:
        model = value.strip()
        if not model:
            raise ValueError("LlmTarget requires both provider and model.")
        return model

    @classmethod
    def parse(cls, value: str) -> "LlmTarget":
        provider, sep, model = value.partition(":")
        if not sep:
            raise ValueError(
                f"Invalid LLM target {value!r}. "
                "Expected format: provider:model "
                "(e.g. gemini:gemini-2.5-flash or ollama:qwen3-code:30b "
                "or openai_compatible:devstral-small-2:24b)"
            )

        try:
            return cls(provider=provider, model=model)
        except ValidationError as exc:
            raise ValueError(
                f"Invalid LLM target {value!r}. "
                "Expected format: provider:model "
                "(e.g. gemini:gemini-2.5-flash or ollama:qwen3-code:30b "
                "or openai_compatible:devstral-small-2:24b)"
            ) from exc

    def __str__(self) -> str:
        return f"{self.provider}:{self.model}"


class ReviewLlmTargets(StrictBloomModel):
    scout: LlmTarget
    scholar: LlmTarget
    scribe: LlmTarget

    @classmethod
    def with_fallbacks(
        cls,
        *,
        default: LlmTarget,
        scout: LlmTarget | None = None,
        scholar: LlmTarget | None = None,
        scribe: LlmTarget | None = None,
    ) -> "ReviewLlmTargets":
        return cls(
            scout=scout or default,
            scholar=scholar or default,
            scribe=scribe or default,
        )


class ChangedFile(StrictBloomModel):
    path: str
    status: str
    patch: str | None = None
    change_origin: ChangeOrigin = "committed"
    old_path: str | None = None


class SemanticChange(StrictBloomModel):
    kind: str
    item_kind: str
    item_name: str
    detail: str
    old_value: str | tuple[str, ...] | None = None
    new_value: str | tuple[str, ...] | None = None


class FileImpact(StrictBloomModel):
    @field_validator("file_role", mode="before")
    @classmethod
    def _validate_file_role(cls, value):
        if value is None:
            return GENERAL_SOURCE
        if isinstance(value, str):
            return validate_known_file_role(value, field_name="FileImpact.file_role")
        return value

    path: str
    change_origin: ChangeOrigin
    dependencies: list[str] = Field(default_factory=list)
    dependents: list[str] = Field(default_factory=list)

    skeleton: str | None = None
    compact_skeleton: str | None = None
    analysis_mode: AnalysisMode = "unknown"

    file_role: FileRole = GENERAL_SOURCE
    change_kind: ChangeKind = "unknown"
    is_behavioral: bool = False
    behavior_reasons: list[str] = Field(default_factory=list)
    related_changed_tests: list[str] = Field(default_factory=list)
    cluster_id: str | None = None
    cluster_members: list[str] = Field(default_factory=list)

    component_score: int | None = None
    component_size: int | None = None
    component_members: list[str] = Field(default_factory=list, exclude=True)

    risk_flags: list[str] = Field(default_factory=list)
    risk_score: int = 0
    risk_reasoning: list[str] = Field(default_factory=list)

    semantic_changes: list[SemanticChange] = Field(default_factory=list)

    review_focus_score: int = 0
    review_focus_reasons: list[str] = Field(default_factory=list)

    notes: list[str] = Field(default_factory=list)


class NeighborContext(StrictBloomModel):
    path: str
    relation: NeighborRelation
    compact_skeleton: str | None = None
    analysis_mode: AnalysisMode = "unknown"
    component_score: int | None = None

    risk_flags: list[str] = Field(default_factory=list)
    risk_score: int = 0
    risk_reasoning: list[str] = Field(default_factory=list)

    notes: list[str] = Field(default_factory=list)


class LargeRefactorTriage(StrictBloomModel):
    @field_validator("role_buckets_touched", "representative_roles", mode="before")
    @classmethod
    def _validate_role_lists(cls, value, info):
        if value is None:
            return []
        field_name = f"LargeRefactorTriage.{info.field_name}"
        return [
            validate_known_file_role(item, field_name=field_name) if isinstance(item, str) else item
            for item in value
        ]

    enabled: bool = False
    changed_file_count: int = 0
    distinct_role_count: int = 0
    distinct_cluster_count: int = 0
    behavioral_file_count: int = 0
    role_buckets_touched: list[FileRole] = Field(default_factory=list)
    representative_roles: list[FileRole] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


class MemoryFileStats(StrictBloomMutableModel):
    times_seen: int = Field(default=0, ge=0)
    times_high_risk: int = Field(default=0, ge=0)
    times_high_focus: int = Field(default=0, ge=0)
    max_risk_score: int = Field(default=0, ge=0)
    max_review_focus_score: int = Field(default=0, ge=0)
    last_change_origin: ChangeOrigin | Literal[""] = ""
    last_seen_run: int = Field(default=0, ge=0)


class MemoryFindingBucketStats(StrictBloomMutableModel):
    count: int = Field(default=0, ge=0)
    first_seen_run: int = Field(default=0, ge=0)
    last_seen_run: int = Field(default=0, ge=0)
    files_seen: list[str] = Field(default_factory=list)
    severities_seen: list[RiskLevel] = Field(default_factory=list)
    category: FindingCategory
    severity: RiskLevel


class MemoryFindingFingerprintStats(StrictBloomMutableModel):
    count: int = Field(default=0, ge=0)
    first_seen_run: int = Field(default=0, ge=0)
    last_seen_run: int = Field(default=0, ge=0)
    files_seen: list[str] = Field(default_factory=list)
    severities_seen: list[RiskLevel] = Field(default_factory=list)
    bucket_key: str
    title: str


class MemoryState(StrictBloomMutableModel):
    version: int = Field(default=2, ge=0)
    identity_version: int = Field(default=1, ge=0)
    runs: int = Field(default=0, ge=0)
    files: dict[str, MemoryFileStats] = Field(default_factory=dict)
    finding_buckets: dict[str, MemoryFindingBucketStats] = Field(default_factory=dict)
    finding_fingerprints: dict[str, MemoryFindingFingerprintStats] = Field(default_factory=dict)
    recent_architectural_notes: list[str] = Field(default_factory=list)


class MemoryHotspot(StrictBloomModel):
    path: str
    times_seen: int = Field(default=0, ge=0)
    times_high_risk: int = Field(default=0, ge=0)
    times_high_focus: int = Field(default=0, ge=0)
    max_risk_score: int = Field(default=0, ge=0)
    max_review_focus_score: int = Field(default=0, ge=0)


class RecurringFindingTitle(StrictBloomModel):
    title: str
    count: int = Field(ge=0)


class MemorySummary(StrictBloomModel):
    runs: int = Field(default=0, ge=0)
    known_hotspots: list[MemoryHotspot] = Field(default_factory=list)
    recurring_finding_titles: list[RecurringFindingTitle] = Field(default_factory=list)
    recent_architectural_notes: list[str] = Field(default_factory=list)


class AnalysisHealth(StrictBloomModel):
    changed_file_count: int = 0
    neighbor_file_count: int = 0
    degraded_changed_file_count: int = 0
    degraded_neighbor_file_count: int = 0
    raw_fallback_count: int = 0
    unavailable_count: int = 0
    unavailable_changed_file_count: int = 0
    issue_counts_by_code: dict[str, int] = Field(default_factory=dict)
    issue_counts_by_stage: dict[str, int] = Field(default_factory=dict)
    inline_comment_safe: bool = True
    summary_warning: str | None = None


class ReviewPacket(StrictBloomModel):
    repo_root: str
    base_ref: str
    merge_base: str
    review_mode: str
    packet_profile: PacketProfile = "standard"
    triage_mode: TriageMode = "standard"
    large_refactor: LargeRefactorTriage = Field(default_factory=LargeRefactorTriage)
    architectural_memory: MemorySummary = Field(default_factory=MemorySummary)
    changed_files: list[ChangedFile]
    impacts: list[FileImpact]
    neighbors: list[NeighborContext]
    analysis_health: AnalysisHealth = Field(default_factory=AnalysisHealth)
    summary: str


class ReviewFinding(StrictBloomModel):
    category: FindingCategory
    severity: RiskLevel
    file: str
    change_origin: ChangeOrigin = "committed"
    title: str
    evidence: str
    explanation: str
    suggestion: str
    confidence: ConfidenceLevel


class MissingTest(StrictBloomModel):
    file: str
    change_origin: ChangeOrigin = "committed"
    reason: str


class ReviewResult(StrictBloomModel):
    summary: str = ""
    overall_risk: RiskLevel
    findings: list[ReviewFinding] = Field(default_factory=list)
    missing_tests: list[MissingTest] = Field(default_factory=list)
    architectural_notes: list[str] = Field(default_factory=list)


class ReviewArtifactMeta(StrictBloomModel):
    stage_timings: dict[str, float] = Field(default_factory=dict)
    analysis_health: AnalysisHealth = Field(default_factory=AnalysisHealth)


class ReviewArtifact(StrictBloomModel):
    meta: ReviewArtifactMeta = Field(default_factory=ReviewArtifactMeta)
    summary: str = ""
    overall_risk: RiskLevel
    findings: list[ReviewFinding] = Field(default_factory=list)
    missing_tests: list[MissingTest] = Field(default_factory=list)
    architectural_notes: list[str] = Field(default_factory=list)

    @classmethod
    def from_result(
        cls,
        result: ReviewResult,
        *,
        stage_timings: dict[str, float] | None = None,
        analysis_health: AnalysisHealth | None = None,
    ) -> "ReviewArtifact":
        payload = result.model_dump()
        return cls(
            meta=ReviewArtifactMeta(
                stage_timings=dict(stage_timings or {}),
                analysis_health=analysis_health or AnalysisHealth(),
            ),
            **payload,
        )


class ScoutPriority(StrictBloomModel):
    path: str
    change_origin: ChangeOrigin
    reason: str


class ScoutResult(StrictBloomModel):
    priority_files: list[ScoutPriority] = Field(default_factory=list)
    summary: str = ""


class ScholarNote(StrictBloomModel):
    file: str
    change_origin: ChangeOrigin
    observations: list[str] = Field(default_factory=list)
    observed_risks: list[str] = Field(default_factory=list)
    suggested_followups: list[str] = Field(default_factory=list)


class ScholarResult(StrictBloomModel):
    notes: list[ScholarNote] = Field(default_factory=list)
    summary: str = ""


class ReviewDebugModels(StrictBloomModel):
    scout: str
    scholar: str
    scribe: str


class ReviewDebugArtifact(StrictBloomModel):
    models: ReviewDebugModels
    scout: ScoutResult
    scholar: ScholarResult
