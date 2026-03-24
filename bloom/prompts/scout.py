from __future__ import annotations

from bloom.models import ChangedFile, FileImpact, ReviewPacket

from .scout_spec import SCOUT_OUTPUT_SCHEMA, SCOUT_SYSTEM_PROMPT, scout_rules
from .serializers import (
    build_changed_file_lookup,
    serialize_changed_file_overview,
    serialize_semantic_change,
)
from .shared import to_json


def is_probable_test_path(path: str) -> bool:
    lowered = path.lower()
    parts = lowered.split("/")
    filename = parts[-1] if parts else lowered

    return (
        lowered.startswith("tests/")
        or "/tests/" in lowered
        or filename.startswith("test_")
        or filename.endswith("_test.py")
        or filename == "conftest.py"
        or "test" in parts
        or "tests" in parts
    )


def serialize_scout_impact(
    impact: FileImpact,
    *,
    changed_file: ChangedFile | None = None,
) -> dict:
    return {
        "path": impact.path,
        "change_origin": impact.change_origin,
        "status": changed_file.status if changed_file is not None else None,
        "old_path": changed_file.old_path if changed_file is not None else None,
        "is_test_file": is_probable_test_path(impact.path),
        "analysis_mode": impact.analysis_mode,
        "risk_score": impact.risk_score,
        "risk_reasoning": impact.risk_reasoning,
        "review_focus_score": impact.review_focus_score,
        "review_focus_reasons": impact.review_focus_reasons,
        "risk_flags": impact.risk_flags,
        "semantic_change_kinds": [change.kind for change in impact.semantic_changes],
        "semantic_changes": [
            serialize_semantic_change(change)
            for change in impact.semantic_changes
        ],
        "component_score": impact.component_score,
        "component_size": impact.component_size,
        "dependencies": impact.dependencies,
        "dependents": impact.dependents,
        "notes": impact.notes,
    }


def build_scout_prompt(packet: ReviewPacket) -> str:
    changed_file_lookup = build_changed_file_lookup(packet.changed_files)

    payload = {
        "repo_root": packet.repo_root,
        "base_ref": packet.base_ref,
        "merge_base": packet.merge_base,
        "review_mode": packet.review_mode,
        "architectural_memory": packet.architectural_memory,
        "summary": packet.summary,
        "changed_files": [
            serialize_changed_file_overview(changed_file)
            for changed_file in packet.changed_files
        ],
        "impacts": [
            serialize_scout_impact(
                impact,
                changed_file=changed_file_lookup.get((impact.path, impact.change_origin)),
            )
            for impact in packet.impacts
        ],
    }

    return (
        "Select the changed file entries that deserve the deepest review attention.\n\n"
        "Return ONLY a valid JSON object matching this schema:\n"
        f"{to_json(SCOUT_OUTPUT_SCHEMA)}\n\n"
        "Constraints:\n"
        f"{scout_rules()}\n\n"
        "Review packet:\n"
        f"{to_json(payload)}"
    )


__all__ = [
    "SCOUT_SYSTEM_PROMPT",
    "SCOUT_OUTPUT_SCHEMA",
    "build_scout_prompt",
]
