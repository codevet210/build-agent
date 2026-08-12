"""Typed data passed between stages.

The first five models are the LLM output schemas. Declaring them as
`output_type` on an Agent constrains the model at the tool-call layer, so a
malformed response is a validation error the SDK retries rather than corrupt
text this code has to parse.

The rest are internal records, typed for the same reason the generated app is:
so a wrong field name fails immediately instead of silently reading `None`.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TIMEOUT_EXIT_CODE = 124


class Task(BaseModel):
    """One unit of implementation work in the plan."""

    id: str = Field(description="Stable short task id, e.g. T01")
    title: str
    description: str
    depends_on: list[str] = Field(default_factory=list)
    files: list[str] = Field(default_factory=list)


class Plan(BaseModel):
    """The planner's decomposition of the specification."""

    summary: str
    tasks: list[Task]


class FileChange(BaseModel):
    """A whole-file write.

    Whole files rather than diffs: patch formats are a recurring source of
    model error (fuzzy context, mis-numbered hunks) and cost correctness to
    save output tokens.
    """

    path: str = Field(description="Project-relative path")
    action: Literal["create", "replace"]
    content: str


class TaskImplementation(BaseModel):
    """The implementer's output for exactly one task."""

    task_id: str
    reasoning_summary: str
    changes: list[FileChange]


class RepairPlan(BaseModel):
    """The reviewer's diagnosis and proposed fix for a validation failure."""

    diagnosis: str
    changes: list[FileChange]


class SpecFinding(BaseModel):
    """One requirement from the spec, judged against the finished project."""

    requirement: str = Field(
        description="The requirement, quoted or closely paraphrased from the spec"
    )
    status: Literal["met", "partial", "missing"]
    evidence: str = Field(
        description="Files and symbols that justify the status"
    )
    fix: str = Field(
        default="",
        description="What to change. Empty when status is 'met'.",
    )


class SpecReview(BaseModel):
    """The critic's judgement of the finished project against the spec.

    Passing gates only proves the code compiles and its own tests agree with
    it. It cannot show that the spec was actually satisfied -- a feature nobody
    wrote has no failing test.
    """

    summary: str
    findings: list[SpecFinding]

    @property
    def gaps(self) -> list[SpecFinding]:
        return [f for f in self.findings if f.status != "met"]


class CommandResult(BaseModel):
    """The outcome of one shell command."""

    command: str
    exit_code: int
    output: str

    @property
    def ok(self) -> bool:
        return self.exit_code == 0

    @property
    def timed_out(self) -> bool:
        """A timeout says nothing about the code, so it is never a repair input."""
        return self.exit_code == TIMEOUT_EXIT_CODE


class RepairAttempt(BaseModel):
    """One entry in the repair history shown back to the reviewer."""

    diagnosis: str
    files: list[str]
    commands: list[str]
    errors_seen: list[str]
