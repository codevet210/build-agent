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
import re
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

GUARDED_CONFIG_FILES = ("tsconfig.json", "package.json", "vite.config.ts")

# Never worth a single token: lockfiles, vendored worker code, and the agent's
# own artifacts. A 164 KB package-lock.json alone exceeds MAX_CONTEXT_CHARS and
# would push every source file out of the snapshot.
SNAPSHOT_EXCLUDED_FILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lockb",
    ".agent-plan.json",
    ".agent-report.json",
    "public/mockServiceWorker.js",
}

MAX_TEXT_FILE_BYTES = 200_000
MAX_CONTEXT_CHARS = 120_000
# Source is what the model reasons about, so it is laid down before configs and
# docs and never loses budget to them.
SNAPSHOT_PRIORITY_DIRS = ("src/",)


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

    candidates = [
        p for p in root.rglob("*")
        if p.is_file()
        and not any(part in IGNORED_DIRS for part in p.parts)
    ]

    def snapshot_rank(path: Path) -> tuple[int, str]:
        rel = path.relative_to(root).as_posix()
        priority = 0 if rel.startswith(SNAPSHOT_PRIORITY_DIRS) else 1
        return priority, rel

    files = sorted(candidates, key=snapshot_rank)

    for path in files:
        rel = path.relative_to(root).as_posix()
        if rel in SNAPSHOT_EXCLUDED_FILES or path.name in SNAPSHOT_EXCLUDED_FILES:
            continue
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


def snapshot_config_files(root: Path) -> dict[str, str]:
    """Capture boilerplate config files so broken LLM edits can be reverted."""
    snapshots: dict[str, str] = {}
    for name in GUARDED_CONFIG_FILES:
        path = root / name
        if path.is_file():
            snapshots[name] = path.read_text(encoding="utf-8")
    return snapshots


def tsconfig_reference_errors(root: Path, content: str) -> list[str]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        return [f"invalid JSON: {exc}"]

    errors: list[str] = []
    for ref in data.get("references", []):
        rel = ref.get("path")
        if not rel:
            continue
        if not (root / rel).is_file():
            errors.append(f"references missing file: {rel}")
    return errors


def fix_build_script_for_single_tsconfig(root: Path) -> None:
    package_path = root / "package.json"
    if not package_path.is_file():
        return

    try:
        package = json.loads(package_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return

    scripts = package.get("scripts", {})
    build = scripts.get("build", "")
    if "tsc -b" not in build:
        return

    scripts["build"] = build.replace("tsc -b", "tsc --noEmit", 1)
    package["scripts"] = scripts
    package_path.write_text(
        json.dumps(package, indent=2) + "\n",
        encoding="utf-8",
    )
    print("  guard: updated package.json build script for single-file tsconfig")


PATH_ALIAS_IMPORT_MARKERS = (
    'from "@/',
    "from '@/",
    'import("@/',
    "import('@/",
)


def project_uses_path_alias(root: Path) -> bool:
    src = root / "src"
    if not src.is_dir():
        return False
    for path in src.rglob("*"):
        if not path.is_file() or not is_probably_text(path):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if any(marker in text for marker in PATH_ALIAS_IMPORT_MARKERS):
            return True
    return False


def config_has_at_alias(content: str) -> bool:
    return '"@"' in content or "'@'" in content or '"@/*"' in content


def ensure_vite_path_alias(root: Path, template_snapshots: dict[str, str]) -> None:
    template_vite = template_snapshots.get("vite.config.ts", "")
    if not config_has_at_alias(template_vite):
        return
    if not project_uses_path_alias(root):
        return

    vite_path = root / "vite.config.ts"
    if not vite_path.is_file():
        return

    content = vite_path.read_text(encoding="utf-8")
    if config_has_at_alias(content):
        return

    if "node:path" not in content:
        for marker, addition in (
            (
                "import react from '@vitejs/plugin-react'",
                "\nimport { resolve } from 'node:path'",
            ),
            (
                'import react from "@vitejs/plugin-react"',
                '\nimport { resolve } from "node:path"',
            ),
        ):
            if marker in content:
                content = content.replace(marker, marker + addition, 1)
                break
        else:
            content = "import { resolve } from 'node:path'\n" + content

    alias_block = """  resolve: {
    alias: {
      "@": resolve(__dirname, "src"),
    },
  },
"""
    if "resolve:" in content:
        return

    content, replaced = re.subn(
        r"(plugins:\s*\[[^\]]*\],?\s*\n)",
        r"\1" + alias_block,
        content,
        count=1,
    )
    if replaced == 0:
        return

    vite_path.write_text(content, encoding="utf-8")
    print("  guard: restored vite @ path alias")


def ensure_tsconfig_path_alias(root: Path, template_snapshots: dict[str, str]) -> None:
    template_ts = template_snapshots.get("tsconfig.json")
    if not template_ts:
        return
    try:
        template_data = json.loads(template_ts)
    except json.JSONDecodeError:
        return

    template_paths = template_data.get("compilerOptions", {}).get("paths", {})
    if "@/*" not in template_paths:
        return
    if not project_uses_path_alias(root):
        return

    tsconfig_path = root / "tsconfig.json"
    if not tsconfig_path.is_file():
        return

    try:
        data = json.loads(tsconfig_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return

    compiler = data.setdefault("compilerOptions", {})
    if "@/*" in compiler.get("paths", {}):
        return

    compiler["baseUrl"] = template_data.get("compilerOptions", {}).get("baseUrl", ".")
    compiler["paths"] = template_paths
    tsconfig_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print("  guard: restored tsconfig @/* path mapping")


def guard_project_integrity(
    root: Path,
    template_snapshots: dict[str, str],
) -> None:
    """Revert or repair known-broken config edits the LLM sometimes produces."""
    tsconfig_path = root / "tsconfig.json"
    if tsconfig_path.is_file():
        errors = tsconfig_reference_errors(
            root,
            tsconfig_path.read_text(encoding="utf-8"),
        )
        if errors and "tsconfig.json" in template_snapshots:
            tsconfig_path.write_text(
                template_snapshots["tsconfig.json"], encoding="utf-8"
            )
            print(f"  guard: reverted tsconfig.json ({errors[0]})")
            fix_build_script_for_single_tsconfig(root)

    ensure_vite_path_alias(root, template_snapshots)
    ensure_tsconfig_path_alias(root, template_snapshots)


def apply_changes(
    root: Path,
    changes: list[FileChange],
    template_snapshots: dict[str, str] | None = None,
) -> None:
    for change in changes:
        target = resolve_inside(root, change.path)
        target.parent.mkdir(parents=True, exist_ok=True)

        action = change.action
        if action == "create" and target.exists():
            print(
                f"  note: treating create as replace for existing file {change.path}"
            )
            action = "replace"

        target.write_text(change.content, encoding="utf-8")
        print(f"  {action} {change.path}")

    if template_snapshots:
        guard_project_integrity(root, template_snapshots)


# ----------------------------
# Project metadata / validation
# ----------------------------

DEFAULT_META = {
    "validation_commands": [],
    "important_files": [],
    "generation_hints": [],
    "reference_files": [],
    # Run once after copying the boilerplate, before any code is generated.
    # Installing dependencies here is what makes incremental_check affordable.
    "setup_commands": [],
    # Fast command run after each task so type errors are repaired while the
    # offending task is still the most recent context.
    "incremental_check": "",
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


TIMEOUT_EXIT_CODE = 124
DEFAULT_COMMAND_TIMEOUT = 900


def run_command(
    project: Path,
    command: str,
    timeout: int = DEFAULT_COMMAND_TIMEOUT,
) -> dict:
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
            stdout=subprocess.PIPE,
            # Merge stderr into stdout so the two streams stay in the order the
            # process actually wrote them. Concatenating them separately puts
            # all of stderr last, and tail-truncation then discards the test
            # runner's summary — the single most useful part of the output.
            stderr=subprocess.STDOUT,
            text=True,
            # Without an explicit codec, Python decodes with the Windows locale
            # encoding (cp1252). Vitest prints UTF-8 box-drawing characters
            # containing bytes cp1252 does not define, which raises inside
            # subprocess's reader threads. Those exceptions do not propagate:
            # run() just returns exit code 1 and EMPTY output, leaving the
            # reviewer blind on the most important gate.
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        output = proc.stdout or ""
        print(output[-8000:])
        return {
            "command": command,
            "exit_code": proc.returncode,
            "output": output[-20000:],
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "command": command,
            "exit_code": TIMEOUT_EXIT_CODE,
            "output": f"Timed out after {timeout}s\n{exc}",
        }


def snapshot_reference_files(root: Path, paths: list[str]) -> dict[str, str]:
    """Capture boilerplate source files the agents should preserve patterns from."""
    snapshots: dict[str, str] = {}
    for rel in paths:
        path = root / rel
        if path.is_file():
            snapshots[rel] = path.read_text(encoding="utf-8")
    return snapshots


def format_generation_hints(hints: list[str]) -> str:
    if not hints:
        return ""
    lines = "\n".join(f"- {hint}" for hint in hints)
    return f"""
BOILERPLATE GENERATION HINTS
============================
{lines}
"""


def format_template_reference(reference_files: dict[str, str]) -> str:
    if not reference_files:
        return ""
    chunks = [
        "\nBOILERPLATE REFERENCE (preserve these patterns)\n",
        "=" * 48,
        "\n",
    ]
    for rel in sorted(reference_files):
        chunks.append(f"\n===== {rel} =====\n{reference_files[rel]}\n")
    return "".join(chunks)


def validate(
    project: Path,
    commands: list[str],
    start_at: int = 0,
    prior_results: list[dict] | None = None,
    timeout: int = DEFAULT_COMMAND_TIMEOUT,
) -> tuple[bool, list[dict]]:
    if not commands:
        print(
            "\nNo validation_commands found in agent-template.json; "
            "skipping local validation."
        )
        return True, []

    results = list(prior_results or [])[:start_at]
    for command in commands[start_at:]:
        result = run_command(project, command, timeout=timeout)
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
- Avoid restructuring build tooling (tsconfig project references, vite aliases,
  package.json scripts) unless the spec explicitly requires it.
- Keep tightly coupled modules in the same task when they share imports/exports,
  such as GraphQL operation documents, MSW handlers, and mock data stores.
- Put shared domain types, GraphQL documents, and MSW mock handlers in one early
  foundational task before UI components import them.
- When a task updates src/App.tsx, include every component it imports plus any
  tests that render those components in the same task's file list.
- Follow BOILERPLATE GENERATION HINTS when they are supplied.
"""

IMPLEMENTER_INSTRUCTIONS = """
You implement exactly one planned task inside an existing repository.

Return the complete contents of every file that must be created or replaced
for this task.

Rules:
- Respect the current boilerplate architecture and conventions.
- Read the supplied repository context carefully.
- Use action='create' only for paths that do not yet exist in CURRENT PROJECT.
- Use action='replace' for any file already present in CURRENT PROJECT, including
  boilerplate files you are modifying.
- Keep imports consistent with files already present or created by prior tasks.
- Use the exact exported symbol names already present in CURRENT PROJECT.
- If you rename or add an export, update every importer and exporter in the
  same task so names stay aligned across related files.
- React/JSX test files must use a .tsx extension, not .ts.
- Do not output markdown fences around file contents.
- Do not modify unrelated files.
- Do not delete files.
- If replacing a file, return the entire resulting file contents.
- Prefer the dependencies already present in the boilerplate.
- Produce runnable, production-quality code rather than pseudocode.
- When editing tsconfig.json, preserve the boilerplate's existing structure.
- Never replace tsconfig.json with project references unless you also create
  every referenced tsconfig file in the same task output.
- Do not remove existing vite resolve aliases or tsconfig path mappings.
- Do not change package.json scripts to use `tsc -b` unless a complete
  TypeScript project-reference setup exists in the same task.
- Follow BOILERPLATE GENERATION HINTS when they are supplied.
- Extend existing boilerplate types and file locations instead of inventing parallel
  schemas (for example a second Car type or a separate operations.ts).
- For MSW GraphQL handlers, match by operation name string:
  graphql.query("GetCars", ...) and graphql.mutation("AddCar", ...).
  Do not pass Apollo DocumentNode imports into MSW graphql helpers.
- Keep one canonical export name per GraphQL document across the whole project.
- React components should use default exports (`export default function Name`)
  unless CURRENT PROJECT already standardized on named exports everywhere.
- Before writing an import, check the target file in CURRENT PROJECT and match
  its export style exactly (default import for default export, named import for
  named export).
- Define each component's props in a Props interface/type and use the same prop
  names in the component implementation, src/App.tsx, and that component's tests.
- If you change a component's export style or props, update every importer and
  test file that uses it in the same task.
"""

REVIEWER_INSTRUCTIONS = """
You are a code-repair reviewer.

Given:
- the application specification,
- validation command output,
- relevant project files,

diagnose the failure and return the minimum file changes needed to repair it.

Rules:
- Fix every error shown in the validation output, not just the first one.
- Only change files when the validation output supports the change.
- Do not hide failures by disabling tests, lint rules, type checks, or builds.
- Do not remove required product functionality.
- Return complete file contents for each changed file.
- If failures mention missing exports or imports, align symbol names across the
  exporting and importing files rather than leaving mismatched names.
- If failures mention JSX/TSX syntax errors in a .ts file, rename the file to
  .tsx or remove JSX from the file.
- If failures mention missing tsconfig.*.json files, restore a working
  single-file tsconfig.json and a matching package.json build script instead
  of leaving partial project-reference layouts in place.
- If failures mention unresolved `@/` imports, restore vite resolve.alias and
  matching tsconfig paths from the boilerplate rather than rewriting imports.
- Prefer BOILERPLATE REFERENCE patterns over inventing new MSW or GraphQL shapes.
- For MSW typing errors with Apollo documents, switch handlers to operation-name
  strings (graphql.query("GetCars", ...)) instead of importing DocumentNode values.
- When fixing types, update every related file together so exports, handlers,
  hooks, forms, and tests stay consistent. Do not fix one file in isolation if
  that breaks others.
- If errors mention "has no default export" (TS2613), align imports with exports
  across App.tsx, components, and tests. Prefer default-exported components to
  match the boilerplate.
- If errors mention prop type mismatches (TS2322) on a component, update the
  component Props type and every caller (App.tsx, tests) in the same repair.
- Before you replace a file, search CURRENT PROJECT for every module that
  imports from it and keep all of those exports. Removing an export that another
  file imports (TS2614/TS2305) trades one error for another.
- Read EARLIER REPAIR ATTEMPTS carefully. If the current error is the direct
  result of a previous attempt, do not simply revert it: produce one change set
  that satisfies both the earlier error and the current one.
- If two files disagree about a type, fix them in the SAME repair by returning
  both files, rather than editing one and waiting for the next round.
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

ALL_AGENTS = (planner_agent, implementer_agent, reviewer_agent)


def configure_model(model: str | None) -> None:
    """Point every stage at one model. Falls back to the SDK/env default."""
    if not model:
        return
    for agent in ALL_AGENTS:
        agent.model = model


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


def make_plan(
    spec: str,
    project: Path,
    generation_hints: list[str],
) -> Plan:
    snapshot = project_snapshot(project)
    hints = format_generation_hints(generation_hints)
    prompt = f"""
APPLICATION SPECIFICATION
=========================
{spec}
{hints}
EXISTING BOILERPLATE
====================
{snapshot}
"""
    result = Runner.run_sync(planner_agent, prompt)
    return result.final_output


def implement_task(
    spec: str,
    project: Path,
    task: Task,
    completed: list[Task],
    template_snapshots: dict[str, str],
    generation_hints: list[str],
    template_reference: dict[str, str],
) -> None:
    # Full bounded snapshot gives the model awareness of files produced by
    # earlier tasks and the original boilerplate.
    snapshot = project_snapshot(project)
    completed_summary = "\n".join(
        f"- {t.id}: {t.title}" for t in completed
    ) or "(none)"
    hints = format_generation_hints(generation_hints)
    reference = format_template_reference(template_reference)

    prompt = f"""
APPLICATION SPECIFICATION
=========================
{spec}
{hints}
CURRENT TASK
============
{task.model_dump_json(indent=2)}

COMPLETED TASKS
===============
{completed_summary}
{reference}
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

    apply_changes(project, impl.changes, template_snapshots)


def format_repair_history(history: list[dict] | None) -> str:
    """
    Show the reviewer what it already tried.

    Without this the reviewer only sees the current error and will happily undo
    its previous fix, then undo that, oscillating between two files until the
    repair budget runs out.
    """
    if not history:
        return ""

    lines = [
        "\nEARLIER REPAIR ATTEMPTS IN THIS RUN",
        "=" * 35,
        "These already ran. If the current failure was CAUSED by one of them, "
        "you are oscillating: satisfy the earlier requirement and the current "
        "one together, in a single set of changes.",
        "",
    ]
    for index, entry in enumerate(history, start=1):
        files = ", ".join(entry["files"]) or "(none)"
        lines.append(f"{index}. {entry['diagnosis']}")
        lines.append(f"   changed: {files}")
    lines.append("")
    return "\n".join(lines)


def repair_once(
    spec: str,
    project: Path,
    validation_results: list[dict],
    template_snapshots: dict[str, str],
    generation_hints: list[str],
    template_reference: dict[str, str],
    history: list[dict] | None = None,
) -> bool:
    failures = [r for r in validation_results if r["exit_code"] != 0]
    if not failures:
        return False

    # A timeout says nothing about the generated code, so there is nothing for
    # the reviewer to diagnose. Editing files here would be guesswork.
    if all(r["exit_code"] == TIMEOUT_EXIT_CODE for r in failures):
        print(
            "\nValidation timed out rather than failing on the code:\n"
            + "\n".join(f"  - {r['command']}" for r in failures)
            + "\nSkipping reviewer repair. Re-run with a larger "
            "--command-timeout, or run the command manually in the output "
            "directory and validate again."
        )
        return False

    snapshot = project_snapshot(project)
    hints = format_generation_hints(generation_hints)
    reference = format_template_reference(template_reference)
    prompt = f"""
APPLICATION SPECIFICATION
=========================
{spec}
{hints}
VALIDATION FAILURES
===================
{json.dumps(failures, indent=2)}
{format_repair_history(history)}{reference}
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
    apply_changes(project, repair.changes, template_snapshots)

    if history is not None:
        history.append(
            {
                "diagnosis": repair.diagnosis,
                "files": [c.path for c in repair.changes],
                "errors_seen": [r["output"][-1500:] for r in failures],
            }
        )
    return True


def run_setup(project: Path, commands: list[str], timeout: int) -> None:
    """Prepare the copied boilerplate (typically `npm install`)."""
    for command in commands:
        result = run_command(project, command, timeout=timeout)
        if result["exit_code"] != 0:
            raise SystemExit(
                f"Setup command failed: {command}\n"
                f"exit code {result['exit_code']}\n"
                "The boilerplate could not be prepared, so generation was not "
                "started."
            )


def check_task(
    spec: str,
    project: Path,
    task: Task,
    command: str,
    max_attempts: int,
    timeout: int,
    template_snapshots: dict[str, str],
    generation_hints: list[str],
    template_reference: dict[str, str],
) -> None:
    """
    Run the fast check after a task and feed any failure straight back to the
    reviewer, while this task's files are the newest thing in the project.


    A task that cannot be repaired here is not fatal: a later task often
    supplies the missing piece, and the full validation loop still runs at the
    end.
    """
    history: list[dict] = []
    for attempt in range(1, max_attempts + 1):
        result = run_command(project, command, timeout=timeout)
        if result["exit_code"] == 0:
            return
        if result["exit_code"] == TIMEOUT_EXIT_CODE:
            print("  check timed out; deferring to final validation")
            return

        print(f"  {task.id} check failed, repair attempt {attempt}/{max_attempts}")
        if not repair_once(
            spec,
            project,
            [result],
            template_snapshots,
            generation_hints,
            template_reference,
            history=history,
        ):
            break

    print(f"  {task.id} still failing; deferring to final validation")


def build_project(
    spec: str,
    template: Path,
    output: Path,
    max_repairs: int,
    command_timeout: int = DEFAULT_COMMAND_TIMEOUT,
    max_task_repairs: int = 2,
) -> int:
    print(f"Copying boilerplate: {template} -> {output}")
    copy_template(template, output)
    template_snapshots = snapshot_config_files(output)
    meta = load_meta(output)
    generation_hints = meta.get("generation_hints", [])
    template_reference = snapshot_reference_files(
        output,
        meta.get("reference_files", []),
    )

    setup_commands = meta.get("setup_commands", [])
    if setup_commands:
        print("\nPreparing boilerplate...")
        run_setup(output, setup_commands, command_timeout)

    incremental_check = meta.get("incremental_check", "")

    print("\nPlanning implementation...")
    plan = make_plan(spec, output, generation_hints)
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
        implement_task(
            spec,
            output,
            task,
            completed,
            template_snapshots,
            generation_hints,
            template_reference,
        )
        completed.append(task)

        if incremental_check:
            check_task(
                spec,
                output,
                task,
                incremental_check,
                max_task_repairs,
                command_timeout,
                template_snapshots,
                generation_hints,
                template_reference,
            )

    print("\nChecking project config integrity...")
    guard_project_integrity(output, template_snapshots)

    commands = meta.get("validation_commands", [])
    print("\nValidating generated project...")
    ok, results = validate(output, commands, timeout=command_timeout)

    repairs = 0
    repair_history: list[dict] = []
    while not ok and repairs < max_repairs:
        repairs += 1
        print(f"\nRepair attempt {repairs}/{max_repairs}")
        changed = repair_once(
            spec,
            output,
            results,
            template_snapshots,
            generation_hints,
            template_reference,
            history=repair_history,
        )
        if not changed:
            break
        # Re-run every gate from the start, not just the one that failed. A
        # repair that gets the test suite passing can easily reintroduce a type
        # error in an earlier gate, and resuming mid-sequence would report
        # success while the project does not compile.
        ok, results = validate(output, commands, timeout=command_timeout)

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


# ----------------------------
# Environment
# ----------------------------

def configure_console() -> None:
    """
    Make stdout/stderr UTF-8 tolerant.

    Tool output routinely contains box-drawing characters and check marks. On a
    cp1252 Windows console, printing them raises UnicodeEncodeError and kills
    the run partway through validation.

    Line buffering is set at the same time: a run takes minutes, and when stdout
    is a pipe Python block-buffers it, so progress arrives in silent 8 KB bursts.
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
    """
    Load KEY=VALUE pairs from a .env file.

    Real environment variables win, so an exported key overrides the file.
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
        default=5,
        help="Maximum reviewer/repair attempts after validation failure.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=os.getenv("AGENT_MODEL"),
        help=(
            "Model for every stage. Defaults to $AGENT_MODEL, then to the "
            "SDK default ($OPENAI_DEFAULT_MODEL)."
        ),
    )
    parser.add_argument(
        "--max-task-repairs",
        type=int,
        default=2,
        help=(
            "Maximum repair attempts for the per-task incremental check "
            "before deferring to final validation."
        ),
    )
    parser.add_argument(
        "--command-timeout",
        type=int,
        default=DEFAULT_COMMAND_TIMEOUT,
        help=(
            "Seconds allowed per validation command. Raise this when a cold "
            f"'npm install' is slow (default: {DEFAULT_COMMAND_TIMEOUT})."
        ),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    configure_console()
    load_dotenv(Path(__file__).resolve().parent / ".env")
    # After load_dotenv, so AGENT_MODEL can come from .env.
    configure_model(args.model or os.getenv("AGENT_MODEL"))
    load_dotenv(Path.cwd() / ".env")

    if not os.getenv("OPENAI_API_KEY"):
        print(
            "OPENAI_API_KEY is not set. Export it, or put it in a .env file "
            "next to boilerplate_builder.py.",
            file=sys.stderr,
        )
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
        command_timeout=max(1, args.command_timeout),
        max_task_repairs=max(0, args.max_task_repairs),
    )


if __name__ == "__main__":
    raise SystemExit(main())
