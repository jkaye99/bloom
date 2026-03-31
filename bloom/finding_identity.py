from __future__ import annotations

from hashlib import sha256
import re

from .models import ReviewFinding


IDENTITY_VERSION = 1
_MAX_EVIDENCE_ANCHOR_LENGTH = 160
_SEPARATORS_RE = re.compile(r"/+")
_WHITESPACE_RE = re.compile(r"\s+")


def _normalize_text(value: str) -> str:
    return _WHITESPACE_RE.sub(" ", value.strip().lower())


def _normalize_path(path: str) -> str:
    normalized = path.strip().replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = _SEPARATORS_RE.sub("/", normalized)
    return normalized


def _normalized_evidence_anchor(evidence: str) -> str:
    normalized = _normalize_text(evidence)
    return normalized[:_MAX_EVIDENCE_ANCHOR_LENGTH]


def finding_bucket_key(finding: ReviewFinding) -> str:
    return "|".join(
        [
            _normalize_path(finding.file),
            _normalize_text(finding.category),
            _normalize_text(finding.severity),
        ]
    )


def finding_fingerprint(finding: ReviewFinding) -> str:
    bucket_key = finding_bucket_key(finding)
    payload = "\x1f".join(
        [
            str(IDENTITY_VERSION),
            bucket_key,
            _normalize_text(finding.title),
            _normalized_evidence_anchor(finding.evidence),
        ]
    )
    digest = sha256(payload.encode("utf-8")).hexdigest()[:20]
    return f"v{IDENTITY_VERSION}:{digest}"
