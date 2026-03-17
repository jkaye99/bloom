from __future__ import annotations

from bloom.analysis.scoring import (
    base_structural_facts,
    review_focus_score,
    risk_flags,
    risk_score_and_reasoning,
)
from bloom.models import SemanticChange


def test_base_structural_facts_computes_counts_and_role_flags() -> None:
    facts = base_structural_facts(
        path="src/runtime_orchestrator/config/main.py",
        dependencies=["a", "b", "c", "d", "e"],
        dependents=["x", "y", "z", "w", "q"],
        component_score=6,
        component_size=3,
    )

    assert facts["path"] == "src/runtime_orchestrator/config/main.py"
    assert facts["dependencies_count"] == 5
    assert facts["dependents_count"] == 5
    assert facts["has_dependents"] is True
    assert facts["many_dependents"] is True
    assert facts["high_fan_out"] is True
    assert facts["cyclic_component"] is True
    assert facts["component_score"] == 6
    assert facts["component_size"] == 3
    assert facts["high_component_score"] is True
    assert facts["runtime_orchestrator"] is True
    assert facts["configuration"] is True
    assert facts["entrypoint"] is True


def test_base_structural_facts_handles_low_signal_file() -> None:
    facts = base_structural_facts(
        path="src/utils/helpers.py",
        dependencies=["a"],
        dependents=[],
        component_score=2,
        component_size=1,
    )

    assert facts["has_dependents"] is False
    assert facts["many_dependents"] is False
    assert facts["high_fan_out"] is False
    assert facts["cyclic_component"] is False
    assert facts["high_component_score"] is False
    assert facts["runtime_orchestrator"] is False
    assert facts["configuration"] is False
    assert facts["entrypoint"] is False


def test_risk_flags_collects_expected_flags() -> None:
    facts = base_structural_facts(
        path="src/runtime_orchestrator/config/main.py",
        dependencies=["a", "b", "c", "d", "e"],
        dependents=["x", "y", "z"],
        component_score=7,
        component_size=2,
    )

    flags = risk_flags(facts)

    assert "has_dependents" in flags
    assert "central_file" in flags
    assert "high_fan_out" in flags
    assert "cyclic_component" in flags
    assert "entrypoint" in flags
    assert "runtime_orchestrator" in flags
    assert "configuration" in flags
    assert "high_component_score" in flags


def test_risk_flags_empty_for_low_signal_file() -> None:
    facts = base_structural_facts(
        path="src/lib/helpers.py",
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
    )

    assert risk_flags(facts) == []


def test_risk_score_and_reasoning_accumulates_expected_reasons_and_flags() -> None:
    score, reasons, flags = risk_score_and_reasoning(
        path="src/runtime_orchestrator/config/main.py",
        dependencies=["a", "b", "c", "d", "e"],
        dependents=["x", "y", "z", "w", "q"],
        component_score=6,
        component_size=3,
    )

    assert score == 10
    assert "has_dependents" in flags
    assert "high_fan_out" in flags
    assert "cyclic_component" in flags
    assert "runtime_orchestrator" in flags
    assert "configuration" in flags
    assert "entrypoint" in flags
    assert "high_component_score" in flags

    assert "File has 5 dependents." in reasons
    assert "File is imported by many other files." in reasons
    assert "File is part of a cyclic component of size 3." in reasons
    assert "Architectural component score is 6." in reasons
    assert "File name suggests runtime/orchestration responsibilities." in reasons
    assert "File appears to be configuration-related." in reasons
    assert "File appears to be an entrypoint." in reasons
    assert "File has high fan-out with 5 dependencies." in reasons


def test_risk_score_and_reasoning_for_simple_file_is_zero() -> None:
    score, reasons, flags = risk_score_and_reasoning(
        path="src/utils/helpers.py",
        dependencies=["a"],
        dependents=[],
        component_score=1,
        component_size=1,
    )

    assert score == 0
    assert reasons == []
    assert flags == []


def test_review_focus_score_accumulates_semantic_and_architectural_signals() -> None:
    semantic_changes = [
        SemanticChange(kind="signature_changed", item_name="run", detail="signature changed"),
        SemanticChange(kind="item_removed", item_name="old_fn", detail="removed"),
        SemanticChange(kind="item_added", item_name="new_fn", detail="added"),
        SemanticChange(kind="file_deleted", item_name="", detail="deleted"),
    ]

    patch = "\n".join(["line"] * 82)

    score, reasons = review_focus_score(
        path="src/runtime_orchestrator/config/main.py",
        semantic_changes=semantic_changes,
        dependencies=["a", "b", "c"],
        dependents=["x"],
        component_score=6,
        component_size=2,
        patch=patch,
    )

    assert score == 10

    assert "Signature changed." in reasons
    assert "Structural item removed." in reasons
    assert "New structural item added." in reasons
    assert "File deleted." in reasons
    assert "File has downstream consumers." in reasons
    assert "File in cyclic architectural component." in reasons
    assert "Runtime/orchestrator file." in reasons
    assert "Configuration file." in reasons
    assert "Architecturally central file." in reasons
    assert "Large patch." in reasons


def test_review_focus_score_large_patch_threshold_is_strictly_greater_than_80_newlines() -> None:
    patch_81_lines = "\n".join(["line"] * 81)
    patch_82_lines = "\n".join(["line"] * 82)

    score_81, reasons_81 = review_focus_score(
        path="src/helpers.py",
        semantic_changes=[],
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=patch_81_lines,
    )

    score_82, reasons_82 = review_focus_score(
        path="src/helpers.py",
        semantic_changes=[],
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=patch_82_lines,
    )

    assert "Large patch." not in reasons_81
    assert score_81 == 0

    assert "Large patch." in reasons_82
    assert score_82 == 1


def test_review_focus_score_ignores_unknown_semantic_change_kinds() -> None:
    semantic_changes = [
        SemanticChange(kind="something_else", item_name="x", detail="unknown"),
    ]

    score, reasons = review_focus_score(
        path="src/helpers.py",
        semantic_changes=semantic_changes,
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=None,
    )

    assert score == 0
    assert reasons == []


def test_review_focus_score_for_simple_file_with_no_signals_is_zero() -> None:
    score, reasons = review_focus_score(
        path="src/helpers.py",
        semantic_changes=[],
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=None,
    )

    assert score == 0
    assert reasons == []
