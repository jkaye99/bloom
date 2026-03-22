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


# ── fixtures ──────────────────────────────────────────────────────────────────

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
        changed_files=changed_files or default_changed,
        impacts=impacts if impacts is not None else default_impacts,
        neighbors=neighbors if neighbors is not None else default_neighbors,
        summary="1 changed file entry analyzed.",
    )


def _extract_payload(packet: ReviewPacket, priorities: list[tuple[str, str]]) -> dict:
    prompt = build_scholar_prompt(packet, priorities)
    marker = "Review packet:\n"
    return json.loads(prompt.split(marker, 1)[1])


# ── system prompt ─────────────────────────────────────────────────────────────

def test_scholar_system_prompt_describes_role() -> None:
    assert "deep technical reasoning" in SCHOLAR_SYSTEM_PROMPT
    assert "review packet" in SCHOLAR_SYSTEM_PROMPT


def test_scholar_system_prompt_requires_json_output() -> None:
    assert "Output must be valid JSON." in SCHOLAR_SYSTEM_PROMPT
    assert "Do not output prose before or after the JSON." in SCHOLAR_SYSTEM_PROMPT
    assert "Do not use markdown." in SCHOLAR_SYSTEM_PROMPT
    assert "Do not use code fences." in SCHOLAR_SYSTEM_PROMPT
    assert "Return exactly one JSON object." in SCHOLAR_SYSTEM_PROMPT


def test_scholar_system_prompt_specifies_focus_areas() -> None:
    assert "correctness risks" in SCHOLAR_SYSTEM_PROMPT
    assert "API changes" in SCHOLAR_SYSTEM_PROMPT
    assert "runtime/configuration implications" in SCHOLAR_SYSTEM_PROMPT
    assert "ripple effects" in SCHOLAR_SYSTEM_PROMPT


def test_scholar_system_prompt_instructs_semantic_changes_usage() -> None:
    assert "Use semantic_changes heavily." in SCHOLAR_SYSTEM_PROMPT


def test_scholar_system_prompt_instructs_neighbor_usage() -> None:
    assert "Use neighbors only for architectural context." in SCHOLAR_SYSTEM_PROMPT


def test_scholar_system_prompt_prohibits_premature_findings() -> None:
    assert "Do not output final user-facing review findings yet." in SCHOLAR_SYSTEM_PROMPT


def test_scholar_system_prompt_instructs_change_origin_differentiation() -> None:
    assert "Treat the same path with different change_origin values as different review targets." in SCHOLAR_SYSTEM_PROMPT


def test_scholar_system_prompt_contains_evidence_standards_header() -> None:
    assert "Evidence standards for observed_risks:" in SCHOLAR_SYSTEM_PROMPT


def test_scholar_system_prompt_requires_observable_evidence() -> None:
    assert (
        "A risk is only valid if it is directly observable in the patch, semantic_changes, notes, or immediate architectural context"
        in SCHOLAR_SYSTEM_PROMPT
    )
    assert "not inferred from general patterns" in SCHOLAR_SYSTEM_PROMPT


def test_scholar_system_prompt_prohibits_annotation_as_breaking_change() -> None:
    assert "Adding type annotations or optional fields with defaults is NOT a breaking change" in SCHOLAR_SYSTEM_PROMPT


def test_scholar_system_prompt_limits_co_updated_caller_risks() -> None:
    assert (
        "If the packet shows that a caller was also changed alongside a callee, do not flag the caller as potentially broken"
        in SCHOLAR_SYSTEM_PROMPT
    )


def test_scholar_system_prompt_prohibits_hardcoded_value_risks() -> None:
    assert (
        "Do not raise risks about hardcoded values, configuration externalization, or maintainability patterns"
        in SCHOLAR_SYSTEM_PROMPT
    )


def test_scholar_system_prompt_requires_evidence_for_speculative_language() -> None:
    assert (
        "Risks phrased as \"could\", \"may\", or \"might\" must cite specific evidence from the packet"
        in SCHOLAR_SYSTEM_PROMPT
    )


def test_scholar_system_prompt_demotes_architectural_scores() -> None:
    assert (
        "Architectural centrality, dependency relationships, risk_score, and review_focus_score are prioritization signals, not proof of a defect."
        in SCHOLAR_SYSTEM_PROMPT
    )


def test_scholar_system_prompt_demotes_neighbor_evidence() -> None:
    assert (
        "Neighbors are for immediate architectural context only; they do not by themselves prove that the changed file is wrong."
        in SCHOLAR_SYSTEM_PROMPT
    )


def test_scholar_system_prompt_prefers_followups_over_weak_risks() -> None:
    assert (
        "If evidence is weak or incomplete, prefer a cautious observation or suggested_followup over a strong risk claim."
        in SCHOLAR_SYSTEM_PROMPT
    )


def test_scholar_system_prompt_prefers_no_issue_over_speculation() -> None:
    assert "Prefer \"no clear issue found\" over generic or speculative concerns." in SCHOLAR_SYSTEM_PROMPT


# ── output schema ─────────────────────────────────────────────────────────────

def test_scholar_output_schema_has_notes_list() -> None:
    assert "notes" in SCHOLAR_OUTPUT_SCHEMA
    assert isinstance(SCHOLAR_OUTPUT_SCHEMA["notes"], list)
    assert len(SCHOLAR_OUTPUT_SCHEMA["notes"]) >= 1


def test_scholar_output_schema_note_has_required_fields() -> None:
    note = SCHOLAR_OUTPUT_SCHEMA["notes"][0]
    assert "file" in note
    assert "change_origin" in note
    assert "observations" in note
    assert "observed_risks" in note
    assert "suggested_followups" in note


def test_scholar_output_schema_has_summary() -> None:
    assert "summary" in SCHOLAR_OUTPUT_SCHEMA


# ── prompt structure ──────────────────────────────────────────────────────────

def test_build_scholar_prompt_starts_with_task_instruction() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert prompt.startswith(
        "Perform deep technical reasoning on the selected high-priority changed file entries."
    )


def test_build_scholar_prompt_contains_schema_block() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "Return ONLY a valid JSON object matching this schema:" in prompt
    assert json.dumps(SCHOLAR_OUTPUT_SCHEMA, indent=2) in prompt


def test_build_scholar_prompt_contains_constraints_section() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "Constraints:" in prompt


def test_build_scholar_prompt_contains_review_packet_section() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "Review packet:" in prompt


def test_build_scholar_prompt_payload_is_valid_json() -> None:
    packet = make_packet()
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    assert isinstance(payload, dict)


# ── payload top-level fields ──────────────────────────────────────────────────

def test_build_scholar_prompt_payload_includes_summary_and_mode() -> None:
    packet = make_packet(review_mode="branch")
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    assert payload["summary"] == "1 changed file entry analyzed."
    assert payload["review_mode"] == "branch"


def test_build_scholar_prompt_payload_includes_architectural_memory() -> None:
    memory = {"runs": 5, "known_hotspots": [{"path": "bloom/app.py", "times_seen": 3}]}
    packet = make_packet(architectural_memory=memory)
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    assert payload["architectural_memory"] == memory


def test_build_scholar_prompt_payload_includes_priority_files_list() -> None:
    packet = make_packet()
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    assert payload["priority_files"] == [
        {"path": "bloom/app.py", "change_origin": "committed"}
    ]


def test_build_scholar_prompt_payload_priority_files_preserves_order() -> None:
    impacts = [
        FileImpact(path="bloom/app.py", change_origin="committed"),
        FileImpact(path="bloom/review.py", change_origin="committed"),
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


def test_build_scholar_prompt_payload_empty_priority_list() -> None:
    packet = make_packet()
    payload = _extract_payload(packet, [])

    assert payload["priority_files"] == []
    assert payload["impacts"] == []


# ── impact filtering ──────────────────────────────────────────────────────────

def test_build_scholar_prompt_only_includes_selected_impacts() -> None:
    impacts = [
        FileImpact(path="bloom/app.py", change_origin="committed", risk_score=8),
        FileImpact(path="bloom/review.py", change_origin="committed", risk_score=3),
        FileImpact(path="bloom/models.py", change_origin="committed", risk_score=5),
    ]
    changed_files = [
        ChangedFile(path=p, status="M", change_origin="committed")
        for p in ["bloom/app.py", "bloom/review.py", "bloom/models.py"]
    ]
    packet = make_packet(impacts=impacts, changed_files=changed_files)
    payload = _extract_payload(
        packet,
        [("bloom/app.py", "committed"), ("bloom/models.py", "committed")],
    )

    included = [i["path"] for i in payload["impacts"]]
    assert "bloom/app.py" in included
    assert "bloom/models.py" in included
    assert "bloom/review.py" not in included


def test_build_scholar_prompt_returns_empty_impacts_when_no_priorities_match() -> None:
    packet = make_packet()
    payload = _extract_payload(packet, [("bloom/nonexistent.py", "committed")])

    assert payload["impacts"] == []


def test_build_scholar_prompt_filters_by_both_path_and_change_origin() -> None:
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

    assert len(payload["impacts"]) == 1
    assert payload["impacts"][0]["change_origin"] == "staged"


# ── impact field serialization ────────────────────────────────────────────────

def test_build_scholar_prompt_payload_includes_all_impact_fields() -> None:
    packet = make_packet()
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    assert len(payload["impacts"]) == 1
    impact = payload["impacts"][0]

    assert impact["path"] == "bloom/app.py"
    assert impact["change_origin"] == "committed"
    assert impact["dependencies"] == ["bloom/models.py"]
    assert impact["dependents"] == ["bloom/cli.py"]
    assert impact["skeleton"] == "PROMPT:bloom/app.py"
    assert impact["compact_skeleton"] == "COMPACT:bloom/app.py"
    assert impact["component_score"] == 7
    assert impact["component_size"] == 2
    assert impact["component_members"] == ["bloom/app.py", "bloom/review.py"]
    assert impact["risk_flags"] == ["has_dependents"]
    assert impact["risk_score"] == 6
    assert impact["risk_reasoning"] == ["File has dependents."]
    assert impact["review_focus_score"] == 8
    assert impact["review_focus_reasons"] == ["Signature changed."]
    assert impact["notes"] == ["analysis note"]


def test_build_scholar_prompt_payload_includes_patch_from_changed_files() -> None:
    packet = make_packet()
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    assert "patch" in payload["impacts"][0]
    assert "diff --git" in payload["impacts"][0]["patch"]


def test_build_scholar_prompt_payload_patch_is_none_when_no_matching_changed_file() -> None:
    impacts = [FileImpact(path="bloom/app.py", change_origin="committed")]
    changed_files = [ChangedFile(path="bloom/other.py", status="M", change_origin="committed")]
    packet = make_packet(impacts=impacts, changed_files=changed_files)
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    assert payload["impacts"][0]["patch"] is None


def test_build_scholar_prompt_payload_patch_matched_by_path_and_origin() -> None:
    impacts = [
        FileImpact(path="bloom/app.py", change_origin="committed"),
        FileImpact(path="bloom/app.py", change_origin="staged"),
    ]
    changed_files = [
        ChangedFile(path="bloom/app.py", status="M", patch="committed-patch", change_origin="committed"),
        ChangedFile(path="bloom/app.py", status="M", patch="staged-patch", change_origin="staged"),
    ]
    packet = make_packet(impacts=impacts, changed_files=changed_files)
    payload = _extract_payload(
        packet,
        [("bloom/app.py", "committed"), ("bloom/app.py", "staged")],
    )

    by_origin = {i["change_origin"]: i["patch"] for i in payload["impacts"]}
    assert by_origin["committed"] == "committed-patch"
    assert by_origin["staged"] == "staged-patch"


# ── semantic change serialization ─────────────────────────────────────────────

def test_build_scholar_prompt_serializes_signature_changed_with_old_new_values() -> None:
    packet = make_packet()
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    change = payload["impacts"][0]["semantic_changes"][0]
    assert change["kind"] == "signature_changed"
    assert change["item_kind"] == "Function"
    assert change["item_name"] == "run_review_job"
    assert change["detail"] == "Signature changed from `old` to `new`."
    assert change["old_value"] == "def run_review_job(): ..."
    assert change["new_value"] == "def run_review_job(target): ..."


def test_build_scholar_prompt_serializes_decorator_change_with_tuple_values() -> None:
    impacts = [
        FileImpact(
            path="bloom/api.py",
            change_origin="committed",
            semantic_changes=[
                SemanticChange(
                    kind="decorator_changed",
                    item_kind="Function",
                    item_name="endpoint",
                    detail="Decorators changed from `@cached` to `@login_required`.",
                    old_value=("@cached",),
                    new_value=("@login_required",),
                )
            ],
        )
    ]
    changed_files = [ChangedFile(path="bloom/api.py", status="M", change_origin="committed")]
    packet = make_packet(impacts=impacts, changed_files=changed_files)
    payload = _extract_payload(packet, [("bloom/api.py", "committed")])

    change = payload["impacts"][0]["semantic_changes"][0]
    assert change["kind"] == "decorator_changed"
    assert change["old_value"] == ["@cached"]
    assert change["new_value"] == ["@login_required"]


def test_build_scholar_prompt_serializes_none_old_new_values() -> None:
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
    changed_files = [ChangedFile(path="bloom/app.py", status="M", change_origin="committed")]
    packet = make_packet(impacts=impacts, changed_files=changed_files)
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    change = payload["impacts"][0]["semantic_changes"][0]
    assert change["old_value"] is None
    assert change["new_value"] is None


def test_build_scholar_prompt_serializes_multiple_semantic_changes() -> None:
    impacts = [
        FileImpact(
            path="bloom/app.py",
            change_origin="committed",
            semantic_changes=[
                SemanticChange(kind="item_removed", item_kind="Function", item_name="old_fn", detail="removed"),
                SemanticChange(kind="item_added", item_kind="Function", item_name="new_fn", detail="added"),
                SemanticChange(
                    kind="decorator_added",
                    item_kind="Function",
                    item_name="endpoint",
                    detail="Decorators added.",
                    new_value=("@login_required",),
                ),
            ],
        )
    ]
    changed_files = [ChangedFile(path="bloom/app.py", status="M", change_origin="committed")]
    packet = make_packet(impacts=impacts, changed_files=changed_files)
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    changes = payload["impacts"][0]["semantic_changes"]
    assert len(changes) == 3
    assert changes[0]["kind"] == "item_removed"
    assert changes[1]["kind"] == "item_added"
    assert changes[2]["kind"] == "decorator_added"


# ── neighbor serialization ────────────────────────────────────────────────────

def test_build_scholar_prompt_payload_includes_all_neighbor_fields() -> None:
    packet = make_packet()
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    assert len(payload["neighbors"]) == 1
    neighbor = payload["neighbors"][0]

    assert neighbor["path"] == "bloom/models.py"
    assert neighbor["relation"] == "dependency"
    assert neighbor["compact_skeleton"] == "COMPACT:bloom/models.py"
    assert neighbor["component_score"] == 4
    assert neighbor["risk_flags"] == ["central_file"]
    assert neighbor["risk_score"] == 3
    assert neighbor["risk_reasoning"] == ["Imported widely."]
    assert neighbor["notes"] == ["neighbor note"]


def test_build_scholar_prompt_payload_includes_all_neighbors_regardless_of_priority_selection() -> None:
    neighbors = [
        NeighborContext(path="bloom/models.py", relation="dependency"),
        NeighborContext(path="bloom/cli.py", relation="dependent"),
    ]
    packet = make_packet(neighbors=neighbors)
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    neighbor_paths = [n["path"] for n in payload["neighbors"]]
    assert "bloom/models.py" in neighbor_paths
    assert "bloom/cli.py" in neighbor_paths


def test_build_scholar_prompt_payload_empty_neighbors_when_none_present() -> None:
    packet = make_packet(neighbors=[])
    payload = _extract_payload(packet, [("bloom/app.py", "committed")])

    assert payload["neighbors"] == []


# ── constraint rules ──────────────────────────────────────────────────────────

def test_build_scholar_prompt_contains_focus_only_on_priority_rule() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "Focus only on priority_files." in prompt


def test_build_scholar_prompt_contains_path_and_origin_rule() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "Use both path and change_origin." in prompt


def test_build_scholar_prompt_contains_architectural_memory_rule() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "Use architectural_memory where it provides useful historical context." in prompt


def test_build_scholar_prompt_contains_neighbor_context_only_rule() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "Use neighbors only for immediate architectural context, not as proof of a defect." in prompt


def test_build_scholar_prompt_contains_primary_evidence_sources_rule() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "Use semantic_changes, notes, and patch text as primary evidence." in prompt


def test_build_scholar_prompt_contains_co_updated_caller_rule() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert (
        "Do not flag callers as potentially broken if the packet shows they were updated alongside the callee"
        in prompt
    )


def test_build_scholar_prompt_contains_annotation_not_breaking_rule() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "Do not flag type annotation additions or optional dataclass fields as breaking changes." in prompt


def test_build_scholar_prompt_contains_no_hardcoded_value_risks_rule() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "Do not raise risks about hardcoded values or maintainability patterns" in prompt


def test_build_scholar_prompt_contains_scores_amplify_evidence_rule() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "Architectural scores and dependency centrality should amplify evidence, not replace it." in prompt


def test_build_scholar_prompt_contains_observed_risks_must_cite_evidence_rule() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert (
        "observed_risks must cite specific evidence from the packet, not general patterns or possibilities."
        in prompt
    )


def test_build_scholar_prompt_contains_weak_evidence_prefers_followup_rule() -> None:
    packet = make_packet()
    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "If evidence is weak, prefer a suggested_followup over a strong risk claim." in prompt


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

    assert [
        (impact["path"], impact["change_origin"])
        for impact in payload["impacts"]
    ] == [
        ("bloom/review.py", "committed"),
        ("bloom/app.py", "committed"),
    ]


def test_build_scholar_prompt_payload_keeps_priority_files_verbatim_but_filters_impacts() -> None:
    packet = make_packet()
    priorities = [
        ("bloom/missing.py", "committed"),
        ("bloom/app.py", "committed"),
    ]
    payload = _extract_payload(packet, priorities)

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
