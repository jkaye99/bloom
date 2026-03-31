from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from bloom.models import (
    AnalysisHealth,
    ChangedFile,
    FileImpact,
    LlmTarget,
    ReviewArtifact,
    ReviewFinding,
    ReviewPacket,
    ReviewResult,
    ScholarNote,
    ScholarResult,
    ScoutPriority,
    ScoutResult,
)
from bloom.outputs import print_summary, write_outputs


def make_run(*, repo_root: Path | None = None) -> SimpleNamespace:
    resolved_repo_root = repo_root or Path("/tmp/repo-root")
    changed_files = [
        ChangedFile(
            path="bloom/app.py",
            status="M",
            change_origin="committed",
        )
    ]
    return SimpleNamespace(
        repo_root=resolved_repo_root,
        branch="feature/test",
        mode="branch",
        base_ref="main",
        head_ref="HEAD",
        merge_base="abc123",
        changed_files=changed_files,
        memory_runs_before=1,
        packet=ReviewPacket(
            repo_root=str(resolved_repo_root),
            base_ref="main",
            merge_base="abc123",
            review_mode="branch",
            architectural_memory={"runs": 1},
            changed_files=changed_files,
            impacts=[
                FileImpact(
                    path="bloom/app.py",
                    change_origin="committed",
                    risk_score=5,
                    review_focus_score=8,
                )
            ],
            neighbors=[],
            summary="packet summary",
        ),
        result=ReviewResult(
            summary="review summary",
            overall_risk="medium",
            findings=[
                ReviewFinding(
                    category="correctness",
                    severity="medium",
                    file="bloom/app.py",
                    title="Issue",
                    evidence="evidence",
                    explanation="why",
                    suggestion="fix",
                    confidence="high",
                )
            ],
            missing_tests=[],
            architectural_notes=["note"],
        ),
        scout_result=ScoutResult(
            summary="scout summary",
            priority_files=[
                ScoutPriority(
                    path="bloom/app.py",
                    change_origin="committed",
                    reason="important",
                )
            ],
        ),
        scholar_result=ScholarResult(
            summary="scholar summary",
            notes=[
                ScholarNote(
                    file="bloom/app.py",
                    change_origin="committed",
                    observations=["obs"],
                    observed_risks=["risk"],
                    suggested_followups=["follow"],
                )
            ],
        ),
        scout_target=LlmTarget(provider="gemini", model="gemini-3.1-flash-lite-preview"),
        scholar_target=LlmTarget(provider="gemini", model="gemini-3.1-flash-lite-preview"),
        scribe_target=LlmTarget(provider="gemini", model="gemini-3.1-flash-lite-preview"),
        stage_timings={"scout": 0.8, "scholar": 6.2, "scribe": 3.1},
    )


def test_write_outputs_writes_model_backed_artifacts(tmp_path: Path) -> None:
    run = make_run()

    json_out = tmp_path / "review.json"
    md_out = tmp_path / "review.md"
    packet_out = tmp_path / "review_packet.json"
    debug_out = tmp_path / "review_llm_debug.json"

    write_outputs(
        run,
        json_out=json_out,
        md_out=md_out,
        packet_out=packet_out,
        debug_llm_out=debug_out,
    )

    packet_payload = json.loads(packet_out.read_text(encoding="utf-8"))
    assert packet_payload["summary"] == "packet summary"
    assert packet_payload["changed_files"][0]["path"] == "bloom/app.py"

    review_payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert review_payload["summary"] == "review summary"
    assert review_payload["findings"][0]["title"] == "Issue"
    assert review_payload["meta"]["stage_timings"] == {"scout": 0.8, "scholar": 6.2, "scribe": 3.1}
    assert review_payload["meta"]["analysis_health"]["inline_comment_safe"] is True
    artifact = ReviewArtifact.model_validate(review_payload)
    assert artifact.summary == "review summary"

    debug_payload = json.loads(debug_out.read_text(encoding="utf-8"))
    assert debug_payload == {
        "models": {
            "scout": "gemini:gemini-3.1-flash-lite-preview",
            "scholar": "gemini:gemini-3.1-flash-lite-preview",
            "scribe": "gemini:gemini-3.1-flash-lite-preview",
        },
        "scout": {
            "summary": "scout summary",
            "priority_files": [
                {
                    "path": "bloom/app.py",
                    "change_origin": "committed",
                    "reason": "important",
                }
            ],
        },
        "scholar": {
            "summary": "scholar summary",
            "notes": [
                {
                    "file": "bloom/app.py",
                    "change_origin": "committed",
                    "observations": ["obs"],
                    "observed_risks": ["risk"],
                    "suggested_followups": ["follow"],
                }
            ],
        },
    }

    markdown = md_out.read_text(encoding="utf-8")
    assert "# PR Review" in markdown
    assert "**Overall risk:** medium" in markdown
    assert "Issue" in markdown




def test_write_outputs_does_not_emit_trace_by_default(tmp_path: Path) -> None:
    run = make_run(repo_root=tmp_path)

    write_outputs(run)

    assert not (tmp_path / "review_trace.json").exists()


def test_write_outputs_writes_trace_artifact_when_requested(tmp_path: Path, monkeypatch) -> None:
    from bloom.trace import ReviewTraceArtifact, ReviewTraceMeta, PublishSafetyHook

    run = make_run(repo_root=tmp_path)

    def fake_trace(_run):
        return ReviewTraceArtifact(
            meta=ReviewTraceMeta(
                stage_timings={"scout": 0.8},
                analysis_health=AnalysisHealth(),
                publish_safety=PublishSafetyHook(
                    inline_comment_safe=True,
                    recommended_publishing_mode="inline_comments",
                    guidance="ok",
                ),
                memory_update_policy="full",
            ),
            changed_file_contexts=[],
            impact_assessments=[],
            neighbor_assessments=[],
            analysis_issues=[],
            priority_selection_reasons=[],
        )

    monkeypatch.setattr("bloom.outputs.build_review_trace_artifact", fake_trace)

    write_outputs(run, trace_out="review_trace.json")

    trace_payload = json.loads((tmp_path / "review_trace.json").read_text(encoding="utf-8"))
    assert trace_payload["meta"]["publish_safety"]["recommended_publishing_mode"] == "inline_comments"

def test_write_outputs_resolves_relative_paths_from_repo_root(tmp_path: Path, monkeypatch) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    run = make_run(repo_root=repo_root)

    cwd = tmp_path / "elsewhere"
    cwd.mkdir()
    monkeypatch.chdir(cwd)

    write_outputs(
        run,
        json_out="artifacts/review.json",
        md_out="artifacts/review.md",
        packet_out="artifacts/review_packet.json",
        debug_llm_out="artifacts/review_llm_debug.json",
    )

    assert (repo_root / "artifacts" / "review.json").exists()
    assert (repo_root / "artifacts" / "review.md").exists()
    assert (repo_root / "artifacts" / "review_packet.json").exists()
    assert (repo_root / "artifacts" / "review_llm_debug.json").exists()
    assert not (cwd / "artifacts" / "review.json").exists()


def test_print_summary_includes_head_ref(capsys) -> None:
    run = make_run()

    print_summary(run)

    output = capsys.readouterr().out
    assert "Base: main" in output
    assert "Head: HEAD" in output
    assert "Stage timings:" in output
    assert "Scout: 0.8s" in output
    assert "Scholar: 6.2s" in output
    assert "Scribe: 3.1s" in output
