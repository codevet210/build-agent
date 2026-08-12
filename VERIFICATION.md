# Verification

What was checked, how, and what the result was. Every claim here comes from a
command that was actually run, not from reading code.

Two runs back these results:

| Run | Spec | Output | Result |
| --- | --- | --- | --- |
| Primary | `app-spec.txt` | `generated/sample-output/` (committed) | 7 tasks, 1 repair, **11/11 tests** |
| Generalization | `app-spec-variant.txt` | not committed — reproduce with the command below | 8 tasks, 4 repairs, **9/9 tests** |

Only the primary run is committed, to keep the repository small. The
generalization run is reproduced by pointing `--spec` at
`app-spec-variant.txt`; the evidence quoted below was taken from that run.

## Reproducing

```bash
python -m app_builder_agent --spec ./app-spec.txt \
  --template ./templates/car-inventory-boilerplate \
  --output ./generated/my-app

cd generated/my-app && npm run typecheck && npm run build && npm test -- --run
```

The generated app is verified independently of the agent: the gates are re-run
by hand afterwards, so a bug in the agent's own reporting cannot mask a failure.
That mattered — an earlier build of the agent reported success on a project that
did not compile.

## Deliverable requirements

| Requirement | Status | Evidence |
| --- | --- | --- |
| Accepts a natural-language spec (file or string) | Met | `--spec` / `--prompt`, mutually exclusive |
| Plans into discrete ordered tasks | Met | `.agent-plan.json`; 7 and 8 tasks with `depends_on` edges |
| Generates code file-by-file, dependency-aware | Met | Topological sort in `workflow.py`; one implementer call per task |
| Self-validates | Met | Per-task typecheck, the `typecheck` / `build` / `test` gates, a reviewer LLM on failure, and a critic LLM that audits the finished project against the spec |
| Outputs a runnable project | Met | `npm install && npm run dev` serves 200s with no console errors |
| `.env.example` listing required keys | Met | `OPENAI_API_KEY`, optional `AGENT_MODEL` |
| README with architecture and decisions | Met | `README.md` |
| Sample spec file | Met | `app-spec.txt`, plus `app-spec-variant.txt` |
| Sample output directory | Met | `generated/sample-output/`, byte-identical to a verified run |

## Architecture expectations

| Concept | How it is met |
| --- | --- |
| Task decomposition | Planner emits `Plan` with `depends_on`; orchestrator topologically sorts and rejects cycles and unknown ids rather than guessing |
| Tool use | File writes, shell execution, and LLM calls are discrete steps in `workflow.py`; every write is path-checked by `resolve_inside` |
| Context management | Bounded snapshot with source prioritised over configs; lockfiles and agent artifacts excluded; `reference_files` pinned so key patterns survive truncation. Snapshot is ~37 KB, down from a truncated 120 KB that contained no source at all |
| Error recovery | Three loops: per-task typecheck repair, full-gate repair, and a specification audit whose findings feed the same reviewer. Reviewer receives failing command output plus its own repair history, and an escalation block when attempts stop converging |
| Prompt design | Schema enforcement via Pydantic `output_type` on all three stages; consistent labelled sections; stack facts injected from template metadata rather than hardcoded |

## Primary spec — required

| Requirement | Status | Evidence |
| --- | --- | --- |
| Cars listed via Apollo from MSW `GetCars` | Met | `useCars.ts` calls `useQuery(GET_CARS)`; no component imports mock data |
| Search by model, case-insensitive | Met | `toLocaleLowerCase().includes(...)` in `App.tsx`; test *"filters models case-insensitively and shows an empty state"* |
| Empty state when nothing matches | Met | `CarList.tsx` renders a `role="status"` message; covered by the same test |
| Sort by year and make | Met | Test *"sorts by make and newest year"*; year is newest-first |
| Acceptable test coverage | Met | 11 tests over 5 files |
| Passes test suite and production build | Met | `tsc --noEmit` clean, `vite build` succeeds, 11/11 tests |

## Primary spec — optional

| Requirement | Status | Evidence |
| --- | --- | --- |
| `useCars()` hook | Met | `src/hooks/useCars.ts` owns both query and mutation |
| Responsive images by viewport | Met | `<picture>` with two `<source>` elements plus a desktop fallback |
| MUI cards showing make/model/year/color/image | Met | `CarCard.tsx` |
| Add Car form via `AddCar` mutation | Met | `AddCarForm` takes `onAddCar`; `useMutation(ADD_CAR)` lives in the hook, keeping GraphQL out of presentation |

## Generalization

`app-spec-variant.txt` deliberately inverts or replaces most of the primary
spec. The agent was given no hint that it differs. Nothing in the agent's
prompts mentions cars; stack facts come from the template's metadata.

| Variant requirement | Differs how | Status | Evidence |
| --- | --- | --- | --- |
| Search by **make** | Primary searched model | Met | `car.make.toLowerCase().includes(...)` |
| Sort by **color** | Did not exist before | Met | `useCarFilters.ts` color comparison |
| Year **oldest first** | Primary was newest first | Met | `a.year - b.year` — the inversion |
| Year filter composing with search | New | Met | Test *"composes make search with year filtering"* |
| `useCarFilters()` hook | New | Met | `src/hooks/useCarFilters.ts` |
| `GetCar` detail view | New | Met | `useCar.ts`, `CarDetail.tsx`; test *"opens details and returns to inventory"* |
| **No** Add Car form or mutation | Primary required it | Met | No `AddCarForm`, no `useMutation` anywhere in `src/` |

The plan itself differed: 8 tasks including `useCarFilters`, a detail view, and
navigation, versus 7 with an Add Car form. The year-sort inversion is the
clearest single signal — a memorising agent would have re-emitted `b.year - a.year`.

One residual: the boilerplate's own `ADD_CAR` gql document remains in
`queries.ts`, unused and unimported. The agent is instructed not to delete
files, and nothing references it. No mutation functionality was built.

## Known limitations

- **Runs are stochastic.** Both results above are single runs. Four earlier runs
  failed, each for a distinct reason since fixed; the repair budget can still be
  exhausted on a hard spec. `--max-repairs` raises the ceiling.
- **Not tested against a different boilerplate.** The design keeps stack
  knowledge in `agent-template.json` specifically so another template can be
  swapped in, but only this one has been exercised.
- **Cost scales with project size**, because the snapshot is resent per call.
  Scoping context per task is the main improvement left.
