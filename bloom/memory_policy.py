from __future__ import annotations

from .models import ChangedFile, MemoryUpdatePolicy


_FULL_MODES = {"branch", "ref"}
_LOCAL_WIP_MODES = {"all", "staged", "unstaged"}


def should_update_memory(
    run_mode: str,
    changed_files: list[ChangedFile],
) -> MemoryUpdatePolicy:
    if not changed_files:
        return "skip"
    if run_mode in _FULL_MODES:
        return "full"
    if run_mode in _LOCAL_WIP_MODES:
        return "hotspots_only"
    raise ValueError(f"Unknown review mode for memory policy: {run_mode!r}")
