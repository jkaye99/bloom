from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .models import (
    FileImpact,
    FileRole,
    ReviewDebugArtifact,
    ReviewFinding,
    ReviewPacket,
    ReviewResult,
)
from .roles import (
    ANALYSIS_BOUNDARY,
    CORE_CONTRACT,
    GENERAL_SOURCE,
    PACKAGE_BOUNDARY,
    PERSISTENCE,
    PROMPT_CONTRACT,
    PROVIDER_BEHAVIOR,
    RUNTIME_ORCHESTRATION,
    SETTINGS_CONFIGURATION,
)
from .utils import dedupe_keep_order, finding_entry_key, group_impacts_by_entry, missing_test_entry_key
from .schema import StrictBloomModel


_GENERIC_CAUTION_TERMS = (
    "migration",
    "refactor",
    "alignment",
    "consistency",
    "worth verifying",
    "worth checking",
    "use caution",
    "be careful",
    "confirm",
    "ensure",
    "downstream",
    "integration",
    "future caller",
    "future consumer",
    "could drift",
    "may drift",
    "could break",
    "might break",
)
_CONCRETE_TEXT_TERMS = (
    "mismatch",
    "broken caller",
    "broken callee",
    "missing required",
    "key mismatch",
    "dropped required",
    "deleted file",
    "item removed",
    "signature changed",
    "decorator",
    "parse error",
    "concrete inconsistency",
)
_CONCRETE_CHANGE_KINDS = {
    "compatibility_removal",
    "file_deletion",
    "behavior_update",
}


@dataclass(frozen=True, slots=True)
class ReviewQualityCaseDefinition:
    name: str
    required_priority_roles_on_large_refactor: tuple[FileRole, ...] = ()
    max_generic_caution_share: float = 0.5
    required_signal_groups: tuple[tuple[str, ...], ...] = ()


class ReviewQualityCheckResult(StrictBloomModel):
    name: str
    passed: bool
    detail: str


class ReviewQualityEvaluation(StrictBloomModel):
    case_name: str
    passed: bool
    checks: list[ReviewQualityCheckResult]
    summary: str


_PYDANTIC_MIGRATION_CASE = ReviewQualityCaseDefinition(
    name="pydantic_migration",
    required_priority_roles_on_large_refactor=(
        RUNTIME_ORCHESTRATION,
        PROVIDER_BEHAVIOR,
    ),
    max_generic_caution_share=0.5,
    required_signal_groups=(
        ("lorekeeper",),
        ("rigid", "rigidity", "adapter", "boundary"),
    ),
)

_REVIEW_PACKET_UPDATES_CASE = ReviewQualityCaseDefinition(
    name="review_packet_updates",
    required_priority_roles_on_large_refactor=(
        RUNTIME_ORCHESTRATION,
        ANALYSIS_BOUNDARY,
        CORE_CONTRACT,
    ),
    max_generic_caution_share=0.5,
    required_signal_groups=(
        ("review_facts", "derive_review_facts"),
        ("packet_profile",),
        ("large refactor", "large-refactor", "triage"),
    ),
)

_CASES = {
    _PYDANTIC_MIGRATION_CASE.name: _PYDANTIC_MIGRATION_CASE,
    _REVIEW_PACKET_UPDATES_CASE.name: _REVIEW_PACKET_UPDATES_CASE,
}


def available_review_quality_cases() -> list[str]:
    return sorted(_CASES)


def get_review_quality_case(name: str) -> ReviewQualityCaseDefinition:
    try:
        return _CASES[name]
    except KeyError as exc:
        available = ", ".join(available_review_quality_cases())
        raise ValueError(
            f"Unknown review quality case {name!r}. Available cases: {available}"
        ) from exc


def load_review_artifacts(
    *,
    packet_path: str | Path,
    review_path: str | Path,
    debug_path: str | Path,
) -> tuple[ReviewPacket, ReviewResult, ReviewDebugArtifact]:
    packet = ReviewPacket.model_validate_json(Path(packet_path).read_text(encoding="utf-8"))
    review = ReviewResult.model_validate_json(Path(review_path).read_text(encoding="utf-8"))
    debug = ReviewDebugArtifact.model_validate_json(Path(debug_path).read_text(encoding="utf-8"))
    return packet, review, debug


def _impacts_by_entry(packet: ReviewPacket) -> dict[tuple[str, str], FileImpact]:
    return {
        (impact.path, impact.change_origin): impact
        for impact in packet.impacts
    }


def _selected_priority_impacts(
    packet: ReviewPacket,
    debug: ReviewDebugArtifact,
) -> list[FileImpact]:
    by_entry = _impacts_by_entry(packet)
    selected: list[FileImpact] = []
    seen: set[tuple[str, str]] = set()

    for item in debug.scout.priority_files:
        key = (item.path, item.change_origin)
        if key in seen:
            continue
        impact = by_entry.get(key)
        if impact is None:
            continue
        selected.append(impact)
        seen.add(key)

    return selected


def _check_large_refactor_priority_coverage(
    case: ReviewQualityCaseDefinition,
    packet: ReviewPacket,
    debug: ReviewDebugArtifact,
) -> ReviewQualityCheckResult:
    if not packet.large_refactor.enabled:
        return ReviewQualityCheckResult(
            name="large_refactor_priority_coverage",
            passed=True,
            detail="Packet is not in large-refactor mode; role-coverage check is not applicable.",
        )

    touched_roles = set(packet.large_refactor.role_buckets_touched)
    required_roles = [
        role
        for role in case.required_priority_roles_on_large_refactor
        if role in touched_roles
    ]
    if not required_roles:
        return ReviewQualityCheckResult(
            name="large_refactor_priority_coverage",
            passed=True,
            detail="No required priority roles were touched in this packet.",
        )

    selected_roles = {impact.file_role for impact in _selected_priority_impacts(packet, debug)}
    missing_roles = [role for role in required_roles if role not in selected_roles]
    passed = not missing_roles

    detail = (
        "Selected priority roles cover required large-refactor buckets."
        if passed
        else "Missing required large-refactor priority roles: " + ", ".join(missing_roles)
    )
    detail += (
        " Touched roles: "
        + ", ".join(packet.large_refactor.role_buckets_touched)
        + ". Selected roles: "
        + ", ".join(sorted(selected_roles))
        + "."
    )

    return ReviewQualityCheckResult(
        name="large_refactor_priority_coverage",
        passed=passed,
        detail=detail,
    )


def _check_missing_tests_when_related_tests_exist(
    packet: ReviewPacket,
    review: ReviewResult,
) -> ReviewQualityCheckResult:
    impacts_by_entry = group_impacts_by_entry(packet.impacts)
    offenders: list[str] = []

    for missing_test in review.missing_tests:
        missing_test_file = (
            missing_test.file
            if hasattr(missing_test, "file")
            else missing_test.get("file", "")
        )
        missing_test_origin = (
            missing_test.change_origin
            if hasattr(missing_test, "change_origin")
            else missing_test.get("change_origin", "committed")
        )
        impacts = impacts_by_entry.get((missing_test_file, missing_test_origin), [])
        if any(impact.related_changed_tests for impact in impacts):
            offenders.append(f"{missing_test_file} [{missing_test_origin}]")

    passed = not offenders
    detail = (
        "No missing-test entries were emitted for files that already had related changed tests."
        if passed
        else "Missing-test entries should have been suppressed for: " + ", ".join(dedupe_keep_order(offenders))
    )

    return ReviewQualityCheckResult(
        name="missing_tests_respect_related_tests",
        passed=passed,
        detail=detail,
    )


def _finding_text(finding: ReviewFinding) -> str:
    return " ".join(
        part
        for part in [
            finding.title,
            finding.evidence,
            finding.explanation,
            finding.suggestion,
        ]
        if part
    ).lower()


def _finding_is_generic_caution(
    finding: ReviewFinding,
    impacts: list[FileImpact],
) -> bool:
    text = _finding_text(finding)

    if finding.severity != "low" or finding.confidence != "low":
        return False
    if not any(term in text for term in _GENERIC_CAUTION_TERMS):
        return False
    if any(term in text for term in _CONCRETE_TEXT_TERMS):
        return False

    if not impacts:
        return True

    generic_roles = {
        CORE_CONTRACT,
        PROVIDER_BEHAVIOR,
        PERSISTENCE,
        SETTINGS_CONFIGURATION,
        PROMPT_CONTRACT,
        PACKAGE_BOUNDARY,
        ANALYSIS_BOUNDARY,
        GENERAL_SOURCE,
    }
    return all(impact.file_role in generic_roles for impact in impacts)


def _finding_is_concrete(
    finding: ReviewFinding,
    impacts: list[FileImpact],
) -> bool:
    text = _finding_text(finding)
    if any(term in text for term in _CONCRETE_TEXT_TERMS):
        return True
    return any(impact.change_kind in _CONCRETE_CHANGE_KINDS for impact in impacts)


def _check_generic_cautions_do_not_dominate(
    case: ReviewQualityCaseDefinition,
    packet: ReviewPacket,
    review: ReviewResult,
) -> ReviewQualityCheckResult:
    impacts_by_entry = group_impacts_by_entry(packet.impacts)
    generic_count = 0
    concrete_count = 0

    for finding in review.findings:
        impacts = impacts_by_entry.get(finding_entry_key(finding), [])
        if _finding_is_generic_caution(finding, impacts):
            generic_count += 1
        elif _finding_is_concrete(finding, impacts):
            concrete_count += 1

    total = len(review.findings)
    share = (generic_count / total) if total else 0.0
    passed = total == 0 or share < case.max_generic_caution_share

    detail = (
        f"Generic caution findings: {generic_count}; concrete findings: {concrete_count}; total findings: {total}; generic share: {share:.2f}."
    )
    if not passed:
        detail += " Generic migration/refactor cautions dominate the final findings."

    return ReviewQualityCheckResult(
        name="generic_cautions_do_not_dominate",
        passed=passed,
        detail=detail,
    )


def _signal_texts(review: ReviewResult, debug: ReviewDebugArtifact) -> list[str]:
    texts: list[str] = []

    for finding in review.findings:
        texts.extend(
            [
                finding.title,
                finding.evidence,
                finding.explanation,
                finding.suggestion,
            ]
        )

    texts.extend(review.architectural_notes)

    for note in debug.scholar.notes:
        texts.extend(note.observations)
        texts.extend(note.observed_risks)
        texts.extend(note.suggested_followups)

    return [text.lower() for text in texts if text]


def _check_required_signal_preserved(
    case: ReviewQualityCaseDefinition,
    review: ReviewResult,
    debug: ReviewDebugArtifact,
) -> ReviewQualityCheckResult:
    if not case.required_signal_groups:
        return ReviewQualityCheckResult(
            name="required_signal_preserved",
            passed=True,
            detail="No required signal groups configured for this case.",
        )

    texts = _signal_texts(review, debug)
    missing_groups: list[str] = []

    for group in case.required_signal_groups:
        if not any(any(term in text for term in group) for text in texts):
            missing_groups.append("/".join(group))

    passed = not missing_groups
    detail = (
        "Required benchmark signal groups are still present in the review outputs."
        if passed
        else "Missing expected benchmark signal groups: " + ", ".join(missing_groups)
    )

    return ReviewQualityCheckResult(
        name="required_signal_preserved",
        passed=passed,
        detail=detail,
    )


def evaluate_review_quality(
    *,
    case_name: str,
    packet: ReviewPacket,
    review: ReviewResult,
    debug: ReviewDebugArtifact,
) -> ReviewQualityEvaluation:
    case = get_review_quality_case(case_name)

    checks = [
        _check_large_refactor_priority_coverage(case, packet, debug),
        _check_missing_tests_when_related_tests_exist(packet, review),
        _check_generic_cautions_do_not_dominate(case, packet, review),
        _check_required_signal_preserved(case, review, debug),
    ]
    passed = all(check.passed for check in checks)
    passed_count = sum(1 for check in checks if check.passed)
    summary = (
        f"{passed_count}/{len(checks)} review-quality checks passed for case {case.name!r}."
    )

    return ReviewQualityEvaluation(
        case_name=case.name,
        passed=passed,
        checks=checks,
        summary=summary,
    )
