from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from bloom.analysis import lorekeeper_adapter


def test_list_project_files_normalizes_and_deduplicates(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    def fake_list_project_file_paths(repo_root: str):
        assert repo_root == str(tmp_path)
        return ["a.py", "", "  b.py  ", "a.py", " c.py "]

    monkeypatch.setattr(
        lorekeeper_adapter.lorekeeper,
        "list_project_file_paths",
        fake_list_project_file_paths,
    )

    files = lorekeeper_adapter.list_project_files(tmp_path)

    assert files == ["a.py", "b.py", "c.py"]


def test_list_project_files_uses_config_aware_api_when_config_provided(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    config = object()

    def fake_list_project_file_paths_with_config(repo_root: str, passed_config):
        assert repo_root == str(tmp_path)
        assert passed_config is config
        return ["src/app.py", "tests/test_app.py"]

    monkeypatch.setattr(
        lorekeeper_adapter.lorekeeper,
        "list_project_file_paths_with_config",
        fake_list_project_file_paths_with_config,
    )

    files = lorekeeper_adapter.list_project_files(tmp_path, analysis_config=config)

    assert files == ["src/app.py", "tests/test_app.py"]


def test_build_dependency_graph_delegates_to_lorekeeper(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_graph = object()

    def fake_build_dependency_graph(repo_root: str, files: list[str]):
        assert repo_root == str(tmp_path)
        assert files == ["a.py", "b.py"]
        return fake_graph

    monkeypatch.setattr(
        lorekeeper_adapter.lorekeeper,
        "build_dependency_graph",
        fake_build_dependency_graph,
    )

    graph = lorekeeper_adapter.build_dependency_graph(tmp_path, ["a.py", "b.py"])

    assert graph is fake_graph


def test_build_dependency_graph_uses_config_aware_api_when_config_provided(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    config = object()
    fake_graph = object()

    def fake_build_dependency_graph_with_config(repo_root: str, files: list[str], passed_config):
        assert repo_root == str(tmp_path)
        assert files == ["a.py", "b.py"]
        assert passed_config is config
        return fake_graph

    monkeypatch.setattr(
        lorekeeper_adapter.lorekeeper,
        "build_dependency_graph_with_config",
        fake_build_dependency_graph_with_config,
    )

    graph = lorekeeper_adapter.build_dependency_graph(
        tmp_path,
        ["a.py", "b.py"],
        analysis_config=config,
    )

    assert graph is fake_graph


def test_ranked_components_normalizes_raw_component_objects() -> None:
    graph = SimpleNamespace(
        ranked_components=lambda limit: [
            SimpleNamespace(members=["a.py", "b.py"], score=7, size=2),
            SimpleNamespace(members=["c.py"], score="3", size="1"),
        ]
    )

    components = lorekeeper_adapter.ranked_components(graph, 200)

    assert components == [
        lorekeeper_adapter.RankedComponent(members=["a.py", "b.py"], score=7, size=2),
        lorekeeper_adapter.RankedComponent(members=["c.py"], score=3, size=1),
    ]


def test_ranked_components_skips_malformed_component_objects() -> None:
    graph = SimpleNamespace(
        ranked_components=lambda limit: [
            SimpleNamespace(members=["good.py"], score=5, size=1),
            SimpleNamespace(members=["bad.py"], size=1),
        ]
    )

    components = lorekeeper_adapter.ranked_components(graph, 200)

    assert components == [
        lorekeeper_adapter.RankedComponent(members=["good.py"], score=5, size=1),
    ]


def test_skeletonize_delegates_to_lorekeeper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_skeleton = object()

    def fake_skeletonize(path: str, content: str):
        assert path == "file.py"
        assert content == "print('hi')"
        return fake_skeleton

    monkeypatch.setattr(
        lorekeeper_adapter.lorekeeper,
        "skeletonize",
        fake_skeletonize,
    )

    result = lorekeeper_adapter.skeletonize("file.py", "print('hi')")

    assert result is fake_skeleton


def test_gather_files_normalizes_lorekeeper_result(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    raw = SimpleNamespace(
        files=[
            SimpleNamespace(path="a.py", content="print('a')\n", skeleton="SKEL_A"),
            SimpleNamespace(path="b.py", content="print('b')\n", skeleton=None),
        ],
        failed=[
            SimpleNamespace(path="missing.py", reason="File read failed"),
        ],
        diagnostics=[
            SimpleNamespace(path="b.py", message="Unsupported skeleton"),
            SimpleNamespace(path="missing.py", message="File read failed"),
        ],
    )

    def fake_gather_files(repo_root: str, files: list[str]):
        assert repo_root == str(tmp_path)
        assert files == ["a.py", "b.py", "missing.py"]
        return raw

    monkeypatch.setattr(
        lorekeeper_adapter.lorekeeper,
        "gather_files",
        fake_gather_files,
    )

    result = lorekeeper_adapter.gather_files(tmp_path, ["a.py", "b.py", "missing.py"])

    assert result == lorekeeper_adapter.GatherResult(
        files=[
            lorekeeper_adapter.GatheredFile(
                path="a.py",
                content="print('a')\n",
                skeleton="SKEL_A",
            ),
            lorekeeper_adapter.GatheredFile(
                path="b.py",
                content="print('b')\n",
                skeleton=None,
            ),
        ],
        failed=[
            lorekeeper_adapter.GatherFailure(
                path="missing.py",
                reason="File read failed",
            ),
        ],
        diagnostics=[
            lorekeeper_adapter.GatherDiagnostic(
                path="b.py",
                message="Unsupported skeleton",
            ),
            lorekeeper_adapter.GatherDiagnostic(
                path="missing.py",
                message="File read failed",
            ),
        ],
    )
    assert isinstance(result.files[0], lorekeeper_adapter.GatheredFile)
    assert isinstance(result.failed[0], lorekeeper_adapter.GatherFailure)
    assert isinstance(result.diagnostics[0], lorekeeper_adapter.GatherDiagnostic)


def test_gather_files_raises_validation_error_for_malformed_lorekeeper_result(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    raw = SimpleNamespace(
        files=[
            SimpleNamespace(path="a.py", skeleton="SKEL_A"),
        ],
        failed=[],
        diagnostics=[],
    )

    monkeypatch.setattr(
        lorekeeper_adapter.lorekeeper,
        "gather_files",
        lambda repo_root, files: raw,
    )

    with pytest.raises(ValidationError) as exc_info:
        lorekeeper_adapter.gather_files(tmp_path, ["a.py"])

    assert "files.0.content" in str(exc_info.value)


def test_build_analysis_config_returns_none_when_disabled(tmp_path: Path) -> None:
    assert lorekeeper_adapter.build_analysis_config(tmp_path, enabled=False) is None


def test_build_analysis_config_detects_common_repo_roots(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "dist").mkdir()
    (tmp_path / "vendor").mkdir()
    (tmp_path / ".venv").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "bloom").mkdir()

    class FakePyAnalysisConfig:
        def __init__(self, **kwargs):
            self.exclude_roots = kwargs.get("exclude_roots", [])
            self.source_roots = kwargs.get("source_roots", [])
            self.test_roots = kwargs.get("test_roots", [])
            self.generated_roots = kwargs.get("generated_roots", [])
            self.vendor_roots = kwargs.get("vendor_roots", [])

    monkeypatch.setattr(
        lorekeeper_adapter.lorekeeper,
        "PyAnalysisConfig",
        FakePyAnalysisConfig,
    )

    config = lorekeeper_adapter.build_analysis_config(tmp_path, enabled=True)

    assert config is not None
    assert config.exclude_roots == ["node_modules", "dist", "vendor", ".venv"]
    assert config.source_roots == ["bloom"]
    assert config.test_roots == ["tests"]
    assert config.generated_roots == ["dist"]
    assert config.vendor_roots == ["node_modules", "vendor"]
