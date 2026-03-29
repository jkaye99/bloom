from __future__ import annotations

import pytest
from pydantic import ValidationError

from bloom.missing_tests import synthesize_missing_tests
from bloom.models import ChangedFile, FileImpact, ReviewPacket, SemanticChange


def make_packet(impacts: list[FileImpact]) -> ReviewPacket:
    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        packet_profile="standard",
        architectural_memory={"runs": 0},
        changed_files=[
            ChangedFile(path=impact.path, status="M", change_origin=impact.change_origin)
            for impact in impacts
        ],
        impacts=impacts,
        neighbors=[],
        summary="packet",
    )


def test_synthesize_missing_tests_skips_optional_runtime_plumbing_signature_change() -> None:
    impact = FileImpact(
        path="bloom/app.py",
        change_origin="committed",
        file_role="workflow_orchestration",
        change_kind="behavior_update",
        is_behavioral=True,
        behavior_reasons=["Non-annotation signature changes can alter callers or runtime behavior."],
        review_focus_score=7,
        risk_score=5,
        semantic_changes=[
            SemanticChange(
                kind="signature_changed",
                item_kind="Function",
                item_name="run_review_job",
                detail="Signature changed.",
                old_value="run_review_job(repo: str | Path = '.', base: str | None = None, mode: str = 'all')",
                new_value="run_review_job(repo: str | Path = '.', base: str | None = None, mode: str = 'all', packet_profile: PacketProfile | None = None)",
            )
        ],
    )

    result = synthesize_missing_tests(make_packet([impact]), [])

    assert result == []


def test_synthesize_missing_tests_keeps_behavioral_runtime_change_without_related_tests() -> None:
    impact = FileImpact(
        path="bloom/app.py",
        change_origin="committed",
        file_role="workflow_orchestration",
        change_kind="behavior_update",
        is_behavioral=True,
        behavior_reasons=["Changed file sits on a behavior-bearing runtime boundary."],
        review_focus_score=8,
        risk_score=6,
        semantic_changes=[
            SemanticChange(
                kind="item_added",
                item_kind="Function",
                item_name="new_branching_logic",
                detail="New function added.",
            )
        ],
    )

    result = synthesize_missing_tests(make_packet([impact]), [])

    assert len(result) == 1
    assert result[0].file == "bloom/app.py"


def test_file_impact_rejects_unknown_file_role() -> None:
    with pytest.raises(ValidationError):
        FileImpact(
            path="src/serve/handler.py",
            change_origin="committed",
            file_role="serving_layer",
            change_kind="behavior_update",
            is_behavioral=True,
            behavior_reasons=["Changed file sits on a custom serving boundary."],
            review_focus_score=7,
            risk_score=5,
            semantic_changes=[
                SemanticChange(
                    kind="item_added",
                    item_kind="Function",
                    item_name="handle_request",
                    detail="New function added.",
                )
            ],
        )


def test_synthesize_missing_tests_respects_change_origin_specific_related_tests() -> None:
    impacts = [
        FileImpact(
            path="src/app.py",
            change_origin="committed",
            file_role="general_source",
            change_kind="behavior_update",
            is_behavioral=True,
            related_changed_tests=["tests/test_app.py"],
            behavior_reasons=["Committed change has test coverage."],
            review_focus_score=8,
            risk_score=6,
        ),
        FileImpact(
            path="src/app.py",
            change_origin="unstaged",
            file_role="general_source",
            change_kind="behavior_update",
            is_behavioral=True,
            behavior_reasons=["Unstaged change lacks tests."],
            review_focus_score=7,
            risk_score=5,
        ),
    ]

    result = synthesize_missing_tests(make_packet(impacts), [])

    assert len(result) == 1
    assert result[0].file == "src/app.py"
    assert result[0].change_origin == "unstaged"