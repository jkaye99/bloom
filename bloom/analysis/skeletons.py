from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import lorekeeper_adapter

if TYPE_CHECKING:
    from lorekeeper import PySkeleton


_STATUS_NOTES = {
    "Unsupported": "Unsupported skeleton",
    "ParseFailed": "Skeleton parse failed",
    "NoItems": "No structural items found",
}

_KIND_LABELS = {
    "Function": "fn",
    "Struct": "struct",
    "Enum": "enum",
    "Trait": "trait",
    "Impl": "impl",
    "Const": "const",
    "Static": "static",
    "TypeAlias": "type",
    "Class": "class",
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
        return lorekeeper_adapter.skeletonize(path, content)
    except Exception:
        return None


def _container_open(kind: str) -> str:
    if kind in {"Impl", "Trait"}:
        return " {"
    if kind == "Class":
        return ":"
    return ""


def _container_close(kind: str) -> str | None:
    if kind in {"Impl", "Trait"}:
        return "}"
    return None


def render_skeleton_prompt(skel: PySkeleton) -> str:
    path = getattr(skel, "path", "<unknown>")
    parts = [f"// [SKETCH] Architectural skeleton of {path} (implementation hidden)\n"]

    for item in skel.items:
        signature = getattr(item, "signature", "")
        methods = list(getattr(item, "methods", []) or [])
        kind = str(getattr(item, "kind", ""))

        if not methods:
            parts.append(f"{signature}\n")
            continue

        parts.append(f"{signature}{_container_open(kind)}\n")
        for method in methods:
            parts.append(f"    {method}\n")

        close = _container_close(kind)
        if close is not None:
            parts.append(f"{close}\n")

    return "".join(parts)


def render_skeleton_compact(skel: PySkeleton) -> str:
    path = getattr(skel, "path", "<unknown>")
    grouped: dict[str, list[str]] = defaultdict(list)

    for item in skel.items:
        kind = str(getattr(item, "kind", ""))
        name = getattr(item, "name", "")
        if name:
            grouped[_KIND_LABELS.get(kind, kind.lower())].append(name)

    parts = [f"// [COMPACT] {path}\n"]
    for kind in sorted(grouped):
        names = grouped[kind]
        if not names:
            continue
        parts.append(f"//   {f'{kind}:':<8} {', '.join(names)}\n")

    return "".join(parts)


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
        return render_skeleton_prompt(skel), render_skeleton_compact(skel), []

    return content, content, status_notes_for_skeleton(skel)


def _item_identity(item: Any) -> tuple[str, str]:
    qualified_name = getattr(item, "qualified_name", None)
    if qualified_name:
        return (str(item.kind), qualified_name)
    return (str(item.kind), item.name)


def item_map(skel: PySkeleton | None) -> dict[tuple[str, str], str]:
    if skel is None:
        return {}

    return {_item_identity(item): item.signature for item in skel.items}


def item_decorator_map(skel: PySkeleton | None) -> dict[tuple[str, str], tuple[str, ...]]:
    if skel is None:
        return {}

    return {
        _item_identity(item): tuple(item.decorators)
        for item in skel.items
    }
