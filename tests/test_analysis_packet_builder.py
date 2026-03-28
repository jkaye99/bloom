from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from bloom.analysis import lorekeeper_adapter
from bloom.analysis.packet_builder import (
    _all_changes_annotation_only,
    build_review_packet,
)
from bloom.analysis.review_facts import ReviewFacts
from bloom.models import ChangedFile, SemanticChange
from bloom.policy import ReviewPolicy, RoleRule
from bloom.policy_defaults import builtin_default_policy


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
    patch: str | None = None,
    status: str = "M",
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


def test_gather_rendered_context_uses_normalized_gather_results(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    skeletonized = SimpleNamespace(
        path="service.py",
        is_skeletonized=True,
        items=[],
        status="Skeletonized",
    )
    unsupported = SimpleNamespace(
        path="notes.txt",
        is_skeletonized=False,
        items=[],
        status="Unsupported",
    )

    gathered = lorekeeper_adapter.GatherResult(
        files=[
            lorekeeper_adapter.GatheredFile(
                path="service.py",
                content="def run():\n    pass\n",
                skeleton=skeletonized,
            ),
            lorekeeper_adapter.GatheredFile(
                path="notes.txt",
                content="plain text body\n",
                skeleton=unsupported,
            ),
            lorekeeper_adapter.GatheredFile(
                path="broken.py",
                content="raw content\n",
                skeleton=None,
            ),
        ],
        failed=[
            lorekeeper_adapter.GatherFailure(
                path="missing.py",
                reason="File read failed: missing",
            ),
        ],
        diagnostics=[
            lorekeeper_adapter.GatherDiagnostic(
                path="notes.txt",
                message="Unsupported skeleton",
            ),
            lorekeeper_adapter.GatherDiagnostic(
                path="broken.py",
                message="Skeletonization failed: parse problem",
            ),
            lorekeeper_adapter.GatherDiagnostic(
                path="missing.py",
                message="File read failed: missing",
            ),
        ],
    )

    monkeypatch.setattr(
        packet_builder_module.lorekeeper_adapter,
        "gather_files",
        lambda repo_root, files: gathered,
    )
    monkeypatch.setattr(
        packet_builder_module,
        "render_skeleton_prompt",
        lambda skel: f"PROMPT:{skel.path}",
    )
    monkeypatch.setattr(
        packet_builder_module,
        "render_skeleton_compact",
        lambda skel: f"COMPACT:{skel.path}",
    )

    rendered = packet_builder_module._gather_rendered_context(
        tmp_path,
        ["service.py", "notes.txt", "broken.py", "missing.py"],
    )

    assert rendered["service.py"] == ("PROMPT:service.py", "COMPACT:service.py", [], "skeleton")
    assert rendered["notes.txt"] == (
        "plain text body\n",
        "plain text body\n",
        ["Unsupported skeleton"],
        "raw_fallback",
    )
    assert rendered["broken.py"] == (
        "raw content\n",
        "raw content\n",
        ["Skeletonization failed: parse problem"],
        "raw_fallback",
    )
    assert rendered["missing.py"] == (
        None,
        None,
        ["File read failed: missing"],
        "unavailable",
    )


def test_build_review_packet_constructs_impacts_neighbors_and_summary(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    changed_files = [
        make_changed(path="bloom/app.py", patch="@@ app", change_origin="committed"),
        make_changed(
            path="bloom/providers/factory.py",
            patch="@@ factory",
            change_origin="staged",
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
            "bloom/review.py": [],
            "bloom/models.py": [],
            "bloom/cli.py": [],
            "bloom/providers/base.py": [],
        },
        dependents={
            "bloom/app.py": ["bloom/cli.py"],
            "bloom/providers/factory.py": ["bloom/app.py"],
            "bloom/review.py": ["bloom/app.py"],
            "bloom/models.py": ["bloom/app.py"],
            "bloom/cli.py": [],
            "bloom/providers/base.py": ["bloom/providers/factory.py"],
        },
        components=components,
    )

    monkeypatch.setattr(
        packet_builder_module,
        "list_project_files",
        lambda repo_root, analysis_config=None: ["dummy.py"],
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_dependency_graph",
        lambda repo_root, files, analysis_config=None: graph,
    )

    gathered_by_path = {
        "bloom/app.py": ("PROMPT:bloom/app.py", "COMPACT:bloom/app.py", ["note:bloom/app.py"], "skeleton"),
        "bloom/providers/factory.py": (
            "PROMPT:bloom/providers/factory.py",
            "COMPACT:bloom/providers/factory.py",
            ["note:bloom/providers/factory.py"],
            "raw_fallback",
        ),
        "bloom/review.py": ("PROMPT:bloom/review.py", "COMPACT:bloom/review.py", ["note:bloom/review.py"], "skeleton"),
        "bloom/cli.py": ("PROMPT:bloom/cli.py", "COMPACT:bloom/cli.py", ["note:bloom/cli.py"], "skeleton"),
        "bloom/models.py": ("PROMPT:bloom/models.py", "COMPACT:bloom/models.py", ["note:bloom/models.py"], "unavailable"),
        "bloom/providers/base.py": (
            "PROMPT:bloom/providers/base.py",
            "COMPACT:bloom/providers/base.py",
            ["note:bloom/providers/base.py"],
            "raw_fallback",
        ),
    }

    monkeypatch.setattr(
        packet_builder_module,
        "_gather_rendered_context",
        lambda repo_root, paths: {path: gathered_by_path[path] for path in paths},
    )

    def fake_risk_score_and_reasoning(path, deps, dependents, comp_score, comp_size, *, file_role=None):
        score = len(deps) + len(dependents) + (comp_score or 0)
        reasons = [f"risk:{path}"]
        flags = [f"flag:{path}"]
        return score, reasons, flags

    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        fake_risk_score_and_reasoning,
    )

    semantic_calls: list[tuple[Path, str, ChangedFile, str]] = []

    def fake_semantic_changes(
        repo_root: Path,
        merge_base: str,
        changed: ChangedFile,
        *,
        head_ref: str = "HEAD",
    ):
        semantic_calls.append((repo_root, merge_base, changed, head_ref))
        if changed.path == "bloom/app.py":
            return [SemanticChange(kind="signature_changed", item_kind="Function", item_name="run_review_job", detail="changed")]
        return [SemanticChange(kind="path_changed", item_kind="file", item_name=changed.path, detail="renamed")]

    monkeypatch.setattr(packet_builder_module, "semantic_changes", fake_semantic_changes)

    def fake_review_focus_score(path, changes, deps, dependents, comp_score, comp_size, patch, *, file_role=None):
        if path == "bloom/app.py":
            return 9, ["focus:app"]
        return 5, ["focus:factory"]

    monkeypatch.setattr(packet_builder_module, "review_focus_score", fake_review_focus_score)

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=changed_files,
        head_ref="feature/stacked",
        review_mode="all",
        architectural_memory={"runs": 2},
        policy=builtin_default_policy(),
    )

    assert semantic_calls == [
        (tmp_path, "abc123", changed_files[0], "feature/stacked"),
        (tmp_path, "abc123", changed_files[1], "feature/stacked"),
    ]

    assert packet.repo_root == str(tmp_path)
    assert packet.base_ref == "main"
    assert packet.merge_base == "abc123"
    assert packet.review_mode == "all"
    assert packet.architectural_memory.runs == 2
    assert packet.changed_files == changed_files

    assert len(packet.impacts) == 2

    app_impact = packet.impacts[0]
    assert app_impact.path == "bloom/app.py"
    assert app_impact.change_origin == "committed"
    assert app_impact.dependencies == ["bloom/review.py", "bloom/models.py"]
    assert app_impact.dependents == ["bloom/cli.py"]
    assert app_impact.skeleton == "PROMPT:bloom/app.py"
    assert app_impact.compact_skeleton == "COMPACT:bloom/app.py"
    assert app_impact.analysis_mode == "skeleton"
    assert app_impact.component_score == 7
    assert app_impact.component_size == 2
    assert app_impact.cluster_members == ["bloom/app.py", "bloom/review.py"]
    assert app_impact.cluster_id == "cluster:bloom/app.py"
    assert app_impact.file_role == "general_source"
    assert app_impact.change_kind == "behavior_update"
    assert app_impact.is_behavioral is True
    assert app_impact.risk_flags == ["flag:bloom/app.py"]
    assert app_impact.risk_reasoning == ["risk:bloom/app.py"]
    assert app_impact.review_focus_score == 9
    assert app_impact.review_focus_reasons == ["focus:app"]
    assert app_impact.notes == ["[analysis] note:bloom/app.py"]

    factory_impact = packet.impacts[1]
    assert factory_impact.path == "bloom/providers/factory.py"
    assert factory_impact.change_origin == "staged"
    assert factory_impact.dependencies == ["bloom/providers/base.py"]
    assert factory_impact.dependents == ["bloom/app.py"]
    assert factory_impact.analysis_mode == "raw_fallback"
    assert factory_impact.component_score == 3
    assert factory_impact.component_size == 1
    assert factory_impact.cluster_members == ["bloom/providers/factory.py"]
    assert factory_impact.cluster_id == "cluster:bloom/providers/factory.py"
    assert factory_impact.file_role == "provider_behavior"
    assert factory_impact.change_kind == "rename_only"
    assert factory_impact.is_behavioral is False
    assert "[analysis] note:bloom/providers/factory.py" in factory_impact.notes
    assert "[context] Change origin is staged; this may represent local work in progress." in factory_impact.notes
    assert "[context] 1 dependent(s) also updated in this change set: bloom/app.py." in factory_impact.notes

    neighbor_paths = [n.path for n in packet.neighbors]
    assert neighbor_paths == [
        "bloom/review.py",
        "bloom/cli.py",
        "bloom/models.py",
        "bloom/providers/base.py",
    ]

    review_neighbor = packet.neighbors[0]
    assert review_neighbor.path == "bloom/review.py"
    assert review_neighbor.relation == "same_component"
    assert review_neighbor.compact_skeleton == "COMPACT:bloom/review.py"
    assert review_neighbor.analysis_mode == "skeleton"
    assert review_neighbor.notes == ["[analysis] note:bloom/review.py"]

    cli_neighbor = packet.neighbors[1]
    assert cli_neighbor.path == "bloom/cli.py"
    assert cli_neighbor.relation == "dependent"
    assert cli_neighbor.compact_skeleton == "COMPACT:bloom/cli.py"
    assert cli_neighbor.analysis_mode == "skeleton"
    assert cli_neighbor.notes == ["[analysis] note:bloom/cli.py"]

    assert packet.neighbors[2].analysis_mode == "unavailable"
    assert packet.neighbors[3].analysis_mode == "raw_fallback"

    assert "2 changed file entries analyzed in mode 'all' with packet profile 'standard'." in packet.summary
    assert "Origins: committed=1, staged=1." in packet.summary
    assert "Changed-file analysis modes: skeleton=1, raw_fallback=1, unavailable=0." in packet.summary
    assert "2 files with semantic changes" in packet.summary
    assert "0 with decorator changes" in packet.summary
    assert "2 with analysis notes" in packet.summary
    assert "4 neighboring files included as compact context." in packet.summary
    assert "Highest-focus entries: bloom/app.py [committed] (focus=9), bloom/providers/factory.py [staged] (focus=5)." in packet.summary
    assert "Highest-risk entries: bloom/app.py [committed] (risk=10), bloom/providers/factory.py [staged] (risk=5)." in packet.summary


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

    monkeypatch.setattr(
        packet_builder_module,
        "list_project_files",
        lambda repo_root, analysis_config=None: ["dummy.py"],
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_dependency_graph",
        lambda repo_root, files, analysis_config=None: graph,
    )
    monkeypatch.setattr(
        packet_builder_module,
        "_gather_rendered_context",
        lambda repo_root, paths: {path: ("PROMPT", "COMPACT", [], "skeleton") for path in paths},
    )
    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size, *, file_role=None: (0, [], []),
    )
    monkeypatch.setattr(packet_builder_module, "semantic_changes", lambda repo_root, merge_base, changed, *, head_ref="HEAD": [])
    monkeypatch.setattr(
        packet_builder_module,
        "review_focus_score",
        lambda path, changes, deps, dependents, comp_score, comp_size, patch, *, file_role=None: (0, []),
    )

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=changed_files,
        review_mode="branch",
        architectural_memory={},
        policy=builtin_default_policy(),
    )

    assert len(packet.impacts) == 1
    assert packet.impacts[0].dependencies == []
    assert packet.impacts[0].dependents == []
    assert packet.impacts[0].analysis_mode == "skeleton"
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

    monkeypatch.setattr(
        packet_builder_module,
        "list_project_files",
        lambda repo_root, analysis_config=None: ["dummy.py"],
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_dependency_graph",
        lambda repo_root, files, analysis_config=None: graph,
    )
    monkeypatch.setattr(
        packet_builder_module,
        "_gather_rendered_context",
        lambda repo_root, paths: {path: (None, f"COMPACT:{path}", [], "skeleton") for path in paths},
    )
    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size, *, file_role=None: (1, [f"risk:{path}"], [f"flag:{path}"]),
    )
    monkeypatch.setattr(packet_builder_module, "semantic_changes", lambda repo_root, merge_base, changed, *, head_ref="HEAD": [])
    monkeypatch.setattr(
        packet_builder_module,
        "review_focus_score",
        lambda path, changes, deps, dependents, comp_score, comp_size, patch, *, file_role=None: (1, ["focus"]),
    )

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=changed_files,
        review_mode="branch",
        architectural_memory={},
        policy=builtin_default_policy(),
    )

    assert len(packet.neighbors) == packet_builder_module.MAX_NEIGHBORS
    assert [n.path for n in packet.neighbors] == [f"neighbor_{i}.py" for i in range(packet_builder_module.MAX_NEIGHBORS)]
    assert all(n.analysis_mode == "skeleton" for n in packet.neighbors)


def test_build_review_packet_handles_no_changed_files_summary_fields_via_empty_neighbors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    graph = FakeGraph()

    monkeypatch.setattr(
        packet_builder_module,
        "list_project_files",
        lambda repo_root, analysis_config=None: [],
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_dependency_graph",
        lambda repo_root, files, analysis_config=None: graph,
    )

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=[],
        review_mode="staged",
        architectural_memory={},
        policy=builtin_default_policy(),
    )

    assert packet.impacts == []
    assert packet.neighbors == []
    assert packet.summary == (
        "0 changed file entries analyzed in mode 'staged' with packet profile 'standard'. "
        "Origins: none. "
        "Changed-file analysis modes: skeleton=0, raw_fallback=0, unavailable=0. "
        "Roles touched: none. "
        "Large-refactor triage is not active. "
        "0 files with semantic changes, "
        "0 with decorator changes, "
        "0 classified as behavior-bearing, "
        "0 linked to changed tests, "
        "0 with analysis notes. "
        "0 neighboring files included as compact context. "
        "Highest-focus entries: none. "
        "Highest-risk entries: none."
    )
    assert packet.triage_mode == "standard"
    assert packet.large_refactor.enabled is False


def test_build_review_packet_notes_co_updated_dependents_and_dependencies(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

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

    monkeypatch.setattr(
        packet_builder_module,
        "list_project_files",
        lambda repo_root, analysis_config=None: ["dummy.py"],
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_dependency_graph",
        lambda repo_root, files, analysis_config=None: graph,
    )
    monkeypatch.setattr(
        packet_builder_module,
        "_gather_rendered_context",
        lambda repo_root, paths: {path: (None, f"COMPACT:{path}", [], "raw_fallback") for path in paths},
    )
    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size, *, file_role=None: (0, [], []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "semantic_changes",
        lambda repo_root, merge_base, changed, *, head_ref="HEAD": [],
    )
    monkeypatch.setattr(
        packet_builder_module,
        "review_focus_score",
        lambda path, changes, deps, dependents, comp_score, comp_size, patch, *, file_role=None: (0, []),
    )

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=changed_files,
        review_mode="branch",
        architectural_memory={},
        policy=builtin_default_policy(),
    )

    impacts_by_path = {impact.path: impact for impact in packet.impacts}

    base_notes = impacts_by_path["base.py"].notes
    assert any("[context] 1 dependent(s) also updated in this change set: middle.py." in n for n in base_notes)
    assert not any("dependenc" in n for n in base_notes)

    middle_notes = impacts_by_path["middle.py"].notes
    assert any("[context] 1 dependent(s) also updated in this change set: top.py." in n for n in middle_notes)
    assert any("[context] 1 dependency also updated in this change set: base.py." in n for n in middle_notes)

    top_notes = impacts_by_path["top.py"].notes
    assert any("[context] 1 dependency also updated in this change set: middle.py." in n for n in top_notes)
    assert not any("dependent(s)" in n for n in top_notes)
    assert all(impact.analysis_mode == "raw_fallback" for impact in impacts_by_path.values())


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


def test_build_review_packet_adds_annotation_only_note_when_all_changes_are_annotations(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    changed_files = [
        make_changed(path="bloom/skeletons.py", change_origin="committed"),
    ]

    graph = FakeGraph(dependencies={"bloom/skeletons.py": []}, dependents={"bloom/skeletons.py": []})

    monkeypatch.setattr(
        packet_builder_module,
        "list_project_files",
        lambda repo_root, analysis_config=None: ["dummy.py"],
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_dependency_graph",
        lambda repo_root, files, analysis_config=None: graph,
    )
    monkeypatch.setattr(
        packet_builder_module,
        "_gather_rendered_context",
        lambda repo_root, paths: {path: (None, "COMPACT", [], "unavailable") for path in paths},
    )
    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size, *, file_role=None: (0, [], []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "review_focus_score",
        lambda path, changes, deps, dependents, comp_score, comp_size, patch, *, file_role=None: (0, []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "semantic_changes",
        lambda repo_root, merge_base, changed, *, head_ref="HEAD": [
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
        policy=builtin_default_policy(),
    )

    notes = packet.impacts[0].notes
    assert packet.impacts[0].analysis_mode == "unavailable"
    assert "[counter-evidence] All structural changes are type annotation additions only — no behavioral change." in notes


def test_build_review_packet_does_not_add_annotation_only_note_for_real_changes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    changed_files = [
        make_changed(path="bloom/skeletons.py", change_origin="committed"),
    ]

    graph = FakeGraph(dependencies={"bloom/skeletons.py": []}, dependents={"bloom/skeletons.py": []})

    monkeypatch.setattr(
        packet_builder_module,
        "list_project_files",
        lambda repo_root, analysis_config=None: ["dummy.py"],
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_dependency_graph",
        lambda repo_root, files, analysis_config=None: graph,
    )
    monkeypatch.setattr(
        packet_builder_module,
        "_gather_rendered_context",
        lambda repo_root, paths: {path: (None, "COMPACT", [], "skeleton") for path in paths},
    )
    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size, *, file_role=None: (0, [], []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "review_focus_score",
        lambda path, changes, deps, dependents, comp_score, comp_size, patch, *, file_role=None: (0, []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "semantic_changes",
        lambda repo_root, merge_base, changed, *, head_ref="HEAD": [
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
        policy=builtin_default_policy(),
    )

    notes = packet.impacts[0].notes
    assert packet.impacts[0].analysis_mode == "skeleton"
    assert not any("annotation" in n.lower() for n in notes)


def test_build_review_packet_enables_large_refactor_triage_when_breadth_signals_fire(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    changed_files = [
        make_changed(path="bloom/models.py"),
        make_changed(path="bloom/app.py"),
        make_changed(path="bloom/providers/openai_compatible.py"),
        make_changed(path="bloom/settings.py"),
        make_changed(path="bloom/memory.py"),
        make_changed(path="bloom/analysis/packet_builder.py"),
        make_changed(path="tests/test_app.py"),
        make_changed(path="bloom/cli.py"),
    ]

    monkeypatch.setattr(
        packet_builder_module,
        "list_project_files",
        lambda repo_root, analysis_config=None: [],
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_dependency_graph",
        lambda repo_root, files, analysis_config=None: FakeGraph(),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "_gather_rendered_context",
        lambda repo_root, paths: {path: (None, None, [], "unavailable") for path in paths},
    )
    monkeypatch.setattr(
        packet_builder_module,
        "semantic_changes",
        lambda repo_root, merge_base, changed_file, *, head_ref="HEAD": [],
    )
    monkeypatch.setattr(
        packet_builder_module,
        "review_focus_score",
        lambda path, changes, deps, dependents, comp_score, comp_size, patch, *, file_role=None: (6, ["broad change"]),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size, *, file_role=None: (4, ["risk"], ["flag"]),
    )

    def fake_review_facts(*, path, status, semantic_changes, dependencies, dependents, cluster_members, changed_test_contexts, policy=None):
        role_map = {
            "bloom/models.py": "core_contract",
            "bloom/app.py": "runtime_orchestration",
            "bloom/providers/openai_compatible.py": "provider_behavior",
            "bloom/settings.py": "settings_configuration",
            "bloom/memory.py": "persistence",
            "bloom/analysis/packet_builder.py": "analysis_boundary",
            "tests/test_app.py": "test_support",
            "bloom/cli.py": "runtime_orchestration",
        }
        behavioral = path != "tests/test_app.py"
        cluster_map = {
            "bloom/models.py": "cluster:contracts",
            "bloom/app.py": "cluster:runtime",
            "bloom/providers/openai_compatible.py": "cluster:provider",
            "bloom/settings.py": "cluster:settings",
            "bloom/memory.py": "cluster:persistence",
            "bloom/analysis/packet_builder.py": "cluster:analysis",
            "tests/test_app.py": "cluster:tests",
            "bloom/cli.py": "cluster:runtime",
        }
        return ReviewFacts(
            file_role=role_map[path],
            change_kind="behavior_update" if behavioral else "test_update",
            is_behavioral=behavioral,
            behavior_reasons=["behavior"] if behavioral else ["test"],
            related_changed_tests=["tests/test_app.py"] if path != "tests/test_app.py" else [],
            cluster_id=cluster_map[path],
            cluster_members=[path],
        )

    monkeypatch.setattr(packet_builder_module, "derive_review_facts", fake_review_facts)

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=changed_files,
        review_mode="branch",
        architectural_memory={},
        policy=builtin_default_policy(),
    )

    assert packet.triage_mode == "large_refactor"
    assert packet.large_refactor.enabled is True
    assert packet.large_refactor.changed_file_count == 8
    assert packet.large_refactor.distinct_role_count >= 6
    assert packet.large_refactor.distinct_cluster_count >= 6
    assert packet.large_refactor.behavioral_file_count == 7
    assert packet.large_refactor.representative_roles == [
        "core_contract",
        "runtime_orchestration",
        "provider_behavior",
        "settings_configuration",
        "persistence",
        "analysis_boundary",
        "test_support",
    ]
    assert "Large-refactor triage is active:" in packet.summary



def test_build_review_packet_uses_policy_for_role_classification(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    changed_files = [
        make_changed(path="src/service.py", patch="@@ service"),
        make_changed(path="tests/test_service.py", patch="@@ test"),
    ]

    graph = FakeGraph(
        dependencies={
            "src/service.py": [],
            "tests/test_service.py": ["src/service.py"],
        },
        dependents={
            "src/service.py": ["tests/test_service.py"],
            "tests/test_service.py": [],
        },
        components=[],
    )

    monkeypatch.setattr(packet_builder_module, "list_project_files", lambda repo_root, analysis_config=None: [])
    monkeypatch.setattr(packet_builder_module, "build_dependency_graph", lambda repo_root, files, analysis_config=None: graph)
    monkeypatch.setattr(
        packet_builder_module,
        "_gather_rendered_context",
        lambda repo_root, paths: {path: (None, None, [], "unavailable") for path in paths},
    )
    monkeypatch.setattr(packet_builder_module, "semantic_changes", lambda repo_root, merge_base, changed_file, *, head_ref="HEAD": [])
    monkeypatch.setattr(
        packet_builder_module,
        "review_focus_score",
        lambda path, changes, deps, dependents, comp_score, comp_size, patch, *, file_role=None: (0, []),
    )
    monkeypatch.setattr(
        packet_builder_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size, *, file_role=None: (0, [], []),
    )

    policy = ReviewPolicy(
        settings_rules=[RoleRule(match_type="glob", pattern="src/**", role="service_layer")],
        builtin_rules=[RoleRule(match_type="glob", pattern="tests/**", role="test_support")],
    )

    packet = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=changed_files,
        review_mode="branch",
        architectural_memory={},
        policy=policy,
    )

    impacts = {impact.path: impact for impact in packet.impacts}
    assert impacts["src/service.py"].file_role == "service_layer"
    assert impacts["tests/test_service.py"].file_role == "test_support"
    assert impacts["src/service.py"].related_changed_tests == ["tests/test_service.py"]


def test_build_review_packet_requires_policy(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.packet_builder as packet_builder_module

    monkeypatch.setattr(packet_builder_module, "list_project_files", lambda repo_root, analysis_config=None: [])
    monkeypatch.setattr(packet_builder_module, "build_dependency_graph", lambda repo_root, files, analysis_config=None: FakeGraph())

    with pytest.raises(ValueError) as exc_info:
        build_review_packet(
            repo_root=tmp_path,
            base_ref="main",
            merge_base="abc123",
            changed_files=[],
            review_mode="branch",
            architectural_memory={},
            policy=None,
        )

    assert "requires an explicit ReviewPolicy" in str(exc_info.value)
