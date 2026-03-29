from __future__ import annotations

from collections.abc import Hashable, Iterable
from typing import TypeAlias, TypeVar

from .models import ChangeOrigin, FileImpact, FileRole, MissingTest, ReviewFinding
from .roles import (
    ANALYSIS_ENGINE,
    APPLICATION_ENTRYPOINT,
    CONFIGURATION,
    DATA_CONTRACT,
    DOMAIN_LOGIC,
    INTEGRATION_ADAPTER,
    INTERFACE_LAYER,
    PERSISTENCE,
    TEST_SUPPORT,
    TOOLING_AUTOMATION,
    WORKFLOW_ORCHESTRATION,
)


T = TypeVar("T", bound=Hashable)
ImpactEntryKey: TypeAlias = tuple[str, ChangeOrigin]

LARGE_REFACTOR_REPRESENTATIVE_ROLES: tuple[FileRole, ...] = (
    DATA_CONTRACT,
    APPLICATION_ENTRYPOINT,
    WORKFLOW_ORCHESTRATION,
    INTERFACE_LAYER,
    DOMAIN_LOGIC,
    INTEGRATION_ADAPTER,
    CONFIGURATION,
    PERSISTENCE,
    ANALYSIS_ENGINE,
    TOOLING_AUTOMATION,
    TEST_SUPPORT,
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


def make_entry_key(path: str, change_origin: ChangeOrigin) -> ImpactEntryKey:
    return (path, change_origin)


def impact_entry_key(impact: FileImpact) -> ImpactEntryKey:
    return make_entry_key(impact.path, impact.change_origin)


def finding_entry_key(finding: ReviewFinding) -> ImpactEntryKey:
    return make_entry_key(finding.file, finding.change_origin)


def missing_test_entry_key(item: MissingTest) -> ImpactEntryKey:
    return make_entry_key(item.file, item.change_origin)


def group_impacts_by_entry(
    impacts: Iterable[FileImpact],
) -> dict[ImpactEntryKey, list[FileImpact]]:
    grouped: dict[ImpactEntryKey, list[FileImpact]] = {}
    for impact in impacts:
        grouped.setdefault(impact_entry_key(impact), []).append(impact)
    return grouped
