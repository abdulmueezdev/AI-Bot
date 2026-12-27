# Task Examples (Todo App)

All examples come from one todo app PRD: FLOW-1 sign up / sign in, FLOW-2 create a todo, FLOW-3 complete a todo. Ledger rows: P-1 `DATABASE_URL`, P-3 test users. Real specs include every step needed, typically 3-10.

## Outline

```
TASK-1   setup     Verify prerequisites and sandbox tooling
M1: Core todos
  FLOW-1   TASK-2..5   (sign up, sign in, assembly, e2e)
  FLOW-2   Create a todo
    TASK-6   feature   User sees an empty todo list with a "New todo" CTA
    TASK-7   feature   User can create a todo from the dashboard
    TASK-8   feature   GET /api/todos returns the user's todos, newest first
    TASK-9   assembly  Wire FLOW-2: empty state → create → list, no mocks
    TASK-10  e2e       FLOW-2 e2e: create todo + server error path
  FLOW-3   TASK-11..14
Final
  TASK-15  e2e       Full app walkthrough
```

## `feature` (UI slice)

One capability through schema, API and UI, with unit, e2e and smoke tests.

```json
{
  "id": "TASK-7",
  "title": "User can create a todo from the dashboard",
  "category": "feature",
  "milestone": "M1",
  "flows": ["FLOW-2"],
  "description": "Covers FLOW-2 steps 1-4. Clicking 'New todo' opens CreateTodoModal; saving a valid title persists a todo owned by the current user and shows it at the top of the list with a 'Todo created' toast.",
  "acceptanceCriteria": [
    "todos table has id, owner_id, title (≤120 chars), due_date (nullable), completed (default false), created_at",
    "POST /api/todos with a valid title returns 201 and the created todo; empty title returns 400 with the standard error envelope",
    "Saving a valid title closes the modal, shows the todo at the top of the list and a 'Todo created' toast",
    "Empty title shows inline 'Title is required' and sends no request",
    "Double-clicking Save creates exactly one todo",
    "Unit tests cover the title validator and the POST handler",
    "Playwright happy-path spec e2e/create-todo.spec.ts passes",
    "agent-browser smoke test: console clean, screenshot saved to .agent/screenshots/TASK-7-1.png"
  ],
  "steps": [
    { "step": 1, "description": "Add todos table", "details": "Create a migration for todos per the PRD data model. owner_id references users.id with ON DELETE CASCADE. Run it.", "pass": false },
    { "step": 2, "description": "Add POST /api/todos", "details": "Validate with the shared zod schema (title required, ≤120). Insert with owner_id from the session. Return 201 + todo, or 400 with the standard error envelope.", "pass": false },
    { "step": 3, "description": "Build CreateTodoModal", "details": "src/components/todos/CreateTodoModal.tsx: title + optional due date. Disable Save and show a spinner while submitting. Inline validation error.", "pass": false },
    { "step": 4, "description": "Wire into the dashboard", "details": "'New todo' button opens the modal. On success, prepend the todo to the list and show the toast. On error, keep the modal open with input preserved.", "pass": false },
    { "step": 5, "description": "Unit tests", "details": "Test the title schema (empty, 120, 121 chars) and the handler (201, 400, owner_id from session).", "pass": false },
    { "step": 6, "description": "Happy-path e2e", "details": "e2e/create-todo.spec.ts: sign in as the seeded test user, create a todo, assert it appears in the list.", "pass": false },
    { "step": 7, "description": "Smoke test", "details": "agent-browser: open /dashboard, create a todo, confirm the toast and list item, check the console is clean, save .agent/screenshots/TASK-7-1.png.", "pass": false }
  ],
  "dependencies": ["TASK-1", "TASK-6"],
  "prerequisites": ["P-1", "P-3"],
  "estimatedComplexity": "medium",
  "technicalNotes": ["Reuse the error envelope from the PRD Conventions section; do not define a new one."]
}
```

## `feature` (non-UI slice)

Same shape; smoke-test by curling the endpoint (or running the CLI) instead of a browser.

```json
{
  "id": "TASK-8",
  "title": "GET /api/todos returns the user's todos, newest first",
  "category": "feature",
  "milestone": "M1",
  "flows": ["FLOW-2"],
  "description": "Covers FLOW-2 step 4 and the success end state (todo visible after reload). Returns the signed-in user's todos ordered by created_at desc. Other users' todos are never included. The dashboard list reads from this endpoint.",
  "acceptanceCriteria": [
    "Returns 200 with an array of the requesting user's todos, newest first",
    "Todos owned by other users are never included",
    "Unauthenticated request returns 401 with the standard error envelope",
    "Unit test covers ownership filtering and ordering",
    "Smoke test: curl with the test user's session returns the expected JSON"
  ],
  "steps": [
    { "step": 1, "description": "Add query", "details": "src/lib/todos/listTodos.ts: select by owner_id, order by created_at desc.", "pass": false },
    { "step": 2, "description": "Add route", "details": "GET /api/todos: require a session, return listTodos() as JSON.", "pass": false },
    { "step": 3, "description": "Unit test", "details": "Seed two users' todos; assert only the caller's rows return, newest first.", "pass": false },
    { "step": 4, "description": "Smoke test", "details": "curl -b <session cookie> http://localhost:3000/api/todos; check the status and that only the test user's rows appear. curl without a cookie returns 401.", "pass": false }
  ],
  "dependencies": ["TASK-7"],
  "prerequisites": ["P-1", "P-3"],
  "estimatedComplexity": "low"
}
```

## `assembly`

Wires a flow's slices together with no mocks and smoke-tests the whole flow.

```json
{
  "id": "TASK-9",
  "title": "Wire FLOW-2: empty state → create → list, no mocks",
  "category": "assembly",
  "milestone": "M1",
  "flows": ["FLOW-2"],
  "description": "Walk FLOW-2 from the entry point to the success end state with real data. Remove any stubs, fixtures or hard-coded data left by TASK-6..8. Fix every gap found.",
  "acceptanceCriteria": [
    "No mocked API calls, fixture data or TODO stubs remain in FLOW-2 code paths",
    "A fresh user sees the empty state, creates a todo, and still sees it after reload",
    "Error and loading states from the PRD flow render as specified",
    "agent-browser walk of the whole flow: console clean, screenshots .agent/screenshots/TASK-9-{n}.png per step",
    "Full Playwright suite passes"
  ],
  "steps": [
    { "step": 1, "description": "Find stubs", "details": "Search FLOW-2 files for mock data, hard-coded arrays and placeholder handlers; replace them with real calls.", "pass": false },
    { "step": 2, "description": "Walk the flow", "details": "agent-browser: sign in as a fresh test user, check the empty state, create a todo, reload, confirm persistence. Screenshot each step.", "pass": false },
    { "step": 3, "description": "Check states", "details": "Trigger validation and server errors (submit an invalid payload; stub a network failure with page.route in a throwaway script) and confirm the PRD-specified states.", "pass": false },
    { "step": 4, "description": "Run full suite", "details": "Run the full Playwright suite and unit tests; fix any failures.", "pass": false }
  ],
  "dependencies": ["TASK-6", "TASK-7", "TASK-8"],
  "prerequisites": ["P-1", "P-3"],
  "estimatedComplexity": "medium"
}
```

## `e2e`

```json
{
  "id": "TASK-10",
  "title": "FLOW-2 e2e: create todo + server error path",
  "category": "e2e",
  "milestone": "M1",
  "flows": ["FLOW-2"],
  "description": "Playwright spec covering the FLOW-2 happy path and one key error path.",
  "acceptanceCriteria": [
    "e2e/flow-2.spec.ts covers: empty state → create → persists after reload",
    "Error path: a mocked 500 on POST /api/todos shows the error toast and keeps the modal open with input preserved",
    "Spec uses role/label selectors, no fixed timeouts",
    "Full Playwright suite passes"
  ],
  "steps": [
    { "step": 1, "description": "Write happy path", "details": "Sign in as the seeded user, assert the empty state, create a todo, reload, assert it is listed.", "pass": false },
    { "step": 2, "description": "Write error path", "details": "Use page.route to return 500 for POST /api/todos; assert the toast text and preserved input.", "pass": false },
    { "step": 3, "description": "Run full suite", "details": "Run all Playwright specs; all must pass.", "pass": false }
  ],
  "dependencies": ["TASK-9"],
  "prerequisites": ["P-3"],
  "estimatedComplexity": "low"
}
```

## Final walkthrough

The last task is an `e2e` task titled "Full app walkthrough". `flows` lists every FLOW-n. It follows the PRD app map end to end (sign up → create → complete → sign out → sign in → data persists). It is verified by an agent-browser walk with screenshots and a Playwright spec, and the full suite must pass. It depends on every flow's `e2e` task.
