from __future__ import annotations

from bloom.models import ChangedFile, FileImpact, NeighborContext, SemanticChange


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


def serialize_file_impact(
    impact: FileImpact,
    *,
    patch: str | None = None,
) -> dict:
    return {
        "path": impact.path,
        "change_origin": impact.change_origin,
        "dependencies": impact.dependencies,
        "dependents": impact.dependents,
        "skeleton": impact.skeleton,
        "compact_skeleton": impact.compact_skeleton,
        "analysis_mode": impact.analysis_mode,
        "component_score": impact.component_score,
        "component_size": impact.component_size,
        "component_members": impact.component_members,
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


def serialize_scribe_priority_impact(impact: FileImpact) -> dict:
    return {
        "path": impact.path,
        "change_origin": impact.change_origin,
        "analysis_mode": impact.analysis_mode,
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
