from __future__ import annotations

from bloom.models import (
    ChangedFile,
    FileImpact,
    LargeRefactorTriage,
    ReviewPacket,
)
from bloom.review import run_review_pipeline


class _FakeProvider:
    def __init__(self, payload: dict):
        self.payload = payload

    def generate_json(self, *, system_prompt: str, user_prompt: str):
        return self.payload


def _packet() -> ReviewPacket:
    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        packet_profile="standard",
        triage_mode="standard",
        large_refactor=LargeRefactorTriage(),
        architectural_memory={"runs": 0},
        changed_files=[
            ChangedFile(
                path="bloom/analysis/review_facts.py",
                status="A",
                change_origin="committed",
            )
        ],
        impacts=[
            FileImpact(
                path="bloom/analysis/review_facts.py",
                change_origin="committed",
                file_role="analysis_boundary",
                change_kind="file_addition",
                is_behavioral=True,
                behavior_reasons=["New review-analysis logic was added."],
                review_focus_score=10,
                risk_score=8,
            )
        ],
        neighbors=[],
        summary="1 changed file entry analyzed.",
    )


def test_run_review_pipeline_ignores_extra_scout_priority_file_fields() -> None:
    scout_provider = _FakeProvider(
        {
            "priority_files": [
                {
                    "path": "bloom/analysis/review_facts.py",
                    "change_origin": "committed",
                    "status": "A",
                    "reason": "Central new analysis module.",
                }
            ],
            "summary": "Focus on the new analysis module.",
        }
    )
    scholar_provider = _FakeProvider(
        {
            "summary": "No deep concerns beyond the new analysis boundary.",
            "notes": [
                {
                    "file": "bloom/analysis/review_facts.py",
                    "change_origin": "committed",
                    "observations": ["New analysis layer added."],
                    "observed_risks": [],
                    "suggested_followups": [],
                    "extra_field": "ignored",
                }
            ],
        }
    )
    scribe_provider = _FakeProvider(
        {
            "summary": "No strong issue found.",
            "overall_risk": "low",
            "findings": [],
            "missing_tests": [],
            "architectural_notes": [],
            "ignored_field": True,
        }
    )

    result, scout_result, scholar_result, stage_timings = run_review_pipeline(
        scout_provider=scout_provider,
        scholar_provider=scholar_provider,
        scribe_provider=scribe_provider,
        packet=_packet(),
    )

    assert result.findings == []
    assert scholar_result.summary.startswith("No deep concerns")
    assert len(scout_result.priority_files) == 1
    assert scout_result.priority_files[0].path == "bloom/analysis/review_facts.py"
    assert scout_result.priority_files[0].change_origin == "committed"
    assert scout_result.priority_files[0].reason == "Central new analysis module."
