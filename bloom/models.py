from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class LlmTarget:
    provider: str
    model: str

    def __post_init__(self) -> None:
        provider = self.provider.strip().lower()
        model = self.model.strip()

        if not provider or not model:
            raise ValueError("LlmTarget requires both provider and model.")

        object.__setattr__(self, "provider", provider)
        object.__setattr__(self, "model", model)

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
        except ValueError as exc:
            raise ValueError(
                f"Invalid LLM target {value!r}. "
                "Expected format: provider:model "
                "(e.g. gemini:gemini-2.5-flash or ollama:qwen3-code:30b "
                "or openai_compatible:devstral-small-2:24b)"
            ) from exc

    def __str__(self) -> str:
        return f"{self.provider}:{self.model}"


@dataclass(frozen=True, slots=True)
class ReviewLlmTargets:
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


@dataclass(slots=True)
class ChangedFile:
    path: str
    status: str
    patch: str | None = None
    change_origin: str = "committed"
    old_path: str | None = None


@dataclass(slots=True)
class SemanticChange:
    kind: str
    item_kind: str
    item_name: str
    detail: str
    old_value: str | tuple[str, ...] | None = None
    new_value: str | tuple[str, ...] | None = None


@dataclass(slots=True)
class FileImpact:
    path: str
    change_origin: str
    dependencies: list[str] = field(default_factory=list)
    dependents: list[str] = field(default_factory=list)

    skeleton: str | None = None
    compact_skeleton: str | None = None
    analysis_mode: str = "unknown"

    component_score: int | None = None
    component_size: int | None = None
    component_members: list[str] = field(default_factory=list)

    risk_flags: list[str] = field(default_factory=list)
    risk_score: int = 0
    risk_reasoning: list[str] = field(default_factory=list)

    semantic_changes: list[SemanticChange] = field(default_factory=list)

    review_focus_score: int = 0
    review_focus_reasons: list[str] = field(default_factory=list)

    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class NeighborContext:
    path: str
    relation: str
    compact_skeleton: str | None = None
    analysis_mode: str = "unknown"
    component_score: int | None = None

    risk_flags: list[str] = field(default_factory=list)
    risk_score: int = 0
    risk_reasoning: list[str] = field(default_factory=list)

    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ReviewPacket:
    repo_root: str
    base_ref: str
    merge_base: str
    review_mode: str
    architectural_memory: dict[str, Any]
    changed_files: list[ChangedFile]
    impacts: list[FileImpact]
    neighbors: list[NeighborContext]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ReviewFinding:
    category: str
    severity: str
    file: str
    title: str
    evidence: str
    explanation: str
    suggestion: str
    confidence: str


@dataclass(slots=True)
class ReviewResult:
    summary: str
    overall_risk: str
    findings: list[ReviewFinding]
    missing_tests: list[dict[str, str]] = field(default_factory=list)
    architectural_notes: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ReviewResult":
        findings = [ReviewFinding(**f) for f in data.get("findings", [])]
        return cls(
            summary=data.get("summary", ""),
            overall_risk=data.get("overall_risk", "unknown"),
            findings=findings,
            missing_tests=data.get("missing_tests", []),
            architectural_notes=data.get("architectural_notes", []),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ScoutPriority:
    path: str
    change_origin: str
    reason: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScoutPriority":
        return cls(
            path=str(data.get("path", "")),
            change_origin=str(data.get("change_origin", "")),
            reason=str(data.get("reason", "")),
        )


@dataclass(slots=True)
class ScoutResult:
    priority_files: list[ScoutPriority]
    summary: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScoutResult":
        priorities = [
            ScoutPriority.from_dict(item)
            for item in data.get("priority_files", [])
            if isinstance(item, dict)
        ]
        return cls(
            priority_files=priorities,
            summary=str(data.get("summary", "")),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ScholarNote:
    file: str
    change_origin: str
    observations: list[str] = field(default_factory=list)
    observed_risks: list[str] = field(default_factory=list)
    suggested_followups: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScholarNote":
        return cls(
            file=str(data.get("file", "")),
            change_origin=str(data.get("change_origin", "")),
            observations=[str(x) for x in data.get("observations", [])],
            observed_risks=[str(x) for x in data.get("observed_risks", [])],
            suggested_followups=[str(x) for x in data.get("suggested_followups", [])],
        )


@dataclass(slots=True)
class ScholarResult:
    notes: list[ScholarNote]
    summary: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScholarResult":
        notes = [
            ScholarNote.from_dict(item)
            for item in data.get("notes", [])
            if isinstance(item, dict)
        ]
        return cls(
            notes=notes,
            summary=str(data.get("summary", "")),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
