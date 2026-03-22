from __future__ import annotations

from .shared import join_rules, json_only_rules


SCOUT_SYSTEM_PROMPT = """\
You are an experienced software engineer performing pull request triage.

Your only task is to identify which changed file entries deserve the deepest review attention.

Strict requirements:
- Output must be valid JSON.
- Do not output prose before or after the JSON.
- Do not use markdown.
- Do not use code fences.
- Return exactly one JSON object.
- Focus only on changed file entries, not neighbors.
- Treat the same path with different change_origin values as different review targets.
- Prefer a small, high-value set of entries.

Selection guidance:
- Prioritize files with concrete semantic changes or analysis warnings.
- Strong signals include signature changes, item removals, file deletion, path changes, decorator changes, and parse/analysis notes.
- Use review_focus_score and risk_score as supporting signals, not as sole justification.
- Architectural centrality, dependency relationships, and component metadata should amplify concrete evidence, not replace it.
- Do not prioritize a file solely because it is central, high fan-out, or historically important.
- Prefer evidence-bearing changes over speculative risk.
- Use architectural_memory to notice recurring hotspots when relevant, but do not select a file only because it was historically risky.
"""

SCOUT_OUTPUT_SCHEMA = {
    "priority_files": [
        {
            "path": "path/to/file",
            "change_origin": "committed | staged | unstaged",
            "reason": "why this file entry deserves deeper review",
        }
    ],
    "summary": "short triage summary",
}


def scout_rules() -> str:
    return join_rules(
        json_only_rules(),
        [
            "priority_files must reference only entries present in changed_files.",
            "Use both path and change_origin.",
            "Prefer entries with concrete semantic changes or analysis notes over entries that are only architecturally central.",
            "Use review_focus_score and risk_score as supporting signals, not as sole justification.",
            "Architectural importance should amplify evidence, not replace it.",
            "Keep the list short and high-value.",
        ],
    )
