from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Final

from wcmatch import glob as wcglob


_WCMATCH_FLAGS: Final[int] = (
    wcglob.GLOBSTAR
    | wcglob.BRACE
    | wcglob.DOTMATCH
)


def normalize_repo_relative_path(path: str) -> str:
    """Normalize a repo-relative path to forward-slash form.

    Matching in Bloom always happens on normalized, repo-relative paths.
    Leading ``./`` segments are removed, backslashes are converted to ``/``,
    repeated separators are collapsed, and a leading slash is stripped.
    """
    stripped = path.strip().replace("\\", "/")
    if not stripped:
        return ""

    parts: list[str] = []
    for part in stripped.split("/"):
        if not part or part == ".":
            continue
        if part == "..":
            if parts and parts[-1] != "..":
                parts.pop()
            else:
                parts.append(part)
            continue
        parts.append(part)

    normalized = PurePosixPath(*parts).as_posix() if parts else ""
    return "" if normalized == "." else normalized.lstrip("/")


def glob_match(normalized_path: str, normalized_pattern: str) -> bool:
    """Match a normalized repo-relative path against a normalized glob pattern."""
    return bool(wcglob.globmatch(normalized_path, normalized_pattern, flags=_WCMATCH_FLAGS))


def regex_search(normalized_path: str, pattern: str) -> bool:
    """Search a regex against a normalized repo-relative path."""
    return re.search(pattern, normalized_path) is not None
