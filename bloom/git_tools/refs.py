from __future__ import annotations

import subprocess
from pathlib import Path


class GitError(RuntimeError):
    pass


def run_git(repo_root: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo_root,
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise GitError(proc.stderr.strip() or f"git {' '.join(args)} failed")
    return proc.stdout.strip()


def discover_repo_root(start: Path) -> Path:
    current = start.resolve()

    if current.is_file():
        current = current.parent

    while True:
        if (current / ".git").exists():
            return current

        if current.parent == current:
            raise GitError("Could not find a git repository root from the current path.")

        current = current.parent


def current_branch(repo_root: Path) -> str:
    return run_git(repo_root, "branch", "--show-current")


def local_branch_exists(repo_root: Path, name: str) -> bool:
    proc = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{name}"],
        cwd=repo_root,
        check=False,
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def remote_branch_exists(repo_root: Path, name: str) -> bool:
    proc = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{name}"],
        cwd=repo_root,
        check=False,
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def detect_base_ref(repo_root: Path) -> str:
    if local_branch_exists(repo_root, "main") or remote_branch_exists(repo_root, "main"):
        return "main"

    if local_branch_exists(repo_root, "master") or remote_branch_exists(repo_root, "master"):
        return "master"

    proc = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"],
        cwd=repo_root,
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode == 0:
        upstream = proc.stdout.strip()
        if upstream.startswith("origin/"):
            return upstream.removeprefix("origin/")
        return upstream

    raise GitError(
        "Could not determine a base branch automatically. Use --base to specify one explicitly."
    )


def get_merge_base(
    repo_root: Path,
    base_ref: str = "main",
    *,
    head_ref: str = "HEAD",
) -> str:
    return run_git(repo_root, "merge-base", head_ref, base_ref)
