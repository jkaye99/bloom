from __future__ import annotations

from pathlib import Path

from bloom.commands.policy_output import print_list_section, print_mapping_section, print_rule_section
from bloom.git_tools.refs import discover_repo_root
from bloom.policy import load_repo_policy
from bloom.policy_defaults import builtin_default_policy
from bloom.settings import BloomSettings


def run_explain_policy(*, repo: str | Path, settings: BloomSettings) -> None:
    repo_root = discover_repo_root(Path(repo))
    repo_policy = load_repo_policy(repo_root)
    settings_policy = settings.settings_policy_layer()
    builtin_policy = builtin_default_policy()

    print_mapping_section("Exact path overrides", repo_policy.exact_path_overrides, ".bloom.toml")
    print_rule_section("Repo rules", repo_policy.repo_rules, ".bloom.toml")
    print_rule_section("Settings rules", settings_policy.settings_rules, "settings")
    print_rule_section("Builtin rules", builtin_policy.builtin_rules, "builtins")

    print_list_section("Analysis exclude roots", builtin_policy.analysis_exclude_roots, "builtins")
    print_list_section("Analysis exclude roots", settings_policy.analysis_exclude_roots, "settings")
    print_list_section("Analysis exclude roots", repo_policy.analysis_exclude_roots, ".bloom.toml")

    print_list_section("Analysis exclude globs", builtin_policy.analysis_exclude_globs, "builtins")
    print_list_section("Analysis exclude globs", settings_policy.analysis_exclude_globs, "settings")
    print_list_section("Analysis exclude globs", repo_policy.analysis_exclude_globs, ".bloom.toml")

    print_list_section("Source root candidates", builtin_policy.source_root_candidates, "builtins")
    print_list_section("Source root candidates", settings_policy.source_root_candidates, "settings")
    print_list_section("Source root candidates", repo_policy.source_root_candidates, ".bloom.toml")

    print_list_section("Test root candidates", builtin_policy.test_root_candidates, "builtins")
    print_list_section("Test root candidates", settings_policy.test_root_candidates, "settings")
    print_list_section("Test root candidates", repo_policy.test_root_candidates, ".bloom.toml")

    print("Tip: use `bloom classify <path>` to inspect how a specific file is classified.")
    print("Policy is optional; start with roots and excludes, then add rules only when Bloom needs tuning.")
