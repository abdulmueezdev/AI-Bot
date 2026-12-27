# Specifying User Flows

Flows are the backbone of the PRD. Tasks are generated per flow, and every flow ends with an assembly task and an end-to-end test. A vague flow produces a vague, disconnected build.

## Interview Prompts

- "Walk me through what a user does from opening the app to completing their main goal."
- "Where does the user enter this flow? Which screen, link, or command?"
- "What does the user see after each action? What changes in the data?"
- "What if it fails? Empty data, invalid input, network error, no permission?"
- "Where does the user go next? Which flow does this hand off to?"

## Flow Format

Give each flow an ID (`FLOW-1`, `FLOW-2`…) and specify:

```markdown
### FLOW-2: Create a todo

- **Actor / role:** signed-in user
- **Entry point:** "New todo" button on /dashboard
- **Preconditions:** FLOW-1 completed (user signed in)

**Steps**
1. User clicks "New todo" → modal opens (`/dashboard`, `CreateTodoModal`)
2. User enters title (required, ≤120 chars) and optional due date
3. User clicks "Save" → `POST /api/todos` → row inserted in `todos` (owner_id = current user)
4. Modal closes → new todo appears at the top of the list, toast "Todo created"

**Success end state:** todo persisted and visible in the list after reload

**States**
- Empty: list shows "No todos yet" + "New todo" CTA
- Loading: Save button shows spinner and is disabled
- Error — validation: inline "Title is required"
- Error — server/network: toast "Couldn't save. Try again"; modal stays open with input preserved
- Edge: double-click Save creates exactly one todo

**Hands off to:** FLOW-3 (complete a todo)
```

Add a Mermaid diagram per flow:

```mermaid
flowchart LR
  A[/dashboard/] -->|New todo| B[CreateTodoModal]
  B -->|Save valid| C[POST /api/todos]
  C -->|201| D[List updated + toast]
  C -->|error| E[Toast error, modal open]
  B -->|Save invalid| F[Inline validation]
```

## App Map

After all flows, add one diagram that shows how the flows connect: navigation and data handoffs.

```mermaid
flowchart LR
  F1[FLOW-1 Sign up / in] --> F2[FLOW-2 Create todo]
  F2 --> F3[FLOW-3 Complete todo]
  F1 --> F4[FLOW-4 Invite collaborator]
  F4 --> F2
```

## Non-UI Projects

For CLIs, APIs and libraries, a flow is a usage scenario. Steps are commands, requests or calls with their inputs and outputs. States are exit codes, HTTP statuses or thrown errors.

## Checklist

- [ ] Every core feature appears in at least one flow
- [ ] Every flow has an entry point, numbered steps, a success end state, error, empty and edge states, and handoffs
- [ ] Each step names the screen or endpoint and the data read or written
- [ ] One Mermaid diagram per flow, plus the app map
- [ ] Flow IDs are stable; tasks reference them later
