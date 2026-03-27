from __future__ import annotations

import json
from pathlib import Path

import pytest

from bloom.eval_cli import main as eval_cli_main
from bloom.evals import (
    evaluate_review_quality,
    load_review_artifacts,
)
from bloom.models import (
    ChangedFile,
    FileImpact,
    LargeRefactorTriage,
    MissingTest,
    ReviewDebugArtifact,
    ReviewDebugModels,
    ReviewFinding,
    ReviewPacket,
    ReviewResult,
    ScholarNote,
    ScholarResult,
    ScoutPriority,
    ScoutResult,
)


def make_packet() -> ReviewPacket:
    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        packet_profile="standard",
        triage_mode="large_refactor",
        large_refactor=LargeRefactorTriage(
            enabled=True,
            changed_file_count=11,
            distinct_role_count=5,
            distinct_cluster_count=4,
            behavioral_file_count=4,
            role_buckets_touched=[
                "runtime_orchestration",
                "provider_behavior",
                "settings_configuration",
                "analysis_boundary",
                "test_support",
            ],
            representative_roles=[
                "runtime_orchestration",
                "provider_behavior",
                "settings_configuration",
                "analysis_boundary",
                "test_support",
            ],
            reasons=["broad refactor benchmark"],
        ),
        architectural_memory={"runs": 2},
        changed_files=[
            ChangedFile(path="bloom/app.py", status="M", change_origin="committed"),
            ChangedFile(
                path="bloom/providers/json_utils.py",
                status="M",
                change_origin="committed",
            ),
            ChangedFile(
                path="bloom/analysis/lorekeeper_adapter.py",
                status="M",
                change_origin="committed",
            ),
            ChangedFile(
                path="tests/test_provider_json_utils.py",
                status="M",
                change_origin="committed",
            ),
        ],
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                file_role="runtime_orchestration",
                change_kind="behavior_update",
                is_behavioral=True,
                behavior_reasons=["Runtime orchestration changed."],
                cluster_id="cluster:runtime",
                component_members=["bloom/app.py"],
                cluster_members=["bloom/app.py"],
                risk_score=7,
                review_focus_score=8,
            ),
            FileImpact(
                path="bloom/providers/json_utils.py",
                change_origin="committed",
                file_role="provider_behavior",
                change_kind="behavior_update",
                is_behavioral=True,
                behavior_reasons=["Provider JSON repair changed."],
                cluster_id="cluster:provider",
                component_members=["bloom/providers/json_utils.py"],
                cluster_members=["bloom/providers/json_utils.py"],
                risk_score=8,
                review_focus_score=9,
                related_changed_tests=["tests/test_provider_json_utils.py"],
            ),
            FileImpact(
                path="bloom/analysis/lorekeeper_adapter.py",
                change_origin="committed",
                file_role="analysis_boundary",
                change_kind="behavior_update",
                is_behavioral=True,
                behavior_reasons=["Adapter boundary remains rigid."],
                cluster_id="cluster:analysis",
                component_members=["bloom/analysis/lorekeeper_adapter.py"],
                cluster_members=["bloom/analysis/lorekeeper_adapter.py"],
                risk_score=6,
                review_focus_score=7,
                notes=["[analysis] Adapter boundary still assumes a rigid Lorekeeper shape."],
            ),
            FileImpact(
                path="tests/test_provider_json_utils.py",
                change_origin="committed",
                file_role="test_support",
                change_kind="test_update",
                is_behavioral=False,
                cluster_id="cluster:test",
                component_members=["tests/test_provider_json_utils.py"],
                cluster_members=["tests/test_provider_json_utils.py"],
                risk_score=2,
                review_focus_score=3,
            ),
        ],
        neighbors=[],
        summary="benchmark packet",
    )



def make_debug() -> ReviewDebugArtifact:
    return ReviewDebugArtifact(
        models=ReviewDebugModels(
            scout="gemini:gemini-2.5-flash",
            scholar="gemini:gemini-2.5-pro",
            scribe="gemini:gemini-2.5-pro",
        ),
        scout=ScoutResult(
            summary="broad refactor shortlist",
            priority_files=[
                ScoutPriority(
                    path="bloom/app.py",
                    change_origin="committed",
                    reason="runtime representative",
                ),
                ScoutPriority(
                    path="bloom/providers/json_utils.py",
                    change_origin="committed",
                    reason="provider representative",
                ),
                ScoutPriority(
                    path="bloom/analysis/lorekeeper_adapter.py",
                    change_origin="committed",
                    reason="adapter boundary",
                ),
            ],
        ),
        scholar=ScholarResult(
            summary="scholar summary",
            notes=[
                ScholarNote(
                    file="bloom/analysis/lorekeeper_adapter.py",
                    change_origin="committed",
                    observations=[
                        "Lorekeeper adapter boundary remains rigid after the migration."
                    ],
                    observed_risks=[],
                    suggested_followups=[
                        "Verify whether the rigid adapter contract should be relaxed."
                    ],
                )
            ],
        ),
    )



def make_review_result() -> ReviewResult:
    return ReviewResult(
        summary="review summary",
        overall_risk="medium",
        findings=[
            ReviewFinding(
                category="architecture",
                severity="medium",
                file="bloom/analysis/lorekeeper_adapter.py",
                title="Lorekeeper adapter remains rigid",
                evidence="The adapter boundary still assumes a rigid Lorekeeper result shape.",
                explanation="That rigidity makes future Lorekeeper-side evolution harder and is the strongest real caution in this benchmark.",
                suggestion="Confirm whether the adapter contract should stay rigid or be normalized further.",
                confidence="medium",
            )
        ],
        missing_tests=[],
        architectural_notes=["Broad migration landed with representative runtime and provider coverage."],
    )


def make_review_packet_updates_packet() -> ReviewPacket:
    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        packet_profile="standard",
        triage_mode="large_refactor",
        large_refactor=LargeRefactorTriage(
            enabled=True,
            changed_file_count=35,
            distinct_role_count=7,
            distinct_cluster_count=35,
            behavioral_file_count=4,
            role_buckets_touched=[
                "analysis_boundary",
                "runtime_orchestration",
                "general_source",
                "core_contract",
                "prompt_contract",
                "settings_configuration",
                "test_support",
            ],
            representative_roles=[
                "core_contract",
                "runtime_orchestration",
                "settings_configuration",
                "analysis_boundary",
                "test_support",
            ],
            reasons=["review packet benchmark"],
        ),
        architectural_memory={"runs": 0},
        changed_files=[
            ChangedFile(path="bloom/analysis/packet_builder.py", status="M", change_origin="committed"),
            ChangedFile(path="bloom/models.py", status="M", change_origin="committed"),
            ChangedFile(path="bloom/priorities.py", status="M", change_origin="committed"),
            ChangedFile(path="bloom/app.py", status="M", change_origin="committed"),
            ChangedFile(path="bloom/settings.py", status="M", change_origin="committed"),
            ChangedFile(path="bloom/prompts/serializers.py", status="M", change_origin="committed"),
            ChangedFile(path="bloom/analysis/review_facts.py", status="A", change_origin="committed"),
        ],
        impacts=[
            FileImpact(
                path="bloom/analysis/packet_builder.py",
                change_origin="committed",
                file_role="analysis_boundary",
                change_kind="behavior_update",
                is_behavioral=True,
                behavior_reasons=["derive_review_facts now enriches packet content."],
                cluster_id="cluster:packet_builder",
                component_members=["bloom/analysis/packet_builder.py"],
                cluster_members=["bloom/analysis/packet_builder.py"],
                risk_score=8,
                review_focus_score=9,
            ),
            FileImpact(
                path="bloom/models.py",
                change_origin="committed",
                file_role="core_contract",
                change_kind="structural_update",
                is_behavioral=False,
                cluster_id="cluster:models",
                component_members=["bloom/models.py"],
                cluster_members=["bloom/models.py"],
                risk_score=7,
                review_focus_score=8,
            ),
            FileImpact(
                path="bloom/priorities.py",
                change_origin="committed",
                file_role="general_source",
                change_kind="behavior_update",
                is_behavioral=True,
                behavior_reasons=["Large-refactor triage changes shortlist behavior."],
                cluster_id="cluster:priorities",
                component_members=["bloom/priorities.py"],
                cluster_members=["bloom/priorities.py"],
                risk_score=8,
                review_focus_score=9,
            ),
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                file_role="runtime_orchestration",
                change_kind="behavior_update",
                is_behavioral=True,
                behavior_reasons=["run_review_job threads packet_profile through runtime orchestration."],
                cluster_id="cluster:app",
                component_members=["bloom/app.py"],
                cluster_members=["bloom/app.py"],
                risk_score=7,
                review_focus_score=8,
            ),
            FileImpact(
                path="bloom/settings.py",
                change_origin="committed",
                file_role="settings_configuration",
                change_kind="schema_only",
                is_behavioral=False,
                cluster_id="cluster:settings",
                component_members=["bloom/settings.py"],
                cluster_members=["bloom/settings.py"],
                risk_score=5,
                review_focus_score=6,
            ),
            FileImpact(
                path="bloom/prompts/serializers.py",
                change_origin="committed",
                file_role="prompt_contract",
                change_kind="behavior_update",
                is_behavioral=True,
                behavior_reasons=["packet_profile changes prompt serialization density."],
                cluster_id="cluster:serializers",
                component_members=["bloom/prompts/serializers.py"],
                cluster_members=["bloom/prompts/serializers.py"],
                risk_score=6,
                review_focus_score=7,
            ),
            FileImpact(
                path="bloom/analysis/review_facts.py",
                change_origin="committed",
                file_role="analysis_boundary",
                change_kind="file_addition",
                is_behavioral=True,
                behavior_reasons=["New review_facts layer derives reviewer-facing packet facts."],
                cluster_id="cluster:review_facts",
                component_members=["bloom/analysis/review_facts.py"],
                cluster_members=["bloom/analysis/review_facts.py"],
                risk_score=6,
                review_focus_score=8,
            ),
        ],
        neighbors=[],
        summary="review packet updates benchmark",
    )



def make_review_packet_updates_debug() -> ReviewDebugArtifact:
    return ReviewDebugArtifact(
        models=ReviewDebugModels(
            scout="gemini:gemini-2.5-flash",
            scholar="gemini:gemini-2.5-flash",
            scribe="gemini:gemini-2.5-flash",
        ),
        scout=ScoutResult(
            summary="large-refactor shortlist",
            priority_files=[
                ScoutPriority(
                    path="bloom/analysis/packet_builder.py",
                    change_origin="committed",
                    reason="analysis-boundary representative",
                ),
                ScoutPriority(
                    path="bloom/models.py",
                    change_origin="committed",
                    reason="core contract representative",
                ),
                ScoutPriority(
                    path="bloom/app.py",
                    change_origin="committed",
                    reason="runtime representative",
                ),
                ScoutPriority(
                    path="bloom/settings.py",
                    change_origin="committed",
                    reason="settings representative",
                ),
                ScoutPriority(
                    path="bloom/analysis/review_facts.py",
                    change_origin="committed",
                    reason="new review_facts boundary",
                ),
            ],
        ),
        scholar=ScholarResult(
            summary="scholar summary",
            notes=[
                ScholarNote(
                    file="bloom/analysis/packet_builder.py",
                    change_origin="committed",
                    observations=[
                        "The packet builder now routes impact enrichment through derive_review_facts and records large-refactor triage metadata."
                    ],
                    observed_risks=[],
                    suggested_followups=[
                        "Verify packet_profile-aware consumers remain aligned with the enriched ReviewPacket content."
                    ],
                )
            ],
        ),
    )



def make_review_packet_updates_result() -> ReviewResult:
    return ReviewResult(
        summary="review packet update summary",
        overall_risk="medium",
        findings=[
            ReviewFinding(
                category="api_contract",
                severity="medium",
                file="bloom/app.py",
                title="Signature change in run_review_job",
                evidence="The runtime entrypoint now accepts packet_profile and passes it into build_review_packet.",
                explanation="This is the clearest concrete behavior change in the benchmark and should remain visible to the evaluator.",
                suggestion="Confirm that known runtime callers either pass packet_profile explicitly or rely on the default settings path.",
                confidence="medium",
            )
        ],
        missing_tests=[],
        architectural_notes=[
            "Large-refactor triage preserved representative coverage while the new review_facts layer enriched the ReviewPacket and packet_profile-aware serializers."
        ],
    )



def test_evaluate_review_quality_passes_pydantic_migration_case() -> None:
    evaluation = evaluate_review_quality(
        case_name="pydantic_migration",
        packet=make_packet(),
        review=make_review_result(),
        debug=make_debug(),
    )

    assert evaluation.passed is True
    assert [check.passed for check in evaluation.checks] == [True, True, True, True]


def test_evaluate_review_quality_passes_review_packet_updates_case() -> None:
    evaluation = evaluate_review_quality(
        case_name="review_packet_updates",
        packet=make_review_packet_updates_packet(),
        review=make_review_packet_updates_result(),
        debug=make_review_packet_updates_debug(),
    )

    assert evaluation.passed is True
    assert [check.passed for check in evaluation.checks] == [True, True, True, True]



def test_evaluate_review_quality_fails_when_missing_tests_ignore_related_tests() -> None:
    review = make_review_result().model_copy(
        update={
            "missing_tests": [
                MissingTest(
                    file="bloom/providers/json_utils.py",
                    reason="Needs tests.",
                )
            ]
        }
    )

    evaluation = evaluate_review_quality(
        case_name="pydantic_migration",
        packet=make_packet(),
        review=review,
        debug=make_debug(),
    )

    check = next(
        check
        for check in evaluation.checks
        if check.name == "missing_tests_respect_related_tests"
    )
    assert check.passed is False
    assert "bloom/providers/json_utils.py" in check.detail



def test_evaluate_review_quality_fails_when_generic_cautions_dominate() -> None:
    review = make_review_result().model_copy(
        update={
            "findings": [
                ReviewFinding(
                    category="architecture",
                    severity="low",
                    file="bloom/providers/json_utils.py",
                    title="Migration consistency is worth verifying",
                    evidence="Broad migration may drift across provider paths.",
                    explanation="This refactor could break downstream integrations over time.",
                    suggestion="Confirm the migration alignment is intended.",
                    confidence="low",
                ),
                ReviewFinding(
                    category="maintainability",
                    severity="low",
                    file="bloom/app.py",
                    title="Refactor alignment may drift",
                    evidence="This broad refactor might break future consumers.",
                    explanation="Consistency is worth checking as the migration continues.",
                    suggestion="Ensure the alignment remains intended.",
                    confidence="low",
                ),
            ]
        }
    )

    evaluation = evaluate_review_quality(
        case_name="pydantic_migration",
        packet=make_packet(),
        review=review,
        debug=make_debug(),
    )

    check = next(
        check
        for check in evaluation.checks
        if check.name == "generic_cautions_do_not_dominate"
    )
    assert check.passed is False
    assert "Generic caution findings" in check.detail



def test_load_review_artifacts_and_cli_round_trip(tmp_path: Path) -> None:
    packet = make_packet()
    review = make_review_result()
    debug = make_debug()

    packet_path = tmp_path / "review_packet.json"
    review_path = tmp_path / "review.json"
    debug_path = tmp_path / "review_llm_debug.json"
    eval_out = tmp_path / "eval.json"

    packet_path.write_text(packet.model_dump_json(indent=2), encoding="utf-8")
    review_path.write_text(review.model_dump_json(indent=2), encoding="utf-8")
    debug_path.write_text(debug.model_dump_json(indent=2), encoding="utf-8")

    loaded_packet, loaded_review, loaded_debug = load_review_artifacts(
        packet_path=packet_path,
        review_path=review_path,
        debug_path=debug_path,
    )

    assert loaded_packet.summary == "benchmark packet"
    assert loaded_review.findings[0].title == "Lorekeeper adapter remains rigid"
    assert loaded_debug.scout.priority_files[0].path == "bloom/app.py"

    eval_cli_main(
        [
            "--case",
            "pydantic_migration",
            "--packet",
            str(packet_path),
            "--review",
            str(review_path),
            "--debug",
            str(debug_path),
            "--json-out",
            str(eval_out),
        ]
    )

    payload = json.loads(eval_out.read_text(encoding="utf-8"))
    assert payload["case_name"] == "pydantic_migration"
    assert payload["passed"] is True



def test_eval_cli_exits_nonzero_on_failed_case(tmp_path: Path) -> None:
    packet = make_packet()
    review = make_review_result().model_copy(
        update={
            "findings": [
                ReviewFinding(
                    category="architecture",
                    severity="low",
                    file="bloom/providers/json_utils.py",
                    title="Migration consistency is worth verifying",
                    evidence="Broad migration may drift across provider paths.",
                    explanation="This refactor could break downstream integrations over time.",
                    suggestion="Confirm the migration alignment is intended.",
                    confidence="low",
                )
            ]
        }
    )
    debug = make_debug().model_copy(
        update={
            "scout": ScoutResult(
                summary="bad shortlist",
                priority_files=[
                    ScoutPriority(
                        path="bloom/analysis/lorekeeper_adapter.py",
                        change_origin="committed",
                        reason="adapter only",
                    )
                ],
            )
        }
    )

    packet_path = tmp_path / "review_packet.json"
    review_path = tmp_path / "review.json"
    debug_path = tmp_path / "review_llm_debug.json"

    packet_path.write_text(packet.model_dump_json(indent=2), encoding="utf-8")
    review_path.write_text(review.model_dump_json(indent=2), encoding="utf-8")
    debug_path.write_text(debug.model_dump_json(indent=2), encoding="utf-8")

    with pytest.raises(SystemExit) as exc_info:
        eval_cli_main(
            [
                "--case",
                "pydantic_migration",
                "--packet",
                str(packet_path),
                "--review",
                str(review_path),
                "--debug",
                str(debug_path),
            ]
        )

    assert exc_info.value.code == 1


def test_evaluate_review_quality_checks_missing_tests_by_change_origin() -> None:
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
                related_changed_tests=["tests/test_app.py"],
                review_focus_score=8,
                risk_score=6,
            ),
            FileImpact(
                path="src/app.py",
                change_origin="unstaged",
                file_role="general_source",
                change_kind="behavior_update",
                is_behavioral=True,
                review_focus_score=7,
                risk_score=5,
            ),
        ],
        neighbors=[],
        summary="packet",
    )
    review = ReviewResult(
        summary="summary",
        overall_risk="medium",
        findings=[],
        missing_tests=[
            MissingTest(file="src/app.py", change_origin="unstaged", reason="missing tests"),
        ],
        architectural_notes=[],
    )

    result = evaluate_review_quality(case_name="review_packet_updates", packet=packet, review=review, debug=make_debug())
    check = {check.name: check for check in result.checks}["missing_tests_respect_related_tests"]
    assert check.passed is True
