from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


FIXTURE_REPOS_ROOT = Path(__file__).resolve().parent.parent / "fixtures" / "repos"


def fixture_repo_names() -> list[str]:
    return sorted(
        path.name
        for path in FIXTURE_REPOS_ROOT.iterdir()
        if path.is_dir()
    )


def fixture_repo_path(name: str) -> Path:
    return FIXTURE_REPOS_ROOT / name


def copy_fixture_repo(name: str, destination: Path) -> Path:
    source = fixture_repo_path(name)
    target = destination / name
    shutil.copytree(source, target)
    return target


def init_git_repo(path: Path) -> None:
    subprocess.run(["git", "init"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Bloom Tests"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "bloom-tests@example.com"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "baseline"], cwd=path, check=True, capture_output=True)
