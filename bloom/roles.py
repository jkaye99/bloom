from __future__ import annotations


RUNTIME_ORCHESTRATION = "runtime_orchestration"
PROVIDER_BEHAVIOR = "provider_behavior"
PERSISTENCE = "persistence"
SETTINGS_CONFIGURATION = "settings_configuration"
PROMPT_CONTRACT = "prompt_contract"
ANALYSIS_BOUNDARY = "analysis_boundary"
CORE_CONTRACT = "core_contract"
TEST_SUPPORT = "test_support"
PACKAGE_BOUNDARY = "package_boundary"
GENERAL_SOURCE = "general_source"

KNOWN_FILE_ROLES: tuple[str, ...] = (
    RUNTIME_ORCHESTRATION,
    PROVIDER_BEHAVIOR,
    PERSISTENCE,
    SETTINGS_CONFIGURATION,
    PROMPT_CONTRACT,
    ANALYSIS_BOUNDARY,
    CORE_CONTRACT,
    TEST_SUPPORT,
    PACKAGE_BOUNDARY,
    GENERAL_SOURCE,
)
