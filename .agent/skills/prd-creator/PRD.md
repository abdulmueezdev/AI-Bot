# PRD Creation Through Structured Questioning

Help beginner-level developers turn software ideas into an implementation-ready `PRD.md` that an AI agent can execute without guessing.

## Core Principles

1. **No ambiguity.** Every contradiction in the PRD becomes a bug in the implementation.
2. **Canonical sources.** Each concern (schema, API shape, error format, naming, env vars) has ONE section. Other sections reference it, never redefine it.
3. **Defaults are decisions.** Every open question gets a working default, so the executing agent never blocks.
4. **Flows first.** Features exist to serve user flows. Specify the flows in detail; tasks trace back to them.
5. **Right-size.** A small feature PRD is short. Length is a side effect of completeness, not a target.
6. **Approval at every gate.** The user approves the summary, prerequisites, executive summary and final PRD before moving on.

## Progress Checklist

Copy and track:

```
PRD Progress:
- [ ] Step 1: Classify project type (+ analyze codebase if extending)
- [ ] Step 2: Requirement summary → user confirms scope
- [ ] Step 3: Interview (features, flows, stack, data, auth, integrations)
- [ ] Step 4: Prerequisite ledger → user approves every required row
- [ ] Step 5: Executive summary → user confirms
- [ ] Step 6: Competitive research (commercial apps only)
- [ ] Step 7: Draft PRD
- [ ] Step 8: Review pass → apply fixes → show change list
- [ ] Step 9: User approves final PRD
```

## Step 1: Classify

Pick the project type. It decides which sections matter.

| Project type | Emphasis |
|---|---|
| New full-stack product | All sections |
| Backend service / API | API, schema, security; minimal UI |
| Frontend / UI app | Flows, components, state, design system; schema may be omitted |
| Feature on existing product | **Analyze the codebase first.** Reference existing conventions instead of restating them; specify only the delta |
| Refactor / migration | Schema diffs, migration + rollback plan, test matrix |
| Internal tool / CLI | Commands, flags, exit codes, config, distribution; no UI sections |
| Library / SDK | Public API surface, types, examples, semver |
| Integration / connector | External contract, errors, retries, rate limits |

**Extending an existing codebase?** Before asking anything, read: stack in use, folder structure and naming, data access/validation/error patterns, schema, API conventions, test setup, build scripts. The PRD must extend these, never contradict them.

## Step 2: Requirement Summary

Write a terse summary and ask the user to confirm scope:

```markdown
## Requirement Summary
- Type: <project type>
- Scope: <one paragraph>
- Key dimensions: <users/roles, entities, auth, integrations, platform, quality bar>
- Existing context: <if extending — what's already there>
- Open questions: <only ones that genuinely need answers>
```

## Step 3: Interview

**Questioning rules (hybrid):**
- **Big decisions one at a time** — stack, core flows, auth model, data ownership, scope cuts. Walk down each branch of the design tree, resolving dependencies between decisions one by one. Give your recommended answer for each.
- **Small facts batched** — confirmations, naming, minor preferences. Up to 4 questions per `AskUserQuestion` call.
- If a question can be answered by exploring the codebase, explore instead of asking.
- 3-4 options per question with trade-offs; mark the recommended one with "(Recommended)".
- Plain, friendly language. Track assumptions — they go in the PRD.

**Topics to cover:**
1. Core features and the problem they solve
2. Target audience, users and roles
3. Platform (web, mobile, desktop, CLI)
4. **User flows** — see [FLOWS.md](FLOWS.md). This is the most important topic; dig into every step, state and error.
5. UI/UX concepts (and wireframes if provided — see Wireframe Analysis)
6. Data storage, entities and ownership
7. Authentication, authorization and security
8. Third-party integrations
9. Accessibility and performance — ask via `AskUserQuestion`; only include tasks if the user wants them
10. Competitive landscape (commercial apps)

**Technology discussions:** offer 3-4 options with pros/cons and a recommendation. Stay conceptual. Respect user preferences. Proactively suggest technologies the idea requires.

## Step 4: Prerequisite Ledger (hard gate)

Build `PROJECT_ROOT/.agent/prd/PREREQUISITES.md` following [PREREQUISITES.md](PREREQUISITES.md).

- Explore the repo first (`.env*`, configs, dependencies, DB clients, migrations, SDK imports, auth routes, README, seed data).
- Every **required** row must be confirmed with the user via `AskUserQuestion` and end as `provided`, `planned` (agent-owned, set up by a named task) or `approved-gap`.
- **Optional** rows (assets, content) are listed and asked about once, but never block.
- Create/update `PROJECT_ROOT/.env.local` with placeholder values only (`TODO_FILL_MANUALLY`). Preserve existing values. Never write real secrets anywhere.

Do not proceed to Step 5 until the gate passes.

## Step 5: Executive Summary

Before writing the full PRD:
1. Summarize in 2-3 paragraphs: problem, target users, value proposition, key features, key flows.
2. List the main assumptions.
3. Ask: "Does this capture your vision? Should I proceed with the full PRD?"
4. **Only continue after confirmation.**

## Step 6: Competitive Research

Commercial apps only. Use WebSearch to find similar products and differentiators. For each differentiator, ask via `AskUserQuestion` whether to include it.

## Step 7: Draft PRD

Use the sections that fit the project type. Add project-specific sections freely (Design System, Migration Plan, Telemetry…). Drop what doesn't apply.

| Section | Include when |
|---|---|
| Overview, objectives, success criteria | Always |
| Target audience & roles | Multi-user products |
| Competitive landscape | Commercial apps |
| Tech stack & architecture | New projects; for extensions: "follow `<paths>`" |
| Conventions | Most projects — the canonical home for naming, paths, error envelope, pagination, IDs, validation |
| **Key user flows** ([FLOWS.md](FLOWS.md)) | Always |
| Core features (each with acceptance criteria, linked to `FLOW-n`) | Always |
| Data model (fields, types, constraints, relations) | Persistence involved |
| API / interface design | Any service interface (HTTP, RPC, CLI, library) |
| UI design principles | UI exists |
| Security, privacy, compliance | Always — even "no auth" deserves a sentence |
| Prerequisites | Always — **link** to `PREREQUISITES.md`, don't duplicate it |
| Milestones (IDs `M1`, `M2`…, each with testable exit criteria; tasks reference them in `milestone`) | Multi-step builds |
| Backlog / Deferred | Always — deferred features and differentiators live here, not in tasks |
| Assumptions & dependencies | Always |

Requirement IDs: track each requirement as `TASK-${ID}`. `TASK-1` is reserved for prerequisite verification; start at `TASK-2`.

Handoff quality:
- Acceptance criteria per feature, verifiable yes/no
- Terminology that maps to code components
- Data models with explicit field names, types, relationships
- Pseudocode for complex logic; links to relevant docs
- Implementation details without prescriptive code

Save as `PROJECT_ROOT/.agent/prd/PRD.md`. Be concise; sacrifice grammar for concision.

## Step 8: Review Pass

Review the draft as an architect would. Optionally delegate to **one** reviewer subagent with a different perspective (security + QA for full-stack, UX + a11y for frontend, DX for libraries, operator for internal tools). Produce:

```markdown
# Review Report
## CRITICAL — will cause build failures or major rework
## HIGH — will cause confusion or significant rework
## MEDIUM / LOW
## Contradictions
| # | Topic | Section A says | Section B says | Resolution |
```

Reconcile these cross-cutting categories — pick one answer each and enforce it everywhere:
path/endpoint style · response and error envelope · pagination · naming · soft vs hard delete · ID generation · migration tooling · validation library · configurable vs fixed enums.

Also check: every flow step maps to a feature, every feature maps to a flow, every env var is in the ledger, every milestone has exit criteria, no `TBD`/`TODO` survives.

Apply all fixes, then show the user a short change list (not the whole report). Any new prerequisite found here goes back through ledger approval first.

## Step 9: Approval

Ask specific questions about sections rather than "any feedback?". Iterate until approved. Then ask: "Your PRD is complete. Shall I generate the implementation tasks? See [JSON.md](JSON.md)."

## Wireframe Analysis

When users provide wireframes or mockups:
1. View images with the Read tool.
2. Per screen: components, interactions, state changes, navigation, data sources.
3. Ask: "What happens when the user clicks [element]?", "Where does [data] come from?", "What error states exist?"
4. Feed findings into the flows (screens per step) and UI design principles.

## Quality Markers

Before saving the final PRD:

- [ ] Project type classified; existing conventions respected when extending
- [ ] Every key flow specified per [FLOWS.md](FLOWS.md), with a Mermaid diagram and an app map
- [ ] Every feature has verifiable acceptance criteria and links to at least one `FLOW-n`
- [ ] Each concern has a single canonical section; no contradictions remain
- [ ] Every open question has a default; no `TBD`, `TODO` or "figure out later"
- [ ] `PREREQUISITES.md` gate passed; `.env.local` holds placeholders only
- [ ] Every milestone has testable exit criteria
- [ ] Deferred items are in Backlog
- [ ] Depth matches the request — not bloated, not skeletal
- [ ] Saved to `PROJECT_ROOT/.agent/prd/PRD.md`

## Anti-Patterns

| Anti-pattern | Why it hurts |
|---|---|
| Drafting before the requirement summary is confirmed | Context drifts mid-draft |
| Writing a feature PRD without reading the codebase | Contradicts shipped code |
| Redefining shapes (errors, pagination) per section | Guarantees contradictions |
| Flows as one-liners ("user signs up") | Agent invents steps, states and errors |
| Letting `TBD` survive | The executor guesses, badly |
| Forcing every section onto every project | Bloat and irrelevance |
| Long strings of trivial one-at-a-time questions | Wastes the user's time — batch small facts |
| Vague review feedback ("improve security") | Can't be applied |
