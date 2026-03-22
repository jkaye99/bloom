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


# ── fixtures ──────────────────────────────────────────────────────────────────

def make_packet(
    *,
    impacts: list[FileImpact] | None = None,
    changed_files: list[ChangedFile] | None = None,
    architectural_memory: dict | None = None,
    review_mode: str = "branch",
) -> ReviewPacket:
    default_changed = [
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
    ]

    default_impacts = [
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
            risk_score=5,
            risk_reasoning=["Factory key mismatch could fail at runtime."],
            review_focus_score=6,
            review_focus_reasons=["New structural item added."],
            semantic_changes=[
                SemanticChange(
                    kind="item_added",
                    item_kind="Function",
                    item_name="create_provider",
                    detail="new provider factory added",
                    old_value=None,
                    new_value="def create_provider(...): ...",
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
    ]

    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode=review_mode,
        architectural_memory=architectural_memory or {"runs": 4, "known_hotspots": []},
        changed_files=changed_files if changed_files is not None else default_changed,
        impacts=impacts if impacts is not None else default_impacts,
        neighbors=[],
        summary="Packet summary",
    )


def _scout(priority_files: list[dict] | None = None) -> dict:
    return {"priority_files": priority_files or [], "summary": "Scout summary"}


def _scholar(notes: list[dict] | None = None) -> dict:
    return {"notes": notes or [], "summary": "Scholar summary"}


def _priority_entries(
    entries: list[tuple[str, str]] | None = None,
) -> list[tuple[str, str]]:
    return entries or []


def _extract_payload(
    packet: ReviewPacket,
    priority_entries: list[tuple[str, str]],
    scout_result: dict,
    scholar_result: dict,
) -> dict:
    prompt = build_scribe_prompt(packet, priority_entries, scout_result, scholar_result)
    return json.loads(prompt.split("Review materials:\n", 1)[1])


# ── system prompt — role and core standards ───────────────────────────────────

def test_scribe_system_prompt_describes_role() -> None:
    assert "final first-pass review" in SCRIBE_SYSTEM_PROMPT
    assert "make human review easier" in SCRIBE_SYSTEM_PROMPT
    assert "not to rewrite the code" in SCRIBE_SYSTEM_PROMPT
    assert "Work from evidence, not suspicion." in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_requires_json_output() -> None:
    assert "Output must be valid JSON." in SCRIBE_SYSTEM_PROMPT
    assert "Do not output prose before or after the JSON." in SCRIBE_SYSTEM_PROMPT
    assert "Do not use markdown." in SCRIBE_SYSTEM_PROMPT
    assert "Do not use code fences." in SCRIBE_SYSTEM_PROMPT
    assert "Return exactly one JSON object." in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_prohibits_source_edits() -> None:
    assert "Do not propose automatic source edits." in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_instructs_scout_scholar_as_guidance_only() -> None:
    assert "Use scout and scholar outputs as guidance, but only raise findings supported by the packet and analysis." in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_requires_specific_evidence_per_finding() -> None:
    assert "Every finding must include specific evidence." in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_prefers_fewer_higher_value_findings() -> None:
    assert "Prefer fewer, higher-value findings over many weak ones." in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_instructs_merging_overlapping_observations() -> None:
    assert "Merge overlapping observations into stronger findings." in SCRIBE_SYSTEM_PROMPT


# ── system prompt — change_origin sensitivity ─────────────────────────────────

def test_scribe_system_prompt_instructs_change_origin_sensitivity() -> None:
    assert "Be sensitive to change_origin:" in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_committed_strongest_confidence() -> None:
    assert "committed: strongest confidence" in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_staged_medium_confidence() -> None:
    assert "staged: medium confidence" in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_unstaged_work_in_progress() -> None:
    assert "unstaged: treat as likely work in progress and use a softer tone when appropriate" in SCRIBE_SYSTEM_PROMPT


# ── system prompt — finding threshold ────────────────────────────────────────

def test_scribe_system_prompt_contains_finding_threshold_section() -> None:
    assert "Finding threshold:" in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_requires_concrete_evidence_for_findings() -> None:
    assert "Raise findings only for concrete, evidence-backed problems." in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_prohibits_hypothetical_callers_and_hidden_integrations() -> None:
    assert (
        "Do not raise findings based on hypothetical downstream callers, hidden integrations, reflection-based usage, unknown external tooling, or generic future maintainability concerns."
        in SCRIBE_SYSTEM_PROMPT
    )


def test_scribe_system_prompt_requires_specific_breaking_change_evidence() -> None:
    assert (
        "Do not describe something as a breaking change or api-contract problem unless the packet shows a specific mismatch, broken caller, missing required evidence, or concrete inconsistency."
        in SCRIBE_SYSTEM_PROMPT
    )


def test_scribe_system_prompt_suppresses_internal_implementation_only_findings() -> None:
    assert (
        "Do not treat synchronized refactors, private-helper changes, internal data-access rewrites, lazy exports, intentional serializer differences, or other internal implementation changes as findings unless the packet shows a concrete regression or missing required evidence."
        in SCRIBE_SYSTEM_PROMPT
    )


def test_scribe_system_prompt_demotes_architectural_signals() -> None:
    assert (
        "Architectural importance, dependency centrality, historical context, risk_score, and review_focus_score are prioritization signals, not proof of a defect."
        in SCRIBE_SYSTEM_PROMPT
    )


def test_scribe_system_prompt_prefers_missing_tests_over_weak_findings() -> None:
    assert (
        "If evidence is incomplete, prefer a missing_tests entry, an architectural_note, or no finding at all."
        in SCRIBE_SYSTEM_PROMPT
    )


def test_scribe_system_prompt_prefers_no_issue_over_speculation() -> None:
    assert 'Prefer "no strong issue found" over a weak or speculative finding.' in SCRIBE_SYSTEM_PROMPT


# ── system prompt — severity guidance ────────────────────────────────────────

def test_scribe_system_prompt_contains_severity_guidance_section() -> None:
    assert "Severity guidance:" in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_defines_high_severity() -> None:
    assert "high: likely real defect or serious inconsistency with strong evidence" in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_defines_medium_severity() -> None:
    assert "medium: concrete risk or mismatch with meaningful evidence" in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_defines_low_severity() -> None:
    assert "low: minor but grounded issue" in SCRIBE_SYSTEM_PROMPT


def test_scribe_system_prompt_prohibits_speculative_findings() -> None:
    assert "speculative or weakly supported concerns should not become findings" in SCRIBE_SYSTEM_PROMPT


# ── output schema ─────────────────────────────────────────────────────────────

def test_scribe_output_schema_has_top_level_fields() -> None:
    assert "summary" in SCRIBE_OUTPUT_SCHEMA
    assert "overall_risk" in SCRIBE_OUTPUT_SCHEMA
    assert "findings" in SCRIBE_OUTPUT_SCHEMA
    assert "missing_tests" in SCRIBE_OUTPUT_SCHEMA
    assert "architectural_notes" in SCRIBE_OUTPUT_SCHEMA


def test_scribe_output_schema_finding_has_all_required_fields() -> None:
    finding = SCRIBE_OUTPUT_SCHEMA["findings"][0]
    assert "category" in finding
    assert "severity" in finding
    assert "file" in finding
    assert "title" in finding
    assert "evidence" in finding
    assert "explanation" in finding
    assert "suggestion" in finding
    assert "confidence" in finding


def test_scribe_output_schema_finding_file_placeholder() -> None:
    assert SCRIBE_OUTPUT_SCHEMA["findings"][0]["file"] == "path/to/file"


def test_scribe_output_schema_missing_test_has_required_fields() -> None:
    item = SCRIBE_OUTPUT_SCHEMA["missing_tests"][0]
    assert "file" in item
    assert "reason" in item
    assert item["file"] == "path/to/file"


def test_scribe_output_schema_architectural_notes_is_list_of_strings() -> None:
    notes = SCRIBE_OUTPUT_SCHEMA["architectural_notes"]
    assert isinstance(notes, list)
    assert len(notes) >= 1
    assert isinstance(notes[0], str)


# ── prompt structure ──────────────────────────────────────────────────────────

def test_build_scribe_prompt_starts_with_task_instruction() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert prompt.startswith("Write the final first-pass review.")


def test_build_scribe_prompt_contains_schema_block() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Return ONLY a valid JSON object matching this schema:" in prompt
    assert json.dumps(SCRIBE_OUTPUT_SCHEMA, indent=2) in prompt


def test_build_scribe_prompt_contains_constraints_section() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Constraints:" in prompt


def test_build_scribe_prompt_contains_review_materials_section() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Review materials:" in prompt


def test_build_scribe_prompt_payload_is_valid_json() -> None:
    payload = _extract_payload(make_packet(), _priority_entries(), _scout(), _scholar())

    assert isinstance(payload, dict)


# ── payload top-level fields ──────────────────────────────────────────────────

def test_build_scribe_prompt_payload_includes_summary_and_mode() -> None:
    packet = make_packet(review_mode="all")
    payload = _extract_payload(packet, _priority_entries(), _scout(), _scholar())

    assert payload["summary"] == "Packet summary"
    assert payload["review_mode"] == "all"


def test_build_scribe_prompt_payload_includes_architectural_memory() -> None:
    memory = {"runs": 7, "known_hotspots": [{"path": "bloom/app.py", "times_seen": 4}]}
    packet = make_packet(architectural_memory=memory)
    payload = _extract_payload(packet, _priority_entries(), _scout(), _scholar())

    assert payload["architectural_memory"] == memory


def test_build_scribe_prompt_payload_includes_scout_and_scholar_verbatim() -> None:
    scout_result = {"priority_files": [], "summary": "Scout said X"}
    scholar_result = {"notes": [], "summary": "Scholar said Y"}
    payload = _extract_payload(make_packet(), _priority_entries(), scout_result, scholar_result)

    assert payload["scout"] == scout_result
    assert payload["scholar"] == scholar_result


# ── changed file overview ─────────────────────────────────────────────────────

def test_build_scribe_prompt_changed_file_overview_length() -> None:
    payload = _extract_payload(make_packet(), _priority_entries(), _scout(), _scholar())

    assert len(payload["changed_file_overview"]) == 3


def test_build_scribe_prompt_changed_file_overview_fields() -> None:
    payload = _extract_payload(make_packet(), _priority_entries(), _scout(), _scholar())

    assert payload["changed_file_overview"][0] == {
        "path": "bloom/app.py",
        "change_origin": "committed",
        "status": "M",
        "old_path": None,
    }
    assert payload["changed_file_overview"][1] == {
        "path": "bloom/providers/factory.py",
        "change_origin": "staged",
        "status": "A",
        "old_path": None,
    }
    assert payload["changed_file_overview"][2] == {
        "path": "bloom/cli.py",
        "change_origin": "unstaged",
        "status": "M",
        "old_path": None,
    }


def test_build_scribe_prompt_changed_file_overview_includes_old_path_for_renames() -> None:
    changed_files = [
        ChangedFile(
            path="bloom/new_name.py",
            status="R100",
            patch=None,
            change_origin="committed",
            old_path="bloom/old_name.py",
        )
    ]
    impacts = [FileImpact(path="bloom/new_name.py", change_origin="committed")]
    packet = make_packet(changed_files=changed_files, impacts=impacts)
    payload = _extract_payload(packet, _priority_entries(), _scout(), _scholar())

    overview = payload["changed_file_overview"][0]
    assert overview["path"] == "bloom/new_name.py"
    assert overview["old_path"] == "bloom/old_name.py"
    assert overview["status"] == "R100"


# ── provided priority entries ─────────────────────────────────────────────────

def test_build_scribe_prompt_includes_priority_files_verbatim() -> None:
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


def test_build_scribe_prompt_priority_impacts_follow_priority_entry_order() -> None:
    priority_entries = _priority_entries(
        [
            ("bloom/providers/factory.py", "staged"),
            ("bloom/app.py", "committed"),
        ]
    )
    payload = _extract_payload(make_packet(), priority_entries, _scout(), _scholar())

    assert [
        (i["path"], i["change_origin"])
        for i in payload["priority_impacts"]
    ] == [
        ("bloom/providers/factory.py", "staged"),
        ("bloom/app.py", "committed"),
    ]


def test_build_scribe_prompt_ignores_priority_entries_not_present_in_packet() -> None:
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


def test_build_scribe_prompt_empty_priority_entries_produces_empty_priority_impacts() -> None:
    payload = _extract_payload(make_packet(), _priority_entries([]), _scout(), _scholar())

    assert payload["priority_files"] == []
    assert payload["priority_impacts"] == []


# ── priority impact field serialization ──────────────────────────────────────

def test_build_scribe_prompt_serializes_all_priority_impact_fields() -> None:
    priority_entries = _priority_entries([("bloom/app.py", "committed")])
    payload = _extract_payload(make_packet(), priority_entries, _scout(), _scholar())

    impact = payload["priority_impacts"][0]
    assert impact["path"] == "bloom/app.py"
    assert impact["change_origin"] == "committed"
    assert impact["risk_score"] == 7
    assert impact["risk_reasoning"] == ["File has downstream consumers."]
    assert impact["review_focus_score"] == 8
    assert impact["review_focus_reasons"] == ["Signature changed."]
    assert impact["notes"] == ["Important orchestration entrypoint."]


def test_build_scribe_prompt_serializes_semantic_changes_with_old_new_values() -> None:
    priority_entries = _priority_entries([("bloom/app.py", "committed")])
    payload = _extract_payload(make_packet(), priority_entries, _scout(), _scholar())

    change = payload["priority_impacts"][0]["semantic_changes"][0]
    assert change["kind"] == "signature_changed"
    assert change["item_kind"] == "Function"
    assert change["item_name"] == "run_review_job"
    assert change["detail"] == "provider parameter added"
    assert change["old_value"] == "def run_review_job(): ..."
    assert change["new_value"] == "def run_review_job(provider): ..."


def test_build_scribe_prompt_serializes_decorator_tuple_values_as_lists() -> None:
    impacts = [
        FileImpact(
            path="bloom/api.py",
            change_origin="committed",
            semantic_changes=[
                SemanticChange(
                    kind="decorator_changed",
                    item_kind="Function",
                    item_name="endpoint",
                    detail="Decorators changed.",
                    old_value=("@cached",),
                    new_value=("@login_required",),
                )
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
    priority_entries = _priority_entries([("bloom/api.py", "committed")])
    payload = _extract_payload(packet, priority_entries, _scout(), _scholar())

    change = payload["priority_impacts"][0]["semantic_changes"][0]
    assert change["old_value"] == ["@cached"]
    assert change["new_value"] == ["@login_required"]


def test_build_scribe_prompt_serializes_none_old_new_values() -> None:
    impacts = [
        FileImpact(
            path="bloom/app.py",
            change_origin="committed",
            semantic_changes=[
                SemanticChange(
                    kind="item_added",
                    item_kind="Function",
                    item_name="new_fn",
                    detail="New Function added.",
                )
            ],
        )
    ]
    changed_files = [
        ChangedFile(
            path="bloom/app.py",
            status="M",
            patch=None,
            change_origin="committed",
            old_path=None,
        )
    ]
    packet = make_packet(impacts=impacts, changed_files=changed_files)
    priority_entries = _priority_entries([("bloom/app.py", "committed")])
    payload = _extract_payload(packet, priority_entries, _scout(), _scholar())

    change = payload["priority_impacts"][0]["semantic_changes"][0]
    assert change["old_value"] is None
    assert change["new_value"] is None


# ── constraint rules ──────────────────────────────────────────────────────────

def test_build_scribe_prompt_contains_limit_findings_rule() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Limit findings to the most important non-redundant issues." in prompt


def test_build_scribe_prompt_contains_combine_overlapping_rule() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "If two observations describe the same risk, combine them." in prompt


def test_build_scribe_prompt_contains_prefer_packet_evidence_rule() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Prefer evidence from selected changed file entries; use architectural_memory only when it materially strengthens the evidence." in prompt


def test_build_scribe_prompt_contains_high_value_signals_rule() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Treat signature changes, removed items, file deletion, decorator changes, renames/path changes, parse/analysis notes, and change-origin context as high-value review signals." in prompt


def test_build_scribe_prompt_contains_concrete_evidence_required_rule() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Every finding must cite concrete packet evidence, not only architectural importance or scores." in prompt


def test_build_scribe_prompt_contains_no_invented_callers_rule() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Do not invent downstream callers, unknown integrations, unsupported failure paths, or hidden consumers." in prompt


def test_build_scribe_prompt_contains_breaking_change_threshold_rule() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Do not emit an api_contract or breaking-change finding without a specific mismatch, broken caller, missing required evidence, or concrete inconsistency shown in the packet." in prompt


def test_build_scribe_prompt_contains_internal_refactor_suppression_rule() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Do not emit a finding for synchronized in-repo refactors or internal implementation changes unless the packet shows a concrete regression, dropped required data, or failing test." in prompt


def test_build_scribe_prompt_contains_private_helper_suppression_rule() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Do not emit a finding for private or underscore-prefixed helper changes unless the packet shows a specific broken caller, exported API dependency, or failing test." in prompt


def test_build_scribe_prompt_contains_no_design_confirmation_rule() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "Do not emit a finding that only asks for confirmation that an intentional deterministic fallback, tie-breaker, or design choice is desired." in prompt


def test_build_scribe_prompt_contains_weak_evidence_prefers_missing_tests_rule() -> None:
    prompt = build_scribe_prompt(make_packet(), _priority_entries(), _scout(), _scholar())

    assert "If evidence is weak or incomplete, prefer missing_tests or architectural_notes over a finding." in prompt
