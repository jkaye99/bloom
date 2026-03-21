from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import lorekeeper

if TYPE_CHECKING:
    from lorekeeper import PySkeleton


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
    if status_str == "Unsupported":
        return ["Unsupported skeleton"]
    if status_str == "ParseFailed":
        return ["Skeleton parse failed"]
    if status_str == "NoItems":
        return ["No structural items found"]

    return [f"Skeleton status: {status_str}"]


def safe_skeleton_from_content(path: str, content: str | None) -> PySkeleton | None:
    """Skeletonize source content, returning the PySkeleton regardless of outcome.

    Unlike safe_skeleton, this function always returns a PySkeleton when content
    is provided — callers must inspect skel.is_skeletonized to determine whether
    structural items were extracted. A non-skeletonized skeleton (e.g. status
    ParseFailed or Unsupported) still has an empty items list and valid status
    metadata.

    Returns None only when content is None or lorekeeper raises an exception.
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
        skel = lorekeeper.skeletonize(str(full), content)

        if skel.is_skeletonized:
            return skel.to_prompt_string(), skel.to_compact_string(), []

        return None, None, status_notes_for_skeleton(skel)
    except Exception as e:
        return None, None, [str(e)]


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
