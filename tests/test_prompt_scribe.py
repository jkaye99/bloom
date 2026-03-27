from __future__ import annotations

import json

from bloom.models import (
    ChangedFile,
    FileImpact,
    ReviewPacket,
    ScholarResult,
    ScoutResult,
    SemanticChange,
)
from bloom.prompts.scribe import (
    SCRIBE_OUTPUT_SCHEMA,
    SCRIBE_SYSTEM_PROMPT,
    build_scribe_prompt,
)
from bloom.prompts.scribe_spec import ScribeOutput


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
    changed_files: list[ChangedFile] | None = None,
    review_mode: str = "branch",
    architectural_memory: dict | None = None,
) -> ReviewPacket:
    default_changed = [
        ChangedFile(
            path="bloom/app.py",
            status="M",
            patch="@@ app patch",
            change_origin="committed",
            old_path=None,
        ),
        ChangedFile(
            path="bloom/providers/factory.py",
            status="A",
            patch="@@ provider patch",
            change_origin="staged",
            old_path=None,
        ),
        ChangedFile(
            path="bloom/cli.py",
            status="M",
            patch="@@ cli patch",
            change_origin="unstaged",
            old_path=None,
        ),
    ]

    default_impacts = [
        FileImpact(
            path="bloom/app.py",
            change_origin="committed",
            analysis_mode="skeleton",
            risk_score=7,
            risk_reasoning=["File has downstream consumers."],
            review_focus_score=8,
            review_focus_reasons=["Signature changed."],
            semantic_changes=[
                SemanticChange(
                    kind="signature_changed",
                    item_kind="Function",
                    item_name="run_review_job",
                    detail="provider parameter added",
                    old_value="def run_review_job(): ...",
                    new_value="def run_review_job(provider): ...",
                )
            ],
            notes=["Important orchestration entrypoint."],
        ),
        FileImpact(
            path="bloom/providers/factory.py",
            change_origin="staged",
            analysis_mode="raw_fallback",
            risk_score=5,
            risk_reasoning=["Provider routing changed."],
            review_focus_score=7,
            review_focus_reasons=["Selection boundary changed."],
            semantic_changes=[],
            notes=["New provider selection boundary."],
        ),
        FileImpact(
            path="bloom/cli.py",
            change_origin="unstaged",
            analysis_mode="unavailable",
            risk_score=2,
            risk_reasoning=[],
            review_focus_score=2,
            review_focus_reasons=[],
            semantic_changes=[],
            notes=[],
        ),
    ]

    return ReviewPacket(
        repo_root="/tmp/repo",
        base_ref="main",
        merge_base="abc123",
        review_mode=review_mode,
        architectural_memory=architectural_memory or {"runs": 1},
        changed_files=changed_files or default_changed,
        impacts=impacts or default_impacts,
        neighbors=[],
        summary="Packet summary",
    )


def _scout() -> ScoutResult:
    return ScoutResult(priority_files=[], summary="Scout summary")


def _scholar(notes: list[dict] | None = None) -> ScholarResult:
    return ScholarResult(notes=notes or [], summary="Scholar summary")


def _priority_entries(
    entries: list[tuple[str, str]] | None = None,
) -> list[tuple[str, str]]:
    return entries or []


def _extract_payload(
    packet: ReviewPacket,
    priority_entries: list[tuple[str, str]],
    scout_result: ScoutResult,
    scholar_result: ScholarResult,
) -> dict:
    prompt = build_scribe_prompt(packet, priority_entries, scout_result, scholar_result)
    return json.loads(prompt.split("Review materials:\n", 1)[1])


def test_scribe_system_prompt_sets_role_and_core_constraints() -> None:
    assert "final first-pass review" in SCRIBE_SYSTEM_PROMPT
    assert "make human review easier" in SCRIBE_SYSTEM_PROMPT
    assert "Work from evidence, not suspicion." in SCRIBE_SYSTEM_PROMPT
    assert "Output must be valid JSON." in SCRIBE_SYSTEM_PROMPT
    assert "Return exactly one JSON object." in SCRIBE_SYSTEM_PROMPT
    assert "Do not propose automatic source edits." in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_allows_grounded_caution_but_not_unsupported_speculation() -> None:
    assert "Raise findings for concrete defects and for grounded, reviewer-useful cautions" in SCRIBE_SYSTEM_PROMPT
    assert "Cautious warnings are acceptable when uncertainty is stated clearly" in SCRIBE_SYSTEM_PROMPT
    assert "Do not raise findings based on hypothetical downstream callers, hidden integrations, reflection-based usage, unknown external tooling, or generic future maintainability concerns." in SCRIBE_SYSTEM_PROMPT
    assert 'Prefer "no strong issue found" over a weak or unsupported finding.' in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_uses_severity_and_confidence_to_frame_uncertainty() -> None:
    assert "low: grounded caution, edge case, or review-worthy concern with limited but specific evidence" in SCRIBE_SYSTEM_PROMPT
    assert "low: the finding is a cautious warning grounded in specific evidence and should be framed as something to verify" in SCRIBE_SYSTEM_PROMPT


def test_scribe_output_schema_comes_from_pydantic_model() -> None:
    assert SCRIBE_OUTPUT_SCHEMA == ScribeOutput.model_json_schema()


def test_scribe_output_schema_has_expected_contract_shape() -> None:
    assert SCRIBE_OUTPUT_SCHEMA["type"] == "object"
    assert set(SCRIBE_OUTPUT_SCHEMA["required"]) == {
        "architectural_notes",
        "findings",
        "missing_tests",
        "overall_risk",
        "summary",
    }

    properties = SCRIBE_OUTPUT_SCHEMA["properties"]
    assert properties["summary"]["type"] == "string"
    assert properties["overall_risk"]["enum"] == ["low", "medium", "high"]
    assert properties["architectural_notes"]["type"] == "array"
    assert properties["missing_tests"]["type"] == "array"
    assert properties["findings"]["type"] == "array"

    finding_schema = _resolve_ref(SCRIBE_OUTPUT_SCHEMA, properties["findings"]["items"])
    assert finding_schema["type"] == "object"
    assert finding_schema["additionalProperties"] is False
    assert finding_schema["properties"]["category"]["enum"] == [
        "runtime_configuration",
        "correctness",
        "maintainability",
        "architecture",
        "api_contract",
        "testing",
    ]
    assert finding_schema["properties"]["severity"]["enum"] == ["low", "medium", "high"]
    assert finding_schema["properties"]["confidence"]["enum"] == ["low", "medium", "high"]
    assert finding_schema["properties"]["change_origin"]["enum"] == ["committed", "staged", "unstaged"]

    missing_test_schema = _resolve_ref(SCRIBE_OUTPUT_SCHEMA, properties["missing_tests"]["items"])
    assert missing_test_schema["properties"]["change_origin"]["enum"] == ["committed", "staged", "unstaged"]


def test_build_scribe_prompt_has_expected_sections() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert prompt.startswith("Write the final first-pass review.")
    assert "Return ONLY a valid JSON object matching this schema:" in prompt
    assert json.dumps(SCRIBE_OUTPUT_SCHEMA, indent=2) in prompt
    assert "Constraints:" in prompt
    assert "Review materials:" in prompt


def test_build_scribe_prompt_includes_load_bearing_rules() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Limit findings to the most important non-redundant issues." in prompt
    assert "Every finding must cite concrete packet evidence, not only architectural importance or scores." in prompt
    assert "Low-severity findings are allowed when they are grounded in specific evidence and clearly framed as cautions or things to verify." in prompt
    assert "Do not emit an api_contract or breaking-change finding without a specific mismatch" in prompt


def test_build_scribe_prompt_payload_includes_top_level_context() -> None:
    memory = {"runs": 7, "known_hotspots": [{"path": "bloom/app.py", "times_seen": 4, "times_high_risk": 0, "times_high_focus": 0, "max_risk_score": 0, "max_review_focus_score": 0}]}
    packet = make_packet(review_mode="all", architectural_memory=memory)
    scout_result = ScoutResult(priority_files=[], summary="Scout said X")
    scholar_result = ScholarResult(notes=[], summary="Scholar said Y")

    payload = _extract_payload(packet, _priority_entries(), scout_result, scholar_result)

    assert payload["summary"] == "Packet summary"
    assert payload["review_mode"] == "all"
    assert payload["architectural_memory"] == {**memory, "recurring_finding_titles": [], "recent_architectural_notes": []}
    assert payload["scout"] == scout_result.model_dump()
    assert payload["scholar"] == scholar_result.model_dump()


def test_build_scribe_prompt_serializes_changed_file_overview() -> None:
    payload = _extract_payload(make_packet(), _priority_entries(), _scout(), _scholar())

    assert payload["changed_file_overview"] == [
        {
            "path": "bloom/app.py",
            "change_origin": "committed",
            "status": "M",
            "old_path": None,
        },
        {
            "path": "bloom/providers/factory.py",
            "change_origin": "staged",
            "status": "A",
            "old_path": None,
        },
        {
            "path": "bloom/cli.py",
            "change_origin": "unstaged",
            "status": "M",
            "old_path": None,
        },
    ]


def test_build_scribe_prompt_includes_priority_files_verbatim_and_preserves_impact_order() -> None:
    priority_entries = _priority_entries(
        [
            ("bloom/providers/factory.py", "staged"),
            ("bloom/app.py", "committed"),
        ]
    )
    payload = _extract_payload(make_packet(), priority_entries, _scout(), _scholar())

    assert payload["priority_files"] == [
        {"path": "bloom/providers/factory.py", "change_origin": "staged"},
        {"path": "bloom/app.py", "change_origin": "committed"},
    ]
    assert [
        (i["path"], i["change_origin"])
        for i in payload["priority_impacts"]
    ] == [
        ("bloom/providers/factory.py", "staged"),
        ("bloom/app.py", "committed"),
    ]


def test_build_scribe_prompt_keeps_priority_files_verbatim_but_drops_missing_impacts() -> None:
    priority_entries = _priority_entries(
        [
            ("does/not/exist.py", "committed"),
            ("bloom/app.py", "committed"),
        ]
    )
    payload = _extract_payload(make_packet(), priority_entries, _scout(), _scholar())

    assert payload["priority_files"] == [
        {"path": "does/not/exist.py", "change_origin": "committed"},
        {"path": "bloom/app.py", "change_origin": "committed"},
    ]
    assert [
        (i["path"], i["change_origin"])
        for i in payload["priority_impacts"]
    ] == [
        ("bloom/app.py", "committed"),
    ]


def test_build_scribe_prompt_empty_priority_entries_produce_empty_priority_impacts() -> None:
    payload = _extract_payload(make_packet(), _priority_entries([]), _scout(), _scholar())

    assert payload["priority_files"] == []
    assert payload["priority_impacts"] == []


def test_build_scribe_prompt_serializes_priority_impact_fields() -> None:
    payload = _extract_payload(
        make_packet(),
        _priority_entries([("bloom/app.py", "committed")]),
        _scout(),
        _scholar(),
    )

    impact = payload["priority_impacts"][0]
    assert impact["path"] == "bloom/app.py"
    assert impact["change_origin"] == "committed"
    assert impact["analysis_mode"] == "skeleton"
    assert impact["risk_score"] == 7
    assert impact["risk_reasoning"] == ["File has downstream consumers."]
    assert impact["review_focus_score"] == 8
    assert impact["review_focus_reasons"] == ["Signature changed."]
    assert impact["notes"] == ["Important orchestration entrypoint."]


def test_build_scribe_prompt_serializes_semantic_changes() -> None:
    payload = _extract_payload(
        make_packet(),
        _priority_entries([("bloom/app.py", "committed")]),
        _scout(),
        _scholar(),
    )

    assert payload["priority_impacts"][0]["semantic_changes"][0] == {
        "kind": "signature_changed",
        "item_kind": "Function",
        "item_name": "run_review_job",
        "detail": "provider parameter added",
        "old_value": "def run_review_job(): ...",
        "new_value": "def run_review_job(provider): ...",
    }


def test_build_scribe_prompt_serializes_tuple_and_none_semantic_values() -> None:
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
    changed_files = [
        ChangedFile(
            path="bloom/api.py",
            status="M",
            patch=None,
            change_origin="committed",
            old_path=None,
        )
    ]
    packet = make_packet(impacts=impacts, changed_files=changed_files)

    payload = _extract_payload(
        packet,
        _priority_entries([("bloom/api.py", "committed")]),
        _scout(),
        _scholar(),
    )
    changes = payload["priority_impacts"][0]["semantic_changes"]

    assert payload["priority_impacts"][0]["analysis_mode"] == "raw_fallback"
    assert changes[0]["old_value"] == ["@cached"]
    assert changes[0]["new_value"] == ["@login_required"]
    assert changes[1]["old_value"] is None
    assert changes[1]["new_value"] is None
