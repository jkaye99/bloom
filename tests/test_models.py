from __future__ import annotations

import pytest
from pydantic import ValidationError

from bloom.models import (
    AnalysisHealth,
    ChangedFile,
    FileImpact,
    LlmTarget,
    MissingTest,
    ReviewFinding,
    ReviewPacket,
    ReviewResult,
    ScholarResult,
    ScoutPriority,
    ScoutResult,
)


def test_llm_target_normalizes_provider_and_model() -> None:
    target = LlmTarget(provider="  GeMiNi  ", model="  gemini-3.1-flash-lite-preview  ")

    assert target.provider == "gemini"
    assert target.model == "gemini-3.1-flash-lite-preview"
    assert str(target) == "gemini:gemini-3.1-flash-lite-preview"


def test_llm_target_parse_accepts_valid_target() -> None:
    target = LlmTarget.parse("openai_compatible:gpt-4.1-mini")

    assert target == LlmTarget(
        provider="openai_compatible",
        model="gpt-4.1-mini",
    )


@pytest.mark.parametrize(
    "value",
    [
        "missing-separator",
        ":model-only",
        "provider-only:",
    ],
)
def test_llm_target_parse_rejects_invalid_targets(value: str) -> None:
    with pytest.raises(ValueError, match=r"Invalid LLM target"):
        LlmTarget.parse(value)


def test_changed_file_is_immutable() -> None:
    changed = ChangedFile(
        path="bloom/app.py",
        status="M",
        patch="@@ patch",
        change_origin="committed",
    )

    with pytest.raises(ValidationError):
        changed.path = "bloom/cli.py"


def test_review_packet_model_dump_preserves_nested_shape() -> None:
    packet = ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        architectural_memory={"runs": 1},
        changed_files=[
            ChangedFile(
                path="bloom/app.py",
                status="M",
                patch="@@ patch",
                change_origin="committed",
            )
        ],
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                review_focus_score=8,
                risk_score=5,
            )
        ],
        neighbors=[],
        summary="packet summary",
    )

    assert packet.model_dump() == {
        "repo_root": ".",
        "base_ref": "main",
        "merge_base": "abc123",
        "review_mode": "branch",
        "packet_profile": "standard",
        "triage_mode": "standard",
        "large_refactor": {
            "enabled": False,
            "changed_file_count": 0,
            "distinct_role_count": 0,
            "distinct_cluster_count": 0,
            "behavioral_file_count": 0,
            "role_buckets_touched": [],
            "representative_roles": [],
            "reasons": [],
        },
        "architectural_memory": {
            "runs": 1,
            "known_hotspots": [],
            "recurring_finding_titles": [],
            "recent_architectural_notes": [],
        },
        "changed_files": [
            {
                "path": "bloom/app.py",
                "status": "M",
                "patch": "@@ patch",
                "change_origin": "committed",
                "old_path": None,
            }
        ],
        "impacts": [
            {
                "path": "bloom/app.py",
                "change_origin": "committed",
                "dependencies": [],
                "dependents": [],
                "skeleton": None,
                "compact_skeleton": None,
                "analysis_mode": "unknown",
                "file_role": "general_source",
                "change_kind": "unknown",
                "is_behavioral": False,
                "behavior_reasons": [],
                "related_changed_tests": [],
                "cluster_id": None,
                "cluster_members": [],
                "component_score": None,
                "component_size": None,
                "risk_flags": [],
                "risk_score": 5,
                "risk_reasoning": [],
                "semantic_changes": [],
                "review_focus_score": 8,
                "review_focus_reasons": [],
                "notes": [],
            }
        ],
        "neighbors": [],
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
        "summary": "packet summary",
    }


def test_review_result_model_validate_parses_nested_findings() -> None:
    result = ReviewResult.model_validate(
        {
            "summary": "Summary",
            "overall_risk": "medium",
            "findings": [
                {
                    "category": "correctness",
                    "severity": "medium",
                    "file": "bloom/app.py",
                    "title": "Issue title",
                    "evidence": "Specific evidence",
                    "explanation": "Why it matters",
                    "suggestion": "Suggested follow-up",
                    "confidence": "high",
                }
            ],
            "missing_tests": [{"file": "bloom/app.py", "reason": "No new tests"}],
            "architectural_notes": ["Touches orchestration boundary"],
        }
    )

    assert result == ReviewResult(
        summary="Summary",
        overall_risk="medium",
        findings=[
            ReviewFinding(
                category="correctness",
                severity="medium",
                file="bloom/app.py",
                title="Issue title",
                evidence="Specific evidence",
                explanation="Why it matters",
                suggestion="Suggested follow-up",
                confidence="high",
            )
        ],
        missing_tests=[MissingTest(file="bloom/app.py", reason="No new tests")],
        architectural_notes=["Touches orchestration boundary"],
    )


def test_review_result_model_dump_preserves_shape() -> None:
    result = ReviewResult(
        summary="Summary",
        overall_risk="low",
        findings=[],
        missing_tests=[],
        architectural_notes=["note"],
    )

    assert result.model_dump() == {
        "summary": "Summary",
        "overall_risk": "low",
        "findings": [],
        "missing_tests": [],
        "architectural_notes": ["note"],
    }


def test_scout_result_model_validate_parses_priority_entries() -> None:
    scout = ScoutResult.model_validate(
        {
            "summary": "Scout summary",
            "priority_files": [
                {
                    "path": "bloom/app.py",
                    "change_origin": "committed",
                    "reason": "important",
                }
            ],
        }
    )

    assert scout.model_dump() == {
        "summary": "Scout summary",
        "priority_files": [
            {
                "path": "bloom/app.py",
                "change_origin": "committed",
                "reason": "important",
            }
        ],
    }


def test_scholar_result_model_validate_parses_notes() -> None:
    scholar = ScholarResult.model_validate(
        {
            "summary": "Scholar summary",
            "notes": [
                {
                    "file": "bloom/app.py",
                    "change_origin": "committed",
                    "observations": ["obs"],
                    "observed_risks": ["risk"],
                    "suggested_followups": ["follow-up"],
                }
            ],
        }
    )

    assert scholar.model_dump() == {
        "summary": "Scholar summary",
        "notes": [
            {
                "file": "bloom/app.py",
                "change_origin": "committed",
                "observations": ["obs"],
                "observed_risks": ["risk"],
                "suggested_followups": ["follow-up"],
            }
        ],
    }


def test_review_result_rejects_invalid_risk_level() -> None:
    with pytest.raises(ValidationError) as exc_info:
        ReviewResult(
            summary="Summary",
            overall_risk="unknown",
            findings=[],
            missing_tests=[],
            architectural_notes=[],
        )

    assert "overall_risk" in str(exc_info.value)


def test_scout_priority_rejects_invalid_change_origin() -> None:
    with pytest.raises(ValidationError) as exc_info:
        ScoutPriority.model_validate(
            {
                "path": "bloom/app.py",
                "change_origin": "not-valid",
                "reason": "bad enum",
            }
        )

    assert "change_origin" in str(exc_info.value)


def test_scout_result_rejects_non_dict_priority_entries() -> None:
    with pytest.raises(ValidationError):
        ScoutResult.model_validate(
            {
                "summary": "Scout summary",
                "priority_files": [
                    {
                        "path": "bloom/app.py",
                        "change_origin": "committed",
                        "reason": "important",
                    },
                    "not-a-dict",
                ],
            }
        )


def test_scholar_result_rejects_non_dict_notes() -> None:
    with pytest.raises(ValidationError):
        ScholarResult.model_validate(
            {
                "summary": "Scholar summary",
                "notes": [
                    {
                        "file": "bloom/app.py",
                        "change_origin": "committed",
                        "observations": ["obs"],
                        "observed_risks": ["risk"],
                        "suggested_followups": ["follow-up"],
                    },
                    "not-a-dict",
                ],
            }
        )
