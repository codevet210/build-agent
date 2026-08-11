#!/usr/bin/env python3
"""
Boilerplate Agent CLI

Copies an existing boilerplate, plans a natural-language app specification,
generates code file-by-file in dependency order, validates the result, and
optionally asks a reviewer LLM to propose repairs.

Requirements:
    pip install openai-agents pydantic

Environment:
    set OPENAI_API_KEY=...

Example:
    python boilerplate_builder.py ^
      --spec app-spec.txt ^
      --template templates/react-app ^
      --output generated/my-app
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Literal

from agents import Agent, Runner
from pydantic import BaseModel, Field


# ----------------------------
# Structured LLM output models
# ----------------------------

class Task(BaseModel):
    id: str = Field(description="Stable short task id, e.g. T01")
    title: str
    description: str
    depends_on: list[str] = Field(default_factory=list)
    files: list[str] = Field(default_factory=list)


class Plan(BaseModel):
    summary: str
    tasks: list[Task]


class FileChange(BaseModel):
    path: str = Field(description="Project-relative path")
    action: Literal["create", "replace"]
    content: str


class TaskImplementation(BaseModel):
    task_id: str
    reasoning_summary: str
    changes: list[FileChange]


class RepairPlan(BaseModel):
    diagnosis: str
    changes: list[FileChange]


# ----------------------------
# Safety / filesystem helpers
# ----------------------------

IGNORED_DIRS = {
    ".git", "node_modules", ".next", "dist", "build",
    ".venv", "venv", "__pycache__", ".pytest_cache",
}

MAX_TEXT_FILE_BYTES = 200_000
MAX_CONTEXT_CHARS = 120_000


def resolve_inside(root: Path, relative: str) -> Path:
    """Resolve a relative path and reject path traversal outside root."""
    root = root.resolve()
    candidate = (root / relative).resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError(f"Unsafe path outside project: {relative}")
    return candidate


def copy_template(template: Path, output: Path) -> None:
    if not template.is_dir():
        raise SystemExit(f"Template directory does not exist: {template}")
    if output.exists():
        raise SystemExit(
            f"Output already exists: {output}\n"
            "Use a new directory or delete the existing one explicitly."
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(template, output)


def is_probably_text(path: Path) -> bool:
    try:
        if path.stat().st_size > MAX_TEXT_FILE_BYTES:
            return False
        data = path.read_bytes()
        return b"\x00" not in data
    except OSError:
        return False


def project_snapshot(root: Path) -> str:
    """Return a bounded text snapshot of the boilerplate/project."""
    chunks: list[str] = []
    used = 0

    files = sorted(
        p for p in root.rglob("*")
        if p.is_file()
        and not any(part in IGNORED_DIRS for part in p.parts)
    )

    for path in files:
        rel = path.relative_to(root).as_posix()
        if not is_probably_text(path):
            continue

        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        chunk = f"\n===== FILE: {rel} =====\n{text}\n"
        if used + len(chunk) > MAX_CONTEXT_CHARS:
            remaining = MAX_CONTEXT_CHARS - used
            if remaining > 1000:
                chunks.append(chunk[:remaining])
            chunks.append("\n[Snapshot truncated]\n")
            break
        chunks.append(chunk)
        used += len(chunk)

    return "".join(chunks)


def read_selected_files(root: Path, files: list[str]) -> str:
    chunks: list[str] = []
    for rel in files:
        try:
            path = resolve_inside(root, rel)
            if path.is_file() and is_probably_text(path):
                text = path.read_text(encoding="utf-8", errors="replace")
                chunks.append(f"\n===== FILE: {rel} =====\n{text}\n")
        except Exception:
            pass
    return "".join(chunks)


def apply_changes(root: Path, changes: list[FileChange]) -> None:
    for change in changes:
        target = resolve_inside(root, change.path)
        target.parent.mkdir(parents=True, exist_ok=True)

        if change.action == "create" and target.exists():
            raise RuntimeError(
                f"LLM attempted to create an existing file: {change.path}. "
                "It should use action='replace' after inspecting the file."
            )

        target.write_text(change.content, encoding="utf-8")
        print(f"  wrote {change.path}")


# ----------------------------
# Project metadata / validation
# ----------------------------

DEFAULT_META = {
    "validation_commands": [],
    "important_files": [],
}


def load_meta(project: Path) -> dict:
    meta_path = project / "agent-template.json"
    if not meta_path.exists():
        return DEFAULT_META.copy()

    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SystemExit(f"Invalid agent-template.json: {exc}")

    result = DEFAULT_META.copy()
    result.update(data)
    return result


def run_command(project: Path, command: str, timeout: int = 300) -> dict:
    """
    Run only metadata-provided validation commands.
    Shell mode is used because package scripts often require shell syntax.
    Boilerplates should therefore be trusted inputs.
    """
    print(f"\n$ {command}")
    try:
        proc = subprocess.run(
            command,
            cwd=project,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
        print(output[-8000:])
        return {
            "command": command,
            "exit_code": proc.returncode,
            "output": output[-20000:],
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "command": command,
            "exit_code": 124,
            "output": f"Timed out after {timeout}s\n{exc}",
        }


def validate(project: Path, commands: list[str]) -> tuple[bool, list[dict]]:
    if not commands:
        print(
            "\nNo validation_commands found in agent-template.json; "
            "skipping local validation."
        )
        return True, []

    results = []
    for command in commands:
        result = run_command(project, command)
        results.append(result)
        if result["exit_code"] != 0:
            return False, results
    return True, results


# ----------------------------
# Agents
# ----------------------------

PLANNER_INSTRUCTIONS = """
You are the planning stage of a code-generation system.

Given:
1. a natural-language application specification, and
2. a snapshot of an existing boilerplate,

produce a concrete ordered implementation plan.

Rules:
- Preserve and extend the existing architecture.
- Decompose work into small implementation tasks.
- Explicitly list dependencies using task ids.
- Name the files each task is expected to create or modify.
- Put foundational code before code that imports it.
- Include tests when the boilerplate has a test setup.
- Do not include install/build commands as implementation tasks.
- Do not invent a new framework when the boilerplate already chose one.
"""

IMPLEMENTER_INSTRUCTIONS = """
You implement exactly one planned task inside an existing repository.

Return the complete contents of every file that must be created or replaced
for this task.

Rules:
- Respect the current boilerplate architecture and conventions.
- Read the supplied repository context carefully.
- Keep imports consistent with files already present or created by prior tasks.
- Do not output markdown fences around file contents.
- Do not modify unrelated files.
- Do not delete files.
- If replacing a file, return the entire resulting file contents.
- Prefer the dependencies already present in the boilerplate.
- Produce runnable, production-quality code rather than pseudocode.
"""

REVIEWER_INSTRUCTIONS = """
You are a code-repair reviewer.

Given:
- the application specification,
- validation command output,
- relevant project files,

diagnose the failure and return the minimum file changes needed to repair it.

Rules:
- Only change files when the validation output supports the change.
- Do not hide failures by disabling tests, lint rules, type checks, or builds.
- Do not remove required product functionality.
- Return complete file contents for each changed file.
"""


planner_agent = Agent(
    name="Implementation Planner",
    instructions=PLANNER_INSTRUCTIONS,
    output_type=Plan,
)

implementer_agent = Agent(
    name="Task Implementer",
    instructions=IMPLEMENTER_INSTRUCTIONS,
    output_type=TaskImplementation,
)

reviewer_agent = Agent(
    name="Validation Repair Reviewer",
    instructions=REVIEWER_INSTRUCTIONS,
    output_type=RepairPlan,
)


# ----------------------------
# Workflow
# ----------------------------

def topological_tasks(tasks: list[Task]) -> list[Task]:
    by_id = {t.id: t for t in tasks}
    ordered: list[Task] = []
    done: set[str] = set()

    while len(ordered) < len(tasks):
        progressed = False
        for task in tasks:
            if task.id in done:
                continue
            missing = [d for d in task.depends_on if d not in by_id]
            if missing:
                raise RuntimeError(
                    f"Task {task.id} depends on unknown tasks: {missing}"
                )
            if all(dep in done for dep in task.depends_on):
                ordered.append(task)
                done.add(task.id)
                progressed = True
        if not progressed:
            unresolved = [t.id for t in tasks if t.id not in done]
            raise RuntimeError(f"Cyclic task dependencies: {unresolved}")

    return ordered


def make_plan(spec: str, project: Path) -> Plan:
    snapshot = project_snapshot(project)
    prompt = f"""
APPLICATION SPECIFICATION
=========================
{spec}

EXISTING BOILERPLATE
====================
{snapshot}
"""
    result = Runner.run_sync(planner_agent, prompt)
    return result.final_output


def implement_task(spec: str, project: Path, task: Task, completed: list[Task]) -> None:
    # Full bounded snapshot gives the model awareness of files produced by
    # earlier tasks and the original boilerplate.
    snapshot = project_snapshot(project)
    completed_summary = "\n".join(
        f"- {t.id}: {t.title}" for t in completed
    ) or "(none)"

    prompt = f"""
APPLICATION SPECIFICATION
=========================
{spec}

CURRENT TASK
============
{task.model_dump_json(indent=2)}

COMPLETED TASKS
===============
{completed_summary}

CURRENT PROJECT
===============
{snapshot}
"""
    result = Runner.run_sync(implementer_agent, prompt)
    impl: TaskImplementation = result.final_output

    if impl.task_id != task.id:
        raise RuntimeError(
            f"Implementer returned task_id={impl.task_id}, expected {task.id}"
        )

    apply_changes(project, impl.changes)


def repair_once(
    spec: str,
    project: Path,
    validation_results: list[dict],
) -> bool:
    failures = [r for r in validation_results if r["exit_code"] != 0]
    if not failures:
        return False

    snapshot = project_snapshot(project)
    prompt = f"""
APPLICATION SPECIFICATION
=========================
{spec}

VALIDATION FAILURES
===================
{json.dumps(failures, indent=2)}

CURRENT PROJECT
===============
{snapshot}
"""
    result = Runner.run_sync(reviewer_agent, prompt)
    repair: RepairPlan = result.final_output

    if not repair.changes:
        print(f"Reviewer could not propose a repair: {repair.diagnosis}")
        return False

    print(f"\nReviewer diagnosis: {repair.diagnosis}")
    apply_changes(project, repair.changes)
    return True


def build_project(
    spec: str,
    template: Path,
    output: Path,
    max_repairs: int,
) -> int:
    print(f"Copying boilerplate: {template} -> {output}")
    copy_template(template, output)
    meta = load_meta(output)

    print("\nPlanning implementation...")
    plan = make_plan(spec, output)
    ordered = topological_tasks(plan.tasks)

    print(f"\nPlan: {plan.summary}")
    for task in ordered:
        deps = ", ".join(task.depends_on) or "none"
        print(f"  {task.id}: {task.title}  [depends on: {deps}]")

    (output / ".agent-plan.json").write_text(
        plan.model_dump_json(indent=2),
        encoding="utf-8",
    )

    completed: list[Task] = []
    for index, task in enumerate(ordered, start=1):
        print(f"\n[{index}/{len(ordered)}] {task.id} - {task.title}")
        implement_task(spec, output, task, completed)
        completed.append(task)

    commands = meta.get("validation_commands", [])
    print("\nValidating generated project...")
    ok, results = validate(output, commands)

    repairs = 0
    while not ok and repairs < max_repairs:
        repairs += 1
        print(f"\nRepair attempt {repairs}/{max_repairs}")
        changed = repair_once(spec, output, results)
        if not changed:
            break
        ok, results = validate(output, commands)

    report = {
        "success": ok,
        "repairs_attempted": repairs,
        "validation": results,
        "plan": plan.model_dump(),
    }
    (output / ".agent-report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    if ok:
        print(f"\nSUCCESS: runnable project generated at:\n{output.resolve()}")
        return 0

    print(
        f"\nFAILED VALIDATION after {repairs} repair attempt(s).\n"
        f"Project retained for inspection at:\n{output.resolve()}"
    )
    return 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate an application inside an existing boilerplate."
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
        "--max-repairs",
        type=int,
        default=2,
        help="Maximum reviewer/repair attempts after validation failure.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is not set.", file=sys.stderr)
        return 2

    if args.spec:
        spec = args.spec.read_text(encoding="utf-8")
    else:
        spec = args.prompt

    if not spec or not spec.strip():
        print("Specification is empty.", file=sys.stderr)
        return 2

    return build_project(
        spec=spec.strip(),
        template=args.template,
        output=args.output,
        max_repairs=max(0, args.max_repairs),
    )


if __name__ == "__main__":
    raise SystemExit(main())
