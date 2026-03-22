from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from bloom.analysis.graph_context import (
    MAX_NEIGHBORS,
    build_dependency_graph,
    collect_neighbor_candidates,
    component_map,
    list_project_files,
    score_neighbor,
)


def test_max_neighbors_constant_is_expected() -> None:
    assert MAX_NEIGHBORS == 12


def test_list_project_files_splits_and_strips_lines(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.graph_context as graph_context_module

    def fake_list_project_files(repo_root: str):
        assert repo_root == str(tmp_path)
        return ("a.py\n\n  b.py  \n c.py \n", 3)

    monkeypatch.setattr(
        graph_context_module.lorekeeper,
        "list_project_files",
        fake_list_project_files,
    )

    files = list_project_files(tmp_path)

    assert files == ["a.py", "b.py", "c.py"]


def test_build_dependency_graph_delegates_to_lorekeeper(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.graph_context as graph_context_module

    fake_graph = object()

    def fake_build_dependency_graph(repo_root: str, files: list[str]):
        assert repo_root == str(tmp_path)
        assert files == ["a.py", "b.py"]
        return fake_graph

    monkeypatch.setattr(
        graph_context_module.lorekeeper,
        "build_dependency_graph",
        fake_build_dependency_graph,
    )

    graph = build_dependency_graph(tmp_path, ["a.py", "b.py"])

    assert graph is fake_graph


def test_component_map_builds_member_mapping_from_ranked_components() -> None:
    graph = SimpleNamespace(
        ranked_components=lambda limit: [
            SimpleNamespace(
                members=["a.py", "b.py"],
                score=7,
                size=2,
            ),
            SimpleNamespace(
                members=["c.py"],
                score=3,
                size=1,
            ),
        ]
    )

    mapping = component_map(graph)

    assert mapping == {
        "a.py": (7, 2, ["a.py", "b.py"]),
        "b.py": (7, 2, ["a.py", "b.py"]),
        "c.py": (3, 1, ["c.py"]),
    }


def test_component_map_returns_empty_on_ranked_components_exception() -> None:
    class BadGraph:
        def ranked_components(self, limit: int):
            raise RuntimeError("boom")

    mapping = component_map(BadGraph())

    assert mapping == {}


def test_collect_neighbor_candidates_prefers_stronger_relation_and_excludes_changed_paths() -> None:
    impacts = [
        SimpleNamespace(
            dependencies=["dep1.py", "shared.py", "changed.py"],
            dependents=["dependent1.py", "shared.py"],
            component_members=["component1.py", "shared.py", "changed.py"],
        ),
        SimpleNamespace(
            dependencies=["dep2.py", "shared.py"],
            dependents=["dependent2.py"],
            component_members=["component2.py"],
        ),
    ]

    relations = collect_neighbor_candidates(
        changed_paths=["changed.py"],
        impacts=impacts,
    )

    assert relations == {
        "dep1.py": "dependency",
        "shared.py": "same_component",
        "dependent1.py": "dependent",
        "component1.py": "same_component",
        "dep2.py": "dependency",
        "dependent2.py": "dependent",
        "component2.py": "same_component",
    }


def test_collect_neighbor_candidates_returns_empty_for_no_impacts() -> None:
    relations = collect_neighbor_candidates(
        changed_paths=["a.py"],
        impacts=[],
    )

    assert relations == {}


@pytest.mark.parametrize(
    ("relation", "risk_score", "component_score", "expected"),
    [
        ("same_component", 5, 7, (0, -5, -7)),
        ("dependent", 3, 4, (1, -3, -4)),
        ("dependency", 8, 2, (2, -8, -2)),
        ("unknown", 6, 9, (9, -6, -9)),
        ("dependency", 1, None, (2, -1, 0)),
    ],
)
def test_score_neighbor_orders_by_relation_then_risk_then_component(
    relation: str,
    risk_score: int,
    component_score: int | None,
    expected: tuple[int, int, int],
) -> None:
    assert score_neighbor(relation, risk_score, component_score) == expected
