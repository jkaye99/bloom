from __future__ import annotations

from pathlib import Path

from bloom.policy import resolve_review_policy
from bloom.policy_lorekeeper import review_policy_to_lorekeeper_config
from bloom.settings import BloomSettings
from tests.helpers.fixture_repos import copy_fixture_repo


class FakeConfig:
    def __init__(self, **kwargs):
        self.exclude_roots = kwargs.get("exclude_roots", [])
        self.exclude_globs = kwargs.get("exclude_globs", [])
        self.source_roots = kwargs.get("source_roots", [])
        self.test_roots = kwargs.get("test_roots", [])
        self.generated_roots = kwargs.get("generated_roots", [])
        self.vendor_roots = kwargs.get("vendor_roots", [])



def test_fixture_repos_produce_different_analysis_configs_from_repo_local_policy(
    tmp_path: Path,
) -> None:
    python_service = copy_fixture_repo("python_service", tmp_path)
    python_library = copy_fixture_repo("python_library", tmp_path)
    cli_tool = copy_fixture_repo("cli_tool", tmp_path)

    service_policy = resolve_review_policy(python_service, BloomSettings())
    library_policy = resolve_review_policy(python_library, BloomSettings())
    cli_policy = resolve_review_policy(cli_tool, BloomSettings())

    service_config = review_policy_to_lorekeeper_config(
        python_service,
        service_policy,
        config_cls=FakeConfig,
    )
    library_config = review_policy_to_lorekeeper_config(
        python_library,
        library_policy,
        config_cls=FakeConfig,
    )
    cli_config = review_policy_to_lorekeeper_config(
        cli_tool,
        cli_policy,
        config_cls=FakeConfig,
    )

    assert service_config is not None
    assert library_config is not None
    assert cli_config is not None

    assert service_config.source_roots == ["src"]
    assert service_config.test_roots == ["tests"]
    assert service_config.exclude_roots == ["tmp"]
    assert service_config.exclude_globs == ["**/*.service.snap"]

    assert library_config.source_roots == ["lib"]
    assert library_config.test_roots == ["test"]
    assert library_config.exclude_roots == ["examples"]
    assert library_config.exclude_globs == ["**/*.golden"]

    assert cli_config.source_roots == ["app"]
    assert cli_config.test_roots == ["tests"]
    assert cli_config.exclude_roots == ["build"]
    assert cli_config.exclude_globs == ["**/*.cli.snap"]

    assert "src" in service_policy.source_root_candidates
    assert "lib" in library_policy.source_root_candidates
    assert "app" in cli_policy.source_root_candidates

    assert service_config.source_roots != library_config.source_roots
    assert service_config.source_roots != cli_config.source_roots
    assert service_config.exclude_globs != library_config.exclude_globs
    assert cli_config.exclude_globs != library_config.exclude_globs
