from __future__ import annotations

from pathlib import Path
from typing import Any

import lorekeeper  # type: ignore
from pydantic import ValidationError

from bloom.policy import ReviewPolicy
from bloom.policy_lorekeeper import review_policy_to_lorekeeper_config
from bloom.schema import BloomModel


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


def build_analysis_config(
    repo_root: Path,
    *,
    policy: ReviewPolicy | None = None,
) -> Any | None:
    if policy is None:
        raise ValueError(
            "build_analysis_config() requires an explicit ReviewPolicy."
        )

    config_cls = getattr(lorekeeper, "PyAnalysisConfig", None)
    if config_cls is None:
        return None

    return review_policy_to_lorekeeper_config(
        repo_root,
        policy,
        config_cls=config_cls,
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
