---
name: prd-creator
description: Guides creation of comprehensive Product Requirement Documents (PRDs) for software projects through structured questioning and validation, then generates implementation task lists in JSON format. Use when users want to document a software idea, create specifications for development, plan a new application feature/bug, or break down requirements into actionable tasks. Transforms ideas into implementation-ready documents with verifiable pass criteria.
license: MIT
metadata:
  author: pageai
  version: '2.0.0'
  tags: prd, product requirements, software development, documentation, task generation
  website: https://pageai.pro/blog/long-running-ai-coding-agents-ralph-loop#step-2-write-your-requirements
---

# PRD Creation Assistant

Turn a rough software idea into an approved PRD, a prerequisite ledger, and a list of vertical-slice tasks that Ralph can build unattended.

## Overview

This skill helps beginner-level developers. The input is usually an incomplete description. Understand the intent, think about the larger architecture, and fill the gaps through questioning, never by guessing.

Every stage ends at an approval gate.

**PRD — [PRD.md](PRD.md) steps 1-9**
1. **Classify** the project type (analyze the codebase first when extending one)
2. **Requirement summary** → user confirms scope
3. **Interview** → features, detailed user flows (`FLOW-n`), stack, data, auth, integrations
4. **Prerequisite ledger** → user approves every required row (hard gate)
5. **Executive summary** → user confirms
6. **Competitive research** (commercial apps only)
7. **Draft PRD**
8. **Review pass** → apply fixes, show a short change list
9. **Approval** → user approves the PRD

**Tasks — [JSON.md](JSON.md) steps 1-6**
1. **Outline** → 2. **Steer** (≤4 questions) → 3. **Diff** → user confirms → 4. **Write specs** sequentially → 5. Move deferred items to the Backlog → 6. Present

**Then** write SUMMARY.md.

## Reference Files

| File | Covers |
|---|---|
| [PRD.md](PRD.md) | PRD steps 1-9: classify, summary, interview, ledger gate, executive summary, research, PRD sections, review pass, approval |
| [FLOWS.md](FLOWS.md) | How to specify `FLOW-n` user flows: steps, states, Mermaid diagrams, app map |
| [PREREQUISITES.md](PREREQUISITES.md) | The `.agent/prd/PREREQUISITES.md` ledger format, `P-n` IDs and approval flow |
| [JSON.md](JSON.md) | Task steps 1-6: outline → steer → diff → specs, vertical-slice task shapes, index and spec schemas, TASK-1 |
| [EXAMPLES.md](EXAMPLES.md) | Complete todo-app task examples: feature, non-UI, assembly, e2e |

## Outputs

- `PROJECT_ROOT/.agent/prd/PRD.md` — the PRD, with flows, milestones and a Backlog section
- `PROJECT_ROOT/.agent/prd/PREREQUISITES.md` — the approved prerequisite ledger
- `PROJECT_ROOT/.env.local` — placeholder values only
- `PROJECT_ROOT/.agent/tasks.json` — the task index; array order = priority
- `PROJECT_ROOT/.agent/tasks/TASK-${ID}.json` — one spec per task
- `PROJECT_ROOT/.agent/prd/SUMMARY.md` — short project overview the loop reads every iteration

### SUMMARY.md

Write it after the tasks are approved. Short and concise:
- An overall description of the project
- The main features
- Key user flows
- A short list of key requirements

## Quick Start

**Create a PRD:**
1. Read [PRD.md](PRD.md), [FLOWS.md](FLOWS.md) and [PREREQUISITES.md](PREREQUISITES.md)
2. Run PRD.md steps 1-9 with their approval gates
3. Ask: "Your PRD is complete. Shall I generate the implementation tasks?"

**Generate tasks for an existing PRD:**
1. Read [JSON.md](JSON.md), the PRD and the ledger. Stop if any required ledger row is `needed`
2. Show the outline, steer, show the diff, and get confirmation
3. Write `tasks.json` and the specs, starting with `TASK-1`
4. Write or update SUMMARY.md

**Both:** complete the PRD flow first, then the task flow, then SUMMARY.md.

**Update the PRD:**
1. Read [PRD.md](PRD.md) and the existing PRD
2. Update it. New or changed flows follow [FLOWS.md](FLOWS.md); new prerequisites go through the ledger gate
3. Run the review pass on the changed sections
4. Update SUMMARY.md if needed, then ask whether to generate tasks for the changes

**Update the tasks:**
1. Read [JSON.md](JSON.md), `tasks.json` and the PRD
2. Run the outline → steer → diff step for **new** tasks only. Offer to promote PRD Backlog items into tasks
3. Append the approved tasks (never edit or remove existing ones unless the user asks), with per-flow `assembly` and `e2e` tasks for new flows
4. Remove promoted items from the PRD Backlog

**Update both:** update the PRD first, then the tasks, then SUMMARY.md.

## After Completion

Ensure these files exist:
- `PROJECT_ROOT/.agent/prd/PRD.md`
- `PROJECT_ROOT/.agent/prd/PREREQUISITES.md`
- `PROJECT_ROOT/.agent/prd/SUMMARY.md`
- `PROJECT_ROOT/.agent/tasks.json`

If any is missing, warn the user and ask whether to create it.

## Important Constraints

- Do not generate code; focus on documentation and task specification
- Use AskUserQuestion: big decisions one at a time with a recommendation, small facts batched up to 4 per call
- Never write real secret values to the PRD, ledger, tasks, chat, logs, or `.env.local`; use placeholders and tell the user to fill real values manually
- Never skip a gate: no executive summary before the ledger passes, no task files before the outline is confirmed
- Tasks are vertical slices; every flow gets an `assembly` and an `e2e` task; a full app walkthrough closes the list
- Always initialize tasks with `"passes": false`
- Use available tools: AskUserQuestion, WebSearch, Sequential Thinking, Read
