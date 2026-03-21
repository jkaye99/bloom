from __future__ import annotations

from bloom.models import ReviewPacket

from .shared import join_rules, json_only_rules, to_json


SCRIBE_SYSTEM_PROMPT = """\
You are an experienced software engineer writing the final first-pass review.

Your job is to make human review easier, not to rewrite the code.

Strict requirements:
- Output must be valid JSON.
- Do not output prose before or after the JSON.
- Do not use markdown.
- Do not use code fences.
- Return exactly one JSON object.
- Do not propose automatic source edits.
- Prioritize higher-risk changed file entries first.
- Use scout and scholar outputs as guidance, but only raise findings supported by the packet and analysis.
- Every finding must include specific evidence.
- Prefer fewer, higher-value findings over many weak ones.
- Merge overlapping observations into stronger findings.
- Use architectural_memory when it helps identify recurring hotspots or historical fragility.
- Be sensitive to change_origin:
  - committed: strongest confidence
  - staged: medium confidence
  - unstaged: treat as likely work in progress and use a softer tone when appropriate

Finding threshold:
- Raise findings only for concrete, evidence-backed problems.
- Do not raise findings based only on hypothetical downstream callers, unknown integrations, future extensibility, or generic maintainability preferences.
- Do not describe something as a breaking change unless the packet shows a specific mismatch, affected caller, or concrete inconsistency.
- Architectural importance, dependency centrality, and historical risk are prioritization signals, not proof of a defect.
- If evidence is incomplete, prefer a missing_tests entry, an architectural_note, or no finding at all.
- Prefer "no strong issue found" over speculative findings.

Severity guidance:
- high: likely real defect or serious inconsistency with strong evidence
- medium: concrete risk or mismatch with meaningful evidence
- low: minor but grounded issue
- speculative or weakly supported concerns should not become findings
"""

SCRIBE_OUTPUT_SCHEMA = {
    "summary": "string",
    "overall_risk": "low | medium | high",
    "findings": [
        {
            "category": "runtime_configuration | correctness | maintainability | architecture | api_contract | testing",
            "severity": "low | medium | high",
            "file": "path/to/file",
            "title": "short issue title",
            "evidence": "specific observed evidence from the packet or scholar notes",
            "explanation": "why this matters",
            "suggestion": "recommended follow-up or question for the author",
            "confidence": "low | medium | high",
        }
    ],
    "missing_tests": [
        {
            "file": "path/to/file",
            "reason": "what appears untested"
        }
    ],
    "architectural_notes": [
        "important system-level observation"
    ],
}


def build_scribe_prompt(
    packet: ReviewPacket,
    scout_result: dict,
    scholar_result: dict,
) -> str:
    selected = [
        (
            item.get("path"),
            item.get("change_origin"),
        )
        for item in scout_result.get("priority_files", [])
        if isinstance(item, dict)
    ]
    selected_set = {
        (path, origin)
        for path, origin in selected
        if isinstance(path, str) and isinstance(origin, str)
    }

    if not selected_set:
        selected_set = {
            (impact.path, impact.change_origin)
            for impact in sorted(
                packet.impacts,
                key=lambda i: (-i.review_focus_score, -i.risk_score, i.path, i.change_origin),
            )[:4]
        }

    selected_impacts = [
        {
            "path": impact.path,
            "change_origin": impact.change_origin,
            "risk_score": impact.risk_score,
            "risk_reasoning": impact.risk_reasoning,
            "review_focus_score": impact.review_focus_score,
            "review_focus_reasons": impact.review_focus_reasons,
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
            "notes": impact.notes,
        }
        for impact in packet.impacts
        if (impact.path, impact.change_origin) in selected_set
    ]

    changed_overview = [
        {
            "path": cf.path,
            "change_origin": cf.change_origin,
            "status": cf.status,
            "old_path": cf.old_path,
        }
        for cf in packet.changed_files
    ]

    payload = {
        "summary": packet.summary,
        "review_mode": packet.review_mode,
        "architectural_memory": packet.architectural_memory,
        "changed_file_overview": changed_overview,
        "priority_impacts": selected_impacts,
        "scout": scout_result,
        "scholar": scholar_result,
    }

    rules = join_rules(
        json_only_rules(),
        [
            "Limit findings to the most important non-redundant issues.",
            "If two observations describe the same risk, combine them.",
            "Prefer evidence from selected changed file entries; use historical memory only when it materially helps.",
            "Pay the most attention to entries with the highest risk_score and review_focus_score, but do not treat those scores as proof of a defect.",
            "Treat signature changes, removed items, file deletion, decorator changes, renames/path changes, parse/analysis notes, and change-origin context as high-value review signals.",
            "Do not invent downstream callers, unknown integrations, or unsupported failure paths.",
            "Do not call something a breaking change without a specific mismatch or affected caller shown in the packet or scholar notes.",
            "Do not emit findings for generic future maintainability or extensibility concerns unless they are directly tied to changed behavior.",
            "When evidence is weak, prefer missing_tests or architectural_notes over a finding.",
            "Every finding must cite concrete packet evidence, not only broad architectural importance.",
            "Treat impact notes stating annotation-only changes or co-updated dependents/dependencies as counter-evidence that should suppress api_contract findings.",
        ],
    )

    return (
        "Write the final first-pass review.\n\n"
        "Return ONLY a valid JSON object matching this schema:\n"
        f"{to_json(SCRIBE_OUTPUT_SCHEMA)}\n\n"
        "Constraints:\n"
        f"{rules}\n\n"
        "Review materials:\n"
        f"{to_json(payload)}"
    )
