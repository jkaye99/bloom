from __future__ import annotations

import lorekeeper


MAX_NEIGHBORS = 12


def list_project_files(repo_root) -> list[str]:
    listing, _ = lorekeeper.list_project_files(str(repo_root))
    return [line.strip() for line in listing.splitlines() if line.strip()]


def build_dependency_graph(repo_root, files):
    return lorekeeper.build_dependency_graph(str(repo_root), files)


def component_map(graph) -> dict[str, tuple[int, int, list[str]]]:
    mapping: dict[str, tuple[int, int, list[str]]] = {}

    try:
        components = graph.ranked_components(200)
    except Exception:
        return mapping

    for component in components:
        members = list(component.members)
        score = int(component.score)
        size = int(component.size)
        for member in members:
            mapping[member] = (score, size, members)

    return mapping


def collect_neighbor_candidates(
    changed_paths: list[str],
    impacts,
) -> dict[str, str]:
    relations: dict[str, str] = {}
    changed_set = set(changed_paths)

    for impact in impacts:
        for dep in impact.dependencies:
            if dep not in changed_set:
                relations.setdefault(dep, "dependency")

        for dependent in impact.dependents:
            if dependent not in changed_set:
                relations.setdefault(dependent, "dependent")

        for member in impact.component_members:
            if member not in changed_set:
                relations.setdefault(member, "same_component")

    return relations


def score_neighbor(
    relation: str,
    risk_score: int,
    component_score: int | None,
) -> tuple[int, int, int]:
    relation_priority = {
        "same_component": 0,
        "dependent": 1,
        "dependency": 2,
    }.get(relation, 9)

    return (
        relation_priority,
        -risk_score,
        -(component_score or 0),
    )
