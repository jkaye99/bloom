from __future__ import annotations

from pathlib import Path
from typing import Any

from .context_assembly import gather_rendered_context
from .graph_context import (
    MAX_NEIGHBORS,
    _HasNeighborFields,
    collect_neighbor_candidates,
    component_map,
    score_neighbor,
)
from .models import NeighborAssessment
from .scoring import risk_score_and_reasoning


def _prefix_notes(kind: str, notes: list[str]) -> list[str]:
    return [f"[{kind}] {note}" for note in notes]


def build_neighbor_assessments(
    repo_root: Path,
    impacts: list[_HasNeighborFields],
    *,
    graph: Any,
) -> list[NeighborAssessment]:
    impact_paths = [impact.path for impact in impacts]
    neighbor_relations = collect_neighbor_candidates(impact_paths, impacts)
    scored_neighbors: list[tuple[tuple[int, int, int], NeighborAssessment]] = []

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

        risk_score_value, risk_reasoning, risk_flags = risk_score_and_reasoning(
            path,
            deps,
            dependents,
            comp_score,
            comp_size,
        )

        scored_neighbors.append(
            (
                score_neighbor(relation, risk_score_value, comp_score),
                NeighborAssessment(
                    path=path,
                    selection_reason=relation,
                    relation=relation,
                    dependencies=deps,
                    dependents=dependents,
                    component_score=comp_score,
                    risk_flags=list(risk_flags),
                    risk_score=risk_score_value,
                    risk_reasoning=list(risk_reasoning),
                ),
            )
        )

    scored_neighbors.sort(key=lambda item: item[0])
    top_neighbors = [assessment for _, assessment in scored_neighbors[:MAX_NEIGHBORS]]

    neighbor_paths = [assessment.path for assessment in top_neighbors]
    rendered_by_path = gather_rendered_context(repo_root, neighbor_paths)

    assessments: list[NeighborAssessment] = []
    for assessment in top_neighbors:
        rendered = rendered_by_path.get(assessment.path)
        if rendered is None:
            assessments.append(
                assessment.model_copy(
                    update={
                        "rendered_context": None,
                        "analysis_mode": "unavailable",
                        "notes": ["[analysis] Analysis unavailable"],
                        "analysis_issues": [],
                    }
                )
            )
            continue

        assessments.append(
            assessment.model_copy(
                update={
                    "rendered_context": rendered.compact_skeleton,
                    "analysis_mode": rendered.analysis_mode,
                    "notes": _prefix_notes("analysis", rendered.notes),
                    "analysis_issues": list(rendered.analysis_issues),
                }
            )
        )

    return assessments
