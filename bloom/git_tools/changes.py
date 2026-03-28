from __future__ import annotations

from pathlib import Path

from bloom.models import ChangedFile

from .parsing import parse_name_status
from .refs import GitError, run_git


def patch_for_origin(
    repo_root: Path,
    origin: str,
    base_ref: str,
    path: str,
    *,
    head_ref: str = "HEAD",
) -> str:
    if origin == "committed":
        return run_git(
            repo_root,
            "diff",
            "--unified=3",
            f"{base_ref}...{head_ref}",
            "--",
            path,
        )

    if origin == "staged":
        return run_git(
            repo_root,
            "diff",
            "--cached",
            "--unified=3",
            "--",
            path,
        )

    if origin == "unstaged":
        return run_git(
            repo_root,
            "diff",
            "--unified=3",
            "--",
            path,
        )

    raise GitError(f"Unknown change origin: {origin}")


def hydrate(
    repo_root: Path,
    base_ref: str,
    files: list[ChangedFile],
    *,
    head_ref: str = "HEAD",
) -> list[ChangedFile]:
    hydrated: list[ChangedFile] = []

    for item in files:
        if item.status.startswith("D"):
            hydrated.append(item)
            continue

        patch = patch_for_origin(
            repo_root,
            item.change_origin,
            base_ref,
            item.path,
            head_ref=head_ref,
        )
        hydrated.append(
            ChangedFile(
                path=item.path,
                status=item.status,
                patch=patch,
                change_origin=item.change_origin,
                old_path=item.old_path,
            )
        )

    return hydrated


def collect_branch_changes(
    repo_root: Path,
    base_ref: str,
    *,
    include_lockfiles: bool = False,
    head_ref: str = "HEAD",
) -> list[ChangedFile]:
    output = run_git(repo_root, "diff", "--name-status", f"{base_ref}...{head_ref}")
    files = parse_name_status(output, "committed", include_lockfiles)
    return hydrate(repo_root, base_ref, files, head_ref=head_ref)


def collect_staged_changes(
    repo_root: Path,
    *,
    include_lockfiles: bool = False,
    base_ref: str = "main",
) -> list[ChangedFile]:
    output = run_git(repo_root, "diff", "--cached", "--name-status")
    files = parse_name_status(output, "staged", include_lockfiles)
    return hydrate(repo_root, base_ref, files)


def collect_unstaged_changes(
    repo_root: Path,
    *,
    include_lockfiles: bool = False,
    base_ref: str = "main",
) -> list[ChangedFile]:
    output = run_git(repo_root, "diff", "--name-status")
    files = parse_name_status(output, "unstaged", include_lockfiles)
    return hydrate(repo_root, base_ref, files)


def collect_changes(
    repo_root: Path,
    *,
    mode: str,
    base_ref: str,
    head_ref: str = "HEAD",
    include_lockfiles: bool = False,
) -> list[ChangedFile]:
    if mode in ("branch", "ref"):
        return collect_branch_changes(
            repo_root,
            base_ref,
            include_lockfiles=include_lockfiles,
            head_ref=head_ref,
        )

    if mode == "staged":
        return collect_staged_changes(
            repo_root,
            include_lockfiles=include_lockfiles,
            base_ref=base_ref,
        )

    if mode == "unstaged":
        return collect_unstaged_changes(
            repo_root,
            include_lockfiles=include_lockfiles,
            base_ref=base_ref,
        )

    if mode == "all":
        return (
            collect_branch_changes(
                repo_root,
                base_ref,
                include_lockfiles=include_lockfiles,
                head_ref=head_ref,
            )
            + collect_staged_changes(
                repo_root,
                include_lockfiles=include_lockfiles,
                base_ref=base_ref,
            )
            + collect_unstaged_changes(
                repo_root,
                include_lockfiles=include_lockfiles,
                base_ref=base_ref,
            )
        )

    raise GitError(f"Unknown review mode: {mode}")
