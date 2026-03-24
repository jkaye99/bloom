from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from bloom.analysis.skeletons import (
    item_decorator_map,
    item_map,
    read_file,
    render_skeleton_compact,
    render_skeleton_prompt,
    safe_skeleton,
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


def test_safe_skeleton_returns_missing_file_message(tmp_path: Path) -> None:
    prompt, compact, notes = safe_skeleton(tmp_path, "missing.py")

    assert prompt is None
    assert compact is None
    assert notes == ["File missing"]


def test_safe_skeleton_returns_rendered_prompt_and_compact_strings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bloom.analysis.skeletons as skeletons_module

    path = tmp_path / "file.py"
    path.write_text("print('hi')", encoding="utf-8")

    def fake_skeletonize(full_path: str, content: str) -> FakeSkeleton:
        assert full_path == str(path)
        assert content == "print('hi')"
        return FakeSkeleton(
            is_skeletonized=True,
            status="Skeletonized",
            path=full_path,
            items=[
                SimpleNamespace(
                    kind="Function",
                    name="run",
                    signature="def run(): ...",
                    methods=[],
                )
            ],
        )

    monkeypatch.setattr(skeletons_module.lorekeeper_adapter, "skeletonize", fake_skeletonize)

    prompt, compact, notes = safe_skeleton(tmp_path, "file.py")

    assert prompt == (
        f"// [SKETCH] Architectural skeleton of {path} (implementation hidden)\n"
        "def run(): ...\n"
    )
    assert compact == (
        f"// [COMPACT] {path}\n"
        "//   fn:      run\n"
    )
    assert notes == []


def test_safe_skeleton_returns_raw_content_for_unsupported_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bloom.analysis.skeletons as skeletons_module

    path = tmp_path / "file.js"
    path.write_text("console.log('hi');\n", encoding="utf-8")

    def fake_skeletonize(full_path: str, content: str) -> FakeSkeleton:
        return FakeSkeleton(is_skeletonized=False, status="Unsupported", path=full_path)

    monkeypatch.setattr(skeletons_module.lorekeeper_adapter, "skeletonize", fake_skeletonize)

    prompt, compact, notes = safe_skeleton(tmp_path, "file.js")

    assert prompt == "console.log('hi');\n"
    assert compact == "console.log('hi');\n"
    assert notes == ["Unsupported skeleton"]


def test_safe_skeleton_returns_raw_content_for_parse_failed_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bloom.analysis.skeletons as skeletons_module

    path = tmp_path / "file.py"
    path.write_text("print('hi')", encoding="utf-8")

    def fake_skeletonize(full_path: str, content: str) -> FakeSkeleton:
        return FakeSkeleton(is_skeletonized=False, status="ParseFailed", path=full_path)

    monkeypatch.setattr(skeletons_module.lorekeeper_adapter, "skeletonize", fake_skeletonize)

    prompt, compact, notes = safe_skeleton(tmp_path, "file.py")

    assert prompt == "print('hi')"
    assert compact == "print('hi')"
    assert notes == ["Skeleton parse failed"]


def test_safe_skeleton_returns_raw_content_for_no_items_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bloom.analysis.skeletons as skeletons_module

    path = tmp_path / "file.py"
    path.write_text("", encoding="utf-8")

    def fake_skeletonize(full_path: str, content: str) -> FakeSkeleton:
        return FakeSkeleton(is_skeletonized=False, status="NoItems", path=full_path)

    monkeypatch.setattr(skeletons_module.lorekeeper_adapter, "skeletonize", fake_skeletonize)

    prompt, compact, notes = safe_skeleton(tmp_path, "file.py")

    assert prompt == ""
    assert compact == ""
    assert notes == ["No structural items found"]


def test_safe_skeleton_returns_exception_message_on_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bloom.analysis.skeletons as skeletons_module

    path = tmp_path / "file.py"
    path.write_text("print('hi')", encoding="utf-8")

    def fake_skeletonize(full_path: str, content: str):
        raise RuntimeError("skeleton failed")

    monkeypatch.setattr(skeletons_module.lorekeeper_adapter, "skeletonize", fake_skeletonize)

    prompt, compact, notes = safe_skeleton(tmp_path, "file.py")

    assert prompt is None
    assert compact is None
    assert notes == ["Skeletonization failed"]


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
                signature="def run(self): ...",
            ),
        ],
    )

    mapping = item_map(skel)

    assert mapping == {
        ("Function", "Service.run"): "def run(self): ...",
    }


def test_item_map_uses_qualified_name_to_avoid_collisions() -> None:
    skel = FakeSkeleton(
        is_skeletonized=True,
        status="Skeletonized",
        items=[
            SimpleNamespace(
                kind="Function",
                name="run",
                qualified_name="Service.run",
                signature="def run(self): ...",
            ),
            SimpleNamespace(
                kind="Function",
                name="run",
                qualified_name="Worker.run",
                signature="def run(self): ...",
            ),
        ],
    )

    mapping = item_map(skel)

    assert mapping == {
        ("Function", "Service.run"): "def run(self): ...",
        ("Function", "Worker.run"): "def run(self): ...",
    }


def test_item_map_overwrites_duplicate_keys_with_last_signature() -> None:
    skel = FakeSkeleton(
        is_skeletonized=True,
        status="Skeletonized",
        items=[
            SimpleNamespace(kind="Function", name="run", qualified_name=None, signature="fn run_old()"),
            SimpleNamespace(kind="Function", name="run", qualified_name=None, signature="fn run_new()"),
        ],
    )

    mapping = item_map(skel)

    assert mapping == {
        ("Function", "run"): "fn run_new()",
    }


def test_item_decorator_map_returns_empty_dict_for_none() -> None:
    assert item_decorator_map(None) == {}


def test_item_decorator_map_returns_kind_name_to_decorator_tuple_mapping() -> None:
    skel = FakeSkeleton(
        is_skeletonized=True,
        status="Skeletonized",
        items=[
            SimpleNamespace(
                kind="Function",
                name="endpoint",
                qualified_name=None,
                decorators=["@login_required", "@cached(ttl=60)"],
            ),
            SimpleNamespace(kind="Function", name="helper", qualified_name=None, decorators=[]),
        ],
    )

    mapping = item_decorator_map(skel)

    assert mapping == {
        ("Function", "endpoint"): ("@login_required", "@cached(ttl=60)"),
        ("Function", "helper"): (),
    }


def test_item_decorator_map_prefers_qualified_name_when_available() -> None:
    skel = FakeSkeleton(
        is_skeletonized=True,
        status="Skeletonized",
        items=[
            SimpleNamespace(
                kind="Function",
                name="run",
                qualified_name="Service.run",
                decorators=["@cached(ttl=60)"],
            ),
        ],
    )

    mapping = item_decorator_map(skel)

    assert mapping == {
        ("Function", "Service.run"): ("@cached(ttl=60)",),
    }


def test_item_decorator_map_overwrites_duplicate_keys_with_last_decorators() -> None:
    skel = FakeSkeleton(
        is_skeletonized=True,
        status="Skeletonized",
        items=[
            SimpleNamespace(kind="Function", name="run", qualified_name=None, decorators=["@old"]),
            SimpleNamespace(kind="Function", name="run", qualified_name=None, decorators=["@new"]),
        ],
    )

    mapping = item_decorator_map(skel)

    assert mapping == {
        ("Function", "run"): ("@new",),
    }
