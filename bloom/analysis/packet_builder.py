from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from bloom.models import (
    ChangedFile,
    FileImpact,
    LargeRefactorTriage,
    MemorySummary,
    NeighborContext,
    PacketProfile,
    ReviewPacket,
    SemanticChange,
)
from bloom.policy import ReviewPolicy
from bloom.roles import TEST_SUPPORT
from bloom.utils import LARGE_REFACTOR_REPRESENTATIVE_ROLES, dedupe_keep_order, make_entry_key

from . import lorekeeper_adapter
from .graph_context import (
    MAX_NEIGHBORS,
    build_dependency_graph,
    collect_neighbor_candidates,
    component_map,
    list_project_files,
    score_neighbor,
)
from .review_facts import ChangedTestContext, derive_file_role, derive_review_facts
from .scoring import (
    is_annotation_only_change,
    review_focus_score,
    risk_score_and_reasoning,
)
from .semantic_diff import semantic_changes
from .skeletons import (
    render_skeleton_compact,
    render_skeleton_prompt,
    status_notes_for_skeleton,
)


def _build_large_refactor_triage(impacts: list[FileImpact]) -> tuple[str, LargeRefactorTriage]:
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


def _all_changes_annotation_only(changes: list[SemanticChange]) -> bool:
    """Return True if every semantic change for a file is annotation-only."""
    if not changes:
        return False
    return all(is_annotation_only_change(change) for change in changes)


def _prefix_notes(kind: str, notes: list[str]) -> list[str]:
    return [f"[{kind}] {note}" for note in notes]


def _top_focus_summary(impacts: list[FileImpact]) -> str:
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


def _top_risk_summary(impacts: list[FileImpact]) -> str:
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


def _dedupe_notes(notes: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []

    for note in notes:
        if not note or note in seen:
            continue
        seen.add(note)
        deduped.append(note)

    return deduped


def _notes_by_path(gathered: lorekeeper_adapter.GatherResult) -> dict[str, list[str]]:
    notes: dict[str, list[str]] = defaultdict(list)

    for diagnostic in gathered.diagnostics:
        if diagnostic.path and diagnostic.message:
            notes[diagnostic.path].append(diagnostic.message)

    for failure in gathered.failed:
        if failure.path and failure.reason:
            notes[failure.path].append(failure.reason)

    return notes


def _render_gathered_files(
    gathered: lorekeeper_adapter.GatherResult,
) -> dict[str, tuple[str | None, str | None, list[str], str]]:
    rendered: dict[str, tuple[str | None, str | None, list[str], str]] = {}
    notes_lookup = _notes_by_path(gathered)

    for gathered_file in gathered.files:
        path = gathered_file.path
        content = gathered_file.content
        skeleton = gathered_file.skeleton

        notes = list(notes_lookup.get(path, []))

        if skeleton is not None and getattr(skeleton, "is_skeletonized", False):
            prompt = render_skeleton_prompt(skeleton)
            compact = render_skeleton_compact(skeleton)
            analysis_mode = "skeleton"
        else:
            prompt = content
            compact = content
            notes.extend(status_notes_for_skeleton(skeleton))
            analysis_mode = "raw_fallback" if content is not None else "unavailable"

        rendered[path] = (prompt, compact, _dedupe_notes(notes), analysis_mode)

    for failure in gathered.failed:
        if failure.path in rendered:
            continue

        rendered[failure.path] = (
            None,
            None,
            _dedupe_notes(list(notes_lookup.get(failure.path, []))),
            "unavailable",
        )

    return rendered


def _gather_rendered_context(
    repo_root: Path,
    paths: list[str],
) -> dict[str, tuple[str | None, str | None, list[str], str]]:
    if not paths:
        return {}

    try:
        gathered = lorekeeper_adapter.gather_files(repo_root, paths)
    except Exception as exc:
        return {
            path: (None, None, [f"Analysis gather failed: {exc}"], "unavailable")
            for path in paths
        }

    rendered = _render_gathered_files(gathered)

    for path in paths:
        rendered.setdefault(path, (None, None, ["Analysis unavailable"], "unavailable"))

    return rendered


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
    if policy is None:
        raise ValueError("build_review_packet() requires an explicit ReviewPolicy.")
    files = list_project_files(repo_root, analysis_config=analysis_config)
    graph = build_dependency_graph(repo_root, files, analysis_config=analysis_config)
    comps = {
        member: component
        for component in lorekeeper_adapter.ranked_components(graph, 200)
        for member in component.members
    }

    changed_paths = [cf.path for cf in changed_files]
    changed_rendered = _gather_rendered_context(repo_root, changed_paths)

    changed_paths_set = set(changed_paths)
    raw_contexts: list[dict[str, Any]] = []

    for cf in changed_files:
        path = cf.path
        skeleton, compact, gathered_notes, analysis_mode = changed_rendered.get(
            path,
            (None, None, ["Analysis unavailable"], "unavailable"),
        )
        notes = _prefix_notes("analysis", gathered_notes)

        try:
            deps = list(graph.dependencies_of(path))
        except Exception:
            deps = []

        try:
            dependents = list(graph.dependents_of(path))
        except Exception:
            dependents = []

        comp = comps.get(path)
        comp_score = comp.score if comp else None
        comp_size = comp.size if comp else None
        members = list(comp.members) if comp else [path]
        file_role = derive_file_role(path, policy)

        risk_score, risk_reasoning, risk_flags = risk_score_and_reasoning(
            path,
            deps,
            dependents,
            comp_score,
            comp_size,
            file_role=file_role,
        )

        changes = semantic_changes(repo_root, merge_base, cf, head_ref=head_ref)

        focus_score, focus_reasons = review_focus_score(
            path,
            changes,
            deps,
            dependents,
            comp_score,
            comp_size,
            cf.patch,
            file_role=file_role,
        )

        if cf.change_origin != "committed":
            notes.append(
                f"[context] Change origin is {cf.change_origin}; this may represent local work in progress."
            )

        updated_dependents = sorted(
            dependent for dependent in dependents if dependent in changed_paths_set
        )
        if updated_dependents:
            notes.append(
                f"[context] {len(updated_dependents)} dependent(s) also updated in this change set: "
                + ", ".join(updated_dependents)
                + "."
            )

        updated_dependencies = sorted(
            dependency for dependency in deps if dependency in changed_paths_set
        )
        if updated_dependencies:
            notes.append(
                f"[context] {len(updated_dependencies)} dependenc"
                + ("y" if len(updated_dependencies) == 1 else "ies")
                + " also updated in this change set: "
                + ", ".join(updated_dependencies)
                + "."
            )

        if _all_changes_annotation_only(changes):
            notes.append(
                "[counter-evidence] All structural changes are type annotation additions only — no behavioral change."
            )

        raw_contexts.append(
            {
                "changed_file": cf,
                "path": path,
                "dependencies": deps,
                "dependents": dependents,
                "skeleton": skeleton,
                "compact_skeleton": compact,
                "analysis_mode": analysis_mode,
                "component_score": comp_score,
                "component_size": comp_size,
                "component_members": members,
                "file_role": file_role,
                "risk_flags": risk_flags,
                "risk_score": risk_score,
                "risk_reasoning": risk_reasoning,
                "semantic_changes": changes,
                "review_focus_score": focus_score,
                "review_focus_reasons": focus_reasons,
                "notes": notes,
            }
        )

    changed_test_contexts: dict[tuple[str, str], ChangedTestContext] = {
        make_entry_key(context["path"], context["changed_file"].change_origin): ChangedTestContext(
            path=context["path"],
            dependencies=tuple(context["dependencies"]),
            dependents=tuple(context["dependents"]),
        )
        for context in raw_contexts
        if context["file_role"] == TEST_SUPPORT
    }

    impacts: list[FileImpact] = []
    for context in raw_contexts:
        changed_file = context["changed_file"]
        notes = list(context["notes"])

        facts = derive_review_facts(
            path=context["path"],
            status=changed_file.status,
            semantic_changes=context["semantic_changes"],
            dependencies=context["dependencies"],
            dependents=context["dependents"],
            cluster_members=context["component_members"],
            changed_test_contexts=changed_test_contexts,
            policy=policy,
        )

        if facts.related_changed_tests:
            notes.append(
                "[context] Related changed tests: "
                + ", ".join(facts.related_changed_tests)
                + "."
            )

        impacts.append(
            FileImpact(
                path=context["path"],
                change_origin=changed_file.change_origin,
                dependencies=context["dependencies"],
                dependents=context["dependents"],
                skeleton=context["skeleton"],
                compact_skeleton=context["compact_skeleton"],
                analysis_mode=context["analysis_mode"],
                file_role=facts.file_role,
                change_kind=facts.change_kind,
                is_behavioral=facts.is_behavioral,
                behavior_reasons=facts.behavior_reasons,
                related_changed_tests=facts.related_changed_tests,
                cluster_id=facts.cluster_id,
                cluster_members=facts.cluster_members,
                component_score=context["component_score"],
                component_size=context["component_size"],
                component_members=context["component_members"],
                risk_flags=context["risk_flags"],
                risk_score=context["risk_score"],
                risk_reasoning=context["risk_reasoning"],
                semantic_changes=context["semantic_changes"],
                review_focus_score=context["review_focus_score"],
                review_focus_reasons=context["review_focus_reasons"],
                notes=_dedupe_notes(notes),
            )
        )

    impact_paths = [impact.path for impact in impacts]
    neighbor_relations = collect_neighbor_candidates(impact_paths, impacts)

    neighbors: list[NeighborContext] = []
    scored_neighbors = []

    comp_lookup = component_map(graph)

    for path, relation in neighbor_relations.items():
        comp_info = comp_lookup.get(path)
        comp_score = comp_info[0] if comp_info else None
        comp_size = comp_info[1] if comp_info else None

        try:
            deps = list(graph.dependencies_of(path))
        except Exception:
            deps = []

        try:
            dependents = list(graph.dependents_of(path))
        except Exception:
            dependents = []

        risk_score, risk_reasoning, risk_flags = risk_score_and_reasoning(
            path,
            deps,
            dependents,
            comp_score,
            comp_size,
        )

        scored_neighbors.append(
            (
                score_neighbor(relation, risk_score, comp_score),
                path,
                relation,
                risk_score,
                risk_reasoning,
                risk_flags,
                comp_score,
            )
        )

    scored_neighbors.sort(key=lambda x: x[0])

    top_neighbors = scored_neighbors[:MAX_NEIGHBORS]
    neighbor_paths = [path for _, path, *_ in top_neighbors]
    neighbor_rendered = _gather_rendered_context(repo_root, neighbor_paths)

    for _, path, relation, risk_score, risk_reasoning, risk_flags, comp_score in top_neighbors:
        _full, compact, raw_notes, analysis_mode = neighbor_rendered.get(
            path,
            (None, None, ["Analysis unavailable"], "unavailable"),
        )
        neighbors.append(
            NeighborContext(
                path=path,
                relation=relation,
                compact_skeleton=compact,
                analysis_mode=analysis_mode,
                component_score=comp_score,
                risk_flags=risk_flags,
                risk_score=risk_score,
                risk_reasoning=risk_reasoning,
                notes=_prefix_notes("analysis", raw_notes),
            )
        )

    origin_counts: dict[str, int] = {}
    for cf in changed_files:
        origin_counts[cf.change_origin] = origin_counts.get(cf.change_origin, 0) + 1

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
    files_with_related_changed_tests = sum(
        1 for impact in impacts if impact.related_changed_tests
    )
    files_with_notes = sum(1 for impact in impacts if impact.notes)

    triage_mode, large_refactor = _build_large_refactor_triage(impacts)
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

    summary = (
        f"{len(impacts)} changed file entries analyzed in mode '{review_mode}' with packet profile '{packet_profile}'. "
        f"Origins: {origin_summary}. "
        f"Changed-file analysis modes: {analysis_mode_summary}. "
        f"Roles touched: {role_summary}. "
        + triage_summary
        + f"{files_with_semantic_changes} files with semantic changes, "
        f"{files_with_decorator_changes} with decorator changes, "
        f"{behavioral_impacts} classified as behavior-bearing, "
        f"{files_with_related_changed_tests} linked to changed tests, "
        f"{files_with_notes} with analysis notes. "
        f"{len(neighbors)} neighboring files included as compact context. "
        f"Highest-focus entries: {_top_focus_summary(impacts)}. "
        f"Highest-risk entries: {_top_risk_summary(impacts)}."
    )

    return ReviewPacket(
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
        summary=summary,
    )
