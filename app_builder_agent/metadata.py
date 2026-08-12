"""Per-boilerplate configuration, read from `agent-template.json`.

Keeping this in the template rather than the agent is what stops the agent from
knowing anything about cars. Swapping the template swaps the validation gates,
the reference files, and the stack-specific hints.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

METADATA_FILENAME = "agent-template.json"


class TemplateMeta(BaseModel):
    """Contents of `agent-template.json`.

    Unknown keys are ignored so a template can carry its own documentation
    fields without breaking the agent.
    """

    name: str = ""

    important_files: list[str] = Field(default_factory=list)
    """Files worth naming to the planner. Advisory only."""

    reference_files: list[str] = Field(default_factory=list)
    """Boilerplate files whose patterns must survive snapshot truncation."""

    generation_hints: list[str] = Field(default_factory=list)
    """Stack-specific facts the model otherwise gets wrong."""

    setup_commands: list[str] = Field(default_factory=list)
    """Run once after copying, before generation. Usually `npm install`.

    Installing up front is what makes `incremental_check` affordable; as a
    validation gate it would only run after every file had been written.
    """

    incremental_check: str = ""
    """Fast command run after each task, e.g. `npm run typecheck`.

    Errors are repaired while the offending task is still the newest thing in
    the project and blame is obvious.
    """

    validation_commands: list[str] = Field(default_factory=list)
    """The real gates, run in order after generation."""


def load_meta(project: Path) -> TemplateMeta:
    """Read template metadata, falling back to permissive defaults."""
    meta_path = project / METADATA_FILENAME
    if not meta_path.is_file():
        return TemplateMeta()

    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid {METADATA_FILENAME}: {exc}") from exc

    try:
        return TemplateMeta.model_validate(data)
    except ValidationError as exc:
        raise SystemExit(f"Invalid {METADATA_FILENAME}: {exc}") from exc
