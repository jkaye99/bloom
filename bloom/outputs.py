from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from .models import (
    ReviewArtifact,
    ReviewDebugArtifact,
    ReviewDebugModels,
)
from .reporter import to_markdown

if TYPE_CHECKING:
    from .app import ReviewRun


_STAGE_ORDER = ("scout", "scholar", "scribe")


def _resolve_output_path(repo_root: Path, output_path: str | Path) -> Path:
    path = Path(output_path)
    if path.is_absolute():
        return path
    return repo_root / path


def _build_review_json(run: ReviewRun) -> str:
    review_artifact = ReviewArtifact.from_result(
        run.result,
        stage_timings=run.stage_timings,
    )
    return review_artifact.model_dump_json(indent=2)


def write_outputs(
    run: ReviewRun,
    *,
    json_out: str | Path = "review.json",
    md_out: str | Path = "review.md",
    packet_out: str | Path = "review_packet.json",
    debug_llm_out: str | Path = "review_llm_debug.json",
) -> None:
    packet_path = _resolve_output_path(run.repo_root, packet_out)
    json_path = _resolve_output_path(run.repo_root, json_out)
    md_path = _resolve_output_path(run.repo_root, md_out)
    debug_path = _resolve_output_path(run.repo_root, debug_llm_out)

    packet_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    debug_path.parent.mkdir(parents=True, exist_ok=True)

    packet_path.write_text(
        run.packet.model_dump_json(indent=2),
        encoding="utf-8",
    )

    json_path.write_text(
        _build_review_json(run),
        encoding="utf-8",
    )

    md_path.write_text(
        to_markdown(run.result),
        encoding="utf-8",
    )

    debug_artifact = ReviewDebugArtifact(
        models=ReviewDebugModels(
            scout=str(run.scout_target),
            scholar=str(run.scholar_target),
            scribe=str(run.scribe_target),
        ),
        scout=run.scout_result,
        scholar=run.scholar_result,
    )
    debug_path.write_text(
        debug_artifact.model_dump_json(indent=2),
        encoding="utf-8",
    )


def print_summary(
    run: ReviewRun,
    *,
    json_out: str | Path = "review.json",
    md_out: str | Path = "review.md",
    packet_out: str | Path = "review_packet.json",
    debug_llm_out: str | Path = "review_llm_debug.json",
) -> None:
    origin_counts: dict[str, int] = {}
    for cf in run.changed_files:
        origin_counts[cf.change_origin] = origin_counts.get(cf.change_origin, 0) + 1

    origin_summary = ", ".join(
        f"{origin}={count}" for origin, count in sorted(origin_counts.items())
    )
    unique_paths = len({cf.path for cf in run.changed_files})

    print(f"Repo: {run.repo_root}")
    print(f"Branch: {run.branch}")
    print(f"Mode: {run.mode}")
    print(f"Packet profile: {run.packet.packet_profile}")
    print(f"Base: {run.base_ref}")
    print(f"Head: {run.head_ref}")
    print(f"Merge base: {run.merge_base}")
    print(f"Origins: {origin_summary}")
    print(f"Changed file entries: {len(run.changed_files)}")
    print(f"Unique file paths: {unique_paths}")
    print(f"Memory runs before this review: {run.memory_runs_before}")
    print(f"Scout:   {run.scout_target}")
    print(f"Scholar: {run.scholar_target}")
    print(f"Scribe:  {run.scribe_target}")

    if run.stage_timings:
        print()
        print("Stage timings:")
        for stage in _STAGE_ORDER:
            timing = run.stage_timings.get(stage)
            if timing is None:
                continue
            print(f"{stage.capitalize()}: {timing:.1f}s")

    print()
    print(f"Summary: {run.result.summary}")
    print(f"Overall risk: {run.result.overall_risk}")
    print(f"Wrote {json_out}, {md_out}, {packet_out}, and {debug_llm_out}")
    print()

    for finding in run.result.findings:
        print(f"[{finding.severity.upper()}] {finding.file} [{finding.change_origin}]: {finding.title}")
        print(f"  Category: {finding.category}")
        print(f"  Evidence: {finding.evidence}")
        print(f"  Why: {finding.explanation}")
        print(f"  Suggestion: {finding.suggestion}")
        print(f"  Confidence: {finding.confidence}")
        print()
