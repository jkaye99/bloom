from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import Field, field_validator, model_validator

from bloom.pathmatch import glob_match, normalize_repo_relative_path, regex_search
from bloom.roles import GENERAL_SOURCE, validate_known_file_role
from bloom.schema import BloomModel

if TYPE_CHECKING:
    from bloom.settings import BloomSettings


MatchType = Literal["glob", "regex"]


class RoleRule(BloomModel):
    match_type: MatchType
    pattern: str
    role: str

    @field_validator("pattern")
    @classmethod
    def _strip_nonempty_pattern(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("RoleRule.pattern must be a non-empty string.")
        return cleaned

    @field_validator("role")
    @classmethod
    def _validate_role(cls, value: str) -> str:
        return validate_known_file_role(value, field_name="RoleRule.role")


@dataclass(frozen=True)
class ClassificationResult:
    normalized_path: str
    role: str
    tier: str
    matched_rule: RoleRule | None = None
    exact_override_path: str | None = None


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
        normalized_overrides: dict[str, str] = {}
        for path, role in self.exact_path_overrides.items():
            normalized_path = normalize_repo_relative_path(path)
            if not normalized_path:
                continue
            normalized_overrides[normalized_path] = validate_known_file_role(
                role,
                field_name=f"ReviewPolicy.exact_path_overrides[{normalized_path!r}]",
            )
        object.__setattr__(self, "exact_path_overrides", normalized_overrides)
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


def classify_path_details(path: str, policy: ReviewPolicy) -> ClassificationResult:
    normalized_path = normalize_repo_relative_path(path)

    override = policy.exact_path_overrides.get(normalized_path)
    if override is not None:
        return ClassificationResult(
            normalized_path=normalized_path,
            role=override,
            tier="exact_path_overrides",
            exact_override_path=normalized_path,
        )

    for tier_name, rules in (
        ("repo_rules", policy.repo_rules),
        ("settings_rules", policy.settings_rules),
        ("builtin_rules", policy.builtin_rules),
    ):
        matched = first_matching_rule(normalized_path, rules)
        if matched is not None:
            return ClassificationResult(
                normalized_path=normalized_path,
                role=matched.role,
                tier=tier_name,
                matched_rule=matched,
            )

    return ClassificationResult(
        normalized_path=normalized_path,
        role=GENERAL_SOURCE,
        tier="fallback",
    )


def classify_path(path: str, policy: ReviewPolicy) -> str:
    return classify_path_details(path, policy).role


def merge_policies(base: ReviewPolicy, repo: ReviewPolicy) -> ReviewPolicy:
    return ReviewPolicy(
        exact_path_overrides={**base.exact_path_overrides, **repo.exact_path_overrides},
        repo_rules=[*repo.repo_rules, *base.repo_rules],
        settings_rules=[*repo.settings_rules, *base.settings_rules],
        builtin_rules=[*repo.builtin_rules, *base.builtin_rules],
        analysis_exclude_roots=_dedupe_preserve_order(
            [*base.analysis_exclude_roots, *repo.analysis_exclude_roots]
        ),
        analysis_exclude_globs=_dedupe_preserve_order(
            [*base.analysis_exclude_globs, *repo.analysis_exclude_globs]
        ),
        source_root_candidates=_dedupe_preserve_order(
            [*base.source_root_candidates, *repo.source_root_candidates]
        ),
        test_root_candidates=_dedupe_preserve_order(
            [*base.test_root_candidates, *repo.test_root_candidates]
        ),
    )


def load_repo_policy(repo_root: Path) -> ReviewPolicy:
    from bloom.repo_config import load_repo_policy_file

    return load_repo_policy_file(repo_root)


def resolve_review_policy(repo_root: Path, settings: "BloomSettings") -> ReviewPolicy:
    settings_policy = settings.to_review_policy()
    repo_policy = load_repo_policy(repo_root)
    return merge_policies(settings_policy, repo_policy)
