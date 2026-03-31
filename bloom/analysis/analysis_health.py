from __future__ import annotations

from collections import Counter

from bloom.models import AnalysisHealth

from .models import ImpactAssessment, NeighborAssessment


_SUMMARY_WARN_UNAVAILABLE_THRESHOLD = 2
_INLINE_UNSAFE_UNAVAILABLE_THRESHOLD = 2
_WARNING_DEGRADED_SHARE_THRESHOLD = 0.5
_SUMMARY_WARN_MIN_DEGRADED_COUNT = 2
_INLINE_UNSAFE_MIN_DEGRADED_COUNT = 2
_TOP_PRIORITY_SAMPLE_SIZE = 3


def _is_degraded_mode(mode: str) -> bool:
    return mode in {"raw_fallback", "unavailable"}


def _count_issue_dimensions(
    *,
    impacts: list[ImpactAssessment],
    neighbors: list[NeighborAssessment],
) -> tuple[dict[str, int], dict[str, int]]:
    code_counts: Counter[str] = Counter()
    stage_counts: Counter[str] = Counter()

    for entry in [*impacts, *neighbors]:
        for issue in entry.analysis_issues:
            code_counts[issue.code] += 1
            stage_counts[issue.stage] += 1

    return dict(sorted(code_counts.items())), dict(sorted(stage_counts.items()))


def _is_priority_candidate(impact: ImpactAssessment) -> bool:
    return impact.review_focus_score >= 5 or impact.risk_score >= 5


def _top_priority_impacts(impacts: list[ImpactAssessment]) -> list[ImpactAssessment]:
    return [
        impact
        for impact in sorted(
            impacts,
            key=lambda impact: (
                -impact.review_focus_score,
                -impact.risk_score,
                impact.path,
                impact.change_origin,
            ),
        )[:_TOP_PRIORITY_SAMPLE_SIZE]
        if _is_priority_candidate(impact)
    ]


def _build_summary_warning(
    *,
    changed_file_count: int,
    degraded_changed_file_count: int,
    unavailable_changed_file_count: int,
    degraded_top_priority: list[str],
) -> str | None:
    if changed_file_count <= 0:
        return None

    degraded_share = degraded_changed_file_count / changed_file_count
    warning_parts: list[str] = []

    if unavailable_changed_file_count >= _SUMMARY_WARN_UNAVAILABLE_THRESHOLD:
        warning_parts.append(
            f"{unavailable_changed_file_count} changed file(s) had unavailable analysis"
        )

    if (
        degraded_changed_file_count >= _SUMMARY_WARN_MIN_DEGRADED_COUNT
        and degraded_share >= _WARNING_DEGRADED_SHARE_THRESHOLD
    ):
        warning_parts.append(
            f"{degraded_changed_file_count} of {changed_file_count} changed file(s) ran in degraded analysis modes"
        )

    if degraded_top_priority:
        warning_parts.append(
            "top-priority changed files were degraded: " + ", ".join(degraded_top_priority)
        )

    if not warning_parts:
        return None

    return "; ".join(warning_parts) + "."


def build_analysis_health(
    impacts: list[ImpactAssessment],
    neighbors: list[NeighborAssessment],
) -> AnalysisHealth:
    changed_file_count = len(impacts)
    neighbor_file_count = len(neighbors)

    degraded_changed_file_count = sum(
        1 for impact in impacts if _is_degraded_mode(impact.analysis_mode)
    )
    degraded_neighbor_file_count = sum(
        1 for neighbor in neighbors if _is_degraded_mode(neighbor.analysis_mode)
    )

    raw_fallback_count = sum(
        1
        for entry in [*impacts, *neighbors]
        if entry.analysis_mode == "raw_fallback"
    )
    unavailable_count = sum(
        1
        for entry in [*impacts, *neighbors]
        if entry.analysis_mode == "unavailable"
    )
    unavailable_changed_file_count = sum(
        1 for impact in impacts if impact.analysis_mode == "unavailable"
    )

    issue_counts_by_code, issue_counts_by_stage = _count_issue_dimensions(
        impacts=impacts,
        neighbors=neighbors,
    )

    degraded_top_priority = [
        impact.path
        for impact in _top_priority_impacts(impacts)
        if _is_degraded_mode(impact.analysis_mode)
    ]

    summary_warning = _build_summary_warning(
        changed_file_count=changed_file_count,
        degraded_changed_file_count=degraded_changed_file_count,
        unavailable_changed_file_count=unavailable_changed_file_count,
        degraded_top_priority=degraded_top_priority,
    )

    degraded_share = (
        degraded_changed_file_count / changed_file_count if changed_file_count > 0 else 0.0
    )

    inline_comment_safe = not (
        unavailable_changed_file_count >= _INLINE_UNSAFE_UNAVAILABLE_THRESHOLD
        or (
            degraded_changed_file_count >= _INLINE_UNSAFE_MIN_DEGRADED_COUNT
            and degraded_share >= _WARNING_DEGRADED_SHARE_THRESHOLD
        )
        or bool(degraded_top_priority)
    )

    return AnalysisHealth(
        changed_file_count=changed_file_count,
        neighbor_file_count=neighbor_file_count,
        degraded_changed_file_count=degraded_changed_file_count,
        degraded_neighbor_file_count=degraded_neighbor_file_count,
        raw_fallback_count=raw_fallback_count,
        unavailable_count=unavailable_count,
        unavailable_changed_file_count=unavailable_changed_file_count,
        issue_counts_by_code=issue_counts_by_code,
        issue_counts_by_stage=issue_counts_by_stage,
        inline_comment_safe=inline_comment_safe,
        summary_warning=summary_warning,
    )
