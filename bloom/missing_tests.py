from __future__ import annotations

from dataclasses import dataclass

from .models import FileImpact, MissingTest, ReviewPacket, SemanticChange
from .roles import (
    ANALYSIS_ENGINE,
    APPLICATION_ENTRYPOINT,
    CONFIGURATION,
    DATA_CONTRACT,
    DOMAIN_LOGIC,
    GENERAL_SOURCE,
    INTEGRATION_ADAPTER,
    INTERFACE_LAYER,
    PACKAGE_BOUNDARY,
    PROMPT_CONTRACT,
    PERSISTENCE,
    TEST_SUPPORT,
    TOOLING_AUTOMATION,
    WORKFLOW_ORCHESTRATION,
)
from .utils import group_impacts_by_entry, impact_sort_key, make_entry_key, missing_test_entry_key

MAX_MISSING_TESTS = 5
_TEST_WORTHY_CHANGE_KINDS = {
    "behavior_update",
    "compatibility_removal",
    "file_addition",
    "file_deletion",
}
_TEST_WORTHY_FILE_ROLES = {
    APPLICATION_ENTRYPOINT,
    WORKFLOW_ORCHESTRATION,
    INTERFACE_LAYER,
    DOMAIN_LOGIC,
    INTEGRATION_ADAPTER,
    PERSISTENCE,
    CONFIGURATION,
    ANALYSIS_ENGINE,
    TOOLING_AUTOMATION,
    GENERAL_SOURCE,
    PACKAGE_BOUNDARY,
}


@dataclass(frozen=True, slots=True)
class MissingTestCandidate:
    path: str
    change_origin: str
    impact: FileImpact
    reason: str


def _role_text(role: str) -> str:
    return role.replace("_", "/")


def _change_kind_text(change_kind: str) -> str:
    return change_kind.replace("_", " ")


def _has_related_changed_tests(impacts: list[FileImpact]) -> bool:
    return any(impact.related_changed_tests for impact in impacts)


def _split_top_level_csv(value: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for char in value:
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth = max(0, depth - 1)
        if char == "," and depth == 0:
            part = "".join(current).strip()
            if part:
                parts.append(part)
            current = []
            continue
        current.append(char)
    tail = "".join(current).strip()
    if tail:
        parts.append(tail)
    return parts


def _parameter_block(signature: str) -> str | None:
    start = signature.find("(")
    end = signature.rfind(")")
    if start == -1 or end == -1 or end <= start:
        return None
    return signature[start + 1 : end]


def _parameter_name(param: str) -> str:
    candidate = param.strip()
    if not candidate:
        return ""
    if candidate in {"/", "*"}:
        return candidate
    candidate = candidate.lstrip("*")
    for separator in (":", "="):
        if separator in candidate:
            candidate = candidate.split(separator, 1)[0]
            break
    return candidate.strip()


def _parse_signature_params(signature: str | None) -> list[tuple[str, str, bool]]:
    if not signature:
        return []
    block = _parameter_block(signature)
    if block is None:
        return []
    params: list[tuple[str, str, bool]] = []
    for part in _split_top_level_csv(block):
        name = _parameter_name(part)
        if not name:
            continue
        params.append((name, part.strip(), "=" in part))
    return params


def _is_optional_parameter_expansion(change: SemanticChange) -> bool:
    if change.kind != "signature_changed":
        return False

    old_params = _parse_signature_params(
        change.old_value if isinstance(change.old_value, str) else None
    )
    new_params = _parse_signature_params(
        change.new_value if isinstance(change.new_value, str) else None
    )
    if not old_params or not new_params:
        return False

    old_map = {name: raw for name, raw, _ in old_params if name not in {"/", "*"}}
    new_map = {name: raw for name, raw, _ in new_params if name not in {"/", "*"}}

    if any(name not in new_map for name in old_map):
        return False

    for name, raw in old_map.items():
        if new_map[name] != raw:
            return False

    added = [
        (name, has_default)
        for name, _raw, has_default in new_params
        if name not in old_map and name not in {"/", "*"}
    ]
    if not added:
        return False

    return all(has_default for _name, has_default in added)


def _is_optional_runtime_plumbing_change(impact: FileImpact) -> bool:
    if impact.file_role not in {APPLICATION_ENTRYPOINT, WORKFLOW_ORCHESTRATION}:
        return False
    if not impact.semantic_changes:
        return False
    if any(
        change.kind not in {"signature_changed"}
        for change in impact.semantic_changes
    ):
        return False
    return all(_is_optional_parameter_expansion(change) for change in impact.semantic_changes)


def _impact_deserves_test_evidence(impact: FileImpact) -> bool:
    if impact.file_role == TEST_SUPPORT:
        return False
    if not impact.is_behavioral:
        return False
    if impact.change_kind not in _TEST_WORTHY_CHANGE_KINDS:
        return False
    if impact.file_role == DATA_CONTRACT and impact.change_kind == "compatibility_removal":
        return False
    if impact.file_role in {PROMPT_CONTRACT, TEST_SUPPORT}:
        return False
    if impact.file_role not in _TEST_WORTHY_FILE_ROLES and impact.file_role != DATA_CONTRACT:
        return False
    if _is_optional_runtime_plumbing_change(impact):
        return False
    return True


def _build_reason(impact: FileImpact) -> str:
    role_text = _role_text(impact.file_role)
    change_kind_text = _change_kind_text(impact.change_kind)
    reason = (
        f"Behavior-bearing {role_text} change ({change_kind_text}) has no related changed tests linked in this review packet."
    )
    if impact.behavior_reasons:
        reason += f" Evidence: {impact.behavior_reasons[0]}"
    return reason


def _candidate_for_entry(path: str, change_origin: str, impacts: list[FileImpact]) -> MissingTestCandidate | None:
    if _has_related_changed_tests(impacts):
        return None

    qualifying = [impact for impact in impacts if _impact_deserves_test_evidence(impact)]
    if not qualifying:
        return None

    strongest = sorted(qualifying, key=impact_sort_key)[0]
    return MissingTestCandidate(
        path=path,
        change_origin=change_origin,
        impact=strongest,
        reason=_build_reason(strongest),
    )


def synthesize_missing_tests(
    packet: ReviewPacket,
    proposed_missing_tests: list[MissingTest],
) -> list[MissingTest]:
    candidates_by_entry = {
        entry_key: candidate
        for entry_key, impacts in group_impacts_by_entry(packet.impacts).items()
        if (candidate := _candidate_for_entry(entry_key[0], entry_key[1], impacts)) is not None
    }

    ordered_candidates = sorted(
        candidates_by_entry.values(),
        key=lambda candidate: impact_sort_key(candidate.impact),
    )

    selected: list[MissingTest] = []
    seen_entries: set[tuple[str, str]] = set()

    for proposed in proposed_missing_tests:
        entry_key = missing_test_entry_key(proposed)
        candidate = candidates_by_entry.get(entry_key)
        if candidate is None or entry_key in seen_entries:
            continue
        selected.append(MissingTest(file=proposed.file, change_origin=proposed.change_origin, reason=candidate.reason))
        seen_entries.add(entry_key)
        if len(selected) >= MAX_MISSING_TESTS:
            return selected

    for candidate in ordered_candidates:
        entry_key = make_entry_key(candidate.path, candidate.change_origin)
        if entry_key in seen_entries:
            continue
        selected.append(MissingTest(file=candidate.path, change_origin=candidate.change_origin, reason=candidate.reason))
        seen_entries.add(entry_key)
        if len(selected) >= MAX_MISSING_TESTS:
            break

    return selected
