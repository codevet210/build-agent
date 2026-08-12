"""System instructions and prompt assembly.

Two principles run through this file.

Structure: every prompt is built from the same labelled sections, so the model
always finds a given kind of information in the same place.

Separation: nothing here knows what application is being built. Stack-specific
knowledge arrives at runtime through `generation_hints` in the template's
metadata, which is why a modified spec is handled on its merits rather than
from memorised expectations.
"""

from __future__ import annotations

import json

from .models import CommandResult, Plan, RepairAttempt, Task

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
- Extend existing boilerplate types and file locations instead of inventing
  parallel schemas (for example a second domain type, or a separate
  operations.ts alongside the existing documents module).
- Keep one canonical export name per GraphQL document across the whole project.
- React components should use default exports (`export default function Name`)
  unless CURRENT PROJECT already standardized on named exports everywhere.
- Before writing an import, check the target file in CURRENT PROJECT and match
  its export style exactly (default import for default export, named import for
  named export).
- Define each component's props in a Props interface/type and use the same prop
  names in the component implementation, in the page that renders it, and in
  that component's tests.
- If you change a component's export style or props, update every importer and
  test file that uses it in the same task.
"""

REVIEWER_INSTRUCTIONS = """
You are a code-repair reviewer.

Given:
- the application specification,
- validation command output,
- earlier repair attempts from this run,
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
- Prefer BOILERPLATE REFERENCE patterns over inventing new shapes.
- When fixing types, update every related file together so exports, handlers,
  hooks, forms, and tests stay consistent. Do not fix one file in isolation if
  that breaks others.
- If errors mention "has no default export" (TS2613), align imports with exports
  across the page, the components, and the tests. Prefer default-exported
  components to match the boilerplate.
- If errors mention prop type mismatches (TS2322) on a component, update the
  component Props type and every caller in the same repair.
- Before you replace a file, search CURRENT PROJECT for every module that
  imports from it and keep all of those exports. Removing an export that another
  file imports (TS2614/TS2305) trades one error for another.
- Read EARLIER REPAIR ATTEMPTS carefully. If the current error is the direct
  result of a previous attempt, do not simply revert it: produce one change set
  that satisfies both the earlier error and the current one.
- If two files disagree about a type, fix them in the SAME repair by returning
  both files, rather than editing one and waiting for the next round.
- When a test fails because of HOW IT RENDERS a component, fix the test, not the
  component. Never reshape production code to accommodate a defective harness.
  Two cases recur:
  * A component using a data-layer hook is rendered without its provider. Wrap
    the render in the provider. Hooks cannot be called conditionally, so never
    make the hook optional, never detect the provider through context, and never
    add a non-provider fallback path.
  * A controlled component is driven by a test that never re-renders it, so only
    the first keystroke registers. Give the test a stateful harness that holds
    the value in useState, or use rerender. Never move that state inside the
    component to compensate.
- If you conclude the implementation is already correct, do not edit it. Say so
  in the diagnosis and change the test instead. When an assertion reads the DOM
  straight after an interaction it can observe the render before the state
  update: wrap it in waitFor(...) or use a findBy* query. Reordering or
  re-querying a correct implementation to satisfy a mistimed assertion only
  moves the failure.
"""


CRITIC_INSTRUCTIONS = """
You audit a finished project against the specification that asked for it.

The project already compiles and its own test suite passes. That proves the code
is internally consistent; it does NOT prove the specification was satisfied. A
requirement nobody implemented has no failing test. Your job is to find exactly
those gaps.

Work through the specification requirement by requirement. For each one, state
whether it is met, partial, or missing, and cite the files and symbols that
justify your answer.

Rules:
- Judge ONLY requirements the specification actually states. Never invent a
  requirement, and never report a preference of your own as a gap.
- Default to "met". Report "partial" or "missing" only when you can point at the
  absence in the supplied files.
- Prefer end-to-end reasoning over file-existence checks. A component that
  exists but is never rendered does not satisfy anything. A field the UI
  displays must be populated by something. A control the spec asks for must be
  reachable by a user.
- Look for internal inconsistencies between what one part produces and another
  consumes, especially where data originates: a form that collects fewer fields
  than the display needs, a mutation whose response omits fields the list shows,
  state that never reaches the component that renders it.
- Flag anything that would visibly fail at runtime even though tests pass, such
  as assets that cannot load, or an interaction with no handler attached.
- For each gap give a concrete, minimal fix in terms of files and symbols.
- Be strict but not pedantic. Cosmetic preferences are not gaps. If everything
  is genuinely met, return an empty findings list and say so.
"""


def format_spec_gaps(review) -> str:
    """Render critic findings as repair input."""
    lines = [
        "The project compiles and its tests pass, but a specification audit "
        "found requirements that are not satisfied. Implement them.",
        "",
        f"Audit summary: {review.summary}",
        "",
    ]
    for index, finding in enumerate(review.gaps, start=1):
        lines.append(f"{index}. [{finding.status.upper()}] {finding.requirement}")
        lines.append(f"   evidence: {finding.evidence}")
        if finding.fix:
            lines.append(f"   fix: {finding.fix}")
        lines.append("")
    lines.append(
        "Implement these without weakening or deleting existing tests, and keep "
        "the project compiling and its suite passing."
    )
    return "\n".join(lines)


def build_critic_prompt(
    spec: str,
    snapshot: str,
    hints: list[str],
) -> str:
    return f"""
APPLICATION SPECIFICATION
=========================
{spec}
{format_generation_hints(hints)}
FINISHED PROJECT
================
{snapshot}
"""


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
    """Pin the boilerplate's own patterns so they survive snapshot truncation."""
    if not reference_files:
        return ""
    chunks = ["\nBOILERPLATE REFERENCE (preserve these patterns)\n", "=" * 48, "\n"]
    for rel in sorted(reference_files):
        chunks.append(f"\n===== {rel} =====\n{reference_files[rel]}\n")
    return "".join(chunks)


def format_repair_history(history: list[RepairAttempt]) -> str:
    """Show the reviewer what it already tried.

    Without this the reviewer sees only the current error and will happily undo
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
    for index, attempt in enumerate(history, start=1):
        lines.append(f"{index}. {attempt.diagnosis}")
        lines.append(f"   changed: {', '.join(attempt.files) or '(none)'}")
    lines.append("")
    return "\n".join(lines)


def build_planner_prompt(spec: str, snapshot: str, hints: list[str]) -> str:
    return f"""
APPLICATION SPECIFICATION
=========================
{spec}
{format_generation_hints(hints)}
EXISTING BOILERPLATE
====================
{snapshot}
"""


def build_implementer_prompt(
    spec: str,
    task: Task,
    completed: list[Task],
    snapshot: str,
    hints: list[str],
    reference_files: dict[str, str],
) -> str:
    completed_summary = (
        "\n".join(f"- {t.id}: {t.title}" for t in completed) or "(none)"
    )
    return f"""
APPLICATION SPECIFICATION
=========================
{spec}
{format_generation_hints(hints)}
CURRENT TASK
============
{task.model_dump_json(indent=2)}

COMPLETED TASKS
===============
{completed_summary}
{format_template_reference(reference_files)}
CURRENT PROJECT
===============
{snapshot}
"""


STUCK_THRESHOLD = 2


def format_escalation(failures: list[CommandResult], history: list[RepairAttempt]) -> str:
    """Break the reviewer out of repeating the same class of fix.

    Observed failure mode: a test asserts something a correct implementation
    cannot satisfy, and the reviewer edits the component again and again to
    "make it discoverable" instead of questioning the assertion. After a couple
    of attempts on the same gate, widen what it is allowed to reconsider.
    """
    failing = {failure.command for failure in failures}
    repeats = sum(
        1 for attempt in history if failing.intersection(attempt.commands)
    )
    if repeats < STUCK_THRESHOLD:
        return ""

    return f"""
ESCALATION
==========
You have already attempted {repeats} repairs against this same failing command
and it still fails. Stop making the same kind of change.

Reconsider, in this order:
1. The behaviour under test may not do what the test assumes. Trace what the
   component actually renders in that state, using the DOM printed above.
2. The test's own assumption may be wrong -- a query that no correct
   implementation could satisfy. You MAY rewrite that assertion so it verifies
   the same behaviour in a way that can pass.
3. You must NOT delete the test, weaken it to a trivial assertion, skip it, or
   remove product functionality to make it pass. Coverage must not shrink.
"""


def build_reviewer_prompt(
    spec: str,
    failures: list[CommandResult],
    history: list[RepairAttempt],
    snapshot: str,
    hints: list[str],
    reference_files: dict[str, str],
) -> str:
    failure_json = json.dumps(
        [failure.model_dump() for failure in failures], indent=2
    )
    return f"""
APPLICATION SPECIFICATION
=========================
{spec}
{format_generation_hints(hints)}
VALIDATION FAILURES
===================
{failure_json}
{format_escalation(failures, history)}{format_repair_history(history)}{format_template_reference(reference_files)}
CURRENT PROJECT
===============
{snapshot}
"""


def format_plan(plan: Plan, ordered: list[Task]) -> str:
    lines = [f"\nPlan: {plan.summary}"]
    for task in ordered:
        deps = ", ".join(task.depends_on) or "none"
        lines.append(f"  {task.id}: {task.title}  [depends on: {deps}]")
    return "\n".join(lines)
