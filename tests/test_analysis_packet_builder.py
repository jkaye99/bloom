from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from bloom.analysis.packet_builder import build_review_packet
from bloom.models import ChangedFile, SemanticChange


class FakeGraph:
    def __init__(
        self,
        *,
        dependencies: dict[str, list[str]] | None = None,
        dependents: dict[str, list[str]] | None = None,
        components: list[object] | None = None,
        fail_dependencies_for: set[str] | None = None,
        fail_dependents_for: set[str] | None = None,
    ) -> None:
        self._dependencies = dependencies or {}
        self._dependents = dependents or {}
        self._components = components or []
        self._fail_dependencies_for = fail_dependencies_for or set()
        self._fail_dependents_for = fail_dependents_for or set()

    def ranked_components(self, limit: int):
        return self._components

    def dependencies_of(self, path: str):
        if path in self._fail_dependencies_for:
            raise RuntimeError(f"dependency lookup failed for {path}")
        return self._dependencies.get(path, [])

    def dependents_of(self, path: str):
        if path in self._fail_dependents_for:
            raise RuntimeError(f"dependent lookup failed for {path}")
        return self._dependents.get(path, [])


def make_changed(
    *,
    path: str,
    status: str = "M",
    patch: str | None = None,
    change_origin: str = "committed",
    old_path: str | None = None,
) -> ChangedFile:
    return ChangedFile(
        path=path,
        status=status,
        patch=patch,
        change_origin=change_origin,
        old_path=old_path,
    )


def test_build_review_packet_builds_impacts_neighbors_and_summary(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    changed_files = [
        make_changed(
            path="bloom/app.py",
            patch="patch-app",
            change_origin="committed",
        ),
        make_changed(
            path="bloom/providers/factory.py",
            patch="patch-factory",
            change_origin="staged",
            old_path="bloom/old_factory.py",
        ),
    ]

    components = [
        SimpleNamespace(
            members=["bloom/app.py", "bloom/review.py"],
            score=7,
            size=2,
        ),
        SimpleNamespace(
            members=["bloom/providers/factory.py"],
            score=3,
            size=1,
        ),
    ]

    graph = FakeGraph(
        dependencies={
            "bloom/app.py": ["bloom/review.py", "bloom/models.py"],
            "bloom/providers/factory.py": ["bloom/providers/base.py"],
            "bloom/review.py": ["bloom/models.py"],
            "bloom/models.py": [],
            "bloom/providers/base.py": [],
        },
        dependents={
            "bloom/app.py": ["bloom/cli.py"],
            "bloom/providers/factory.py": ["bloom/app.py"],
            "bloom/review.py": ["bloom/app.py"],
            "bloom/models.py": ["bloom/app.py", "bloom/review.py"],
            "bloom/providers/base.py": ["bloom/providers/factory.py"],
        },
        components=components,
    )

    monkeypatch.setattr(packet_builder_module, "list_project_files", lambda repo_root: ["dummy.py"])
    monkeypatch.setattr(packet_builder_module, "build_dependency_graph", lambda repo_root, files: graph)

    def fake_safe_skeleton(repo_root: Path, rel: str):
        return f"PROMPT:{rel}", f"COMPACT:{rel}", [f"note:{rel}"]

    monkeypatch.setattr(packet_builder_module, "safe_skeleton", fake_safe_skeleton)

    def fake_risk_score_and_reasoning(path, deps, dependents, comp_score, comp_size):
        score = len(deps) + len(dependents) + (comp_score or 0)
        reasons = [f"risk:{path}"]
        flags = [f"flag:{path}"]
        return score, reasons, flags

    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        fake_risk_score_and_reasoning,
    )

    def fake_semantic_changes(repo_root: Path, merge_base: str, changed: ChangedFile):
        if changed.path == "bloom/app.py":
            return [SemanticChange(kind="signature_changed", item_name="run_review_job", detail="changed")]
        return [SemanticChange(kind="path_changed", item_name=changed.path, detail="renamed")]

    monkeypatch.setattr(packet_builder_module, "semantic_changes", fake_semantic_changes)

    def fake_review_focus_score(path, changes, deps, dependents, comp_score, comp_size, patch):
        if path == "bloom/app.py":
            return 9, ["focus:app"]
        return 5, ["focus:factory"]

    monkeypatch.setattr(packet_builder_module, "review_focus_score", fake_review_focus_score)

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=changed_files,
        review_mode="all",
        architectural_memory={"runs": 2},
    )

    assert packet.repo_root == str(tmp_path)
    assert packet.base_ref == "main"
    assert packet.merge_base == "abc123"
    assert packet.review_mode == "all"
    assert packet.architectural_memory == {"runs": 2}
    assert packet.changed_files == changed_files

    assert len(packet.impacts) == 2

    app_impact = packet.impacts[0]
    assert app_impact.path == "bloom/app.py"
    assert app_impact.change_origin == "committed"
    assert app_impact.dependencies == ["bloom/review.py", "bloom/models.py"]
    assert app_impact.dependents == ["bloom/cli.py"]
    assert app_impact.skeleton == "PROMPT:bloom/app.py"
    assert app_impact.compact_skeleton == "COMPACT:bloom/app.py"
    assert app_impact.component_score == 7
    assert app_impact.component_size == 2
    assert app_impact.component_members == ["bloom/app.py", "bloom/review.py"]
    assert app_impact.risk_flags == ["flag:bloom/app.py"]
    assert app_impact.risk_reasoning == ["risk:bloom/app.py"]
    assert app_impact.review_focus_score == 9
    assert app_impact.review_focus_reasons == ["focus:app"]
    assert app_impact.notes == ["note:bloom/app.py"]

    factory_impact = packet.impacts[1]
    assert factory_impact.path == "bloom/providers/factory.py"
    assert factory_impact.change_origin == "staged"
    assert factory_impact.dependencies == ["bloom/providers/base.py"]
    assert factory_impact.dependents == ["bloom/app.py"]
    assert factory_impact.component_score == 3
    assert factory_impact.component_size == 1
    assert factory_impact.component_members == ["bloom/providers/factory.py"]
    assert "Change origin is staged; this may represent local work in progress." in factory_impact.notes
    assert "Path changed from bloom/old_factory.py to bloom/providers/factory.py." in factory_impact.notes

    neighbor_paths = [n.path for n in packet.neighbors]
    assert neighbor_paths == [
        "bloom/cli.py",
        "bloom/review.py",
        "bloom/models.py",
        "bloom/providers/base.py",
    ]

    cli_neighbor = packet.neighbors[0]
    assert cli_neighbor.path == "bloom/cli.py"
    assert cli_neighbor.relation == "dependent"
    assert cli_neighbor.compact_skeleton == "COMPACT:bloom/cli.py"
    assert cli_neighbor.notes == ["note:bloom/cli.py"]

    review_neighbor = packet.neighbors[1]
    assert review_neighbor.path == "bloom/review.py"
    assert review_neighbor.relation == "dependency"
    assert review_neighbor.compact_skeleton == "COMPACT:bloom/review.py"
    assert review_neighbor.notes == ["note:bloom/review.py"]

    assert "2 changed file entries analyzed in mode 'all'." in packet.summary
    assert "Origins: committed=1, staged=1." in packet.summary
    assert "4 neighboring files included as compact context." in packet.summary
    assert "Highest-focus entries: bloom/app.py [committed] (focus=9), bloom/providers/factory.py [staged] (focus=5)." in packet.summary


def test_build_review_packet_falls_back_to_empty_dependency_lists_on_graph_errors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    changed_files = [
        make_changed(path="bloom/app.py", patch="patch", change_origin="committed"),
    ]

    graph = FakeGraph(
        dependencies={},
        dependents={},
        components=[],
        fail_dependencies_for={"bloom/app.py"},
        fail_dependents_for={"bloom/app.py"},
    )

    monkeypatch.setattr(packet_builder_module, "list_project_files", lambda repo_root: ["dummy.py"])
    monkeypatch.setattr(packet_builder_module, "build_dependency_graph", lambda repo_root, files: graph)
    monkeypatch.setattr(
        packet_builder_module,
        "safe_skeleton",
        lambda repo_root, rel: ("PROMPT", "COMPACT", []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size: (0, [], []),
    )
    monkeypatch.setattr(packet_builder_module, "semantic_changes", lambda repo_root, merge_base, changed: [])
    monkeypatch.setattr(
        packet_builder_module,
        "review_focus_score",
        lambda path, changes, deps, dependents, comp_score, comp_size, patch: (0, []),
    )

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=changed_files,
        review_mode="branch",
        architectural_memory={},
    )

    assert len(packet.impacts) == 1
    assert packet.impacts[0].dependencies == []
    assert packet.impacts[0].dependents == []
    assert packet.neighbors == []


def test_build_review_packet_limits_neighbors_to_max_neighbors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    changed_files = [
        make_changed(path="changed.py", patch="patch", change_origin="committed"),
    ]

    many_dependencies = [f"neighbor_{i}.py" for i in range(20)]

    graph = FakeGraph(
        dependencies={"changed.py": many_dependencies},
        dependents={"changed.py": []},
        components=[],
    )

    monkeypatch.setattr(packet_builder_module, "list_project_files", lambda repo_root: ["dummy.py"])
    monkeypatch.setattr(packet_builder_module, "build_dependency_graph", lambda repo_root, files: graph)
    monkeypatch.setattr(
        packet_builder_module,
        "safe_skeleton",
        lambda repo_root, rel: (None, f"COMPACT:{rel}", []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size: (1, [f"risk:{path}"], [f"flag:{path}"]),
    )
    monkeypatch.setattr(packet_builder_module, "semantic_changes", lambda repo_root, merge_base, changed: [])
    monkeypatch.setattr(
        packet_builder_module,
        "review_focus_score",
        lambda path, changes, deps, dependents, comp_score, comp_size, patch: (1, ["focus"]),
    )

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=changed_files,
        review_mode="branch",
        architectural_memory={},
    )

    assert len(packet.neighbors) == packet_builder_module.MAX_NEIGHBORS
    assert [n.path for n in packet.neighbors] == [f"neighbor_{i}.py" for i in range(packet_builder_module.MAX_NEIGHBORS)]


def test_build_review_packet_handles_no_changed_files_summary_fields_via_empty_neighbors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    graph = FakeGraph()

    monkeypatch.setattr(packet_builder_module, "list_project_files", lambda repo_root: [])
    monkeypatch.setattr(packet_builder_module, "build_dependency_graph", lambda repo_root, files: graph)

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=[],
        review_mode="staged",
        architectural_memory={},
    )

    assert packet.impacts == []
    assert packet.neighbors == []
    assert packet.summary == (
        "0 changed file entries analyzed in mode 'staged'. "
        "Origins: none. "
        "0 neighboring files included as compact context. "
        "Highest-focus entries: none."
    )
