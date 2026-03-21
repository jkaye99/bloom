from __future__ import annotations

from bloom.models import ReviewPacket

from .shared import join_rules, json_only_rules, to_json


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


def build_scout_prompt(packet: ReviewPacket) -> str:
    compact_impacts = []
    for impact in packet.impacts:
        compact_impacts.append(
            {
                "path": impact.path,
                "change_origin": impact.change_origin,
                "risk_score": impact.risk_score,
                "risk_reasoning": impact.risk_reasoning,
                "review_focus_score": impact.review_focus_score,
                "review_focus_reasons": impact.review_focus_reasons,
                "risk_flags": impact.risk_flags,
                "semantic_changes": [
                    {
                        "kind": c.kind,
                        "item_kind": c.item_kind,
                        "item_name": c.item_name,
                        "detail": c.detail,
                        "old_value": c.old_value,
                        "new_value": c.new_value,
                    }
                    for c in impact.semantic_changes
                ],
                "component_score": impact.component_score,
                "component_size": impact.component_size,
                "dependencies": impact.dependencies,
                "dependents": impact.dependents,
                "notes": impact.notes,
            }
        )

    payload = {
        "repo_root": packet.repo_root,
        "base_ref": packet.base_ref,
        "merge_base": packet.merge_base,
        "review_mode": packet.review_mode,
        "architectural_memory": packet.architectural_memory,
        "summary": packet.summary,
        "changed_files": [
            {
                "path": cf.path,
                "change_origin": cf.change_origin,
                "status": cf.status,
                "old_path": cf.old_path,
            }
            for cf in packet.changed_files
        ],
        "impacts": compact_impacts,
    }

    rules = join_rules(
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

    return (
        "Select the changed file entries that deserve the deepest review attention.\n\n"
        "Return ONLY a valid JSON object matching this schema:\n"
        f"{to_json(SCOUT_OUTPUT_SCHEMA)}\n\n"
        "Constraints:\n"
        f"{rules}\n\n"
        "Review packet:\n"
        f"{to_json(payload)}"
    )
