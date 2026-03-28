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
    qualified_name: str | None = None,
    parameters: list[object] | None = None,
    return_annotation: str | None = None,
    bases: list[str] | None = None,
    visibility: str | None = None,
    is_async: bool = False,
) -> object:
    return SimpleNamespace(
        kind=kind,
        name=name,
        signature=signature,
        decorators=decorators or [],
        qualified_name=qualified_name,
        parameters=parameters or [],
        return_annotation=return_annotation,
        bases=bases or [],
        visibility=visibility,
        is_async=is_async,
    )


def make_param(
    *,
    name: str,
    annotation: str | None = None,
    default_value: str | None = None,
) -> object:
    return SimpleNamespace(
        name=name,
        annotation=annotation,
        default_value=default_value,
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
        if spec == "feature/stacked:new.py":
            return "after"
        raise AssertionError(spec)

    monkeypatch.setattr(semantic_diff_module, "git_show", fake_git_show)

    before, after = content_before_after(
        tmp_path,
        "mergebase123",
        changed,
        head_ref="feature/stacked",
    )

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


def test_diff_skeletons_uses_qualified_name_to_distinguish_same_method_names() -> None:
    old = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="run",
                qualified_name="Service.run",
                signature="def run(self): ...",
            ),
            make_item(
                kind="Function",
                name="run",
                qualified_name="Worker.run",
                signature="def run(self): ...",
            ),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="run",
                qualified_name="Service.run",
                signature="def run(self, payload): ...",
            ),
            make_item(
                kind="Function",
                name="run",
                qualified_name="Worker.run",
                signature="def run(self): ...",
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="signature_changed",
            item_kind="Function",
            name="Service.run",
            old="def run(self): ...",
            new="def run(self, payload): ...",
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


def test_diff_skeletons_detects_parameter_change() -> None:
    old = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="run",
                signature="def run(x): ...",
                parameters=[make_param(name="x")],
            ),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="run",
                signature="def run(x, y=1): ...",
                parameters=[make_param(name="x"), make_param(name="y", default_value="1")],
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="signature_changed",
            item_kind="Function",
            name="run",
            old="def run(x): ...",
            new="def run(x, y=1): ...",
        )
    ]


def test_diff_skeletons_detects_return_annotation_change() -> None:
    old = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="run",
                signature="def run(x): ...",
                return_annotation=None,
            ),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="run",
                signature="def run(x) -> int: ...",
                return_annotation="int",
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="signature_changed",
            item_kind="Function",
            name="run",
            old="def run(x): ...",
            new="def run(x) -> int: ...",
        )
    ]


def test_diff_skeletons_detects_bases_change() -> None:
    old = FakeSkeleton(
        [
            make_item(
                kind="Class",
                name="Service",
                signature="class Service(BaseA): ...",
                bases=["BaseA"],
            ),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(
                kind="Class",
                name="Service",
                signature="class Service(BaseA, BaseB): ...",
                bases=["BaseA", "BaseB"],
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="signature_changed",
            item_kind="Class",
            name="Service",
            old="class Service(BaseA): ...",
            new="class Service(BaseA, BaseB): ...",
        )
    ]


def test_diff_skeletons_detects_visibility_change() -> None:
    old = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="helper",
                signature="fn helper() { ... }",
                visibility="private",
            ),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="helper",
                signature="pub fn helper() { ... }",
                visibility="public",
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="signature_changed",
            item_kind="Function",
            name="helper",
            old="fn helper() { ... }",
            new="pub fn helper() { ... }",
        )
    ]


def test_diff_skeletons_detects_async_change() -> None:
    old = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="run",
                signature="def run(): ...",
                is_async=False,
            ),
        ]
    )
    new = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="run",
                signature="async def run(): ...",
                is_async=True,
            ),
        ]
    )

    assert _diff_skeletons(old, new) == [
        _StructuredChange(
            kind="signature_changed",
            item_kind="Function",
            name="run",
            old="def run(): ...",
            new="async def run(): ...",
        )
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


def test_to_model_change_converts_parameters_changed() -> None:
    change = _StructuredChange(
        kind="parameters_changed",
        item_kind="Function",
        name="run",
        old=("x",),
        new=("x", "y = 1"),
    )

    assert _to_model_change(change) == SemanticChange(
        kind="parameters_changed",
        item_kind="Function",
        item_name="run",
        detail="Parameters changed from `x` to `x, y = 1`.",
        old_value=("x",),
        new_value=("x", "y = 1"),
    )


def test_to_model_change_converts_async_changed() -> None:
    change = _StructuredChange(
        kind="async_changed",
        item_kind="Function",
        name="run",
        old="sync",
        new="async",
    )

    assert _to_model_change(change) == SemanticChange(
        kind="async_changed",
        item_kind="Function",
        item_name="run",
        detail="Async mode changed from `sync` to `async`.",
        old_value="sync",
        new_value="async",
    )


def test_semantic_changes_reports_deleted_file() -> None:
    changed = ChangedFile(
        path="gone.py",
        status="D",
        change_origin="committed",
    )

    assert semantic_changes(Path("."), "mergebase123", changed) == [
        SemanticChange(
            kind="file_deleted",
            item_kind="file",
            item_name="gone.py",
            detail="File deleted from committed change set.",
        )
    ]


def test_semantic_changes_includes_path_change_and_diff_results(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = ChangedFile(
        path="new.py",
        old_path="old.py",
        status="M",
        change_origin="committed",
    )

    monkeypatch.setattr(
        semantic_diff_module,
        "content_before_after",
        lambda repo_root, merge_base, changed, *, head_ref="HEAD": ("before", "after"),
    )

    before_skel = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="run",
                signature="def run(x): ...",
                parameters=[make_param(name="x")],
            )
        ]
    )
    after_skel = FakeSkeleton(
        [
            make_item(
                kind="Function",
                name="run",
                signature="def run(x, y=1): ...",
                parameters=[make_param(name="x"), make_param(name="y", default_value="1")],
            )
        ]
    )

    calls: list[tuple[str, str | None]] = []

    def fake_safe_skeleton_from_content(path: str, content: str | None):
        calls.append((path, content))
        return before_skel if content == "before" else after_skel

    monkeypatch.setattr(
        semantic_diff_module,
        "safe_skeleton_from_content",
        fake_safe_skeleton_from_content,
    )

    changes = semantic_changes(tmp_path, "mergebase123", changed, head_ref="feature/stacked")

    assert calls == [("old.py", "before"), ("new.py", "after")]
    assert changes[0] == SemanticChange(
        kind="path_changed",
        item_kind="file",
        item_name="new.py",
        detail="Path changed from `old.py` to `new.py`.",
        old_value="old.py",
        new_value="new.py",
    )
    assert any(change.kind == "signature_changed" for change in changes[1:])
    assert not any(change.kind == "parameters_changed" for change in changes[1:])


def test_semantic_changes_threads_head_ref_to_content_lookup(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.semantic_diff as semantic_diff_module

    changed = ChangedFile(
        path="bloom/app.py",
        status="M",
        change_origin="committed",
    )

    calls: list[tuple[Path, str, ChangedFile, str]] = []

    def fake_content_before_after(repo_root: Path, merge_base: str, changed_file: ChangedFile, *, head_ref: str = "HEAD"):
        calls.append((repo_root, merge_base, changed_file, head_ref))
        return "before", "after"

    monkeypatch.setattr(semantic_diff_module, "content_before_after", fake_content_before_after)
    monkeypatch.setattr(
        semantic_diff_module,
        "safe_skeleton_from_content",
        lambda path, content: FakeSkeleton([]),
    )

    semantic_changes(tmp_path, "mergebase123", changed, head_ref="feature/stacked")

    assert calls == [(tmp_path, "mergebase123", changed, "feature/stacked")]
