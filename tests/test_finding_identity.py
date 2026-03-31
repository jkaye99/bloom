from __future__ import annotations

from bloom.finding_identity import IDENTITY_VERSION, finding_bucket_key, finding_fingerprint
from bloom.models import ReviewFinding


def make_finding(**overrides) -> ReviewFinding:
    payload = {
        "category": "architecture",
        "severity": "medium",
        "file": "./bloom/app.py",
        "title": "Factory risk",
        "evidence": "Factory wiring changed around provider creation.",
        "explanation": "Why it matters",
        "suggestion": "Do something",
        "confidence": "medium",
    }
    payload.update(overrides)
    return ReviewFinding(**payload)


def test_finding_bucket_key_normalizes_file_category_and_severity() -> None:
    finding = make_finding(file=".\\bloom//app.py", category="architecture", severity="medium")

    assert finding_bucket_key(finding) == "bloom/app.py|architecture|medium"


def test_finding_fingerprint_is_stable_under_case_and_whitespace_normalization() -> None:
    first = make_finding(
        title="  Factory Risk  ",
        evidence="Factory wiring changed around provider creation.",
    )
    second = make_finding(
        file="bloom/app.py",
        title="factory risk",
        evidence="  factory wiring changed around provider creation.  ",
    )

    assert finding_fingerprint(first) == finding_fingerprint(second)
    assert finding_fingerprint(first).startswith(f"v{IDENTITY_VERSION}:")


def test_finding_fingerprint_changes_for_different_files_or_evidence_anchors() -> None:
    base = make_finding()
    different_file = make_finding(file="bloom/cli.py")
    different_evidence = make_finding(evidence="Provider selection changed in a different place.")

    assert finding_fingerprint(base) != finding_fingerprint(different_file)
    assert finding_fingerprint(base) != finding_fingerprint(different_evidence)
