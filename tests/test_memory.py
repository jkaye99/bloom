from __future__ import annotations

import json
from pathlib import Path

from bloom.memory import (
    _default_state,
    load_memory,
    state_path,
    summarize_memory,
    update_memory,
)
from bloom.models import (
    FileImpact,
    MemoryState,
    ReviewFinding,
    ReviewPacket,
    ReviewResult,
)


def make_packet(*, impacts: list[FileImpact]) -> ReviewPacket:
    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        architectural_memory={"runs": 0},
        changed_files=[],
        impacts=impacts,
        neighbors=[],
        summary="test packet",
    )


def make_result(
    *,
    findings: list[ReviewFinding] | None = None,
    architectural_notes: list[str] | None = None,
) -> ReviewResult:
    return ReviewResult(
        summary="summary",
        overall_risk="medium",
        findings=findings or [],
        missing_tests=[],
        architectural_notes=architectural_notes or [],
    )


def test_state_path_points_to_bloom_state_json(tmp_path: Path) -> None:
    assert state_path(tmp_path) == tmp_path / ".bloom" / "state.json"


def test_default_state_has_expected_shape() -> None:
    state = _default_state()

    assert isinstance(state, MemoryState)
    assert state.model_dump() == {
        "version": 1,
        "runs": 0,
        "files": {},
        "recurring_finding_counts": {},
        "recent_architectural_notes": [],
    }


def test_load_memory_returns_default_when_state_missing(tmp_path: Path) -> None:
    state = load_memory(tmp_path)

    assert state == _default_state()


def test_load_memory_returns_default_for_non_dict_json(tmp_path: Path) -> None:
    path = state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('["not", "a", "dict"]', encoding="utf-8")

    state = load_memory(tmp_path)

    assert state == _default_state()


def test_load_memory_returns_default_for_wrong_version(tmp_path: Path) -> None:
    path = state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "version": 999,
                "runs": 5,
                "files": {"x.py": {"times_seen": 3}},
                "recurring_finding_counts": {},
                "recent_architectural_notes": [],
            }
        ),
        encoding="utf-8",
    )

    state = load_memory(tmp_path)

    assert state == _default_state()


def test_load_memory_returns_default_for_invalid_json(tmp_path: Path) -> None:
    path = state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{ not valid json', encoding="utf-8")

    state = load_memory(tmp_path)

    assert state == _default_state()


def test_load_memory_returns_valid_state_when_shape_and_version_match(tmp_path: Path) -> None:
    expected = {
        "version": 1,
        "runs": 3,
        "files": {"bloom/app.py": {"times_seen": 2}},
        "recurring_finding_counts": {"architecture::x": 1},
        "recent_architectural_notes": ["note 1"],
    }

    path = state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(expected), encoding="utf-8")

    state = load_memory(tmp_path)

    assert state.version == 1
    assert state.runs == 3
    assert state.recurring_finding_counts == {"architecture::x": 1}
    assert state.recent_architectural_notes == ["note 1"]
    assert state.files["bloom/app.py"].times_seen == 2
    assert state.files["bloom/app.py"].times_high_risk == 0
    assert state.files["bloom/app.py"].times_high_focus == 0
    assert state.files["bloom/app.py"].max_risk_score == 0
    assert state.files["bloom/app.py"].max_review_focus_score == 0
    assert state.files["bloom/app.py"].last_change_origin == ""
    assert state.files["bloom/app.py"].last_seen_run == 0


def test_load_memory_returns_default_for_hidden_type_coercion_in_persisted_state(tmp_path: Path) -> None:
    path = state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "runs": "7",
                "files": {"bloom/app.py": {"times_seen": 1}},
                "recurring_finding_counts": {},
                "recent_architectural_notes": [],
            }
        ),
        encoding="utf-8",
    )

    state = load_memory(tmp_path)

    assert state == _default_state()


def test_summarize_memory_sorts_hotspots_and_recurring_titles_and_trims_notes() -> None:
    state = MemoryState.model_validate(
        {
            "version": 1,
            "runs": 4,
            "files": {
                "b.py": {
                    "times_seen": 3,
                    "times_high_risk": 1,
                    "times_high_focus": 2,
                    "max_risk_score": 7,
                    "max_review_focus_score": 8,
                },
                "a.py": {
                    "times_seen": 10,
                    "times_high_risk": 3,
                    "times_high_focus": 2,
                    "max_risk_score": 9,
                    "max_review_focus_score": 9,
                },
                "c.py": {
                    "times_seen": 1,
                    "times_high_risk": 0,
                    "times_high_focus": 0,
                    "max_risk_score": 1,
                    "max_review_focus_score": 1,
                },
            },
            "recurring_finding_counts": {
                "z::Z finding": 1,
                "a::A finding": 3,
                "b::B finding": 3,
            },
            "recent_architectural_notes": [f"note {i}" for i in range(15)],
        }
    )

    summary = summarize_memory(state)

    assert summary.runs == 4

    hotspots = summary.known_hotspots
    assert [item.path for item in hotspots] == ["a.py", "b.py", "c.py"]

    recurring_titles = [item.model_dump() for item in summary.recurring_finding_titles]
    assert recurring_titles == [
        {"title": "a::A finding", "count": 3},
        {"title": "b::B finding", "count": 3},
        {"title": "z::Z finding", "count": 1},
    ]

    assert summary.recent_architectural_notes == [f"note {i}" for i in range(5, 15)]


def test_update_memory_creates_state_file_and_updates_counts(tmp_path: Path) -> None:
    state = _default_state()

    packet = make_packet(
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                risk_score=7,
                review_focus_score=8,
            ),
            FileImpact(
                path="bloom/providers/factory.py",
                change_origin="unstaged",
                risk_score=3,
                review_focus_score=4,
            ),
        ]
    )

    result = make_result(
        findings=[
            ReviewFinding(
                category="architecture",
                severity="medium",
                file="bloom/app.py",
                title="Factory risk",
                evidence="evidence",
                explanation="explanation",
                suggestion="suggestion",
                confidence="medium",
            )
        ],
        architectural_notes=["  note one  ", "", "note two"],
    )

    update_memory(tmp_path, state, packet, result)

    persisted = json.loads(state_path(tmp_path).read_text(encoding="utf-8"))

    assert persisted["version"] == 1
    assert persisted["runs"] == 1

    app_meta = persisted["files"]["bloom/app.py"]
    assert app_meta["times_seen"] == 1
    assert app_meta["times_high_risk"] == 1
    assert app_meta["times_high_focus"] == 1
    assert app_meta["max_risk_score"] == 7
    assert app_meta["max_review_focus_score"] == 8
    assert app_meta["last_change_origin"] == "committed"
    assert app_meta["last_seen_run"] == 1

    factory_meta = persisted["files"]["bloom/providers/factory.py"]
    assert factory_meta["times_seen"] == 1
    assert factory_meta["times_high_risk"] == 0
    assert factory_meta["times_high_focus"] == 0
    assert factory_meta["max_risk_score"] == 3
    assert factory_meta["max_review_focus_score"] == 4
    assert factory_meta["last_change_origin"] == "unstaged"
    assert factory_meta["last_seen_run"] == 1

    assert persisted["recurring_finding_counts"] == {"architecture::Factory risk": 1}
    assert persisted["recent_architectural_notes"] == ["note one", "note two"]


def test_update_memory_updates_existing_strict_state(tmp_path: Path) -> None:
    state = MemoryState.model_validate(
        {
            "version": 1,
            "runs": 2,
            "files": {
                "bloom/app.py": {
                    "times_seen": 4,
                    "times_high_risk": 1,
                    "times_high_focus": 1,
                    "max_risk_score": 5,
                    "max_review_focus_score": 5,
                    "last_change_origin": "committed",
                    "last_seen_run": 2,
                }
            },
            "recurring_finding_counts": {"architecture::Factory risk": 2},
            "recent_architectural_notes": ["old note"],
        }
    )

    packet = make_packet(
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="unstaged",
                risk_score=6,
                review_focus_score=7,
            )
        ]
    )

    result = make_result(
        findings=[
            ReviewFinding(
                category="architecture",
                severity="medium",
                file="bloom/app.py",
                title="Factory risk",
                evidence="evidence",
                explanation="explanation",
                suggestion="suggestion",
                confidence="medium",
            )
        ],
        architectural_notes=["new note"],
    )

    update_memory(tmp_path, state, packet, result)

    persisted = json.loads(state_path(tmp_path).read_text(encoding="utf-8"))

    assert persisted["runs"] == 3

    app_meta = persisted["files"]["bloom/app.py"]
    assert app_meta["times_seen"] == 5
    assert app_meta["times_high_risk"] == 2
    assert app_meta["times_high_focus"] == 2
    assert app_meta["max_risk_score"] == 6
    assert app_meta["max_review_focus_score"] == 7
    assert app_meta["last_change_origin"] == "unstaged"
    assert app_meta["last_seen_run"] == 3

    assert persisted["recurring_finding_counts"]["architecture::Factory risk"] == 3
    assert persisted["recent_architectural_notes"] == ["old note", "new note"]


def test_update_memory_bounds_recent_architectural_notes_to_last_20(tmp_path: Path) -> None:
    state = MemoryState.model_validate(
        {
            "version": 1,
            "runs": 0,
            "files": {},
            "recurring_finding_counts": {},
            "recent_architectural_notes": [f"old {i}" for i in range(19)],
        }
    )

    packet = make_packet(impacts=[])

    result = make_result(
        findings=[],
        architectural_notes=["new 1", "new 2", "new 3"],
    )

    update_memory(tmp_path, state, packet, result)

    persisted = json.loads(state_path(tmp_path).read_text(encoding="utf-8"))
    notes = persisted["recent_architectural_notes"]

    assert len(notes) == 20
    assert notes == [f"old {i}" for i in range(2, 19)] + ["new 1", "new 2", "new 3"]



def test_update_memory_trims_stale_or_excess_file_entries(tmp_path: Path) -> None:
    state = MemoryState.model_validate(
        {
            "version": 1,
            "runs": 100,
            "files": {
                **{
                    f"stale_{i}.py": {
                        "times_seen": 1,
                        "last_seen_run": 1,
                    }
                    for i in range(510)
                },
                "fresh.py": {
                    "times_seen": 2,
                    "last_seen_run": 100,
                },
            },
            "recurring_finding_counts": {},
            "recent_architectural_notes": [],
        }
    )

    packet = make_packet(
        impacts=[
            FileImpact(
                path="fresh.py",
                change_origin="committed",
                risk_score=7,
                review_focus_score=8,
            )
        ]
    )

    update_memory(tmp_path, state, packet, make_result())

    persisted = json.loads(state_path(tmp_path).read_text(encoding="utf-8"))
    assert len(persisted["files"]) <= 500
    assert "fresh.py" in persisted["files"]

