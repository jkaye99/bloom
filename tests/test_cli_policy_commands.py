from __future__ import annotations

from pathlib import Path

from bloom import cli
from bloom.settings import BloomSettings
from tests.helpers.fixture_repos import copy_fixture_repo, init_git_repo


def test_cli_classify_reports_exact_override(monkeypatch, tmp_path: Path, capsys) -> None:
    repo_root = copy_fixture_repo("conflicting_rules", tmp_path)
    init_git_repo(repo_root)

    monkeypatch.setattr(cli, "load_settings", lambda: BloomSettings())

    cli.main(["classify", "src/special/entry.py", "--repo", str(repo_root)])

    output = capsys.readouterr().out
    assert "Path:   src/special/entry.py" in output
    assert "Role:   application_entrypoint" in output
    assert "Tier:   exact_path_overrides" in output
    assert "Rule:   exact  src/special/entry.py  ->  application_entrypoint" in output


def test_cli_classify_reports_repo_rule_and_first_match(monkeypatch, tmp_path: Path, capsys) -> None:
    repo_root = copy_fixture_repo("conflicting_rules", tmp_path)
    init_git_repo(repo_root)

    monkeypatch.setattr(cli, "load_settings", lambda: BloomSettings())

    cli.main(["classify", "src/special/helper.py", "--repo", str(repo_root)])

    output = capsys.readouterr().out
    assert "Role:   domain_logic" in output
    assert "Tier:   repo_rules" in output
    assert "Rule:   glob  src/special/**  ->  domain_logic" in output


def test_cli_classify_reports_builtin_rule_and_template(monkeypatch, tmp_path: Path, capsys) -> None:
    repo_root = copy_fixture_repo("python_service", tmp_path)
    init_git_repo(repo_root)

    monkeypatch.setattr(cli, "load_settings", lambda: BloomSettings())

    cli.main(["classify", "tests/test_service.py", "--repo", str(repo_root)])

    output = capsys.readouterr().out
    assert "Role:   test_support" in output
    assert "Tier:   builtin_rules" in output
    assert "Suggested policy template:" in output
    assert 'pattern = "tests/**"' in output
    assert 'role = "test_support"' in output


def test_cli_classify_reports_fallback_without_noisy_template(monkeypatch, tmp_path: Path, capsys) -> None:
    repo_root = copy_fixture_repo("python_service", tmp_path)
    init_git_repo(repo_root)

    monkeypatch.setattr(cli, "load_settings", lambda: BloomSettings())

    cli.main(["classify", "README.md", "--repo", str(repo_root)])

    output = capsys.readouterr().out
    assert "Role:   general_source" in output
    assert "Tier:   fallback" in output
    assert "fallback  (no explicit rule matched)  ->  general_source" in output
    assert "No policy template suggested." in output
    assert "ordinary source by default" in output
    assert '[exact_path_overrides]' not in output


def test_cli_explain_policy_prints_tiers_and_sources(monkeypatch, tmp_path: Path, capsys) -> None:
    repo_root = copy_fixture_repo("python_service", tmp_path)
    init_git_repo(repo_root)
    settings = BloomSettings(
        settings_rules=[
            {"match_type": "glob", "pattern": "services/**", "role": "domain_logic"},
        ],
        analysis_exclude_roots=["cache"],
        analysis_exclude_globs=["**/*.snap"],
        source_root_candidates=["services"],
        test_root_candidates=["spec"],
    )

    monkeypatch.setattr(cli, "load_settings", lambda: settings)

    cli.main(["explain-policy", "--repo", str(repo_root)])

    output = capsys.readouterr().out
    assert "Exact path overrides (from .bloom.toml):" in output
    assert "src/service.py -> workflow_orchestration" in output
    assert "Repo rules (from .bloom.toml):" in output
    assert "glob  src/**  ->  domain_logic" in output
    assert "Settings rules (from settings):" in output
    assert "glob  services/**  ->  domain_logic" in output
    assert "Builtin rules (from builtins):" in output
    assert "Analysis exclude roots (from settings):" in output
    assert "cache" in output
    assert "Source root candidates (from settings):" in output
    assert "services" in output
    assert "Test root candidates (from .bloom.toml):" in output
    assert "tests" in output
    assert "Tip: use `bloom classify <path>`" in output
    assert "Policy is optional; start with roots and excludes" in output
