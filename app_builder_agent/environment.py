"""Process environment: console encoding and `.env` loading."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def configure_console() -> None:
    """Make stdout/stderr UTF-8 tolerant and line buffered.

    Tool output routinely contains box-drawing characters and check marks. On a
    cp1252 Windows console, printing them raises UnicodeEncodeError and kills
    the run partway through validation.

    Line buffering matters because a run takes minutes: when stdout is a pipe
    Python block-buffers it, so progress otherwise arrives in silent 8 KB bursts.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(
                encoding="utf-8",
                errors="replace",
                line_buffering=True,
            )
        except (AttributeError, ValueError):
            pass


def load_dotenv(path: Path) -> None:
    """Load KEY=VALUE pairs from a .env file.

    Uses setdefault, so a real exported environment variable always wins over
    the file.
    """
    if not path.is_file():
        return

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()

        key, separator, value = line.partition("=")
        if not separator:
            continue

        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]

        if key:
            os.environ.setdefault(key, value)
