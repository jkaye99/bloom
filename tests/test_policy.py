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
from bloom.roles import CORE_CONTRACT, RUNTIME_ORCHESTRATION
from bloom.settings import BloomSettings


def test_match_role_rule_supports_glob_and_regex() -> None:
    assert match_role_rule(
        "src/providers/openai.py",
        RoleRule(match_type="glob", pattern="**/providers/**", role="provider"),
    ) is True
    assert match_role_rule(
        "src/providers/openai.py",
        RoleRule(match_type="regex", pattern=r"providers", role="provider"),
    ) is True


def test_first_matching_rule_within_tier_wins() -> None:
    rules = [
        RoleRule(match_type="glob", pattern="**/*.py", role="general_python"),
        RoleRule(match_type="glob", pattern="**/providers/**", role="provider"),
    ]

    matched = first_matching_rule("src/providers/openai.py", rules)

    assert matched is not None
    assert matched.role == "general_python"


def test_classify_path_uses_fixed_precedence() -> None:
    policy = ReviewPolicy(
        exact_path_overrides={"src/providers/openai.py": "exact_override"},
        repo_rules=[RoleRule(match_type="glob", pattern="**/providers/**", role="repo_role")],
        settings_rules=[RoleRule(match_type="glob", pattern="**/providers/**", role="settings_role")],
        builtin_rules=[RoleRule(match_type="glob", pattern="**/providers/**", role="builtin_role")],
    )

    assert classify_path("src/providers/openai.py", policy) == "exact_override"
    assert classify_path("src/providers/other.py", policy) == "repo_role"
    assert classify_path("src/other.py", policy) == "general_source"




def test_classify_path_normalizes_once_at_call_boundary() -> None:
    policy = ReviewPolicy(
        exact_path_overrides={"src/app.py": "exact_override"},
        repo_rules=[RoleRule(match_type="glob", pattern="src/**/*.py", role="repo_role")],
    )

    assert classify_path(r".\src\app.py", policy) == "exact_override"
    assert classify_path(r".\src\other.py", policy) == "repo_role"

def test_classify_path_exact_override_beats_repo_rule() -> None:
    policy = ReviewPolicy(
        exact_path_overrides={"src/service.py": "exact_role"},
        repo_rules=[RoleRule(match_type="glob", pattern="src/**", role="repo_role")],
    )

    assert classify_path("src/service.py", policy) == "exact_role"


def test_classify_path_repo_rule_beats_settings_rule() -> None:
    policy = ReviewPolicy(
        repo_rules=[RoleRule(match_type="glob", pattern="src/**", role="repo_role")],
        settings_rules=[RoleRule(match_type="glob", pattern="src/**", role="settings_role")],
    )

    assert classify_path("src/service.py", policy) == "repo_role"


def test_classify_path_settings_rule_beats_builtin_rule() -> None:
    policy = ReviewPolicy(
        settings_rules=[RoleRule(match_type="glob", pattern="scripts/**", role="settings_role")],
        builtin_rules=[RoleRule(match_type="glob", pattern="scripts/**", role="builtin_role")],
    )

    assert classify_path("scripts/run.py", policy) == "settings_role"


def test_first_match_within_repo_rules_wins() -> None:
    policy = ReviewPolicy(
        repo_rules=[
            RoleRule(match_type="glob", pattern="src/special/**", role="repo_first"),
            RoleRule(match_type="glob", pattern="src/special/**", role="repo_second"),
        ]
    )

    assert classify_path("src/special/handler.py", policy) == "repo_first"


def test_first_match_within_settings_rules_wins() -> None:
    policy = ReviewPolicy(
        settings_rules=[
            RoleRule(match_type="glob", pattern="tools/**", role="settings_first"),
            RoleRule(match_type="glob", pattern="tools/**", role="settings_second"),
        ]
    )

    assert classify_path("tools/build.py", policy) == "settings_first"


def test_first_match_within_builtin_rules_wins() -> None:
    policy = ReviewPolicy(
        builtin_rules=[
            RoleRule(match_type="glob", pattern="pkg/**", role="builtin_first"),
            RoleRule(match_type="glob", pattern="pkg/**", role="builtin_second"),
        ]
    )

    assert classify_path("pkg/module.py", policy) == "builtin_first"


def test_merge_policies_uses_ordered_union_and_repo_precedence() -> None:
    base = ReviewPolicy(
        exact_path_overrides={"src/app.py": "base_app", "src/a.py": "base_a"},
        repo_rules=[RoleRule(match_type="glob", pattern="**/*.py", role="base_repo")],
        settings_rules=[RoleRule(match_type="glob", pattern="**/*.py", role="base_settings")],
        builtin_rules=[RoleRule(match_type="glob", pattern="**/*.py", role="base_builtin")],
        analysis_exclude_roots=["node_modules", ".venv"],
        analysis_exclude_globs=["**/*.lock", "**/*.min.js"],
    )
    repo = ReviewPolicy(
        exact_path_overrides={"src/app.py": "repo_app", "src/b.py": "repo_b"},
        repo_rules=[RoleRule(match_type="glob", pattern="src/**/*.py", role="repo_repo")],
        settings_rules=[RoleRule(match_type="glob", pattern="src/**/*.py", role="repo_settings")],
        builtin_rules=[RoleRule(match_type="glob", pattern="src/**/*.py", role="repo_builtin")],
        analysis_exclude_roots=["dist", ".venv"],
        analysis_exclude_globs=["**/*.generated.py", "**/*.min.js"],
    )

    merged = merge_policies(base, repo)

    assert merged.exact_path_overrides == {
        "src/app.py": "repo_app",
        "src/a.py": "base_a",
        "src/b.py": "repo_b",
    }
    assert [rule.role for rule in merged.repo_rules] == ["repo_repo", "base_repo"]
    assert [rule.role for rule in merged.settings_rules] == ["repo_settings", "base_settings"]
    assert [rule.role for rule in merged.builtin_rules] == ["repo_builtin", "base_builtin"]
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
                'role = "service_source"',
                "",
                "[exact_path_overrides]",
                '"src/service.py" = "runtime_orchestration"',
            ]
        ),
        encoding="utf-8",
    )

    policy = load_repo_policy(tmp_path)

    assert policy.exact_path_overrides == {"src/service.py": RUNTIME_ORCHESTRATION}
    assert policy.repo_rules == [
        RoleRule(match_type="glob", pattern="src/**", role="service_source")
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
                'role = "service_source"',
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
            {"match_type": "glob", "pattern": "services/**", "role": "service_layer"},
        ],
        analysis_exclude_roots=["tmp", "coverage"],
        analysis_exclude_globs=["**/*.snap"],
        source_root_candidates=["services"],
        test_root_candidates=["spec"],
    )

    policy = settings.to_review_policy()

    assert policy.settings_rules == [
        RoleRule(match_type="glob", pattern="services/**", role="service_layer"),
    ]
    assert policy.analysis_exclude_roots[:2] == ["node_modules", "dist"]
    assert "coverage" in policy.analysis_exclude_roots
    assert policy.analysis_exclude_roots[-1] == "tmp"
    assert policy.analysis_exclude_globs == ["**/*.snap"]
    assert policy.source_root_candidates == ["src", "app", "lib", "services"]
    assert policy.test_root_candidates == ["tests", "test", "spec"]
    assert policy.builtin_rules


def test_merge_policies_exact_override_conflict_prefers_repo_layer() -> None:
    base = ReviewPolicy(exact_path_overrides={"src/app.py": "base_role"})
    repo = ReviewPolicy(exact_path_overrides={"src/app.py": "repo_role"})

    merged = merge_policies(base, repo)

    assert merged.exact_path_overrides["src/app.py"] == "repo_role"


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
        settings_rules=[RoleRule(match_type="glob", pattern="**/*.py", role="base_first")],
    )
    repo = ReviewPolicy(
        settings_rules=[RoleRule(match_type="glob", pattern="**/*.py", role="repo_first")],
    )

    merged = merge_policies(base, repo)

    assert [rule.role for rule in merged.settings_rules] == ["repo_first", "base_first"]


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
                'role = "repo_source"',
                "",
                "[exact_path_overrides]",
                '"src/service.py" = "core_contract"',
            ]
        ),
        encoding="utf-8",
    )
    settings = BloomSettings(
        settings_rules=[
            {"match_type": "glob", "pattern": "services/**", "role": "service_layer"},
        ],
        analysis_exclude_roots=["tmp"],
    )

    resolved = resolve_review_policy(tmp_path, settings)

    assert resolved.exact_path_overrides["src/service.py"] == CORE_CONTRACT
    assert [rule.role for rule in resolved.repo_rules] == ["repo_source"]
    assert [rule.role for rule in resolved.settings_rules] == ["service_layer"]
    assert resolved.analysis_exclude_roots[-1] == "tmp"
    assert resolved.analysis_exclude_globs == ["**/*.golden"]


def test_merge_policies_root_candidates_use_ordered_union() -> None:
    base = ReviewPolicy(source_root_candidates=["src", "lib"], test_root_candidates=["tests"])
    repo = ReviewPolicy(source_root_candidates=["lib", "services"], test_root_candidates=["tests", "spec"])

    merged = merge_policies(base, repo)

    assert merged.source_root_candidates == ["src", "lib", "services"]
    assert merged.test_root_candidates == ["tests", "spec"]
