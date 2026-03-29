from __future__ import annotations

import json

from bloom.models import (
    ChangedFile,
    FileImpact,
    LargeRefactorTriage,
    ReviewPacket,
    SemanticChange,
)
from bloom.prompts.scout import (
    SCOUT_OUTPUT_SCHEMA,
    SCOUT_SYSTEM_PROMPT,
    build_scout_prompt,
)
from bloom.prompts.scout_spec import ScoutOutput


def _resolve_ref(schema: dict, maybe_ref: dict) -> dict:
    ref = maybe_ref.get("$ref")
    if not ref:
        return maybe_ref
    prefix = "#/$defs/"
    if not ref.startswith(prefix):
        raise AssertionError(f"Unexpected ref format: {ref}")
    name = ref.removeprefix(prefix)
    return schema["$defs"][name]


def make_packet() -> ReviewPacket:
    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        triage_mode="large_refactor",
        large_refactor=LargeRefactorTriage(
            enabled=True,
            changed_file_count=9,
            distinct_role_count=5,
            distinct_cluster_count=4,
            behavioral_file_count=4,
            role_buckets_touched=["workflow_orchestration", "test_support"],
            representative_roles=["workflow_orchestration", "test_support"],
            reasons=["Broad refactor signals detected."],
        ),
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
                path="tests/test_app.py",
                status="M",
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
                analysis_mode="skeleton",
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
                path="tests/test_app.py",
                change_origin="staged",
                dependencies=[],
                dependents=[],
                analysis_mode="raw_fallback",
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


def _extract_payload(packet: ReviewPacket) -> dict:
    prompt = build_scout_prompt(packet)
    marker = "Review packet:\n"
    return json.loads(prompt.split(marker, 1)[1])


def test_scout_system_prompt_sets_role_and_core_constraints() -> None:
    assert "pull request triage" in SCOUT_SYSTEM_PROMPT
    assert "Select review targets, not final findings." in SCOUT_SYSTEM_PROMPT
    assert "Output must be valid JSON." in SCOUT_SYSTEM_PROMPT
    assert "Return exactly one JSON object." in SCOUT_SYSTEM_PROMPT
    assert "Treat the same path with different change_origin values as different review targets." in SCOUT_SYSTEM_PROMPT


def test_scout_system_prompt_prefers_source_files_over_supporting_tests() -> None:
    assert "Prefer production code, entrypoints, workflow or orchestration changes, interface or integration boundary changes, persistence/configuration changes, and shared contract changes over tests when both are updated together." in SCOUT_SYSTEM_PROMPT
    assert "Treat tests as secondary to the corresponding source-file change." in SCOUT_SYSTEM_PROMPT
    assert "prefer one representative source file from each distinct change cluster" in SCOUT_SYSTEM_PROMPT


def test_scout_output_schema_comes_from_pydantic_model() -> None:
    assert SCOUT_OUTPUT_SCHEMA == ScoutOutput.model_json_schema()


def test_scout_output_schema_has_expected_contract_shape() -> None:
    assert SCOUT_OUTPUT_SCHEMA["type"] == "object"
    assert set(SCOUT_OUTPUT_SCHEMA["required"]) == {"priority_files", "summary"}

    properties = SCOUT_OUTPUT_SCHEMA["properties"]
    assert properties["summary"]["type"] == "string"
    assert properties["priority_files"]["type"] == "array"

    item_schema = _resolve_ref(SCOUT_OUTPUT_SCHEMA, properties["priority_files"]["items"])
    assert item_schema["type"] == "object"
    assert item_schema["additionalProperties"] is False
    assert set(item_schema["required"]) == {"path", "change_origin", "reason"}
    assert item_schema["properties"]["path"]["type"] == "string"
    assert item_schema["properties"]["reason"]["type"] == "string"
    assert item_schema["properties"]["change_origin"]["enum"] == [
        "committed",
        "staged",
        "unstaged",
    ]


def test_build_scout_prompt_has_expected_sections() -> None:
    prompt = build_scout_prompt(make_packet())

    assert prompt.startswith("Select the changed file entries that deserve the deepest review attention.")
    assert "Return ONLY a valid JSON object matching this schema:" in prompt
    assert json.dumps(SCOUT_OUTPUT_SCHEMA, indent=2) in prompt
    assert "Constraints:" in prompt
    assert "Review packet:" in prompt


def test_build_scout_prompt_includes_load_bearing_rules() -> None:
    prompt = build_scout_prompt(make_packet())

    assert "priority_files must reference only entries present in changed_files." in prompt
    assert "Use both path and change_origin." in prompt
    assert "Return a short ranked shortlist, not an exhaustive list." in prompt
    assert "Treat tests as secondary to the corresponding source change; do not select multiple tests for the same source-level change" in prompt


def test_build_scout_prompt_payload_includes_top_level_context() -> None:
    payload = _extract_payload(make_packet())

    assert payload["repo_root"] == "."
    assert payload["base_ref"] == "main"
    assert payload["merge_base"] == "abc123"
    assert payload["review_mode"] == "branch"
    assert payload["summary"] == "Packet summary"
    assert payload["triage_mode"] == "large_refactor"
    assert payload["large_refactor"] == {
        "enabled": True,
        "changed_file_count": 9,
        "distinct_role_count": 5,
        "distinct_cluster_count": 4,
        "behavioral_file_count": 4,
        "role_buckets_touched": ["workflow_orchestration", "test_support"],
        "representative_roles": ["workflow_orchestration", "test_support"],
        "reasons": ["Broad refactor signals detected."],
    }
    assert payload["architectural_memory"] == {"runs": 2, "known_hotspots": [], "recurring_finding_titles": [], "recent_architectural_notes": []}


def test_build_scout_prompt_serializes_changed_files() -> None:
    payload = _extract_payload(make_packet())

    assert payload["changed_files"] == [
        {
            "path": "bloom/app.py",
            "change_origin": "committed",
            "status": "M",
            "old_path": None,
        },
        {
            "path": "tests/test_app.py",
            "change_origin": "staged",
            "status": "M",
            "old_path": None,
        },
    ]


def test_build_scout_prompt_serializes_rich_impact_fields() -> None:
    payload = _extract_payload(make_packet())

    app_impact = payload["impacts"][0]
    assert app_impact["path"] == "bloom/app.py"
    assert app_impact["change_origin"] == "committed"
    assert app_impact["status"] == "M"
    assert app_impact["old_path"] is None
    assert app_impact["is_test_file"] is False
    assert app_impact["analysis_mode"] == "skeleton"
    assert app_impact["risk_score"] == 7
    assert app_impact["review_focus_score"] == 8
    assert app_impact["component_score"] == 6
    assert app_impact["component_size"] == 2
    assert app_impact["dependencies"] == ["bloom/review.py"]
    assert app_impact["dependents"] == ["bloom/cli.py"]
    assert app_impact["notes"] == ["Important orchestration entrypoint."]
    assert app_impact["semantic_change_kinds"] == ["signature_changed"]


def test_build_scout_prompt_marks_test_files_explicitly() -> None:
    payload = _extract_payload(make_packet())

    test_impact = payload["impacts"][1]
    assert test_impact["path"] == "tests/test_app.py"
    assert test_impact["is_test_file"] is True
    assert test_impact["status"] == "M"
    assert test_impact["analysis_mode"] == "raw_fallback"


def test_build_scout_prompt_serializes_semantic_changes() -> None:
    payload = _extract_payload(make_packet())

    assert payload["impacts"][0]["semantic_changes"][0] == {
        "kind": "signature_changed",
        "item_kind": "Function",
        "item_name": "run_review_job",
        "detail": "signature changed",
        "old_value": "def run_review_job(): ...",
        "new_value": "def run_review_job(target): ...",
    }


def test_build_scout_prompt_mentions_large_refactor_coverage_rules() -> None:
    prompt = build_scout_prompt(make_packet())

    assert "If triage_mode is large_refactor" in prompt
    assert "large_refactor.representative_roles" in prompt
