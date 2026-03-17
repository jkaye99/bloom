from __future__ import annotations

from bloom.models import ReviewPacket

from .shared import join_rules, json_only_rules, to_json


SCHOLAR_SYSTEM_PROMPT = """\
You are an experienced software engineer performing deep technical reasoning on a review packet.

Your job is to analyze selected high-priority changed file entries and produce technical notes for a later report-writing step.

Strict requirements:
- Output must be valid JSON.
- Do not output prose before or after the JSON.
- Do not use markdown.
- Do not use code fences.
- Return exactly one JSON object.
- Treat the same path with different change_origin values as different review targets.
- Focus on correctness risks, API changes, runtime/configuration implications, and ripple effects.
- Use semantic_changes heavily.
- Use architectural_memory when it helps identify recurring or historically risky areas.
- Use neighbors only for architectural context.
- Be specific and evidence-driven.
- Do not output final user-facing review findings yet.
"""

SCHOLAR_OUTPUT_SCHEMA = {
    "notes": [
        {
            "file": "path/to/file",
            "change_origin": "committed | staged | unstaged",
            "observations": [
                "specific technical observation"
            ],
            "potential_risks": [
                "possible risk or failure mode"
            ],
            "suggested_followups": [
                "test, validation, or review follow-up"
            ],
        }
    ],
    "summary": "short deep-analysis summary",
}


def build_scholar_prompt(packet: ReviewPacket, priority_entries: list[tuple[str, str]]) -> str:
    selected_set = set(priority_entries)

    selected_impacts = [
        impact
        for impact in packet.impacts
        if (impact.path, impact.change_origin) in selected_set
    ]

    payload = {
        "summary": packet.summary,
        "review_mode": packet.review_mode,
        "architectural_memory": packet.architectural_memory,
        "priority_files": [
            {"path": path, "change_origin": change_origin}
            for path, change_origin in priority_entries
        ],
        "impacts": [
            {
                "path": impact.path,
                "change_origin": impact.change_origin,
                "dependencies": impact.dependencies,
                "dependents": impact.dependents,
                "skeleton": impact.skeleton,
                "compact_skeleton": impact.compact_skeleton,
                "component_score": impact.component_score,
                "component_size": impact.component_size,
                "component_members": impact.component_members,
                "risk_flags": impact.risk_flags,
                "risk_score": impact.risk_score,
                "risk_reasoning": impact.risk_reasoning,
                "review_focus_score": impact.review_focus_score,
                "review_focus_reasons": impact.review_focus_reasons,
                "semantic_changes": [
                    {
                        "kind": c.kind,
                        "item_name": c.item_name,
                        "detail": c.detail,
                    }
                    for c in impact.semantic_changes
                ],
                "notes": impact.notes,
                "patch": next(
                    (
                        cf.patch
                        for cf in packet.changed_files
                        if cf.path == impact.path and cf.change_origin == impact.change_origin
                    ),
                    None,
                ),
            }
            for impact in selected_impacts
        ],
        "neighbors": [
            {
                "path": n.path,
                "relation": n.relation,
                "compact_skeleton": n.compact_skeleton,
                "component_score": n.component_score,
                "risk_flags": n.risk_flags,
                "risk_score": n.risk_score,
                "risk_reasoning": n.risk_reasoning,
                "notes": n.notes,
            }
            for n in packet.neighbors
        ],
    }

    rules = join_rules(
        json_only_rules(),
        [
            "Focus only on priority_files.",
            "Use both path and change_origin.",
            "Use architectural_memory where it provides useful historical context.",
            "Use neighbors only for architectural context.",
            "Keep observations concrete and evidence-driven.",
        ],
    )

    return (
        "Perform deep technical reasoning on the selected high-priority changed file entries.\n\n"
        "Return ONLY a valid JSON object matching this schema:\n"
        f"{to_json(SCHOLAR_OUTPUT_SCHEMA)}\n\n"
        "Constraints:\n"
        f"{rules}\n\n"
        "Review packet:\n"
        f"{to_json(payload)}"
    )
