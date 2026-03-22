from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .analysis.packet_builder import build_review_packet
from .git_tools import (
    GitError,
    collect_changes,
    current_branch,
    detect_base_ref,
    discover_repo_root,
    get_merge_base,
)
from .memory import load_memory, summarize_memory, update_memory
from .models import ChangedFile, ReviewPacket, ReviewResult, ScholarResult, ScoutResult
from .providers.factory import create_provider
from .review import run_review_pipeline


@dataclass(slots=True)
class ReviewRun:
    repo_root: Path
    branch: str
    mode: str
    base_ref: str
    merge_base: str
    changed_files: list[ChangedFile]
    memory_runs_before: int
    packet: ReviewPacket
    result: ReviewResult
    scout_result: ScoutResult
    scholar_result: ScholarResult


def run_review_job(
    *,
    repo: str | Path = ".",
    base: str | None = None,
    mode: str = "all",
    provider: str = "gemini",
    model: str = "gemini-3.1-flash-lite-preview",
    include_lockfiles: bool = False,
) -> ReviewRun:
    repo_root = discover_repo_root(Path(repo))
    branch = current_branch(repo_root)

    if base is not None:
        base_ref = base
    else:
        try:
            base_ref = detect_base_ref(repo_root)
        except GitError:
            if mode in ("staged", "unstaged"):
                base_ref = "(not used)"
            else:
                raise

    if mode in ("branch", "all"):
        if base_ref == "(not used)":
            raise SystemExit("A base branch is required for branch/all review modes.")
        merge_base = get_merge_base(repo_root, base_ref)
    else:
        merge_base = "(not used)"

    changed_files = collect_changes(
        repo_root,
        mode=mode,
        base_ref=base_ref if base_ref != "(not used)" else "main",
        include_lockfiles=include_lockfiles,
    )

    if not changed_files:
        raise SystemExit(
            f"No changed files found for mode '{mode}' after filtering."
        )

    memory_state = load_memory(repo_root)
    memory_summary = summarize_memory(memory_state)

    packet = build_review_packet(
        repo_root=repo_root,
        base_ref=base_ref,
        merge_base=merge_base,
        changed_files=changed_files,
        review_mode=mode,
        architectural_memory=memory_summary,
    )

    reviewer = create_provider(provider=provider, model=model)
    result, scout_result, scholar_result = run_review_pipeline(reviewer, packet)

    update_memory(repo_root, memory_state, packet, result)

    return ReviewRun(
        repo_root=repo_root,
        branch=branch,
        mode=mode,
        base_ref=base_ref,
        merge_base=merge_base,
        changed_files=changed_files,
        memory_runs_before=int(memory_summary.get("runs", 0)),
        packet=packet,
        result=result,
        scout_result=scout_result,
        scholar_result=scholar_result,
    )
