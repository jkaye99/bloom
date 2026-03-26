from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

try:
    import lorekeeper  # type: ignore
except ModuleNotFoundError:  # pragma: no cover - exercised in tests via monkeypatch
    lorekeeper = SimpleNamespace()
from pydantic import ValidationError

from bloom.schema import BloomModel


_COMMON_EXCLUDE_ROOTS = (
    "node_modules",
    "dist",
    "build",
    "target",
    "vendor",
    "third_party",
    ".venv",
    "venv",
    ".next",
    "coverage",
    ".pytest_cache",
    "__pycache__",
    "generated",
    "gen",
    "out",
)

_GENERATED_ROOTS = {"dist", "build", "target", ".next", "generated", "gen", "out"}
_VENDOR_ROOTS = {"node_modules", "vendor", "third_party"}
_TEST_ROOT_CANDIDATES = ("tests", "test")
_SOURCE_ROOT_CANDIDATES = ("src", "app", "lib", "bloom")


class GatherDiagnostic(BloomModel):
    path: str | None
    message: str


class GatherFailure(BloomModel):
    path: str
    reason: str


class GatheredFile(BloomModel):
    path: str
    content: str
    skeleton: Any | None


class GatherResult(BloomModel):
    files: list[GatheredFile]
    failed: list[GatherFailure]
    diagnostics: list[GatherDiagnostic]

    @classmethod
    def from_raw(cls, raw: Any) -> "GatherResult":
        return cls.model_validate(raw, from_attributes=True)


class RankedComponent(BloomModel):
    members: list[str]
    score: int
    size: int

    @classmethod
    def from_raw(cls, raw: Any) -> "RankedComponent":
        return cls.model_validate(raw, from_attributes=True)


def _normalize_paths(paths: list[str]) -> list[str]:
    seen: set[str] = set()
    normalized: list[str] = []

    for path in paths:
        clean = path.strip()
        if not clean or clean in seen:
            continue
        seen.add(clean)
        normalized.append(clean)

    return normalized


def _existing_dir_names(repo_root: Path, names: tuple[str, ...] | list[str]) -> list[str]:
    existing: list[str] = []

    for name in names:
        path = repo_root / name
        if path.exists() and path.is_dir():
            existing.append(name)

    return existing


def _normalize_gather_result(raw: Any) -> GatherResult:
    return GatherResult.from_raw(raw)


def _normalize_ranked_components(raw_components: list[Any]) -> list[RankedComponent]:
    components: list[RankedComponent] = []

    for raw_component in raw_components:
        try:
            components.append(RankedComponent.from_raw(raw_component))
        except ValidationError:
            continue

    return components


def build_analysis_config(repo_root: Path, *, enabled: bool = True) -> Any | None:
    if not enabled:
        return None

    config_cls = getattr(lorekeeper, "PyAnalysisConfig", None)
    if config_cls is None:
        return None

    exclude_roots = _existing_dir_names(repo_root, list(_COMMON_EXCLUDE_ROOTS))
    source_roots = _existing_dir_names(repo_root, list(_SOURCE_ROOT_CANDIDATES))
    test_roots = _existing_dir_names(repo_root, list(_TEST_ROOT_CANDIDATES))
    generated_roots = [root for root in exclude_roots if root in _GENERATED_ROOTS]
    vendor_roots = [root for root in exclude_roots if root in _VENDOR_ROOTS]

    return config_cls(
        exclude_roots=exclude_roots,
        source_roots=source_roots,
        test_roots=test_roots,
        generated_roots=generated_roots,
        vendor_roots=vendor_roots,
    )


def list_project_files(repo_root: Path, analysis_config: Any | None = None) -> list[str]:
    if analysis_config is None:
        listed = lorekeeper.list_project_file_paths(str(repo_root))
    else:
        listed = lorekeeper.list_project_file_paths_with_config(
            str(repo_root),
            analysis_config,
        )
    return _normalize_paths(listed)


def build_dependency_graph(
    repo_root: Path,
    files: list[str],
    analysis_config: Any | None = None,
) -> Any:
    if analysis_config is None:
        return lorekeeper.build_dependency_graph(str(repo_root), files)

    return lorekeeper.build_dependency_graph_with_config(
        str(repo_root),
        files,
        analysis_config,
    )


def ranked_components(graph: Any, limit: int) -> list[RankedComponent]:
    raw_components = graph.ranked_components(limit)
    return _normalize_ranked_components(list(raw_components))


def skeletonize(path: str, content: str):
    return lorekeeper.skeletonize(path, content)


def gather_files(repo_root: Path, files: list[str]) -> GatherResult:
    raw = lorekeeper.gather_files(str(repo_root), files)
    return _normalize_gather_result(raw)
