from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .analysis.lorekeeper_adapter import build_analysis_config
from .analysis.packet_builder import build_analysis_run
from .analysis.pipeline import AnalysisRun
from .git_tools import (
    GitError,
    collect_changes,
    current_branch,
    detect_base_ref,
    discover_repo_root,
    get_merge_base,
)
from .memory import load_memory, summarize_memory, update_memory
from .memory_policy import should_update_memory
from .models import (
    ChangedFile,
    LlmTarget,
    MemorySummary,
    MemoryUpdatePolicy,
    PacketProfile,
    ReviewLlmTargets,
    ReviewPacket,
    ReviewResult,
    ScholarResult,
    ScoutResult,
)
from .policy import ReviewPolicy, resolve_review_policy
from .progress import build_progress_reporter
from .providers.base import ReviewerProvider
from .providers.factory import create_provider_for_target
from .review import run_review_pipeline
from .settings import BloomSettings, load_settings


@dataclass(slots=True)
class ReviewRun:
    repo_root: Path
    branch: str
    mode: str
    base_ref: str
    head_ref: str
    merge_base: str
    changed_files: list[ChangedFile]
    memory_runs_before: int
    analysis_run: AnalysisRun
    packet: ReviewPacket
    result: ReviewResult
    scout_result: ScoutResult
    scholar_result: ScholarResult
    llms: ReviewLlmTargets
    policy: ReviewPolicy
    memory_update_policy: MemoryUpdatePolicy = "full"
    stage_timings: dict[str, float] = field(default_factory=dict)

    @property
    def scout_target(self) -> LlmTarget:
        return self.llms.scout

    @property
    def scholar_target(self) -> LlmTarget:
        return self.llms.scholar

    @property
    def scribe_target(self) -> LlmTarget:
        return self.llms.scribe


def run_review_job(
    *,
    repo: str | Path = ".",
    base: str | None = None,
    head: str | None = None,
    mode: str = "all",
    llms: ReviewLlmTargets | None = None,
    include_lockfiles: bool | None = None,
    packet_profile: PacketProfile | None = None,
    settings: BloomSettings | None = None,
    policy: ReviewPolicy | None = None,
    quiet: bool = False,
) -> ReviewRun:
    """Run a full Bloom review job.

    Precedence is:

    1. explicit function arguments
    2. values from the provided settings object
    3. values from the globally loaded default settings
    """
    resolved_settings = settings or load_settings()
    resolved_llms = llms or resolved_settings.review_llm_targets()
    resolved_include_lockfiles = (
        include_lockfiles
        if include_lockfiles is not None
        else resolved_settings.include_lockfiles
    )
    resolved_packet_profile = (
        packet_profile
        if packet_profile is not None
        else resolved_settings.packet_profile
    )

    repo_root = discover_repo_root(Path(repo))
    branch = current_branch(repo_root)
    head_ref = head or "HEAD"

    if base is not None:
        base_ref = base
    elif mode == "ref":
        raise SystemExit("A base branch is required for ref review mode.")
    else:
        try:
            base_ref = detect_base_ref(repo_root)
        except GitError:
            if mode in ("staged", "unstaged"):
                base_ref = "(not used)"
            else:
                raise

    if mode in ("branch", "ref", "all"):
        if base_ref == "(not used)":
            raise SystemExit("A base branch is required for branch/ref/all review modes.")
        merge_base = get_merge_base(repo_root, base_ref, head_ref=head_ref)
    else:
        merge_base = "(not used)"

    changed_files = collect_changes(
        repo_root,
        mode=mode,
        base_ref=base_ref if base_ref != "(not used)" else "main",
        head_ref=head_ref,
        include_lockfiles=resolved_include_lockfiles,
    )

    if not changed_files:
        raise SystemExit(
            f"No changed files found for mode '{mode}' after filtering."
        )

    memory_state = load_memory(repo_root)
    memory_summary = MemorySummary.model_validate(summarize_memory(memory_state))
    memory_runs_before = memory_summary.runs
    resolved_policy = policy or resolve_review_policy(repo_root, resolved_settings)
    analysis_config = build_analysis_config(
        repo_root,
        policy=resolved_policy,
    )

    analysis_run = build_analysis_run(
        repo_root=repo_root,
        base_ref=base_ref,
        merge_base=merge_base,
        changed_files=changed_files,
        head_ref=head_ref,
        review_mode=mode,
        packet_profile=resolved_packet_profile,
        architectural_memory=memory_summary,
        analysis_config=analysis_config,
        policy=resolved_policy,
    )
    packet = analysis_run.packet

    provider_cache: dict[LlmTarget, ReviewerProvider] = {}

    def provider_for(target: LlmTarget) -> ReviewerProvider:
        cached = provider_cache.get(target)
        if cached is None:
            cached = create_provider_for_target(
                target,
                settings=resolved_settings,
            )
            provider_cache[target] = cached
        return cached

    with build_progress_reporter(quiet=quiet) as reporter:
        result, scout_result, scholar_result, stage_timings = run_review_pipeline(
            scout_provider=provider_for(resolved_llms.scout),
            scholar_provider=provider_for(resolved_llms.scholar),
            scribe_provider=provider_for(resolved_llms.scribe),
            packet=packet,
            progress=reporter.emit,
        )

    memory_update_policy = should_update_memory(mode, changed_files)
    update_memory(repo_root, memory_state, packet, result)

    return ReviewRun(
        repo_root=repo_root,
        branch=branch,
        mode=mode,
        base_ref=base_ref,
        head_ref=head_ref,
        merge_base=merge_base,
        changed_files=changed_files,
        memory_runs_before=memory_runs_before,
        analysis_run=analysis_run,
        packet=packet,
        result=result,
        scout_result=scout_result,
        scholar_result=scholar_result,
        llms=resolved_llms,
        policy=resolved_policy,
        memory_update_policy=memory_update_policy,
        stage_timings=stage_timings,
    )
