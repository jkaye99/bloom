from __future__ import annotations

import pytest
from pydantic import ValidationError

from bloom.models import FileImpact, LargeRefactorTriage, ReviewPacket, ScoutResult
from bloom.priorities import (
    SCOUT_MAX_PRIORITY_FILES,
    ordered_priority_entries,
    ordered_priority_impacts,
)


def make_packet(impacts: list[FileImpact], *, triage_mode: str = "standard", large_refactor: LargeRefactorTriage | None = None) -> ReviewPacket:
    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        triage_mode=triage_mode,
        large_refactor=large_refactor or LargeRefactorTriage(),
        architectural_memory={"runs": 0},
        changed_files=[],
        impacts=impacts,
        neighbors=[],
        summary="test packet",
    )


def test_ordered_priority_entries_uses_valid_scout_priorities_when_present() -> None:
    packet = make_packet(
        [
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                review_focus_score=8,
                risk_score=5,
            ),
            FileImpact(
                path="bloom/review.py",
                change_origin="committed",
                review_focus_score=7,
                risk_score=4,
            ),
        ]
    )

    scout = ScoutResult.model_validate(
        {
            "summary": "Scout summary",
            "priority_files": [
                {
                    "path": "bloom/review.py",
                    "change_origin": "committed",
                    "reason": "important",
                },
                {
                    "path": "bloom/app.py",
                    "change_origin": "committed",
                    "reason": "important",
                },
            ],
        }
    )

    priorities = ordered_priority_entries(packet, scout)

    assert priorities == [
        ("bloom/review.py", "committed"),
        ("bloom/app.py", "committed"),
    ]


def test_ordered_priority_entries_falls_back_when_scout_returns_no_usable_priorities() -> None:
    packet = make_packet(
        [
            FileImpact(
                path="bloom/z.py",
                change_origin="committed",
                review_focus_score=5,
                risk_score=1,
            ),
            FileImpact(
                path="bloom/a.py",
                change_origin="committed",
                review_focus_score=8,
                risk_score=2,
            ),
            FileImpact(
                path="bloom/b.py",
                change_origin="committed",
                review_focus_score=8,
                risk_score=4,
            ),
        ]
    )

    scout = ScoutResult.model_validate(
        {
            "summary": "Scout summary",
            "priority_files": [
                {
                    "path": "does/not/exist.py",
                    "change_origin": "committed",
                    "reason": "invalid",
                }
            ],
        }
    )

    priorities = ordered_priority_entries(packet, scout)

    assert priorities == [
        ("bloom/b.py", "committed"),
        ("bloom/a.py", "committed"),
        ("bloom/z.py", "committed"),
    ]


def test_ordered_priority_entries_deduplicates_valid_entries() -> None:
    packet = make_packet(
        [
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                review_focus_score=5,
                risk_score=5,
            ),
            FileImpact(
                path="bloom/app.py",
                change_origin="unstaged",
                review_focus_score=4,
                risk_score=4,
            ),
        ]
    )

    scout = ScoutResult.model_validate(
        {
            "summary": "Scout summary",
            "priority_files": [
                {
                    "path": "bloom/app.py",
                    "change_origin": "committed",
                    "reason": "valid",
                },
                {
                    "path": "bloom/app.py",
                    "change_origin": "committed",
                    "reason": "duplicate",
                },
                {
                    "path": "bloom/app.py",
                    "change_origin": "unstaged",
                    "reason": "valid second entry",
                },
            ],
        }
    )

    priorities = ordered_priority_entries(packet, scout)

    assert priorities == [
        ("bloom/app.py", "committed"),
        ("bloom/app.py", "unstaged"),
    ]


def test_ordered_priority_entries_limits_fallback_to_max_priority_files() -> None:
    packet = make_packet(
        [
            FileImpact(path="a.py", change_origin="committed", review_focus_score=12, risk_score=1),
            FileImpact(path="b.py", change_origin="committed", review_focus_score=11, risk_score=1),
            FileImpact(path="c.py", change_origin="committed", review_focus_score=10, risk_score=1),
            FileImpact(path="d.py", change_origin="committed", review_focus_score=9, risk_score=1),
            FileImpact(path="e.py", change_origin="committed", review_focus_score=8, risk_score=1),
            FileImpact(path="f.py", change_origin="committed", review_focus_score=7, risk_score=1),
            FileImpact(path="g.py", change_origin="committed", review_focus_score=6, risk_score=1),
            FileImpact(path="h.py", change_origin="committed", review_focus_score=5, risk_score=1),
            FileImpact(path="i.py", change_origin="committed", review_focus_score=4, risk_score=1),
        ]
    )

    scout = ScoutResult(summary="Scout summary", priority_files=[])

    priorities = ordered_priority_entries(packet, scout)

    assert len(priorities) == SCOUT_MAX_PRIORITY_FILES
    assert priorities == [
        ("a.py", "committed"),
        ("b.py", "committed"),
        ("c.py", "committed"),
        ("d.py", "committed"),
        ("e.py", "committed"),
        ("f.py", "committed"),
        ("g.py", "committed"),
        ("h.py", "committed"),
    ]


def test_ordered_priority_impacts_preserves_priority_entry_order() -> None:
    impacts = [
        FileImpact(
            path="bloom/a.py",
            change_origin="committed",
            review_focus_score=5,
            risk_score=1,
        ),
        FileImpact(
            path="bloom/b.py",
            change_origin="committed",
            review_focus_score=8,
            risk_score=4,
        ),
        FileImpact(
            path="bloom/c.py",
            change_origin="committed",
            review_focus_score=7,
            risk_score=3,
        ),
    ]
    packet = make_packet(impacts)

    selected_impacts = ordered_priority_impacts(
        packet,
        [
            ("bloom/c.py", "committed"),
            ("bloom/a.py", "committed"),
        ],
    )

    assert [(impact.path, impact.change_origin) for impact in selected_impacts] == [
        ("bloom/c.py", "committed"),
        ("bloom/a.py", "committed"),
    ]


def test_scout_result_rejects_invalid_priority_entry_shape() -> None:
    with pytest.raises(ValidationError):
        ScoutResult.model_validate(
            {
                "summary": "Scout summary",
                "priority_files": [
                    {
                        "path": "bloom/app.py",
                        "change_origin": "missing-origin",
                        "reason": "invalid",
                    }
                ],
            }
        )


def test_ordered_priority_entries_large_refactor_fallback_preserves_role_coverage() -> None:
    packet = make_packet(
        [
            FileImpact(path="models.py", change_origin="committed", file_role="core_contract", cluster_id="cluster:core", review_focus_score=9, risk_score=3),
            FileImpact(path="runtime.py", change_origin="committed", file_role="runtime_orchestration", is_behavioral=True, cluster_id="cluster:runtime", review_focus_score=8, risk_score=5),
            FileImpact(path="provider.py", change_origin="committed", file_role="provider_behavior", is_behavioral=True, cluster_id="cluster:provider", review_focus_score=7, risk_score=5),
            FileImpact(path="settings.py", change_origin="committed", file_role="settings_configuration", cluster_id="cluster:settings", review_focus_score=10, risk_score=2),
            FileImpact(path="store.py", change_origin="committed", file_role="persistence", is_behavioral=True, cluster_id="cluster:persistence", review_focus_score=6, risk_score=4),
            FileImpact(path="analysis.py", change_origin="committed", file_role="analysis_boundary", is_behavioral=True, cluster_id="cluster:analysis", review_focus_score=5, risk_score=4),
            FileImpact(path="test_runtime.py", change_origin="committed", file_role="test_support", cluster_id="cluster:test", review_focus_score=4, risk_score=1),
        ],
        triage_mode="large_refactor",
        large_refactor=LargeRefactorTriage(
            enabled=True,
            changed_file_count=8,
            distinct_role_count=7,
            distinct_cluster_count=7,
            behavioral_file_count=4,
            role_buckets_touched=[
                "core_contract",
                "runtime_orchestration",
                "provider_behavior",
                "settings_configuration",
                "persistence",
                "analysis_boundary",
                "test_support",
            ],
            representative_roles=[
                "core_contract",
                "runtime_orchestration",
                "provider_behavior",
                "settings_configuration",
                "persistence",
                "analysis_boundary",
                "test_support",
            ],
            reasons=["broad change"],
        ),
    )

    scout = ScoutResult(summary="Scout summary", priority_files=[])

    priorities = ordered_priority_entries(packet, scout)

    assert priorities == [
        ("models.py", "committed"),
        ("runtime.py", "committed"),
        ("provider.py", "committed"),
        ("settings.py", "committed"),
        ("store.py", "committed"),
        ("analysis.py", "committed"),
        ("test_runtime.py", "committed"),
    ]


def test_ordered_priority_entries_large_refactor_supplements_overcompressed_scout_output() -> None:
    packet = make_packet(
        [
            FileImpact(path="models.py", change_origin="committed", file_role="core_contract", cluster_id="cluster:core", review_focus_score=10, risk_score=2),
            FileImpact(path="settings.py", change_origin="committed", file_role="settings_configuration", cluster_id="cluster:settings", review_focus_score=9, risk_score=2),
            FileImpact(path="runtime.py", change_origin="committed", file_role="runtime_orchestration", is_behavioral=True, cluster_id="cluster:runtime", review_focus_score=8, risk_score=5),
            FileImpact(path="provider.py", change_origin="committed", file_role="provider_behavior", is_behavioral=True, cluster_id="cluster:provider", review_focus_score=7, risk_score=5),
            FileImpact(path="store.py", change_origin="committed", file_role="persistence", is_behavioral=True, cluster_id="cluster:persistence", review_focus_score=6, risk_score=4),
            FileImpact(path="analysis.py", change_origin="committed", file_role="analysis_boundary", is_behavioral=True, cluster_id="cluster:analysis", review_focus_score=5, risk_score=4),
            FileImpact(path="test_runtime.py", change_origin="committed", file_role="test_support", cluster_id="cluster:test", review_focus_score=4, risk_score=1),
        ],
        triage_mode="large_refactor",
        large_refactor=LargeRefactorTriage(
            enabled=True,
            changed_file_count=9,
            distinct_role_count=7,
            distinct_cluster_count=7,
            behavioral_file_count=4,
            role_buckets_touched=[
                "core_contract",
                "runtime_orchestration",
                "provider_behavior",
                "settings_configuration",
                "persistence",
                "analysis_boundary",
                "test_support",
            ],
            representative_roles=[
                "core_contract",
                "runtime_orchestration",
                "provider_behavior",
                "settings_configuration",
                "persistence",
                "analysis_boundary",
                "test_support",
            ],
            reasons=["broad change"],
        ),
    )

    scout = ScoutResult.model_validate(
        {
            "summary": "Scout summary",
            "priority_files": [
                {"path": "models.py", "change_origin": "committed", "reason": "central"},
                {"path": "settings.py", "change_origin": "committed", "reason": "central"},
            ],
        }
    )

    priorities = ordered_priority_entries(packet, scout)

    assert priorities[:7] == [
        ("models.py", "committed"),
        ("runtime.py", "committed"),
        ("provider.py", "committed"),
        ("settings.py", "committed"),
        ("store.py", "committed"),
        ("analysis.py", "committed"),
        ("test_runtime.py", "committed"),
    ]


def test_ordered_priority_entries_handles_custom_roles_in_large_refactor() -> None:
    packet = make_packet(
        [
            FileImpact(
                path="src/ingest/parse.py",
                change_origin="committed",
                file_role="ingestion_layer",
                cluster_id="cluster:ingest",
                review_focus_score=9,
                risk_score=2,
            ),
            FileImpact(
                path="src/serve/handler.py",
                change_origin="committed",
                file_role="serving_layer",
                cluster_id="cluster:serve",
                review_focus_score=8,
                risk_score=3,
            ),
            FileImpact(
                path="src/bootstrap.py",
                change_origin="committed",
                file_role="runtime_orchestration",
                cluster_id="cluster:bootstrap",
                review_focus_score=7,
                risk_score=5,
            ),
        ],
        triage_mode="large_refactor",
        large_refactor=LargeRefactorTriage(
            enabled=True,
            changed_file_count=3,
            distinct_role_count=3,
            distinct_cluster_count=3,
            behavioral_file_count=1,
            role_buckets_touched=["ingestion_layer", "serving_layer", "runtime_orchestration"],
            representative_roles=["runtime_orchestration"],
            reasons=["fixture"],
        ),
    )

    scout = ScoutResult(summary="Scout summary", priority_files=[])
    priorities = ordered_priority_entries(packet, scout)

    assert priorities[0] == ("src/bootstrap.py", "committed")
    assert ("src/ingest/parse.py", "committed") in priorities
    assert ("src/serve/handler.py", "committed") in priorities
