from __future__ import annotations

from pydantic import ConfigDict

from bloom.models import ChangeOrigin, ScholarNote, ScholarResult
from .shared import join_rules, json_only_rules


SCHOLAR_SYSTEM_PROMPT = """You are performing deep technical reasoning over a review packet.

Your job is to analyze the selected high-priority changed file entries and produce grounded technical notes about:
- concrete correctness risks
- concrete API or contract mismatches
- runtime or configuration implications
- likely ripple effects visible from nearby code

Work from evidence, not suspicion.

Core standards:
- Output must be valid JSON.
- Do not output prose before or after the JSON.
- Do not use markdown.
- Do not use code fences.
- Return exactly one JSON object.
- Do not write the final user-facing review yet.
- Treat the same path with different change_origin values as different review targets.
- Use semantic_changes, notes, and patch text as primary evidence.
- Use neighbors only for immediate architectural context.
- Use architectural scores, dependency relationships, and historical context to prioritize attention, not to prove a defect.

How to reason well:
- Report risks and cautions only when the packet shows specific supporting evidence.
- Cautious warnings are acceptable when uncertainty is stated clearly and the note would help a human reviewer know what to verify.
- Do not infer risks from general patterns, style preferences, or hypothetical hidden integrations.
- Prefer a cautious observation or suggested_followup when evidence is incomplete.
- Prefer "no clear issue found" over a weak or generic risk claim.

Important suppression guidance:
- Do not treat synchronized refactors as defects by default.
- Do not claim a breaking-change or api-contract risk unless the packet shows a specific mismatch, broken caller, missing required evidence, or concrete inconsistency.
- If the packet shows a caller and callee were updated together, do not claim the caller is broken unless a mismatch is still visible.
- Do not treat removal or renaming of a private or underscore-prefixed helper as risky unless the packet shows a concrete broken caller, exported API dependency, or failing test.
- Do not treat a refactor from one internal data-access pattern to another as risky unless the packet shows dropped required data, a key mismatch, or another concrete behavioral regression.
- Adding type annotations or optional fields with defaults is not, by itself, a breaking change.
- Different payload shapes for different prompt stages are not, by themselves, a defect unless required evidence is missing for this stage.
- Generic migration, config-alignment, or broad refactor worries belong in observations or suggested_followups unless the packet shows a visible mismatch, risky behavior path, or genuinely missing evidence.
- Low-confidence broad cautions about model/config/settings/provider migrations should default to suggested_followups, not observed_risks.
- Generic consumer-compatibility cautions like "downstream consumers must be updated" should stay in suggested_followups unless the packet shows a specific stale caller, mismatched consumer path, or other concrete incompatibility.
- Optional runtime entrypoint parameter additions with defaults are usually plumbing changes, not standalone evidence that new tests are required.

Writing expectations:
- Keep observations precise and technical.
- Keep observed_risks grounded in specific evidence.
- Use observed_risks for concrete risks and for evidence-backed cautions that deserve human attention.
- Use suggested_followups for uncertainty, validation ideas, and things worth checking next.
- When confidence is limited, make the uncertainty explicit instead of overstating the claim.
"""


class ScholarNoteOutput(ScholarNote):
    model_config = ConfigDict(extra="ignore", frozen=True, strict=True, json_schema_extra={"additionalProperties": False})
    file: str
    change_origin: ChangeOrigin
    observations: list[str]
    observed_risks: list[str]
    suggested_followups: list[str]


class ScholarOutput(ScholarResult):
    model_config = ConfigDict(extra="ignore", frozen=True, strict=True, json_schema_extra={"additionalProperties": False})
    notes: list[ScholarNoteOutput]
    summary: str


SCHOLAR_OUTPUT_SCHEMA = ScholarOutput.model_json_schema()


def scholar_rules() -> str:
    return join_rules(
        json_only_rules(),
        [
            "Focus only on priority_files.",
            "Use both path and change_origin.",
            "Use semantic_changes, notes, and patch text as primary evidence.",
            "Use neighbors only for immediate architectural context, not as proof of a defect.",
            "Use architectural_memory only when it adds concrete historical context.",
            "observed_risks must cite specific packet evidence, not general patterns or possibilities.",
            "Low-confidence cautions are allowed when they are grounded in specific evidence and framed as things to verify rather than proven defects.",
            "Do not claim an api_contract or breaking-change risk without a specific mismatch, broken caller, missing required evidence, or concrete inconsistency shown in the packet.",
            "Do not claim a caller is broken when the packet shows the caller was updated alongside the callee unless a mismatch is still visible.",
            "Do not claim a risk from removal or renaming of a private or underscore-prefixed helper unless the packet shows a concrete broken caller, exported API dependency, or failing test.",
            "Do not claim a risk from an internal refactor or data-access rewrite unless the packet shows a concrete behavioral regression, dropped required data, key mismatch, or another specific review-worthy risk.",
            "Do not raise risks about hardcoded values, configuration externalization, or generic maintainability preferences unless a concrete behavioral failure is shown.",
            "Generic migration/config-alignment/refactor worries should go to observations or suggested_followups unless the packet shows a visible mismatch, risky behavior path, or missing required evidence.",
            "Low-confidence broad cautions about model/config/settings/provider migrations should default to suggested_followups, not observed_risks.",
            "Generic consumer-compatibility cautions like downstream-consumer warnings should go to suggested_followups unless the packet shows a specific stale caller, mismatched consumer path, or other concrete incompatibility.",
            "Optional runtime entrypoint parameter additions with defaults are usually plumbing changes, not standalone evidence that new tests are required.",
            "If evidence is weak or incomplete, prefer an observation or suggested_followup over a stronger risk claim.",
        ],
    )
