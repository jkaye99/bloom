from __future__ import annotations

from dataclasses import dataclass
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Any

from bloom.models import ChangedFile, SemanticChange

from .skeletons import item_decorator_map, item_map, read_file, safe_skeleton_from_content

if TYPE_CHECKING:
    from lorekeeper import PySkeleton


@dataclass(frozen=True)
class _StructuredChange:
    kind: str
    item_kind: str
    name: str
    old: str | tuple[str, ...] | None = None
    new: str | tuple[str, ...] | None = None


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
        after = None if status.startswith("D") else git_show(repo_root, f"HEAD:{path}")
        return before, after

    if origin == "staged":
        before = git_show(repo_root, f"HEAD:{old_path}")
        after = None if status.startswith("D") else git_show(repo_root, f":{path}")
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


def _sorted_keys(
    left: dict[tuple[str, str], object],
    right: dict[tuple[str, str], object],
) -> list[tuple[str, str]]:
    return sorted(set(left) | set(right))


def _item_identity(item: Any) -> tuple[str, str]:
    qualified_name = getattr(item, "qualified_name", None)
    if qualified_name:
        return (str(item.kind), qualified_name)
    return (str(item.kind), item.name)


def _item_object_map(skel: PySkeleton | None) -> dict[tuple[str, str], Any]:
    if skel is None:
        return {}
    return {_item_identity(item): item for item in skel.items}


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else None
    return str(value)


def _parameter_repr(param: Any) -> str:
    name = _optional_text(getattr(param, "name", "")) or ""
    annotation = _optional_text(getattr(param, "annotation", None))
    default_value = _optional_text(getattr(param, "default_value", None))

    out = name
    if annotation:
        out += f": {annotation}"
    if default_value is not None:
        out += f" = {default_value}"
    return out


def _parameter_tuple(item: Any) -> tuple[str, ...]:
    params = getattr(item, "parameters", []) or []
    return tuple(_parameter_repr(param) for param in params)


def _return_annotation(item: Any) -> str | None:
    value = getattr(item, "return_annotation", None)
    return value or None


def _bases_tuple(item: Any) -> tuple[str, ...]:
    return tuple((getattr(item, "bases", []) or []))


def _visibility(item: Any) -> str | None:
    value = getattr(item, "visibility", None)
    return value or None


def _async_mode(item: Any) -> str:
    return "async" if bool(getattr(item, "is_async", False)) else "sync"


def _diff_skeletons(
    before_skel: PySkeleton | None,
    after_skel: PySkeleton | None,
) -> list[_StructuredChange]:
    """Diff two skeletons, returning a list of structured changes.

    Pass 1 detects items added, removed, or with changed signatures.
    Pass 2 detects decorator changes, skipping items added/removed in pass 1.
    Pass 3 detects richer metadata changes on items that exist on both sides.
    """
    changes: list[_StructuredChange] = []

    before_items = item_map(before_skel)
    after_items = item_map(after_skel)

    added_or_removed_keys: set[tuple[str, str]] = set()
    signature_changed_keys: set[tuple[str, str]] = set()

    for item_kind, name in _sorted_keys(before_items, after_items):
        key = (item_kind, name)
        old_sig = before_items.get(key)
        new_sig = after_items.get(key)

        if old_sig is None and new_sig is not None:
            added_or_removed_keys.add(key)
            changes.append(
                _StructuredChange(
                    kind="item_added",
                    item_kind=item_kind,
                    name=name,
                    new=new_sig,
                )
            )
        elif old_sig is not None and new_sig is None:
            added_or_removed_keys.add(key)
            changes.append(
                _StructuredChange(
                    kind="item_removed",
                    item_kind=item_kind,
                    name=name,
                    old=old_sig,
                )
            )
        elif old_sig != new_sig:
            signature_changed_keys.add(key)
            changes.append(
                _StructuredChange(
                    kind="signature_changed",
                    item_kind=item_kind,
                    name=name,
                    old=old_sig,
                    new=new_sig,
                )
            )

    before_decorators = item_decorator_map(before_skel)
    after_decorators = item_decorator_map(after_skel)

    for item_kind, name in _sorted_keys(before_decorators, after_decorators):
        key = (item_kind, name)

        if key in added_or_removed_keys:
            continue

        old_dec = before_decorators.get(key) or ()
        new_dec = after_decorators.get(key) or ()

        if old_dec == new_dec:
            continue

        if not old_dec:
            kind = "decorator_added"
        elif not new_dec:
            kind = "decorator_removed"
        else:
            kind = "decorator_changed"

        changes.append(
            _StructuredChange(
                kind=kind,
                item_kind=item_kind,
                name=name,
                old=old_dec,
                new=new_dec,
            )
        )

    before_objects = _item_object_map(before_skel)
    after_objects = _item_object_map(after_skel)

    for item_kind, name in _sorted_keys(before_objects, after_objects):
        key = (item_kind, name)
        if key in added_or_removed_keys or key in signature_changed_keys:
            continue

        before_item = before_objects.get(key)
        after_item = after_objects.get(key)
        if before_item is None or after_item is None:
            continue

        old_params = _parameter_tuple(before_item)
        new_params = _parameter_tuple(after_item)
        if old_params != new_params:
            changes.append(
                _StructuredChange(
                    kind="parameters_changed",
                    item_kind=item_kind,
                    name=name,
                    old=old_params,
                    new=new_params,
                )
            )

        old_return = _return_annotation(before_item)
        new_return = _return_annotation(after_item)
        if old_return != new_return:
            changes.append(
                _StructuredChange(
                    kind="return_annotation_changed",
                    item_kind=item_kind,
                    name=name,
                    old=old_return,
                    new=new_return,
                )
            )

        old_bases = _bases_tuple(before_item)
        new_bases = _bases_tuple(after_item)
        if old_bases != new_bases:
            changes.append(
                _StructuredChange(
                    kind="bases_changed",
                    item_kind=item_kind,
                    name=name,
                    old=old_bases,
                    new=new_bases,
                )
            )

        old_visibility = _visibility(before_item)
        new_visibility = _visibility(after_item)
        if old_visibility != new_visibility:
            changes.append(
                _StructuredChange(
                    kind="visibility_changed",
                    item_kind=item_kind,
                    name=name,
                    old=old_visibility,
                    new=new_visibility,
                )
            )

        old_async = _async_mode(before_item)
        new_async = _async_mode(after_item)
        if old_async != new_async:
            changes.append(
                _StructuredChange(
                    kind="async_changed",
                    item_kind=item_kind,
                    name=name,
                    old=old_async,
                    new=new_async,
                )
            )

    return changes


def _decorator_text(value: str | tuple[str, ...] | None) -> str:
    if value is None:
        return ""
    if isinstance(value, tuple):
        return ", ".join(value)
    return value


def _to_model_change(change: _StructuredChange) -> SemanticChange:
    if change.kind == "item_added":
        detail = f"New {change.item_kind} added."
    elif change.kind == "item_removed":
        detail = f"Existing {change.item_kind} removed."
    elif change.kind == "signature_changed":
        detail = f"Signature changed from `{change.old}` to `{change.new}`."
    elif change.kind == "decorator_added":
        detail = f"Decorators added: `{_decorator_text(change.new)}`."
    elif change.kind == "decorator_removed":
        detail = f"Decorators removed: `{_decorator_text(change.old)}`."
    elif change.kind == "decorator_changed":
        detail = (
            f"Decorators changed from `{_decorator_text(change.old)}` "
            f"to `{_decorator_text(change.new)}`."
        )
    elif change.kind == "parameters_changed":
        detail = (
            f"Parameters changed from `{_decorator_text(change.old)}` "
            f"to `{_decorator_text(change.new)}`."
        )
    elif change.kind == "return_annotation_changed":
        detail = (
            f"Return annotation changed from `{_decorator_text(change.old)}` "
            f"to `{_decorator_text(change.new)}`."
        )
    elif change.kind == "bases_changed":
        detail = (
            f"Bases changed from `{_decorator_text(change.old)}` "
            f"to `{_decorator_text(change.new)}`."
        )
    elif change.kind == "visibility_changed":
        detail = (
            f"Visibility changed from `{_decorator_text(change.old)}` "
            f"to `{_decorator_text(change.new)}`."
        )
    elif change.kind == "async_changed":
        detail = (
            f"Async mode changed from `{_decorator_text(change.old)}` "
            f"to `{_decorator_text(change.new)}`."
        )
    else:
        detail = "Semantic change detected."

    return SemanticChange(
        kind=change.kind,
        item_kind=change.item_kind,
        item_name=change.name,
        detail=detail,
        old_value=change.old,
        new_value=change.new,
    )


def semantic_changes(
    repo_root: Path,
    merge_base: str,
    changed: ChangedFile,
) -> list[SemanticChange]:
    if changed.status.startswith("D"):
        return [
            SemanticChange(
                kind="file_deleted",
                item_kind="file",
                item_name=changed.path,
                detail=f"File deleted from {changed.change_origin} change set.",
            )
        ]

    before_content, after_content = content_before_after(repo_root, merge_base, changed)
    before_skel = safe_skeleton_from_content(changed.old_path or changed.path, before_content)
    after_skel = safe_skeleton_from_content(changed.path, after_content)

    changes: list[SemanticChange] = []

    if changed.old_path and changed.old_path != changed.path:
        changes.append(
            SemanticChange(
                kind="path_changed",
                item_kind="file",
                item_name=changed.path,
                detail=f"Path changed from `{changed.old_path}` to `{changed.path}`.",
                old_value=changed.old_path,
                new_value=changed.path,
            )
        )

    changes.extend(_to_model_change(change) for change in _diff_skeletons(before_skel, after_skel))
    return changes
