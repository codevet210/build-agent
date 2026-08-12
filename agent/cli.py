"""Command-line entry point."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .environment import configure_console, load_dotenv
from .shell import DEFAULT_COMMAND_TIMEOUT
from .stages import configure_model
from .workflow import BuildSettings, build_project


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="boilerplate-builder",
        description="Generate an application inside an existing boilerplate.",
    )

    spec_group = parser.add_mutually_exclusive_group(required=True)
    spec_group.add_argument(
        "--spec",
        type=Path,
        help="Path to a natural-language specification text file.",
    )
    spec_group.add_argument(
        "--prompt",
        type=str,
        help="Natural-language specification supplied directly as a string.",
    )

    parser.add_argument(
        "--template",
        type=Path,
        required=True,
        help="Boilerplate directory to copy.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New directory for the generated application.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help=(
            "Model for every stage. Defaults to $AGENT_MODEL, then to the "
            "SDK default ($OPENAI_DEFAULT_MODEL)."
        ),
    )
    parser.add_argument(
        "--max-repairs",
        type=int,
        default=5,
        help="Maximum reviewer attempts against the final validation gates.",
    )
    parser.add_argument(
        "--max-task-repairs",
        type=int,
        default=2,
        help=(
            "Maximum reviewer attempts against the per-task incremental check "
            "before deferring to final validation."
        ),
    )
    parser.add_argument(
        "--spec-review-rounds",
        type=int,
        default=1,
        help=(
            "Times to audit the finished project against the spec and close "
            "any gaps found. 0 skips the audit for a cheaper run."
        ),
    )
    parser.add_argument(
        "--command-timeout",
        type=int,
        default=DEFAULT_COMMAND_TIMEOUT,
        help=(
            "Seconds allowed per command. Raise this when a cold 'npm install' "
            f"is slow (default: {DEFAULT_COMMAND_TIMEOUT})."
        ),
    )
    return parser.parse_args(argv)


def read_spec(args: argparse.Namespace) -> str:
    if args.spec:
        if not args.spec.is_file():
            raise SystemExit(f"Specification file not found: {args.spec}")
        return args.spec.read_text(encoding="utf-8").strip()
    return (args.prompt or "").strip()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    configure_console()
    # Look beside the package first, then in the working directory.
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    load_dotenv(Path.cwd() / ".env")

    if not os.getenv("OPENAI_API_KEY"):
        print(
            "OPENAI_API_KEY is not set. Export it, or copy .env.example to "
            ".env and fill it in.",
            file=sys.stderr,
        )
        return 2

    spec = read_spec(args)
    if not spec:
        print("Specification is empty.", file=sys.stderr)
        return 2

    # After load_dotenv, so AGENT_MODEL may come from .env.
    configure_model(args.model or os.getenv("AGENT_MODEL"))

    return build_project(
        spec=spec,
        template=args.template,
        output=args.output,
        settings=BuildSettings(
            max_repairs=max(0, args.max_repairs),
            max_task_repairs=max(0, args.max_task_repairs),
            command_timeout=max(1, args.command_timeout),
            spec_review_rounds=max(0, args.spec_review_rounds),
        ),
    )
