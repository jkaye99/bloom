from __future__ import annotations

from pathlib import Path

import pytest

from bloom.analysis.semantic_diff import (
    content_before_after,
    git_show,
    semantic_changes,
)
from bloom.models import ChangedFile


def make_changed(
    *,
    path: str,
    status: str = "M",
    change_origin: str = "committed",
    old_path: str | None = None,
) -> ChangedFile:
    return ChangedFile(
        path=path,
        status=status,
        patch=None,
        change_origin=change_origin,
        old_path=old_path,
    )


class FakeCompletedProcess:
    def __init__(self, *, returncode: int, stdout: str) -> None:
        self.returncode = returncode
        self.stdout = stdout


def test_git_show_returns_stdout_on_success(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    def fake_run(cmd, cwd, capture_output, text, check):
        assert cmd == ["git", "show", "HEAD:file.py"]
        assert cwd == tmp_path
        assert capture_output is True
        assert text is True
        assert check is False
        return FakeCompletedProcess(returncode=0, stdout="file contents")

    monkeypatch.setattr(semantic_diff_module.subprocess, "run", fake_run)

    result = git_show(tmp_path, "HEAD:file.py")

    assert result == "file contents"


def test_git_show_returns_none_on_failure(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    def fake_run(cmd, cwd, capture_output, text, check):
        return FakeCompletedProcess(returncode=1, stdout="error")

    monkeypatch.setattr(semantic_diff_module.subprocess, "run", fake_run)

    result = git_show(tmp_path, "HEAD:file.py")

    assert result is None


def test_content_before_after_for_committed_modified_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = make_changed(path="new.py", status="M", change_origin="committed", old_path="old.py")

    calls: list[str] = []

    def fake_git_show(repo_root: Path, spec: str) -> str | None:
        calls.append(spec)
        return {
            "base123:old.py": "before",
            "HEAD:new.py": "after",
        }.get(spec)

    monkeypatch.setattr(semantic_diff_module, "git_show", fake_git_show)

    before, after = content_before_after(tmp_path, "base123", changed)

    assert before == "before"
    assert after == "after"
    assert calls == ["base123:old.py", "HEAD:new.py"]


def test_content_before_after_for_committed_deleted_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = make_changed(path="gone.py", status="D", change_origin="committed")

    calls: list[str] = []

    def fake_git_show(repo_root: Path, spec: str) -> str | None:
        calls.append(spec)
        return "before"

    monkeypatch.setattr(semantic_diff_module, "git_show", fake_git_show)

    before, after = content_before_after(tmp_path, "base123", changed)

    assert before == "before"
    assert after is None
    assert calls == ["base123:gone.py"]


def test_content_before_after_for_staged_modified_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = make_changed(path="new.py", status="M", change_origin="staged", old_path="old.py")

    calls: list[str] = []

    def fake_git_show(repo_root: Path, spec: str) -> str | None:
        calls.append(spec)
        return {
            "HEAD:old.py": "before",
            ":new.py": "after",
        }.get(spec)

    monkeypatch.setattr(semantic_diff_module, "git_show", fake_git_show)

    before, after = content_before_after(tmp_path, "unused", changed)

    assert before == "before"
    assert after == "after"
    assert calls == ["HEAD:old.py", ":new.py"]


def test_content_before_after_for_staged_deleted_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = make_changed(path="gone.py", status="D", change_origin="staged")

    calls: list[str] = []

    def fake_git_show(repo_root: Path, spec: str) -> str | None:
        calls.append(spec)
        return "before"

    monkeypatch.setattr(semantic_diff_module, "git_show", fake_git_show)

    before, after = content_before_after(tmp_path, "unused", changed)

    assert before == "before"
    assert after is None
    assert calls == ["HEAD:gone.py"]


def test_content_before_after_for_unstaged_modified_file_reads_worktree(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    file_path = tmp_path / "worktree.py"
    file_path.write_text("after", encoding="utf-8")

    changed = make_changed(path="worktree.py", status="M", change_origin="unstaged")

    calls: list[str] = []

    def fake_git_show(repo_root: Path, spec: str) -> str | None:
        calls.append(spec)
        return "before"

    monkeypatch.setattr(semantic_diff_module, "git_show", fake_git_show)

    before, after = content_before_after(tmp_path, "unused", changed)

    assert before == "before"
    assert after == "after"
    assert calls == [":worktree.py"]


def test_content_before_after_for_unstaged_missing_worktree_file_returns_none_after(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = make_changed(path="missing.py", status="M", change_origin="unstaged")

    def fake_git_show(repo_root: Path, spec: str) -> str | None:
        return "before"

    monkeypatch.setattr(semantic_diff_module, "git_show", fake_git_show)

    before, after = content_before_after(tmp_path, "unused", changed)

    assert before == "before"
    assert after is None


def test_content_before_after_for_unstaged_deleted_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = make_changed(path="gone.py", status="D", change_origin="unstaged")

    calls: list[str] = []

    def fake_git_show(repo_root: Path, spec: str) -> str | None:
        calls.append(spec)
        return "before"

    monkeypatch.setattr(semantic_diff_module, "git_show", fake_git_show)

    before, after = content_before_after(tmp_path, "unused", changed)

    assert before == "before"
    assert after is None
    assert calls == [":gone.py"]


def test_content_before_after_returns_none_none_for_unknown_origin(tmp_path: Path) -> None:
    changed = make_changed(path="x.py", status="M", change_origin="weird")

    before, after = content_before_after(tmp_path, "unused", changed)

    assert before is None
    assert after is None


def test_semantic_changes_returns_file_deleted_for_deleted_status(tmp_path: Path) -> None:
    changed = make_changed(path="gone.py", status="D", change_origin="committed")

    changes = semantic_changes(tmp_path, "base123", changed)

    assert len(changes) == 1
    assert changes[0].kind == "file_deleted"
    assert changes[0].item_name == "gone.py"
    assert "File deleted from committed change set." == changes[0].detail


def test_semantic_changes_detects_path_added_removed_and_signature_changes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = make_changed(
        path="new.py",
        old_path="old.py",
        status="M",
        change_origin="committed",
    )

    monkeypatch.setattr(
        semantic_diff_module,
        "content_before_after",
        lambda repo_root, merge_base, changed_file: ("before content", "after content"),
    )

    class FakeSkeleton:
        def __init__(self, items):
            self.items = items

    before_skel = FakeSkeleton(
        items=[
            object(),
        ]
    )
    after_skel = FakeSkeleton(
        items=[
            object(),
        ]
    )

    def fake_safe_skeleton_from_content(path: str, content: str | None):
        if path == "old.py":
            return before_skel
        if path == "new.py":
            return after_skel
        return None

    def fake_item_map(skel):
        if skel is before_skel:
            return {
                ("Function", "removed_fn"): "fn removed_fn()",
                ("Function", "same_fn"): "fn same_fn(old)",
            }
        if skel is after_skel:
            return {
                ("Function", "added_fn"): "fn added_fn()",
                ("Function", "same_fn"): "fn same_fn(new)",
            }
        return {}

    monkeypatch.setattr(
        semantic_diff_module,
        "safe_skeleton_from_content",
        fake_safe_skeleton_from_content,
    )
    monkeypatch.setattr(semantic_diff_module, "item_map", fake_item_map)

    changes = semantic_changes(tmp_path, "base123", changed)

    assert [(c.kind, c.item_name) for c in changes] == [
        ("path_changed", "new.py"),
        ("item_added", "added_fn"),
        ("item_removed", "removed_fn"),
        ("signature_changed", "same_fn"),
    ]

    assert changes[0].detail == "Path changed from `old.py` to `new.py`."
    assert changes[1].detail == "New Function added."
    assert changes[2].detail == "Existing Function removed."
    assert changes[3].detail == "Signature changed from `fn same_fn(old)` to `fn same_fn(new)`."


def test_semantic_changes_returns_empty_when_no_structural_changes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = make_changed(path="same.py", status="M", change_origin="committed")

    monkeypatch.setattr(
        semantic_diff_module,
        "content_before_after",
        lambda repo_root, merge_base, changed_file: ("before", "after"),
    )
    monkeypatch.setattr(
        semantic_diff_module,
        "safe_skeleton_from_content",
        lambda path, content: object(),
    )
    monkeypatch.setattr(
        semantic_diff_module,
        "item_map",
        lambda skel: {("Function", "same"): "fn same()"},
    )

    changes = semantic_changes(tmp_path, "base123", changed)

    assert changes == []


def test_semantic_changes_handles_missing_skeletons_as_empty_maps(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = make_changed(path="new_only.py", status="M", change_origin="committed")

    monkeypatch.setattr(
        semantic_diff_module,
        "content_before_after",
        lambda repo_root, merge_base, changed_file: (None, "after"),
    )

    def fake_safe_skeleton_from_content(path: str, content: str | None):
        if content is None:
            return None
        return object()

    def fake_item_map(skel):
        if skel is None:
            return {}
        return {("Function", "only_after"): "fn only_after()"}

    monkeypatch.setattr(
        semantic_diff_module,
        "safe_skeleton_from_content",
        fake_safe_skeleton_from_content,
    )
    monkeypatch.setattr(semantic_diff_module, "item_map", fake_item_map)

    changes = semantic_changes(tmp_path, "base123", changed)

    assert len(changes) == 1
    assert changes[0].kind == "item_added"
    assert changes[0].item_name == "only_after"
    assert changes[0].detail == "New Function added."
