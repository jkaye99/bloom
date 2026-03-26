from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from bloom.models import ChangeKind, FileRole, SemanticChange

from .scoring import is_annotation_only_change, is_probable_test_path


_RUNTIME_ROLE = "runtime_orchestration"
_PROVIDER_ROLE = "provider_behavior"
_PERSISTENCE_ROLE = "persistence"
_SETTINGS_ROLE = "settings_configuration"
_PROMPT_ROLE = "prompt_contract"
_ANALYSIS_ROLE = "analysis_boundary"
_CORE_ROLE = "core_contract"
_TEST_ROLE = "test_support"
_PACKAGE_ROLE = "package_boundary"
_GENERAL_ROLE = "general_source"

_DIRECT_RUNTIME_ROLES = {
    _RUNTIME_ROLE,
    _PROVIDER_ROLE,
    _PERSISTENCE_ROLE,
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


def _dedupe_keep_order(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def derive_file_role(path: str) -> FileRole:
    lowered = path.lower()
    filename = _filename(path)
    parts = _parts(path)

    if is_probable_test_path(path):
        return _TEST_ROLE

    if filename in {"__init__.py", "mod.rs", "index.ts", "index.tsx", "index.js", "index.jsx"}:
        return _PACKAGE_ROLE

    if "/providers/" in lowered or (parts and parts[0] == "providers"):
        return _PROVIDER_ROLE

    if "/prompts/" in lowered or (parts and parts[0] == "prompts"):
        return _PROMPT_ROLE

    if "/analysis/" in lowered or (parts and parts[0] == "analysis"):
        return _ANALYSIS_ROLE

    if filename in {"app.py", "review.py", "cli.py", "main.py", "__main__.py", "manage.py"}:
        return _RUNTIME_ROLE

    if any(token in filename for token in ("runtime", "runner", "workflow", "pipeline", "orchestr")):
        return _RUNTIME_ROLE

    if any(token in filename for token in ("memory", "state", "store", "cache", "persist")):
        return _PERSISTENCE_ROLE

    if any(token in filename for token in ("settings", "config", "options", "defaults", "env", "environment")):
        return _SETTINGS_ROLE

    if filename in {"models.py", "schema.py", "types.py", "contracts.py"}:
        return _CORE_ROLE

    if any(token in parts for token in ("models", "schema", "types", "contracts")):
        return _CORE_ROLE

    return _GENERAL_ROLE


def derive_cluster_members(path: str, members: list[str]) -> list[str]:
    if members:
        return list(members)
    return [path]


def derive_cluster_id(path: str, members: list[str]) -> str:
    cluster_members = derive_cluster_members(path, members)
    anchor = sorted(cluster_members)[0]
    return f"cluster:{anchor}"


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

    if any(change.kind == "item_added" for change in semantic_changes) and file_role in _DIRECT_RUNTIME_ROLES:
        reasons.append("New behavior-bearing code was added to a runtime boundary file.")

    if (
        semantic_changes
        and file_role in _DIRECT_RUNTIME_ROLES
        and not _all_annotation_only(semantic_changes)
    ):
        reasons.append("Changed file sits on a behavior-bearing runtime boundary.")

    if reasons:
        return True, _dedupe_keep_order(reasons)

    if _all_annotation_only(semantic_changes):
        return False, ["Changes appear to be annotation-only signature updates."]

    if file_role in {_CORE_ROLE, _SETTINGS_ROLE, _PROMPT_ROLE} and semantic_changes:
        return False, [
            "Changes appear contract/config/prompt oriented with no explicit runtime-behavior signal."
        ]

    if status == "A" and file_role not in _DIRECT_RUNTIME_ROLES:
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
        or file_role in {_CORE_ROLE, _SETTINGS_ROLE, _PROMPT_ROLE}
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
    changed_test_contexts: dict[str, ChangedTestContext],
) -> list[str]:
    if file_role == _TEST_ROLE:
        return []

    scored: list[tuple[int, str]] = []
    dependency_set = set(dependencies)
    dependent_set = set(dependents)

    for test_path, context in changed_test_contexts.items():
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
    return _dedupe_keep_order(test_path for _, test_path in scored)


def derive_review_facts(
    *,
    path: str,
    status: str,
    semantic_changes: list[SemanticChange],
    dependencies: list[str],
    dependents: list[str],
    cluster_members: list[str],
    changed_test_contexts: dict[str, ChangedTestContext],
) -> ReviewFacts:
    file_role = derive_file_role(path)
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
