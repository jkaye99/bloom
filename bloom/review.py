from __future__ import annotations

from time import perf_counter
from typing import Callable

from .findings import refine_review_result
from .missing_tests import synthesize_missing_tests
from .models import ReviewPacket, ReviewResult, ScholarResult, ScoutResult
from .priorities import (
    ordered_priority_entries,
    scholar_priority_entries,
)
from .progress import ProgressEvent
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

ProgressCallback = Callable[[ProgressEvent], None]


def _emit_start(
    progress: ProgressCallback | None,
    *,
    stage: str,
    message: str,
) -> float:
    if progress is not None:
        progress(ProgressEvent(kind="start", stage=stage, message=message))
    return perf_counter()


def _emit_finish(
    progress: ProgressCallback | None,
    *,
    stage: str,
    message: str,
    started_at: float,
    stage_timings: dict[str, float],
) -> None:
    elapsed = perf_counter() - started_at
    stage_timings[stage] = elapsed
    if progress is not None:
        progress(
            ProgressEvent(
                kind="finish",
                stage=stage,
                message=message,
                elapsed_seconds=elapsed,
            )
        )


def run_review_pipeline(
    *,
    scout_provider: ReviewerProvider,
    scholar_provider: ReviewerProvider,
    scribe_provider: ReviewerProvider,
    packet: ReviewPacket,
    progress: ProgressCallback | None = None,
) -> tuple[ReviewResult, ScoutResult, ScholarResult, dict[str, float]]:
    stage_timings: dict[str, float] = {}

    scout_message = "Scouting priority files"
    scout_started = _emit_start(progress, stage="scout", message=scout_message)
    scout_result = validate_model_payload(
        ScoutOutput,
        scout_provider.generate_json(
            system_prompt=SCOUT_SYSTEM_PROMPT,
            user_prompt=build_scout_prompt(packet),
        ),
        stage_name="scout",
    )
    _emit_finish(
        progress,
        stage="scout",
        message=scout_message,
        started_at=scout_started,
        stage_timings=stage_timings,
    )

    all_priorities = ordered_priority_entries(packet, scout_result)
    scholar_priorities = scholar_priority_entries(all_priorities)

    scholar_count = len(scholar_priorities)
    scholar_noun = "file" if scholar_count == 1 else "files"
    scholar_message = f"Analyzing {scholar_count} {scholar_noun}"
    scholar_started = _emit_start(progress, stage="scholar", message=scholar_message)
    scholar_result = validate_model_payload(
        ScholarOutput,
        scholar_provider.generate_json(
            system_prompt=SCHOLAR_SYSTEM_PROMPT,
            user_prompt=build_scholar_prompt(packet, scholar_priorities),
        ),
        stage_name="scholar",
    )
    _emit_finish(
        progress,
        stage="scholar",
        message=scholar_message,
        started_at=scholar_started,
        stage_timings=stage_timings,
    )

    scribe_message = "Writing review"
    scribe_started = _emit_start(progress, stage="scribe", message=scribe_message)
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
    _emit_finish(
        progress,
        stage="scribe",
        message=scribe_message,
        started_at=scribe_started,
        stage_timings=stage_timings,
    )

    return final_result, scout_result, scholar_result, stage_timings
