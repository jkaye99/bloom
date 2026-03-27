from __future__ import annotations

from pathlib import Path


_AUDITED_FILES = [
    Path("bloom/analysis/review_facts.py"),
    Path("bloom/findings.py"),
    Path("bloom/priorities.py"),
    Path("bloom/missing_tests.py"),
]

_FORBIDDEN_PATH_ASSUMPTIONS = (
    "bloom/",
    "providers/",
    "prompts/",
    "app.py",
    "review.py",
    "settings.py",
)


def test_core_review_logic_has_no_bloom_specific_path_assumptions() -> None:
    for relative_path in _AUDITED_FILES:
        text = relative_path.read_text(encoding="utf-8")
        for forbidden in _FORBIDDEN_PATH_ASSUMPTIONS:
            assert forbidden not in text, f"{relative_path} still contains Bloom-specific path assumption: {forbidden}"
