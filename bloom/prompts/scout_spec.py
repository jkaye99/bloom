from __future__ import annotations

from pydantic import ConfigDict

from bloom.models import ScoutPriority, ScoutResult
from .shared import join_rules, json_only_rules


SCOUT_SYSTEM_PROMPT = """You are an experienced software engineer performing pull request triage.

Your only job is to rank the changed file entries that deserve the deepest review attention.

Select review targets, not final findings.

Core standards:
- Output must be valid JSON.
- Do not output prose before or after the JSON.
- Do not use markdown.
- Do not use code fences.
- Return exactly one JSON object.
- Focus only on changed file entries, not neighbors.
- Treat the same path with different change_origin values as different review targets.
- Prefer a short, high-value ranked shortlist.

How to prioritize:
- Prefer entries with concrete semantic changes, analysis notes, parse warnings, or other direct evidence-bearing changes.
- Strong signals include signature changes, item removals, file deletion, path changes, decorator changes, and parse or analysis notes.
- Prefer production code, entrypoints, workflow or orchestration changes, interface or integration boundary changes, persistence/configuration changes, and shared contract changes over tests when both are updated together.
- Treat tests as secondary to the corresponding source-file change. Do not spend multiple shortlist slots on tests when one source change explains the same behavior, unless a test introduces new logic or is the clearest evidence of a contract change.
- When the shortlist is limited, prefer one representative source file from each distinct change cluster before selecting additional supporting tests for the same cluster.
- If triage_mode is large_refactor, preserve coverage across the representative role buckets listed in large_refactor.representative_roles before spending extra slots on nearby duplicates.
- If triage_mode is large_refactor, do not let entrypoint/orchestration, interface/integration, persistence, analysis, tooling, or test representatives disappear behind nearby contract or configuration representatives.
- Use review_focus_score, risk_score, architectural centrality, dependency relationships, component metadata, and architectural_memory as supporting prioritization signals, not as sole justification.
- Do not prioritize a file only because it is central, historically important, high fan-out, or otherwise architecturally prominent.
- Prefer evidence-bearing changes over speculative risk.
- Each priority_files item must contain only path, change_origin, and reason.
"""


class ScoutPriorityFileOutput(ScoutPriority):
    model_config = ConfigDict(extra="ignore", frozen=True, strict=True, json_schema_extra={"additionalProperties": False})


class ScoutOutput(ScoutResult):
    model_config = ConfigDict(extra="ignore", frozen=True, strict=True, json_schema_extra={"additionalProperties": False})
    priority_files: list[ScoutPriorityFileOutput]
    summary: str


SCOUT_OUTPUT_SCHEMA = ScoutOutput.model_json_schema()


def scout_rules() -> str:
    return join_rules(
        json_only_rules(),
        [
            "priority_files must reference only entries present in changed_files.",
            "Use both path and change_origin.",
            "Return a short ranked shortlist, not an exhaustive list.",
            "Prefer entries with concrete semantic changes, analysis notes, parse warnings, deletions, renames, decorator changes, or signature changes.",
            "Prefer production code and entrypoint/interface/integration/orchestration changes over tests when both are updated together.",
            "Treat tests as secondary to the corresponding source change; do not select multiple tests for the same source-level change unless they introduce new logic or are the clearest evidence of a contract change.",
            "When the shortlist is limited, prefer one representative source file from each distinct change cluster before selecting additional supporting tests for that same cluster.",
            "If triage_mode is large_refactor, preserve coverage across large_refactor.representative_roles before spending slots on nearby duplicates.",
            "If triage_mode is large_refactor, do not let entrypoint/orchestration/interface/integration/persistence/analysis/tooling/test representatives disappear behind nearby contract or configuration representatives.",
            "Use review_focus_score, risk_score, architectural importance, dependency relationships, and historical context as supporting signals, not sole justification.",
            "Do not prioritize an entry only because it is central, historically important, or high fan-out.",
            "Each priority_files item must contain only path, change_origin, and reason.",
        ],
    )
