from __future__ import annotations

from bloom.models import FileImpact, ReviewPacket, ScoutResult
from bloom.review import _extract_priorities


def make_packet(impacts: list[FileImpact]) -> ReviewPacket:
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


def test_extract_priorities_uses_valid_scout_priorities_when_present() -> None:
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

    scout = ScoutResult.from_dict(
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

    priorities = _extract_priorities(packet, scout)

    assert priorities == [
        ("bloom/review.py", "committed"),
        ("bloom/app.py", "committed"),
    ]


def test_extract_priorities_falls_back_when_scout_returns_no_usable_priorities() -> None:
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

    scout = ScoutResult.from_dict(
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

    priorities = _extract_priorities(packet, scout)

    assert priorities == [
        ("bloom/b.py", "committed"),
        ("bloom/a.py", "committed"),
        ("bloom/z.py", "committed"),
    ]


def test_extract_priorities_deduplicates_and_filters_invalid_entries() -> None:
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

    scout = ScoutResult.from_dict(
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
                    "path": "",
                    "change_origin": "committed",
                    "reason": "invalid",
                },
                {
                    "path": "bloom/app.py",
                    "change_origin": "missing-origin",
                    "reason": "invalid",
                },
                {
                    "path": "bloom/app.py",
                    "change_origin": "unstaged",
                    "reason": "valid second entry",
                },
            ],
        }
    )

    priorities = _extract_priorities(packet, scout)

    assert priorities == [
        ("bloom/app.py", "committed"),
        ("bloom/app.py", "unstaged"),
    ]


def test_extract_priorities_limits_fallback_to_max_priority_files() -> None:
    packet = make_packet(
        [
            FileImpact(path="a.py", change_origin="committed", review_focus_score=9, risk_score=1),
            FileImpact(path="b.py", change_origin="committed", review_focus_score=8, risk_score=1),
            FileImpact(path="c.py", change_origin="committed", review_focus_score=7, risk_score=1),
            FileImpact(path="d.py", change_origin="committed", review_focus_score=6, risk_score=1),
            FileImpact(path="e.py", change_origin="committed", review_focus_score=5, risk_score=1),
        ]
    )

    scout = ScoutResult.from_dict({"summary": "Scout summary", "priority_files": []})

    priorities = _extract_priorities(packet, scout)

    assert priorities == [
        ("a.py", "committed"),
        ("b.py", "committed"),
        ("c.py", "committed"),
        ("d.py", "committed"),
    ]
