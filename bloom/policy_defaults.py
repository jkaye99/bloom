from __future__ import annotations

from bloom.policy import ReviewPolicy, RoleRule
from bloom.roles import (
    ANALYSIS_BOUNDARY,
    CORE_CONTRACT,
    PACKAGE_BOUNDARY,
    PERSISTENCE,
    PROMPT_CONTRACT,
    PROVIDER_BEHAVIOR,
    RUNTIME_ORCHESTRATION,
    SETTINGS_CONFIGURATION,
    TEST_SUPPORT,
)


_BUILTIN_ANALYSIS_EXCLUDE_ROOTS = [
    "node_modules",
    "dist",
    "build",
    "target",
    "vendor",
    "third_party",
    ".venv",
    "venv",
    ".next",
    "coverage",
    ".pytest_cache",
    "__pycache__",
    "generated",
    "gen",
    "out",
]

_BUILTIN_SOURCE_ROOT_CANDIDATES = ["src", "app", "lib"]
_BUILTIN_TEST_ROOT_CANDIDATES = ["tests", "test"]


_BUILTIN_RULES = [
    RoleRule(match_type="glob", pattern="tests/**", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/tests/**", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="test/**", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/test/**", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="test_*.py", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/test_*.py", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/*_test.py", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/*.spec.ts", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/*.spec.tsx", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/*.spec.js", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/*.spec.jsx", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/*.test.ts", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/*.test.tsx", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/*.test.js", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/*.test.jsx", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/conftest.py", role=TEST_SUPPORT),
    RoleRule(match_type="glob", pattern="**/__init__.py", role=PACKAGE_BOUNDARY),
    RoleRule(match_type="glob", pattern="**/mod.rs", role=PACKAGE_BOUNDARY),
    RoleRule(match_type="glob", pattern="**/index.ts", role=PACKAGE_BOUNDARY),
    RoleRule(match_type="glob", pattern="**/index.tsx", role=PACKAGE_BOUNDARY),
    RoleRule(match_type="glob", pattern="**/index.js", role=PACKAGE_BOUNDARY),
    RoleRule(match_type="glob", pattern="**/index.jsx", role=PACKAGE_BOUNDARY),
    RoleRule(match_type="glob", pattern="providers/**", role=PROVIDER_BEHAVIOR),
    RoleRule(match_type="glob", pattern="**/providers/**", role=PROVIDER_BEHAVIOR),
    RoleRule(match_type="glob", pattern="prompts/**", role=PROMPT_CONTRACT),
    RoleRule(match_type="glob", pattern="**/prompts/**", role=PROMPT_CONTRACT),
    RoleRule(match_type="glob", pattern="analysis/**", role=ANALYSIS_BOUNDARY),
    RoleRule(match_type="glob", pattern="**/analysis/**", role=ANALYSIS_BOUNDARY),
    RoleRule(
        match_type="regex",
        pattern=r"(^|/)(__main__|main|cli|manage)\.(py|rs|ts|js)$",
        role=RUNTIME_ORCHESTRATION,
    ),
    RoleRule(
        match_type="regex",
        pattern=r"(^|/).*(runtime|runner|workflow|pipeline|orchestr).*$",
        role=RUNTIME_ORCHESTRATION,
    ),
    RoleRule(
        match_type="regex",
        pattern=r"(^|/).*(memory|state|store|cache|persist).*$",
        role=PERSISTENCE,
    ),
    RoleRule(
        match_type="regex",
        pattern=r"(^|/).*(settings|config|options|defaults|env|environment).*$",
        role=SETTINGS_CONFIGURATION,
    ),
    RoleRule(match_type="glob", pattern="**/models.py", role=CORE_CONTRACT),
    RoleRule(match_type="glob", pattern="**/schema.py", role=CORE_CONTRACT),
    RoleRule(match_type="glob", pattern="**/types.py", role=CORE_CONTRACT),
    RoleRule(match_type="glob", pattern="**/contracts.py", role=CORE_CONTRACT),
]



def builtin_role_rules() -> list[RoleRule]:
    return list(_BUILTIN_RULES)



def builtin_default_policy() -> ReviewPolicy:
    return ReviewPolicy(
        builtin_rules=builtin_role_rules(),
        analysis_exclude_roots=list(_BUILTIN_ANALYSIS_EXCLUDE_ROOTS),
        analysis_exclude_globs=[],
        source_root_candidates=list(_BUILTIN_SOURCE_ROOT_CANDIDATES),
        test_root_candidates=list(_BUILTIN_TEST_ROOT_CANDIDATES),
    )
