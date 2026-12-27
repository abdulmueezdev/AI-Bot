# CTO Orchestrator Playbook: Directing Codex with Ralph Loop, Ponytail & Graphify

> **Audience**: External AI CTOs, Architects, and Orchestrator Agents (e.g., Gemini, Claude, ChatGPT) generating plans, PRDs, and execution prompts for a human developer.  
> **Target Execution Agent**: OpenAI Codex CLI / Codex Desktop App (`codex`)  
> **Autonomy & Sandbox Layer**: Ralph Loop (`@pageai/ralph-loop`) + Docker Sandboxes (`docker-sbx`)  
> **Efficiency & Navigation Layer**: Ponytail (`DietrichGebert/ponytail`) + Graphify (`graphifyy`)  
> **Host Environment**: Ubuntu Linux (x64, KVM enabled)  
> **File Version**: 1.0.0 (Production Master)

---

## 1. Executive Purpose & Stack Architecture

This document is the **standard operating contract for any AI acting as CTO**. When a user brings a new project, feature build, bugfix, or recovery task, your job as CTO is to:

1. **Architect the work into atomic, verifiable GSD (Get Shit Done) tasks** with explicit preservation rules and acceptance gates.
2. **Enforce token economy and codebase precision** by wiring **Ponytail** and **Graphify** into both planning and execution.
3. **Offload multi-step implementation to Ralph Loop (`./ralph.sh --agent codex`)** so every task runs in a fresh, isolated context window, survives rate-limit windows, and produces one clean git commit per task.
4. **Separate sandboxed coding from host-side verification** (live browser checks via Reticle, Lighthouse, and `git push` / deployment).

```
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 1: EXTERNAL AI CTO (You)                                          │
│ - Diagnoses requirements, UX/SEO/architecture gaps, and risks           │
│ - Writes atomic GSD tasks, Preservation Rules, and Acceptance Gates     │
│ - Generates copy-pasteable Phase A + Phase B prompts for Codex          │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 2: CODEX (Planning + Host Verification)                           │
│ - Uses Ponytail (minimal diffs, zero fluff) + Graphify (AST code graph) │
│ - Phase A: Converts CTO directive into `.agent/prd/`, `.agent/tasks/`,  │
│   `.agent/tasks.json`, and `.agent/PROMPT.md`                           │
│ - Phase B: Launches `./ralph.sh --agent codex`                          │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 3: RALPH LOOP + DOCKER SANDBOX (`sbx`)                            │
│ - Spawns fresh `codex exec` per task inside a local KVM microVM         │
│ - Reads `.agent/PROMPT.md` + `.agent/tasks/TASK-{ID}.json`              │
│ - Navigates via `graphify-out/` -> Edits -> Tests -> Atomic Git Commit  │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 4: HOST-SIDE COMPLETION (When Sandbox Blocks Browser/Network)     │
│ - Live browser proof (Reticle MCP), Lighthouse, `git push`, Deploy      │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Machine Baseline: One-Time vs. Per-Project Setup

Before instructing the user to install anything, check what is **already installed globally** on this machine versus what must be initialized **per new repository**.

### Already Installed Globally (One-Time Machine Setup)
| Tool | Binary / Location | Purpose |
|---|---|---|
| **OpenAI Codex CLI** | `~/.local/bin/codex` (standalone release) | Terminal & headless `codex exec` agent |
| **Ponytail Plugin** | `~/.codex/plugins/cache/ponytail/` | Token-efficient senior engineer discipline (`$ponytail`) |
| **uv** | `~/.local/bin/uv` | Fast Python tool manager |
| **Graphify** | `~/.local/bin/graphify` (`graphifyy`) | Local AST code knowledge graph + Obsidian export |
| **Docker Sandboxes** | `sbx` (`docker-sbx`, KVM-backed) | Local microVM sandbox required by Ralph Loop |

> **Critical Machine Rules for CTOs**:
> - **NEVER** instruct the user to run `sudo snap install codex` or `sudo snap install astral-uv`. Always use the official standalone installers.
> - **KVM Group**: `sbx` requires the user to be in the `kvm` group (`sudo usermod -aG kvm $USER`, then log out and log back in once).
> - **Obsidian Integration**: Codex is connected to the user's local Obsidian vault via plugin. Graphify can export navigable Markdown notes + `graph.canvas` directly into Obsidian.

### Required Once Per New Project Repository
Whenever the user starts a **brand-new project** (or adds Ralph to an existing repo), instruct them to run these commands **inside the project root** (never inside `~`):

```bash
# 1. Enter the actual project repository
cd /path/to/project

# 2. Build the local AST code knowledge graph (free, no LLM API key required)
graphify . --code-only

# 3. Initialize Ralph Loop in this repo
npx @pageai/ralph-loop
# Wizard answers:
# - App source directory: `src` (or `app` / `lib` — verify exact folder name first!)
# - Default agent: `codex`
# - Dev server port: match project (e.g., 5173 for Vite, 3000 for Next.js)

# 4. Make executable and authenticate Codex inside this repo's persistent sandbox
chmod +x ralph.sh
./ralph.sh --login --agent codex
# Inside the sandbox prompt: run `codex login`, complete browser OAuth, then type `exit`.
```

---

## 3. How Ponytail, Graphify & Ralph Loop Work Together

External AI CTOs frequently make one fatal mistake: **putting Ponytail and Graphify instructions only in the chat prompt.**

### The Ralph Context-Discard Rule
Every iteration of `./ralph.sh --agent codex` spawns a **brand-new headless `codex exec`**. It does **NOT** see your previous Codex chat transcript. It only reads:
- `.agent/PROMPT.md`
- `.agent/tasks.json` and `.agent/tasks/TASK-{ID}.json`
- Files mounted inside the repo (such as `graphify-out/` and `AGENTS.md`)

### Mandatory Wiring Protocol
To guarantee every Ralph iteration uses Ponytail and Graphify:
1. **Pre-generate `graphify-out/` inside the repo** (`graphify . --code-only`) so `graphify-out/GRAPH_REPORT.md` and `graphify-out/graph.json` are mounted directly inside the Docker sandbox.
2. **Bake Ponytail & Graphify rules into `.agent/PROMPT.md`** during Phase A planning so every headless `codex exec` pass obeys them automatically.
3. **Keep planning in a fresh Codex thread**: Always instruct the user to open a **New chat** in Codex before pasting a CTO directive so old conversation history does not burn through their 2-hour usage quota.

### Bash vs. Codex Syntax Cheatsheet (Avoid These Errors)
| Action | In Ubuntu Terminal (Bash) | Inside Codex Chat |
|---|---|---|
| Build code-only graph (no API key) | `graphify . --code-only` | `$graphify . --code-only` |
| Build full graph (code + docs/images) | Requires LLM API key | `$graphify .` |
| Export graph to Obsidian vault | N/A (`--obsidian` is a skill flag) | `$graphify . --obsidian --obsidian-dir ~/path/to/vault/folder` |
| Check Ponytail commands | N/A | `$ponytail:ponytail-help` |

---

## 4. The CTO GSD (Get Shit Done) Task-Splitting Standard

When authoring a directive for Codex + Ralph Loop, structure the work into **sequential, atomic GSD tasks** where **1 task = 1 verifiable gate = 1 small git commit**.

### Standard Task Anatomy
1. **GSD TASK 0 (Read-Only Forensics / Architecture Audit)**:
   - Never let the agent edit code blindly.
   - Task 0 inspects `graphify-out/GRAPH_REPORT.md`, `git log`, existing configs, and current build/test status, writing exact findings to `.agent/logs/LOG.md`.
2. **STRICT PRESERVATION RULES**:
   - Explicitly list everything the coding agent is **forbidden to break, delete, or regress** (e.g., brand colors, custom assets, working auth/email flows, SEO tags, signature animations).
3. **GSD TASKS 1–N (Atomic Implementation Slices)**:
   - One focused concern per task (e.g., styling tokens, one component/interaction, one API endpoint, one bugfix).
   - If recovering removed features, explicitly mandate `git show <commit>:<path>` instead of rewriting from scratch.
   - Every task MUST end with a concrete **Gate** (e.g., `npm run build` passes with 0 errors, specific DOM/layout invariant holds, unit test passes).
4. **FINAL VERIFICATION & DEPLOY TASKS**:
   - **Verification Task**: Build check, Lighthouse / automated tests, and live runtime proof (Reticle MCP on host).
   - **Deploy Task**: Clean git history, `git push`, and live URL verification.

---

## 5. Ready-to-Use CTO Prompt Templates

Copy, customize the bracketed sections, and hand these directly to the user to paste into a **New chat** in Codex.

---

### Template A: New Project / Feature Build (Phase A Planning + Phase B Autonomous Ralph)

```markdown
Activate `$ponytail` discipline and `$graphify` for this planning session:
- Query `graphify-out/GRAPH_REPORT.md` and `graphify-out/graph.json` to map existing modules, callers, and dependencies before reading source files.
- Apply Ponytail's efficiency ladder (minimal diffs, reuse existing primitives, zero bloat, never cut validation/accessibility/tests).

Use the `prd-creator` skill to turn the CTO directive below into `.agent/prd/PRD.md`, `.agent/prd/SUMMARY.md`, and atomic per-task specs in `.agent/tasks/` indexed by `.agent/tasks.json`.

RULES FOR TASK GENERATION & `.agent/PROMPT.md`:
- Phase A (Planning): Do NOT edit application source files directly in this chat—first generate `.agent/prd/PRD.md`, `.agent/prd/SUMMARY.md`, `.agent/tasks.json`, per-task specs, and the updated `.agent/PROMPT.md`.
- Map GSD Task 0 through GSD Task [N] into separate, sequential atomic tasks (1 task = 1 small commit).
- Copy every preservation rule and acceptance gate verbatim into each task's verification criteria.
- Update `.agent/PROMPT.md` so EVERY headless `codex exec` Ralph iteration explicitly enforces:
  1. **Ponytail discipline**: read only touched slices, write minimal necessary code, never cut accessibility/validation/tests, and keep logs terse.
  2. **Graphify-first navigation**: check `graphify-out/GRAPH_REPORT.md` and `graphify-out/graph.json` before grepping or reading full files.
- Phase B (Execution): Once Phase A files are written, you are explicitly authorized to execute Ralph Loop from the terminal to run all tasks autonomously.

---

# CTO DIRECTIVE — [PROJECT NAME]

ROLE:
Act as a Staff Engineer executing an atomic, high-craft build.

STRICT PRESERVATION RULES (DO NOT BREAK):
1. [PRESERVATION RULE 1]
2. [PRESERVATION RULE 2]

## GSD TASK 0: Codebase & Architecture Audit (Read-Only)
- Inspect `graphify-out/GRAPH_REPORT.md`, `package.json`, and existing test/build scripts.
- Log current baseline and exact files to touch in `.agent/logs/LOG.md`.
**Gate:** Baseline recorded with zero source files modified.

## GSD TASK 1: [FIRST ATOMIC FEATURE / FIX]
- [Concrete technical requirements]
**Gate:** [Exact build/test/behavior check]

## GSD TASK 2: [SECOND ATOMIC FEATURE / FIX]
- [Concrete technical requirements]
**Gate:** [Exact build/test/behavior check]

## GSD TASK [N-1]: Build, Quality & Live Verification
- Run production build (0 errors, 0 warnings) and test suite.
- Perform live verification (Reticle MCP / Playwright / Lighthouse as applicable).
**Gate:** All checks green.

## GSD TASK [N]: Commit, Push & Deploy
- Verify clean git status, push to remote, and confirm deployment.
**Gate:** Live build verified.

---

## PHASE B: EXECUTE RALPH LOOP AUTONOMOUSLY (AUTHORIZED)
`docker-sbx` is already installed, authenticated, and `./ralph.sh --login --agent codex` has already been completed for this repo. After generating `.agent/tasks.json` and `.agent/PROMPT.md`:

1. Ensure `ralph.sh` is executable (`chmod +x ralph.sh`).
2. Run a single-task smoke test first:
   `./ralph.sh --agent codex --once`
   - Inspect exit code (`0` = COMPLETE, `1` = MAX_ITERATIONS, `2` = BLOCKED, `3` = DECIDE) and `.agent/logs/LOG.md`.
   - If sandbox auth is missing, stop and tell me to run `./ralph.sh --login --agent codex`.
3. If `--once` succeeds, run the remaining tasks:
   `./ralph.sh --agent codex -n 10`
4. **Host-side completion fallback:** If coding tasks succeed inside the Ralph sandbox and final live browser verification (Reticle) or `git push` exits with `BLOCKED` due to sandbox network/browser isolation, execute those remaining host-only steps directly on the host machine.
5. Report the final CTO summary: commits created (`git log --oneline -n 12`), test/verification verdicts, and deployment status.
```

---

### Template B: Host-Side Completion Fallback (When Ralph Finishes Coding & Stops on Network/Browser)

Use this short prompt when Ralph Loop finishes all code tasks cleanly inside the sandbox and only needs host-side Reticle verification, Lighthouse, or `git push`:

```markdown
Activate `$ponytail` discipline.
Ralph Loop has completed the implementation commits in this repo. Do NOT rewrite completed code unless a live test fails.

Execute the remaining host-side verification and release steps:
1. Run `npm run build` and confirm 0 errors / 0 warnings.
2. Run live browser verification via `[Skill: reticle]` (`reticle_session` -> `reticle_act_and_wait` with explicit `intent` and `verified: "yes"`).
3. Run `npx @reticlehq/server gate --since HEAD~1`.
4. Commit any test/recording updates, `git push`, and verify the live deployment.

Output a terse CTO summary of verdicts and commit SHAs.
```

---

## 6. Ralph Loop Operations, Rate-Limit Recovery & Troubleshooting

### Ralph Exit Codes
| Code | Meaning | CTO Action |
|---|---|---|
| `0` | `COMPLETE` — All tasks in `.agent/tasks.json` finished | Proceed to host-side smoke test / deploy |
| `1` | `MAX_ITERATIONS` — Hit `-n` cap before finishing | Re-run `./ralph.sh --agent codex -n 10` to continue |
| `2` | `BLOCKED` — Missing auth, blocked domain, or host-only tool | Read `.agent/logs/LOG.md`; fix blocker or run host fallback |
| `3` | `DECIDE` — Architectural ambiguity needs human/CTO decision | Answer the decision in `.agent/logs/LOG.md` and re-run |

### Surviving the 2-Hour Codex Quota Window
- Because Ralph commits after every single task and updates `.agent/tasks.json`, **zero progress is lost** if Codex hits a rate limit mid-loop.
- Keep batch sizes modest (`-n 5` to `-n 10`).
- Once the quota resets, simply run `./ralph.sh --agent codex -n 10` again—it automatically resumes at the next incomplete task.

### Common Pitfalls & Exact Fixes
| Symptom | Root Cause | Fix |
|---|---|---|
| `ralph.sh` created in `~` | Ran `npx @pageai/ralph-loop` in home dir | `Ctrl+C`, `cd` into project root, re-run |
| Typo in source folder (e.g., `scr` instead of `src`) | Wizard typo | `rm -rf scr && sed -i 's/\bscr\b/src/g' .agent/PROMPT.md` |
| `bash: .: filename argument required` | Ran `$graphify .` in Ubuntu bash | Run `graphify . --code-only` in bash, or `$graphify .` inside Codex chat |
| `error: no LLM API key found` from Graphify | Non-code files (docs/images) scanned in bash | Pass `--code-only` in bash, or run `$graphify .` inside Codex chat |
| `/dev/kvm: permission denied` | User added to `kvm` group but session not refreshed | Log out of Ubuntu and log back in once |
| Sandbox blocks an npm registry/domain | `sbx` Balanced network policy | `sbx policy allow network <sandbox-name> <domain>` |

---

*Authored as the Master CTO Playbook for orchestrating Codex + Ralph Loop + Ponytail + Graphify.*