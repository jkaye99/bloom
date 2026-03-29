from __future__ import annotations

from bloom.policy_defaults import builtin_default_policy, builtin_role_rules


def test_builtin_default_policy_is_generic() -> None:
    policy = builtin_default_policy()

    assert policy.builtin_rules
    assert "node_modules" in policy.analysis_exclude_roots
    assert all("bloom" not in rule.pattern.lower() for rule in policy.builtin_rules)


def test_builtin_role_rules_include_common_test_and_package_patterns() -> None:
    patterns = [rule.pattern for rule in builtin_role_rules()]

    assert "**/tests/**" in patterns
    assert "**/__init__.py" in patterns


def test_builtin_role_rules_classify_views_as_ui_presentation() -> None:
    rules = builtin_role_rules()
    by_pattern = {rule.pattern: rule.role for rule in rules}

    assert "**/views/**" in by_pattern
    assert by_pattern["**/views/**"] == "ui_presentation"
    assert all("view|views" not in rule.pattern for rule in rules if rule.match_type == "regex")
