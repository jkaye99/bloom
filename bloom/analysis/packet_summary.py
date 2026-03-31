from __future__ import annotations

from collections import Counter

from bloom.models import AnalysisHealth, FileImpact, LargeRefactorTriage, PacketProfile
from bloom.utils import LARGE_REFACTOR_REPRESENTATIVE_ROLES, dedupe_keep_order


def build_large_refactor_triage(impacts: list[FileImpact]) -> tuple[str, LargeRefactorTriage]:
    changed_file_count = len(impacts)
    role_buckets_touched = dedupe_keep_order([impact.file_role for impact in impacts])
    distinct_role_count = len(role_buckets_touched)
    distinct_cluster_count = len({impact.cluster_id for impact in impacts if impact.cluster_id})
    behavioral_file_count = sum(1 for impact in impacts if impact.is_behavioral)

    reasons: list[str] = []
    if changed_file_count >= 8:
        reasons.append(f"{changed_file_count} changed file entries exceed the broad-refactor threshold.")
    if distinct_role_count >= 4:
        reasons.append(f"{distinct_role_count} review role buckets are touched.")
    if distinct_cluster_count >= 3:
        reasons.append(f"{distinct_cluster_count} logical change clusters are present.")
    if behavioral_file_count >= 3:
        reasons.append(f"{behavioral_file_count} changed files are classified as behavior-bearing.")

    enabled = (
        changed_file_count >= 8
        and sum(
            [
                1 if distinct_role_count >= 4 else 0,
                1 if distinct_cluster_count >= 3 else 0,
                1 if behavioral_file_count >= 3 else 0,
            ]
        ) >= 2
    )

    representative_roles = [
        role
        for role in LARGE_REFACTOR_REPRESENTATIVE_ROLES
        if role in set(role_buckets_touched)
    ]

    triage = LargeRefactorTriage(
        enabled=enabled,
        changed_file_count=changed_file_count,
        distinct_role_count=distinct_role_count,
        distinct_cluster_count=distinct_cluster_count,
        behavioral_file_count=behavioral_file_count,
        role_buckets_touched=role_buckets_touched,
        representative_roles=representative_roles,
        reasons=reasons if enabled else [],
    )

    return ("large_refactor" if enabled else "standard", triage)


def top_focus_summary(impacts: list[FileImpact]) -> str:
    impacts_sorted = sorted(
        impacts,
        key=lambda impact: (
            -impact.review_focus_score,
            -impact.risk_score,
            impact.path,
            impact.change_origin,
        ),
    )

    return ", ".join(
        f"{impact.path} [{impact.change_origin}] (focus={impact.review_focus_score})"
        for impact in impacts_sorted[:3]
    ) or "none"


def top_risk_summary(impacts: list[FileImpact]) -> str:
    impacts_sorted = sorted(
        impacts,
        key=lambda impact: (
            -impact.risk_score,
            -impact.review_focus_score,
            impact.path,
            impact.change_origin,
        ),
    )

    return ", ".join(
        f"{impact.path} [{impact.change_origin}] (risk={impact.risk_score})"
        for impact in impacts_sorted[:3]
    ) or "none"


def _analysis_health_note(analysis_health: AnalysisHealth | None) -> str:
    if analysis_health is None:
        return ""
    if analysis_health.summary_warning:
        return f"Analysis warning: {analysis_health.summary_warning} "
    if analysis_health.unavailable_changed_file_count == 1:
        return "Analysis note: 1 changed file had unavailable analysis. "
    return ""


def build_packet_summary(
    impacts: list[FileImpact],
    neighbors: list[object],
    *,
    review_mode: str,
    packet_profile: PacketProfile,
    analysis_health: AnalysisHealth | None = None,
) -> tuple[str, str, LargeRefactorTriage]:
    origin_counts: dict[str, int] = {}
    for impact in impacts:
        origin_counts[impact.change_origin] = origin_counts.get(impact.change_origin, 0) + 1

    analysis_mode_counts = Counter(impact.analysis_mode for impact in impacts)
    role_counts = Counter(impact.file_role for impact in impacts)

    origin_summary = ", ".join(
        f"{origin}={count}" for origin, count in sorted(origin_counts.items())
    ) or "none"

    analysis_mode_summary = ", ".join(
        f"{mode}={analysis_mode_counts.get(mode, 0)}"
        for mode in ("skeleton", "raw_fallback", "unavailable")
    )

    role_summary = ", ".join(
        f"{role}={count}"
        for role, count in sorted(role_counts.items())
    ) or "none"

    files_with_semantic_changes = sum(1 for impact in impacts if impact.semantic_changes)
    files_with_decorator_changes = sum(
        1
        for impact in impacts
        if any(
            change.kind in {"decorator_added", "decorator_removed", "decorator_changed"}
            for change in impact.semantic_changes
        )
    )
    behavioral_impacts = sum(1 for impact in impacts if impact.is_behavioral)
    files_with_related_changed_tests = sum(1 for impact in impacts if impact.related_changed_tests)
    files_with_notes = sum(1 for impact in impacts if impact.notes)

    triage_mode, large_refactor = build_large_refactor_triage(impacts)
    if large_refactor.enabled:
        triage_summary = (
            "Large-refactor triage is active: "
            + "; ".join(large_refactor.reasons)
            + ". Representative roles: "
            + ", ".join(large_refactor.representative_roles)
            + ". "
        )
    else:
        triage_summary = "Large-refactor triage is not active. "

    analysis_health_summary = _analysis_health_note(analysis_health)

    summary = (
        f"{len(impacts)} changed file entries analyzed in mode '{review_mode}' with packet profile '{packet_profile}'. "
        f"Origins: {origin_summary}. "
        f"Changed-file analysis modes: {analysis_mode_summary}. "
        + analysis_health_summary
        + f"Roles touched: {role_summary}. "
        + triage_summary
        + f"{files_with_semantic_changes} files with semantic changes, "
        f"{files_with_decorator_changes} with decorator changes, "
        f"{behavioral_impacts} classified as behavior-bearing, "
        f"{files_with_related_changed_tests} linked to changed tests, "
        f"{files_with_notes} with analysis notes. "
        f"{len(neighbors)} neighboring files included as compact context. "
        f"Highest-focus entries: {top_focus_summary(impacts)}. "
        f"Highest-risk entries: {top_risk_summary(impacts)}."
    )

    return summary, triage_mode, large_refactor
