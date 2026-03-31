from __future__ import annotations

import json
from pathlib import Path

from bloom.finding_identity import IDENTITY_VERSION, finding_bucket_key, finding_fingerprint
from bloom.memory import (
    _default_state,
    load_memory,
    state_path,
    summarize_memory,
    update_memory,
)
from bloom.models import (
    ChangedFile,
    FileImpact,
    MemoryState,
    ReviewFinding,
    ReviewPacket,
    ReviewResult,
)


def make_packet(*, impacts: list[FileImpact], review_mode: str = "branch") -> ReviewPacket:
    changed_files = [
        ChangedFile(
            path=impact.path,
            status="M",
            patch="@@ patch",
            change_origin=impact.change_origin,
        )
        for impact in impacts
    ]
    return ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode=review_mode,
        architectural_memory={"runs": 0},
        changed_files=changed_files,
        impacts=impacts,
        neighbors=[],
        analysis_health={},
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


def make_finding(**overrides) -> ReviewFinding:
    payload = {
        "category": "architecture",
        "severity": "medium",
        "file": "bloom/app.py",
        "title": "Factory risk",
        "evidence": "Factory wiring changed around provider creation.",
        "explanation": "explanation",
        "suggestion": "suggestion",
        "confidence": "medium",
    }
    payload.update(overrides)
    return ReviewFinding(**payload)


def test_state_path_points_to_bloom_state_json(tmp_path: Path) -> None:
    assert state_path(tmp_path) == tmp_path / ".bloom" / "state.json"


def test_default_state_has_expected_shape() -> None:
    state = _default_state()

    assert isinstance(state, MemoryState)
    assert state.model_dump() == {
        "version": 2,
        "identity_version": 1,
        "runs": 0,
        "files": {},
        "finding_buckets": {},
        "finding_fingerprints": {},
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
                "identity_version": 1,
                "runs": 5,
                "files": {"x.py": {"times_seen": 3}},
                "finding_buckets": {},
                "finding_fingerprints": {},
                "recent_architectural_notes": [],
            }
        ),
        encoding="utf-8",
    )

    state = load_memory(tmp_path)

    assert state == _default_state()


def test_load_memory_returns_default_for_identity_version_mismatch(tmp_path: Path) -> None:
    path = state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "version": 2,
                "identity_version": 999,
                "runs": 5,
                "files": {"x.py": {"times_seen": 3}},
                "finding_buckets": {},
                "finding_fingerprints": {},
                "recent_architectural_notes": [],
            }
        ),
        encoding="utf-8",
    )

    state = load_memory(tmp_path)

    assert state == _default_state()


def test_load_memory_returns_default_for_legacy_v1_state(tmp_path: Path) -> None:
    legacy = {
        "version": 1,
        "runs": 3,
        "files": {
            "bloom/app.py": {
                "times_seen": 2,
                "times_high_risk": 1,
                "times_high_focus": 1,
                "max_risk_score": 7,
                "max_review_focus_score": 8,
                "last_change_origin": "committed",
                "last_seen_run": 3,
            }
        },
        "recurring_finding_counts": {"architecture::Factory risk": 2},
        "recent_architectural_notes": ["note 1"],
    }

    path = state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(legacy), encoding="utf-8")

    state = load_memory(tmp_path)

    assert state == _default_state()


def test_load_memory_returns_default_for_invalid_json(tmp_path: Path) -> None:
    path = state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{ not valid json", encoding="utf-8")

    state = load_memory(tmp_path)

    assert state == _default_state()


def test_load_memory_returns_valid_state_when_shape_and_version_match(tmp_path: Path) -> None:
    fingerprint_finding = make_finding()

    expected = {
        "version": 2,
        "identity_version": 1,
        "runs": 3,
        "files": {"bloom/app.py": {"times_seen": 2}},
        "finding_buckets": {
            finding_bucket_key(fingerprint_finding): {
                "count": 1,
                "first_seen_run": 3,
                "last_seen_run": 3,
                "files_seen": ["bloom/app.py"],
                "severities_seen": ["medium"],
                "category": "architecture",
                "severity": "medium",
            }
        },
        "finding_fingerprints": {
            finding_fingerprint(fingerprint_finding): {
                "count": 1,
                "first_seen_run": 3,
                "last_seen_run": 3,
                "files_seen": ["bloom/app.py"],
                "severities_seen": ["medium"],
                "bucket_key": finding_bucket_key(fingerprint_finding),
                "title": "Factory risk",
            }
        },
        "recent_architectural_notes": ["note 1"],
    }

    path = state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(expected), encoding="utf-8")

    state = load_memory(tmp_path)

    assert state.version == 2
    assert state.identity_version == 1
    assert state.runs == 3
    assert state.recent_architectural_notes == ["note 1"]
    assert state.files["bloom/app.py"].times_seen == 2
    assert state.files["bloom/app.py"].times_high_risk == 0
    assert state.files["bloom/app.py"].times_high_focus == 0
    assert state.files["bloom/app.py"].max_risk_score == 0
    assert state.files["bloom/app.py"].max_review_focus_score == 0
    assert state.files["bloom/app.py"].last_change_origin == ""
    assert len(state.finding_buckets) == 1
    assert len(state.finding_fingerprints) == 1


def test_load_memory_returns_default_for_hidden_type_coercion_in_persisted_state(tmp_path: Path) -> None:
    path = state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "version": 2,
                "identity_version": 1,
                "runs": "7",
                "files": {"bloom/app.py": {"times_seen": 1}},
                "finding_buckets": {},
                "finding_fingerprints": {},
                "recent_architectural_notes": [],
            }
        ),
        encoding="utf-8",
    )

    state = load_memory(tmp_path)

    assert state == _default_state()


def test_summarize_memory_sorts_hotspots_and_recurring_titles_and_trims_notes() -> None:
    finding_a = make_finding(title="A finding", evidence="alpha")
    finding_b = make_finding(title="B finding", evidence="bravo")
    finding_z = make_finding(title="Z finding", evidence="zulu")

    state = MemoryState.model_validate(
        {
            "version": 2,
            "identity_version": 1,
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
            "finding_buckets": {},
            "finding_fingerprints": {
                finding_fingerprint(finding_z): {
                    "count": 1,
                    "first_seen_run": 1,
                    "last_seen_run": 1,
                    "files_seen": ["bloom/app.py"],
                    "severities_seen": ["medium"],
                    "bucket_key": finding_bucket_key(finding_z),
                    "title": "Z finding",
                },
                finding_fingerprint(finding_a): {
                    "count": 3,
                    "first_seen_run": 1,
                    "last_seen_run": 3,
                    "files_seen": ["bloom/app.py"],
                    "severities_seen": ["medium"],
                    "bucket_key": finding_bucket_key(finding_a),
                    "title": "A finding",
                },
                finding_fingerprint(finding_b): {
                    "count": 3,
                    "first_seen_run": 2,
                    "last_seen_run": 4,
                    "files_seen": ["bloom/app.py"],
                    "severities_seen": ["medium"],
                    "bucket_key": finding_bucket_key(finding_b),
                    "title": "B finding",
                },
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
        {"title": "A finding", "count": 3},
        {"title": "B finding", "count": 3},
        {"title": "Z finding", "count": 1},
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
                change_origin="committed",
                risk_score=3,
                review_focus_score=4,
            ),
        ],
        review_mode="branch",
    )

    finding = make_finding()

    result = make_result(
        findings=[finding],
        architectural_notes=["  note one  ", "", "note two"],
    )

    update_memory(tmp_path, state, packet, result)

    persisted = json.loads(state_path(tmp_path).read_text(encoding="utf-8"))

    assert persisted["version"] == 2
    assert persisted["identity_version"] == IDENTITY_VERSION
    assert persisted["runs"] == 1

    app_meta = persisted["files"]["bloom/app.py"]
    assert app_meta["times_seen"] == 1
    assert app_meta["times_high_risk"] == 1
    assert app_meta["times_high_focus"] == 1
    assert app_meta["max_risk_score"] == 7
    assert app_meta["max_review_focus_score"] == 8
    assert app_meta["last_change_origin"] == "committed"

    factory_meta = persisted["files"]["bloom/providers/factory.py"]
    assert factory_meta["times_seen"] == 1
    assert factory_meta["times_high_risk"] == 0
    assert factory_meta["times_high_focus"] == 0
    assert factory_meta["max_risk_score"] == 3
    assert factory_meta["max_review_focus_score"] == 4
    assert factory_meta["last_change_origin"] == "committed"

    bucket_key = finding_bucket_key(finding)
    fingerprint = finding_fingerprint(finding)

    assert persisted["finding_buckets"][bucket_key]["count"] == 1
    assert persisted["finding_buckets"][bucket_key]["files_seen"] == ["bloom/app.py"]
    assert persisted["finding_fingerprints"][fingerprint]["count"] == 1
    assert persisted["finding_fingerprints"][fingerprint]["title"] == "Factory risk"
    assert persisted["recent_architectural_notes"] == ["note one", "note two"]


def test_update_memory_updates_existing_strict_state(tmp_path: Path) -> None:
    finding = make_finding()

    state = MemoryState.model_validate(
        {
            "version": 2,
            "identity_version": 1,
            "runs": 2,
            "files": {
                "bloom/app.py": {
                    "times_seen": 4,
                    "times_high_risk": 1,
                    "times_high_focus": 1,
                    "max_risk_score": 5,
                    "max_review_focus_score": 5,
                    "last_change_origin": "committed",
                }
            },
            "finding_buckets": {
                finding_bucket_key(finding): {
                    "count": 2,
                    "first_seen_run": 1,
                    "last_seen_run": 2,
                    "files_seen": ["bloom/app.py"],
                    "severities_seen": ["medium"],
                    "category": "architecture",
                    "severity": "medium",
                }
            },
            "finding_fingerprints": {
                finding_fingerprint(finding): {
                    "count": 2,
                    "first_seen_run": 1,
                    "last_seen_run": 2,
                    "files_seen": ["bloom/app.py"],
                    "severities_seen": ["medium"],
                    "bucket_key": finding_bucket_key(finding),
                    "title": "Factory risk",
                }
            },
            "recent_architectural_notes": ["old note"],
        }
    )

    packet = make_packet(
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                risk_score=6,
                review_focus_score=7,
            )
        ],
        review_mode="branch",
    )

    result = make_result(
        findings=[finding],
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
    assert app_meta["last_change_origin"] == "committed"

    assert persisted["finding_buckets"][finding_bucket_key(finding)]["count"] == 3
    assert persisted["finding_fingerprints"][finding_fingerprint(finding)]["count"] == 3
    assert persisted["recent_architectural_notes"] == ["old note", "new note"]


def test_update_memory_hotspots_only_does_not_update_runs_findings_or_notes(tmp_path: Path) -> None:
    finding = make_finding()

    state = _default_state()
    packet = make_packet(
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="unstaged",
                risk_score=6,
                review_focus_score=7,
            )
        ],
        review_mode="staged",
    )
    result = make_result(findings=[finding], architectural_notes=["note"])

    update_memory(tmp_path, state, packet, result)

    persisted = json.loads(state_path(tmp_path).read_text(encoding="utf-8"))

    assert persisted["runs"] == 0
    assert persisted["files"]["bloom/app.py"]["times_seen"] == 1
    assert persisted["files"]["bloom/app.py"]["last_change_origin"] == "unstaged"
    assert persisted["files"]["bloom/app.py"]["last_seen_run"] == 0
    assert persisted["finding_buckets"] == {}
    assert persisted["finding_fingerprints"] == {}
    assert persisted["recent_architectural_notes"] == []


def test_update_memory_skip_policy_writes_nothing_when_no_changed_files(tmp_path: Path) -> None:
    state = _default_state()
    packet = ReviewPacket(
        repo_root=".",
        base_ref="main",
        merge_base="abc123",
        review_mode="branch",
        packet_profile="standard",
        triage_mode="standard",
        large_refactor={"enabled": False},
        architectural_memory={"runs": 0},
        changed_files=[],
        impacts=[],
        neighbors=[],
        analysis_health={},
        summary="test packet",
    )
    result = make_result()

    update_memory(tmp_path, state, packet, result)

    assert state == _default_state()
    assert not state_path(tmp_path).exists()


def test_update_memory_bounds_recent_architectural_notes_to_last_20(tmp_path: Path) -> None:
    state = MemoryState.model_validate(
        {
            "version": 2,
            "identity_version": 1,
            "runs": 0,
            "files": {},
            "finding_buckets": {},
            "finding_fingerprints": {},
            "recent_architectural_notes": [f"old {i}" for i in range(19)],
        }
    )

    packet = make_packet(
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                risk_score=1,
                review_focus_score=1,
            )
        ],
        review_mode="branch",
    )

    result = make_result(
        findings=[],
        architectural_notes=["new 1", "new 2", "new 3"],
    )

    update_memory(tmp_path, state, packet, result)

    persisted = json.loads(state_path(tmp_path).read_text(encoding="utf-8"))
    notes = persisted["recent_architectural_notes"]

    assert len(notes) == 20
    assert notes == [f"old {i}" for i in range(2, 19)] + ["new 1", "new 2", "new 3"]


def test_update_memory_same_bucket_allows_multiple_fingerprints(tmp_path: Path) -> None:
    state = _default_state()
    packet = make_packet(
        impacts=[
            FileImpact(
                path="bloom/app.py",
                change_origin="committed",
                risk_score=7,
                review_focus_score=8,
            )
        ],
        review_mode="branch",
    )

    finding_one = make_finding(
        title="Factory risk",
        evidence="Factory wiring changed around provider creation.",
    )
    finding_two = make_finding(
        title="Factory risk",
        evidence="Provider registry wiring changed around provider creation.",
    )

    result = make_result(findings=[finding_one, finding_two])

    update_memory(tmp_path, state, packet, result)

    persisted = json.loads(state_path(tmp_path).read_text(encoding="utf-8"))

    bucket_key = finding_bucket_key(finding_one)
    fingerprint_one = finding_fingerprint(finding_one)
    fingerprint_two = finding_fingerprint(finding_two)

    assert bucket_key == finding_bucket_key(finding_two)
    assert fingerprint_one != fingerprint_two

    assert persisted["finding_buckets"][bucket_key]["count"] == 2
    assert len(persisted["finding_fingerprints"]) == 2
    assert persisted["finding_fingerprints"][fingerprint_one]["count"] == 1
    assert persisted["finding_fingerprints"][fingerprint_two]["count"] == 1
