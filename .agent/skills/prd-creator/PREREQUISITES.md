# Prerequisite Ledger

Everything the implementation needs to run and be tested must be identified up front, written to `PROJECT_ROOT/.agent/prd/PREREQUISITES.md`, and approved by the user. Ralph runs unattended in a sandbox; a missing key or test user discovered mid-loop wastes iterations and ends in `BLOCKED`.

## What to Probe

**Required tier** (blocks task generation until resolved):

- **Accounts and keys:** third-party service accounts, API keys, CLIs and SDK access, and the docs links for each
- **OAuth apps:** provider app registrations, client IDs, and redirect URLs for `http://localhost:<port>`
- **Test users:** one per role, with permissions and how to create or seed them (never passwords in files)
- **Payments and messaging:** payment provider test mode, email or SMS provider sandbox
- **Data:** database reachable from the sandbox, migrations, seed data
- **Infra:** runtime version (Node, Python…), dev server command and port, required MCP servers and their auth status
- **Environment:** every env var name, what it's for, and that it is filled in `.env.local`

**Optional tier** (nice to have, never blocks). Ask only when there is UI:

- Design files or Figma access, brand assets (logo, colors, fonts), copy and sample content, legal text

If something is optional, the PRD must state the default the agent uses without it (e.g. "placeholder logo, system font stack").

## File Format

```markdown
# Prerequisites

| ID | Item | Why needed | Tier | Owner | How to verify | Status | Approved |
|----|------|------------|------|-------|---------------|--------|----------|
| P-1 | `DATABASE_URL` in `.env.local` | Postgres for todos | required | user | `psql "$DATABASE_URL" -c 'select 1'` | provided | 2026-01-10 |
| P-2 | Stripe test-mode keys | Checkout (FLOW-5) | required | user | `stripe balance retrieve` | approved-gap | 2026-01-10 |
| P-3 | Test user per role (admin, member) | Smoke + e2e of FLOW-1..4 | required | agent | seed script `npm run seed` (set up by TASK-2) | planned | 2026-01-10 |
| P-4 | Brand logo SVG | Header | optional | user | file exists at `public/logo.svg` | needed | |

## Gaps
- P-2: user approved proceeding without Stripe; checkout tasks are deferred to Backlog until provided.
```

- **Status:** `needed` → `provided` (verified or confirmed by the user), `planned` (agent-owned; the row names the TASK that sets it up), or `approved-gap` (the user explicitly accepted proceeding without it; record the consequence under Gaps).
- **Approved:** the date the user confirmed the row.
- **Owner:** who must act. `user` rows need the user; `agent` rows are things TASK-1 or a task can set up itself.

## Approval Flow

1. Draft the ledger from repo exploration and the interview.
2. Present required rows in batches of up to 4 via `AskUserQuestion`. Per row, the options are: "I've provided it", "Help me set it up" (guide the user, then ask again), "Proceed without it (approved gap)", "Not needed" (remove the row). Agent-owned rows are confirmed as `planned` with the task that sets them up.
3. Ask once about the optional tier as a group.
4. Update statuses and dates. Repeat until no required row is `needed`.

**Gate:** do not write the executive summary or generate tasks while any required row is `needed`. `provided`, `planned` and `approved-gap` all satisfy the gate.

Prerequisites discovered after the gate (competitive research, review pass, task generation) go back through this approval flow before tasks are written.

## Rules

- Never write real secret values to the ledger, PRD, tasks, logs, chat, or `.env.local`. Use placeholders (`TODO_FILL_MANUALLY`) and tell the user to fill real values themselves.
- The PRD's Prerequisites section links to this file instead of duplicating it.
- TASK-1 re-verifies every user-owned row inside the sandbox and confirms each agent-owned row maps to a task. Tasks list the ledger IDs they depend on in `prerequisites`.
- Tasks that need an `approved-gap` row go to the PRD Backlog, unless the PRD defines a stub default for the gap.
