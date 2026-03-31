from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from .finding_identity import IDENTITY_VERSION, finding_bucket_key, finding_fingerprint
from .memory_policy import should_update_memory
from .models import (
    MemoryFileStats,
    MemoryFindingBucketStats,
    MemoryFindingFingerprintStats,
    MemoryHotspot,
    MemoryState,
    MemorySummary,
    RecurringFindingTitle,
    ReviewPacket,
    ReviewResult,
)


STATE_VERSION = 2
MAX_MEMORY_FILES = 500
MAX_MEMORY_STALE_RUNS = 50
MAX_ARCHITECTURAL_NOTES = 20


def state_path(repo_root: Path) -> Path:
    return repo_root / ".bloom" / "state.json"


def load_memory(repo_root: Path) -> MemoryState:
    path = state_path(repo_root)
    if not path.exists():
        return _default_state()

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return _default_state()

    if not isinstance(raw, dict):
        return _default_state()

    try:
        state = MemoryState.model_validate(raw)
    except (ValidationError, ValueError, TypeError):
        return _default_state()

    if state.version != STATE_VERSION:
        return _default_state()

    if state.identity_version != IDENTITY_VERSION:
        return _default_state()

    return state


def summarize_memory(state: MemoryState) -> MemorySummary:
    hotspots = [
        MemoryHotspot(
            path=path,
            times_seen=meta.times_seen,
            times_high_risk=meta.times_high_risk,
            times_high_focus=meta.times_high_focus,
            max_risk_score=meta.max_risk_score,
            max_review_focus_score=meta.max_review_focus_score,
        )
        for path, meta in state.files.items()
    ]

    hotspots.sort(
        key=lambda x: (
            -x.times_high_focus,
            -x.times_high_risk,
            -x.max_review_focus_score,
            -x.max_risk_score,
            x.path,
        )
    )

    title_counts: dict[str, int] = {}
    for meta in state.finding_fingerprints.values():
        title = meta.title.strip()
        if not title:
            continue
        title_counts[title] = title_counts.get(title, 0) + meta.count

    recurring_titles = [
        RecurringFindingTitle(title=title, count=count)
        for title, count in sorted(
            title_counts.items(),
            key=lambda x: (-x[1], x[0]),
        )[:10]
    ]

    return MemorySummary(
        runs=state.runs,
        known_hotspots=hotspots[:10],
        recurring_finding_titles=recurring_titles,
        recent_architectural_notes=state.recent_architectural_notes[-10:],
    )


def update_memory(
    repo_root: Path,
    state: MemoryState,
    packet: ReviewPacket,
    result: ReviewResult,
) -> None:
    update_policy = should_update_memory(packet.review_mode, packet.changed_files)
    if update_policy == "skip":
        return

    current_run = state.runs
    if update_policy == "full":
        state.runs += 1
        current_run = state.runs

    for impact in packet.impacts:
        meta = state.files.get(impact.path)
        if meta is None:
            meta = MemoryFileStats()
            state.files[impact.path] = meta

        meta.times_seen += 1
        if impact.risk_score >= 6:
            meta.times_high_risk += 1
        if impact.review_focus_score >= 6:
            meta.times_high_focus += 1

        meta.max_risk_score = max(meta.max_risk_score, impact.risk_score)
        meta.max_review_focus_score = max(
            meta.max_review_focus_score,
            impact.review_focus_score,
        )
        meta.last_change_origin = impact.change_origin
        if update_policy == "full":
            meta.last_seen_run = current_run

    if update_policy == "full":
        for finding in result.findings:
            bucket_key = finding_bucket_key(finding)
            bucket = state.finding_buckets.get(bucket_key)
            if bucket is None:
                bucket = MemoryFindingBucketStats(
                    category=finding.category,
                    severity=finding.severity,
                )
                state.finding_buckets[bucket_key] = bucket

            _update_finding_stats(
                bucket,
                run_number=current_run,
                file_path=finding.file,
                severity=finding.severity,
            )

            fingerprint = finding_fingerprint(finding)
            fingerprint_meta = state.finding_fingerprints.get(fingerprint)
            if fingerprint_meta is None:
                fingerprint_meta = MemoryFindingFingerprintStats(
                    bucket_key=bucket_key,
                    title=finding.title.strip(),
                )
                state.finding_fingerprints[fingerprint] = fingerprint_meta

            _update_finding_stats(
                fingerprint_meta,
                run_number=current_run,
                file_path=finding.file,
                severity=finding.severity,
            )

        for note in result.architectural_notes:
            if isinstance(note, str) and note.strip():
                state.recent_architectural_notes.append(note.strip())

        state.recent_architectural_notes = state.recent_architectural_notes[-MAX_ARCHITECTURAL_NOTES:]

    _trim_memory_files(state)

    path = state_path(repo_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(state.model_dump_json(indent=2), encoding="utf-8")


def _default_state() -> MemoryState:
    return MemoryState(version=STATE_VERSION, identity_version=IDENTITY_VERSION)


def _update_finding_stats(
    stats: MemoryFindingBucketStats | MemoryFindingFingerprintStats,
    *,
    run_number: int,
    file_path: str,
    severity: str,
) -> None:
    stats.count += 1
    if stats.first_seen_run == 0:
        stats.first_seen_run = run_number
    stats.last_seen_run = run_number
    if file_path not in stats.files_seen:
        stats.files_seen.append(file_path)
    if severity not in stats.severities_seen:
        stats.severities_seen.append(severity)


def _trim_memory_files(state: MemoryState) -> None:
    stale_cutoff = max(0, state.runs - MAX_MEMORY_STALE_RUNS)
    # last_seen_run == 0 is intentional for files observed only through hotspots_only
    # updates. Those entries are excluded from stale pruning because they were never
    # part of a durable full-run history, but they still sort to the end of the cap-
    # based retention ranking below and are the first entries evicted once the file
    # count exceeds MAX_MEMORY_FILES.
    stale_paths = [
        path
        for path, meta in state.files.items()
        if meta.last_seen_run and meta.last_seen_run < stale_cutoff
    ]
    for path in stale_paths:
        state.files.pop(path, None)

    if len(state.files) <= MAX_MEMORY_FILES:
        return

    ranked_paths = sorted(
        state.files,
        key=lambda path: (
            -state.files[path].last_seen_run,
            -state.files[path].times_high_focus,
            -state.files[path].times_high_risk,
            -state.files[path].times_seen,
            path,
        ),
    )
    keep = set(ranked_paths[:MAX_MEMORY_FILES])
    state.files = {path: state.files[path] for path in ranked_paths if path in keep}
