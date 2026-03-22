from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import lorekeeper

if TYPE_CHECKING:
    from lorekeeper import PySkeleton


_STATUS_NOTES = {
    "Unsupported": "Unsupported skeleton",
    "ParseFailed": "Skeleton parse failed",
    "NoItems": "No structural items found",
}


def read_file(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def skeleton_status_name(skel: PySkeleton | None) -> str | None:
    if skel is None:
        return None
    return str(skel.status)


def status_notes_for_skeleton(skel: PySkeleton | None) -> list[str]:
    status_str = skeleton_status_name(skel)

    if status_str is None or status_str == "Skeletonized":
        return []

    note = _STATUS_NOTES.get(status_str)
    if note is not None:
        return [note]

    return [f"Skeleton status: {status_str}"]


def safe_skeleton_from_content(path: str, content: str | None) -> PySkeleton | None:
    """Skeletonize source content safely.

    Returns:
    - PySkeleton when lorekeeper returns one
    - None when content is None or lorekeeper raises
    """
    if content is None:
        return None

    try:
        return lorekeeper.skeletonize(path, content)
    except Exception:
        return None


def safe_skeleton(repo_root: Path, rel: str) -> tuple[str | None, str | None, list[str]]:
    full = repo_root / rel
    if not full.exists():
        return None, None, ["File missing"]

    try:
        content = read_file(full)
    except Exception as exc:
        return None, None, [f"File read failed: {exc}"]

    skel = safe_skeleton_from_content(str(full), content)
    if skel is None:
        return None, None, ["Skeletonization failed"]

    if skel.is_skeletonized:
        return skel.to_prompt_string(), skel.to_compact_string(), []

    return None, None, status_notes_for_skeleton(skel)


def item_map(skel: PySkeleton | None) -> dict[tuple[str, str], str]:
    if skel is None:
        return {}

    return {
        (str(item.kind), item.name): item.signature
        for item in skel.items
    }


def item_decorator_map(skel: PySkeleton | None) -> dict[tuple[str, str], tuple[str, ...]]:
    if skel is None:
        return {}

    return {
        (str(item.kind), item.name): tuple(item.decorators)
        for item in skel.items
    }
