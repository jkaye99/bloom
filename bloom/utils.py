from __future__ import annotations

from collections.abc import Hashable, Iterable
from typing import TypeVar

from .models import FileImpact, FileRole


T = TypeVar("T", bound=Hashable)

LARGE_REFACTOR_REPRESENTATIVE_ROLES: tuple[FileRole, ...] = (
    "core_contract",
    "runtime_orchestration",
    "provider_behavior",
    "settings_configuration",
    "persistence",
    "analysis_boundary",
    "test_support",
)


def dedupe_keep_order(values: Iterable[T]) -> list[T]:
    seen: set[T] = set()
    result: list[T] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def impact_sort_key(impact: FileImpact) -> tuple[int, int, int, str, str]:
    return (
        -impact.review_focus_score,
        -impact.risk_score,
        0 if impact.is_behavioral else 1,
        impact.path,
        impact.change_origin,
    )


def group_impacts_by_path(impacts: Iterable[FileImpact]) -> dict[str, list[FileImpact]]:
    grouped: dict[str, list[FileImpact]] = {}
    for impact in impacts:
        grouped.setdefault(impact.path, []).append(impact)
    return grouped
