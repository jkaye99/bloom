from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import Field, field_validator, model_validator

from bloom.pathmatch import glob_match, normalize_repo_relative_path, regex_search
from bloom.roles import GENERAL_SOURCE
from bloom.schema import BloomModel

if TYPE_CHECKING:
    from bloom.settings import BloomSettings


MatchType = Literal["glob", "regex"]


class RoleRule(BloomModel):
    match_type: MatchType
    pattern: str
    role: str

    @field_validator("pattern", "role")
    @classmethod
    def _strip_nonempty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("RoleRule fields must be non-empty strings.")
        return cleaned



def _dedupe_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


class ReviewPolicy(BloomModel):
    exact_path_overrides: dict[str, str] = Field(default_factory=dict)
    repo_rules: list[RoleRule] = Field(default_factory=list)
    settings_rules: list[RoleRule] = Field(default_factory=list)
    builtin_rules: list[RoleRule] = Field(default_factory=list)
    analysis_exclude_roots: list[str] = Field(default_factory=list)
    analysis_exclude_globs: list[str] = Field(default_factory=list)
    source_root_candidates: list[str] = Field(default_factory=list)
    test_root_candidates: list[str] = Field(default_factory=list)

    @field_validator(
        "analysis_exclude_roots",
        "analysis_exclude_globs",
        "source_root_candidates",
        "test_root_candidates",
        mode="before",
    )
    @classmethod
    def _coerce_list(cls, value):
        if value is None:
            return []
        return value

    @model_validator(mode="after")
    def _normalize(self) -> "ReviewPolicy":
        object.__setattr__(
            self,
            "exact_path_overrides",
            {
                normalize_repo_relative_path(path): role.strip()
                for path, role in self.exact_path_overrides.items()
                if normalize_repo_relative_path(path) and role.strip()
            },
        )
        object.__setattr__(
            self,
            "analysis_exclude_roots",
            _dedupe_preserve_order(
                [normalize_repo_relative_path(root) for root in self.analysis_exclude_roots]
            ),
        )
        object.__setattr__(
            self,
            "analysis_exclude_globs",
            _dedupe_preserve_order(
                [normalize_repo_relative_path(pattern) for pattern in self.analysis_exclude_globs]
            ),
        )
        object.__setattr__(
            self,
            "source_root_candidates",
            _dedupe_preserve_order(
                [normalize_repo_relative_path(root) for root in self.source_root_candidates]
            ),
        )
        object.__setattr__(
            self,
            "test_root_candidates",
            _dedupe_preserve_order(
                [normalize_repo_relative_path(root) for root in self.test_root_candidates]
            ),
        )
        return self


def match_role_rule(normalized_path: str, rule: RoleRule) -> bool:
    if rule.match_type == "glob":
        return glob_match(normalized_path, rule.pattern)
    return regex_search(normalized_path, rule.pattern)



def first_matching_rule(normalized_path: str, rules: list[RoleRule]) -> RoleRule | None:
    for rule in rules:
        if match_role_rule(normalized_path, rule):
            return rule
    return None



def classify_path(path: str, policy: ReviewPolicy) -> str:
    normalized_path = normalize_repo_relative_path(path)

    override = policy.exact_path_overrides.get(normalized_path)
    if override is not None:
        return override

    for rules in (policy.repo_rules, policy.settings_rules, policy.builtin_rules):
        matched = first_matching_rule(normalized_path, rules)
        if matched is not None:
            return matched.role

    return GENERAL_SOURCE



def _ordered_union(left: list[str], right: list[str]) -> list[str]:
    return _dedupe_preserve_order(list(left) + list(right))



def merge_policies(base: ReviewPolicy, repo: ReviewPolicy) -> ReviewPolicy:
    return ReviewPolicy(
        exact_path_overrides={**base.exact_path_overrides, **repo.exact_path_overrides},
        repo_rules=list(repo.repo_rules) + list(base.repo_rules),
        settings_rules=list(repo.settings_rules) + list(base.settings_rules),
        builtin_rules=list(repo.builtin_rules) + list(base.builtin_rules),
        analysis_exclude_roots=_ordered_union(
            base.analysis_exclude_roots,
            repo.analysis_exclude_roots,
        ),
        analysis_exclude_globs=_ordered_union(
            base.analysis_exclude_globs,
            repo.analysis_exclude_globs,
        ),
        source_root_candidates=_ordered_union(
            base.source_root_candidates,
            repo.source_root_candidates,
        ),
        test_root_candidates=_ordered_union(
            base.test_root_candidates,
            repo.test_root_candidates,
        ),
    )



def load_repo_policy(repo_root: str | Path) -> ReviewPolicy:
    from bloom.repo_config import load_repo_policy_file

    return load_repo_policy_file(repo_root)



def resolve_review_policy(repo_root: str | Path, settings: "BloomSettings") -> ReviewPolicy:
    return merge_policies(settings.to_review_policy(), load_repo_policy(repo_root))
