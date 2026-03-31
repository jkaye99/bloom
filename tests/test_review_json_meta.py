from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from bloom.models import (
    LlmTarget,
    MemorySummary,
    ReviewArtifact,
    ReviewPacket,
    ReviewResult,
    ScoutResult,
    ScholarResult,
)
from bloom.outputs import _build_review_json, write_outputs


def _make_run(tmp_path: Path, *, stage_timings: dict[str, float] | None = None) -> SimpleNamespace:
    packet = ReviewPacket(
        repo_root=str(tmp_path),
        base_ref="main",
        merge_base="abc123",
        review_mode="all",
        architectural_memory=MemorySummary(runs=0),
        changed_files=[],
        impacts=[],
        neighbors=[],
        summary="packet summary",
    )
    result = ReviewResult(
        summary="looks good",
        overall_risk="low",
        findings=[],
        missing_tests=[],
        architectural_notes=[],
    )
    scout_result = ScoutResult(summary="", priority_files=[])
    scholar_result = ScholarResult(summary="", notes=[])
    target = LlmTarget(provider="gemini", model="gemini-3.1-flash-lite-preview")
    return SimpleNamespace(
        repo_root=tmp_path,
        branch="main",
        mode="all",
        packet=packet,
        base_ref="main",
        head_ref="HEAD",
        merge_base="abc123",
        changed_files=[],
        memory_runs_before=0,
        result=result,
        scout_result=scout_result,
        scholar_result=scholar_result,
        scout_target=target,
        scholar_target=target,
        scribe_target=target,
        stage_timings=stage_timings or {},
    )


def test_build_review_json_includes_meta_stage_timings(tmp_path: Path) -> None:
    run = _make_run(tmp_path, stage_timings={"scout": 0.8, "scholar": 6.2, "scribe": 3.1})
    data = json.loads(_build_review_json(run))

    assert data == {
        "meta": {
            "stage_timings": {"scout": 0.8, "scholar": 6.2, "scribe": 3.1},
            "analysis_health": {
                "changed_file_count": 0,
                "neighbor_file_count": 0,
                "degraded_changed_file_count": 0,
                "degraded_neighbor_file_count": 0,
                "raw_fallback_count": 0,
                "unavailable_count": 0,
                "unavailable_changed_file_count": 0,
                "issue_counts_by_code": {},
                "issue_counts_by_stage": {},
                "inline_comment_safe": True,
                "summary_warning": None,
            },
        },
        "summary": "looks good",
        "overall_risk": "low",
        "findings": [],
        "missing_tests": [],
        "architectural_notes": [],
    }


def test_build_review_json_includes_empty_meta_when_no_stage_timings(tmp_path: Path) -> None:
    run = _make_run(tmp_path)
    data = json.loads(_build_review_json(run))

    assert data["meta"] == {
        "stage_timings": {},
        "analysis_health": {
            "changed_file_count": 0,
            "neighbor_file_count": 0,
            "degraded_changed_file_count": 0,
            "degraded_neighbor_file_count": 0,
            "raw_fallback_count": 0,
            "unavailable_count": 0,
            "unavailable_changed_file_count": 0,
            "issue_counts_by_code": {},
            "issue_counts_by_stage": {},
            "inline_comment_safe": True,
            "summary_warning": None,
        },
    }


def test_write_outputs_review_json_uses_review_artifact_payload(tmp_path: Path) -> None:
    run = _make_run(tmp_path, stage_timings={"scout": 0.8, "scholar": 6.2, "scribe": 3.1})

    write_outputs(
        run,
        json_out="review.json",
        md_out="review.md",
        packet_out="review_packet.json",
        debug_llm_out="review_llm_debug.json",
    )

    review_path = tmp_path / "review.json"
    assert review_path.exists()
    data = json.loads(review_path.read_text())
    assert data["summary"] == "looks good"
    assert data["overall_risk"] == "low"
    assert data["meta"]["stage_timings"] == {"scout": 0.8, "scholar": 6.2, "scribe": 3.1}
    artifact = ReviewArtifact.model_validate(data)
    assert artifact.summary == "looks good"


def test_write_outputs_packet_json_unchanged(tmp_path: Path) -> None:
    run = _make_run(tmp_path, stage_timings={"scout": 1.0, "scholar": 2.0, "scribe": 3.0})

    write_outputs(run)

    packet_data = json.loads((tmp_path / "review_packet.json").read_text())
    assert packet_data["summary"] == "packet summary"


def test_write_outputs_markdown_unchanged(tmp_path: Path) -> None:
    run = _make_run(tmp_path, stage_timings={"scout": 1.0, "scholar": 2.0, "scribe": 3.0})

    write_outputs(run)

    md = (tmp_path / "review.md").read_text()
    assert "# PR Review" in md
    assert "**Overall risk:** low" in md
