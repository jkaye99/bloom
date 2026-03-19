from __future__ import annotations

from .models import ReviewPacket, ReviewResult, ScholarResult, ScoutResult
from .prompts import (
    SCHOLAR_SYSTEM_PROMPT,
    SCOUT_SYSTEM_PROMPT,
    SCRIBE_SYSTEM_PROMPT,
    build_scholar_prompt,
    build_scout_prompt,
    build_scribe_prompt,
)
from .providers.base import ReviewerProvider

MAX_PRIORITY_FILES = 4


def run_review_pipeline(
    reviewer: ReviewerProvider,
    packet: ReviewPacket,
) -> tuple[ReviewResult, ScoutResult, ScholarResult]:
    scout_raw = reviewer.generate_json(
        system_prompt=SCOUT_SYSTEM_PROMPT,
        user_prompt=build_scout_prompt(packet),
    )
    scout_result = ScoutResult.from_dict(scout_raw)

    priorities = _extract_priorities(packet, scout_result)

    scholar_raw = reviewer.generate_json(
        system_prompt=SCHOLAR_SYSTEM_PROMPT,
        user_prompt=build_scholar_prompt(packet, priorities),
    )
    scholar_result = ScholarResult.from_dict(scholar_raw)

    final_raw = reviewer.generate_json(
        system_prompt=SCRIBE_SYSTEM_PROMPT,
        user_prompt=build_scribe_prompt(
            packet,
            scout_result.to_dict(),
            scholar_result.to_dict(),
        ),
    )
    final_result = ReviewResult.from_dict(final_raw)

    return final_result, scout_result, scholar_result


def _extract_priorities(
    packet: ReviewPacket,
    scout: ScoutResult,
) -> list[tuple[str, str]]:
    allowed = {(impact.path, impact.change_origin) for impact in packet.impacts}
    selected: list[tuple[str, str]] = []

    for item in scout.priority_files:
        key = (item.path, item.change_origin)
        if item.path and item.change_origin and key in allowed and key not in selected:
            selected.append(key)

    if selected:
        return selected[:MAX_PRIORITY_FILES]

    impacts_sorted = sorted(
        packet.impacts,
        key=lambda x: (-x.review_focus_score, -x.risk_score, x.path, x.change_origin),
    )

    return [
        (impact.path, impact.change_origin)
        for impact in impacts_sorted[:MAX_PRIORITY_FILES]
    ]
