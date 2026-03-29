from __future__ import annotations

from bloom.analysis.scoring import (
    _decorator_focus_weight,
    is_annotation_only_change,
    base_structural_facts,
    is_probable_test_path,
    review_focus_score,
    risk_flags,
    risk_score_and_reasoning,
)
from bloom.models import SemanticChange
from bloom.roles import DOMAIN_LOGIC, INTEGRATION_ADAPTER, TEST_SUPPORT


# ── generic path-role detection ───────────────────────────────────────────────

def test_is_probable_test_path_detects_common_patterns() -> None:
    assert is_probable_test_path("tests/test_api.py") is True
    assert is_probable_test_path("src/foo/bar_test.py") is True
    assert is_probable_test_path("pkg/conftest.py") is True
    assert is_probable_test_path("web/app.spec.ts") is True
    assert is_probable_test_path("web/app.test.tsx") is True
    assert is_probable_test_path("src/app/main.py") is False


# ── base_structural_facts ─────────────────────────────────────────────────────

def test_base_structural_facts_computes_counts_and_generic_role_flags() -> None:
    facts = base_structural_facts(
        path="src/main.py",
        dependencies=["a", "b", "c", "d", "e"],
        dependents=["x", "y", "z", "w", "q"],
        component_score=6,
        component_size=3,
    )

    assert facts["path"] == "src/main.py"
    assert facts["filename"] == "main.py"
    assert facts["dependencies_count"] == 5
    assert facts["dependents_count"] == 5
    assert facts["has_dependents"] is True
    assert facts["many_dependents"] is True
    assert facts["high_fan_out"] is True
    assert facts["cyclic_component"] is True
    assert facts["component_score"] == 6
    assert facts["component_size"] == 3
    assert facts["high_component_score"] is True
    assert facts["entrypoint"] is True
    assert facts["configuration"] is False
    assert facts["package_boundary"] is False
    assert facts["is_test_file"] is False


def test_base_structural_facts_detects_configuration_and_package_boundary() -> None:
    config_facts = base_structural_facts(
        path="src/app_config.py",
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
    )
    boundary_facts = base_structural_facts(
        path="pkg/__init__.py",
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
    )

    assert config_facts["configuration"] is True
    assert config_facts["entrypoint"] is False
    assert config_facts["package_boundary"] is False

    assert boundary_facts["configuration"] is False
    assert boundary_facts["entrypoint"] is False
    assert boundary_facts["package_boundary"] is True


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
    assert facts["entrypoint"] is False
    assert facts["configuration"] is False
    assert facts["package_boundary"] is False
    assert facts["is_test_file"] is False


# ── risk_flags ────────────────────────────────────────────────────────────────

def test_risk_flags_collects_expected_flags() -> None:
    facts = base_structural_facts(
        path="src/main.py",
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
    assert "application_entrypoint" in flags
    assert "high_component_score" in flags


def test_risk_flags_for_test_file_includes_test_file_and_omits_central_file() -> None:
    facts = base_structural_facts(
        path="tests/test_service.py",
        dependencies=[],
        dependents=["x", "y", "z"],
        component_score=7,
        component_size=1,
    )

    flags = risk_flags(facts)

    assert "test_file" in flags
    assert "central_file" not in flags


def test_risk_flags_empty_for_low_signal_file() -> None:
    facts = base_structural_facts(
        path="src/lib/helpers.py",
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
    )

    assert risk_flags(facts) == []


# ── risk_score_and_reasoning ──────────────────────────────────────────────────

def test_risk_score_and_reasoning_accumulates_expected_reasons_and_flags() -> None:
    score, reasons, flags = risk_score_and_reasoning(
        path="src/main.py",
        dependencies=["a", "b", "c", "d", "e"],
        dependents=["x", "y", "z", "w", "q"],
        component_score=6,
        component_size=3,
    )

    assert score == 6
    assert "has_dependents" in flags
    assert "high_fan_out" in flags
    assert "cyclic_component" in flags
    assert "application_entrypoint" in flags
    assert "high_component_score" in flags

    assert "File has 5 dependents." in reasons
    assert "File is imported by many other files." in reasons
    assert "File is part of a cyclic component of size 3." in reasons
    assert "Architectural component score is 6." in reasons
    assert "File appears to be an application entrypoint or execution boundary." in reasons
    assert "File has high fan-out with 5 dependencies." in reasons


def test_risk_score_and_reasoning_adds_role_specific_integration_reason() -> None:
    score, reasons, flags = risk_score_and_reasoning(
        path="src/boundary/client.py",
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        file_role=INTEGRATION_ADAPTER,
    )

    assert score == 1
    assert "integration_adapter" in flags
    assert "File adapts an external integration or service boundary." in reasons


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


def test_risk_score_and_reasoning_damps_test_files() -> None:
    score, reasons, flags = risk_score_and_reasoning(
        path="tests/test_main.py",
        dependencies=["a", "b", "c", "d", "e"],
        dependents=["x", "y", "z", "w", "q"],
        component_score=6,
        component_size=3,
    )

    assert "test_file" in flags
    assert "Test/supporting file; structural centrality is less likely to represent production risk." in reasons
    assert score < 6


# ── review_focus_score ────────────────────────────────────────────────────────

def test_review_focus_score_accumulates_semantic_and_structural_signals() -> None:
    semantic_changes = [
        SemanticChange(kind="signature_changed", item_kind="Function", item_name="run", detail="signature changed"),
        SemanticChange(kind="item_removed", item_kind="Function", item_name="old_fn", detail="removed"),
        SemanticChange(kind="item_added", item_kind="Function", item_name="new_fn", detail="added"),
        SemanticChange(kind="file_deleted", item_kind="file", item_name="", detail="deleted"),
    ]

    patch = "\n".join(["line"] * 82)

    score, reasons = review_focus_score(
        path="src/main.py",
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
    assert "File is in a cyclic architectural component." in reasons
    assert "Application entrypoint or execution-boundary file." in reasons
    assert "Architecturally central file." in reasons
    assert "Large patch." in reasons


def test_review_focus_score_adds_role_specific_domain_reason() -> None:
    changes = [
        SemanticChange(
            kind="item_added",
            item_kind="Function",
            item_name="apply_rules",
            detail="added",
        )
    ]

    score, reasons = review_focus_score(
        path="src/domain/rules.py",
        semantic_changes=changes,
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=None,
        file_role=DOMAIN_LOGIC,
    )

    assert score == 3
    assert "Core domain logic changed." in reasons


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
        SemanticChange(kind="something_else", item_kind="Function", item_name="x", detail="unknown"),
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


def test_review_focus_score_damps_test_files() -> None:
    changes = [
        SemanticChange(
            kind="signature_changed",
            item_kind="Function",
            item_name="test_endpoint",
            detail="signature changed",
            old_value="def test_endpoint(): ...",
            new_value="def test_endpoint(config): ...",
        )
    ]

    score, reasons = review_focus_score(
        path="tests/test_api.py",
        semantic_changes=changes,
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=None,
    )

    assert score == 3
    assert "Signature changed." in reasons
    assert "Test/supporting file; source changes usually deserve review first." in reasons


# ── _decorator_focus_weight ───────────────────────────────────────────────────

def test_decorator_focus_weight_returns_high_for_auth_decorator() -> None:
    weight, reason = _decorator_focus_weight(None, ("@login_required",))

    assert weight == 4
    assert reason == "Sensitive decorator semantics changed."


def test_decorator_focus_weight_returns_high_for_permission_decorator() -> None:
    weight, reason = _decorator_focus_weight(("@permission_required('admin')",), ())

    assert weight == 4
    assert reason == "Sensitive decorator semantics changed."


def test_decorator_focus_weight_returns_high_for_route_decorator() -> None:
    weight, reason = _decorator_focus_weight(None, ("@app.route('/api/v1')",))

    assert weight == 4
    assert reason == "Sensitive decorator semantics changed."


def test_decorator_focus_weight_returns_high_for_transaction_decorator() -> None:
    weight, reason = _decorator_focus_weight(("@transaction.atomic",), ("@transaction.atomic",))

    assert weight == 4
    assert reason == "Sensitive decorator semantics changed."


def test_decorator_focus_weight_returns_medium_for_cache_decorator() -> None:
    weight, reason = _decorator_focus_weight(("@cached(ttl=30)",), ("@cached(ttl=60)",))

    assert weight == 3
    assert reason == "Behavioral decorator semantics changed."


def test_decorator_focus_weight_returns_medium_for_retry_decorator() -> None:
    weight, reason = _decorator_focus_weight(None, ("@retry(max_attempts=3)",))

    assert weight == 3
    assert reason == "Behavioral decorator semantics changed."


def test_decorator_focus_weight_returns_medium_for_trace_decorator() -> None:
    weight, reason = _decorator_focus_weight(("@trace",), ())

    assert weight == 3
    assert reason == "Behavioral decorator semantics changed."


def test_decorator_focus_weight_returns_default_for_unknown_decorator() -> None:
    weight, reason = _decorator_focus_weight(("@my_custom_decorator",), ())

    assert weight == 2
    assert reason == "Decorator semantics changed."


def test_decorator_focus_weight_returns_default_for_empty_values() -> None:
    weight, reason = _decorator_focus_weight((), ())

    assert weight == 2
    assert reason == "Decorator semantics changed."


def test_decorator_focus_weight_uses_highest_tier_across_combined_decorators() -> None:
    weight, reason = _decorator_focus_weight(("@cached(ttl=30)",), ("@login_required",))

    assert weight == 4
    assert reason == "Sensitive decorator semantics changed."


# ── review_focus_score decorator integration ──────────────────────────────────

def test_review_focus_score_sensitive_decorator_added_scores_four() -> None:
    changes = [
        SemanticChange(
            kind="decorator_added",
            item_kind="Function",
            item_name="endpoint",
            detail="Decorators added: `@login_required`.",
            new_value=("@login_required",),
        )
    ]

    score, reasons = review_focus_score(
        path="src/api.py",
        semantic_changes=changes,
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=None,
    )

    assert score == 4
    assert "Sensitive decorator semantics changed." in reasons


def test_review_focus_score_behavioral_decorator_removed_scores_three() -> None:
    changes = [
        SemanticChange(
            kind="decorator_removed",
            item_kind="Function",
            item_name="fetch",
            detail="Decorators removed: `@cached(ttl=60)`.",
            old_value=("@cached(ttl=60)",),
        )
    ]

    score, reasons = review_focus_score(
        path="src/service.py",
        semantic_changes=changes,
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=None,
    )

    assert score == 3
    assert "Behavioral decorator semantics changed." in reasons


def test_review_focus_score_unknown_decorator_changed_scores_two() -> None:
    changes = [
        SemanticChange(
            kind="decorator_changed",
            item_kind="Function",
            item_name="process",
            detail="Decorators changed from `@my_decorator` to `@other_decorator`.",
            old_value=("@my_decorator",),
            new_value=("@other_decorator",),
        )
    ]

    score, reasons = review_focus_score(
        path="src/worker.py",
        semantic_changes=changes,
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=None,
    )

    assert score == 2
    assert "Decorator semantics changed." in reasons


def test_review_focus_score_path_changed_scores_two() -> None:
    changes = [
        SemanticChange(
            kind="path_changed",
            item_kind="file",
            item_name="new/path.py",
            detail="Path changed from `old/path.py` to `new/path.py`.",
        )
    ]

    score, reasons = review_focus_score(
        path="new/path.py",
        semantic_changes=changes,
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=None,
    )

    assert score == 2
    assert "File path changed." in reasons


# ── is_annotation_only_change ────────────────────────────────────────────────

def test_is_annotation_only_change_detects_return_annotation_addition() -> None:
    change = SemanticChange(
        kind="signature_changed",
        item_kind="Function",
        item_name="safe_skeleton",
        detail="Signature changed.",
        old_value="def safe_skeleton(repo_root: Path, rel: str)",
        new_value="def safe_skeleton(repo_root: Path, rel: str) -> tuple[str | None, str | None, list[str]]",
    )
    assert is_annotation_only_change(change) is True


def test_is_annotation_only_change_detects_parameter_annotation_only_change() -> None:
    change = SemanticChange(
        kind="signature_changed",
        item_kind="Function",
        item_name="run",
        detail="Signature changed.",
        old_value="def run(config, retries=3)",
        new_value="def run(config: Config, retries: int = 3)",
    )
    assert is_annotation_only_change(change) is True


def test_is_annotation_only_change_returns_false_for_parameter_change() -> None:
    change = SemanticChange(
        kind="signature_changed",
        item_kind="Function",
        item_name="run",
        detail="Signature changed.",
        old_value="def run(self)",
        new_value="def run(self, config: Config)",
    )
    assert is_annotation_only_change(change) is False


def test_is_annotation_only_change_returns_false_for_non_signature_kind() -> None:
    change = SemanticChange(
        kind="item_added",
        item_kind="Function",
        item_name="new_fn",
        detail="New Function added.",
        new_value="def new_fn(): ...",
    )
    assert is_annotation_only_change(change) is False


def test_is_annotation_only_change_returns_false_when_values_are_none() -> None:
    change = SemanticChange(
        kind="signature_changed",
        item_kind="Function",
        item_name="fn",
        detail="Signature changed.",
    )
    assert is_annotation_only_change(change) is False


# ── annotation-only scoring integration ───────────────────────────────────────

def test_review_focus_score_annotation_only_signature_change_scores_one() -> None:
    changes = [
        SemanticChange(
            kind="signature_changed",
            item_kind="Function",
            item_name="safe_skeleton",
            detail="Signature changed.",
            old_value="def safe_skeleton(repo_root: Path, rel: str)",
            new_value="def safe_skeleton(repo_root: Path, rel: str) -> tuple[str | None, str | None, list[str]]",
        ),
    ]

    score, reasons = review_focus_score(
        path="src/skeletons.py",
        semantic_changes=changes,
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=None,
    )

    assert score == 1
    assert "Annotation-only signature change." in reasons
    assert "Signature changed." not in reasons


def test_review_focus_score_real_signature_change_still_scores_four() -> None:
    changes = [
        SemanticChange(
            kind="signature_changed",
            item_kind="Function",
            item_name="run",
            detail="Signature changed.",
            old_value="def run(self)",
            new_value="def run(self, config: Config)",
        ),
    ]

    score, reasons = review_focus_score(
        path="src/app.py",
        semantic_changes=changes,
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=None,
    )

    assert score == 4
    assert "Signature changed." in reasons
    assert "Annotation-only signature change." not in reasons


def test_base_structural_facts_uses_policy_test_role_when_provided() -> None:
    facts = base_structural_facts(
        path="src/handlers/request.py",
        dependencies=[],
        dependents=["x", "y", "z"],
        component_score=7,
        component_size=1,
        file_role=TEST_SUPPORT,
    )

    assert facts["is_test_file"] is True


def test_review_focus_score_applies_test_penalty_for_policy_classified_test_support() -> None:
    changes = [
        SemanticChange(
            kind="signature_changed",
            item_kind="Function",
            item_name="request_case",
            detail="Signature changed.",
            old_value="def request_case(): ...",
            new_value="def request_case(config): ...",
        )
    ]

    score, reasons = review_focus_score(
        path="qa/request_case.py",
        semantic_changes=changes,
        dependencies=[],
        dependents=[],
        component_score=1,
        component_size=1,
        patch=None,
        file_role=TEST_SUPPORT,
    )

    assert score == 3
    assert "Test/supporting file; source changes usually deserve review first." in reasons
