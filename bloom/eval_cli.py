from __future__ import annotations

import argparse
from pathlib import Path

from .evals import (
    available_review_quality_cases,
    evaluate_review_quality,
    load_review_artifacts,
)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Evaluate Bloom review quality artifacts")
    parser.add_argument(
        "--case",
        choices=available_review_quality_cases(),
        required=True,
        help="Named review-quality benchmark case to evaluate.",
    )
    parser.add_argument(
        "--packet",
        required=True,
        help="Path to review_packet.json",
    )
    parser.add_argument(
        "--review",
        required=True,
        help="Path to review.json",
    )
    parser.add_argument(
        "--debug",
        required=True,
        help="Path to review_llm_debug.json",
    )
    parser.add_argument(
        "--json-out",
        default=None,
        help="Optional path to write the evaluation result as JSON.",
    )

    args = parser.parse_args(argv)

    packet, review, debug = load_review_artifacts(
        packet_path=args.packet,
        review_path=args.review,
        debug_path=args.debug,
    )
    evaluation = evaluate_review_quality(
        case_name=args.case,
        packet=packet,
        review=review,
        debug=debug,
    )

    print(f"Case: {evaluation.case_name}")
    print(f"Passed: {evaluation.passed}")
    print(evaluation.summary)
    print()
    for check in evaluation.checks:
        status = "PASS" if check.passed else "FAIL"
        print(f"[{status}] {check.name}: {check.detail}")

    if args.json_out:
        Path(args.json_out).write_text(
            evaluation.model_dump_json(indent=2),
            encoding="utf-8",
        )

    if not evaluation.passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
