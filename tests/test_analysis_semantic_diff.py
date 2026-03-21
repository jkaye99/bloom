from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from bloom.analysis.semantic_diff import (
    _StructuredChange,
    _diff_skeletons,
    _to_model_change,
    content_before_after,
    git_show,
    semantic_changes,
)
from bloom.models import ChangedFile, SemanticChange


class FakeSkeleton:
    def __init__(self, items: list[object] | None = None) -> None:
        self.items = items or []


def make_item(
    *,
    kind: str,
    name: str,
    signature: str,
    decorators: list[str] | None = None,
) -> object:
    return SimpleNamespace(
        kind=kind,
        name=name,
        signature=signature,
        decorators=decorators or [],
    )


def test_git_show_returns_stdout_on_success(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    class Result:
        returncode = 0
        stdout = "content"

    def fake_run(cmd, cwd, capture_output, text, check):
        assert cmd == ["git", "show", "HEAD:file.py"]
        assert cwd == tmp_path
        assert capture_output is True
        assert text is True
        assert check is False
        return Result()

    monkeypatch.setattr(semantic_diff_module.subprocess, "run", fake_run)

    assert git_show(tmp_path, "HEAD:file.py") == "content"


def test_git_show_returns_none_on_failure(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    class Result:
        returncode = 1
        stdout = ""

    monkeypatch.setattr(
        semantic_diff_module.subprocess,
        "run",
        lambda *args, **kwargs: Result(),
    )

    assert git_show(tmp_path, "HEAD:file.py") is None


def test_content_before_after_for_committed_change(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = ChangedFile(
        path="new.py",
        old_path="old.py",
        status="M",
        change_origin="committed",
    )

    def fake_git_show(repo_root: Path, spec: str) -> str | None:
        assert repo_root == tmp_path
        if spec == "mergebase123:old.py":
            return "before"
        if spec == "HEAD:new.py":
            return "after"
        raise AssertionError(spec)

    monkeypatch.setattr(semantic_diff_module, "git_show", fake_git_show)

    before, after = content_before_after(tmp_path, "mergebase123", changed)

    assert before == "before"
    assert after == "after"


def test_content_before_after_for_staged_deletion(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = ChangedFile(
        path="gone.py",
        status="D",
        change_origin="staged",
    )

    def fake_git_show(repo_root: Path, spec: str) -> str | None:
        assert spec == "HEAD:gone.py"
        return "before"

    monkeypatch.setattr(semantic_diff_module, "git_show", fake_git_show)

    before, after = content_before_after(tmp_path, "mergebase123", changed)

    assert before == "before"
    assert after is None


def test_content_before_after_for_unstaged_change_reads_worktree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = ChangedFile(
        path="file.py",
        status="M",
        change_origin="unstaged",
    )

    file_path = tmp_path / "file.py"
    file_path.write_text("after", encoding="utf-8")

    def fake_git_show(repo_root: Path, spec: str) -> str | None:
        assert spec == ":file.py"
        return "before"

    monkeypatch.setattr(semantic_diff_module, "git_show", fake_git_show)

    before, after = content_before_after(tmp_path, "mergebase123", changed)

    assert before == "before"
    assert after == "after"


def test_diff_skeletons_returns_empty_for_identical_inputs() -> None:
    skel = FakeSkeleton(
        [
            make_item(kind="Function", name="run", signature="def run(): ..."),
        ]
    )

    assert _diff_skeletons(skel, skel) == []


def test_diff_skeletons_detects_item_added() -> None:
    old = FakeSkeleton([])
    new = FakeSkeleton(
        [
            make_item(kind="Function", name="run", signature="def run(): ..."),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="item_added",
            item_kind="Function",
            name="run",
            old=None,
            new="def run(): ...",
        )
    ]


def test_diff_skeletons_detects_item_removed() -> None:
    old = FakeSkeleton(
        [
            make_item(kind="Function", name="run", signature="def run(): ..."),
        ]
    )
    new = FakeSkeleton([])

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="item_removed",
            item_kind="Function",
            name="run",
            old="def run(): ...",
            new=None,
        )
    ]


def test_diff_skeletons_detects_signature_changed() -> None:
    old = FakeSkeleton(
        [
            make_item(kind="Function", name="run", signature="def run(): ..."),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(kind="Function", name="run", signature="def run(x): ..."),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="signature_changed",
            item_kind="Function",
            name="run",
            old="def run(): ...",
            new="def run(x): ...",
        )
    ]


def test_diff_skeletons_detects_decorator_added_without_signature_change() -> None:
    old = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(): ...",
                decorators=[],
            ),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(): ...",
                decorators=["@login_required"],
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="decorator_added",
            item_kind="Function",
            name="endpoint",
            old=(),
            new=("@login_required",),
        )
    ]


def test_diff_skeletons_detects_decorator_removed_without_signature_change() -> None:
    old = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(): ...",
                decorators=["@login_required"],
            ),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(): ...",
                decorators=[],
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="decorator_removed",
            item_kind="Function",
            name="endpoint",
            old=("@login_required",),
            new=(),
        )
    ]


def test_diff_skeletons_detects_decorator_changed() -> None:
    old = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(): ...",
                decorators=["@cached(ttl=30)"],
            ),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(): ...",
                decorators=["@cached(ttl=60)"],
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="decorator_changed",
            item_kind="Function",
            name="endpoint",
            old=("@cached(ttl=30)",),
            new=("@cached(ttl=60)",),
        )
    ]


def test_diff_skeletons_reports_signature_and_decorator_changes_together() -> None:
    old = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(): ...",
                decorators=["@cached(ttl=30)"],
            ),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(user_id): ...",
                decorators=["@login_required"],
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="signature_changed",
            item_kind="Function",
            name="endpoint",
            old="def endpoint(): ...",
            new="def endpoint(user_id): ...",
        ),
        _StructuredChange(
            kind="decorator_changed",
            item_kind="Function",
            name="endpoint",
            old=("@cached(ttl=30)",),
            new=("@login_required",),
        ),
    ]


def test_diff_skeletons_does_not_double_report_decorators_for_new_item() -> None:
    old = FakeSkeleton([])
    new = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(): ...",
                decorators=["@login_required"],
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="item_added",
            item_kind="Function",
            name="endpoint",
            old=None,
            new="def endpoint(): ...",
        )
    ]


def test_diff_skeletons_does_not_double_report_decorators_for_removed_item() -> None:
    old = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(): ...",
                decorators=["@login_required"],
            ),
        ]
    )
    new = FakeSkeleton([])

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="item_removed",
            item_kind="Function",
            name="endpoint",
            old="def endpoint(): ...",
            new=None,
        )
    ]


def test_diff_skeletons_renamed_function_with_new_decorator_reports_only_add_and_remove() -> None:
    # Function renamed old_name -> new_name, and new_name has a decorator.
    # Should report item_removed + item_added only — the decorator on the
    # new item must NOT produce a spurious decorator_added change.
    old = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="old_name",
                signature="def old_name(): ...",
                decorators=[],
            ),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="new_name",
                signature="def new_name(): ...",
                decorators=["@login_required"],
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="item_added",
            item_kind="Function",
            name="new_name",
            old=None,
            new="def new_name(): ...",
        ),
        _StructuredChange(
            kind="item_removed",
            item_kind="Function",
            name="old_name",
            old="def old_name(): ...",
            new=None,
        ),
    ]


def test_diff_skeletons_file_rename_with_same_function_gaining_decorator() -> None:
    # File is renamed (handled upstream via old_path/path on ChangedFile),
    # but the function name is preserved and gains a decorator.
    # _diff_skeletons sees the same item key in both skeletons, so
    # the decorator change should be reported normally.
    old = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(): ...",
                decorators=[],
            ),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(): ...",
                decorators=["@login_required"],
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="decorator_added",
            item_kind="Function",
            name="endpoint",
            old=(),
            new=("@login_required",),
        )
    ]


def test_to_model_change_converts_item_added() -> None:
    change = _StructuredChange(
        kind="item_added",
        item_kind="Function",
        name="run",
        new="def run(): ...",
    )

    assert _to_model_change(change) == SemanticChange(
        kind="item_added",
        item_kind="Function",
        item_name="run",
        detail="New Function added.",
        new_value="def run(): ...",
    )


def test_to_model_change_converts_signature_changed() -> None:
    change = _StructuredChange(
        kind="signature_changed",
        item_kind="Function",
        name="run",
        old="def run(): ...",
        new="def run(x): ...",
    )

    assert _to_model_change(change) == SemanticChange(
        kind="signature_changed",
        item_kind="Function",
        item_name="run",
        detail="Signature changed from `def run(): ...` to `def run(x): ...`.",
        old_value="def run(): ...",
        new_value="def run(x): ...",
    )


def test_to_model_change_converts_decorator_added() -> None:
    change = _StructuredChange(
        kind="decorator_added",
        item_kind="Function",
        name="endpoint",
        new=("@login_required",),
    )

    assert _to_model_change(change) == SemanticChange(
        kind="decorator_added",
        item_kind="Function",
        item_name="endpoint",
        detail="Decorators added: `@login_required`.",
        new_value=("@login_required",),
    )


def test_to_model_change_converts_decorator_removed() -> None:
    change = _StructuredChange(
        kind="decorator_removed",
        item_kind="Function",
        name="endpoint",
        old=("@login_required",),
    )

    assert _to_model_change(change) == SemanticChange(
        kind="decorator_removed",
        item_kind="Function",
        item_name="endpoint",
        detail="Decorators removed: `@login_required`.",
        old_value=("@login_required",),
    )


def test_to_model_change_converts_decorator_changed() -> None:
    change = _StructuredChange(
        kind="decorator_changed",
        item_kind="Function",
        name="endpoint",
        old=("@cached(ttl=30)",),
        new=("@login_required",),
    )

    assert _to_model_change(change) == SemanticChange(
        kind="decorator_changed",
        item_kind="Function",
        item_name="endpoint",
        detail="Decorators changed from `@cached(ttl=30)` to `@login_required`.",
        old_value=("@cached(ttl=30)",),
        new_value=("@login_required",),
    )


def test_semantic_changes_returns_file_deleted_for_deleted_file(tmp_path: Path) -> None:
    changed = ChangedFile(
        path="gone.py",
        status="D",
        change_origin="committed",
    )

    changes = semantic_changes(tmp_path, "mergebase123", changed)

    assert changes == [
        SemanticChange(
            kind="file_deleted",
            item_kind="file",
            item_name="gone.py",
            detail="File deleted from committed change set.",
        )
    ]


def test_semantic_changes_reports_path_changed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = ChangedFile(
        path="new.py",
        old_path="old.py",
        status="R",
        change_origin="committed",
    )

    monkeypatch.setattr(
        semantic_diff_module,
        "content_before_after",
        lambda repo_root, merge_base, changed: ("", ""),
    )
    monkeypatch.setattr(
        semantic_diff_module,
        "safe_skeleton_from_content",
        lambda path, content: FakeSkeleton([]),
    )

    changes = semantic_changes(tmp_path, "mergebase123", changed)

    assert changes == [
        SemanticChange(
            kind="path_changed",
            item_kind="file",
            item_name="new.py",
            detail="Path changed from `old.py` to `new.py`.",
            old_value="old.py",
            new_value="new.py",
        )
    ]


def test_semantic_changes_reports_signature_and_decorator_changes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = ChangedFile(
        path="api.py",
        status="M",
        change_origin="committed",
    )

    old_skel = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(): ...",
                decorators=["@cached(ttl=30)"],
            ),
        ]
    )
    new_skel = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="endpoint",
                signature="def endpoint(user_id): ...",
                decorators=["@login_required"],
            ),
        ]
    )

    monkeypatch.setattr(
        semantic_diff_module,
        "content_before_after",
        lambda repo_root, merge_base, changed: ("before", "after"),
    )

    calls: list[tuple[str, str | None]] = []

    def fake_safe_skeleton_from_content(path: str, content: str | None):
        calls.append((path, content))
        if content == "before":
            return old_skel
        if content == "after":
            return new_skel
        raise AssertionError(content)

    monkeypatch.setattr(
        semantic_diff_module,
        "safe_skeleton_from_content",
        fake_safe_skeleton_from_content,
    )

    changes = semantic_changes(tmp_path, "mergebase123", changed)

    assert calls == [("api.py", "before"), ("api.py", "after")]
    assert changes == [
        SemanticChange(
            kind="signature_changed",
            item_kind="Function",
            item_name="endpoint",
            detail="Signature changed from `def endpoint(): ...` to `def endpoint(user_id): ...`.",
            old_value="def endpoint(): ...",
            new_value="def endpoint(user_id): ...",
        ),
        SemanticChange(
            kind="decorator_changed",
            item_kind="Function",
            item_name="endpoint",
            detail="Decorators changed from `@cached(ttl=30)` to `@login_required`.",
            old_value=("@cached(ttl=30)",),
            new_value=("@login_required",),
        ),
    ]
