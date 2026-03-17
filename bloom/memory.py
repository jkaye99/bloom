from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import ReviewPacket, ReviewResult


STATE_VERSION = 1


def state_path(repo_root: Path) -> Path:
    return repo_root / ".bloom" / "state.json"


def load_memory(repo_root: Path) -> dict[str, Any]:
    path = state_path(repo_root)
    if not path.exists():
        return _default_state()

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return _default_state()
        if data.get("version") != STATE_VERSION:
            return _default_state()
        return data
    except Exception:
        return _default_state()


def summarize_memory(state: dict[str, Any]) -> dict[str, Any]:
    files = state.get("files", {})
    recurring = state.get("recurring_finding_counts", {})
    notes = state.get("recent_architectural_notes", [])

    hotspots = []
    for path, meta in files.items():
        hotspots.append(
            {
                "path": path,
                "times_seen": int(meta.get("times_seen", 0)),
                "times_high_risk": int(meta.get("times_high_risk", 0)),
                "times_high_focus": int(meta.get("times_high_focus", 0)),
                "max_risk_score": int(meta.get("max_risk_score", 0)),
                "max_review_focus_score": int(meta.get("max_review_focus_score", 0)),
            }
        )

    hotspots.sort(
        key=lambda x: (
            -x["times_high_focus"],
            -x["times_high_risk"],
            -x["max_review_focus_score"],
            -x["max_risk_score"],
            x["path"],
        )
    )

    recurring_titles = [
        {"title": title, "count": count}
        for title, count in sorted(
            recurring.items(),
            key=lambda x: (-x[1], x[0]),
        )[:10]
    ]

    return {
        "runs": int(state.get("runs", 0)),
        "known_hotspots": hotspots[:10],
        "recurring_finding_titles": recurring_titles,
        "recent_architectural_notes": notes[-10:],
    }


def update_memory(
    repo_root: Path,
    state: dict[str, Any],
    packet: ReviewPacket,
    result: ReviewResult,
) -> None:
    state = _normalize_state(state)
    state["runs"] = int(state.get("runs", 0)) + 1

    files = state.setdefault("files", {})
    recurring = state.setdefault("recurring_finding_counts", {})
    recent_notes = state.setdefault("recent_architectural_notes", [])

    for impact in packet.impacts:
        meta = files.setdefault(
            impact.path,
            {
                "times_seen": 0,
                "times_high_risk": 0,
                "times_high_focus": 0,
                "max_risk_score": 0,
                "max_review_focus_score": 0,
                "last_change_origin": "",
            },
        )

        meta["times_seen"] = int(meta.get("times_seen", 0)) + 1
        if impact.risk_score >= 6:
            meta["times_high_risk"] = int(meta.get("times_high_risk", 0)) + 1
        if impact.review_focus_score >= 6:
            meta["times_high_focus"] = int(meta.get("times_high_focus", 0)) + 1

        meta["max_risk_score"] = max(int(meta.get("max_risk_score", 0)), impact.risk_score)
        meta["max_review_focus_score"] = max(
            int(meta.get("max_review_focus_score", 0)),
            impact.review_focus_score,
        )
        meta["last_change_origin"] = impact.change_origin

    for finding in result.findings:
        key = f"{finding.category}::{finding.title}"
        recurring[key] = int(recurring.get(key, 0)) + 1

    for note in result.architectural_notes:
        if isinstance(note, str) and note.strip():
            recent_notes.append(note.strip())

    # keep note history bounded
    state["recent_architectural_notes"] = recent_notes[-20:]

    path = state_path(repo_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _default_state() -> dict[str, Any]:
    return {
        "version": STATE_VERSION,
        "runs": 0,
        "files": {},
        "recurring_finding_counts": {},
        "recent_architectural_notes": [],
    }


def _normalize_state(state: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(state, dict):
        return _default_state()

    normalized = _default_state()
    normalized["runs"] = int(state.get("runs", 0))
    normalized["files"] = dict(state.get("files", {}))
    normalized["recurring_finding_counts"] = dict(state.get("recurring_finding_counts", {}))
    normalized["recent_architectural_notes"] = list(state.get("recent_architectural_notes", []))
    return normalized
