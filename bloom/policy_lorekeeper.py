from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from bloom.policy import ReviewPolicy

_GENERATED_ROOTS = {"dist", "build", "target", ".next", "generated", "gen", "out"}
_VENDOR_ROOTS = {"node_modules", "vendor", "third_party"}



def _existing_dir_names(repo_root: Path, names: Sequence[str]) -> list[str]:
    existing: list[str] = []
    for name in names:
        path = repo_root / name
        if path.exists() and path.is_dir():
            existing.append(name)
    return existing



def review_policy_to_lorekeeper_config(
    repo_root: Path,
    policy: ReviewPolicy,
    *,
    config_cls: type[Any] | None,
) -> Any | None:
    if config_cls is None:
        return None

    exclude_roots = _existing_dir_names(repo_root, policy.analysis_exclude_roots)
    source_roots = _existing_dir_names(repo_root, policy.source_root_candidates)
    test_roots = _existing_dir_names(repo_root, policy.test_root_candidates)
    generated_roots = [root for root in exclude_roots if root in _GENERATED_ROOTS]
    vendor_roots = [root for root in exclude_roots if root in _VENDOR_ROOTS]

    kwargs = {
        "exclude_roots": exclude_roots,
        "exclude_globs": list(policy.analysis_exclude_globs),
        "source_roots": source_roots,
        "test_roots": test_roots,
        "generated_roots": generated_roots,
        "vendor_roots": vendor_roots,
    }

    try:
        return config_cls(**kwargs)
    except TypeError:
        kwargs.pop("exclude_globs", None)
        return config_cls(**kwargs)


_TEST_LIKE_NAMES = {
    "test",
    "tests",
    "spec",
    "specs",
    "fixture",
    "fixtures",
    "__tests__",
}

_SOURCE_FILE_EXTENSIONS = {
    ".py", ".rs", ".js", ".jsx", ".ts", ".tsx", ".go", ".java", ".kt", ".kts",
    ".swift", ".php", ".rb", ".cs", ".c", ".cc", ".cpp", ".h", ".hpp", ".m", ".mm",
    ".scala", ".lua", ".dart", ".r", ".sql",
}


def _is_test_like_dir_name(name: str) -> bool:
    lowered = name.lower()
    if lowered in _TEST_LIKE_NAMES:
        return True
    return any(token in lowered for token in ("test", "spec", "fixture", "mock", "bench", "e2e"))


def _looks_like_source_dir(path: Path) -> bool:
    if (path / "__init__.py").exists():
        return True

    for child in path.iterdir():
        if child.is_file() and child.suffix.lower() in _SOURCE_FILE_EXTENSIONS:
            return True
    return False


def detect_scaffold_root_candidates(repo_root: Path, policy: ReviewPolicy) -> tuple[list[str], list[str]]:
    test_roots = _existing_dir_names(repo_root, policy.test_root_candidates)
    detected_tests = set(test_roots)

    source_roots = _existing_dir_names(repo_root, policy.source_root_candidates)
    seen_sources = set(source_roots)

    excluded_names = set(policy.analysis_exclude_roots) | _GENERATED_ROOTS | _VENDOR_ROOTS

    for child in sorted(repo_root.iterdir(), key=lambda p: p.name):
        if not child.is_dir():
            continue
        name = child.name
        if name.startswith('.'):
            continue
        if name in excluded_names or name in detected_tests or name in seen_sources:
            continue
        if _is_test_like_dir_name(name):
            continue
        if _looks_like_source_dir(child):
            source_roots.append(name)
            seen_sources.add(name)

    return source_roots, test_roots
