from __future__ import annotations

from dataclasses import dataclass

from bloom.models import ChangeKind, FileRole, SemanticChange
from bloom.policy import ReviewPolicy, classify_path
from bloom.roles import (
    ANALYSIS_ENGINE,
    APPLICATION_ENTRYPOINT,
    CONFIGURATION,
    DATA_CONTRACT,
    DOMAIN_LOGIC,
    INTEGRATION_ADAPTER,
    INTERFACE_LAYER,
    PACKAGE_BOUNDARY,
    PERSISTENCE,
    PROMPT_CONTRACT,
    TEST_SUPPORT,
    TOOLING_AUTOMATION,
    UI_PRESENTATION,
    WORKFLOW_ORCHESTRATION,
)
from bloom.utils import ImpactEntryKey, dedupe_keep_order

from .scoring import is_annotation_only_change


_ENTRYPOINT_ROLE = APPLICATION_ENTRYPOINT
_WORKFLOW_ROLE = WORKFLOW_ORCHESTRATION
_INTERFACE_ROLE = INTERFACE_LAYER
_DOMAIN_ROLE = DOMAIN_LOGIC
_INTEGRATION_ROLE = INTEGRATION_ADAPTER
_PERSISTENCE_ROLE = PERSISTENCE
_CONFIG_ROLE = CONFIGURATION
_PROMPT_ROLE = PROMPT_CONTRACT
_ANALYSIS_ROLE = ANALYSIS_ENGINE
_CONTRACT_ROLE = DATA_CONTRACT
_TOOLING_ROLE = TOOLING_AUTOMATION
_UI_ROLE = UI_PRESENTATION
_PACKAGE_ROLE = PACKAGE_BOUNDARY
_TEST_ROLE = TEST_SUPPORT

_DIRECT_BEHAVIOR_ROLES = {
    _ENTRYPOINT_ROLE,
    _WORKFLOW_ROLE,
    _INTERFACE_ROLE,
    _INTEGRATION_ROLE,
    _PERSISTENCE_ROLE,
    _ANALYSIS_ROLE,
}

_DECORATOR_CHANGE_KINDS = {
    "decorator_added",
    "decorator_removed",
    "decorator_changed",
}


@dataclass(frozen=True, slots=True)
class ChangedTestContext:
    path: str
    dependencies: tuple[str, ...]
    dependents: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReviewFacts:
    file_role: FileRole
    change_kind: ChangeKind
    is_behavioral: bool
    behavior_reasons: list[str]
    related_changed_tests: list[str]
    cluster_id: str
    cluster_members: list[str]


def _filename(path: str) -> str:
    return path.rsplit("/", 1)[-1].lower()


def _parts(path: str) -> list[str]:
    return [part for part in path.lower().split("/") if part]


def derive_file_role(path: str, policy: ReviewPolicy | None) -> FileRole:
    if policy is None:
        raise ValueError("derive_file_role() requires an explicit ReviewPolicy.")
    return classify_path(path, policy)


def derive_cluster_members(path: str, members: list[str]) -> list[str]:
    if members:
        return list(members)
    return [path]


def derive_cluster_id(path: str, members: list[str]) -> str:
    cluster_members = derive_cluster_members(path, members)
    anchor = sorted(cluster_members)[0]
    return f"cluster:{anchor}"


def _behavior_boundary_reason(file_role: FileRole) -> str:
    if file_role in {_ENTRYPOINT_ROLE, _WORKFLOW_ROLE}:
        return "Changed file sits on a behavior-bearing runtime boundary."
    if file_role == _INTERFACE_ROLE:
        return "Changed file sits on an interface or request-handling boundary."
    if file_role == _DOMAIN_ROLE:
        return "Changed file contains core domain logic."
    if file_role == _INTEGRATION_ROLE:
        return "Changed file sits on an external integration boundary."
    if file_role == _PERSISTENCE_ROLE:
        return "Changed file handles persistence or state transitions."
    if file_role == _ANALYSIS_ROLE:
        return "Changed file contains core analysis or evaluation logic."
    if file_role == _TOOLING_ROLE:
        return "Changed file drives automation or migration behavior."
    return "No explicit behavior-bearing rule matched."


def _rename_only(semantic_changes: list[SemanticChange]) -> bool:
    return bool(semantic_changes) and all(
        change.kind == "path_changed" for change in semantic_changes
    )


def _all_annotation_only(semantic_changes: list[SemanticChange]) -> bool:
    return bool(semantic_changes) and all(
        change.kind == "signature_changed" and is_annotation_only_change(change)
        for change in semantic_changes
    )


def derive_behavioral_facts(
    *,
    path: str,
    status: str,
    file_role: FileRole,
    semantic_changes: list[SemanticChange],
) -> tuple[bool, list[str]]:
    reasons: list[str] = []

    if file_role == _TEST_ROLE:
        return False, ["Changed file is a test/support file."]

    if _rename_only(semantic_changes):
        return False, ["Change appears to be a path/rename update only."]

    if status == "D" or any(change.kind == "file_deleted" for change in semantic_changes):
        reasons.append("File deletion can change runtime behavior and call sites.")

    if any(change.kind == "item_removed" for change in semantic_changes):
        reasons.append("Structural item removal can break callers or alter behavior.")

    if any(change.kind in _DECORATOR_CHANGE_KINDS for change in semantic_changes):
        reasons.append("Decorator changes can alter runtime behavior.")

    if any(
        change.kind == "signature_changed" and not is_annotation_only_change(change)
        for change in semantic_changes
    ):
        reasons.append("Non-annotation signature changes can alter callers or runtime behavior.")

    if any(change.kind == "item_added" for change in semantic_changes) and file_role in _DIRECT_BEHAVIOR_ROLES:
        reasons.append("New behavior-bearing code was added to a core execution, integration, or domain file.")

    if (
        semantic_changes
        and file_role in _DIRECT_BEHAVIOR_ROLES
        and not _all_annotation_only(semantic_changes)
    ):
        reasons.append(_behavior_boundary_reason(file_role))

    if reasons:
        return True, dedupe_keep_order(reasons)

    if _all_annotation_only(semantic_changes):
        return False, ["Changes appear to be annotation-only signature updates."]

    if file_role in {_CONTRACT_ROLE, _CONFIG_ROLE, _PROMPT_ROLE, _UI_ROLE, _PACKAGE_ROLE} and semantic_changes:
        return False, [
            "Changes appear contract/config/presentation oriented with no explicit runtime-behavior signal."
        ]

    if status == "A" and file_role not in _DIRECT_BEHAVIOR_ROLES:
        return False, ["File addition has no explicit behavior-bearing signal yet."]

    return False, ["No explicit behavior-bearing rule matched."]


def derive_change_kind(
    *,
    status: str,
    file_role: FileRole,
    semantic_changes: list[SemanticChange],
    is_behavioral: bool,
) -> ChangeKind:
    if status == "D" or any(change.kind == "file_deleted" for change in semantic_changes):
        return "file_deletion"

    if file_role == _TEST_ROLE:
        return "test_update"

    if _rename_only(semantic_changes):
        return "rename_only"

    if any(change.kind == "item_removed" for change in semantic_changes):
        return "compatibility_removal"

    if not is_behavioral and (
        _all_annotation_only(semantic_changes)
        or file_role in {_CONTRACT_ROLE, _CONFIG_ROLE, _PROMPT_ROLE}
    ):
        return "schema_only"

    if status == "A":
        return "file_addition"

    if is_behavioral:
        return "behavior_update"

    if semantic_changes:
        return "structural_update"

    return "unknown"


def _normalized_source_stem(path: str) -> str:
    filename = _filename(path)
    stem = filename.split(".")[0]
    return stem.lower()


def _normalized_test_target(path: str) -> str:
    filename = _filename(path)
    for suffix in (
        ".spec.ts",
        ".spec.tsx",
        ".spec.js",
        ".spec.jsx",
        ".test.ts",
        ".test.tsx",
        ".test.js",
        ".test.jsx",
        "_test.py",
        ".py",
    ):
        if filename.endswith(suffix):
            filename = filename[: -len(suffix)]
            break

    if filename.startswith("test_"):
        filename = filename[len("test_") :]
    if filename.endswith("_test"):
        filename = filename[: -len("_test")]

    return filename.lower()


def _path_score(source_path: str, test_path: str) -> int:
    source_parts = _parts(source_path)
    test_parts = _parts(test_path)
    score = 0

    if source_parts and test_parts and source_parts[0] == test_parts[0]:
        score += 1

    if len(source_parts) >= 2 and len(test_parts) >= 2 and source_parts[-2] == test_parts[-2]:
        score += 1

    source_stem = _normalized_source_stem(source_path)
    test_target = _normalized_test_target(test_path)
    if source_stem and source_stem == test_target:
        score += 4
    elif source_stem and source_stem in test_target:
        score += 2
    elif test_target and test_target in source_stem:
        score += 2

    return score


def derive_related_changed_tests(
    *,
    path: str,
    file_role: FileRole,
    dependencies: list[str],
    dependents: list[str],
    changed_test_contexts: dict[ImpactEntryKey, ChangedTestContext],
) -> list[str]:
    if file_role == _TEST_ROLE:
        return []

    scored: list[tuple[int, str]] = []
    dependency_set = set(dependencies)
    dependent_set = set(dependents)

    for test_entry, context in changed_test_contexts.items():
        if isinstance(test_entry, tuple):
            test_path, _test_origin = test_entry
        else:
            test_path = test_entry

        if test_path == path:
            continue

        score = _path_score(path, test_path)
        if path in context.dependencies:
            score += 6
        if path in context.dependents:
            score += 4
        if test_path in dependency_set or test_path in dependent_set:
            score += 2

        if score > 0:
            scored.append((score, test_path))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return dedupe_keep_order(test_path for _, test_path in scored)


def derive_review_facts(
    *,
    path: str,
    status: str,
    semantic_changes: list[SemanticChange],
    dependencies: list[str],
    dependents: list[str],
    cluster_members: list[str],
    changed_test_contexts: dict[ImpactEntryKey, ChangedTestContext],
    policy: ReviewPolicy | None,
) -> ReviewFacts:
    if policy is None:
        raise ValueError("derive_review_facts() requires an explicit ReviewPolicy.")
    file_role = derive_file_role(path, policy)
    normalized_cluster_members = derive_cluster_members(path, cluster_members)
    cluster_id = derive_cluster_id(path, normalized_cluster_members)
    is_behavioral, behavior_reasons = derive_behavioral_facts(
        path=path,
        status=status,
        file_role=file_role,
        semantic_changes=semantic_changes,
    )
    change_kind = derive_change_kind(
        status=status,
        file_role=file_role,
        semantic_changes=semantic_changes,
        is_behavioral=is_behavioral,
    )
    related_changed_tests = derive_related_changed_tests(
        path=path,
        file_role=file_role,
        dependencies=dependencies,
        dependents=dependents,
        changed_test_contexts=changed_test_contexts,
    )

    return ReviewFacts(
        file_role=file_role,
        change_kind=change_kind,
        is_behavioral=is_behavioral,
        behavior_reasons=behavior_reasons,
        related_changed_tests=related_changed_tests,
        cluster_id=cluster_id,
        cluster_members=normalized_cluster_members,
    )
