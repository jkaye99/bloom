from __future__ import annotations

from pathlib import Path

import pytest

from bloom.policy import (
    ReviewPolicy,
    RoleRule,
    classify_path,
    first_matching_rule,
    load_repo_policy,
    match_role_rule,
    merge_policies,
    resolve_review_policy,
)
from bloom.repo_config import RepoPolicyConfigError
from bloom.roles import (
    APPLICATION_ENTRYPOINT,
    CONFIGURATION,
    DATA_CONTRACT,
    DOMAIN_LOGIC,
    INTEGRATION_ADAPTER,
    PACKAGE_BOUNDARY,
    PERSISTENCE,
    TOOLING_AUTOMATION,
    UI_PRESENTATION,
    WORKFLOW_ORCHESTRATION,
)
from bloom.settings import BloomSettings


def test_match_role_rule_supports_glob_and_regex() -> None:
    assert match_role_rule(
        "src/providers/openai.py",
        RoleRule(match_type="glob", pattern="**/providers/**", role="integration_adapter"),
    ) is True
    assert match_role_rule(
        "src/providers/openai.py",
        RoleRule(match_type="regex", pattern=r"providers", role="integration_adapter"),
    ) is True


def test_first_matching_rule_within_tier_wins() -> None:
    rules = [
        RoleRule(match_type="glob", pattern="**/*.py", role="domain_logic"),
        RoleRule(match_type="glob", pattern="**/providers/**", role="integration_adapter"),
    ]

    matched = first_matching_rule("src/providers/openai.py", rules)

    assert matched is not None
    assert matched.role == DOMAIN_LOGIC


def test_classify_path_uses_fixed_precedence() -> None:
    policy = ReviewPolicy(
        exact_path_overrides={"src/providers/openai.py": "application_entrypoint"},
        repo_rules=[RoleRule(match_type="glob", pattern="**/providers/**", role="domain_logic")],
        settings_rules=[RoleRule(match_type="glob", pattern="**/providers/**", role="configuration")],
        builtin_rules=[RoleRule(match_type="glob", pattern="**/providers/**", role="tooling_automation")],
    )

    assert classify_path("src/providers/openai.py", policy) == APPLICATION_ENTRYPOINT
    assert classify_path("src/providers/other.py", policy) == DOMAIN_LOGIC
    assert classify_path("src/other.py", policy) == "general_source"




def test_classify_path_normalizes_once_at_call_boundary() -> None:
    policy = ReviewPolicy(
        exact_path_overrides={"src/app.py": "application_entrypoint"},
        repo_rules=[RoleRule(match_type="glob", pattern="src/**", role="domain_logic")],
    )

    assert classify_path(r".\src\app.py", policy) == APPLICATION_ENTRYPOINT
    assert classify_path(r".\src\other.py", policy) == DOMAIN_LOGIC

def test_classify_path_exact_override_beats_repo_rule() -> None:
    policy = ReviewPolicy(
        exact_path_overrides={"src/service.py": "application_entrypoint"},
        repo_rules=[RoleRule(match_type="glob", pattern="src/**", role="domain_logic")],
    )

    assert classify_path("src/service.py", policy) == APPLICATION_ENTRYPOINT


def test_classify_path_repo_rule_beats_settings_rule() -> None:
    policy = ReviewPolicy(
        repo_rules=[RoleRule(match_type="glob", pattern="src/**", role="domain_logic")],
        settings_rules=[RoleRule(match_type="glob", pattern="src/**", role="configuration")],
    )

    assert classify_path("src/service.py", policy) == DOMAIN_LOGIC


def test_classify_path_settings_rule_beats_builtin_rule() -> None:
    policy = ReviewPolicy(
        settings_rules=[RoleRule(match_type="glob", pattern="scripts/**", role="configuration")],
        builtin_rules=[RoleRule(match_type="glob", pattern="scripts/**", role="tooling_automation")],
    )

    assert classify_path("scripts/run.py", policy) == CONFIGURATION


def test_first_match_within_repo_rules_wins() -> None:
    policy = ReviewPolicy(
        repo_rules=[
            RoleRule(match_type="glob", pattern="src/special/**", role="domain_logic"),
            RoleRule(match_type="glob", pattern="src/special/**", role="integration_adapter"),
        ]
    )

    assert classify_path("src/special/handler.py", policy) == "domain_logic"


def test_first_match_within_settings_rules_wins() -> None:
    policy = ReviewPolicy(
        settings_rules=[
            RoleRule(match_type="glob", pattern="tools/**", role="configuration"),
            RoleRule(match_type="glob", pattern="tools/**", role="persistence"),
        ]
    )

    assert classify_path("tools/build.py", policy) == "configuration"


def test_first_match_within_builtin_rules_wins() -> None:
    policy = ReviewPolicy(
        builtin_rules=[
            RoleRule(match_type="glob", pattern="pkg/**", role="package_boundary"),
            RoleRule(match_type="glob", pattern="pkg/**", role="ui_presentation"),
        ]
    )

    assert classify_path("pkg/module.py", policy) == "package_boundary"


def test_merge_policies_uses_ordered_union_and_repo_precedence() -> None:
    base = ReviewPolicy(
        exact_path_overrides={"src/app.py": "application_entrypoint", "src/a.py": "domain_logic"},
        repo_rules=[RoleRule(match_type="glob", pattern="**/*.py", role="domain_logic")],
        settings_rules=[RoleRule(match_type="glob", pattern="**/*.py", role="configuration")],
        builtin_rules=[RoleRule(match_type="glob", pattern="**/*.py", role="tooling_automation")],
        analysis_exclude_roots=["node_modules", ".venv"],
        analysis_exclude_globs=["**/*.lock", "**/*.min.js"],
    )
    repo = ReviewPolicy(
        exact_path_overrides={"src/app.py": "workflow_orchestration", "src/b.py": "integration_adapter"},
        repo_rules=[RoleRule(match_type="glob", pattern="src/**", role="integration_adapter")],
        settings_rules=[RoleRule(match_type="glob", pattern="src/**", role="persistence")],
        builtin_rules=[RoleRule(match_type="glob", pattern="src/**", role="data_contract")],
        analysis_exclude_roots=["dist", ".venv"],
        analysis_exclude_globs=["**/*.generated.py", "**/*.min.js"],
    )

    merged = merge_policies(base, repo)

    assert merged.exact_path_overrides == {
        "src/app.py": WORKFLOW_ORCHESTRATION,
        "src/a.py": DOMAIN_LOGIC,
        "src/b.py": INTEGRATION_ADAPTER,
    }
    assert [rule.role for rule in merged.repo_rules] == [INTEGRATION_ADAPTER, DOMAIN_LOGIC]
    assert [rule.role for rule in merged.settings_rules] == [PERSISTENCE, CONFIGURATION]
    assert [rule.role for rule in merged.builtin_rules] == [DATA_CONTRACT, TOOLING_AUTOMATION]
    assert merged.analysis_exclude_roots == ["node_modules", ".venv", "dist"]
    assert merged.analysis_exclude_globs == ["**/*.lock", "**/*.min.js", "**/*.generated.py"]
    assert merged.source_root_candidates == []
    assert merged.test_root_candidates == []


def test_load_repo_policy_returns_empty_when_file_missing(tmp_path: Path) -> None:
    assert load_repo_policy(tmp_path) == ReviewPolicy()


def test_load_repo_policy_parses_repo_local_bloom_toml(tmp_path: Path) -> None:
    (tmp_path / ".bloom.toml").write_text(
        "\n".join(
            [
                'analysis_exclude_roots = ["tmp", "coverage"]',
                'analysis_exclude_globs = ["**/*.snap"]',
                'source_root_candidates = ["services"]',
                'test_root_candidates = ["spec"]',
                "",
                "[[repo_rules]]",
                'match_type = "glob"',
                'pattern = "src/**"',
                'role = "domain_logic"',
                "",
                "[exact_path_overrides]",
                '"src/service.py" = "workflow_orchestration"',
            ]
        ),
        encoding="utf-8",
    )

    policy = load_repo_policy(tmp_path)

    assert policy.exact_path_overrides == {"src/service.py": WORKFLOW_ORCHESTRATION}
    assert policy.repo_rules == [
        RoleRule(match_type="glob", pattern="src/**", role=DOMAIN_LOGIC)
    ]
    assert policy.analysis_exclude_roots == ["tmp", "coverage"]
    assert policy.analysis_exclude_globs == ["**/*.snap"]
    assert policy.source_root_candidates == ["services"]
    assert policy.test_root_candidates == ["spec"]


def test_load_repo_policy_raises_actionable_error_for_invalid_toml(tmp_path: Path) -> None:
    (tmp_path / ".bloom.toml").write_text(
        'analysis_exclude_roots = ["tmp"\n',
        encoding="utf-8",
    )

    with pytest.raises(RepoPolicyConfigError) as exc_info:
        load_repo_policy(tmp_path)

    message = str(exc_info.value)
    assert ".bloom.toml" in message
    assert "Failed to parse Bloom repo policy" in message


def test_load_repo_policy_raises_actionable_error_for_invalid_shape(tmp_path: Path) -> None:
    (tmp_path / ".bloom.toml").write_text(
        "\n".join(
            [
                "[[repo_rules]]",
                'match_type = "segment"',
                'pattern = "src/**"',
                'role = "domain_logic"',
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(RepoPolicyConfigError) as exc_info:
        load_repo_policy(tmp_path)

    message = str(exc_info.value)
    assert ".bloom.toml" in message
    assert "repo_rules.0.match_type" in message


def test_settings_to_review_policy_includes_builtin_and_settings_layers() -> None:
    settings = BloomSettings(
        settings_rules=[
            {"match_type": "glob", "pattern": "services/**", "role": "domain_logic"},
        ],
        analysis_exclude_roots=["tmp", "coverage"],
        analysis_exclude_globs=["**/*.snap"],
        source_root_candidates=["services"],
        test_root_candidates=["spec"],
    )

    policy = settings.to_review_policy()

    assert policy.settings_rules == [
        RoleRule(match_type="glob", pattern="services/**", role=DOMAIN_LOGIC),
    ]
    assert policy.analysis_exclude_roots[:2] == ["node_modules", "dist"]
    assert "coverage" in policy.analysis_exclude_roots
    assert policy.analysis_exclude_roots[-1] == "tmp"
    assert policy.analysis_exclude_globs == ["**/*.snap"]
    assert policy.source_root_candidates == ["src", "app", "lib", "services"]
    assert policy.test_root_candidates == ["tests", "test", "spec"]
    assert policy.builtin_rules


def test_merge_policies_exact_override_conflict_prefers_repo_layer() -> None:
    base = ReviewPolicy(exact_path_overrides={"src/app.py": "application_entrypoint"})
    repo = ReviewPolicy(exact_path_overrides={"src/app.py": "workflow_orchestration"})

    merged = merge_policies(base, repo)

    assert merged.exact_path_overrides["src/app.py"] == "workflow_orchestration"


def test_merge_policies_exclude_roots_use_ordered_union() -> None:
    base = ReviewPolicy(analysis_exclude_roots=["node_modules", ".venv"])
    repo = ReviewPolicy(analysis_exclude_roots=["dist", ".venv", "build"])

    merged = merge_policies(base, repo)

    assert merged.analysis_exclude_roots == ["node_modules", ".venv", "dist", "build"]


def test_merge_policies_exclude_globs_use_ordered_union() -> None:
    base = ReviewPolicy(analysis_exclude_globs=["**/*.lock", "**/*.snap"])
    repo = ReviewPolicy(analysis_exclude_globs=["**/*.snap", "**/*.generated.py"])

    merged = merge_policies(base, repo)

    assert merged.analysis_exclude_globs == ["**/*.lock", "**/*.snap", "**/*.generated.py"]


def test_merge_policies_same_tier_rules_use_right_hand_precedence() -> None:
    base = ReviewPolicy(
        settings_rules=[RoleRule(match_type="glob", pattern="**/*.py", role="application_entrypoint")],
    )
    repo = ReviewPolicy(
        settings_rules=[RoleRule(match_type="glob", pattern="**/*.py", role="domain_logic")],
    )

    merged = merge_policies(base, repo)

    assert [rule.role for rule in merged.settings_rules] == [DOMAIN_LOGIC, APPLICATION_ENTRYPOINT]


def test_resolve_review_policy_merges_settings_and_repo_layers(
    tmp_path: Path,
) -> None:
    (tmp_path / ".bloom.toml").write_text(
        "\n".join(
            [
                'analysis_exclude_globs = ["**/*.golden"]',
                "",
                "[[repo_rules]]",
                'match_type = "glob"',
                'pattern = "src/**"',
                'role = "domain_logic"',
                "",
                "[exact_path_overrides]",
                '"src/service.py" = "data_contract"',
            ]
        ),
        encoding="utf-8",
    )
    settings = BloomSettings(
        settings_rules=[
            {"match_type": "glob", "pattern": "services/**", "role": "domain_logic"},
        ],
        analysis_exclude_roots=["tmp"],
    )

    resolved = resolve_review_policy(tmp_path, settings)

    assert resolved.exact_path_overrides["src/service.py"] == DATA_CONTRACT
    assert [rule.role for rule in resolved.repo_rules] == [DOMAIN_LOGIC]
    assert [rule.role for rule in resolved.settings_rules] == [DOMAIN_LOGIC]
    assert resolved.analysis_exclude_roots[-1] == "tmp"
    assert resolved.analysis_exclude_globs == ["**/*.golden"]


def test_merge_policies_root_candidates_use_ordered_union() -> None:
    base = ReviewPolicy(source_root_candidates=["src", "lib"], test_root_candidates=["tests"])
    repo = ReviewPolicy(source_root_candidates=["lib", "services"], test_root_candidates=["tests", "spec"])

    merged = merge_policies(base, repo)

    assert merged.source_root_candidates == ["src", "lib", "services"]
    assert merged.test_root_candidates == ["tests", "spec"]


def test_review_policy_rejects_unknown_repo_rule_role() -> None:
    with pytest.raises(ValueError) as exc_info:
        ReviewPolicy(
            repo_rules=[RoleRule(match_type="glob", pattern="src/providers/**", role="provider_boundary")],
        )

    assert "RoleRule.role must be one of" in str(exc_info.value)


def test_builtin_ui_presentation_rule_beats_interface_regex_for_views() -> None:
    from bloom.policy_defaults import builtin_default_policy

    policy = builtin_default_policy()
    assert classify_path("src/views/home.py", policy) == UI_PRESENTATION


def test_role_rule_rejects_unknown_role() -> None:
    with pytest.raises(ValueError) as exc_info:
        RoleRule(match_type="glob", pattern="src/**", role="not_a_real_role")

    assert "RoleRule.role must be one of" in str(exc_info.value)


def test_review_policy_rejects_unknown_exact_override_role() -> None:
    with pytest.raises(ValueError) as exc_info:
        ReviewPolicy(exact_path_overrides={"src/app.py": "not_a_real_role"})

    assert "ReviewPolicy.exact_path_overrides" in str(exc_info.value)
