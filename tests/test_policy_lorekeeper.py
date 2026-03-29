from __future__ import annotations

from pathlib import Path

from bloom.policy import ReviewPolicy, merge_policies
from bloom.policy_defaults import builtin_default_policy
from bloom.policy_lorekeeper import review_policy_to_lorekeeper_config


class FakeConfig:
    def __init__(self, **kwargs):
        self.exclude_roots = kwargs.get("exclude_roots", [])
        self.exclude_globs = kwargs.get("exclude_globs", [])
        self.source_roots = kwargs.get("source_roots", [])
        self.test_roots = kwargs.get("test_roots", [])
        self.generated_roots = kwargs.get("generated_roots", [])
        self.vendor_roots = kwargs.get("vendor_roots", [])


class FakeConfigWithoutGlobs:
    def __init__(self, **kwargs):
        self.exclude_roots = kwargs.get("exclude_roots", [])
        self.source_roots = kwargs.get("source_roots", [])
        self.test_roots = kwargs.get("test_roots", [])
        self.generated_roots = kwargs.get("generated_roots", [])
        self.vendor_roots = kwargs.get("vendor_roots", [])


def test_review_policy_to_lorekeeper_config_returns_none_without_config_cls(tmp_path: Path) -> None:
    policy = ReviewPolicy(analysis_exclude_roots=["node_modules"])

    assert review_policy_to_lorekeeper_config(tmp_path, policy, config_cls=None) is None


def test_review_policy_to_lorekeeper_config_maps_policy_fields(tmp_path: Path) -> None:
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "dist").mkdir()
    (tmp_path / "spec").mkdir()
    (tmp_path / "services").mkdir()

    policy = ReviewPolicy(
        analysis_exclude_roots=["node_modules", "dist", ".venv"],
        analysis_exclude_globs=["**/*.snap"],
        source_root_candidates=["services"],
        test_root_candidates=["spec"],
    )

    config = review_policy_to_lorekeeper_config(tmp_path, policy, config_cls=FakeConfig)

    assert config is not None
    assert config.exclude_roots == ["node_modules", "dist"]
    assert config.exclude_globs == ["**/*.snap"]
    assert config.source_roots == ["services"]
    assert config.test_roots == ["spec"]
    assert config.generated_roots == ["dist"]
    assert config.vendor_roots == ["node_modules"]


def test_review_policy_to_lorekeeper_config_falls_back_when_config_lacks_exclude_globs(
    tmp_path: Path,
) -> None:
    (tmp_path / "vendor").mkdir()

    policy = ReviewPolicy(
        analysis_exclude_roots=["vendor"],
        analysis_exclude_globs=["**/*.gen"],
        source_root_candidates=["services"],
        test_root_candidates=["spec"],
    )

    config = review_policy_to_lorekeeper_config(
        tmp_path,
        policy,
        config_cls=FakeConfigWithoutGlobs,
    )

    assert config.exclude_roots == ["vendor"]
    assert config.vendor_roots == ["vendor"]


def test_review_policy_to_lorekeeper_config_supports_merged_policy_defaults(
    tmp_path: Path,
) -> None:
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "build").mkdir()
    (tmp_path / "tmp").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src").mkdir()

    policy = merge_policies(
        builtin_default_policy(),
        ReviewPolicy(
            analysis_exclude_roots=["tmp", "build"],
            analysis_exclude_globs=["**/*.snap"],
        ),
    )

    config = review_policy_to_lorekeeper_config(tmp_path, policy, config_cls=FakeConfig)

    assert config.exclude_roots == ["node_modules", "build", "tmp"]
    assert config.exclude_globs == ["**/*.snap"]
    assert config.source_roots == ["src"]
    assert config.test_roots == ["tests"]
    assert config.generated_roots == ["build"]
    assert config.vendor_roots == ["node_modules"]


def test_review_policy_to_lorekeeper_config_supports_nonstandard_root_candidates(
    tmp_path: Path,
) -> None:
    (tmp_path / "packages").mkdir()
    (tmp_path / "spec").mkdir()

    policy = ReviewPolicy(
        source_root_candidates=["packages"],
        test_root_candidates=["spec"],
    )

    config = review_policy_to_lorekeeper_config(tmp_path, policy, config_cls=FakeConfig)

    assert config is not None
    assert config.source_roots == ["packages"]
    assert config.test_roots == ["spec"]


def test_detect_scaffold_root_candidates_excludes_test_like_directories(tmp_path: Path) -> None:
    from bloom.policy import ReviewPolicy
    from bloom.policy_lorekeeper import detect_scaffold_root_candidates

    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    (repo_root / "timekeeping").mkdir()
    (repo_root / "timekeeping" / "__init__.py").write_text("", encoding="utf-8")
    (repo_root / "test").mkdir()
    (repo_root / "e2e_test").mkdir()
    (repo_root / "e2e_test_old").mkdir()

    policy = ReviewPolicy(source_root_candidates=["src", "app", "lib"], test_root_candidates=["tests", "test"])

    source_roots, test_roots = detect_scaffold_root_candidates(repo_root, policy)

    assert source_roots == ["timekeeping"]
    assert test_roots == ["test"]
