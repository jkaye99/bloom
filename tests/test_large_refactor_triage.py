from __future__ import annotations

from bloom.analysis.packet_builder import _build_large_refactor_triage
from bloom.models import FileImpact


def _impact(
    path: str,
    *,
    file_role: str = "general_source",
    cluster_id: str | None = None,
    is_behavioral: bool = False,
) -> FileImpact:
    return FileImpact(
        path=path,
        change_origin="committed",
        file_role=file_role,
        change_kind="behavior_update" if is_behavioral else "schema_only",
        is_behavioral=is_behavioral,
        cluster_id=cluster_id,
    )


def test_large_refactor_triage_enables_at_thresholds() -> None:
    impacts = [
        _impact(
            "bloom/models.py",
            file_role="core_contract",
            cluster_id="cluster:core",
            is_behavioral=True,
        ),
        _impact(
            "bloom/app.py",
            file_role="runtime_orchestration",
            cluster_id="cluster:runtime",
            is_behavioral=True,
        ),
        _impact(
            "bloom/providers/gemini.py",
            file_role="provider_behavior",
            cluster_id="cluster:provider",
            is_behavioral=True,
        ),
        _impact(
            "bloom/settings.py",
            file_role="settings_configuration",
            cluster_id="cluster:settings",
            is_behavioral=False,
        ),
        _impact(
            "bloom/analysis/review_facts.py",
            file_role="analysis_boundary",
            cluster_id="cluster:analysis",
            is_behavioral=True,
        ),
        _impact(
            "tests/test_packet_builder.py",
            file_role="test_support",
            cluster_id="cluster:test",
            is_behavioral=False,
        ),
        _impact(
            "bloom/prompts/serializers.py",
            file_role="general_source",
            cluster_id="cluster:general",
            is_behavioral=False,
        ),
        _impact(
            "bloom/memory.py",
            file_role="persistence",
            cluster_id="cluster:persistence",
            is_behavioral=False,
        ),
    ]

    triage_mode, triage = _build_large_refactor_triage(impacts)

    assert triage_mode == "large_refactor"
    assert triage.enabled is True
    assert triage.changed_file_count == 8
    assert triage.distinct_role_count == 8
    assert triage.distinct_cluster_count == 8
    assert triage.behavioral_file_count == 4
    assert triage.representative_roles == [
        "core_contract",
        "runtime_orchestration",
        "provider_behavior",
        "settings_configuration",
        "persistence",
        "analysis_boundary",
        "test_support",
    ]
    assert triage.reasons == [
        "8 changed file entries exceed the broad-refactor threshold.",
        "8 review role buckets are touched.",
        "8 logical change clusters are present.",
        "4 changed files are classified as behavior-bearing.",
    ]


def test_large_refactor_triage_stays_standard_below_file_count_threshold() -> None:
    impacts = [
        _impact(
            f"bloom/file_{index}.py",
            file_role=role,
            cluster_id=f"cluster:{index}",
            is_behavioral=index < 3,
        )
        for index, role in enumerate(
            [
                "core_contract",
                "runtime_orchestration",
                "provider_behavior",
                "settings_configuration",
                "analysis_boundary",
                "test_support",
                "general_source",
            ]
        )
    ]

    triage_mode, triage = _build_large_refactor_triage(impacts)

    assert triage_mode == "standard"
    assert triage.enabled is False
    assert triage.changed_file_count == 7
    assert triage.distinct_role_count == 7
    assert triage.distinct_cluster_count == 7
    assert triage.behavioral_file_count == 3
    assert triage.representative_roles == [
        "core_contract",
        "runtime_orchestration",
        "provider_behavior",
        "settings_configuration",
        "analysis_boundary",
        "test_support",
    ]
    assert triage.reasons == []


def test_large_refactor_triage_requires_two_supporting_signals_beyond_file_count() -> None:
    impacts = [
        _impact(
            f"bloom/runtime_{index}.py",
            file_role="runtime_orchestration",
            cluster_id="cluster:runtime",
            is_behavioral=index < 3,
        )
        for index in range(8)
    ]

    triage_mode, triage = _build_large_refactor_triage(impacts)

    assert triage_mode == "standard"
    assert triage.enabled is False
    assert triage.changed_file_count == 8
    assert triage.distinct_role_count == 1
    assert triage.distinct_cluster_count == 1
    assert triage.behavioral_file_count == 3
    assert triage.representative_roles == ["runtime_orchestration"]
    assert triage.reasons == []


def test_large_refactor_triage_represents_only_touched_roles_in_canonical_order() -> None:
    impacts = [
        _impact(
            "bloom/prompts/serializers.py",
            file_role="general_source",
            cluster_id="cluster:general",
            is_behavioral=False,
        ),
        _impact(
            "bloom/settings.py",
            file_role="settings_configuration",
            cluster_id="cluster:settings",
            is_behavioral=True,
        ),
        _impact(
            "bloom/app.py",
            file_role="runtime_orchestration",
            cluster_id="cluster:runtime",
            is_behavioral=True,
        ),
        _impact(
            "tests/test_cli.py",
            file_role="test_support",
            cluster_id="cluster:test",
            is_behavioral=False,
        ),
        _impact(
            "bloom/providers/gemini.py",
            file_role="provider_behavior",
            cluster_id="cluster:provider",
            is_behavioral=True,
        ),
        _impact(
            "bloom/analysis/review_facts.py",
            file_role="analysis_boundary",
            cluster_id="cluster:analysis",
            is_behavioral=False,
        ),
        _impact(
            "bloom/analysis/packet_builder.py",
            file_role="analysis_boundary",
            cluster_id="cluster:analysis-2",
            is_behavioral=True,
        ),
        _impact(
            "bloom/state.py",
            file_role="persistence",
            cluster_id="cluster:persistence",
            is_behavioral=False,
        ),
    ]

    triage_mode, triage = _build_large_refactor_triage(impacts)

    assert triage_mode == "large_refactor"
    assert triage.enabled is True
    assert triage.role_buckets_touched == [
        "general_source",
        "settings_configuration",
        "runtime_orchestration",
        "test_support",
        "provider_behavior",
        "analysis_boundary",
        "persistence",
    ]
    assert triage.representative_roles == [
        "runtime_orchestration",
        "provider_behavior",
        "settings_configuration",
        "persistence",
        "analysis_boundary",
        "test_support",
    ]
