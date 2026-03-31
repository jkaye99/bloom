from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from bloom.analysis.models import AnalysisIssue, ChangedFileContext, ImpactAssessment, NeighborAssessment
from bloom.models import (
    AnalysisHealth,
    ChangedFile,
    FileImpact,
    LlmTarget,
    MemorySummary,
    ReviewPacket,
    ScoutPriority,
    ScoutResult,
)
from bloom.policy import ReviewPolicy
from bloom.trace import build_review_trace_artifact, publish_safety_hook



def _make_run(tmp_path: Path, *, inline_comment_safe: bool) -> SimpleNamespace:
    changed_files = [
        ChangedFile(path="bloom/app.py", status="M", change_origin="committed")
    ]
    changed_context = ChangedFileContext(
        changed_file=changed_files[0],
        path="bloom/app.py",
        analysis_mode="skeleton",
        prompt_skeleton="def app(): ...",
        compact_skeleton="app()",
        analysis_issues=[],
    )
    impact_assessment = ImpactAssessment(
        path="bloom/app.py",
        change_origin="committed",
        analysis_mode="skeleton",
        prompt_skeleton="def app(): ...",
        compact_skeleton="app()",
    )
    neighbor_assessment = NeighborAssessment(
        path="bloom/util.py",
        selection_reason="dependency",
        relation="dependency",
        analysis_mode="skeleton",
        rendered_context="def util(): ...",
        analysis_issues=[],
    )
    analysis_health = AnalysisHealth(
        changed_file_count=1,
        neighbor_file_count=1,
        inline_comment_safe=inline_comment_safe,
        summary_warning=None if inline_comment_safe else "degraded analysis",
    )
    packet = ReviewPacket(
        repo_root=str(tmp_path),
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        architectural_memory=MemorySummary(runs=0),
        changed_files=changed_files,
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                review_focus_score=7,
                risk_score=6,
            )
        ],
        neighbors=[],
        analysis_health=analysis_health,
        summary="packet summary",
    )
    analysis_run = SimpleNamespace(
        changed_file_contexts=[changed_context],
        impact_assessments=[impact_assessment],
        neighbor_assessments=[neighbor_assessment],
        analysis_health=analysis_health,
        packet=packet,
    )
    return SimpleNamespace(
        repo_root=tmp_path,
        branch="feature/test",
        mode="branch",
        base_ref="main",
        head_ref="HEAD",
        merge_base="abc123",
        changed_files=changed_files,
        memory_runs_before=0,
        analysis_run=analysis_run,
        packet=packet,
        result=SimpleNamespace(summary="review summary", overall_risk="medium", findings=[]),
        scout_result=ScoutResult(
            summary="",
            priority_files=[
                ScoutPriority(
                    path="bloom/app.py",
                    change_origin="committed",
                    reason="important entrypoint",
                )
            ],
        ),
        scholar_result=SimpleNamespace(summary="", notes=[]),
        scout_target=LlmTarget(provider="gemini", model="gemini-3.1-flash-lite-preview"),
        scholar_target=LlmTarget(provider="gemini", model="gemini-3.1-flash-lite-preview"),
        scribe_target=LlmTarget(provider="gemini", model="gemini-3.1-flash-lite-preview"),
        policy=ReviewPolicy(),
        memory_update_policy="full",
        stage_timings={"scout": 0.1, "scholar": 0.2, "scribe": 0.3},
    )



def test_publish_safety_hook_recommends_summary_only_for_unsafe_analysis() -> None:
    hook = publish_safety_hook(
        AnalysisHealth(inline_comment_safe=False, summary_warning="degraded analysis")
    )

    assert hook.inline_comment_safe is False
    assert hook.recommended_publishing_mode == "summary_only"



def test_build_review_trace_artifact_serializes_intermediate_structures(monkeypatch, tmp_path: Path) -> None:
    import bloom.trace as trace_module

    run = _make_run(tmp_path, inline_comment_safe=False)

    monkeypatch.setattr(
        trace_module,
        "assemble_changed_file_contexts",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("trace should not re-run changed-file assembly")),
        raising=False,
    )
    monkeypatch.setattr(
        trace_module,
        "build_impact_assessments",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("trace should not re-run impact building")),
        raising=False,
    )
    monkeypatch.setattr(
        trace_module,
        "build_neighbor_assessments",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("trace should not re-run neighbor selection")),
        raising=False,
    )

    trace = build_review_trace_artifact(run)

    assert trace.meta.memory_update_policy == "full"
    assert trace.meta.publish_safety.inline_comment_safe is False
    assert trace.meta.publish_safety.recommended_publishing_mode == "summary_only"
    assert [item.path for item in trace.changed_file_contexts] == ["bloom/app.py"]
    assert [item.path for item in trace.impact_assessments] == ["bloom/app.py"]
    assert [item.path for item in trace.neighbor_assessments] == ["bloom/util.py"]
    assert trace.priority_selection_reasons[0].reason == "important entrypoint"

    payload = trace.model_dump()
    assert payload["meta"]["publish_safety"]["recommended_publishing_mode"] == "summary_only"
    assert payload["priority_selection_reasons"][0]["stage"] == "scout"



def test_build_review_trace_artifact_aggregates_analysis_issues_from_contexts_and_neighbors(tmp_path: Path) -> None:
    run = _make_run(tmp_path, inline_comment_safe=True)
    context_issue = AnalysisIssue(
        stage="gather",
        path="bloom/app.py",
        code="raw_fallback_used",
        message="used raw fallback",
        severity="info",
        degraded_to="raw_fallback",
    )
    neighbor_issue = AnalysisIssue(
        stage="neighbor_context",
        path="bloom/util.py",
        code="neighbor_render_failed",
        message="neighbor render failed",
        severity="warning",
        degraded_to="unavailable",
    )
    run.analysis_run.changed_file_contexts = [
        run.analysis_run.changed_file_contexts[0].model_copy(update={"analysis_issues": [context_issue]})
    ]
    run.analysis_run.neighbor_assessments = [
        run.analysis_run.neighbor_assessments[0].model_copy(update={"analysis_issues": [neighbor_issue]})
    ]

    trace = build_review_trace_artifact(run)

    assert [(issue.path, issue.code) for issue in trace.analysis_issues] == [
        ("bloom/app.py", "raw_fallback_used"),
        ("bloom/util.py", "neighbor_render_failed"),
    ]
