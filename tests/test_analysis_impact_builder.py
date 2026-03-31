from __future__ import annotations

import pytest

from bloom.analysis.impact_builder import build_changed_test_context_map, build_impact_assessments
from bloom.analysis.models import ChangedFileContext
from bloom.models import ChangedFile, SemanticChange
from bloom.policy import ReviewPolicy, RoleRule



def make_context(
    path: str,
    *,
    status: str = "M",
    change_origin: str = "committed",
    file_role: str = "general_source",
    dependencies: list[str] | None = None,
    dependents: list[str] | None = None,
    semantic_changes: list[SemanticChange] | None = None,
    notes: list[str] | None = None,
) -> ChangedFileContext:
    return ChangedFileContext(
        changed_file=ChangedFile(path=path, status=status, patch="@@ patch", change_origin=change_origin),
        path=path,
        file_role=file_role,
        dependencies=dependencies or [],
        dependents=dependents or [],
        semantic_changes=semantic_changes or [],
        notes=notes or [],
        component_members=[path],
    )



def test_build_changed_test_context_map_only_keeps_test_support_entries() -> None:
    contexts = [
        make_context("src/app.py", file_role="workflow_orchestration"),
        make_context(
            "tests/test_app.py",
            file_role="test_support",
            change_origin="staged",
            dependencies=["src/app.py"],
        ),
    ]

    mapping = build_changed_test_context_map(contexts)

    assert list(mapping) == [("tests/test_app.py", "staged")]
    assert mapping[("tests/test_app.py", "staged")].dependencies == ("src/app.py",)



def test_build_impact_assessments_derives_scores_and_related_test_notes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bloom.analysis.impact_builder as impact_builder_module

    contexts = [
        make_context(
            "src/app.py",
            file_role="domain_logic",
            dependencies=["src/runtime.py"],
            dependents=["tests/test_app.py"],
            semantic_changes=[
                SemanticChange(
                    kind="item_added",
                    item_kind="Function",
                    item_name="run",
                    detail="added",
                )
            ],
            notes=["[analysis] note", "[analysis] note"],
        ),
        make_context(
            "tests/test_app.py",
            file_role="test_support",
            change_origin="staged",
            dependencies=["src/app.py"],
        ),
    ]

    monkeypatch.setattr(
        impact_builder_module,
        "risk_score_and_reasoning",
        lambda path, deps, dependents, comp_score, comp_size, *, file_role=None: (7, [f"risk:{path}"], [f"flag:{path}"]),
    )
    monkeypatch.setattr(
        impact_builder_module,
        "review_focus_score",
        lambda path, changes, deps, dependents, comp_score, comp_size, patch, *, file_role=None: (9, [f"focus:{path}"]),
    )

    policy = ReviewPolicy(
        settings_rules=[RoleRule(match_type="glob", pattern="src/**", role="workflow_orchestration")],
        builtin_rules=[RoleRule(match_type="glob", pattern="tests/**", role="test_support")],
    )

    assessments = build_impact_assessments(contexts, policy=policy)

    source_assessment = next(assessment for assessment in assessments if assessment.path == "src/app.py")
    test_assessment = next(assessment for assessment in assessments if assessment.path == "tests/test_app.py")

    assert source_assessment.file_role == "workflow_orchestration"
    assert source_assessment.is_behavioral is True
    assert source_assessment.related_changed_tests == ["tests/test_app.py"]
    assert source_assessment.risk_score == 7
    assert source_assessment.review_focus_score == 9
    assert source_assessment.notes == [
        "[analysis] note",
        "[context] Related changed tests: tests/test_app.py.",
    ]
    assert test_assessment.change_kind == "test_update"
