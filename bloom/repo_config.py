from __future__ import annotations

import tomllib
from pathlib import Path

from pydantic import Field, ValidationError

from bloom.policy import ReviewPolicy, RoleRule
from bloom.schema import BloomModel


REPO_POLICY_FILE_NAME = ".bloom.toml"


class RepoPolicyConfigError(ValueError):
    """Raised when a repo-local Bloom policy file is malformed."""


class RepoPolicyFile(BloomModel):
    exact_path_overrides: dict[str, str] = Field(default_factory=dict)
    repo_rules: list[RoleRule] = Field(default_factory=list)
    analysis_exclude_roots: list[str] = Field(default_factory=list)
    analysis_exclude_globs: list[str] = Field(default_factory=list)
    source_root_candidates: list[str] = Field(default_factory=list)
    test_root_candidates: list[str] = Field(default_factory=list)



def repo_policy_path(repo_root: str | Path) -> Path:
    return Path(repo_root) / REPO_POLICY_FILE_NAME



def _format_validation_error(path: Path, exc: ValidationError) -> str:
    lines = [f"Invalid Bloom repo policy in {path}:"]
    for error in exc.errors():
        loc = ".".join(str(part) for part in error.get("loc", ())) or "<root>"
        lines.append(f"- {loc}: {error.get('msg', 'invalid value')}")
    return "\n".join(lines)



def load_repo_policy_file(repo_root: str | Path) -> ReviewPolicy:
    path = repo_policy_path(repo_root)
    if not path.exists():
        return ReviewPolicy()

    try:
        with path.open("rb") as handle:
            raw = tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        raise RepoPolicyConfigError(
            f"Failed to parse Bloom repo policy {path}: {exc}"
        ) from exc
    except OSError as exc:
        raise RepoPolicyConfigError(
            f"Failed to read Bloom repo policy {path}: {exc}"
        ) from exc

    try:
        parsed = RepoPolicyFile.model_validate(raw)
    except ValidationError as exc:
        raise RepoPolicyConfigError(_format_validation_error(path, exc)) from exc

    return ReviewPolicy(
        exact_path_overrides=dict(parsed.exact_path_overrides),
        repo_rules=list(parsed.repo_rules),
        analysis_exclude_roots=list(parsed.analysis_exclude_roots),
        analysis_exclude_globs=list(parsed.analysis_exclude_globs),
        source_root_candidates=list(parsed.source_root_candidates),
        test_root_candidates=list(parsed.test_root_candidates),
    )
