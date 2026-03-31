from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from .analysis.models import AnalysisIssue, ChangedFileContext, ImpactAssessment, NeighborAssessment
from .models import AnalysisHealth, ChangeOrigin, MemoryUpdatePolicy, ReviewPacket, ScoutResult
from .priorities import ordered_priority_entries, scholar_priority_entries
from .schema import StrictBloomModel

if TYPE_CHECKING:
    from .app import ReviewRun


PublishRecommendation = Literal["inline_comments", "summary_only"]
PrioritySource = Literal["scout_output", "packet_fallback"]
PriorityStage = Literal["scout", "scholar"]


class PublishSafetyHook(StrictBloomModel):
    inline_comment_safe: bool = True
    recommended_publishing_mode: PublishRecommendation = "inline_comments"
    guidance: str


class PrioritySelectionReason(StrictBloomModel):
    stage: PriorityStage
    path: str
    change_origin: ChangeOrigin
    source: PrioritySource
    reason: str


class ReviewTraceMeta(StrictBloomModel):
    stage_timings: dict[str, float]
    analysis_health: AnalysisHealth
    publish_safety: PublishSafetyHook
    memory_update_policy: MemoryUpdatePolicy


class ReviewTraceArtifact(StrictBloomModel):
    meta: ReviewTraceMeta
    changed_file_contexts: list[ChangedFileContext]
    impact_assessments: list[ImpactAssessment]
    neighbor_assessments: list[NeighborAssessment]
    analysis_issues: list[AnalysisIssue]
    priority_selection_reasons: list[PrioritySelectionReason]


def publish_safety_hook(analysis_health: AnalysisHealth) -> PublishSafetyHook:
    if analysis_health.inline_comment_safe:
        return PublishSafetyHook(
            inline_comment_safe=True,
            recommended_publishing_mode="inline_comments",
            guidance="Analysis fidelity is acceptable for future inline comments.",
        )

    return PublishSafetyHook(
        inline_comment_safe=False,
        recommended_publishing_mode="summary_only",
        guidance="Analysis degradation is too severe for future inline comments; publish a summary note only.",
    )


def _aggregate_analysis_issues(
    changed_file_contexts: list[ChangedFileContext],
    neighbor_assessments: list[NeighborAssessment],
) -> list[AnalysisIssue]:
    issues: list[AnalysisIssue] = []
    for context in changed_file_contexts:
        issues.extend(context.analysis_issues)
    for neighbor in neighbor_assessments:
        issues.extend(neighbor.analysis_issues)
    return issues


def _priority_selection_reasons(
    packet: ReviewPacket,
    scout_result: ScoutResult,
) -> list[PrioritySelectionReason]:
    scout_reason_lookup = {
        (item.path, item.change_origin): item.reason.strip()
        for item in scout_result.priority_files
        if item.path and item.change_origin and item.reason.strip()
    }

    ordered = ordered_priority_entries(packet, scout_result)
    scholar = scholar_priority_entries(ordered)

    results: list[PrioritySelectionReason] = []

    for path, change_origin in ordered:
        entry = (path, change_origin)
        source: PrioritySource = "scout_output" if entry in scout_reason_lookup else "packet_fallback"
        reason = scout_reason_lookup.get(entry, "Default packet priority selection.")
        results.append(
            PrioritySelectionReason(
                stage="scout",
                path=path,
                change_origin=change_origin,
                source=source,
                reason=reason,
            )
        )

    for path, change_origin in scholar:
        entry = (path, change_origin)
        source: PrioritySource = "scout_output" if entry in scout_reason_lookup else "packet_fallback"
        base_reason = scout_reason_lookup.get(entry)
        reason = (
            f"Selected for scholar analysis after scout prioritization: {base_reason}"
            if base_reason
            else "Selected for scholar analysis from packet fallback priorities."
        )
        results.append(
            PrioritySelectionReason(
                stage="scholar",
                path=path,
                change_origin=change_origin,
                source=source,
                reason=reason,
            )
        )

    return results


def build_review_trace_artifact(run: ReviewRun) -> ReviewTraceArtifact:
    analysis_run = run.analysis_run
    analysis_health = analysis_run.analysis_health

    return ReviewTraceArtifact(
        meta=ReviewTraceMeta(
            stage_timings=dict(run.stage_timings),
            analysis_health=analysis_health,
            publish_safety=publish_safety_hook(analysis_health),
            memory_update_policy=run.memory_update_policy,
        ),
        changed_file_contexts=list(analysis_run.changed_file_contexts),
        impact_assessments=list(analysis_run.impact_assessments),
        neighbor_assessments=list(analysis_run.neighbor_assessments),
        analysis_issues=_aggregate_analysis_issues(
            analysis_run.changed_file_contexts,
            analysis_run.neighbor_assessments,
        ),
        priority_selection_reasons=_priority_selection_reasons(run.packet, run.scout_result),
    )
