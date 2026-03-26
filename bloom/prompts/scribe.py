from __future__ import annotations

from bloom.models import ReviewPacket, ScholarResult, ScoutResult
from bloom.priorities import ordered_priority_impacts

from .scribe_spec import SCRIBE_OUTPUT_SCHEMA, SCRIBE_SYSTEM_PROMPT, scribe_rules
from .serializers import (
    serialize_changed_file_overview,
    serialize_priority_files,
    serialize_scribe_priority_impact,
)
from .shared import to_json


def build_scribe_prompt(
    packet: ReviewPacket,
    priority_entries: list[tuple[str, str]],
    scout_result: ScoutResult,
    scholar_result: ScholarResult,
) -> str:
    selected_impacts = ordered_priority_impacts(packet, priority_entries)

    changed_file_overview = [
        serialize_changed_file_overview(changed_file)
        for changed_file in packet.changed_files
    ]
    priority_impacts = [
        serialize_scribe_priority_impact(
            impact,
            profile=packet.packet_profile,
        )
        for impact in selected_impacts
    ]

    payload = {
        "summary": packet.summary,
        "review_mode": packet.review_mode,
        "packet_profile": packet.packet_profile,
        "architectural_memory": packet.architectural_memory.model_dump(),
        "changed_file_overview": changed_file_overview,
        "priority_files": serialize_priority_files(priority_entries),
        "priority_impacts": priority_impacts,
        "scout": scout_result.model_dump(),
        "scholar": scholar_result.model_dump(),
    }

    return (
        "Write the final first-pass review.\n\n"
        "Return ONLY a valid JSON object matching this schema:\n"
        f"{to_json(SCRIBE_OUTPUT_SCHEMA)}\n\n"
        "Constraints:\n"
        f"{scribe_rules()}\n\n"
        "Review materials:\n"
        f"{to_json(payload)}"
    )


__all__ = [
    "SCRIBE_SYSTEM_PROMPT",
    "SCRIBE_OUTPUT_SCHEMA",
    "build_scribe_prompt",
]
