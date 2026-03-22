from __future__ import annotations

import json

from bloom.models import (
    ChangedFile,
    FileImpact,
    ReviewPacket,
    SemanticChange,
)
from bloom.prompts.scout import (
    SCOUT_OUTPUT_SCHEMA,
    SCOUT_SYSTEM_PROMPT,
    build_scout_prompt,
)


def make_packet() -> ReviewPacket:
    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        architectural_memory={"runs": 2, "known_hotspots": []},
        changed_files=[
            ChangedFile(
                path="bloom/app.py",
                status="M",
                patch="@@ -1,1 +1,1 @@",
                change_origin="committed",
                old_path=None,
            ),
            ChangedFile(
                path="bloom/providers/factory.py",
                status="A",
                patch="@@ -1,1 +1,1 @@",
                change_origin="staged",
                old_path=None,
            ),
        ],
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                dependencies=["bloom/review.py"],
                dependents=["bloom/cli.py"],
                component_score=6,
                component_size=2,
                risk_flags=["has_dependents", "high_component_score"],
                risk_score=7,
                risk_reasoning=["File has 1 dependents."],
                semantic_changes=[
                    SemanticChange(
                        kind="signature_changed",
                        item_kind="Function",
                        item_name="run_review_job",
                        detail="signature changed",
                        old_value="def run_review_job(): ...",
                        new_value="def run_review_job(target): ...",
                    )
                ],
                review_focus_score=8,
                review_focus_reasons=["Signature changed."],
                notes=["Important orchestration entrypoint."],
            ),
            FileImpact(
                path="bloom/providers/factory.py",
                change_origin="staged",
                dependencies=[],
                dependents=[],
                component_score=2,
                component_size=1,
                risk_flags=[],
                risk_score=1,
                risk_reasoning=[],
                semantic_changes=[],
                review_focus_score=2,
                review_focus_reasons=[],
                notes=[],
            ),
        ],
        neighbors=[],
        summary="Packet summary",
    )


def test_scout_system_prompt_contains_expected_guidance() -> None:
    assert "pull request triage" in SCOUT_SYSTEM_PROMPT
    assert "Your only job is to rank the changed file entries that deserve the deepest review attention." in SCOUT_SYSTEM_PROMPT
    assert "Select review targets, not final findings." in SCOUT_SYSTEM_PROMPT
    assert "Output must be valid JSON." in SCOUT_SYSTEM_PROMPT
    assert "Treat the same path with different change_origin values as different review targets." in SCOUT_SYSTEM_PROMPT
    assert "Prefer entries with concrete semantic changes, analysis notes, parse warnings, or other direct evidence-bearing changes." in SCOUT_SYSTEM_PROMPT
    assert "Prefer production code, entrypoints, import-boundary changes, provider-selection changes, runtime/configuration boundary changes, and shared serialization or orchestration changes over tests when both are updated together." in SCOUT_SYSTEM_PROMPT
    assert "Treat tests mainly as supporting evidence for a source-file change, not as primary review targets, unless the test introduces new logic or is the clearest place where a contract change is visible." in SCOUT_SYSTEM_PROMPT
    assert "When the shortlist is limited, prefer coverage across distinct source-level change clusters rather than selecting multiple files that mostly reflect the same change." in SCOUT_SYSTEM_PROMPT
    assert "Use review_focus_score, risk_score, architectural centrality, dependency relationships, component metadata, and architectural_memory as supporting prioritization signals, not as sole justification." in SCOUT_SYSTEM_PROMPT
    assert "Do not prioritize a file only because it is central, historically important, high fan-out, or otherwise architecturally prominent." in SCOUT_SYSTEM_PROMPT
    assert "Prefer evidence-bearing changes over speculative risk." in SCOUT_SYSTEM_PROMPT


def test_scout_output_schema_has_expected_shape() -> None:
    assert "priority_files" in SCOUT_OUTPUT_SCHEMA
    assert "summary" in SCOUT_OUTPUT_SCHEMA

    first_item = SCOUT_OUTPUT_SCHEMA["priority_files"][0]
    assert first_item["path"] == "path/to/file"
    assert "change_origin" in first_item
    assert "reason" in first_item


def test_build_scout_prompt_contains_schema_constraints_and_packet_data() -> None:
    packet = make_packet()

    prompt = build_scout_prompt(packet)

    assert "Select the changed file entries that deserve the deepest review attention." in prompt
    assert "Return ONLY a valid JSON object matching this schema:" in prompt
    assert "Constraints:" in prompt
    assert "Review packet:" in prompt

    assert "priority_files must reference only entries present in changed_files." in prompt
    assert "Use both path and change_origin." in prompt
    assert "Return a short ranked shortlist, not an exhaustive list." in prompt
    assert "Prefer entries with concrete semantic changes, analysis notes, parse warnings, deletions, renames, decorator changes, or signature changes." in prompt
    assert "Prefer production code and runtime-boundary changes over tests when both are updated together." in prompt
    assert "Use review_focus_score, risk_score, architectural importance, dependency relationships, and historical context as supporting signals, not sole justification." in prompt
    assert "Do not prioritize an entry only because it is central, historically important, or high fan-out." in prompt

    assert '"repo_root": "."' in prompt
    assert '"base_ref": "main"' in prompt
    assert '"merge_base": "abc123"' in prompt
    assert '"review_mode": "branch"' in prompt
    assert '"summary": "Packet summary"' in prompt


def test_build_scout_prompt_includes_changed_files_and_impacts() -> None:
    packet = make_packet()

    prompt = build_scout_prompt(packet)

    assert '"changed_files"' in prompt
    assert '"impacts"' in prompt

    assert '"path": "bloom/app.py"' in prompt
    assert '"change_origin": "committed"' in prompt
    assert '"status": "M"' in prompt

    assert '"path": "bloom/providers/factory.py"' in prompt
    assert '"change_origin": "staged"' in prompt
    assert '"status": "A"' in prompt

    assert '"risk_score": 7' in prompt
    assert '"review_focus_score": 8' in prompt
    assert '"component_score": 6' in prompt
    assert '"component_size": 2' in prompt


def test_build_scout_prompt_includes_semantic_changes_in_compact_impacts() -> None:
    packet = make_packet()

    prompt = build_scout_prompt(packet)

    assert '"semantic_changes"' in prompt
    assert '"kind": "signature_changed"' in prompt
    assert '"item_kind": "Function"' in prompt
    assert '"item_name": "run_review_job"' in prompt
    assert '"detail": "signature changed"' in prompt
    assert '"old_value": "def run_review_job(): ..."' in prompt
    assert '"new_value": "def run_review_job(target): ..."' in prompt


def test_build_scout_prompt_contains_valid_json_schema_block() -> None:
    packet = make_packet()

    prompt = build_scout_prompt(packet)

    schema_json = json.dumps(SCOUT_OUTPUT_SCHEMA, indent=2)
    assert schema_json in prompt


def test_build_scout_prompt_serializes_payload_json() -> None:
    packet = make_packet()

    prompt = build_scout_prompt(packet)

    marker = "Review packet:\n"
    assert marker in prompt

    payload_text = prompt.split(marker, 1)[1]
    payload = json.loads(payload_text)

    assert payload["repo_root"] == "."
    assert payload["base_ref"] == "main"
    assert payload["merge_base"] == "abc123"
    assert payload["review_mode"] == "branch"
    assert payload["summary"] == "Packet summary"

    assert len(payload["changed_files"]) == 2
    assert len(payload["impacts"]) == 2

    first_impact = payload["impacts"][0]
    assert first_impact["path"] == "bloom/app.py"
    assert first_impact["change_origin"] == "committed"
    assert first_impact["risk_score"] == 7
    assert first_impact["review_focus_score"] == 8
    assert first_impact["semantic_changes"][0]["kind"] == "signature_changed"
    assert first_impact["semantic_changes"][0]["item_kind"] == "Function"
    assert first_impact["semantic_changes"][0]["item_name"] == "run_review_job"
    assert first_impact["semantic_changes"][0]["detail"] == "signature changed"
    assert first_impact["semantic_changes"][0]["old_value"] == "def run_review_job(): ..."
    assert first_impact["semantic_changes"][0]["new_value"] == "def run_review_job(target): ..."
