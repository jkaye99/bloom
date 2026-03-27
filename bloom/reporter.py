from __future__ import annotations

from .models import ReviewResult


def to_markdown(result: ReviewResult) -> str:
    lines: list[str] = []

    lines.append("# PR Review")
    lines.append("")
    lines.append(f"**Overall risk:** {result.overall_risk}")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(result.summary or "No summary provided.")
    lines.append("")

    if result.findings:
        lines.append("## Findings")
        lines.append("")

        severity_order = {"high": 0, "medium": 1, "low": 2}
        findings = sorted(
            result.findings,
            key=lambda f: (
                severity_order.get(f.severity.lower(), 99),
                f.category.lower(),
                f.file,
                f.change_origin,
                f.title,
            ),
        )

        current_severity: str | None = None
        for finding in findings:
            severity = finding.severity.lower()
            if severity != current_severity:
                current_severity = severity
                lines.append(f"### {severity.capitalize()}")
                lines.append("")

            lines.append(f"#### `{finding.file}` [{finding.change_origin}] — {finding.title}")
            lines.append("")
            lines.append(f"**Category:** {finding.category}")
            lines.append("")
            lines.append(f"**Evidence:** {finding.evidence}")
            lines.append("")
            lines.append(f"**Why it matters:** {finding.explanation}")
            lines.append("")
            lines.append(f"**Suggestion:** {finding.suggestion}")
            lines.append("")
            lines.append(f"**Confidence:** {finding.confidence}")
            lines.append("")

    if result.missing_tests:
        lines.append("## Missing Tests")
        lines.append("")
        for item in result.missing_tests:
            lines.append(f"- `{item.file}` [{item.change_origin}] — {item.reason}")
        lines.append("")

    if result.architectural_notes:
        lines.append("## Architectural Notes")
        lines.append("")
        for note in result.architectural_notes:
            lines.append(f"- {note}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
