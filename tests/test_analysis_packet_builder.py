from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from bloom.analysis.packet_builder import (
    _all_changes_annotation_only,
    _is_annotation_only,
    build_review_packet,
)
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
            return [SemanticChange(kind="signature_changed", item_kind="Function", item_name="run_review_job", detail="changed")]
        return [SemanticChange(kind="path_changed", item_kind="file", item_name=changed.path, detail="renamed")]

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
    assert "1 dependent(s) also updated in this change set: bloom/app.py." in factory_impact.notes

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
    assert "2 files with semantic changes" in packet.summary
    assert "0 with decorator changes" in packet.summary
    assert "2 with analysis notes" in packet.summary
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
        "0 files with semantic changes, "
        "0 with decorator changes, "
        "0 with analysis notes. "
        "0 neighboring files included as compact context. "
        "Highest-focus entries: none."
    )


def test_build_review_packet_notes_co_updated_dependents_and_dependencies(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """
    When a file's dependents and/or dependencies are also in the changed set,
    the packet notes should explicitly record which ones were co-updated.
    This gives the LLM concrete counter-evidence against speculative
    'callers may be broken' findings.
    """
    import bloom.analysis.packet_builder as packet_builder_module

    # middle.py depends on base.py and is depended on by top.py.
    # All three are in the changed set.
    changed_files = [
        make_changed(path="base.py", change_origin="committed"),
        make_changed(path="middle.py", change_origin="committed"),
        make_changed(path="top.py", change_origin="committed"),
    ]

    graph = FakeGraph(
        dependencies={
            "base.py": [],
            "middle.py": ["base.py"],
            "top.py": ["middle.py"],
        },
        dependents={
            "base.py": ["middle.py"],
            "middle.py": ["top.py"],
            "top.py": [],
        },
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
        lambda path, deps, dependents, comp_score, comp_size: (0, [], []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "semantic_changes",
        lambda repo_root, merge_base, changed: [],
    )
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

    impacts_by_path = {impact.path: impact for impact in packet.impacts}

    # base.py has middle.py as a dependent — and middle.py is in the changed set
    base_notes = impacts_by_path["base.py"].notes
    assert any("1 dependent(s) also updated in this change set: middle.py" in n for n in base_notes)
    assert not any("dependenc" in n for n in base_notes)  # no dependency note — base has none

    # middle.py has both base.py (dependency) and top.py (dependent) in the changed set
    middle_notes = impacts_by_path["middle.py"].notes
    assert any("1 dependent(s) also updated in this change set: top.py" in n for n in middle_notes)
    assert any("1 dependency also updated in this change set: base.py" in n for n in middle_notes)

    # top.py has middle.py as a dependency — and middle.py is in the changed set
    top_notes = impacts_by_path["top.py"].notes
    assert any("1 dependency also updated in this change set: middle.py" in n for n in top_notes)
    assert not any("dependent(s)" in n for n in top_notes)  # no dependent note — top has none


# ── _is_annotation_only ───────────────────────────────────────────────────────

def test_is_annotation_only_detects_return_annotation_addition() -> None:
    change = SemanticChange(
        kind="signature_changed",
        item_kind="Function",
        item_name="safe_skeleton",
        detail="Signature changed.",
        old_value="def safe_skeleton(repo_root: Path, rel: str)",
        new_value="def safe_skeleton(repo_root: Path, rel: str) -> tuple[str | None, str | None, list[str]]",
    )
    assert _is_annotation_only(change) is True


def test_is_annotation_only_returns_false_for_real_signature_change() -> None:
    change = SemanticChange(
        kind="signature_changed",
        item_kind="Function",
        item_name="run",
        detail="Signature changed.",
        old_value="def run(self)",
        new_value="def run(self, config: Config)",
    )
    assert _is_annotation_only(change) is False


def test_is_annotation_only_returns_false_for_non_signature_change() -> None:
    change = SemanticChange(
        kind="item_added",
        item_kind="Function",
        item_name="new_fn",
        detail="New Function added.",
        new_value="def new_fn(): ...",
    )
    assert _is_annotation_only(change) is False


def test_is_annotation_only_returns_false_when_values_are_none() -> None:
    change = SemanticChange(
        kind="signature_changed",
        item_kind="Function",
        item_name="fn",
        detail="Signature changed.",
    )
    assert _is_annotation_only(change) is False


def test_all_changes_annotation_only_returns_true_when_all_are_annotations() -> None:
    changes = [
        SemanticChange(
            kind="signature_changed",
            item_kind="Function",
            item_name="fn_a",
            detail="Signature changed.",
            old_value="def fn_a(x)",
            new_value="def fn_a(x) -> None",
        ),
        SemanticChange(
            kind="signature_changed",
            item_kind="Function",
            item_name="fn_b",
            detail="Signature changed.",
            old_value="def fn_b(path)",
            new_value="def fn_b(path) -> str",
        ),
    ]
    assert _all_changes_annotation_only(changes) is True


def test_all_changes_annotation_only_returns_false_when_mixed_with_real_change() -> None:
    changes = [
        SemanticChange(
            kind="signature_changed",
            item_kind="Function",
            item_name="fn_a",
            detail="Signature changed.",
            old_value="def fn_a(x)",
            new_value="def fn_a(x) -> None",
        ),
        SemanticChange(
            kind="item_added",
            item_kind="Function",
            item_name="fn_new",
            detail="New Function added.",
            new_value="def fn_new(): ...",
        ),
    ]
    assert _all_changes_annotation_only(changes) is False


def test_all_changes_annotation_only_returns_false_for_empty_list() -> None:
    assert _all_changes_annotation_only([]) is False


# ── annotation-only note integration ─────────────────────────────────────────

def test_build_review_packet_adds_annotation_only_note_when_all_changes_are_annotations(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    changed_files = [
        make_changed(path="bloom/skeletons.py", change_origin="committed"),
    ]

    graph = FakeGraph(dependencies={"bloom/skeletons.py": []}, dependents={"bloom/skeletons.py": []})

    monkeypatch.setattr(packet_builder_module, "list_project_files", lambda repo_root: ["dummy.py"])
    monkeypatch.setattr(packet_builder_module, "build_dependency_graph", lambda repo_root, files: graph)
    monkeypatch.setattr(
        packet_builder_module,
        "safe_skeleton",
        lambda repo_root, rel: (None, "COMPACT", []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size: (0, [], []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "review_focus_score",
        lambda path, changes, deps, dependents, comp_score, comp_size, patch: (0, []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "semantic_changes",
        lambda repo_root, merge_base, changed: [
            SemanticChange(
                kind="signature_changed",
                item_kind="Function",
                item_name="safe_skeleton",
                detail="Signature changed.",
                old_value="def safe_skeleton(repo_root: Path, rel: str)",
                new_value="def safe_skeleton(repo_root: Path, rel: str) -> tuple[str | None, str | None, list[str]]",
            ),
        ],
    )

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=changed_files,
        review_mode="branch",
        architectural_memory={},
    )

    notes = packet.impacts[0].notes
    assert "All structural changes are type annotation additions only — no behavioral change." in notes


def test_build_review_packet_does_not_add_annotation_only_note_for_real_changes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    changed_files = [
        make_changed(path="bloom/skeletons.py", change_origin="committed"),
    ]

    graph = FakeGraph(dependencies={"bloom/skeletons.py": []}, dependents={"bloom/skeletons.py": []})

    monkeypatch.setattr(packet_builder_module, "list_project_files", lambda repo_root: ["dummy.py"])
    monkeypatch.setattr(packet_builder_module, "build_dependency_graph", lambda repo_root, files: graph)
    monkeypatch.setattr(
        packet_builder_module,
        "safe_skeleton",
        lambda repo_root, rel: (None, "COMPACT", []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size: (0, [], []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "review_focus_score",
        lambda path, changes, deps, dependents, comp_score, comp_size, patch: (0, []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "semantic_changes",
        lambda repo_root, merge_base, changed: [
            SemanticChange(
                kind="signature_changed",
                item_kind="Function",
                item_name="safe_skeleton",
                detail="Signature changed.",
                old_value="def safe_skeleton(repo_root: Path, rel: str)",
                new_value="def safe_skeleton(repo_root: Path, rel: str) -> tuple[str | None, str | None, list[str]]",
            ),
            SemanticChange(
                kind="item_added",
                item_kind="Function",
                item_name="new_helper",
                detail="New Function added.",
                new_value="def new_helper(): ...",
            ),
        ],
    )

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=changed_files,
        review_mode="branch",
        architectural_memory={},
    )

    notes = packet.impacts[0].notes
    assert not any("annotation" in n for n in notes)
