from __future__ import annotations

from pathlib import Path

from bloom.commands.policy_output import print_classification, suggest_policy_template
from bloom.git_tools.refs import discover_repo_root
from bloom.policy import classify_path_details, resolve_review_policy
from bloom.settings import BloomSettings


def run_classify(*, repo: str | Path, path: str, settings: BloomSettings) -> None:
    repo_root = discover_repo_root(Path(repo))
    policy = resolve_review_policy(repo_root, settings)
    result = classify_path_details(path, policy)
    print_classification(result)
    suggest_policy_template(path, result)
