from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from bloom.models import ReviewResult, ScholarResult, ScoutResult
from bloom.review import run_review_pipeline


# ---------------------------------------------------------------------------
# Timing capture in run_review_pipeline
# ---------------------------------------------------------------------------


def _make_stub_pipeline(monkeypatch):
    """Patch run_review_pipeline's dependencies so it runs without real LLMs."""
    import bloom.review as review_module

    monkeypatch.setattr(review_module, "build_scout_prompt", lambda packet: "SCOUT")
    monkeypatch.setattr(review_module, "build_scholar_prompt", lambda packet, priorities: "SCHOLAR")
    monkeypatch.setattr(review_module, "build_scribe_prompt", lambda packet, priorities, scout, scholar: "SCRIBE")

    def fake_validate(model_type, payload, *, stage_name):
        if stage_name == "scout":
            return ScoutResult(summary="", priority_files=[])
        if stage_name == "scholar":
            return ScholarResult(summary="", notes=[])
        if stage_name == "scribe":
            return ReviewResult(
                summary="",
                overall_risk="low",
                findings=[],
                missing_tests=[],
                architectural_notes=[],
            )
        raise AssertionError(stage_name)

    monkeypatch.setattr(review_module, "validate_model_payload", fake_validate)
    monkeypatch.setattr(review_module, "ordered_priority_entries", lambda packet, scout: [])
    monkeypatch.setattr(review_module, "scholar_priority_entries", lambda entries: [])
    monkeypatch.setattr(review_module, "synthesize_missing_tests", lambda packet, tests: [])
    monkeypatch.setattr(review_module, "refine_review_result", lambda packet, result: result)


class _Provider:
    def generate_json(self, *, system_prompt: str, user_prompt: str) -> dict:
        return {}


def test_run_review_pipeline_returns_four_tuple(monkeypatch) -> None:
    _make_stub_pipeline(monkeypatch)
    packet = SimpleNamespace()

    result = run_review_pipeline(
        scout_provider=_Provider(),
        scholar_provider=_Provider(),
        scribe_provider=_Provider(),
        packet=packet,
    )

    assert len(result) == 4
    review_result, scout_result, scholar_result, stage_timings = result
    assert isinstance(stage_timings, dict)
    assert review_result.overall_risk == "low"
    assert scout_result.priority_files == []
    assert scholar_result.notes == []


def test_stage_timings_contains_all_three_stages(monkeypatch) -> None:
    _make_stub_pipeline(monkeypatch)

    _, _, _, timings = run_review_pipeline(
        scout_provider=_Provider(),
        scholar_provider=_Provider(),
        scribe_provider=_Provider(),
        packet=SimpleNamespace(),
    )

    assert "scout" in timings
    assert "scholar" in timings
    assert "scribe" in timings


def test_stage_timings_are_non_negative_floats(monkeypatch) -> None:
    _make_stub_pipeline(monkeypatch)

    _, _, _, timings = run_review_pipeline(
        scout_provider=_Provider(),
        scholar_provider=_Provider(),
        scribe_provider=_Provider(),
        packet=SimpleNamespace(),
    )

    for stage, t in timings.items():
        assert isinstance(t, float), f"{stage} timing is not a float: {t!r}"
        assert t >= 0.0, f"{stage} timing is negative: {t}"


# ---------------------------------------------------------------------------
# print_summary timing output
# ---------------------------------------------------------------------------


def _make_run(stage_timings: dict) -> SimpleNamespace:
    from pathlib import Path

    return SimpleNamespace(
        repo_root=Path("/repo"),
        branch="main",
        mode="all",
        packet=SimpleNamespace(packet_profile="standard"),
        base_ref="main",
        head_ref="HEAD",
        merge_base="abc123",
        changed_files=[],
        memory_runs_before=0,
        result=SimpleNamespace(summary="ok", overall_risk="low", findings=[]),
        scout_target="scout-model",
        scholar_target="scholar-model",
        scribe_target="scribe-model",
        stage_timings=stage_timings,
    )


def test_print_summary_shows_stage_timings(capsys) -> None:
    from bloom.outputs import print_summary

    run = _make_run({"scout": 0.8, "scholar": 6.2, "scribe": 3.1})
    print_summary(run)

    captured = capsys.readouterr().out
    assert "Stage timings:" in captured
    assert "Scout: 0.8s" in captured
    assert "Scholar: 6.2s" in captured
    assert "Scribe: 3.1s" in captured


def test_print_summary_omits_timing_section_when_empty(capsys) -> None:
    from bloom.outputs import print_summary

    run = _make_run({})
    print_summary(run)

    captured = capsys.readouterr().out
    assert "Stage timings:" not in captured


def test_print_summary_handles_partial_timings(capsys) -> None:
    from bloom.outputs import print_summary

    run = _make_run({"scout": 1.0})
    print_summary(run)

    captured = capsys.readouterr().out
    assert "Scout: 1.0s" in captured
    assert "Scholar: 6.2s" not in captured
    assert "Scribe: 3.1s" not in captured
