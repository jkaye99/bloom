from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import lorekeeper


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


@dataclass(frozen=True, slots=True)
class GatherDiagnostic:
    path: str | None
    message: str


@dataclass(frozen=True, slots=True)
class GatherFailure:
    path: str
    reason: str


@dataclass(frozen=True, slots=True)
class GatheredFile:
    path: str
    content: str
    skeleton: Any | None


@dataclass(frozen=True, slots=True)
class GatherResult:
    files: list[GatheredFile]
    failed: list[GatherFailure]
    diagnostics: list[GatherDiagnostic]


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
    files = [
        GatheredFile(
            path=file.path,
            content=file.content,
            skeleton=file.skeleton,
        )
        for file in raw.files
    ]
    failed = [
        GatherFailure(
            path=failure.path,
            reason=failure.reason,
        )
        for failure in raw.failed
    ]
    diagnostics = [
        GatherDiagnostic(
            path=diagnostic.path,
            message=diagnostic.message,
        )
        for diagnostic in raw.diagnostics
    ]
    return GatherResult(files=files, failed=failed, diagnostics=diagnostics)


def build_analysis_config(repo_root: Path, *, enabled: bool = True):
    if not enabled:
        return None

    exclude_roots = _existing_dir_names(repo_root, list(_COMMON_EXCLUDE_ROOTS))
    source_roots = _existing_dir_names(repo_root, list(_SOURCE_ROOT_CANDIDATES))
    test_roots = _existing_dir_names(repo_root, list(_TEST_ROOT_CANDIDATES))
    generated_roots = [root for root in exclude_roots if root in _GENERATED_ROOTS]
    vendor_roots = [root for root in exclude_roots if root in _VENDOR_ROOTS]

    return lorekeeper.PyAnalysisConfig(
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


def skeletonize(path: str, content: str):
    return lorekeeper.skeletonize(path, content)


def gather_files(repo_root: Path, files: list[str]) -> GatherResult:
    raw = lorekeeper.gather_files(str(repo_root), files)
    return _normalize_gather_result(raw)
