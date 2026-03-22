from __future__ import annotations

from bloom.models import FileImpact, ReviewPacket, ScoutResult


PriorityEntry = tuple[str, str]
SCOUT_MAX_PRIORITY_FILES = 8
SCHOLAR_MAX_PRIORITY_FILES = 4


def default_priority_entries(packet: ReviewPacket) -> list[PriorityEntry]:
    impacts_sorted = sorted(
        packet.impacts,
        key=lambda x: (-x.review_focus_score, -x.risk_score, x.path, x.change_origin),
    )

    return [
        (impact.path, impact.change_origin)
        for impact in impacts_sorted[:SCOUT_MAX_PRIORITY_FILES]
    ]


def ordered_priority_entries(
    packet: ReviewPacket,
    scout: ScoutResult,
) -> list[PriorityEntry]:
    allowed = {(impact.path, impact.change_origin) for impact in packet.impacts}
    selected: list[PriorityEntry] = []

    for item in scout.priority_files:
        key = (item.path, item.change_origin)
        if item.path and item.change_origin and key in allowed and key not in selected:
            selected.append(key)

    if selected:
        return selected[:SCOUT_MAX_PRIORITY_FILES]

    return default_priority_entries(packet)


def scholar_priority_entries(
    priority_entries: list[PriorityEntry],
) -> list[PriorityEntry]:
    return priority_entries[:SCHOLAR_MAX_PRIORITY_FILES]

def ordered_priority_impacts(
    packet: ReviewPacket,
    priority_entries: list[PriorityEntry],
) -> list[FileImpact]:
    impact_by_entry = {
        (impact.path, impact.change_origin): impact
        for impact in packet.impacts
    }
    return [
        impact_by_entry[entry]
        for entry in priority_entries
        if entry in impact_by_entry
    ]
