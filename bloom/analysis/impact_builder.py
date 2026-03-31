from __future__ import annotations

from bloom.policy import ReviewPolicy
from bloom.roles import TEST_SUPPORT
from bloom.utils import make_entry_key

from .models import ChangedFileContext, ImpactAssessment
from .review_facts import ChangedTestContext, derive_review_facts
from .scoring import review_focus_score, risk_score_and_reasoning


def _dedupe_notes(notes: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []

    for note in notes:
        if not note or note in seen:
            continue
        seen.add(note)
        deduped.append(note)

    return deduped


def build_changed_test_context_map(
    contexts: list[ChangedFileContext],
) -> dict[tuple[str, str], ChangedTestContext]:
    return {
        make_entry_key(context.path, context.changed_file.change_origin): context.to_changed_test_context()
        for context in contexts
        if context.file_role == TEST_SUPPORT
    }


def build_impact_assessments(
    contexts: list[ChangedFileContext],
    *,
    policy: ReviewPolicy,
    changed_test_contexts: dict[tuple[str, str], ChangedTestContext] | None = None,
) -> list[ImpactAssessment]:
    if changed_test_contexts is None:
        changed_test_contexts = build_changed_test_context_map(contexts)

    assessments: list[ImpactAssessment] = []

    for context in contexts:
        notes = list(context.notes)

        facts = derive_review_facts(
            path=context.path,
            status=context.changed_file.status,
            semantic_changes=context.semantic_changes,
            dependencies=context.dependencies,
            dependents=context.dependents,
            cluster_members=context.component_members,
            changed_test_contexts=changed_test_contexts,
            policy=policy,
        )

        if facts.related_changed_tests:
            notes.append(
                "[context] Related changed tests: "
                + ", ".join(facts.related_changed_tests)
                + "."
            )

        risk_score_value, risk_reasoning, risk_flags = risk_score_and_reasoning(
            context.path,
            context.dependencies,
            context.dependents,
            context.component_score,
            context.component_size,
            file_role=context.file_role,
        )
        focus_score, focus_reasons = review_focus_score(
            context.path,
            context.semantic_changes,
            context.dependencies,
            context.dependents,
            context.component_score,
            context.component_size,
            context.changed_file.patch,
            file_role=context.file_role,
        )

        assessments.append(
            ImpactAssessment.from_changed_file_context(
                context,
                facts=facts,
                notes=_dedupe_notes(notes),
            ).model_copy(
                update={
                    "risk_flags": list(risk_flags),
                    "risk_score": risk_score_value,
                    "risk_reasoning": list(risk_reasoning),
                    "review_focus_score": focus_score,
                    "review_focus_reasons": list(focus_reasons),
                }
            )
        )

    return assessments
