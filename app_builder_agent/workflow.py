"""The orchestrator.

Control flow lives here rather than in a model. Task order comes from a
topological sort this code can assert on, retries are bounded by counters, and
every file write and shell command is an explicit step. The models are asked
only to produce structured data; deciding what happens next is not their job.

Two feedback loops run:

1. After each task, `incremental_check` (a fast typecheck) feeds failures
   straight back to the reviewer while the offending task is still the newest
   thing in the project.
2. After all tasks, the real gates run, and any failure goes to the reviewer
   with the history of what has already been tried.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .filesystem import (
    apply_changes,
    copy_template,
    project_snapshot,
    snapshot_files,
)
from .guards import guard_project_integrity, snapshot_config_files
from .metadata import TemplateMeta, load_meta
from .models import CommandResult, Plan, RepairAttempt, SpecReview, Task
from .prompts import (
    build_critic_prompt,
    build_implementer_prompt,
    build_planner_prompt,
    build_reviewer_prompt,
    format_plan,
    format_spec_gaps,
)
from .shell import DEFAULT_COMMAND_TIMEOUT, run_command, run_setup, validate
from .stages import run_critic, run_implementer, run_planner, run_reviewer

PLAN_FILENAME = ".agent-plan.json"
REPORT_FILENAME = ".agent-report.json"


@dataclass(frozen=True)
class BuildSettings:
    """Knobs the CLI exposes."""

    max_repairs: int = 5
    max_task_repairs: int = 2
    command_timeout: int = DEFAULT_COMMAND_TIMEOUT
    spec_review_rounds: int = 1
    """Times to audit the finished project against the spec and close gaps.

    Zero skips the audit entirely, for a faster or cheaper run.
    """


@dataclass
class BuildContext:
    """Everything the stages need, assembled once per run."""

    spec: str
    project: Path
    meta: TemplateMeta
    config_snapshots: dict[str, str]
    reference_files: dict[str, str]
    settings: BuildSettings


def topological_tasks(tasks: list[Task]) -> list[Task]:
    """Order tasks so every dependency is implemented before its dependents.

    Raises rather than guessing: a plan referencing an unknown task, or a cycle,
    means the planner misunderstood and code generation should not start.
    """
    by_id = {task.id: task for task in tasks}
    ordered: list[Task] = []
    done: set[str] = set()

    while len(ordered) < len(tasks):
        progressed = False
        for task in tasks:
            if task.id in done:
                continue
            missing = [dep for dep in task.depends_on if dep not in by_id]
            if missing:
                raise RuntimeError(
                    f"Task {task.id} depends on unknown tasks: {missing}"
                )
            if all(dep in done for dep in task.depends_on):
                ordered.append(task)
                done.add(task.id)
                progressed = True
        if not progressed:
            unresolved = [task.id for task in tasks if task.id not in done]
            raise RuntimeError(f"Cyclic task dependencies: {unresolved}")

    return ordered


def make_plan(context: BuildContext) -> Plan:
    prompt = build_planner_prompt(
        context.spec,
        project_snapshot(context.project),
        context.meta.generation_hints,
    )
    return run_planner(prompt)


def implement_task(context: BuildContext, task: Task, completed: list[Task]) -> None:
    """Generate one task's files.

    The snapshot is re-read each time so a task sees what earlier tasks wrote.
    """
    prompt = build_implementer_prompt(
        context.spec,
        task,
        completed,
        project_snapshot(context.project),
        context.meta.generation_hints,
        context.reference_files,
    )
    implementation = run_implementer(prompt)

    if implementation.task_id != task.id:
        raise RuntimeError(
            f"Implementer returned task_id={implementation.task_id}, "
            f"expected {task.id}"
        )

    apply_changes(context.project, implementation.changes)
    guard_project_integrity(context.project, context.config_snapshots)


def repair_once(
    context: BuildContext,
    results: list[CommandResult],
    history: list[RepairAttempt],
) -> bool:
    """Ask the reviewer for one fix. Returns whether anything changed."""
    failures = [result for result in results if not result.ok]
    if not failures:
        return False

    # A timeout says nothing about the generated code, so there is nothing to
    # diagnose. Editing files here would be guesswork.
    if all(failure.timed_out for failure in failures):
        commands = "\n".join(f"  - {failure.command}" for failure in failures)
        print(
            f"\nValidation timed out rather than failing on the code:\n{commands}\n"
            "Skipping reviewer repair. Re-run with a larger --command-timeout, "
            "or run the command manually in the output directory."
        )
        return False

    prompt = build_reviewer_prompt(
        context.spec,
        failures,
        history,
        project_snapshot(context.project),
        context.meta.generation_hints,
        context.reference_files,
    )
    repair = run_reviewer(prompt)

    if not repair.changes:
        print(f"Reviewer could not propose a repair: {repair.diagnosis}")
        return False

    print(f"\nReviewer diagnosis: {repair.diagnosis}")
    apply_changes(context.project, repair.changes)
    guard_project_integrity(context.project, context.config_snapshots)

    history.append(
        RepairAttempt(
            diagnosis=repair.diagnosis,
            files=[change.path for change in repair.changes],
            commands=[failure.command for failure in failures],
            errors_seen=[failure.output[-1500:] for failure in failures],
        )
    )
    return True


def check_task(context: BuildContext, task: Task) -> None:
    """Run the fast check after a task and repair what it reports.

    A task that cannot be fixed here is not fatal: a later task often supplies
    the missing piece, and the full gates still run at the end.
    """
    command = context.meta.incremental_check
    if not command:
        return

    settings = context.settings
    history: list[RepairAttempt] = []

    for attempt in range(1, settings.max_task_repairs + 1):
        result = run_command(context.project, command, timeout=settings.command_timeout)
        if result.ok:
            return
        if result.timed_out:
            print("  check timed out; deferring to final validation")
            return

        print(
            f"  {task.id} check failed, "
            f"repair attempt {attempt}/{settings.max_task_repairs}"
        )
        if not repair_once(context, [result], history):
            break

    print(f"  {task.id} still failing; deferring to final validation")


def review_spec(context: BuildContext) -> SpecReview:
    """Audit the finished project against the specification.

    Gates prove the code compiles and agrees with its own tests. They cannot
    prove the spec was satisfied: an unimplemented requirement has no failing
    test. This is the only stage that reads intent rather than exit codes.
    """
    prompt = build_critic_prompt(
        context.spec,
        project_snapshot(context.project),
        context.meta.generation_hints,
    )
    return run_critic(prompt)


def _run_gates(context: BuildContext) -> tuple[bool, list[CommandResult]]:
    return validate(
        context.project,
        context.meta.validation_commands,
        timeout=context.settings.command_timeout,
    )


def _repair_until_valid(
    context: BuildContext,
    ok: bool,
    results: list[CommandResult],
    history: list[RepairAttempt],
    repairs: int,
) -> tuple[bool, list[CommandResult], int]:
    """Repair failing gates until they pass or the budget runs out."""
    while not ok and repairs < context.settings.max_repairs:
        repairs += 1
        print(f"\nRepair attempt {repairs}/{context.settings.max_repairs}")
        if not repair_once(context, results, history):
            break
        # Re-run every gate from the start. A repair that gets the test suite
        # passing can reintroduce a type error in an earlier gate, and resuming
        # mid-sequence would report success on a project that does not compile.
        ok, results = _run_gates(context)
    return ok, results, repairs


def _close_spec_gaps(
    context: BuildContext,
    ok: bool,
    results: list[CommandResult],
    history: list[RepairAttempt],
    repairs: int,
) -> tuple[bool, list[CommandResult], int, list[SpecReview]]:
    """Audit against the spec, implement what is missing, re-validate."""
    reviews: list[SpecReview] = []
    rounds = context.settings.spec_review_rounds

    for round_number in range(1, rounds + 1):
        if not ok:
            break

        print(f"\nAuditing against the specification ({round_number}/{rounds})...")
        review = review_spec(context)
        reviews.append(review)
        print(f"  {review.summary}")

        if not review.gaps:
            print("  no unmet requirements found")
            break

        for finding in review.gaps:
            print(f"  [{finding.status}] {finding.requirement}")

        gap_report = CommandResult(
            command="specification audit",
            exit_code=1,
            output=format_spec_gaps(review),
        )
        if not repair_once(context, [gap_report], history):
            break

        ok, results = _run_gates(context)
        ok, results, repairs = _repair_until_valid(
            context, ok, results, history, repairs
        )

    return ok, results, repairs, reviews


def _write_report(
    project: Path,
    ok: bool,
    repairs: int,
    results: list[CommandResult],
    plan: Plan,
    reviews: list[SpecReview],
) -> None:
    report = {
        "success": ok,
        "repairs_attempted": repairs,
        "validation": [result.model_dump() for result in results],
        "spec_review": [review.model_dump() for review in reviews],
        "plan": plan.model_dump(),
    }
    (project / REPORT_FILENAME).write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )


def build_project(
    spec: str,
    template: Path,
    output: Path,
    settings: BuildSettings | None = None,
) -> int:
    """Run the whole workflow. Returns a process exit code."""
    settings = settings or BuildSettings()

    print(f"Copying boilerplate: {template} -> {output}")
    copy_template(template, output)

    meta = load_meta(output)
    context = BuildContext(
        spec=spec,
        project=output,
        meta=meta,
        config_snapshots=snapshot_config_files(output),
        reference_files=snapshot_files(output, meta.reference_files),
        settings=settings,
    )

    if meta.setup_commands:
        print("\nPreparing boilerplate...")
        run_setup(output, meta.setup_commands, settings.command_timeout)

    print("\nPlanning implementation...")
    plan = make_plan(context)
    ordered = topological_tasks(plan.tasks)
    print(format_plan(plan, ordered))

    (output / PLAN_FILENAME).write_text(
        plan.model_dump_json(indent=2), encoding="utf-8"
    )

    completed: list[Task] = []
    for index, task in enumerate(ordered, start=1):
        print(f"\n[{index}/{len(ordered)}] {task.id} - {task.title}")
        implement_task(context, task, completed)
        completed.append(task)
        check_task(context, task)

    print("\nChecking project config integrity...")
    guard_project_integrity(output, context.config_snapshots)

    print("\nValidating generated project...")
    ok, results = _run_gates(context)

    history: list[RepairAttempt] = []
    ok, results, repairs = _repair_until_valid(context, ok, results, history, 0)

    ok, results, repairs, reviews = _close_spec_gaps(
        context, ok, results, history, repairs
    )

    _write_report(output, ok, repairs, results, plan, reviews)

    if ok:
        print(f"\nSUCCESS: runnable project generated at:\n{output.resolve()}")
        return 0

    print(
        f"\nFAILED VALIDATION after {repairs} repair attempt(s).\n"
        f"Project retained for inspection at:\n{output.resolve()}"
    )
    return 1
