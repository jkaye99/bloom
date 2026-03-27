from __future__ import annotations

import pytest

from bloom.analysis.review_facts import (
    ChangedTestContext,
    derive_file_role,
    derive_related_changed_tests,
    derive_review_facts,
)
from bloom.models import SemanticChange
from bloom.policy import ReviewPolicy, RoleRule
from bloom.policy_defaults import builtin_default_policy
from bloom.roles import (
    ANALYSIS_BOUNDARY,
    CORE_CONTRACT,
    PERSISTENCE,
    PROMPT_CONTRACT,
    PROVIDER_BEHAVIOR,
    RUNTIME_ORCHESTRATION,
    SETTINGS_CONFIGURATION,
    TEST_SUPPORT,
    GENERAL_SOURCE,
)


def test_derive_file_role_uses_builtin_policy_defaults() -> None:
    policy = builtin_default_policy()

    assert derive_file_role("bloom/cli.py", policy) == RUNTIME_ORCHESTRATION
    assert derive_file_role("bloom/app.py", policy) == GENERAL_SOURCE
    assert derive_file_role("bloom/providers/factory.py", policy) == PROVIDER_BEHAVIOR
    assert derive_file_role("bloom/memory.py", policy) == PERSISTENCE
    assert derive_file_role("bloom/settings.py", policy) == SETTINGS_CONFIGURATION
    assert derive_file_role("bloom/prompts/scout.py", policy) == PROMPT_CONTRACT
    assert derive_file_role("bloom/analysis/packet_builder.py", policy) == ANALYSIS_BOUNDARY
    assert derive_file_role("bloom/models.py", policy) == CORE_CONTRACT
    assert derive_file_role("tests/test_app.py", policy) == TEST_SUPPORT


def test_derive_file_role_uses_policy_precedence() -> None:
    policy = ReviewPolicy(
        exact_path_overrides={"src/service.py": "exact_role"},
        repo_rules=[RoleRule(match_type="glob", pattern="src/**", role="repo_role")],
        settings_rules=[RoleRule(match_type="glob", pattern="lib/**", role="settings_role")],
        builtin_rules=[RoleRule(match_type="glob", pattern="app/**", role="builtin_role")],
    )

    assert derive_file_role("src/service.py", policy) == "exact_role"
    assert derive_file_role("src/other.py", policy) == "repo_role"
    assert derive_file_role("lib/helper.py", policy) == "settings_role"
    assert derive_file_role("app/main.py", policy) == "builtin_role"


def test_derive_file_role_accepts_custom_roles() -> None:
    policy = ReviewPolicy(
        settings_rules=[
            RoleRule(match_type="glob", pattern="src/ingest/**", role="ingestion_layer"),
            RoleRule(match_type="glob", pattern="src/serve/**", role="serving_layer"),
        ]
    )

    assert derive_file_role("src/ingest/parse.py", policy) == "ingestion_layer"
    assert derive_file_role("src/serve/handler.py", policy) == "serving_layer"


def test_derive_related_changed_tests_prefers_dependency_link_and_name_match() -> None:
    changed_tests = {
        "tests/test_app.py": ChangedTestContext(
            path="tests/test_app.py",
            dependencies=("bloom/app.py",),
            dependents=(),
        ),
        "tests/test_memory.py": ChangedTestContext(
            path="tests/test_memory.py",
            dependencies=("bloom/memory.py",),
            dependents=(),
        ),
    }

    related = derive_related_changed_tests(
        path="bloom/app.py",
        file_role=RUNTIME_ORCHESTRATION,
        dependencies=["bloom/models.py"],
        dependents=["bloom/cli.py"],
        changed_test_contexts=changed_tests,
    )

    assert related == ["tests/test_app.py"]


def test_derive_review_facts_marks_runtime_signature_change_as_behavioral() -> None:
    facts = derive_review_facts(
        path="bloom/cli.py",
        status="M",
        semantic_changes=[
            SemanticChange(
                kind="signature_changed",
                item_kind="Function",
                item_name="run_review_job",
                detail="changed",
                old_value="def run_review_job(): ...",
                new_value="def run_review_job(target): ...",
            )
        ],
        dependencies=["bloom/models.py"],
        dependents=[],
        cluster_members=["bloom/cli.py", "bloom/review.py"],
        changed_test_contexts={
            "tests/test_cli_analysis_config.py": ChangedTestContext(
                path="tests/test_cli_analysis_config.py",
                dependencies=("bloom/cli.py",),
                dependents=(),
            )
        },
        policy=builtin_default_policy(),
    )

    assert facts.file_role == RUNTIME_ORCHESTRATION
    assert facts.change_kind == "behavior_update"
    assert facts.is_behavioral is True
    assert facts.cluster_id == "cluster:bloom/cli.py"
    assert facts.cluster_members == ["bloom/cli.py", "bloom/review.py"]
    assert facts.related_changed_tests == ["tests/test_cli_analysis_config.py"]
    assert facts.behavior_reasons == [
        "Non-annotation signature changes can alter callers or runtime behavior.",
        "Changed file sits on a behavior-bearing runtime boundary.",
    ]


def test_derive_review_facts_marks_test_file_as_non_behavioral_test_update() -> None:
    facts = derive_review_facts(
        path="tests/test_app.py",
        status="M",
        semantic_changes=[
            SemanticChange(
                kind="item_added",
                item_kind="Function",
                item_name="test_run_review_job",
                detail="added",
            )
        ],
        dependencies=["bloom/app.py"],
        dependents=[],
        cluster_members=["tests/test_app.py"],
        changed_test_contexts={},
        policy=builtin_default_policy(),
    )

    assert facts.file_role == TEST_SUPPORT
    assert facts.change_kind == "test_update"
    assert facts.is_behavioral is False
    assert facts.related_changed_tests == []
    assert facts.behavior_reasons == ["Changed file is a test/support file."]


def test_derive_review_facts_uses_custom_role_without_failing() -> None:
    facts = derive_review_facts(
        path="src/serve/handler.py",
        status="M",
        semantic_changes=[
            SemanticChange(
                kind="item_added",
                item_kind="Function",
                item_name="handle_request",
                detail="added",
            )
        ],
        dependencies=[],
        dependents=[],
        cluster_members=["src/serve/handler.py"],
        changed_test_contexts={},
        policy=ReviewPolicy(
            settings_rules=[
                RoleRule(match_type="glob", pattern="src/serve/**", role="serving_layer")
            ]
        ),
    )

    assert facts.file_role == "serving_layer"
    assert facts.change_kind == "structural_update"
    assert facts.is_behavioral is False
    assert facts.behavior_reasons == ["No explicit behavior-bearing rule matched."]


def test_derive_file_role_requires_policy() -> None:
    with pytest.raises(ValueError) as exc_info:
        derive_file_role("src/service.py", None)

    assert "requires an explicit ReviewPolicy" in str(exc_info.value)


def test_derive_review_facts_requires_policy() -> None:
    with pytest.raises(ValueError) as exc_info:
        derive_review_facts(
            path="src/service.py",
            status="M",
            semantic_changes=[],
            dependencies=[],
            dependents=[],
            cluster_members=[],
            changed_test_contexts={},
            policy=None,
        )

    assert "requires an explicit ReviewPolicy" in str(exc_info.value)
