from __future__ import annotations

import argparse

from .app import run_review_job
from .models import LlmTarget, ReviewLlmTargets
from .outputs import print_summary, write_outputs
from .providers.errors import ProviderError
from .settings import load_settings


def _parse_llm(value: str) -> LlmTarget:
    try:
        return LlmTarget.parse(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from e


def main(argv: list[str] | None = None) -> None:
    settings = load_settings()

    parser = argparse.ArgumentParser(description="First-pass PR reviewer")
    parser.add_argument(
        "--repo",
        default=".",
        help="Repository root or any path inside the repository",
    )
    parser.add_argument(
        "--base",
        default=None,
        help="Base branch or ref. If omitted, detect automatically when needed.",
    )
    parser.add_argument(
        "--mode",
        choices=["branch", "staged", "unstaged", "all"],
        default="all",
        help="Which change set to review",
    )
    parser.add_argument(
        "--llm",
        default=settings.default_llm,
        metavar="PROVIDER:MODEL",
        type=_parse_llm,
        help=(
            "LLM to use for all stages unless overridden by --scout-llm, "
            "--scholar-llm, or --scribe-llm. "
            "Format: provider:model "
            "(e.g. gemini:gemini-2.5-flash or ollama:qwen3-code:30b "
            "or openai_compatible:devstral-small-2:24b). "
            f"Default: {settings.default_llm}"
        ),
    )
    parser.add_argument(
        "--scout-llm",
        default=settings.scout_llm,
        metavar="PROVIDER:MODEL",
        type=_parse_llm,
        help="LLM for the scout (triage) stage. Defaults to --llm.",
    )
    parser.add_argument(
        "--scholar-llm",
        default=settings.scholar_llm,
        metavar="PROVIDER:MODEL",
        type=_parse_llm,
        help="LLM for the scholar (deep analysis) stage. Defaults to --llm.",
    )
    parser.add_argument(
        "--scribe-llm",
        default=settings.scribe_llm,
        metavar="PROVIDER:MODEL",
        type=_parse_llm,
        help="LLM for the scribe (report writing) stage. Defaults to --llm.",
    )
    parser.add_argument(
        "--json-out",
        default=settings.json_out,
        help="Path to write structured review output",
    )
    parser.add_argument(
        "--md-out",
        default=settings.md_out,
        help="Path to write markdown review output",
    )
    parser.add_argument(
        "--packet-out",
        default=settings.packet_out,
        help="Path to write the analysis packet",
    )
    parser.add_argument(
        "--debug-llm-out",
        default=settings.debug_llm_out,
        help="Path to write scout/scholar intermediate outputs",
    )
    parser.add_argument(
        "--packet-profile",
        choices=["lean", "standard", "deep"],
        default=settings.packet_profile,
        help=(
            "Packet serialization density for review prompts. "
            f"Default: {settings.packet_profile}"
        ),
    )
    parser.add_argument(
        "--include-lockfiles",
        "--include_lockfiles",
        dest="include_lockfiles",
        action=argparse.BooleanOptionalAction,
        default=settings.include_lockfiles,
        help="Include lockfiles like Cargo.lock in review input",
    )
    parser.add_argument(
        "--repo-aware-analysis-config",
        dest="repo_aware_analysis_config",
        action=argparse.BooleanOptionalAction,
        default=settings.repo_aware_analysis_config,
        help=(
            "Enable Bloom's conservative repo-aware Lorekeeper analysis config. "
            "This excludes common noisy roots like node_modules, dist, build, "
            "target, .venv, and vendor when they exist."
        ),
    )

    args = parser.parse_args(argv)

    llms = ReviewLlmTargets.with_fallbacks(
        default=args.llm,
        scout=args.scout_llm,
        scholar=args.scholar_llm,
        scribe=args.scribe_llm,
    )

    try:
        run = run_review_job(
            repo=args.repo,
            base=args.base,
            mode=args.mode,
            llms=llms,
            include_lockfiles=args.include_lockfiles,
            repo_aware_analysis_config=args.repo_aware_analysis_config,
            packet_profile=args.packet_profile,
            settings=settings,
        )
    except ProviderError as exc:
        raise SystemExit(f"Provider error: {exc}") from exc

    write_outputs(
        run,
        json_out=args.json_out,
        md_out=args.md_out,
        packet_out=args.packet_out,
        debug_llm_out=args.debug_llm_out,
    )

    print_summary(
        run,
        json_out=args.json_out,
        md_out=args.md_out,
        packet_out=args.packet_out,
        debug_llm_out=args.debug_llm_out,
    )


if __name__ == "__main__":
    main()
