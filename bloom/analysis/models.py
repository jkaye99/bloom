from __future__ import annotations

from typing import Literal

from pydantic import Field

from bloom.models import (
    AnalysisMode,
    ChangeKind,
    ChangeOrigin,
    ChangedFile,
    FileImpact,
    FileRole,
    NeighborContext,
    NeighborRelation,
    SemanticChange,
    AnalysisHealth,
)
from bloom.roles import GENERAL_SOURCE
from bloom.schema import StrictBloomModel


AnalysisIssueStage = Literal[
    "gather",
    "graph_lookup",
    "component_parse",
    "semantic_diff",
    "neighbor_context",
]
AnalysisIssueSeverity = Literal["info", "warning", "error"]
AnalysisDegradedTo = Literal["skeleton", "raw_fallback", "unavailable"]


class AnalysisIssue(StrictBloomModel):
    stage: AnalysisIssueStage
    path: str | None = None
    code: str
    message: str
    severity: AnalysisIssueSeverity = "warning"
    degraded_to: AnalysisDegradedTo | None = None
    exception_type: str | None = None


class ChangedFileContext(StrictBloomModel):
    changed_file: ChangedFile
    path: str
    file_role: FileRole = GENERAL_SOURCE
    dependencies: list[str] = Field(default_factory=list)
    dependents: list[str] = Field(default_factory=list)
    component_score: int | None = None
    component_size: int | None = None
    component_members: list[str] = Field(default_factory=list)
    prompt_skeleton: str | None = None
    compact_skeleton: str | None = None
    analysis_mode: AnalysisMode = "unknown"
    semantic_changes: list[SemanticChange] = Field(default_factory=list)
    analysis_issues: list[AnalysisIssue] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    def to_changed_test_context(self) -> object:
        from .review_facts import ChangedTestContext

        return ChangedTestContext(
            path=self.path,
            dependencies=tuple(self.dependencies),
            dependents=tuple(self.dependents),
        )


class ImpactAssessment(StrictBloomModel):
    path: str
    change_origin: ChangeOrigin = "committed"
    dependencies: list[str] = Field(default_factory=list)
    dependents: list[str] = Field(default_factory=list)
    prompt_skeleton: str | None = None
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
    component_members: list[str] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)
    risk_score: int = 0
    risk_reasoning: list[str] = Field(default_factory=list)
    semantic_changes: list[SemanticChange] = Field(default_factory=list)
    review_focus_score: int = 0
    review_focus_reasons: list[str] = Field(default_factory=list)
    analysis_issues: list[AnalysisIssue] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @classmethod
    def from_changed_file_context(
        cls,
        context: ChangedFileContext,
        *,
        facts,
        notes: list[str] | None = None,
    ) -> "ImpactAssessment":
        return cls(
            path=context.path,
            change_origin=context.changed_file.change_origin,
            dependencies=list(context.dependencies),
            dependents=list(context.dependents),
            prompt_skeleton=context.prompt_skeleton,
            compact_skeleton=context.compact_skeleton,
            analysis_mode=context.analysis_mode,
            file_role=facts.file_role,
            change_kind=facts.change_kind,
            is_behavioral=facts.is_behavioral,
            behavior_reasons=list(facts.behavior_reasons),
            related_changed_tests=list(facts.related_changed_tests),
            cluster_id=facts.cluster_id,
            cluster_members=list(facts.cluster_members),
            component_score=context.component_score,
            component_size=context.component_size,
            component_members=list(context.component_members),
            risk_flags=[],
            risk_score=0,
            risk_reasoning=[],
            semantic_changes=list(context.semantic_changes),
            review_focus_score=0,
            review_focus_reasons=[],
            analysis_issues=list(context.analysis_issues),
            notes=list(notes if notes is not None else context.notes),
        )

    def to_file_impact(self) -> FileImpact:
        return FileImpact(
            path=self.path,
            change_origin=self.change_origin,
            dependencies=list(self.dependencies),
            dependents=list(self.dependents),
            skeleton=self.prompt_skeleton,
            compact_skeleton=self.compact_skeleton,
            analysis_mode=self.analysis_mode,
            file_role=self.file_role,
            change_kind=self.change_kind,
            is_behavioral=self.is_behavioral,
            behavior_reasons=list(self.behavior_reasons),
            related_changed_tests=list(self.related_changed_tests),
            cluster_id=self.cluster_id,
            cluster_members=list(self.cluster_members),
            component_score=self.component_score,
            component_size=self.component_size,
            component_members=list(self.component_members),
            risk_flags=list(self.risk_flags),
            risk_score=self.risk_score,
            risk_reasoning=list(self.risk_reasoning),
            semantic_changes=list(self.semantic_changes),
            review_focus_score=self.review_focus_score,
            review_focus_reasons=list(self.review_focus_reasons),
            notes=list(self.notes),
        )


class NeighborAssessment(StrictBloomModel):
    path: str
    selection_reason: str
    relation: NeighborRelation
    dependencies: list[str] = Field(default_factory=list)
    dependents: list[str] = Field(default_factory=list)
    file_role: FileRole = GENERAL_SOURCE
    analysis_mode: AnalysisMode = "unknown"
    analysis_issues: list[AnalysisIssue] = Field(default_factory=list)
    rendered_context: str | None = None
    component_score: int | None = None
    risk_flags: list[str] = Field(default_factory=list)
    risk_score: int = 0
    risk_reasoning: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    def to_neighbor_context(self) -> NeighborContext:
        return NeighborContext(
            path=self.path,
            relation=self.relation,
            compact_skeleton=self.rendered_context,
            analysis_mode=self.analysis_mode,
            component_score=self.component_score,
            risk_flags=list(self.risk_flags),
            risk_score=self.risk_score,
            risk_reasoning=list(self.risk_reasoning),
            notes=list(self.notes),
        )
