from __future__ import annotations

from pathlib import Path

from bloom.models import ChangedFile, FileImpact, NeighborContext, ReviewPacket

from .graph_context import (
    MAX_NEIGHBORS,
    build_dependency_graph,
    collect_neighbor_candidates,
    component_map,
    list_project_files,
    score_neighbor,
)
from .scoring import review_focus_score, risk_score_and_reasoning
from .semantic_diff import semantic_changes
from .skeletons import safe_skeleton


def build_review_packet(
    repo_root: Path,
    base_ref: str,
    merge_base: str,
    changed_files: list[ChangedFile],
    *,
    review_mode: str,
    architectural_memory: dict,
) -> ReviewPacket:
    files = list_project_files(repo_root)
    graph = build_dependency_graph(repo_root, files)
    comps = {m: c for c in graph.ranked_components(200) for m in c.members}

    impacts: list[FileImpact] = []

    for cf in changed_files:
        path = cf.path
        skeleton, compact, notes = safe_skeleton(repo_root, path)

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
        members = list(comp.members) if comp else []

        risk_score, risk_reasoning, risk_flags = risk_score_and_reasoning(
            path,
            deps,
            dependents,
            comp_score,
            comp_size,
        )

        changes = semantic_changes(repo_root, merge_base, cf)

        focus_score, focus_reasons = review_focus_score(
            path,
            changes,
            deps,
            dependents,
            comp_score,
            comp_size,
            cf.patch,
        )

        if cf.change_origin != "committed":
            notes.append(
                f"Change origin is {cf.change_origin}; this may represent local work in progress."
            )

        if cf.old_path and cf.old_path != cf.path:
            notes.append(f"Path changed from {cf.old_path} to {cf.path}.")

        impacts.append(
            FileImpact(
                path=path,
                change_origin=cf.change_origin,
                dependencies=deps,
                dependents=dependents,
                skeleton=skeleton,
                compact_skeleton=compact,
                component_score=comp_score,
                component_size=comp_size,
                component_members=members,
                risk_flags=risk_flags,
                risk_score=risk_score,
                risk_reasoning=risk_reasoning,
                semantic_changes=changes,
                review_focus_score=focus_score,
                review_focus_reasons=focus_reasons,
                notes=notes,
            )
        )

    changed_paths = [impact.path for impact in impacts]
    neighbor_relations = collect_neighbor_candidates(changed_paths, impacts)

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

    for _, path, relation, risk_score, risk_reasoning, risk_flags, comp_score in scored_neighbors[:MAX_NEIGHBORS]:
        _full, compact, notes = safe_skeleton(repo_root, path)
        neighbors.append(
            NeighborContext(
                path=path,
                relation=relation,
                compact_skeleton=compact,
                component_score=comp_score,
                risk_flags=risk_flags,
                risk_score=risk_score,
                risk_reasoning=risk_reasoning,
                notes=notes,
            )
        )

    origin_counts: dict[str, int] = {}
    for cf in changed_files:
        origin_counts[cf.change_origin] = origin_counts.get(cf.change_origin, 0) + 1

    origin_summary = ", ".join(
        f"{origin}={count}" for origin, count in sorted(origin_counts.items())
    ) or "none"

    impacts_sorted = sorted(
        impacts,
        key=lambda x: (-x.review_focus_score, -x.risk_score, x.path, x.change_origin),
    )

    top_focus = ", ".join(
        f"{impact.path} [{impact.change_origin}] (focus={impact.review_focus_score})"
        for impact in impacts_sorted[:3]
    ) or "none"

    summary = (
        f"{len(impacts)} changed file entries analyzed in mode '{review_mode}'. "
        f"Origins: {origin_summary}. "
        f"{len(neighbors)} neighboring files included as compact context. "
        f"Highest-focus entries: {top_focus}."
    )

    return ReviewPacket(
        repo_root=str(repo_root),
        base_ref=base_ref,
        merge_base=merge_base,
        review_mode=review_mode,
        architectural_memory=architectural_memory,
        changed_files=changed_files,
        impacts=impacts,
        neighbors=neighbors,
        summary=summary,
    )
