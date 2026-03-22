from __future__ import annotations

import argparse

from .app import run_review_job
from .outputs import print_summary, write_outputs
from .providers.errors import ProviderError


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
        "--provider",
        default="gemini",
        help="LLM provider name (gemini, ollama, openai_compatible)",
    )
    parser.add_argument(
        "--model",
        default="gemini-3.1-flash-lite-preview",
        help="Model name",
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
        "--include-lockfiles",
        action="store_true",
        help="Include lockfiles like Cargo.lock in review input",
    )
    parser.add_argument(
        "--debug-llm-out",
        default="review_llm_debug.json",
        help="Path to write scout/scholar intermediate outputs",
    )

    args = parser.parse_args(argv)

    try:
        run = run_review_job(
            repo=args.repo,
            base=args.base,
            mode=args.mode,
            provider=args.provider,
            model=args.model,
            include_lockfiles=args.include_lockfiles,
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
