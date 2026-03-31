from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from bloom.analysis import packet_builder as packet_builder_module
from bloom.analysis.context_assembly import _all_changes_annotation_only
from bloom.analysis.models import ChangedFileContext, ImpactAssessment, NeighborAssessment
from bloom.analysis.packet_builder import build_analysis_run, build_review_packet
from bloom.analysis.pipeline import AnalysisRun
from bloom.models import (
    AnalysisHealth,
    ChangedFile,
    LargeRefactorTriage,
    MemorySummary,
    SemanticChange,
)
from bloom.policy_defaults import builtin_default_policy



def test_all_changes_annotation_only_returns_true_when_all_are_annotations() -> None:
    changes = [
        SemanticChange(
            kind="signature_changed",
            item_kind="function",
            item_name="foo",
            detail="Added return annotation",
            old_value="def foo(x)",
            new_value="def foo(x) -> str",
        ),
        SemanticChange(
            kind="signature_changed",
            item_kind="function",
            item_name="bar",
            detail="Added parameter annotation",
            old_value="def bar(x, y=1)",
            new_value="def bar(x: int, y=1)",
        ),
    ]

    assert _all_changes_annotation_only(changes) is True



def test_all_changes_annotation_only_returns_false_when_mixed_with_real_change() -> None:
    changes = [
        SemanticChange(
            kind="signature_changed",
            item_kind="function",
            item_name="foo",
            detail="Added return annotation",
            old_value="def foo(x)",
            new_value="def foo(x) -> str",
        ),
        SemanticChange(
            kind="signature_changed",
            item_kind="function",
            item_name="foo",
            detail="Parameter list changed",
            old_value="def foo(x)",
            new_value="def foo(x, y)",
        ),
    ]

    assert _all_changes_annotation_only(changes) is False



def test_all_changes_annotation_only_returns_false_for_empty_list() -> None:
    assert _all_changes_annotation_only([]) is False



def test_build_analysis_run_orchestrates_explicit_stage_modules(tmp_path: Path, monkeypatch) -> None:
    changed_file = ChangedFile(
        path="src/app.py",
        status="M",
        patch="@@ -1,1 +1,1 @@",
        change_origin="committed",
    )

    changed_context = ChangedFileContext(
        changed_file=changed_file,
        path="src/app.py",
        analysis_mode="skeleton",
        prompt_skeleton="def app(): ...",
        compact_skeleton="app()",
        dependencies=["src/util.py"],
        dependents=["src/routes.py"],
        component_members=["src/app.py"],
        notes=["[analysis] ok"],
    )

    impact_assessment = ImpactAssessment(
        path="src/app.py",
        change_origin="committed",
        analysis_mode="skeleton",
        prompt_skeleton="def app(): ...",
        compact_skeleton="app()",
        dependencies=["src/util.py"],
        dependents=["src/routes.py"],
        cluster_members=["src/app.py"],
        component_members=["src/app.py"],
        review_focus_score=7,
        risk_score=6,
        notes=["[analysis] ok"],
    )

    neighbor_assessment = NeighborAssessment(
        path="src/util.py",
        selection_reason="dependency",
        relation="dependency",
        analysis_mode="skeleton",
        rendered_context="def util(): ...",
        dependencies=[],
        dependents=["src/app.py"],
        risk_score=3,
        notes=["[analysis] ok"],
    )

    analysis_health = AnalysisHealth(
        changed_file_count=1,
        neighbor_file_count=1,
        degraded_changed_file_count=0,
        degraded_neighbor_file_count=0,
        raw_fallback_count=0,
        unavailable_count=0,
        unavailable_changed_file_count=0,
        issue_counts_by_code={},
        issue_counts_by_stage={},
        inline_comment_safe=True,
        summary_warning=None,
    )

    call_log: list[tuple[str, object]] = []

    def fake_list_project_files(repo_root: Path, analysis_config=None) -> list[str]:
        call_log.append(("list_project_files", str(repo_root)))
        return ["src/app.py", "src/util.py"]

    def fake_build_dependency_graph(repo_root: Path, files: list[str], analysis_config=None) -> object:
        call_log.append(("build_dependency_graph", tuple(files)))
        return object()

    def fake_assemble_changed_file_contexts(
        repo_root: Path,
        merge_base: str,
        changed_files: list[ChangedFile],
        *,
        head_ref: str,
        graph: object,
        policy,
    ) -> list[ChangedFileContext]:
        call_log.append(
            (
                "assemble_changed_file_contexts",
                (
                    str(repo_root),
                    merge_base,
                    tuple(cf.path for cf in changed_files),
                    head_ref,
                ),
            )
        )
        return [changed_context]

    def fake_build_changed_test_context_map(
        contexts: list[ChangedFileContext],
    ) -> dict[tuple[str, str], object]:
        call_log.append(
            ("build_changed_test_context_map", tuple(context.path for context in contexts))
        )
        return {}

    def fake_build_impact_assessments(
        contexts: list[ChangedFileContext],
        *,
        policy,
        changed_test_contexts: dict[tuple[str, str], object] | None = None,
    ) -> list[ImpactAssessment]:
        call_log.append(
            (
                "build_impact_assessments",
                (
                    tuple(context.path for context in contexts),
                    changed_test_contexts,
                ),
            )
        )
        return [impact_assessment]

    def fake_build_neighbor_assessments(
        repo_root: Path,
        impacts,
        *,
        graph: object,
    ) -> list[NeighborAssessment]:
        call_log.append(
            ("build_neighbor_assessments", tuple(impact.path for impact in impacts))
        )
        return [neighbor_assessment]

    def fake_build_analysis_health(
        impacts: list[ImpactAssessment],
        neighbors: list[NeighborAssessment],
    ) -> AnalysisHealth:
        call_log.append(
            (
                "build_analysis_health",
                (
                    tuple(impact.path for impact in impacts),
                    tuple(neighbor.path for neighbor in neighbors),
                ),
            )
        )
        return analysis_health

    def fake_build_packet_summary(
        impacts,
        neighbors,
        *,
        review_mode: str,
        packet_profile: str,
        analysis_health: AnalysisHealth | None = None,
    ) -> tuple[str, str, LargeRefactorTriage]:
        call_log.append(
            (
                "build_packet_summary",
                (
                    tuple(impact.path for impact in impacts),
                    tuple(neighbor.path for neighbor in neighbors),
                    review_mode,
                    packet_profile,
                    analysis_health.changed_file_count if analysis_health is not None else None,
                ),
            )
        )
        return (
            "summary text",
            "standard",
            LargeRefactorTriage(enabled=False),
        )

    monkeypatch.setattr(packet_builder_module, "list_project_files", fake_list_project_files)
    monkeypatch.setattr(packet_builder_module, "build_dependency_graph", fake_build_dependency_graph)
    monkeypatch.setattr(
        packet_builder_module,
        "assemble_changed_file_contexts",
        fake_assemble_changed_file_contexts,
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_changed_test_context_map",
        fake_build_changed_test_context_map,
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_impact_assessments",
        fake_build_impact_assessments,
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_neighbor_assessments",
        fake_build_neighbor_assessments,
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_analysis_health",
        fake_build_analysis_health,
    )
    monkeypatch.setattr(
        packet_builder_module,
        "build_packet_summary",
        fake_build_packet_summary,
    )

    analysis_run = build_analysis_run(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=[changed_file],
        head_ref="HEAD",
        review_mode="all",
        packet_profile="standard",
        architectural_memory=MemorySummary(),
        analysis_config=None,
        policy=builtin_default_policy(),
    )

    assert isinstance(analysis_run, AnalysisRun)
    assert analysis_run.summary == "summary text"
    assert analysis_run.triage_mode == "standard"
    assert analysis_run.large_refactor.enabled is False
    assert analysis_run.analysis_health == analysis_health
    assert [context.path for context in analysis_run.changed_file_contexts] == ["src/app.py"]
    assert [impact.path for impact in analysis_run.impact_assessments] == ["src/app.py"]
    assert [neighbor.path for neighbor in analysis_run.neighbor_assessments] == ["src/util.py"]
    assert analysis_run.packet.summary == "summary text"
    assert [impact.path for impact in analysis_run.packet.impacts] == ["src/app.py"]
    assert [neighbor.path for neighbor in analysis_run.packet.neighbors] == ["src/util.py"]

    assert call_log == [
        ("list_project_files", str(tmp_path)),
        ("build_dependency_graph", ("src/app.py", "src/util.py")),
        (
            "assemble_changed_file_contexts",
            (str(tmp_path), "abc123", ("src/app.py",), "HEAD"),
        ),
        ("build_changed_test_context_map", ("src/app.py",)),
        ("build_impact_assessments", (("src/app.py",), {})),
        ("build_neighbor_assessments", ("src/app.py",)),
        ("build_analysis_health", (("src/app.py",), ("src/util.py",))),
        (
            "build_packet_summary",
            (("src/app.py",), ("src/util.py",), "all", "standard", 1),
        ),
    ]



def test_build_review_packet_returns_packet_from_analysis_run(tmp_path: Path, monkeypatch) -> None:
    packet = SimpleNamespace(summary="summary text")
    analysis_run = SimpleNamespace(packet=packet)

    def fake_build_analysis_run(**kwargs):
        assert kwargs["repo_root"] == tmp_path
        assert kwargs["base_ref"] == "main"
        assert kwargs["merge_base"] == "abc123"
        assert kwargs["head_ref"] == "HEAD"
        assert kwargs["review_mode"] == "branch"
        return analysis_run

    monkeypatch.setattr(packet_builder_module, "build_analysis_run", fake_build_analysis_run)

    result = build_review_packet(
        repo_root=tmp_path,
        base_ref="main",
        merge_base="abc123",
        changed_files=[ChangedFile(path="src/app.py", status="M", change_origin="committed")],
        head_ref="HEAD",
        review_mode="branch",
        packet_profile="standard",
        architectural_memory=MemorySummary(),
        analysis_config=None,
        policy=builtin_default_policy(),
    )

    assert result is packet
