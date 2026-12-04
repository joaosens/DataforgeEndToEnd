"""CLI entry point for the DataForge End-to-End Data Pipeline."""

from __future__ import annotations

import argparse
import json
import sys

from src.pipeline import DEFAULT_STAGES, run_pipeline


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="dataforge",
        description="Run the DataForge Medallion E2E Data Infrastructure pipeline.",
    )
    parser.add_argument(
        "--stage",
        choices=["all", "ingest", "validate-raw", "transform", "validate-silver", "load", "analytics", "profile"],
        default="all",
        help="Pipeline stage to run (default: all).",
    )
    parser.add_argument(
        "--backend",
        choices=["auto", "postgres", "sqlite"],
        default=None,
        help="Database backend override (default: reads DB_BACKEND or 'auto').",
    )
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    stages = DEFAULT_STAGES if args.stage == "all" else [args.stage]
    summary = run_pipeline(stages=stages, backend=args.backend)
    print("\n=== DataForge E2E Execution Summary ===")
    print(json.dumps(summary, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
