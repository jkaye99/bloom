from __future__ import annotations

from .findings import refine_review_result
from .missing_tests import synthesize_missing_tests
from .models import ReviewPacket, ReviewResult, ScholarResult, ScoutResult
from .priorities import (
    ordered_priority_entries,
    scholar_priority_entries,
)
from .prompts import (
    SCHOLAR_SYSTEM_PROMPT,
    SCOUT_SYSTEM_PROMPT,
    SCRIBE_SYSTEM_PROMPT,
    build_scholar_prompt,
    build_scout_prompt,
    build_scribe_prompt,
)
from .prompts.scout_spec import ScoutOutput
from .prompts.scholar_spec import ScholarOutput
from .prompts.scribe_spec import ScribeOutput
from .providers.base import ReviewerProvider
from .providers.json_utils import validate_model_payload


def run_review_pipeline(
    *,
    scout_provider: ReviewerProvider,
    scholar_provider: ReviewerProvider,
    scribe_provider: ReviewerProvider,
    packet: ReviewPacket,
) -> tuple[ReviewResult, ScoutResult, ScholarResult]:
    scout_result = validate_model_payload(
        ScoutOutput,
        scout_provider.generate_json(
            system_prompt=SCOUT_SYSTEM_PROMPT,
            user_prompt=build_scout_prompt(packet),
        ),
        stage_name="scout",
    )

    all_priorities = ordered_priority_entries(packet, scout_result)
    scholar_priorities = scholar_priority_entries(all_priorities)

    scholar_result = validate_model_payload(
        ScholarOutput,
        scholar_provider.generate_json(
            system_prompt=SCHOLAR_SYSTEM_PROMPT,
            user_prompt=build_scholar_prompt(packet, scholar_priorities),
        ),
        stage_name="scholar",
    )

    final_result = validate_model_payload(
        ScribeOutput,
        scribe_provider.generate_json(
            system_prompt=SCRIBE_SYSTEM_PROMPT,
            user_prompt=build_scribe_prompt(
                packet,
                all_priorities,
                scout_result,
                scholar_result,
            ),
        ),
        stage_name="scribe",
    )
    final_result = final_result.model_copy(
        update={
            "missing_tests": synthesize_missing_tests(
                packet,
                final_result.missing_tests,
            )
        }
    )
    final_result = refine_review_result(packet, final_result)

    return final_result, scout_result, scholar_result
