from __future__ import annotations

APPLICATION_ENTRYPOINT = "application_entrypoint"
WORKFLOW_ORCHESTRATION = "workflow_orchestration"
INTERFACE_LAYER = "interface_layer"
DOMAIN_LOGIC = "domain_logic"
INTEGRATION_ADAPTER = "integration_adapter"
PERSISTENCE = "persistence"
CONFIGURATION = "configuration"
DATA_CONTRACT = "data_contract"
PACKAGE_BOUNDARY = "package_boundary"
TEST_SUPPORT = "test_support"
TOOLING_AUTOMATION = "tooling_automation"
GENERAL_SOURCE = "general_source"

UI_PRESENTATION = "ui_presentation"
PROMPT_CONTRACT = "prompt_contract"
ANALYSIS_ENGINE = "analysis_engine"

CORE_FILE_ROLES: tuple[str, ...] = (
    APPLICATION_ENTRYPOINT,
    WORKFLOW_ORCHESTRATION,
    INTERFACE_LAYER,
    DOMAIN_LOGIC,
    INTEGRATION_ADAPTER,
    PERSISTENCE,
    CONFIGURATION,
    DATA_CONTRACT,
    PACKAGE_BOUNDARY,
    TEST_SUPPORT,
    TOOLING_AUTOMATION,
    GENERAL_SOURCE,
)

OPTIONAL_FILE_ROLES: tuple[str, ...] = (
    UI_PRESENTATION,
    PROMPT_CONTRACT,
    ANALYSIS_ENGINE,
)

KNOWN_FILE_ROLES: tuple[str, ...] = CORE_FILE_ROLES + OPTIONAL_FILE_ROLES

ROLE_DESCRIPTIONS: dict[str, str] = {
    APPLICATION_ENTRYPOINT: "app startup, main files, CLI entry, manage scripts",
    WORKFLOW_ORCHESTRATION: "pipelines, runners, coordinators, job orchestration, high-level flow control",
    INTERFACE_LAYER: "routes, controllers, handlers, web endpoints, CLI command handlers",
    DOMAIN_LOGIC: "core business logic, service logic, algorithms, core behavior",
    INTEGRATION_ADAPTER: "API clients, SDK wrappers, third-party integrations, boundary adapters",
    PERSISTENCE: "database access, repositories, state, cache, storage, file output",
    CONFIGURATION: "settings, config, defaults, environment wiring",
    DATA_CONTRACT: "models, schemas, DTOs, types, validation, public contracts",
    PACKAGE_BOUNDARY: "package/module boundary files and public surface files",
    TEST_SUPPORT: "tests, fixtures, mocks, helpers",
    TOOLING_AUTOMATION: "scripts, maintenance tools, codegen drivers, migration scripts, dev tooling",
    GENERAL_SOURCE: "ordinary source files when no more specific role applies",
    UI_PRESENTATION: "templates, components, presentation/view logic",
    PROMPT_CONTRACT: "prompt definitions and structured prompt/output contracts",
    ANALYSIS_ENGINE: "analyzers, static analysis, reasoning/inspection engines",
}


KNOWN_FILE_ROLE_SET = frozenset(KNOWN_FILE_ROLES)


def validate_known_file_role(value: str, *, field_name: str = "role") -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must be a non-empty string.")
    if cleaned not in KNOWN_FILE_ROLE_SET:
        allowed = ", ".join(KNOWN_FILE_ROLES)
        raise ValueError(f"{field_name} must be one of: {allowed}")
    return cleaned
