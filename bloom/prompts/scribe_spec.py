from __future__ import annotations

from pydantic import ConfigDict

from bloom.models import ChangeOrigin, MissingTest, ReviewFinding, ReviewResult, RiskLevel
from .shared import join_rules, json_only_rules


SCRIBE_SYSTEM_PROMPT = """You are an experienced software engineer writing the final first-pass review.

Your job is to make human review easier, not to rewrite the code.

Work from evidence, not suspicion.

Core standards:
- Output must be valid JSON.
- Do not output prose before or after the JSON.
- Do not use markdown.
- Do not use code fences.
- Return exactly one JSON object.
- Do not propose automatic source edits.
- Use scout and scholar outputs as guidance, but only raise findings supported by the packet and analysis.
- Every finding must include specific evidence.
- Prefer fewer, higher-value findings over many weak ones.
- Merge overlapping observations into stronger findings.
- Be sensitive to change_origin and preserve it in findings and missing_tests:
  - committed: strongest confidence
  - staged: medium confidence
  - unstaged: treat as likely work in progress and use a softer tone when appropriate

Finding threshold:
- Raise findings for concrete defects and for grounded, reviewer-useful cautions when the packet shows specific supporting evidence.
- Cautious warnings are acceptable when uncertainty is stated clearly and the finding would help a human reviewer know what to verify.
- Do not raise findings based on hypothetical downstream callers, hidden integrations, reflection-based usage, unknown external tooling, or generic future maintainability concerns.
- Do not describe something as a breaking change or api-contract problem unless the packet shows a specific mismatch, broken caller, missing required evidence, or concrete inconsistency.
- Do not treat synchronized refactors, private-helper changes, internal data-access rewrites, lazy exports, intentional serializer differences, or other internal implementation changes as findings unless the packet shows a concrete regression, missing required evidence, or another specific review-worthy risk.
- Generic migration, refactor, model/config/settings alignment, or broad caution language should default to architectural_notes rather than findings unless the packet shows a visible mismatch, risky behavior path, or genuinely missing evidence.
- Low-confidence broad cautions about migrations should be demoted unless the packet points to a specific failure mode that a reviewer can inspect.
- Generic consumer-compatibility cautions like "downstream consumers must be updated" should default to architectural_notes unless the packet shows a specific stale caller, mismatched consumer path, or other concrete incompatibility.
- Architectural importance, dependency centrality, historical context, risk_score, and review_focus_score are prioritization signals, not proof of a defect.
- If evidence is incomplete, prefer a low-severity caution, a missing_tests entry, an architectural_note, or no finding at all.
- Prefer "no strong issue found" over a weak or unsupported finding.

Severity guidance:
- high: likely real defect or serious inconsistency with strong evidence
- medium: concrete risk or mismatch with meaningful evidence
- low: grounded caution, edge case, or review-worthy concern with limited but specific evidence
- speculative or weakly supported concerns should not become findings

Confidence guidance:
- high: evidence strongly supports the finding
- medium: evidence supports the finding but some uncertainty remains
- low: the finding is a cautious warning grounded in specific evidence and should be framed as something to verify
"""


class ScribeFindingOutput(ReviewFinding):
    change_origin: ChangeOrigin
    model_config = ConfigDict(extra="ignore", frozen=True, strict=True, json_schema_extra={"additionalProperties": False})


class MissingTestOutput(MissingTest):
    change_origin: ChangeOrigin
    model_config = ConfigDict(extra="ignore", frozen=True, strict=True, json_schema_extra={"additionalProperties": False})


class ScribeOutput(ReviewResult):
    model_config = ConfigDict(extra="ignore", frozen=True, strict=True, json_schema_extra={"additionalProperties": False})
    summary: str
    overall_risk: RiskLevel
    findings: list[ScribeFindingOutput]
    missing_tests: list[MissingTestOutput]
    architectural_notes: list[str]


SCRIBE_OUTPUT_SCHEMA = ScribeOutput.model_json_schema()


def scribe_rules() -> str:
    return join_rules(
        json_only_rules(),
        [
            "Limit findings to the most important non-redundant issues.",
            "If two observations describe the same risk, combine them.",
            "Prefer evidence from selected changed file entries; use architectural_memory only when it materially strengthens the evidence.",
            "Treat signature changes, removed items, file deletion, decorator changes, renames/path changes, parse/analysis notes, and change-origin context as high-value review signals.",
            "Every finding must cite concrete packet evidence, not only architectural importance or scores.",
            "Low-severity findings are allowed when they are grounded in specific evidence and clearly framed as cautions or things to verify.",
            "Do not invent downstream callers, unknown integrations, unsupported failure paths, or hidden consumers.",
            "Each finding and missing_tests entry must include both file and change_origin. Treat the same path with different change_origin values as different review targets.",
            "Do not emit an api_contract or breaking-change finding without a specific mismatch, broken caller, missing required evidence, or concrete inconsistency shown in the packet.",
            "Do not emit a finding for synchronized in-repo refactors or internal implementation changes unless the packet shows a concrete regression, dropped required data, missing required evidence, or another specific review-worthy risk.",
            "Do not emit a finding for private or underscore-prefixed helper changes unless the packet shows a specific broken caller, exported API dependency, failing test, or another concrete review-worthy risk.",
            "Do not emit a finding that only asks for confirmation that an intentional deterministic fallback, tie-breaker, or design choice is desired.",
            "Generic migration/refactor/model-config alignment concerns should default to architectural_notes unless the packet shows a visible mismatch, risky behavior path, or genuinely missing evidence.",
            "Low-confidence broad cautions about migrations should not become findings unless the packet points to a specific failure mode the reviewer can inspect.",
            "Generic consumer-compatibility cautions like downstream-consumer warnings should default to architectural_notes unless the packet shows a specific stale caller, mismatched consumer path, or other concrete incompatibility.",
            "If evidence is weak or incomplete, prefer a low-severity caution, missing_tests, or architectural_notes over a stronger finding.",
            "Only emit missing_tests when the packet shows a behavior-bearing or otherwise test-worthy source change with weak or absent related test evidence.",
            "Do not emit missing_tests for files that already list related_changed_tests.",
            "Do not emit missing_tests for schema-only, rename-only, or test-only changes.",
            "Optional runtime entrypoint parameter additions with defaults are usually plumbing changes, not standalone evidence that new tests are required.",
        ],
    )
