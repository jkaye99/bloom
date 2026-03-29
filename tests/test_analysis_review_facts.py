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
    ANALYSIS_ENGINE,
    APPLICATION_ENTRYPOINT,
    CONFIGURATION,
    DATA_CONTRACT,
    INTERFACE_LAYER,
    DOMAIN_LOGIC,
    GENERAL_SOURCE,
    INTEGRATION_ADAPTER,
    PERSISTENCE,
    PROMPT_CONTRACT,
    TEST_SUPPORT,
    WORKFLOW_ORCHESTRATION,
)


def test_derive_file_role_uses_builtin_policy_defaults() -> None:
    policy = builtin_default_policy()

    assert derive_file_role("bloom/cli.py", policy) == APPLICATION_ENTRYPOINT
    assert derive_file_role("bloom/app.py", policy) == GENERAL_SOURCE
    assert derive_file_role("bloom/providers/factory.py", policy) == INTEGRATION_ADAPTER
    assert derive_file_role("bloom/memory.py", policy) == PERSISTENCE
    assert derive_file_role("bloom/settings.py", policy) == CONFIGURATION
    assert derive_file_role("bloom/prompts/scout.py", policy) == PROMPT_CONTRACT
    assert derive_file_role("bloom/analysis/packet_builder.py", policy) == ANALYSIS_ENGINE
    assert derive_file_role("bloom/models.py", policy) == DATA_CONTRACT
    assert derive_file_role("tests/test_app.py", policy) == TEST_SUPPORT


def test_derive_file_role_uses_policy_precedence() -> None:
    policy = ReviewPolicy(
        exact_path_overrides={"src/service.py": "application_entrypoint"},
        repo_rules=[RoleRule(match_type="glob", pattern="src/**", role="domain_logic")],
        settings_rules=[RoleRule(match_type="glob", pattern="lib/**", role="configuration")],
        builtin_rules=[RoleRule(match_type="glob", pattern="app/**", role="tooling_automation")],
    )

    assert derive_file_role("src/service.py", policy) == "application_entrypoint"
    assert derive_file_role("src/other.py", policy) == "domain_logic"
    assert derive_file_role("lib/helper.py", policy) == "configuration"
    assert derive_file_role("app/main.py", policy) == "tooling_automation"


def test_derive_file_role_rejects_noncanonical_roles() -> None:
    with pytest.raises(ValueError) as exc_info:
        ReviewPolicy(
            settings_rules=[
                RoleRule(match_type="glob", pattern="src/ingest/**", role="custom_ingestion"),
            ]
        )

    assert "RoleRule.role must be one of" in str(exc_info.value)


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
        file_role=WORKFLOW_ORCHESTRATION,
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

    assert facts.file_role == APPLICATION_ENTRYPOINT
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


def test_derive_review_facts_uses_canonical_role_without_failing() -> None:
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
                RoleRule(match_type="glob", pattern="src/serve/**", role="interface_layer")
            ]
        ),
    )

    assert facts.file_role == INTERFACE_LAYER
    assert facts.change_kind == "behavior_update"
    assert facts.is_behavioral is True
    assert facts.behavior_reasons == [
        "New behavior-bearing code was added to a core execution, integration, or domain file.",
        "Changed file sits on an interface or request-handling boundary.",
    ]


def test_derive_review_facts_keeps_domain_logic_addition_structural_without_other_signals() -> None:
    facts = derive_review_facts(
        path="src/domain/rules.py",
        status="M",
        semantic_changes=[
            SemanticChange(
                kind="item_added",
                item_kind="Function",
                item_name="apply_rules",
                detail="added",
            )
        ],
        dependencies=[],
        dependents=[],
        cluster_members=["src/domain/rules.py"],
        changed_test_contexts={},
        policy=ReviewPolicy(
            settings_rules=[RoleRule(match_type="glob", pattern="src/domain/**", role=DOMAIN_LOGIC)]
        ),
    )

    assert facts.file_role == DOMAIN_LOGIC
    assert facts.is_behavioral is False
    assert facts.change_kind == "structural_update"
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
