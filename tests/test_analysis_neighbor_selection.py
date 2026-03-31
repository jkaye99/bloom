from __future__ import annotations

from pathlib import Path

import pytest

from bloom.analysis.models import AnalysisIssue
from bloom.analysis.neighbor_selection import build_neighbor_assessments
from bloom.models import FileImpact


class FakeGraph:
    def __init__(
        self,
        *,
        dependencies: dict[str, list[str]] | None = None,
        dependents: dict[str, list[str]] | None = None,
        components: list[object] | None = None,
    ) -> None:
        self._dependencies = dependencies or {}
        self._dependents = dependents or {}
        self._components = components or []

    def ranked_components(self, limit: int):
        return self._components

    def dependencies_of(self, path: str):
        return self._dependencies.get(path, [])

    def dependents_of(self, path: str):
        return self._dependents.get(path, [])



def _impact(path: str, *, dependencies: list[str], dependents: list[str], cluster_members: list[str]) -> FileImpact:
    return FileImpact(
        path=path,
        change_origin="committed",
        dependencies=dependencies,
        dependents=dependents,
        cluster_members=cluster_members,
    )



def test_build_neighbor_assessments_scores_and_renders_neighbors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import bloom.analysis.context_assembly as context_assembly_module
    import bloom.analysis.neighbor_selection as neighbor_selection_module

    impacts = [
        _impact(
            "src/app.py",
            dependencies=["src/runtime.py", "src/schema.py"],
            dependents=["src/cli.py"],
            cluster_members=["src/app.py", "src/runtime.py"],
        )
    ]
    graph = FakeGraph(
        dependencies={
            "src/runtime.py": ["src/schema.py"],
            "src/schema.py": [],
            "src/cli.py": [],
        },
        dependents={
            "src/runtime.py": ["src/app.py"],
            "src/schema.py": ["src/runtime.py"],
            "src/cli.py": [],
        },
        components=[type("Component", (), {"members": ["src/runtime.py"], "score": 5, "size": 1})()],
    )

    monkeypatch.setattr(
        neighbor_selection_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size: (len(deps) + len(dependents), [f"risk:{path}"], [f"flag:{path}"]),
    )
    monkeypatch.setattr(
        neighbor_selection_module,
        "gather_rendered_context",
        lambda repo_root, paths: {
            path: context_assembly_module.RenderedContextRecord(
                prompt_skeleton=None,
                compact_skeleton=f"COMPACT:{path}",
                analysis_mode="raw_fallback" if path == "src/schema.py" else "skeleton",
                notes=[f"note:{path}"],
                analysis_issues=[
                    AnalysisIssue(
                        stage="neighbor_context",
                        path=path,
                        code="neighbor_rendered",
                        message=f"rendered {path}",
                        severity="info",
                    )
                ],
            )
            for path in paths
        },
    )

    assessments = build_neighbor_assessments(tmp_path, impacts, graph=graph)

    assert [assessment.path for assessment in assessments] == [
        "src/runtime.py",
        "src/cli.py",
        "src/schema.py",
    ]
    assert assessments[0].relation == "same_component"
    assert assessments[0].rendered_context == "COMPACT:src/runtime.py"
    assert assessments[1].relation == "dependent"
    assert assessments[2].analysis_mode == "raw_fallback"
    assert assessments[2].notes == ["[analysis] note:src/schema.py"]
    assert assessments[2].analysis_issues[0].code == "neighbor_rendered"
