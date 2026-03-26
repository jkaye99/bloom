from __future__ import annotations

from bloom.models import ChangedFile, FileImpact, NeighborContext, PacketProfile, SemanticChange


def serialize_semantic_change(change: SemanticChange) -> dict:
    return {
        "kind": change.kind,
        "item_kind": change.item_kind,
        "item_name": change.item_name,
        "detail": change.detail,
        "old_value": change.old_value,
        "new_value": change.new_value,
    }


def serialize_priority_files(
    priority_entries: list[tuple[str, str]],
) -> list[dict]:
    return [
        {"path": path, "change_origin": change_origin}
        for path, change_origin in priority_entries
    ]


def build_changed_file_lookup(
    changed_files: list[ChangedFile],
) -> dict[tuple[str, str], ChangedFile]:
    return {
        (cf.path, cf.change_origin): cf
        for cf in changed_files
    }


def _limited_behavior_reasons(
    impact: FileImpact,
    profile: PacketProfile,
) -> list[str]:
    if profile == "lean":
        return impact.behavior_reasons[:1]
    return impact.behavior_reasons


def _limited_related_changed_tests(
    impact: FileImpact,
    profile: PacketProfile,
) -> list[str]:
    if profile == "lean":
        return impact.related_changed_tests[:2]
    return impact.related_changed_tests


def _relationship_payload(
    impact: FileImpact,
    profile: PacketProfile,
) -> dict:
    if profile == "lean":
        return {
            "dependencies_count": len(impact.dependencies),
            "dependents_count": len(impact.dependents),
        }

    return {
        "dependencies": impact.dependencies,
        "dependents": impact.dependents,
    }


def _cluster_payload(
    impact: FileImpact,
    profile: PacketProfile,
) -> dict:
    payload = {"cluster_id": impact.cluster_id}

    if profile != "lean":
        payload["component_members"] = impact.component_members or impact.cluster_members

    if profile == "deep":
        payload["cluster_members"] = impact.cluster_members

    return payload


def serialize_file_impact(
    impact: FileImpact,
    *,
    patch: str | None = None,
    profile: PacketProfile = "standard",
) -> dict:
    payload = {
        "path": impact.path,
        "change_origin": impact.change_origin,
        "skeleton": impact.skeleton,
        "compact_skeleton": impact.compact_skeleton,
        "analysis_mode": impact.analysis_mode,
        "file_role": impact.file_role,
        "change_kind": impact.change_kind,
        "is_behavioral": impact.is_behavioral,
        "behavior_reasons": _limited_behavior_reasons(impact, profile),
        "related_changed_tests": _limited_related_changed_tests(impact, profile),
        "component_score": impact.component_score,
        "component_size": impact.component_size,
        "risk_flags": impact.risk_flags,
        "risk_score": impact.risk_score,
        "risk_reasoning": impact.risk_reasoning,
        "semantic_changes": [
            serialize_semantic_change(change)
            for change in impact.semantic_changes
        ],
        "review_focus_score": impact.review_focus_score,
        "review_focus_reasons": impact.review_focus_reasons,
        "notes": impact.notes,
        "patch": patch,
    }
    payload.update(_relationship_payload(impact, profile))
    payload.update(_cluster_payload(impact, profile))
    return payload


def serialize_scribe_priority_impact(
    impact: FileImpact,
    *,
    profile: PacketProfile = "standard",
) -> dict:
    payload = {
        "path": impact.path,
        "change_origin": impact.change_origin,
        "analysis_mode": impact.analysis_mode,
        "file_role": impact.file_role,
        "change_kind": impact.change_kind,
        "is_behavioral": impact.is_behavioral,
        "behavior_reasons": _limited_behavior_reasons(impact, profile),
        "related_changed_tests": _limited_related_changed_tests(impact, profile),
        "risk_score": impact.risk_score,
        "risk_reasoning": impact.risk_reasoning,
        "review_focus_score": impact.review_focus_score,
        "review_focus_reasons": impact.review_focus_reasons,
        "semantic_changes": [
            serialize_semantic_change(change)
            for change in impact.semantic_changes
        ],
        "notes": impact.notes,
    }
    payload.update(_cluster_payload(impact, profile))
    payload.update(_relationship_payload(impact, profile))
    return payload


def serialize_changed_file_overview(changed_file: ChangedFile) -> dict:
    return {
        "path": changed_file.path,
        "change_origin": changed_file.change_origin,
        "status": changed_file.status,
        "old_path": changed_file.old_path,
    }


def serialize_neighbor(neighbor: NeighborContext) -> dict:
    return {
        "path": neighbor.path,
        "relation": neighbor.relation,
        "compact_skeleton": neighbor.compact_skeleton,
        "analysis_mode": neighbor.analysis_mode,
        "component_score": neighbor.component_score,
        "risk_flags": neighbor.risk_flags,
        "risk_score": neighbor.risk_score,
        "risk_reasoning": neighbor.risk_reasoning,
        "notes": neighbor.notes,
    }
