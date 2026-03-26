from __future__ import annotations

from bloom.models import FileImpact, FileRole, ReviewPacket, ScoutResult


PriorityEntry = tuple[str, str]
SCOUT_MAX_PRIORITY_FILES = 8
SCHOLAR_MAX_PRIORITY_FILES = 4

_LARGE_REFACTOR_REPRESENTATIVE_ROLES: tuple[FileRole, ...] = (
    "core_contract",
    "runtime_orchestration",
    "provider_behavior",
    "settings_configuration",
    "persistence",
    "analysis_boundary",
    "test_support",
)


def _impact_sort_key(impact: FileImpact) -> tuple[int, int, int, str, str]:
    return (
        -impact.review_focus_score,
        -impact.risk_score,
        0 if impact.is_behavioral else 1,
        impact.path,
        impact.change_origin,
    )


def _sorted_impacts(packet: ReviewPacket) -> list[FileImpact]:
    return sorted(packet.impacts, key=_impact_sort_key)


def _entry_for_impact(impact: FileImpact) -> PriorityEntry:
    return (impact.path, impact.change_origin)


def _append_impact(
    selected: list[PriorityEntry],
    selected_clusters: set[str],
    impact: FileImpact,
) -> bool:
    entry = _entry_for_impact(impact)
    if entry in selected:
        return False

    selected.append(entry)
    if impact.cluster_id:
        selected_clusters.add(impact.cluster_id)
    return True


def _best_role_representative(
    packet: ReviewPacket,
    role: FileRole,
    selected: list[PriorityEntry],
) -> FileImpact | None:
    selected_entries = set(selected)
    candidates = [
        impact
        for impact in _sorted_impacts(packet)
        if impact.file_role == role and _entry_for_impact(impact) not in selected_entries
    ]
    return candidates[0] if candidates else None


def _fill_remaining_with_cluster_diversity(
    packet: ReviewPacket,
    selected: list[PriorityEntry],
    *,
    limit: int,
) -> list[PriorityEntry]:
    selected_entries = set(selected)
    selected_clusters = {
        impact.cluster_id
        for impact in packet.impacts
        if _entry_for_impact(impact) in selected_entries and impact.cluster_id
    }

    for impact in _sorted_impacts(packet):
        if len(selected) >= limit:
            break
        entry = _entry_for_impact(impact)
        if entry in selected_entries:
            continue
        if impact.cluster_id and impact.cluster_id in selected_clusters:
            continue
        if _append_impact(selected, selected_clusters, impact):
            selected_entries.add(entry)

    for impact in _sorted_impacts(packet):
        if len(selected) >= limit:
            break
        entry = _entry_for_impact(impact)
        if entry in selected_entries:
            continue
        if _append_impact(selected, selected_clusters, impact):
            selected_entries.add(entry)

    return selected


def default_priority_entries(packet: ReviewPacket) -> list[PriorityEntry]:
    if packet.large_refactor.enabled:
        return large_refactor_priority_entries(packet)

    return [
        _entry_for_impact(impact)
        for impact in _sorted_impacts(packet)[:SCOUT_MAX_PRIORITY_FILES]
    ]


def large_refactor_priority_entries(packet: ReviewPacket) -> list[PriorityEntry]:
    selected: list[PriorityEntry] = []
    selected_clusters: set[str] = set()

    touched_roles = set(packet.large_refactor.role_buckets_touched)
    representative_roles = [
        role
        for role in _LARGE_REFACTOR_REPRESENTATIVE_ROLES
        if role in touched_roles
    ]

    for role in representative_roles:
        if len(selected) >= SCOUT_MAX_PRIORITY_FILES:
            break
        representative = _best_role_representative(packet, role, selected)
        if representative is not None:
            _append_impact(selected, selected_clusters, representative)

    return _fill_remaining_with_cluster_diversity(
        packet,
        selected,
        limit=SCOUT_MAX_PRIORITY_FILES,
    )


def _ensure_large_refactor_role_coverage(
    packet: ReviewPacket,
    selected: list[PriorityEntry],
) -> list[PriorityEntry]:
    if not packet.large_refactor.enabled:
        return selected[:SCOUT_MAX_PRIORITY_FILES]

    impact_by_entry = {
        _entry_for_impact(impact): impact
        for impact in packet.impacts
    }
    scout_selected_impacts = [
        impact_by_entry[entry]
        for entry in selected
        if entry in impact_by_entry
    ]

    final: list[PriorityEntry] = []
    final_clusters: set[str] = set()
    covered_roles: set[FileRole] = set()

    for role in packet.large_refactor.representative_roles:
        scout_match = next(
            (impact for impact in scout_selected_impacts if impact.file_role == role),
            None,
        )
        representative = scout_match or _best_role_representative(packet, role, final)
        if representative is None:
            continue
        if _append_impact(final, final_clusters, representative):
            covered_roles.add(role)

    for impact in scout_selected_impacts:
        if len(final) >= SCOUT_MAX_PRIORITY_FILES:
            break
        _append_impact(final, final_clusters, impact)

    return _fill_remaining_with_cluster_diversity(
        packet,
        final,
        limit=SCOUT_MAX_PRIORITY_FILES,
    )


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
        if packet.large_refactor.enabled:
            return _ensure_large_refactor_role_coverage(packet, selected)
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
