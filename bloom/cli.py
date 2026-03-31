from __future__ import annotations

import argparse
import sys

from .app import run_review_job
from .commands.classify import run_classify
from .commands.explain_policy import run_explain_policy
from .commands.init import run_init_command
from .models import LlmTarget, ReviewLlmTargets
from .outputs import print_summary, write_outputs
from .providers.errors import ProviderError
from .settings import load_settings


_POLICY_COMMANDS = {"init", "classify", "explain-policy"}


def _parse_llm(value: str) -> LlmTarget:
    try:
        return LlmTarget.parse(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from e


def _run_policy_command(argv: list[str], *, settings) -> None:
    command = argv[0]

    if command == "init":
        run_init_command(argv[1:], settings=settings)
        return

    if command == "classify":
        parser = argparse.ArgumentParser(prog="bloom classify", description="Show how Bloom classifies a single file")
        parser.add_argument("path", help="Repo-relative path to classify")
        parser.add_argument(
            "--repo",
            default=".",
            help="Repository root or any path inside the repository",
        )
        args = parser.parse_args(argv[1:])
        run_classify(repo=args.repo, path=args.path, settings=settings)
        return

    if command == "explain-policy":
        parser = argparse.ArgumentParser(prog="bloom explain-policy", description="Show the resolved policy layers for this repository")
        parser.add_argument(
            "--repo",
            default=".",
            help="Repository root or any path inside the repository",
        )
        args = parser.parse_args(argv[1:])
        run_explain_policy(repo=args.repo, settings=settings)
        return

    raise SystemExit(f"Unknown Bloom command: {command}")


def _run_review_cli(argv: list[str] | None = None) -> None:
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
        help=(
            "Base branch or ref. Required for --mode ref. "
            "If omitted, detect automatically when needed."
        ),
    )
    parser.add_argument(
        "--head",
        default="HEAD",
        help="Head branch or ref to review against --base. Default: HEAD",
    )
    parser.add_argument(
        "--mode",
        choices=["branch", "ref", "staged", "unstaged", "all"],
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
        "--trace-out",
        default=settings.trace_out,
        help="Optional path to write a trace-ready explainability artifact",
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
        "--quiet",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Suppress live progress output.",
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
            head=args.head,
            mode=args.mode,
            llms=llms,
            include_lockfiles=args.include_lockfiles,
            packet_profile=args.packet_profile,
            settings=settings,
            quiet=args.quiet,
        )
    except ProviderError as exc:
        raise SystemExit(f"Provider error: {exc}") from exc

    write_outputs(
        run,
        json_out=args.json_out,
        md_out=args.md_out,
        packet_out=args.packet_out,
        debug_llm_out=args.debug_llm_out,
        trace_out=args.trace_out,
    )

    print_summary(
        run,
        json_out=args.json_out,
        md_out=args.md_out,
        packet_out=args.packet_out,
        debug_llm_out=args.debug_llm_out,
        trace_out=args.trace_out,
    )


def main(argv: list[str] | None = None) -> None:
    settings = load_settings()
    raw_argv = list(sys.argv[1:] if argv is None else argv)

    if raw_argv and raw_argv[0] in _POLICY_COMMANDS:
        _run_policy_command(raw_argv, settings=settings)
        return

    _run_review_cli(raw_argv)


if __name__ == "__main__":
    main()
