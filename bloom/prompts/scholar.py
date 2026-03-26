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

    impacts_payload = []
    for impact in selected_impacts:
        changed_file = changed_file_lookup.get((impact.path, impact.change_origin))
        impacts_payload.append(
            serialize_file_impact(
                impact,
                patch=changed_file.patch if changed_file is not None else None,
                profile=packet.packet_profile,
            )
        )

    payload = {
        "summary": packet.summary,
        "review_mode": packet.review_mode,
        "packet_profile": packet.packet_profile,
        "architectural_memory": packet.architectural_memory.model_dump(),
        "priority_files": serialize_priority_files(priority_entries),
        "impacts": impacts_payload,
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
