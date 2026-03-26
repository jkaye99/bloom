from __future__ import annotations

import json

from bloom.models import (
    ChangedFile,
    FileImpact,
    NeighborContext,
    ReviewPacket,
    SemanticChange,
)
from bloom.prompts.scholar import (
    SCHOLAR_OUTPUT_SCHEMA,
    SCHOLAR_SYSTEM_PROMPT,
    build_scholar_prompt,
)
from bloom.prompts.scholar_spec import ScholarOutput


def _resolve_ref(schema: dict, maybe_ref: dict) -> dict:
    ref = maybe_ref.get("$ref")
    if not ref:
        return maybe_ref
    prefix = "#/$defs/"
    if not ref.startswith(prefix):
        raise AssertionError(f"Unexpected ref format: {ref}")
    name = ref.removeprefix(prefix)
    return schema["$defs"][name]


def make_packet(
    *,
    impacts: list[FileImpact] | None = None,
    neighbors: list[NeighborContext] | None = None,
    changed_files: list[ChangedFile] | None = None,
    architectural_memory: dict | None = None,
    review_mode: str = "all",
) -> ReviewPacket:
    default_changed = [
        ChangedFile(
            path="bloom/app.py",
            status="M",
            patch="diff --git a/bloom/app.py b/bloom/app.py\n@@ -1,1 +1,1 @@",
            change_origin="committed",
        ),
    ]

    default_impacts = [
        FileImpact(
            path="bloom/app.py",
            change_origin="committed",
            dependencies=["bloom/models.py"],
            dependents=["bloom/cli.py"],
            skeleton="PROMPT:bloom/app.py",
            compact_skeleton="COMPACT:bloom/app.py",
            analysis_mode="skeleton",
            component_score=7,
            component_size=2,
            component_members=["bloom/app.py", "bloom/review.py"],
            risk_flags=["has_dependents"],
            risk_score=6,
            risk_reasoning=["File has dependents."],
            semantic_changes=[
                SemanticChange(
                    kind="signature_changed",
                    item_kind="Function",
                    item_name="run_review_job",
                    detail="Signature changed from `old` to `new`.",
                    old_value="def run_review_job(): ...",
                    new_value="def run_review_job(target): ...",
                )
            ],
            review_focus_score=8,
            review_focus_reasons=["Signature changed."],
            notes=["analysis note"],
        )
    ]

    default_neighbors = [
        NeighborContext(
            path="bloom/models.py",
            relation="dependency",
            compact_skeleton="COMPACT:bloom/models.py",
            analysis_mode="raw_fallback",
            component_score=4,
            risk_flags=["central_file"],
            risk_score=3,
            risk_reasoning=["Imported widely."],
            notes=["neighbor note"],
        )
    ]

    return ReviewPacket(
        repo_root="/tmp/repo",
        base_ref="main",
        merge_base="abc123",
        review_mode=review_mode,
        architectural_memory=architectural_memory or {"runs": 2},
        changed_files=changed_files if changed_files is not None else default_changed,
        impacts=impacts if impacts is not None else default_impacts,
        neighbors=neighbors if neighbors is not None else default_neighbors,
        summary="1 changed file entry analyzed.",
    )


def _extract_payload(packet: ReviewPacket, priorities: list[tuple[str, str]]) -> dict:
    prompt = build_scholar_prompt(packet, priorities)
    marker = "Review packet:\n"
    return json.loads(prompt.split(marker, 1)[1])


def test_scholar_system_prompt_sets_role_and_core_constraints() -> None:
    assert "deep technical reasoning" in SCHOLAR_SYSTEM_PROMPT
    assert "Work from evidence, not suspicion." in SCHOLAR_SYSTEM_PROMPT
    assert "Output must be valid JSON." in SCHOLAR_SYSTEM_PROMPT
    assert "Return exactly one JSON object." in SCHOLAR_SYSTEM_PROMPT
    assert "Do not write the final user-facing review yet." in SCHOLAR_SYSTEM_PROMPT
    assert "Treat the same path with different change_origin values as different review targets." in SCHOLAR_SYSTEM_PROMPT


def test_scholar_system_prompt_allows_grounded_caution_but_not_unsupported_speculation() -> None:
    assert "Cautious warnings are acceptable when uncertainty is stated clearly" in SCHOLAR_SYSTEM_PROMPT
    assert "Do not infer risks from general patterns, style preferences, or hypothetical hidden integrations." in SCHOLAR_SYSTEM_PROMPT
    assert 'Prefer "no clear issue found" over a weak or generic risk claim.' in SCHOLAR_SYSTEM_PROMPT


def test_scholar_system_prompt_suppresses_common_false_positive_patterns() -> None:
    assert "Do not claim a breaking-change or api-contract risk unless the packet shows a specific mismatch, broken caller, missing required evidence, or concrete inconsistency." in SCHOLAR_SYSTEM_PROMPT
    assert "Do not treat synchronized refactors as defects by default." in SCHOLAR_SYSTEM_PROMPT
    assert "Do not treat removal or renaming of a private or underscore-prefixed helper as risky" in SCHOLAR_SYSTEM_PROMPT
    assert "Different payload shapes for different prompt stages are not, by themselves, a defect" in SCHOLAR_SYSTEM_PROMPT


def test_scholar_output_schema_comes_from_pydantic_model() -> None:
    assert SCHOLAR_OUTPUT_SCHEMA == ScholarOutput.model_json_schema()


def test_scholar_output_schema_has_expected_contract_shape() -> None:
    assert SCHOLAR_OUTPUT_SCHEMA["type"] == "object"
    assert set(SCHOLAR_OUTPUT_SCHEMA["required"]) == {"notes", "summary"}

    properties = SCHOLAR_OUTPUT_SCHEMA["properties"]
    assert properties["summary"]["type"] == "string"
    assert properties["notes"]["type"] == "array"

    item_schema = _resolve_ref(SCHOLAR_OUTPUT_SCHEMA, properties["notes"]["items"])
    assert item_schema["type"] == "object"
    assert item_schema["additionalProperties"] is False
    assert set(item_schema["required"]) == {
        "change_origin",
        "file",
        "observations",
        "observed_risks",
        "suggested_followups",
    }
    assert item_schema["properties"]["file"]["type"] == "string"
    assert item_schema["properties"]["observations"]["type"] == "array"
    assert item_schema["properties"]["observed_risks"]["type"] == "array"
    assert item_schema["properties"]["suggested_followups"]["type"] == "array"
    assert item_schema["properties"]["change_origin"]["enum"] == [
        "committed",
        "staged",
        "unstaged",
    ]


def test_build_scholar_prompt_has_expected_sections() -> None:
    prompt = build_scholar_prompt(make_packet(), [("bloom/app.py", "committed")])

    assert prompt.startswith(
        "Perform deep technical reasoning on the selected high-priority changed file entries."
    )
    assert "Return ONLY a valid JSON object matching this schema:" in prompt
    assert json.dumps(SCHOLAR_OUTPUT_SCHEMA, indent=2) in prompt
    assert "Constraints:" in prompt
    assert "Review packet:" in prompt


def test_build_scholar_prompt_includes_load_bearing_rules() -> None:
    prompt = build_scholar_prompt(make_packet(), [("bloom/app.py", "committed")])

    assert "Focus only on priority_files." in prompt
    assert "Use both path and change_origin." in prompt
    assert "observed_risks must cite specific packet evidence, not general patterns or possibilities." in prompt
    assert "Low-confidence cautions are allowed when they are grounded in specific evidence" in prompt


def test_build_scholar_prompt_payload_includes_top_level_context() -> None:
    memory = {"runs": 5, "known_hotspots": [{"path": "bloom/app.py", "times_seen": 3, "times_high_risk": 0, "times_high_focus": 0, "max_risk_score": 0, "max_review_focus_score": 0}]}
    packet = make_packet(review_mode="branch", architectural_memory=memory)

    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    assert payload["summary"] == "1 changed file entry analyzed."
    assert payload["review_mode"] == "branch"
    assert payload["architectural_memory"] == {**memory, "recurring_finding_titles": [], "recent_architectural_notes": []}
    assert payload["priority_files"] == [
        {"path": "bloom/app.py", "change_origin": "committed"},
    ]


def test_build_scholar_prompt_payload_empty_priority_list_produces_empty_impacts() -> None:
    payload = _extract_payload(make_packet(), [])

    assert payload["priority_files"] == []
    assert payload["impacts"] == []


def test_build_scholar_prompt_payload_impacts_preserve_priority_order() -> None:
    impacts = [
        FileImpact(path="bloom/app.py", change_origin="committed", risk_score=1),
        FileImpact(path="bloom/review.py", change_origin="committed", risk_score=1),
    ]
    changed_files = [
        ChangedFile(path="bloom/app.py", status="M", change_origin="committed"),
        ChangedFile(path="bloom/review.py", status="M", change_origin="committed"),
    ]
    packet = make_packet(impacts=impacts, changed_files=changed_files)
    priorities = [("bloom/review.py", "committed"), ("bloom/app.py", "committed")]

    payload = _extract_payload(packet, priorities)

    assert payload["priority_files"] == [
        {"path": "bloom/review.py", "change_origin": "committed"},
        {"path": "bloom/app.py", "change_origin": "committed"},
    ]
    assert [
        (impact["path"], impact["change_origin"])
        for impact in payload["impacts"]
    ] == [
        ("bloom/review.py", "committed"),
        ("bloom/app.py", "committed"),
    ]


def test_build_scholar_prompt_filters_impacts_by_path_and_change_origin() -> None:
    impacts = [
        FileImpact(path="bloom/app.py", change_origin="committed", risk_score=7),
        FileImpact(path="bloom/app.py", change_origin="staged", risk_score=4),
    ]
    changed_files = [
        ChangedFile(path="bloom/app.py", status="M", patch="committed-patch", change_origin="committed"),
        ChangedFile(path="bloom/app.py", status="M", patch="staged-patch", change_origin="staged"),
    ]
    packet = make_packet(impacts=impacts, changed_files=changed_files)

    payload = _extract_payload(packet, [("bloom/app.py", "staged")])

    assert payload["priority_files"] == [
        {"path": "bloom/app.py", "change_origin": "staged"},
    ]
    assert len(payload["impacts"]) == 1
    assert payload["impacts"][0]["change_origin"] == "staged"
    assert payload["impacts"][0]["patch"] == "staged-patch"


def test_build_scholar_prompt_keeps_priority_files_verbatim_but_drops_missing_impacts() -> None:
    payload = _extract_payload(
        make_packet(),
        [("bloom/missing.py", "committed"), ("bloom/app.py", "committed")],
    )

    assert payload["priority_files"] == [
        {"path": "bloom/missing.py", "change_origin": "committed"},
        {"path": "bloom/app.py", "change_origin": "committed"},
    ]
    assert [
        (impact["path"], impact["change_origin"])
        for impact in payload["impacts"]
    ] == [
        ("bloom/app.py", "committed"),
    ]


def test_build_scholar_prompt_serializes_rich_impact_fields() -> None:
    payload = _extract_payload(make_packet(), [("bloom/app.py", "committed")])

    impact = payload["impacts"][0]
    assert impact["path"] == "bloom/app.py"
    assert impact["change_origin"] == "committed"
    assert impact["dependencies"] == ["bloom/models.py"]
    assert impact["dependents"] == ["bloom/cli.py"]
    assert impact["skeleton"] == "PROMPT:bloom/app.py"
    assert impact["compact_skeleton"] == "COMPACT:bloom/app.py"
    assert impact["analysis_mode"] == "skeleton"
    assert impact["component_score"] == 7
    assert impact["component_size"] == 2
    assert impact["component_members"] == ["bloom/app.py", "bloom/review.py"]
    assert impact["risk_flags"] == ["has_dependents"]
    assert impact["risk_score"] == 6
    assert impact["risk_reasoning"] == ["File has dependents."]
    assert impact["review_focus_score"] == 8
    assert impact["review_focus_reasons"] == ["Signature changed."]
    assert impact["notes"] == ["analysis note"]
    assert "diff --git" in impact["patch"]


def test_build_scholar_prompt_serializes_semantic_changes() -> None:
    payload = _extract_payload(make_packet(), [("bloom/app.py", "committed")])

    change = payload["impacts"][0]["semantic_changes"][0]
    assert change == {
        "kind": "signature_changed",
        "item_kind": "Function",
        "item_name": "run_review_job",
        "detail": "Signature changed from `old` to `new`.",
        "old_value": "def run_review_job(): ...",
        "new_value": "def run_review_job(target): ...",
    }


def test_build_scholar_prompt_serializes_tuple_and_none_semantic_values() -> None:
    impacts = [
        FileImpact(
            path="bloom/api.py",
            change_origin="committed",
            analysis_mode="raw_fallback",
            semantic_changes=[
                SemanticChange(
                    kind="decorator_changed",
                    item_kind="Function",
                    item_name="endpoint",
                    detail="Decorators changed.",
                    old_value=("@cached",),
                    new_value=("@login_required",),
                ),
                SemanticChange(
                    kind="item_added",
                    item_kind="Function",
                    item_name="new_fn",
                    detail="New Function added.",
                ),
            ],
        )
    ]
    changed_files = [ChangedFile(path="bloom/api.py", status="M", change_origin="committed")]
    packet = make_packet(impacts=impacts, changed_files=changed_files)

    payload = _extract_payload(packet, [("bloom/api.py", "committed")])
    changes = payload["impacts"][0]["semantic_changes"]

    assert payload["impacts"][0]["analysis_mode"] == "raw_fallback"
    assert changes[0]["old_value"] == ["@cached"]
    assert changes[0]["new_value"] == ["@login_required"]
    assert changes[1]["old_value"] is None
    assert changes[1]["new_value"] is None


def test_build_scholar_prompt_serializes_neighbors() -> None:
    payload = _extract_payload(make_packet(), [("bloom/app.py", "committed")])

    assert payload["neighbors"] == [
        {
            "path": "bloom/models.py",
            "relation": "dependency",
            "compact_skeleton": "COMPACT:bloom/models.py",
            "analysis_mode": "raw_fallback",
            "component_score": 4,
            "risk_flags": ["central_file"],
            "risk_score": 3,
            "risk_reasoning": ["Imported widely."],
            "notes": ["neighbor note"],
        }
    ]


def test_build_scholar_prompt_allows_empty_neighbors() -> None:
    packet = make_packet(neighbors=[])

    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    assert payload["neighbors"] == []
