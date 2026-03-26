from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from .models import (
    MemoryFileStats,
    MemoryHotspot,
    MemoryState,
    MemorySummary,
    RecurringFindingTitle,
    ReviewPacket,
    ReviewResult,
)


STATE_VERSION = 1
MAX_MEMORY_FILES = 500
MAX_MEMORY_STALE_RUNS = 50


def state_path(repo_root: Path) -> Path:
    return repo_root / ".bloom" / "state.json"


def load_memory(repo_root: Path) -> MemoryState:
    path = state_path(repo_root)
    if not path.exists():
        return _default_state()

    try:
        state = MemoryState.model_validate_json(path.read_text(encoding="utf-8"))
        if state.version != STATE_VERSION:
            return _default_state()
        return state
    except (OSError, ValidationError, ValueError, TypeError):
        return _default_state()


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

    recurring_titles = [
        RecurringFindingTitle(title=title, count=count)
        for title, count in sorted(
            state.recurring_finding_counts.items(),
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
    state.runs += 1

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
        meta.last_seen_run = state.runs

    for finding in result.findings:
        key = f"{finding.category}::{finding.title}"
        state.recurring_finding_counts[key] = (
            state.recurring_finding_counts.get(key, 0) + 1
        )

    for note in result.architectural_notes:
        if isinstance(note, str) and note.strip():
            state.recent_architectural_notes.append(note.strip())

    state.recent_architectural_notes = state.recent_architectural_notes[-20:]
    _trim_memory_files(state)

    path = state_path(repo_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(state.model_dump_json(indent=2), encoding="utf-8")


def _default_state() -> MemoryState:
    return MemoryState(version=STATE_VERSION)



def _trim_memory_files(state: MemoryState) -> None:
    if len(state.files) <= MAX_MEMORY_FILES:
        stale_cutoff = max(0, state.runs - MAX_MEMORY_STALE_RUNS)
        stale_paths = [
            path
            for path, meta in state.files.items()
            if meta.last_seen_run and meta.last_seen_run < stale_cutoff
        ]
        for path in stale_paths:
            state.files.pop(path, None)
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
