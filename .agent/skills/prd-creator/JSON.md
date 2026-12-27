# Implementation Task Generation

Turn the approved PRD into small, verifiable tasks that build the product as **vertical slices**: each task delivers one user-visible capability through every layer it touches, tested end to end. Nothing is built in isolation and left unwired.

## When to Use

After the PRD is approved, ask: "Your PRD is complete. Shall I generate the implementation tasks?" Proceed only after confirmation.

**Gate:** do not generate tasks while any required row in `PROJECT_ROOT/.agent/prd/PREREQUISITES.md` is `needed` (`provided`, `planned` and `approved-gap` pass). Prerequisites discovered while generating go back through ledger approval first. See [PREREQUISITES.md](PREREQUISITES.md).

## Progress Checklist

```
Task Generation Progress:
- [ ] Read PRD.md, PREREQUISITES.md and the codebase
- [ ] Step 1: Show compact outline
- [ ] Step 2: Steer — one AskUserQuestion call (≤4 questions)
- [ ] Step 3: Apply answers → show 1-screen diff → user confirms
- [ ] Step 4: Write tasks.json + TASK-${ID}.json specs, sequentially
- [ ] Step 5: Move deferred items to the PRD Backlog
- [ ] Step 6: Present the final list
```

If anything in the PRD is unclear, ask before outlining. Big decisions one at a time with a recommendation; small facts batched (up to 4 per `AskUserQuestion`). If the codebase can answer it, explore instead of asking.

## Approval Flow (outline → steer → diff → specs)

Do not write any task files until the user approves the outline.

### Step 1: Outline

Show a compact outline, grouped by milestone, then flow, with one line per task and counts:

```
M1: Core todos (exit: user can sign up, add and complete todos)   12 tasks
  TASK-1  setup     Verify prerequisites and sandbox tooling
  FLOW-1  Sign up / sign in
    TASK-2  feature   User can sign up with email and password
    TASK-3  feature   User can sign in and is redirected to /dashboard
    TASK-4  assembly  Wire sign-up → sign-in → dashboard
    TASK-5  e2e       FLOW-1 e2e: happy path + wrong password
  FLOW-2  Create a todo
    TASK-6  feature   User sees an empty todo list with CTA
    ...
M2: Collaboration                                                   9 tasks
  FLOW-4  Invite a collaborator
    ...
Final
  TASK-22 e2e       Full app walkthrough
Total: 22 tasks · 4 flows · Backlog candidates: 2
```

### Step 2: Steer

Ask **one** `AskUserQuestion` call with up to 4 questions. Mark the recommended option with "(Recommended)":

1. **Flow priority** — which flow ships first (order of FLOW-n after TASK-1)
2. **Scope** — MVP (core flows only) / MVP+ (core + key secondary flows) / Full PRD
3. **Granularity** — finer (~5 min slices) / standard (~10 min) / coarser (~20 min)
4. **Defer** — which features or flows move to the PRD Backlog

Skip a question when the answer is obvious from the PRD.

### Step 3: Diff

Apply the answers and show a 1-screen diff: tasks added, removed, reordered, deferred, and the new totals. Ask for confirmation. Iterate until confirmed.

### Step 4: Write Files

Write `tasks.json` and every spec only after confirmation. Then move deferred items into the PRD's **Backlog / Deferred** section (Step 5) and present the list (Step 6).

## Task Shapes

A task is a **thin vertical slice**: one user-visible capability, through every layer it needs (schema, API, UI), plus its tests, completable in about 10 minutes.

| Category | Purpose |
|---|---|
| `setup` | TASK-1 prerequisite verification; additional setup only when the PRD requires it |
| `feature` | A vertical slice: one capability end to end (schema + API + UI + tests) |
| `assembly` | Wire a flow's slices together with no mocks; smoke-test the whole flow |
| `e2e` | Playwright spec for a flow: happy path plus one key error path |
| `integration` | Third-party service wired into a real slice (payments, email, OAuth) |
| `security` | Cross-cutting enforcement (authz, rate limits, headers) verified against real slices |
| `docs` | User or API documentation |

Rules:
- **Slice, don't layer.** "User can create a todo" (table + endpoint + form + test) is one task. "Create todos table", "Create POST /api/todos", "Build form" as three tasks is wrong.
- **Foundation tasks only when no slice can absorb them** (e.g. a shared layout every flow needs on day one). Prefer letting the first slice that needs a thing create it.
- **Only `assembly` and `e2e` tasks may be test-centric.** Every other task ships behavior with its tests.

## Mandatory Emission Order

1. `TASK-1` — prerequisite verification (always first). If no app exists yet, follow it with a `setup` scaffold task
2. For each milestone (`M1`, `M2`…), in order:
   - for each of its flows, in priority order:
     - the flow's `feature` slices (plus any `integration`/`security` tasks it needs)
     - one `assembly` task: wire the slices with no mocks, smoke-test the whole flow
     - one `e2e` task: happy path plus one key error path
   - the milestone's `docs` tasks, if any
3. After the last milestone, one final `e2e` task: **full app walkthrough** across every flow via the app map

**Array order = priority.** The loop picks the first `passes: false` task whose dependencies all pass. Deferred items go to the PRD Backlog, never into `tasks.json`.

## Testing Built Into Every Slice

Every `feature`, `integration` and `security` spec must include acceptance criteria and steps for:

- **Unit test** for the new logic
- **UI slices:** a minimal happy-path Playwright e2e spec, plus an agent-browser smoke test: open the touched page, exercise the change, console clean, screenshot to `.agent/screenshots/TASK-${ID}-{n}.png`
- **Non-UI slices:** a smoke test by running the CLI or curling the API and checking the output

`assembly` tasks smoke-test the whole flow and run the full Playwright suite. `e2e` tasks run the full Playwright suite.

## Root Index: `tasks.json`

```json:PROJECT_ROOT/.agent/tasks.json
[
  {
    "id": "TASK-2",
    "title": "User can sign up with email and password",
    "category": "feature",
    "milestone": "M1",
    "flows": ["FLOW-1"],
    "dependencies": ["TASK-1"],
    "specFilePath": ".agent/tasks/TASK-2.json",
    "passes": false
  }
]
```

| Field | Description |
|---|---|
| `id` | `TASK-${ID}`; use the PRD's IDs. `TASK-1` is reserved for prerequisites |
| `title` | One-line outcome, phrased as user-visible behavior where possible |
| `category` | One of the categories above |
| `milestone` | PRD milestone ID (`M1`, `M2`…) |
| `flows` | `FLOW-n` IDs this task serves (`[]` for TASK-1 and docs) |
| `dependencies` | Same as the spec's `dependencies`, so the loop can pick a task without opening every spec |
| `specFilePath` | `.agent/tasks/TASK-${ID}.json` |
| `passes` | Always `false` at generation |

## Spec File: `tasks/TASK-${ID}.json`

```json:PROJECT_ROOT/.agent/tasks/TASK-${ID}.json
{
  "id": "TASK-${ID}",
  "title": "Same as tasks.json",
  "category": "feature",
  "milestone": "M1",
  "flows": ["FLOW-2"],
  "description": "Expected behavior, the flow steps it covers, and output",
  "acceptanceCriteria": ["Specific, verifiable yes/no conditions"],
  "steps": [
    { "step": 1, "description": "What to do", "details": "How: files, functions, commands", "pass": false }
  ],
  "dependencies": ["TASK-1"],
  "prerequisites": ["P-1"],
  "estimatedComplexity": "medium",
  "technicalNotes": ["Gotchas, constraints, doc links"]
}
```

Required: `id`, `title`, `category`, `flows`, `description`, `acceptanceCriteria`, `steps`.
Optional: `milestone`, `dependencies` (task IDs that must pass first), `prerequisites` (ledger IDs `P-n` from PREREQUISITES.md the task needs), `estimatedComplexity` (`low` | `medium` | `high` | `very high`), `technicalNotes`.

Each step: `step` (number), `description` (what), `details` (how), `pass` (always `false`).

**Acceptance criteria** are specific and verifiable: "Empty title shows inline 'Title is required'", never "validation works".
**Steps** are sequential, atomic and detailed: name files, functions, commands. Typically 3-10 per task; never truncate to fit a pattern.

See [EXAMPLES.md](EXAMPLES.md) for complete `feature`, `assembly`, `e2e` and non-UI examples.

## Mandatory First Task: TASK-1

`TASK-1` verifies, inside the sandbox, that the build can start. Every task that needs a prerequisite depends on `TASK-1`. It verifies **user-owned** ledger rows and confirms each **agent-owned** (`planned`) row names the task that sets it up. Its `prerequisites` lists every user-owned ledger ID except `approved-gap` rows.

If no app exists yet, TASK-1 skips the dev-server/CLI checks and a `setup` scaffold task (TASK-2) creates the app and runs them instead.

**UI project** — acceptance criteria and steps (adapt names to the PRD):

```json:PROJECT_ROOT/.agent/tasks/TASK-1.json
{
  "id": "TASK-1",
  "title": "Verify prerequisites and sandbox tooling",
  "category": "setup",
  "milestone": "M1",
  "flows": [],
  "description": "Re-verify user-owned PREREQUISITES.md rows inside the sandbox, confirm agent-browser and Playwright work against the dev server, and seed STRUCTURE.md from the real repo.",
  "acceptanceCriteria": [
    "Every user-owned required row in .agent/prd/PREREQUISITES.md passes its 'How to verify' check, or is an approved-gap",
    "Every agent-owned row is `planned` and names an existing task",
    ".env.local has every env var name from the ledger; no real secret is written to any tracked file, log or chat",
    "Dev server boots on the configured port with a clean console",
    "agent-browser opens the dev server and saves .agent/screenshots/TASK-1-1.png",
    "Playwright runs a trivial spec against the dev server and passes",
    ".agent/STRUCTURE.md lists the real top-level directories, one short line each"
  ],
  "steps": [
    { "step": 1, "description": "Read the ledger", "details": "Open .agent/prd/PREREQUISITES.md. List every row with its owner, tier, status and verify command.", "pass": false },
    { "step": 2, "description": "Verify env var names", "details": "Confirm .env.local contains every env var name from the ledger. Add missing names as TODO_FILL_MANUALLY. Never print values.", "pass": false },
    { "step": 3, "description": "Check user-owned rows", "details": "Run each user-owned required row's 'How to verify' command (read-only). A failing row that is not an approved-gap → BLOCKED with the row ID.", "pass": false },
    { "step": 4, "description": "Check agent-owned rows", "details": "Confirm each agent-owned row is `planned` and the task it names exists in tasks.json.", "pass": false },
    { "step": 5, "description": "Boot the dev server", "details": "Start the dev server in the background and confirm it responds on the configured port.", "pass": false },
    { "step": 6, "description": "Verify agent-browser", "details": "Open the dev server URL, check the console, save .agent/screenshots/TASK-1-1.png.", "pass": false },
    { "step": 7, "description": "Verify Playwright", "details": "Run a trivial spec that loads the home page; it must pass.", "pass": false },
    { "step": 8, "description": "Seed STRUCTURE.md", "details": "Replace the template entries in .agent/STRUCTURE.md with the real top-level directories, one short 'what it is' line each.", "pass": false }
  ],
  "dependencies": [],
  "prerequisites": ["<every user-owned ledger ID except approved-gap rows>"],
  "estimatedComplexity": "low",
  "technicalNotes": [
    "Gates implementation: if no smoke option can open the app for environmental reasons, output BLOCKED.",
    "Secrets stay local; never commit or copy them into PRD or task files."
  ]
}
```

**Non-UI project** (CLI, API, library): same ledger and STRUCTURE.md steps. Replace steps 5-7 with: run the CLI (`--help` or a trivial command), run the test runner on an empty or trivial test, and for APIs boot the server and `curl` a health endpoint. Acceptance criteria change to match.

## Rules

- Cover the whole approved scope. A typical app is 30-150 tasks; size comes from the PRD, not a target.
- Every task traces to at least one `FLOW-n` (except TASK-1 and docs). Every flow step is covered by a slice.
- Every task that needs a ledger row lists it in `prerequisites`.
- A task that needs an `approved-gap` row goes to the PRD Backlog, unless the PRD defines a stub default for the gap.
- Initialize every `passes` and step `pass` to `false`. Never mark anything complete during generation.
- Never silently drop PRD scope. Cuts go to the PRD Backlog with the user's approval.

**Output sequentially.** Write tasks one by one so the user can review each. Each task object starts with `"id": "TASK-${ID}"`.
*DO NOT* output in parallel.
*DO NOT* use background agents.
*DO NOT* use subagents.

## After Generation

Present: "I've generated [N] tasks across [M] flows and [K] milestones, saved in `.agent/tasks.json`. Ralph works through them in array order, each slice shipping working, tested behavior. [D] items moved to the PRD Backlog. Want any adjustments, or shall I write the project summary?"
