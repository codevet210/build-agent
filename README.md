# Boilerplate Agent CLI

An agentic code-generation workflow. It takes a natural-language application
specification and an existing boilerplate, then plans, generates, validates, and
repairs a working React + TypeScript application — with no human edits in
between.

```text
python -m app_builder_agent --spec ./app-spec.txt \
  --template ./templates/car-inventory-boilerplate \
  --output ./generated/my-app
```

The result is a runnable project plus `.agent-plan.json` (what it decided to do)
and `.agent-report.json` (what actually happened, including every validation
command and repair).

Verified on two specs: the primary one (11/11 tests) and a deliberately
different variant (9/9 tests) that inverts the sort order, changes the search
field, adds a filter hook and a detail view, and forbids the Add Car form.
Requirement-by-requirement evidence is in [VERIFICATION.md](VERIFICATION.md).

---

## Quick start

```bash
uv sync

cp .env.example .env        # then put your key in it
```

`.env` is loaded automatically from the script's directory and the current
directory. A real exported environment variable always wins over the file, so
`OPENAI_API_KEY=... uv run python run.py ...` also works.

```bash
uv run python -m app_builder_agent \
  --spec ./app-spec.txt \
  --template ./templates/car-inventory-boilerplate \
  --output ./generated/my-app
```

`uv run python run.py …` and the installed `boilerplate-builder`
console script are equivalent entry points.

Then run the generated app:

```bash
cd generated/my-app && npm install && npm run dev
npm run typecheck && npm run build && npm test -- --run
```

### Node version

The generated app declares `engines.node >= 20` and ships an `.nvmrc` pinning
the version used for verification:

```bash
nvm use          # reads .nvmrc -> Node 24
```

Verified on Node 20, 22, and 24. Node 24 needed a real fix rather than a pin:
Apollo's `HttpLink` attaches an `AbortSignal` that, under jsdom, comes from a
different realm than the one Node's undici validates against, so every
Apollo-through-MSW request failed with *"RequestInit: Expected signal to be an
instance of AbortSignal"* before MSW ever saw it. `src/test-setup.ts` strips
that signal, wrapping the `fetch` that `server.listen()` installs. Cancellation
is not something the suite exercises and the browser build is untouched.

### Options

| Flag | Default | Purpose |
| --- | --- | --- |
| `--spec` / `--prompt` | — | Specification, from a file or a string (one is required) |
| `--template` | — | Boilerplate directory to copy |
| `--output` | — | Destination; must not already exist |
| `--model` | `$AGENT_MODEL`, else SDK default | Model for all three stages |
| `--max-repairs` | 5 | Reviewer attempts against the final validation gates |
| `--max-task-repairs` | 2 | Reviewer attempts against the per-task check |
| `--command-timeout` | 900 | Seconds per validation command |

---

## Project layout

```text
app_builder_agent/
  cli.py           argument parsing and entry point
  workflow.py      the orchestrator: plan -> generate -> check -> validate -> repair
  stages.py        the three Agents and their schema-pinned runners
  prompts.py       system instructions and prompt assembly
  models.py        typed data passed between stages
  metadata.py      agent-template.json schema and loading
  filesystem.py    project snapshots, safe writes, template copying
  guards.py        deterministic repairs for build-config damage
  shell.py         command execution and validation gates
  environment.py   console encoding and .env loading

templates/car-inventory-boilerplate/   the provided stack, plus agent-template.json
app-spec.txt                           sample spec
app-spec-variant.txt                   a deliberately different spec, for generalization
generated/sample-output/               a committed run you can inspect and execute
```

No module knows what application is being built. Stack-specific knowledge lives
in the template's `agent-template.json`, which is why pointing the agent at a
different boilerplate or a different spec needs no code change.

---

## Architecture

Three specialised agents, each with a strict Pydantic output schema, driven by a
deterministic Python orchestrator. The orchestrator owns all control flow —
ordering, retries, file writes, shell execution. The models only ever return
structured data.

```mermaid
flowchart TD
    A[spec + boilerplate] --> B[copy template]
    B --> C[setup_commands<br/>npm install]
    C --> D[PLANNER<br/>-> Plan schema]
    D --> E[topological sort<br/>by depends_on]
    E --> F[for each task]
    F --> G[IMPLEMENTER<br/>-> TaskImplementation schema]
    G --> H[write files<br/>+ config guards]
    H --> I{incremental_check<br/>npm run typecheck}
    I -- fails --> J[REVIEWER<br/>-> RepairPlan schema]
    J --> H
    I -- passes --> F
    F -- all done --> K[validation_commands<br/>typecheck / build / test]
    K -- fails --> L[REVIEWER + repair history]
    L --> K
    K -- passes --> N{CRITIC<br/>-> SpecReview schema}
    N -- gaps found --> L
    N -- no gaps --> M[runnable project<br/>+ plan + report]
```

### The four stages

**Planner** reads the spec plus a bounded snapshot of the boilerplate and emits a
`Plan`: a list of tasks with `depends_on` edges and the files each will touch. The
orchestrator topologically sorts them and hard-fails on cycles or unknown ids, so
a malformed plan never reaches code generation.

**Implementer** runs once per task. It receives the spec, the current task, the
list of completed tasks, curated reference files from the boilerplate, and a fresh
project snapshot — so each task sees the files earlier tasks produced. It returns
complete file contents, never diffs or fragments.

**Reviewer** runs only on failure. It receives the failing command's output, the
project snapshot, and — importantly — the history of repairs already attempted in
this run.

**Critic** runs once the gates pass, and audits the finished project against the
specification requirement by requirement. Gates prove the code compiles and
agrees with its own tests; they cannot prove the spec was satisfied, because a
requirement nobody implemented has no failing test. Its findings become input to
the reviewer, so gaps are closed by the same repair machinery. It is instructed
to judge only requirements the spec states, to default to "met", and to reason
end-to-end — a component that exists but is never rendered satisfies nothing,
and a field the UI displays must be populated by something.

### Three feedback loops

The per-task loop is the one that matters most. After each task the orchestrator
runs a fast `tsc --noEmit` and hands any error straight back to the reviewer,
while the offending task is still the newest thing in the project. Errors get
fixed where the context is small and the blame is obvious, instead of piling up
into a tangle at the end. A task that can't be fixed here is not fatal — a later
task often supplies the missing piece — so it defers to the final loop.

This is only affordable because `setup_commands` installs dependencies *before*
generation rather than as the first validation gate.

The second loop runs the real gates (`typecheck`, `build`, `test`) and re-runs
all of them after each repair.

The third loop is the critic's. It exists because mechanical validation has a
blind spot with a sharp edge: **the generated code and the generated tests come
from the same model, so they agree with each other by construction.** A green
suite means the implementation matches what the author of the tests believed —
not what the spec asked for. QA on an early build found cards rendering an image
the API never populated; nothing in typecheck, build, or tests could notice,
because no test asserted a requirement nobody had implemented. Reading intent
takes a different kind of check, and that check has to be a model.

---

## Design decisions and tradeoffs

**Deterministic orchestrator, structured agents.** Control flow lives in Python;
the models never decide what to run next. Task ordering comes from a topological
sort I can assert on, not from a model's sense of sequence. Every stage is pinned
to a Pydantic schema, so malformed output is a validation error the SDK retries,
not corrupt files on disk. The tradeoff: less autonomy than a free-running
tool-calling loop, and adding a capability means writing orchestrator code.

**Whole files, not diffs.** Patch formats are a recurring source of model error —
fuzzy context lines, mis-numbered hunks. Returning complete file contents costs
more output tokens but removes an entire failure class.

**Repair history prevents oscillation.** This one came directly from a failed run.
The reviewer fixed an Apollo `cache.modify` type error in `useCars.ts`, which
dropped an export that `AddCarForm.tsx` imported; it then restored the export and
re-broke the type. Five attempts, ping-ponging between two files, because each
attempt only ever saw the *current* error. Feeding prior diagnoses back in — with
an explicit instruction that the current failure may be self-inflicted — is what
broke the cycle.

**Tool output must actually reach the reviewer.** The worst bug in this project
was invisible. On Windows, `subprocess.run(text=True)` decodes with the locale
codec (cp1252); Vitest prints UTF-8 box-drawing characters whose bytes cp1252
does not define. The decode raised inside subprocess's reader threads, where the
exception does not propagate — `run()` simply returned **exit code 1 with empty
output**. The reviewer was handed "the tests failed, here is nothing" and spent
its entire budget guessing. Typecheck was unaffected because `tsc` output is pure
ASCII, which is exactly why it went unnoticed. Fixed by decoding explicitly as
UTF-8 with `errors="replace"`, merging stderr into stdout so the streams keep
their real order (concatenating them separately pushed all of stderr last, and
tail-truncation then discarded the test summary), and making the console itself
UTF-8 tolerant.

**Snapshot budget belongs to source code.** The snapshot walked files in
alphabetical order until it hit a 120 KB ceiling. `package-lock.json` is 164 KB
and sorts before `src/` — so it consumed the entire budget by itself and every
source file was truncated away. The reviewer kept reporting that it could not see
`package.json`, the Vitest config, or any test files, which was literally true.
Excluding lockfiles, vendored worker code, and the agent's own artifacts, then
laying `src/` down first, took the snapshot from a truncated 120 KB with no source
in it to a complete 37 KB — better context and a third of the tokens.

**A repair invalidates every gate, not just the one that failed.** The loop used
to resume validation from the command that failed, which is the obvious
optimisation and quietly wrong. A run reached 8/8 tests passing and reported
success — but the repair that fixed the tests had reintroduced a type error, and
because the loop resumed at the test gate, `typecheck` was never run again. The
agent declared victory on a project that did not compile. Re-running all gates
from the start after each repair costs a few seconds and removes the entire class
of false positives.

**Green tests are not evidence of a working app.** Manual QA on an early build
found every card showing an empty image box. The suite was green, and rightly
so: the boilerplate's mock data pointed at an external placeholder service whose
desktop variant (1440×810) did not respond within 20 seconds, while jsdom never
requests an image at all. Two lessons went into the design. The mock data now
generates inline SVG `data:` URIs, so the app renders offline, instantly, and
deterministically — fixed in the boilerplate, since no generated code can repair
a URL it was handed. And the critic stage exists precisely because this class of
defect is invisible to every mechanical gate.

**Escalate when repairs stop converging.** Repair history stops the reviewer
undoing itself, but not a subtler trap: a test asserting something no correct
implementation can satisfy. On the variant spec the reviewer spent three
attempts making a back button progressively "more discoverable" rather than
questioning the assertion. After two failed attempts on the same gate, the
prompt now widens what may be reconsidered — the behaviour under test, and the
test's own assumption — while explicitly forbidding deleting, skipping, or
weakening the test. Loosening what can change is a different move from lowering
the bar, and the distinction has to be stated or the model takes the easy exit.

**Timeouts are not code defects.** A `npm install` that exceeds its limit says
nothing about the generated code. An earlier version handed that timeout to the
reviewer, which duly "diagnosed" it and edited source files at random. Timeouts
now short-circuit the repair loop with an actionable message.

**Config guards.** Models like to "improve" build tooling. `guard_project_integrity`
reverts a `tsconfig.json` that references files that don't exist, and restores the
Vite/TS path aliases if an edit drops them — cheap deterministic checks around the
failure modes actually observed.

**Context management.** Snapshots are capped (`MAX_CONTEXT_CHARS`), binary and
oversized files skipped, and `node_modules`/`dist`/`.git` excluded. `reference_files`
in the template metadata pins the handful of files whose patterns matter most, so
they survive truncation.

---

## Prompt design

Prompts are assembled from labelled sections — specification, hints, current task,
completed tasks, reference files, project snapshot — so the model always finds
information in the same place.

Two things do the heavy lifting. First, **schema enforcement**: every stage
declares an `output_type`, which constrains shape at the tool-call layer rather
than by asking nicely in prose. Second, **`generation_hints` in the template
metadata**, which carry stack-specific facts the model otherwise gets wrong —
MUI v6 puts the `size` prop on `Grid2` rather than `Grid`; Vitest globals aren't
in the TypeScript types so test files must import them; `msw/node` must never
reach browser code.

These hints are deliberately facts about *the boilerplate*, never about cars. The
agent has no knowledge of the reference application baked into it, so a modified
spec is handled on its merits.

---

## Changes to the provided boilerplate

The brief allows updating boilerplate configs. I kept this to two genuine
pre-existing bugs, both spec-independent and both unfixable from generated code:

1. **`vite.config.ts`** — added `optimizeDeps.exclude: ["msw/node"]`. Vite's
   dependency scanner crawls `src/`, finds the test-only `mocks/server.ts`, and
   fails trying to pre-bundle Node-only `msw/node` for the browser. Without this
   `npm run dev` errors on startup.
2. **`src/graphql/client.ts`** — `new HttpLink({ uri })` instead of the top-level
   `uri` option, which Apollo 3.14 deprecated and which logs an error on every
   test run.

Everything else the application needs — hooks, components, tests, MSW mutation
state and its test reset — is generated by the agent.

`agent-template.json` is the agent's own configuration rather than boilerplate
source: validation gates, setup commands, the incremental check, reference files,
and generation hints.

---

## Cost per run

Roughly **$1–2** on the default model for the reference spec, dominated by input
tokens: the project snapshot is resent on every implementer and reviewer call.
A six-task plan is about 8 model calls on a clean path (1 planner + 6 implementer
+ 1 or more reviewer). Each carries a snapshot of roughly 37 KB — about 10k input
tokens — plus the spec, hints, and reference files; repairs add more. Wall clock
is 8–15 minutes including `npm install`, the build, and the test suite.

Excluding lockfiles from the snapshot cut per-call input roughly threefold on its
own. The next lever is scoping context per task; see below.

---

## What worked, and what I would improve

**Worked well.** The per-task typecheck loop changed the character of the output
more than any prompt tuning — most errors now get caught and fixed while the
context is one task wide. Schema enforcement eliminated parsing entirely.

The clearest lesson was that **running the agent end to end is the only real
test**. Every significant defect came from watching a full run fail, and none of
them were prompt problems — they were orchestrator problems: a validation timeout
treated as a code defect, a reviewer with no memory oscillating between two
files, output silently lost to a text codec, a lockfile eating the entire context
budget, and a partial re-validation that reported success on a project that did
not compile. Reading the generated code would never have found them. Prompt
tuning would not have fixed any of them.

The corollary is that **an agent's self-validation is only as trustworthy as its
plumbing**. Three of those five bugs caused the agent to be confidently wrong
about its own output rather than to fail loudly, which is much the more dangerous
failure mode.

**With more time.** The largest win available is **scoping context per task**:
sending only the files a task declares plus its transitive imports, instead of the
whole snapshot. That cuts cost substantially and sharpens attention. I would also
add a **dependency-graph check** before validation — parse imports and exports and
verify they line up, catching the mismatch class deterministically instead of
paying for a model round trip. Beyond that: caching identical calls so re-runs
during development are free, running independent tasks concurrently, and
persisting the repair history to `.agent-report.json` so a failed run is easier to
diagnose after the fact.

---

## Assumptions

- Templates are trusted input. `validation_commands` and `setup_commands` are
  executed through a shell, so a template must never come from an untrusted
  source. Generated projects should be run in a container on a sensitive host.
- The output directory must not already exist; the tool refuses rather than risk
  overwriting work.
- Writes are confined to the output directory, and nothing is ever deleted.
- One model serves all three stages, chosen for reliable structured output and
  strong TypeScript. `--model` overrides it, and the OpenAI-compatible endpoint
  means alternative providers work by pointing the SDK elsewhere.
