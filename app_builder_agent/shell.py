"""Running the boilerplate's own commands, and capturing what they say.

Only commands declared in the template's metadata are ever executed, so a
template must be trusted input. Shell mode is required because package scripts
routinely need shell syntax.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .models import CommandResult

DEFAULT_COMMAND_TIMEOUT = 900

PRINTED_OUTPUT_CHARS = 8_000
RETAINED_OUTPUT_CHARS = 20_000


def run_command(
    project: Path,
    command: str,
    timeout: int = DEFAULT_COMMAND_TIMEOUT,
) -> CommandResult:
    """Run one command in the project directory and capture its output."""
    print(f"\n$ {command}")
    try:
        proc = subprocess.run(
            command,
            cwd=project,
            shell=True,
            stdout=subprocess.PIPE,
            # Merge stderr into stdout so the streams keep the order the process
            # actually wrote them in. Concatenating them separately puts all of
            # stderr last, and tail-truncation then discards the test runner's
            # summary -- the single most useful part of the output.
            stderr=subprocess.STDOUT,
            text=True,
            # Without an explicit codec Python decodes with the Windows locale
            # encoding (cp1252). Vitest prints UTF-8 box-drawing characters
            # containing bytes cp1252 does not define, which raises inside
            # subprocess's reader threads. Those exceptions do not propagate:
            # run() simply returns exit code 1 and EMPTY output, leaving the
            # reviewer blind on the most important gate.
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        return CommandResult(
            command=command,
            exit_code=124,
            output=f"Timed out after {timeout}s\n{exc}",
        )

    output = proc.stdout or ""
    print(output[-PRINTED_OUTPUT_CHARS:])
    return CommandResult(
        command=command,
        exit_code=proc.returncode,
        output=output[-RETAINED_OUTPUT_CHARS:],
    )


def run_setup(project: Path, commands: list[str], timeout: int) -> None:
    """Prepare the copied boilerplate. Failure here aborts before generation."""
    for command in commands:
        result = run_command(project, command, timeout=timeout)
        if not result.ok:
            raise SystemExit(
                f"Setup command failed: {command}\n"
                f"exit code {result.exit_code}\n"
                "The boilerplate could not be prepared, so generation was not "
                "started."
            )


def validate(
    project: Path,
    commands: list[str],
    timeout: int = DEFAULT_COMMAND_TIMEOUT,
) -> tuple[bool, list[CommandResult]]:
    """Run every gate in order, stopping at the first failure.

    Always runs from the first command. Resuming mid-sequence after a repair
    would let a fix for a later gate reintroduce a failure in an earlier one
    and still report success.
    """
    if not commands:
        print(
            "\nNo validation_commands in agent-template.json; "
            "skipping local validation."
        )
        return True, []

    results: list[CommandResult] = []
    for command in commands:
        result = run_command(project, command, timeout=timeout)
        results.append(result)
        if not result.ok:
            return False, results
    return True, results
