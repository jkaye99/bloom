from __future__ import annotations

from bloom.memory_policy import should_update_memory
from bloom.models import ChangedFile


def _changed(path: str = "bloom/app.py") -> ChangedFile:
    return ChangedFile(path=path, status="M", patch="@@ patch", change_origin="committed")


def test_should_update_memory_returns_full_for_branch_and_ref_modes() -> None:
    changed_files = [_changed()]

    assert should_update_memory("branch", changed_files) == "full"
    assert should_update_memory("ref", changed_files) == "full"


def test_should_update_memory_returns_hotspots_only_for_local_wip_modes() -> None:
    changed_files = [_changed()]

    assert should_update_memory("all", changed_files) == "hotspots_only"
    assert should_update_memory("staged", changed_files) == "hotspots_only"
    assert should_update_memory("unstaged", changed_files) == "hotspots_only"


def test_should_update_memory_returns_skip_when_no_changed_files() -> None:
    assert should_update_memory("branch", []) == "skip"
