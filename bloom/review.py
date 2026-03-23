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
from .providers.base import ReviewerProvider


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
    scout_result = ScoutResult.from_dict(scout_raw)

    all_priorities = ordered_priority_entries(packet, scout_result)
    scholar_priorities = scholar_priority_entries(all_priorities)

    scholar_raw = scholar_provider.generate_json(
        system_prompt=SCHOLAR_SYSTEM_PROMPT,
        user_prompt=build_scholar_prompt(packet, scholar_priorities),
    )
    scholar_result = ScholarResult.from_dict(scholar_raw)

    final_raw = scribe_provider.generate_json(
        system_prompt=SCRIBE_SYSTEM_PROMPT,
        user_prompt=build_scribe_prompt(
            packet,
            all_priorities,
            scout_result.to_dict(),
            scholar_result.to_dict(),
        ),
    )
    final_result = ReviewResult.from_dict(final_raw)

    return final_result, scout_result, scholar_result
