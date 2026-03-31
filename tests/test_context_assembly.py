from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from bloom.analysis import lorekeeper_adapter
from bloom.analysis.context_assembly import assemble_changed_file_contexts, gather_rendered_context
from bloom.models import ChangedFile, SemanticChange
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
        fail_ranked_components: bool = False,
    ) -> None:
        self._dependencies = dependencies or {}
        self._dependents = dependents or {}
        self._components = components or []
        self._fail_dependencies_for = fail_dependencies_for or set()
        self._fail_dependents_for = fail_dependents_for or set()
        self._fail_ranked_components = fail_ranked_components

    def ranked_components(self, limit: int):
        if self._fail_ranked_components:
            raise RuntimeError("ranked component lookup failed")
        return self._components

    def dependencies_of(self, path: str):
        if path in self._fail_dependencies_for:
            raise RuntimeError(f"dependency lookup failed for {path}")
        return self._dependencies.get(path, [])

    def dependents_of(self, path: str):
        if path in self._fail_dependents_for:
            raise RuntimeError(f"dependent lookup failed for {path}")
        return self._dependents.get(path, [])


def make_changed(path: str, *, patch: str | None = None, change_origin: str = "committed") -> ChangedFile:
    return ChangedFile(path=path, status="M", patch=patch, change_origin=change_origin)


def test_gather_rendered_context_returns_structured_records(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.context_assembly as context_assembly_module

    skeletonized = SimpleNamespace(path="service.py", is_skeletonized=True, items=[], status="Skeletonized")

    gathered = lorekeeper_adapter.GatherResult(
        files=[
            lorekeeper_adapter.GatheredFile(path="service.py", content="def run():\n    pass\n", skeleton=skeletonized),
            lorekeeper_adapter.GatheredFile(path="notes.txt", content="plain text body\n", skeleton=None),
        ],
        failed=[lorekeeper_adapter.GatherFailure(path="missing.py", reason="File read failed")],
        diagnostics=[lorekeeper_adapter.GatherDiagnostic(path="notes.txt", message="Skeletonization failed")],
    )

    monkeypatch.setattr(context_assembly_module.lorekeeper_adapter, "gather_files", lambda repo_root, files: gathered)
    monkeypatch.setattr(context_assembly_module, "render_skeleton_prompt", lambda skel: f"PROMPT:{skel.path}")
    monkeypatch.setattr(context_assembly_module, "render_skeleton_compact", lambda skel: f"COMPACT:{skel.path}")

    rendered = gather_rendered_context(tmp_path, ["service.py", "notes.txt", "missing.py"])

    assert rendered["service.py"].prompt_skeleton == "PROMPT:service.py"
    assert rendered["service.py"].analysis_mode == "skeleton"
    assert rendered["notes.txt"].compact_skeleton == "plain text body\n"
    assert rendered["notes.txt"].analysis_mode == "raw_fallback"
    assert rendered["missing.py"].analysis_mode == "unavailable"
    assert rendered["missing.py"].analysis_issues[0].code == "analysis_unavailable"


def test_assemble_changed_file_contexts_attaches_graph_lookup_issues(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.context_assembly as context_assembly_module

    graph = FakeGraph(
        fail_dependencies_for={"src/app.py"},
        fail_dependents_for={"src/app.py"},
    )

    monkeypatch.setattr(
        context_assembly_module,
        "gather_rendered_context",
        lambda repo_root, paths: {
            path: context_assembly_module.RenderedContextRecord(
                prompt_skeleton="PROMPT",
                compact_skeleton="COMPACT",
                analysis_mode="skeleton",
                notes=[],
                analysis_issues=[],
            )
            for path in paths
        },
    )
    monkeypatch.setattr(context_assembly_module, "semantic_changes", lambda repo_root, merge_base, changed_file, *, head_ref="HEAD": [])

    contexts = assemble_changed_file_contexts(
        tmp_path,
        "abc123",
        [make_changed("src/app.py")],
        head_ref="HEAD",
        graph=graph,
        policy=builtin_default_policy(),
    )

    context = contexts[0]
    assert context.dependencies == []
    assert context.dependents == []
    assert {issue.code for issue in context.analysis_issues} == {
        "dependencies_lookup_failed",
        "dependents_lookup_failed",
    }


def test_assemble_changed_file_contexts_attaches_component_parse_issue(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.context_assembly as context_assembly_module

    graph = FakeGraph(fail_ranked_components=True)

    monkeypatch.setattr(
        context_assembly_module,
        "gather_rendered_context",
        lambda repo_root, paths: {
            path: context_assembly_module.RenderedContextRecord(
                prompt_skeleton="PROMPT",
                compact_skeleton="COMPACT",
                analysis_mode="skeleton",
                notes=[],
                analysis_issues=[],
            )
            for path in paths
        },
    )
    monkeypatch.setattr(context_assembly_module, "semantic_changes", lambda repo_root, merge_base, changed_file, *, head_ref="HEAD": [])

    contexts = assemble_changed_file_contexts(
        tmp_path,
        "abc123",
        [make_changed("src/app.py")],
        head_ref="HEAD",
        graph=graph,
        policy=builtin_default_policy(),
    )

    assert {issue.code for issue in contexts[0].analysis_issues} == {"component_parse_failed"}


def test_assemble_changed_file_contexts_attaches_semantic_diff_issue(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.context_assembly as context_assembly_module

    graph = FakeGraph()

    monkeypatch.setattr(
        context_assembly_module,
        "gather_rendered_context",
        lambda repo_root, paths: {
            path: context_assembly_module.RenderedContextRecord(
                prompt_skeleton=None,
                compact_skeleton=None,
                analysis_mode="unavailable",
                notes=["Analysis unavailable"],
                analysis_issues=[],
            )
            for path in paths
        },
    )

    def raise_semantic(repo_root: Path, merge_base: str, changed_file: ChangedFile, *, head_ref: str = "HEAD"):
        raise RuntimeError("semantic diff exploded")

    monkeypatch.setattr(context_assembly_module, "semantic_changes", raise_semantic)

    contexts = assemble_changed_file_contexts(
        tmp_path,
        "abc123",
        [make_changed("src/app.py")],
        head_ref="feature/branch",
        graph=graph,
        policy=builtin_default_policy(),
    )

    context = contexts[0]
    assert context.semantic_changes == []
    assert any(issue.code == "semantic_diff_failed" for issue in context.analysis_issues)
    assert any("Semantic diff failed" in note for note in context.notes)


def test_assemble_changed_file_contexts_preserves_annotation_only_note(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.context_assembly as context_assembly_module

    graph = FakeGraph()

    monkeypatch.setattr(
        context_assembly_module,
        "gather_rendered_context",
        lambda repo_root, paths: {
            path: context_assembly_module.RenderedContextRecord(
                prompt_skeleton=None,
                compact_skeleton="COMPACT",
                analysis_mode="raw_fallback",
                notes=[],
                analysis_issues=[],
            )
            for path in paths
        },
    )
    monkeypatch.setattr(
        context_assembly_module,
        "semantic_changes",
        lambda repo_root, merge_base, changed_file, *, head_ref="HEAD": [
            SemanticChange(
                kind="signature_changed",
                item_kind="Function",
                item_name="typed",
                detail="Signature changed.",
                old_value="def typed(x)",
                new_value="def typed(x) -> None",
            )
        ],
    )

    contexts = assemble_changed_file_contexts(
        tmp_path,
        "abc123",
        [make_changed("src/app.py")],
        head_ref="HEAD",
        graph=graph,
        policy=builtin_default_policy(),
    )

    assert any("type annotation additions only" in note for note in contexts[0].notes)
