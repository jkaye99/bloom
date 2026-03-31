from __future__ import annotations

from pathlib import Path
from typing import Any

from bloom.models import ChangedFile, MemorySummary, PacketProfile, ReviewPacket
from bloom.policy import ReviewPolicy

from .analysis_health import build_analysis_health
from .context_assembly import assemble_changed_file_contexts
from .graph_context import build_dependency_graph, list_project_files
from .impact_builder import build_changed_test_context_map, build_impact_assessments
from .neighbor_selection import build_neighbor_assessments
from .packet_summary import build_packet_summary
from .pipeline import AnalysisRun


def build_analysis_run(
    repo_root: Path,
    base_ref: str,
    merge_base: str,
    changed_files: list[ChangedFile],
    *,
    head_ref: str = "HEAD",
    review_mode: str,
    packet_profile: PacketProfile = "standard",
    architectural_memory: MemorySummary,
    analysis_config: Any | None = None,
    policy: ReviewPolicy | None = None,
) -> AnalysisRun:
    if policy is None:
        raise ValueError("build_analysis_run() requires an explicit ReviewPolicy.")

    files = list_project_files(repo_root, analysis_config=analysis_config)
    graph = build_dependency_graph(repo_root, files, analysis_config=analysis_config)

    changed_file_contexts = assemble_changed_file_contexts(
        repo_root,
        merge_base,
        changed_files,
        head_ref=head_ref,
        graph=graph,
        policy=policy,
    )
    changed_test_contexts = build_changed_test_context_map(changed_file_contexts)
    impact_assessments = build_impact_assessments(
        changed_file_contexts,
        policy=policy,
        changed_test_contexts=changed_test_contexts,
    )
    impacts = [assessment.to_file_impact() for assessment in impact_assessments]

    neighbor_assessments = build_neighbor_assessments(
        repo_root,
        impacts,
        graph=graph,
    )
    neighbors = [assessment.to_neighbor_context() for assessment in neighbor_assessments]

    analysis_health = build_analysis_health(impact_assessments, neighbor_assessments)
    summary, triage_mode, large_refactor = build_packet_summary(
        impacts,
        neighbors,
        review_mode=review_mode,
        packet_profile=packet_profile,
        analysis_health=analysis_health,
    )

    packet = ReviewPacket(
        repo_root=str(repo_root),
        base_ref=base_ref,
        merge_base=merge_base,
        review_mode=review_mode,
        packet_profile=packet_profile,
        triage_mode=triage_mode,
        large_refactor=large_refactor,
        architectural_memory=architectural_memory,
        changed_files=changed_files,
        impacts=impacts,
        neighbors=neighbors,
        analysis_health=analysis_health,
        summary=summary,
    )

    return AnalysisRun(
        changed_file_contexts=changed_file_contexts,
        changed_test_contexts=changed_test_contexts,
        impact_assessments=impact_assessments,
        neighbor_assessments=neighbor_assessments,
        analysis_health=analysis_health,
        summary=summary,
        triage_mode=triage_mode,
        large_refactor=large_refactor,
        packet=packet,
    )


def build_review_packet(
    repo_root: Path,
    base_ref: str,
    merge_base: str,
    changed_files: list[ChangedFile],
    *,
    head_ref: str = "HEAD",
    review_mode: str,
    packet_profile: PacketProfile = "standard",
    architectural_memory: MemorySummary,
    analysis_config: Any | None = None,
    policy: ReviewPolicy | None = None,
) -> ReviewPacket:
    return build_analysis_run(
        repo_root=repo_root,
        base_ref=base_ref,
        merge_base=merge_base,
        changed_files=changed_files,
        head_ref=head_ref,
        review_mode=review_mode,
        packet_profile=packet_profile,
        architectural_memory=architectural_memory,
        analysis_config=analysis_config,
        policy=policy,
    ).packet
