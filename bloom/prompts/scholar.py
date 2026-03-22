from __future__ import annotations

from bloom.models import ReviewPacket
from bloom.priorities import ordered_priority_impacts

from .scholar_spec import SCHOLAR_OUTPUT_SCHEMA, SCHOLAR_SYSTEM_PROMPT, scholar_rules
from .serializers import (
    build_changed_file_lookup,
    serialize_file_impact,
    serialize_neighbor,
    serialize_priority_files,
)
from .shared import to_json


def build_scholar_prompt(
    packet: ReviewPacket,
    priority_entries: list[tuple[str, str]],
) -> str:
    changed_file_lookup = build_changed_file_lookup(packet.changed_files)
    selected_impacts = ordered_priority_impacts(packet, priority_entries)

    payload = {
        "summary": packet.summary,
        "review_mode": packet.review_mode,
        "architectural_memory": packet.architectural_memory,
        "priority_files": serialize_priority_files(priority_entries),
        "impacts": [
            serialize_file_impact(
                impact,
                patch=changed_file_lookup.get((impact.path, impact.change_origin)).patch
                if changed_file_lookup.get((impact.path, impact.change_origin)) is not None
                else None,
            )
            for impact in selected_impacts
        ],
        "neighbors": [
            serialize_neighbor(neighbor)
            for neighbor in packet.neighbors
        ],
    }

    return (
        "Perform deep technical reasoning on the selected high-priority changed file entries.\n\n"
        "Return ONLY a valid JSON object matching this schema:\n"
        f"{to_json(SCHOLAR_OUTPUT_SCHEMA)}\n\n"
        "Constraints:\n"
        f"{scholar_rules()}\n\n"
        "Review packet:\n"
        f"{to_json(payload)}"
    )


__all__ = [
    "SCHOLAR_SYSTEM_PROMPT",
    "SCHOLAR_OUTPUT_SCHEMA",
    "build_scholar_prompt",
]
