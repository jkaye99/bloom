from __future__ import annotations

import re

from .models import FileImpact, ReviewFinding, ReviewPacket, ReviewResult
from .roles import (
    ANALYSIS_ENGINE,
    CONFIGURATION,
    DATA_CONTRACT,
    INTEGRATION_ADAPTER,
    PACKAGE_BOUNDARY,
    PERSISTENCE,
    PROMPT_CONTRACT,
)
from .utils import dedupe_keep_order, finding_entry_key, group_impacts_by_entry


_GENERIC_CAUTION_TERMS = (
    "migration",
    "refactor",
    "broad change",
    "cross-cutting",
    "consistency",
    "alignment",
    "worth verifying",
    "worth checking",
    "be careful",
    "use caution",
    "ensure",
    "confirm",
    "intended",
    "future caller",
    "future consumer",
    "downstream",
    "integration",
    "could drift",
    "may drift",
    "could break",
    "might break",
)
_GENERIC_CONSUMER_COMPATIBILITY_TERMS = (
    "downstream consumer",
    "downstream consumers",
    "consumer must be updated",
    "consumers must be updated",
    "downstream caller",
    "downstream callers",
    "external caller",
    "external callers",
    "other callers",
    "other consumers",
    "verify all consumers",
    "verify callers",
    "callers, if any",
    "consumers, if any",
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
    "failing test",
    "parse error",
    "specific inconsistency",
    "decorator",
)
_CONCRETE_SEMANTIC_CHANGE_KINDS = {
    "item_removed",
    "signature_changed",
    "decorator_added",
    "decorator_removed",
    "decorator_changed",
    "file_deleted",
}
_GENERIC_CAUTION_FILE_ROLES = {
    DATA_CONTRACT,
    INTEGRATION_ADAPTER,
    PERSISTENCE,
    CONFIGURATION,
    PROMPT_CONTRACT,
    PACKAGE_BOUNDARY,
    ANALYSIS_ENGINE,
}
_PATH_RE = re.compile(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9_]+)")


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


def _has_concrete_text_signal(text: str) -> bool:
    return any(term in text for term in _CONCRETE_TEXT_TERMS)


def _looks_like_repo_path(token: str) -> bool:
    if "/" not in token:
        return False
    filename = token.rsplit("/", 1)[-1]
    if "." not in filename:
        return False
    stem, ext = filename.rsplit(".", 1)
    if not stem or not ext:
        return False
    return ext.isalnum() and 1 <= len(ext) <= 6



def _mentioned_other_paths(text: str, current_path: str) -> list[str]:
    current = current_path.lower()
    found: list[str] = []
    for raw_match in _PATH_RE.findall(text):
        normalized = raw_match.lower().rstrip(".,:;)")
        if normalized == current:
            continue
        if not _looks_like_repo_path(normalized):
            continue
        found.append(normalized)
    return dedupe_keep_order(found)


def _has_specific_consumer_evidence(
    finding: ReviewFinding,
    impacts: list[FileImpact],
) -> bool:
    text = _finding_text(finding)
    other_paths = _mentioned_other_paths(text, finding.file)
    if other_paths:
        return True

    if _has_concrete_text_signal(text):
        return True

    for impact in impacts:
        for note in impact.notes:
            lowered = note.lower()
            if _has_concrete_text_signal(lowered):
                return True

    return False


def _has_concrete_packet_signal(impacts: list[FileImpact]) -> bool:
    for impact in impacts:
        if impact.change_kind in {"compatibility_removal", "file_deletion"}:
            return True
        if any(
            change.kind in _CONCRETE_SEMANTIC_CHANGE_KINDS
            for change in impact.semantic_changes
        ):
            return True
        if any(
            note.startswith("[analysis]")
            and not note.startswith("[analysis] Analysis unavailable")
            for note in impact.notes
        ):
            return True
    return False


def _looks_generic_consumer_compatibility_caution(
    finding: ReviewFinding,
    impacts: list[FileImpact],
) -> bool:
    text = _finding_text(finding)
    if not any(term in text for term in _GENERIC_CONSUMER_COMPATIBILITY_TERMS):
        return False
    return not _has_specific_consumer_evidence(finding, impacts)


def _looks_generic_migration_caution(
    finding: ReviewFinding,
    impacts: list[FileImpact],
) -> bool:
    if finding.severity != "low" or finding.confidence != "low":
        return False

    text = _finding_text(finding)
    if _has_concrete_text_signal(text):
        return False

    if not any(term in text for term in _GENERIC_CAUTION_TERMS):
        return False

    if not impacts:
        return True

    return all(
        impact.change_kind
        in {"schema_only", "rename_only", "test_update", "structural_update"}
        or impact.file_role in _GENERIC_CAUTION_FILE_ROLES
        for impact in impacts
    )


def _demotion_note(finding: ReviewFinding) -> str:
    return (
        f"{finding.file} [{finding.change_origin}]: {finding.title}. Broad migration/refactor caution was "
        "demoted from findings because the packet does not show a specific "
        "mismatch, risky behavior path, or missing required evidence."
    )


def _consumer_demotion_note(finding: ReviewFinding) -> str:
    return (
        f"{finding.file} [{finding.change_origin}]: {finding.title}. Generic consumer-compatibility caution was "
        "demoted from findings because the packet does not show a specific caller or "
        "consumer mismatch."
    )


def should_demote_finding(
    finding: ReviewFinding,
    impacts: list[FileImpact],
) -> bool:
    if _looks_generic_consumer_compatibility_caution(finding, impacts):
        return True
    if not _looks_generic_migration_caution(finding, impacts):
        return False
    return not _has_concrete_packet_signal(impacts)


def refine_review_result(
    packet: ReviewPacket,
    result: ReviewResult,
) -> ReviewResult:
    impacts_by_entry = group_impacts_by_entry(packet.impacts)

    kept_findings: list[ReviewFinding] = []
    architectural_notes = list(result.architectural_notes)

    for finding in result.findings:
        impacts = impacts_by_entry.get(finding_entry_key(finding), [])
        if _looks_generic_consumer_compatibility_caution(finding, impacts):
            architectural_notes.append(_consumer_demotion_note(finding))
            continue
        if should_demote_finding(finding, impacts):
            architectural_notes.append(_demotion_note(finding))
            continue
        kept_findings.append(finding)

    return result.model_copy(
        update={
            "findings": kept_findings,
            "architectural_notes": dedupe_keep_order(architectural_notes),
        }
    )
