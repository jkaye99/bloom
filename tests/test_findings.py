from __future__ import annotations

from bloom.findings import refine_review_result
from bloom.models import (
    ChangedFile,
    FileImpact,
    ReviewFinding,
    ReviewPacket,
    ReviewResult,
)


def make_packet() -> ReviewPacket:
    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        packet_profile="standard",
        architectural_memory={"runs": 0},
        changed_files=[
            ChangedFile(path="bloom/analysis/packet_builder.py", status="M", change_origin="committed"),
            ChangedFile(path="bloom/prompts/serializers.py", status="M", change_origin="committed"),
        ],
        impacts=[
            FileImpact(
                path="bloom/analysis/packet_builder.py",
                change_origin="committed",
                file_role="analysis_engine",
                change_kind="behavior_update",
                is_behavioral=True,
                dependents=["bloom/prompts/serializers.py"],
                notes=["[context] 1 dependent also updated in this change set: bloom/prompts/serializers.py."],
                review_focus_score=8,
                risk_score=6,
            )
        ],
        neighbors=[],
        summary="packet",
    )


def test_refine_review_result_demotes_generic_consumer_compatibility_warning() -> None:
    result = ReviewResult(
        summary="summary",
        overall_risk="medium",
        findings=[
            ReviewFinding(
                category="correctness",
                severity="medium",
                file="bloom/analysis/packet_builder.py",
                title="Downstream consumers must be updated",
                evidence="ReviewPacket content changed and downstream consumers must be updated.",
                explanation="Other external callers, if any, should be checked for compatibility.",
                suggestion="Verify all consumers of the packet builder output.",
                confidence="medium",
            )
        ],
        missing_tests=[],
        architectural_notes=[],
    )

    refined = refine_review_result(make_packet(), result)

    assert refined.findings == []
    assert refined.architectural_notes
    assert "Generic consumer-compatibility caution" in refined.architectural_notes[0]


def test_refine_review_result_keeps_consumer_warning_with_specific_mismatched_path() -> None:
    result = ReviewResult(
        summary="summary",
        overall_risk="medium",
        findings=[
            ReviewFinding(
                category="correctness",
                severity="medium",
                file="bloom/analysis/packet_builder.py",
                title="serializer consumer still expects old field",
                evidence="bloom/prompts/serializers.py still reads component_members while the producer no longer emits it.",
                explanation="That is a specific producer/consumer mismatch visible in the packet-backed change set.",
                suggestion="Update bloom/prompts/serializers.py to match the new packet fields.",
                confidence="medium",
            )
        ],
        missing_tests=[],
        architectural_notes=[],
    )

    refined = refine_review_result(make_packet(), result)

    assert len(refined.findings) == 1
    assert refined.architectural_notes == []


def test_refine_review_result_handles_custom_role_finding_without_crashing() -> None:
    packet = ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        packet_profile="standard",
        architectural_memory={"runs": 0},
        changed_files=[
            ChangedFile(path="src/serve/handler.py", status="M", change_origin="committed"),
        ],
        impacts=[
            FileImpact(
                path="src/serve/handler.py",
                change_origin="committed",
                file_role="interface_layer",
                change_kind="structural_update",
                is_behavioral=False,
                review_focus_score=4,
                risk_score=2,
            )
        ],
        neighbors=[],
        summary="packet",
    )
    result = ReviewResult(
        summary="summary",
        overall_risk="medium",
        findings=[
            ReviewFinding(
                category="maintainability",
                severity="low",
                file="src/serve/handler.py",
                title="Keep serve role semantics clear",
                evidence="Custom role touching request handling was updated.",
                explanation="This is a repo-specific layer classification.",
                suggestion="Document the intended boundary clearly.",
                confidence="low",
            )
        ],
        missing_tests=[],
        architectural_notes=[],
    )

    refined = refine_review_result(packet, result)

    assert refined.findings == [] or refined.findings[0].file == "src/serve/handler.py"
    assert refined.architectural_notes or refined.findings


def test_refine_review_result_uses_change_origin_specific_impacts() -> None:
    packet = ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        packet_profile="standard",
        architectural_memory={"runs": 0},
        changed_files=[
            ChangedFile(path="src/app.py", status="M", change_origin="committed"),
            ChangedFile(path="src/app.py", status="M", change_origin="unstaged"),
        ],
        impacts=[
            FileImpact(
                path="src/app.py",
                change_origin="committed",
                file_role="general_source",
                change_kind="behavior_update",
                is_behavioral=True,
                review_focus_score=7,
                risk_score=6,
                behavior_reasons=["Concrete change."],
            ),
            FileImpact(
                path="src/app.py",
                change_origin="unstaged",
                file_role="general_source",
                change_kind="rename_only",
                is_behavioral=False,
                review_focus_score=1,
                risk_score=1,
            ),
        ],
        neighbors=[],
        summary="packet",
    )
    result = ReviewResult(
        summary="summary",
        overall_risk="medium",
        findings=[
            ReviewFinding(
                category="architecture",
                severity="low",
                file="src/app.py",
                change_origin="unstaged",
                title="Migration caution",
                evidence="Broad refactor may require review.",
                explanation="Generic migration concern.",
                suggestion="Verify behavior.",
                confidence="low",
            ),
            ReviewFinding(
                category="correctness",
                severity="medium",
                file="src/app.py",
                change_origin="committed",
                title="Concrete mismatch",
                evidence="Specific packet evidence.",
                explanation="Concrete issue on committed change.",
                suggestion="Fix it.",
                confidence="medium",
            ),
        ],
        missing_tests=[],
        architectural_notes=[],
    )

    refined = refine_review_result(packet, result)

    assert len(refined.findings) == 1
    assert refined.findings[0].change_origin == "committed"
    assert any("src/app.py [unstaged]" in note for note in refined.architectural_notes)


def test_refine_review_result_demotes_consumer_warning_for_version_and_symbol_tokens() -> None:
    result = ReviewResult(
        summary="summary",
        overall_risk="medium",
        findings=[
            ReviewFinding(
                category="correctness",
                severity="medium",
                file="bloom/analysis/packet_builder.py",
                title="Downstream consumers must be updated",
                evidence="Ensure compatibility with v1.2 and foo.bar semantics.",
                explanation="Other callers, if any, should be checked for compatibility.",
                suggestion="Verify all consumers of the packet builder output.",
                confidence="medium",
            )
        ],
        missing_tests=[],
        architectural_notes=[],
    )

    refined = refine_review_result(make_packet(), result)

    assert refined.findings == []
    assert any("Generic consumer-compatibility caution" in note for note in refined.architectural_notes)
