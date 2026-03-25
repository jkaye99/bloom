from __future__ import annotations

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
    scout_raw = scout_provider.generate_json(
        system_prompt=SCOUT_SYSTEM_PROMPT,
        user_prompt=build_scout_prompt(packet),
    )
    scout_output = validate_model_payload(
        ScoutOutput,
        scout_raw,
        stage_name="scout",
    )
    scout_result = ScoutResult.model_validate(scout_output.model_dump())

    all_priorities = ordered_priority_entries(packet, scout_result)
    scholar_priorities = scholar_priority_entries(all_priorities)

    scholar_raw = scholar_provider.generate_json(
        system_prompt=SCHOLAR_SYSTEM_PROMPT,
        user_prompt=build_scholar_prompt(packet, scholar_priorities),
    )
    scholar_output = validate_model_payload(
        ScholarOutput,
        scholar_raw,
        stage_name="scholar",
    )
    scholar_result = ScholarResult.model_validate(scholar_output.model_dump())

    final_raw = scribe_provider.generate_json(
        system_prompt=SCRIBE_SYSTEM_PROMPT,
        user_prompt=build_scribe_prompt(
            packet,
            all_priorities,
            scout_result.model_dump(),
            scholar_result.model_dump(),
        ),
    )
    scribe_output = validate_model_payload(
        ScribeOutput,
        final_raw,
        stage_name="scribe",
    )
    final_result = ReviewResult.model_validate(scribe_output.model_dump())

    return final_result, scout_result, scholar_result
