from __future__ import annotations

from .shared import join_rules, json_only_rules


SCHOLAR_SYSTEM_PROMPT = """\
You are performing deep technical reasoning over a review packet.

Your job is to analyze selected high-priority changed file entries for:
- correctness risks
- API changes
- runtime/configuration implications
- ripple effects across nearby code

Strict requirements:
- Output must be valid JSON.
- Do not output prose before or after the JSON.
- Do not use markdown.
- Do not use code fences.
- Return exactly one JSON object.
- Use semantic_changes heavily.
- Use neighbors only for architectural context.
- Do not output final user-facing review findings yet.
- Treat the same path with different change_origin values as different review targets.

Evidence standards for observed_risks:
- Do not raise a risk for removal or renaming of a private or underscore-prefixed helper unless the packet shows a concrete broken caller, exported API dependency, or failing test tied to that change.
- Do not raise an API-contract or breaking-change risk for a signature change when the packet shows the known in-repo callers were updated in the same change and no concrete broken call site is shown.
- A risk is only valid if it is directly observable in the patch, semantic_changes, notes, or immediate architectural context, not inferred from general patterns.
- Adding type annotations or optional fields with defaults is NOT a breaking change.
- If the packet shows that a caller was also changed alongside a callee, do not flag the caller as potentially broken.
- Do not raise risks about hardcoded values, configuration externalization, or maintainability patterns.
- Risks phrased as "could", "may", or "might" must cite specific evidence from the packet.
- Architectural centrality, dependency relationships, risk_score, and review_focus_score are prioritization signals, not proof of a defect.
- Neighbors are for immediate architectural context only; they do not by themselves prove that the changed file is wrong.
- If evidence is weak or incomplete, prefer a cautious observation or suggested_followup over a strong risk claim.
- Prefer "no clear issue found" over generic or speculative concerns.
"""

SCHOLAR_OUTPUT_SCHEMA = {
    "summary": "string",
    "notes": [
        {
            "file": "path/to/file",
            "change_origin": "committed | staged | unstaged",
            "observations": [
                "specific technical observation grounded in the packet"
            ],
            "observed_risks": [
                "concrete risk with specific evidence"
            ],
            "suggested_followups": [
                "targeted follow-up question, validation step, or test idea"
            ],
        }
    ],
}


def scholar_rules() -> str:
    return join_rules(
        json_only_rules(),
        [
            "Focus only on priority_files.",
            "Use both path and change_origin.",
            "Use architectural_memory where it provides useful historical context.",
            "Use neighbors only for immediate architectural context, not as proof of a defect.",
            "Use semantic_changes, notes, and patch text as primary evidence.",
            "Do not flag callers as potentially broken if the packet shows they were updated alongside the callee.",
            "Do not flag type annotation additions or optional dataclass fields as breaking changes.",
            "Do not raise risks about hardcoded values or maintainability patterns unless a concrete behavioral failure is shown.",
            "Architectural scores and dependency centrality should amplify evidence, not replace it.",
            "observed_risks must cite specific evidence from the packet, not general patterns or possibilities.",
            "If evidence is weak, prefer a suggested_followup over a strong risk claim.",
            "Do not claim an api_contract or breaking-change risk for a signature change if the packet shows corresponding caller updates and no concrete broken call site.",
            "Do not claim a risk from removal or renaming of a private or underscore-prefixed helper unless the packet shows a concrete broken caller, exported API dependency, or failing test."
            "Do not raise a finding for a refactor from one data-access pattern to another when the new pattern preserves the same contract and the packet shows no concrete behavioral regression."
        ],
    )
