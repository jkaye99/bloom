from __future__ import annotations

import json

from bloom.models import (
    ChangedFile,
    FileImpact,
    ReviewPacket,
    SemanticChange,
)
from bloom.prompts.scribe import (
    SCRIBE_OUTPUT_SCHEMA,
    SCRIBE_SYSTEM_PROMPT,
    build_scribe_prompt,
)


def make_packet() -> ReviewPacket:
    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        architectural_memory={"runs": 4, "known_hotspots": []},
        changed_files=[
            ChangedFile(
                path="bloom/app.py",
                status="M",
                patch="@@ -1,1 +1,1 @@\n+ provider=factory",
                change_origin="committed",
                old_path=None,
            ),
            ChangedFile(
                path="bloom/providers/factory.py",
                status="A",
                patch="@@ -1,1 +1,1 @@\n+ create_provider",
                change_origin="staged",
                old_path=None,
            ),
            ChangedFile(
                path="bloom/cli.py",
                status="M",
                patch="@@ -1,1 +1,1 @@\n+ --provider",
                change_origin="unstaged",
                old_path=None,
            ),
        ],
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                risk_score=7,
                risk_reasoning=["File has downstream consumers."],
                review_focus_score=8,
                review_focus_reasons=["Signature changed."],
                semantic_changes=[
                    SemanticChange(
                        kind="signature_changed",
                        item_name="run_review_job",
                        detail="provider parameter added",
                    )
                ],
                notes=["Important orchestration entrypoint."],
            ),
            FileImpact(
                path="bloom/providers/factory.py",
                change_origin="staged",
                risk_score=5,
                risk_reasoning=["Factory key mismatch could fail at runtime."],
                review_focus_score=6,
                review_focus_reasons=["New structural item added."],
                semantic_changes=[
                    SemanticChange(
                        kind="item_added",
                        item_name="create_provider",
                        detail="new provider factory added",
                    )
                ],
                notes=["New provider selection boundary."],
            ),
            FileImpact(
                path="bloom/cli.py",
                change_origin="unstaged",
                risk_score=2,
                risk_reasoning=[],
                review_focus_score=3,
                review_focus_reasons=[],
                semantic_changes=[],
                notes=[],
            ),
        ],
        neighbors=[],
        summary="Packet summary",
    )


def test_scribe_system_prompt_contains_expected_guidance() -> None:
    assert "final first-pass review" in SCRIBE_SYSTEM_PROMPT
    assert "Output must be valid JSON." in SCRIBE_SYSTEM_PROMPT
    assert "Do not propose automatic source edits." in SCRIBE_SYSTEM_PROMPT
    assert "Use scout and scholar outputs as guidance" in SCRIBE_SYSTEM_PROMPT
    assert "be sensitive to change_origin" in SCRIBE_SYSTEM_PROMPT.lower()


def test_scribe_output_schema_has_expected_shape() -> None:
    assert "summary" in SCRIBE_OUTPUT_SCHEMA
    assert "overall_risk" in SCRIBE_OUTPUT_SCHEMA
    assert "findings" in SCRIBE_OUTPUT_SCHEMA
    assert "missing_tests" in SCRIBE_OUTPUT_SCHEMA
    assert "architectural_notes" in SCRIBE_OUTPUT_SCHEMA

    first_finding = SCRIBE_OUTPUT_SCHEMA["findings"][0]
    assert first_finding["file"] == "path/to/file"
    assert "category" in first_finding
    assert "severity" in first_finding
    assert "evidence" in first_finding
    assert "explanation" in first_finding
    assert "suggestion" in first_finding
    assert "confidence" in first_finding

    first_missing_test = SCRIBE_OUTPUT_SCHEMA["missing_tests"][0]
    assert first_missing_test["file"] == "path/to/file"
    assert "reason" in first_missing_test


def test_build_scribe_prompt_contains_schema_constraints_and_materials() -> None:
    packet = make_packet()
    scout_result = {"priority_files": [], "summary": "Scout summary"}
    scholar_result = {"notes": [], "summary": "Scholar summary"}

    prompt = build_scribe_prompt(packet, scout_result, scholar_result)

    assert "Write the final first-pass review." in prompt
    assert "Return ONLY a valid JSON object matching this schema:" in prompt
    assert "Constraints:" in prompt
    assert "Review materials:" in prompt

    assert "Limit findings to the most important non-redundant issues." in prompt
    assert "If two observations describe the same risk, combine them." in prompt
    assert "Pay the most attention to entries with the highest risk_score and review_focus_score." in prompt


def test_build_scribe_prompt_uses_selected_scout_priorities_when_present() -> None:
    packet = make_packet()
    scout_result = {
        "priority_files": [
            {"path": "bloom/providers/factory.py", "change_origin": "staged"},
            {"path": "bloom/app.py", "change_origin": "committed"},
        ],
        "summary": "Scout summary",
    }
    scholar_result = {"notes": [], "summary": "Scholar summary"}

    prompt = build_scribe_prompt(packet, scout_result, scholar_result)
    payload = json.loads(prompt.split("Review materials:\n", 1)[1])

    assert payload["scout"] == scout_result
    assert payload["scholar"] == scholar_result

    priority_impacts = payload["priority_impacts"]
    assert len(priority_impacts) == 2

    paths_and_origins = {
        (item["path"], item["change_origin"])
        for item in priority_impacts
    }
    assert paths_and_origins == {
        ("bloom/providers/factory.py", "staged"),
        ("bloom/app.py", "committed"),
    }


def test_build_scribe_prompt_falls_back_to_top_four_impacts_when_no_valid_scout_selection() -> None:
    packet = make_packet()
    scout_result = {
        "priority_files": [
            {"path": 123, "change_origin": "committed"},
            {"path": "bloom/app.py", "change_origin": None},
        ],
        "summary": "Scout summary",
    }
    scholar_result = {"notes": [], "summary": "Scholar summary"}

    prompt = build_scribe_prompt(packet, scout_result, scholar_result)
    payload = json.loads(prompt.split("Review materials:\n", 1)[1])

    priority_impacts = payload["priority_impacts"]
    assert len(priority_impacts) == 3

    # Fallback order should be by:
    # -review_focus_score, -risk_score, path, change_origin
    assert [
        (item["path"], item["change_origin"])
        for item in priority_impacts
    ] == [
        ("bloom/app.py", "committed"),
        ("bloom/providers/factory.py", "staged"),
        ("bloom/cli.py", "unstaged"),
    ]


def test_build_scribe_prompt_includes_changed_file_overview() -> None:
    packet = make_packet()
    scout_result = {"priority_files": [], "summary": "Scout summary"}
    scholar_result = {"notes": [], "summary": "Scholar summary"}

    prompt = build_scribe_prompt(packet, scout_result, scholar_result)
    payload = json.loads(prompt.split("Review materials:\n", 1)[1])

    overview = payload["changed_file_overview"]
    assert len(overview) == 3

    assert overview[0] == {
        "path": "bloom/app.py",
        "change_origin": "committed",
        "status": "M",
        "old_path": None,
    }
    assert overview[1] == {
        "path": "bloom/providers/factory.py",
        "change_origin": "staged",
        "status": "A",
        "old_path": None,
    }
    assert overview[2] == {
        "path": "bloom/cli.py",
        "change_origin": "unstaged",
        "status": "M",
        "old_path": None,
    }


def test_build_scribe_prompt_serializes_priority_impact_fields() -> None:
    packet = make_packet()
    scout_result = {
        "priority_files": [
            {"path": "bloom/app.py", "change_origin": "committed"},
        ],
        "summary": "Scout summary",
    }
    scholar_result = {"notes": [], "summary": "Scholar summary"}

    prompt = build_scribe_prompt(packet, scout_result, scholar_result)
    payload = json.loads(prompt.split("Review materials:\n", 1)[1])

    impact = payload["priority_impacts"][0]

    assert impact["path"] == "bloom/app.py"
    assert impact["change_origin"] == "committed"
    assert impact["risk_score"] == 7
    assert impact["risk_reasoning"] == ["File has downstream consumers."]
    assert impact["review_focus_score"] == 8
    assert impact["review_focus_reasons"] == ["Signature changed."]
    assert impact["notes"] == ["Important orchestration entrypoint."]
    assert impact["semantic_changes"] == [
        {
            "kind": "signature_changed",
            "item_name": "run_review_job",
            "detail": "provider parameter added",
        }
    ]


def test_build_scribe_prompt_contains_valid_json_schema_block() -> None:
    packet = make_packet()
    scout_result = {"priority_files": [], "summary": "Scout summary"}
    scholar_result = {"notes": [], "summary": "Scholar summary"}

    prompt = build_scribe_prompt(packet, scout_result, scholar_result)

    schema_json = json.dumps(SCRIBE_OUTPUT_SCHEMA, indent=2)
    assert schema_json in prompt
