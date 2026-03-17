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


def make_packet() -> ReviewPacket:
    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        architectural_memory={"runs": 3, "known_hotspots": []},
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
        ],
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                dependencies=["bloom/review.py"],
                dependents=["bloom/cli.py"],
                skeleton="def run_review_job(...): ...",
                compact_skeleton="function: run_review_job",
                component_score=6,
                component_size=2,
                component_members=["bloom/app.py", "bloom/review.py"],
                risk_flags=["has_dependents", "high_component_score"],
                risk_score=7,
                risk_reasoning=["File has 1 dependents."],
                semantic_changes=[
                    SemanticChange(
                        kind="signature_changed",
                        item_name="run_review_job",
                        detail="provider parameter added",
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
                skeleton="def create_provider(...): ...",
                compact_skeleton="function: create_provider",
                component_score=2,
                component_size=1,
                component_members=["bloom/providers/factory.py"],
                risk_flags=[],
                risk_score=1,
                risk_reasoning=[],
                semantic_changes=[],
                review_focus_score=2,
                review_focus_reasons=[],
                notes=[],
            ),
        ],
        neighbors=[
            NeighborContext(
                path="bloom/review.py",
                relation="dependency",
                compact_skeleton="function: run_review_pipeline",
                component_score=5,
                risk_flags=["has_dependents"],
                risk_score=4,
                risk_reasoning=["File has downstream consumers."],
                notes=["Used for architectural context."],
            )
        ],
        summary="Packet summary",
    )


def test_scholar_system_prompt_contains_expected_guidance() -> None:
    assert "deep technical reasoning" in SCHOLAR_SYSTEM_PROMPT
    assert "Output must be valid JSON." in SCHOLAR_SYSTEM_PROMPT
    assert "Use semantic_changes heavily." in SCHOLAR_SYSTEM_PROMPT
    assert "Use neighbors only for architectural context." in SCHOLAR_SYSTEM_PROMPT
    assert "Do not output final user-facing review findings yet." in SCHOLAR_SYSTEM_PROMPT


def test_scholar_output_schema_has_expected_shape() -> None:
    assert "notes" in SCHOLAR_OUTPUT_SCHEMA
    assert "summary" in SCHOLAR_OUTPUT_SCHEMA

    first_note = SCHOLAR_OUTPUT_SCHEMA["notes"][0]
    assert first_note["file"] == "path/to/file"
    assert "change_origin" in first_note
    assert "observations" in first_note
    assert "potential_risks" in first_note
    assert "suggested_followups" in first_note


def test_build_scholar_prompt_contains_schema_constraints_and_packet_data() -> None:
    packet = make_packet()

    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    assert "Perform deep technical reasoning on the selected high-priority changed file entries." in prompt
    assert "Return ONLY a valid JSON object matching this schema:" in prompt
    assert "Constraints:" in prompt
    assert "Review packet:" in prompt

    assert "Focus only on priority_files." in prompt
    assert "Use both path and change_origin." in prompt
    assert "Use architectural_memory where it provides useful historical context." in prompt
    assert "Keep observations concrete and evidence-driven." in prompt

    assert '"summary": "Packet summary"' in prompt
    assert '"review_mode": "branch"' in prompt


def test_build_scholar_prompt_filters_impacts_to_selected_priority_entries() -> None:
    packet = make_packet()

    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    marker = "Review packet:\n"
    payload = json.loads(prompt.split(marker, 1)[1])

    assert payload["priority_files"] == [
        {"path": "bloom/app.py", "change_origin": "committed"}
    ]
    assert len(payload["impacts"]) == 1
    assert payload["impacts"][0]["path"] == "bloom/app.py"
    assert payload["impacts"][0]["change_origin"] == "committed"


def test_build_scholar_prompt_includes_patch_for_selected_impact() -> None:
    packet = make_packet()

    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    payload = json.loads(prompt.split("Review packet:\n", 1)[1])
    impact = payload["impacts"][0]

    assert impact["patch"] == "@@ -1,1 +1,1 @@\n+ provider=factory"


def test_build_scholar_prompt_includes_semantic_changes_and_context_fields() -> None:
    packet = make_packet()

    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    payload = json.loads(prompt.split("Review packet:\n", 1)[1])
    impact = payload["impacts"][0]

    assert impact["dependencies"] == ["bloom/review.py"]
    assert impact["dependents"] == ["bloom/cli.py"]
    assert impact["skeleton"] == "def run_review_job(...): ..."
    assert impact["compact_skeleton"] == "function: run_review_job"
    assert impact["component_score"] == 6
    assert impact["component_size"] == 2
    assert impact["component_members"] == ["bloom/app.py", "bloom/review.py"]
    assert impact["risk_flags"] == ["has_dependents", "high_component_score"]
    assert impact["risk_score"] == 7
    assert impact["risk_reasoning"] == ["File has 1 dependents."]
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


def test_build_scholar_prompt_includes_neighbors_for_architectural_context() -> None:
    packet = make_packet()

    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    payload = json.loads(prompt.split("Review packet:\n", 1)[1])

    assert len(payload["neighbors"]) == 1
    neighbor = payload["neighbors"][0]

    assert neighbor["path"] == "bloom/review.py"
    assert neighbor["relation"] == "dependency"
    assert neighbor["compact_skeleton"] == "function: run_review_pipeline"
    assert neighbor["component_score"] == 5
    assert neighbor["risk_flags"] == ["has_dependents"]
    assert neighbor["risk_score"] == 4
    assert neighbor["risk_reasoning"] == ["File has downstream consumers."]
    assert neighbor["notes"] == ["Used for architectural context."]


def test_build_scholar_prompt_contains_valid_json_schema_block() -> None:
    packet = make_packet()

    prompt = build_scholar_prompt(packet, [("bloom/app.py", "committed")])

    schema_json = json.dumps(SCHOLAR_OUTPUT_SCHEMA, indent=2)
    assert schema_json in prompt


def test_build_scholar_prompt_handles_unmatched_priority_entries() -> None:
    packet = make_packet()

    prompt = build_scholar_prompt(packet, [("does/not/exist.py", "committed")])

    payload = json.loads(prompt.split("Review packet:\n", 1)[1])

    assert payload["priority_files"] == [
        {"path": "does/not/exist.py", "change_origin": "committed"}
    ]
    assert payload["impacts"] == []
