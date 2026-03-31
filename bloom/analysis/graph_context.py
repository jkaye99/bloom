from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any, Protocol

from . import lorekeeper_adapter


class _HasNeighborFields(Protocol):
    dependencies: list[str]
    dependents: list[str]
    cluster_members: list[str]


MAX_NEIGHBORS = 12

_RELATION_PRIORITY = {
    "same_component": 0,
    "dependent": 1,
    "dependency": 2,
}


def list_project_files(
    repo_root: Path,
    analysis_config: Any | None = None,
) -> list[str]:
    try:
        return lorekeeper_adapter.list_project_files(
            repo_root,
            analysis_config=analysis_config,
        )
    except Exception:
        return []


def build_dependency_graph(
    repo_root: Path,
    files: list[str],
    analysis_config: Any | None = None,
) -> Any:
    return lorekeeper_adapter.build_dependency_graph(
        repo_root,
        files,
        analysis_config=analysis_config,
    )


def component_map(graph: Any) -> dict[str, tuple[int, int, list[str]]]:
    mapping: dict[str, tuple[int, int, list[str]]] = {}

    try:
        components = lorekeeper_adapter.ranked_components(graph, 200)
    except Exception:
        return mapping

    for component in components:
        for member in component.members:
            mapping[member] = (component.score, component.size, component.members)

    return mapping


def _prefer_relation(current: str | None, candidate: str) -> str:
    if current is None:
        return candidate

    current_priority = _RELATION_PRIORITY.get(current, 9)
    candidate_priority = _RELATION_PRIORITY.get(candidate, 9)
    return candidate if candidate_priority < current_priority else current


def _add_relation(
    relations: dict[str, str],
    path: str,
    relation: str,
    *,
    changed_set: set[str],
) -> None:
    if path in changed_set:
        return

    relations[path] = _prefer_relation(relations.get(path), relation)


def collect_neighbor_candidates(
    changed_paths: list[str],
    impacts: Iterable[_HasNeighborFields],
) -> dict[str, str]:
    relations: dict[str, str] = {}
    changed_set = set(changed_paths)

    for impact in impacts:
        for dep in impact.dependencies:
            _add_relation(relations, dep, "dependency", changed_set=changed_set)

        for dependent in impact.dependents:
            _add_relation(relations, dependent, "dependent", changed_set=changed_set)

        members = impact.cluster_members
        for member in members:
            _add_relation(relations, member, "same_component", changed_set=changed_set)

    return relations


def score_neighbor(
    relation: str,
    risk_score: int,
    component_score: int | None,
) -> tuple[int, int, int]:
    relation_priority = _RELATION_PRIORITY.get(relation, 9)

    return (
        relation_priority,
        -risk_score,
        -(component_score or 0),
    )
