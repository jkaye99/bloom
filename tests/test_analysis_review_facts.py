from __future__ import annotations

from bloom.analysis.review_facts import (
    ChangedTestContext,
    derive_file_role,
    derive_related_changed_tests,
    derive_review_facts,
)
from bloom.models import SemanticChange


def test_derive_file_role_classifies_common_bloom_paths() -> None:
    assert derive_file_role("bloom/app.py") == "runtime_orchestration"
    assert derive_file_role("bloom/providers/factory.py") == "provider_behavior"
    assert derive_file_role("bloom/memory.py") == "persistence"
    assert derive_file_role("bloom/settings.py") == "settings_configuration"
    assert derive_file_role("bloom/prompts/scout.py") == "prompt_contract"
    assert derive_file_role("bloom/analysis/packet_builder.py") == "analysis_boundary"
    assert derive_file_role("bloom/models.py") == "core_contract"
    assert derive_file_role("tests/test_app.py") == "test_support"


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
        file_role="runtime_orchestration",
        dependencies=["bloom/models.py"],
        dependents=["bloom/cli.py"],
        changed_test_contexts=changed_tests,
    )

    assert related == ["tests/test_app.py"]


def test_derive_review_facts_marks_runtime_signature_change_as_behavioral() -> None:
    facts = derive_review_facts(
        path="bloom/app.py",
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
        dependents=["bloom/cli.py"],
        cluster_members=["bloom/app.py", "bloom/review.py"],
        changed_test_contexts={
            "tests/test_app.py": ChangedTestContext(
                path="tests/test_app.py",
                dependencies=("bloom/app.py",),
                dependents=(),
            )
        },
    )

    assert facts.file_role == "runtime_orchestration"
    assert facts.change_kind == "behavior_update"
    assert facts.is_behavioral is True
    assert facts.cluster_id == "cluster:bloom/app.py"
    assert facts.cluster_members == ["bloom/app.py", "bloom/review.py"]
    assert facts.related_changed_tests == ["tests/test_app.py"]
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
    )

    assert facts.file_role == "test_support"
    assert facts.change_kind == "test_update"
    assert facts.is_behavioral is False
    assert facts.related_changed_tests == []
    assert facts.behavior_reasons == ["Changed file is a test/support file."]
