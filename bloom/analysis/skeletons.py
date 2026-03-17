from __future__ import annotations

from pathlib import Path

import lorekeeper


def read_file(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def safe_skeleton_from_content(path: str, content: str | None):
    if content is None:
        return None

    try:
        skel = lorekeeper.skeletonize(path, content)
        if not skel.is_skeletonized:
            return None
        return skel
    except Exception:
        return None


def safe_skeleton(repo_root: Path, rel: str):
    full = repo_root / rel
    if not full.exists():
        return None, None, ["File missing"]

    try:
        content = read_file(full)
        skel = lorekeeper.skeletonize(str(full), content)
        if not skel.is_skeletonized:
            return None, None, ["Unsupported skeleton"]
        return skel.to_prompt_string(), skel.to_compact_string(), []
    except Exception as e:
        return None, None, [str(e)]


def item_map(skel) -> dict[tuple[str, str], str]:
    if skel is None:
        return {}

    mapping: dict[tuple[str, str], str] = {}
    for item in skel.items:
        key = (str(item.kind), str(item.name))
        mapping[key] = str(item.signature)
    return mapping
