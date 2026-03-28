from __future__ import annotations

from pathlib import Path

import pytest

from bloom.git_tools.changes import (
    collect_branch_changes,
    collect_changes,
    collect_staged_changes,
    collect_unstaged_changes,
    hydrate,
    patch_for_origin,
)
from bloom.git_tools.refs import GitError
from bloom.models import ChangedFile


def make_changed(
    *,
    path: str,
    status: str = "M",
    patch: str | None = None,
    change_origin: str = "committed",
    old_path: str | None = None,
) -> ChangedFile:
    return ChangedFile(
        path=path,
        status=status,
        patch=patch,
        change_origin=change_origin,
        old_path=old_path,
    )


def test_patch_for_origin_committed_uses_branch_diff(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    def fake_run_git(repo_root: Path, *args: str) -> str:
        assert repo_root == tmp_path
        assert args == (
            "diff",
            "--unified=3",
            "main...feature/test",
            "--",
            "bloom/app.py",
        )
        return "committed patch"

    monkeypatch.setattr(changes_module, "run_git", fake_run_git)

    patch = patch_for_origin(
        tmp_path,
        "committed",
        "main",
        "bloom/app.py",
        head_ref="feature/test",
    )

    assert patch == "committed patch"


def test_patch_for_origin_staged_uses_cached_diff(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    def fake_run_git(repo_root: Path, *args: str) -> str:
        assert repo_root == tmp_path
        assert args == (
            "diff",
            "--cached",
            "--unified=3",
            "--",
            "bloom/app.py",
        )
        return "staged patch"

    monkeypatch.setattr(changes_module, "run_git", fake_run_git)

    patch = patch_for_origin(tmp_path, "staged", "main", "bloom/app.py")

    assert patch == "staged patch"


def test_patch_for_origin_unstaged_uses_worktree_diff(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    def fake_run_git(repo_root: Path, *args: str) -> str:
        assert repo_root == tmp_path
        assert args == (
            "diff",
            "--unified=3",
            "--",
            "bloom/app.py",
        )
        return "unstaged patch"

    monkeypatch.setattr(changes_module, "run_git", fake_run_git)

    patch = patch_for_origin(tmp_path, "unstaged", "main", "bloom/app.py")

    assert patch == "unstaged patch"


def test_patch_for_origin_raises_for_unknown_origin(tmp_path: Path) -> None:
    with pytest.raises(GitError) as exc_info:
        patch_for_origin(tmp_path, "weird", "main", "bloom/app.py")

    assert str(exc_info.value) == "Unknown change origin: weird"


def test_hydrate_adds_patch_for_non_deleted_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    files = [
        make_changed(path="bloom/app.py", status="M", change_origin="committed"),
        make_changed(path="bloom/old.py", status="D", change_origin="committed"),
        make_changed(path="bloom/cli.py", status="A", change_origin="staged"),
    ]

    def fake_patch_for_origin(
        repo_root: Path,
        origin: str,
        base_ref: str,
        path: str,
        *,
        head_ref: str = "HEAD",
    ) -> str:
        assert repo_root == tmp_path
        assert base_ref == "main"
        assert head_ref == "feature/test"
        return f"patch:{origin}:{path}"

    monkeypatch.setattr(changes_module, "patch_for_origin", fake_patch_for_origin)

    hydrated = hydrate(tmp_path, "main", files, head_ref="feature/test")

    assert len(hydrated) == 3

    assert hydrated[0].path == "bloom/app.py"
    assert hydrated[0].patch == "patch:committed:bloom/app.py"

    assert hydrated[1].path == "bloom/old.py"
    assert hydrated[1].status == "D"
    assert hydrated[1].patch is None

    assert hydrated[2].path == "bloom/cli.py"
    assert hydrated[2].patch == "patch:staged:bloom/cli.py"


def test_hydrate_preserves_old_path_and_change_origin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    files = [
        make_changed(
            path="new.py",
            status="R100",
            change_origin="unstaged",
            old_path="old.py",
        )
    ]

    monkeypatch.setattr(
        changes_module,
        "patch_for_origin",
        lambda repo_root, origin, base_ref, path, **kwargs: "rename patch",
    )

    hydrated = hydrate(tmp_path, "main", files)

    assert len(hydrated) == 1
    assert hydrated[0].path == "new.py"
    assert hydrated[0].old_path == "old.py"
    assert hydrated[0].change_origin == "unstaged"
    assert hydrated[0].patch == "rename patch"


def test_collect_branch_changes_parses_and_hydrates(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    def fake_run_git(repo_root: Path, *args: str) -> str:
        assert repo_root == tmp_path
        assert args == ("diff", "--name-status", "main...feature/test")
        return "M\tbloom/app.py"

    def fake_parse_name_status(output: str, origin: str, include_lockfiles: bool):
        assert output == "M\tbloom/app.py"
        assert origin == "committed"
        assert include_lockfiles is True
        return [make_changed(path="bloom/app.py", change_origin="committed")]

    def fake_hydrate(
        repo_root: Path,
        base_ref: str,
        files: list[ChangedFile],
        *,
        head_ref: str = "HEAD",
    ):
        assert repo_root == tmp_path
        assert base_ref == "main"
        assert head_ref == "feature/test"
        assert len(files) == 1
        return [make_changed(path="bloom/app.py", patch="hydrated", change_origin="committed")]

    monkeypatch.setattr(changes_module, "run_git", fake_run_git)
    monkeypatch.setattr(changes_module, "parse_name_status", fake_parse_name_status)
    monkeypatch.setattr(changes_module, "hydrate", fake_hydrate)

    result = collect_branch_changes(tmp_path, "main", include_lockfiles=True, head_ref="feature/test")

    assert len(result) == 1
    assert result[0].patch == "hydrated"


def test_collect_staged_changes_parses_and_hydrates(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    def fake_run_git(repo_root: Path, *args: str) -> str:
        assert repo_root == tmp_path
        assert args == ("diff", "--cached", "--name-status")
        return "A\tbloom/providers/factory.py"

    def fake_parse_name_status(output: str, origin: str, include_lockfiles: bool):
        assert output == "A\tbloom/providers/factory.py"
        assert origin == "staged"
        assert include_lockfiles is False
        return [make_changed(path="bloom/providers/factory.py", change_origin="staged")]

    def fake_hydrate(repo_root: Path, base_ref: str, files: list[ChangedFile]):
        assert base_ref == "develop"
        return [make_changed(path="bloom/providers/factory.py", patch="hydrated", change_origin="staged")]

    monkeypatch.setattr(changes_module, "run_git", fake_run_git)
    monkeypatch.setattr(changes_module, "parse_name_status", fake_parse_name_status)
    monkeypatch.setattr(changes_module, "hydrate", fake_hydrate)

    result = collect_staged_changes(tmp_path, include_lockfiles=False, base_ref="develop")

    assert len(result) == 1
    assert result[0].patch == "hydrated"


def test_collect_unstaged_changes_parses_and_hydrates(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    def fake_run_git(repo_root: Path, *args: str) -> str:
        assert repo_root == tmp_path
        assert args == ("diff", "--name-status")
        return "M\tbloom/cli.py"

    def fake_parse_name_status(output: str, origin: str, include_lockfiles: bool):
        assert output == "M\tbloom/cli.py"
        assert origin == "unstaged"
        assert include_lockfiles is True
        return [make_changed(path="bloom/cli.py", change_origin="unstaged")]

    def fake_hydrate(repo_root: Path, base_ref: str, files: list[ChangedFile]):
        assert base_ref == "main"
        return [make_changed(path="bloom/cli.py", patch="hydrated", change_origin="unstaged")]

    monkeypatch.setattr(changes_module, "run_git", fake_run_git)
    monkeypatch.setattr(changes_module, "parse_name_status", fake_parse_name_status)
    monkeypatch.setattr(changes_module, "hydrate", fake_hydrate)

    result = collect_unstaged_changes(tmp_path, include_lockfiles=True, base_ref="main")

    assert len(result) == 1
    assert result[0].patch == "hydrated"


def test_collect_changes_dispatches_branch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    expected = [make_changed(path="branch.py", change_origin="committed")]

    monkeypatch.setattr(
        changes_module,
        "collect_branch_changes",
        lambda repo_root, base_ref, include_lockfiles, head_ref="HEAD": expected,
    )

    result = collect_changes(
        tmp_path,
        mode="branch",
        base_ref="main",
        head_ref="feature/test",
        include_lockfiles=True,
    )

    assert result == expected


def test_collect_changes_dispatches_staged(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    expected = [make_changed(path="staged.py", change_origin="staged")]

    monkeypatch.setattr(
        changes_module,
        "collect_staged_changes",
        lambda repo_root, include_lockfiles, base_ref: expected,
    )

    result = collect_changes(
        tmp_path,
        mode="staged",
        base_ref="main",
        include_lockfiles=False,
    )

    assert result == expected


def test_collect_changes_dispatches_unstaged(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    expected = [make_changed(path="unstaged.py", change_origin="unstaged")]

    monkeypatch.setattr(
        changes_module,
        "collect_unstaged_changes",
        lambda repo_root, include_lockfiles, base_ref: expected,
    )

    result = collect_changes(
        tmp_path,
        mode="unstaged",
        base_ref="main",
        include_lockfiles=False,
    )

    assert result == expected


def test_collect_changes_combines_all_modes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    branch = [make_changed(path="branch.py", change_origin="committed")]
    staged = [make_changed(path="staged.py", change_origin="staged")]
    unstaged = [make_changed(path="unstaged.py", change_origin="unstaged")]

    monkeypatch.setattr(
        changes_module,
        "collect_branch_changes",
        lambda repo_root, base_ref, include_lockfiles, head_ref="HEAD": branch,
    )
    monkeypatch.setattr(
        changes_module,
        "collect_staged_changes",
        lambda repo_root, include_lockfiles, base_ref: staged,
    )
    monkeypatch.setattr(
        changes_module,
        "collect_unstaged_changes",
        lambda repo_root, include_lockfiles, base_ref: unstaged,
    )

    result = collect_changes(
        tmp_path,
        mode="all",
        base_ref="main",
        head_ref="feature/test",
        include_lockfiles=True,
    )

    assert result == branch + staged + unstaged


def test_collect_changes_raises_for_unknown_mode(tmp_path: Path) -> None:
    with pytest.raises(GitError) as exc_info:
        collect_changes(
            tmp_path,
            mode="weird",
            base_ref="main",
            include_lockfiles=False,
        )

    assert str(exc_info.value) == "Unknown review mode: weird"


def test_collect_changes_dispatches_ref(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.git_tools.changes as changes_module

    expected = [make_changed(path="ref.py", change_origin="committed")]

    def fake_collect_branch_changes(repo_root, base_ref, include_lockfiles, head_ref="HEAD"):
        assert repo_root == tmp_path
        assert base_ref == "main"
        assert include_lockfiles is False
        assert head_ref == "feature/test"
        return expected

    monkeypatch.setattr(changes_module, "collect_branch_changes", fake_collect_branch_changes)

    result = collect_changes(
        tmp_path,
        mode="ref",
        base_ref="main",
        head_ref="feature/test",
        include_lockfiles=False,
    )

    assert result == expected


def test_collect_changes_all_threads_head_ref_to_branch_collection(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.git_tools.changes as changes_module

    branch = [make_changed(path="branch.py", change_origin="committed")]
    staged = [make_changed(path="staged.py", change_origin="staged")]
    unstaged = [make_changed(path="unstaged.py", change_origin="unstaged")]

    branch_calls: list[tuple[Path, str, bool, str]] = []

    def fake_collect_branch_changes(repo_root, base_ref, include_lockfiles, head_ref="HEAD"):
        branch_calls.append((repo_root, base_ref, include_lockfiles, head_ref))
        return branch

    monkeypatch.setattr(changes_module, "collect_branch_changes", fake_collect_branch_changes)
    monkeypatch.setattr(
        changes_module,
        "collect_staged_changes",
        lambda repo_root, include_lockfiles, base_ref: staged,
    )
    monkeypatch.setattr(
        changes_module,
        "collect_unstaged_changes",
        lambda repo_root, include_lockfiles, base_ref: unstaged,
    )

    result = collect_changes(
        tmp_path,
        mode="all",
        base_ref="main",
        head_ref="feature/stacked",
        include_lockfiles=True,
    )

    assert result == branch + staged + unstaged
    assert branch_calls == [(tmp_path, "main", True, "feature/stacked")]
