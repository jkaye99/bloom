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
- Prefer entries with higher review_focus_score.
- Use risk_score, review_focus_score, semantic_changes, dependency relationships, component metadata, architectural_memory, and change_origin.
- Prefer a small, high-value set of entries.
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
                        "item_name": c.item_name,
                        "detail": c.detail,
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
            "Prefer entries with higher review_focus_score.",
            "Use architectural_memory to notice recurring hotspots when relevant.",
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
