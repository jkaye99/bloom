from __future__ import annotations

import argparse

from .app import run_review_job
from .models import LlmTarget, ReviewLlmTargets
from .outputs import print_summary, write_outputs
from .providers.errors import ProviderError

_DEFAULT_LLM = "gemini:gemini-3.1-flash-lite-preview"


def _parse_llm(value: str) -> LlmTarget:
    try:
        return LlmTarget.parse(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from e


def main(argv: list[str] | None = None) -> None:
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
        default=_DEFAULT_LLM,
        metavar="PROVIDER:MODEL",
        type=_parse_llm,
        help=(
            "LLM to use for all stages unless overridden by --scout-llm, "
            "--scholar-llm, or --scribe-llm. "
            "Format: provider:model "
            "(e.g. gemini:gemini-2.5-flash or ollama:qwen3-code:30b "
            "or openai_compatible:devstral-small-2:24b). "
            f"Default: {_DEFAULT_LLM}"
        ),
    )
    parser.add_argument(
        "--scout-llm",
        default=None,
        metavar="PROVIDER:MODEL",
        type=_parse_llm,
        help="LLM for the scout (triage) stage. Defaults to --llm.",
    )
    parser.add_argument(
        "--scholar-llm",
        default=None,
        metavar="PROVIDER:MODEL",
        type=_parse_llm,
        help="LLM for the scholar (deep analysis) stage. Defaults to --llm.",
    )
    parser.add_argument(
        "--scribe-llm",
        default=None,
        metavar="PROVIDER:MODEL",
        type=_parse_llm,
        help="LLM for the scribe (report writing) stage. Defaults to --llm.",
    )
    parser.add_argument(
        "--json-out",
        default="review.json",
        help="Path to write structured review output",
    )
    parser.add_argument(
        "--md-out",
        default="review.md",
        help="Path to write markdown review output",
    )
    parser.add_argument(
        "--packet-out",
        default="review_packet.json",
        help="Path to write the analysis packet",
    )
    parser.add_argument(
        "--include_lockfiles",
        action="store_true",
        help="Include lockfiles like Cargo.lock in review input",
    )
    parser.add_argument(
        "--debug-llm-out",
        default="review_llm_debug.json",
        help="Path to write scout/scholar intermediate outputs",
    )
    parser.add_argument(
        "--no-repo-aware-analysis-config",
        dest="repo_aware_analysis_config",
        action="store_false",
        help=(
            "Disable Bloom's conservative repo-aware Lorekeeper analysis config. "
            "By default Bloom excludes common noisy roots like node_modules, dist, "
            "build, target, .venv, and vendor when they exist."
        ),
    )
    parser.set_defaults(repo_aware_analysis_config=True)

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
