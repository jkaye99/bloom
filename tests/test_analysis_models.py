from __future__ import annotations

from bloom.analysis.models import ChangedFileContext, ImpactAssessment, NeighborAssessment
from bloom.analysis.review_facts import ReviewFacts
from bloom.models import ChangedFile


def test_changed_file_context_converts_to_changed_test_context() -> None:
    context = ChangedFileContext(
        changed_file=ChangedFile(path="src/app.py", status="M", change_origin="committed"),
        path="src/app.py",
        dependencies=["src/runtime.py"],
        dependents=["tests/test_app.py"],
    )

    changed_test_context = context.to_changed_test_context()

    assert changed_test_context.path == "src/app.py"
    assert changed_test_context.dependencies == ("src/runtime.py",)
    assert changed_test_context.dependents == ("tests/test_app.py",)


def test_impact_assessment_round_trips_to_file_impact() -> None:
    context = ChangedFileContext(
        changed_file=ChangedFile(path="src/app.py", status="M", change_origin="staged"),
        path="src/app.py",
        prompt_skeleton="PROMPT",
        compact_skeleton="COMPACT",
        analysis_mode="skeleton",
        dependencies=["src/runtime.py"],
        dependents=["src/cli.py"],
        component_score=5,
        component_size=2,
        component_members=["src/app.py", "src/runtime.py"],
        notes=["note"],
    )
    facts = ReviewFacts(
        file_role="general_source",
        change_kind="behavior_update",
        is_behavioral=True,
        behavior_reasons=["touches runtime behavior"],
        related_changed_tests=["tests/test_app.py"],
        cluster_id="cluster:src/app.py",
        cluster_members=["src/app.py", "src/runtime.py"],
    )

    assessment = ImpactAssessment.from_changed_file_context(context, facts=facts).model_copy(
        update={
            "risk_flags": ["flag"],
            "risk_score": 7,
            "risk_reasoning": ["reason"],
            "review_focus_score": 9,
            "review_focus_reasons": ["focus"],
        }
    )
    impact = assessment.to_file_impact()

    assert impact.path == "src/app.py"
    assert impact.change_origin == "staged"
    assert impact.skeleton == "PROMPT"
    assert impact.compact_skeleton == "COMPACT"
    assert impact.file_role == "general_source"
    assert impact.change_kind == "behavior_update"
    assert impact.is_behavioral is True
    assert impact.related_changed_tests == ["tests/test_app.py"]
    assert impact.cluster_id == "cluster:src/app.py"
    assert impact.risk_score == 7
    assert impact.review_focus_score == 9
    assert impact.notes == ["note"]


def test_neighbor_assessment_converts_to_neighbor_context() -> None:
    assessment = NeighborAssessment(
        path="src/runtime.py",
        selection_reason="dependent",
        relation="dependent",
        rendered_context="COMPACT:runtime",
        analysis_mode="raw_fallback",
        component_score=3,
        risk_flags=["flag"],
        risk_score=5,
        risk_reasoning=["reason"],
        notes=["note"],
    )

    neighbor = assessment.to_neighbor_context()

    assert neighbor.path == "src/runtime.py"
    assert neighbor.relation == "dependent"
    assert neighbor.compact_skeleton == "COMPACT:runtime"
    assert neighbor.analysis_mode == "raw_fallback"
    assert neighbor.component_score == 3
    assert neighbor.risk_score == 5
    assert neighbor.notes == ["note"]
