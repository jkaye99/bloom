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
