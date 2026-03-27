from __future__ import annotations

from pathlib import Path

from tests.helpers.fixture_repos import (
    copy_fixture_repo,
    fixture_repo_names,
    fixture_repo_path,
    init_git_repo,
)


_EXPECTED_FIXTURE_REPOS = {
    "python_service",
    "python_library",
    "cli_tool",
    "custom_roles",
    "conflicting_rules",
}


def test_fixture_repo_matrix_exists() -> None:
    assert set(fixture_repo_names()) >= _EXPECTED_FIXTURE_REPOS


def test_fixture_repo_scaffolding_exists() -> None:
    for name in _EXPECTED_FIXTURE_REPOS:
        repo = fixture_repo_path(name)
        assert (repo / ".bloom.toml").exists()
        assert (repo / "README.md").exists()

    service = fixture_repo_path("python_service")
    assert (service / "src" / "service.py").exists()
    assert (service / "tests" / "test_service.py").exists()

    library = fixture_repo_path("python_library")
    assert (library / "lib" / "module.py").exists()
    assert (library / "test" / "test_module.py").exists()

    cli_tool = fixture_repo_path("cli_tool")
    assert (cli_tool / "app" / "main.py").exists()
    assert (cli_tool / "tests" / "test_main.py").exists()

    custom_roles = fixture_repo_path("custom_roles")
    assert (custom_roles / "src" / "bootstrap.py").exists()
    assert (custom_roles / "src" / "ingest" / "parse.py").exists()
    assert (custom_roles / "src" / "serve" / "handler.py").exists()

    conflicting_rules = fixture_repo_path("conflicting_rules")
    assert (conflicting_rules / "src" / "special" / "entry.py").exists()
    assert (conflicting_rules / "src" / "special" / "helper.py").exists()


def test_fixture_repo_can_be_copied_and_initialized_as_git_repo(tmp_path: Path) -> None:
    repo = copy_fixture_repo("python_service", tmp_path)
    init_git_repo(repo)

    assert (repo / ".git").exists()
