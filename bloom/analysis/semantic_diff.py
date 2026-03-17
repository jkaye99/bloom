from __future__ import annotations

import subprocess
from pathlib import Path

from bloom.models import ChangedFile, SemanticChange

from .skeletons import item_map, read_file, safe_skeleton_from_content


def git_show(repo_root: Path, spec: str) -> str | None:
    proc = subprocess.run(
        ["git", "show", spec],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout


def content_before_after(
    repo_root: Path,
    merge_base: str,
    changed: ChangedFile,
) -> tuple[str | None, str | None]:
    path = changed.path
    old_path = changed.old_path or changed.path
    origin = changed.change_origin
    status = changed.status

    if origin == "committed":
        before = git_show(repo_root, f"{merge_base}:{old_path}")
        if status.startswith("D"):
            after = None
        else:
            after = git_show(repo_root, f"HEAD:{path}")
        return before, after

    if origin == "staged":
        before = git_show(repo_root, f"HEAD:{old_path}")
        if status.startswith("D"):
            after = None
        else:
            after = git_show(repo_root, f":{path}")
        return before, after

    if origin == "unstaged":
        before = git_show(repo_root, f":{old_path}")
        if status.startswith("D"):
            after = None
        else:
            full = repo_root / path
            after = read_file(full) if full.exists() else None
        return before, after

    return None, None


def semantic_changes(
    repo_root: Path,
    merge_base: str,
    changed: ChangedFile,
) -> list[SemanticChange]:
    if changed.status.startswith("D"):
        return [
            SemanticChange(
                kind="file_deleted",
                item_name=changed.path,
                detail=f"File deleted from {changed.change_origin} change set.",
            )
        ]

    before_content, after_content = content_before_after(repo_root, merge_base, changed)
    before_skel = safe_skeleton_from_content(changed.old_path or changed.path, before_content)
    after_skel = safe_skeleton_from_content(changed.path, after_content)

    before_items = item_map(before_skel)
    after_items = item_map(after_skel)

    changes: list[SemanticChange] = []

    if changed.old_path and changed.old_path != changed.path:
        changes.append(
            SemanticChange(
                kind="path_changed",
                item_name=changed.path,
                detail=f"Path changed from `{changed.old_path}` to `{changed.path}`.",
            )
        )

    for key in sorted(after_items.keys() - before_items.keys()):
        kind, name = key
        changes.append(
            SemanticChange(
                kind="item_added",
                item_name=name,
                detail=f"New {kind} added.",
            )
        )

    for key in sorted(before_items.keys() - after_items.keys()):
        kind, name = key
        changes.append(
            SemanticChange(
                kind="item_removed",
                item_name=name,
                detail=f"Existing {kind} removed.",
            )
        )

    for key in sorted(before_items.keys() & after_items.keys()):
        old_sig = before_items[key]
        new_sig = after_items[key]
        if old_sig != new_sig:
            _kind, name = key
            changes.append(
                SemanticChange(
                    kind="signature_changed",
                    item_name=name,
                    detail=f"Signature changed from `{old_sig}` to `{new_sig}`.",
                )
            )

    return changes
