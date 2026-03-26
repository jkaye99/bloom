from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from bloom.analysis.skeletons import (
    item_decorator_map,
    item_identity,
    item_map,
    read_file,
    render_skeleton_compact,
    render_skeleton_prompt,
    safe_skeleton_from_content,
    skeleton_status_name,
    status_notes_for_skeleton,
)


class FakeSkeleton:
    def __init__(
        self,
        *,
        is_skeletonized: bool,
        status: str | None = None,
        path: str = "file.py",
        items: list[object] | None = None,
    ) -> None:
        self.is_skeletonized = is_skeletonized
        self.status = status
        self.path = path
        self.items = items or []


def test_read_file_reads_text_with_replacement(tmp_path: Path) -> None:
    path = tmp_path / "bad.txt"
    path.write_bytes(b"hello\xffworld")

    text = read_file(path)

    assert "hello" in text
    assert "world" in text
    assert "\ufffd" in text


def test_skeleton_status_name_returns_none_for_none() -> None:
    assert skeleton_status_name(None) is None


def test_skeleton_status_name_reads_stringified_status() -> None:
    skel = FakeSkeleton(is_skeletonized=False, status="ParseFailed")
    assert skeleton_status_name(skel) == "ParseFailed"


def test_status_notes_for_skeleton_returns_empty_for_skeletonized() -> None:
    skel = FakeSkeleton(is_skeletonized=True, status="Skeletonized")
    assert status_notes_for_skeleton(skel) == []


def test_status_notes_for_skeleton_returns_specific_messages() -> None:
    assert status_notes_for_skeleton(
        FakeSkeleton(is_skeletonized=False, status="Unsupported")
    ) == ["Unsupported skeleton"]
    assert status_notes_for_skeleton(
        FakeSkeleton(is_skeletonized=False, status="ParseFailed")
    ) == ["Skeleton parse failed"]
    assert status_notes_for_skeleton(
        FakeSkeleton(is_skeletonized=False, status="NoItems")
    ) == ["No structural items found"]


def test_safe_skeleton_from_content_returns_none_for_none_content() -> None:
    result = safe_skeleton_from_content("file.py", None)
    assert result is None


def test_safe_skeleton_from_content_returns_skeleton_when_supported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bloom.analysis.skeletons as skeletons_module

    fake = FakeSkeleton(is_skeletonized=True, status="Skeletonized")

    def fake_skeletonize(path: str, content: str) -> FakeSkeleton:
        assert path == "file.py"
        assert content == "print('hi')"
        return fake

    monkeypatch.setattr(skeletons_module.lorekeeper_adapter, "skeletonize", fake_skeletonize)

    result = safe_skeleton_from_content("file.py", "print('hi')")
    assert result is fake


def test_safe_skeleton_from_content_preserves_non_skeletonized_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bloom.analysis.skeletons as skeletons_module

    fake = FakeSkeleton(is_skeletonized=False, status="Unsupported")

    def fake_skeletonize(path: str, content: str) -> FakeSkeleton:
        return fake

    monkeypatch.setattr(skeletons_module.lorekeeper_adapter, "skeletonize", fake_skeletonize)

    result = safe_skeleton_from_content("file.py", "print('hi')")
    assert result is fake


def test_safe_skeleton_from_content_returns_none_on_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bloom.analysis.skeletons as skeletons_module

    def fake_skeletonize(path: str, content: str):
        raise RuntimeError("boom")

    monkeypatch.setattr(skeletons_module.lorekeeper_adapter, "skeletonize", fake_skeletonize)

    result = safe_skeleton_from_content("file.py", "print('hi')")
    assert result is None


def test_render_skeleton_prompt_formats_methods() -> None:
    skel = FakeSkeleton(
        is_skeletonized=True,
        status="Skeletonized",
        path="service.py",
        items=[
            SimpleNamespace(
                kind="Class",
                name="Service",
                signature="class Service(Base): ...",
                methods=["def run(self): ...", "def stop(self): ..."],
            ),
            SimpleNamespace(
                kind="Function",
                name="helper",
                signature="def helper(): ...",
                methods=[],
            ),
        ],
    )

    rendered = render_skeleton_prompt(skel)

    assert rendered == (
        "// [SKETCH] Architectural skeleton of service.py (implementation hidden)\n"
        "class Service(Base): ...:\n"
        "    def run(self): ...\n"
        "    def stop(self): ...\n"
        "def helper(): ...\n"
    )


def test_render_skeleton_compact_groups_by_kind() -> None:
    skel = FakeSkeleton(
        is_skeletonized=True,
        status="Skeletonized",
        path="service.py",
        items=[
            SimpleNamespace(kind="Function", name="run", signature="def run(): ...", methods=[]),
            SimpleNamespace(kind="Class", name="Service", signature="class Service: ...", methods=[]),
            SimpleNamespace(kind="Function", name="helper", signature="def helper(): ...", methods=[]),
        ],
    )

    rendered = render_skeleton_compact(skel)

    assert rendered == (
        "// [COMPACT] service.py\n"
        "//   class:   Service\n"
        "//   fn:      run, helper\n"
    )


def test_item_identity_prefers_qualified_name_when_available() -> None:
    item = SimpleNamespace(kind="Function", name="run", qualified_name="Service.run")
    assert item_identity(item) == ("Function", "Service.run")


def test_item_map_returns_empty_dict_for_none() -> None:
    assert item_map(None) == {}


def test_item_map_returns_kind_name_to_signature_mapping() -> None:
    skel = FakeSkeleton(
        is_skeletonized=True,
        status="Skeletonized",
        items=[
            SimpleNamespace(kind="Function", name="run", qualified_name=None, signature="fn run()"),
            SimpleNamespace(kind="Class", name="Config", qualified_name=None, signature="class Config: ..."),
        ],
    )

    mapping = item_map(skel)

    assert mapping == {
        ("Function", "run"): "fn run()",
        ("Class", "Config"): "class Config: ...",
    }


def test_item_map_prefers_qualified_name_when_available() -> None:
    skel = FakeSkeleton(
        is_skeletonized=True,
        status="Skeletonized",
        items=[
            SimpleNamespace(
                kind="Function",
                name="run",
                qualified_name="Service.run",
                signature="fn service run()",
            ),
            SimpleNamespace(
                kind="Function",
                name="run",
                qualified_name="Worker.run",
                signature="fn worker run()",
            ),
        ],
    )

    mapping = item_map(skel)

    assert mapping == {
        ("Function", "Service.run"): "fn service run()",
        ("Function", "Worker.run"): "fn worker run()",
    }


def test_item_decorator_map_returns_empty_dict_for_none() -> None:
    assert item_decorator_map(None) == {}


def test_item_decorator_map_returns_only_items_with_decorators() -> None:
    skel = FakeSkeleton(
        is_skeletonized=True,
        status="Skeletonized",
        items=[
            SimpleNamespace(
                kind="Function",
                name="endpoint",
                qualified_name=None,
                decorators=["@login_required"],
            ),
            SimpleNamespace(
                kind="Function",
                name="helper",
                qualified_name=None,
                decorators=[],
            ),
        ],
    )

    mapping = item_decorator_map(skel)

    assert mapping == {
        ("Function", "endpoint"): ("@login_required",),
    }
