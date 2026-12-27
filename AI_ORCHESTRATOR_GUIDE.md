# AI Orchestrator Guide: Directing Antigravity 2.0 with the 15-Skill Suite

> **Audience**: External AI Planners, Orchestrator Agents (e.g., Claude 3.7, ChatGPT o3/GPT-4o, DeepSeek-R1), and Automated Multi-Agent Coordinators.  
> **Target Execution Agent**: Google Antigravity 2.0 (Coding Assistant).  
> **Workspace Root**: `/home/alucard/Documents/Antigraivty_Data`  
> **Skills Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills`  
> **File Version**: 1.0.0 (Production Master)

---

## 1. Executive Purpose & Orchestration Model

This guide is an operational interface contract written specifically for **external AI orchestrators**. If you are an LLM generating instructions, plans, sub-tasks, or prompt payloads for a human user to paste into **Antigravity 2.0**, this document tells you:

1. **How Antigravity’s runtime resolves and activates skills**.
2. **The exact linguistic triggers and prompt structures** required to guarantee that Antigravity activates the correct skill rather than relying on standard model weights.
3. **The strict enforcement contracts and tool execution expectations** for all 15 installed skills.
4. **Copy-paste prompt recipes** engineered to eliminate AI-generated slop, enforce token economy, pre-screen security risks, and mandate live runtime verification.

---

## 2. Antigravity 2.0 Skill Resolution Architecture

### 2.1 The Progressive Disclosure Mechanism

Antigravity 2.0 uses a **two-phase progressive disclosure architecture** to handle skills:

```
┌─────────────────────────────────────────────────────────────────────────┐
│ PHASE 1: Session Boot / Indexing                                        │
│ Antigravity reads ONLY frontmatter from:                                │
│ /home/alucard/Documents/Antigraivty_Data/.agents/skills/*/SKILL.md       │
│                                                                         │
│ System Context receives ONLY:                                           │
│ - skill name                                                            │
│ - skill description (1-2 sentences)                                     │
│ (Full instructions, rules, and scripts REMAIN ON DISK - NOT in memory)   │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ PHASE 2: Triggering & Instruction Hydration                             │
│ Orchestrator Prompt arrives with semantic triggers / explicit paths.    │
│                                                                         │
│ Antigravity MUST execute tool call:                                     │
│ view_file("/home/alucard/Documents/Antigraivty_Data/.agents/skills/.../SKILL.md")│
│                                                                         │
│ Full rules, constraints, and scripts are loaded into working context.   │
└─────────────────────────────────────────────────────────────────────────┘
```

### 2.2 Why Vague Prompts Fail (The "Silent Fallback" Trap)

If an external AI prompts Antigravity with a generic request like:
> *"Write a React button with good animations and verify it works."*

Antigravity will **NOT** read `baseline-ui/SKILL.md` or `reticle/SKILL.md`. Instead, it falls back to default parametric weights, generating:
- Generic purple/indigo linear gradients.
- Layout-thrashing CSS transitions (`transition: all 0.3s ease`).
- Redundant comments (`// Handle click event`).
- Guesswork testing ("Looks good in code, verified!").

### 2.3 The Activation Rule for Orchestrators

To force Antigravity to hydrate and obey a skill, your generated prompt **MUST satisfy two conditions**:
1. **Explicit Skill Mention / Slash Command**: Cite the skill name or its canonical slash command (e.g., `[Skill: baseline-ui]`, `/chisle`, `/baseline-ui`).
2. **Direct File Path Grounding**: Explicitly cite `/home/alucard/Documents/Antigraivty_Data/.agents/skills/<skill-name>/SKILL.md` and mandate that Antigravity call `view_file` to read the rules before editing code.

---

## 3. Master Skill Catalog & Exact Trigger Formula

Below are the 15 installed skills, detailing target locations, enforcement constraints, mandatory prompt triggers, and expected tool actions.

---

### Category 1: Security & Governance

#### 1. `skill-inspector`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/skill-inspector/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Treats target skill or script as untrusted hostile input.
  - Prohibits silent dependency installations, background daemons, or script execution.
  - Mandates a dual-line review: (1) deterministic static scan (`skillspector scan`) and (2) semantic audit of tool permissions, network exfiltration, persistence hooks, and prompt injection vectors.
  - Issues a strict final verdict: `APPROVE`, `CAUTION`, or `REJECT`.
- **Mandatory Trigger Keywords**: `[Skill: skill-inspector]`, `audit skill`, `SkillSpector static scan`, `verify skill security`, `over-permissioned`, `untrusted skill review`.
- **Required Tools & Outputs**:
  - `run_command`: `skillspector scan <target> --no-llm --format json` (or manual AST grep if CLI is absent).
  - `view_file`: Target `SKILL.md`, package manifests, executable scripts.
  - Structured output report detailing risk score, high/critical findings, and unambiguous verdict.

---

### Category 2: Token Economy & Context Architecture

#### 2. `chisle`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/chisle/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Adopts the senior engineer persona: deletes code, writes zero conversational filler, bills by the token.
  - Enforces the **Efficiency Ladder**: YAGNI $\to$ Codebase reuse $\to$ Stdlib $\to$ Native HTML/CSS $\to$ Existing dep $\to$ One-liner $\to$ Minimum code.
  - Enforces **Context Diet**: Greps symbols first; reads strictly bounded line slices (`StartLine`/`EndLine`); prohibits reading 2,000-line files.
  - Prose style: Eliminates pleasantries, replaces causal explanations with arrows (`token expired → 401`), delivers code first followed by $\le 3$ lines of trade-offs.
- **Mandatory Trigger Keywords**: `/chisle`, `[Skill: chisle]`, `chisle mode`, `activate chisle`, `maximum signal minimum noise`, `yagni`, `context diet`.
- **Required Tools & Outputs**:
  - Atomic file edits (`replace_file_content` targeting small line ranges).
  - Shell commands piped through filters (`grep`, `tail -n`, `head -n`).
  - Terse responses formatted as: `[code] → skipped: [X], add when [Y]`.

---

### Category 3: UI Design & Frontend Baseline Standards

#### 3. `baseline-ui`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/baseline-ui/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Uses Tailwind CSS defaults and `cn()` utility (`clsx` + `tailwind-merge`).
  - Prohibits custom keyboard navigation; mandates accessible primitives (`Base UI`, `Radix`, `React Aria`).
  - Prohibits `h-screen` (forces `h-dvh`); enforces `env(safe-area-inset-*)`.
  - Bans gradients (especially purple/multicolor gradients) and glowing borders unless explicitly demanded.
  - Forces `text-balance` on headings, `text-pretty` on body, `tabular-nums` on numbers.
  - Prohibits animating layout properties (`width`, `height`, `top`); allows only `transform` and `opacity`.
- **Mandatory Trigger Keywords**: `/baseline-ui`, `[Skill: baseline-ui]`, `clean up UI`, `fix spacing and hierarchy`, `UI baseline`, `Tailwind polish`.
- **Required Tools & Outputs**:
  - Code refactoring enforcing headless primitives, Tailwind tokens, and composited animations.
  - Diagnostic review output quoting line violations, rationale, and exact replacement diff.

#### 4. `create-design-md`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/create-design-md/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Scans project codebase, CSS variables, and DOM evidence to synthesize a clean, semantic design system into `DESIGN.md`.
  - Documents colors, typography scales, spacing units, elevation, and component patterns without altering source code.
- **Mandatory Trigger Keywords**: `[Skill: create-design-md]`, `create DESIGN.md`, `document design system`, `extract design tokens`, `visual system audit`.
- **Required Tools & Outputs**:
  - `write_to_file`: Generates persistent `DESIGN.md` in project root.

#### 5. `improve-ui`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/improve-ui/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Operates strictly read-only on product code.
  - Compares existing UI implementations against `DESIGN.md` or design evidence.
  - Produces an actionable, self-contained implementation plan for another agent to execute without drifting from visual identity.
- **Mandatory Trigger Keywords**: `[Skill: improve-ui]`, `audit design drift`, `improve UI plan`, `refine interface`, `UI design handoff`.
- **Required Tools & Outputs**:
  - Structured Markdown plan citing specific component files, visual drift issues, and concrete code remedies.

#### 6. `fixing-accessibility`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/fixing-accessibility/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Enforces WCAG 2.1 AA/AAA standards across HTML and JSX.
  - Adds mandatory `aria-label` to all icon buttons; pairs inputs with explicit `<label>` elements.
  - Enforces visible, high-contrast focus rings (`focus-visible:ring-2`).
  - Replaces non-semantic `div`/`span` click handlers with semantic `<button>` elements.
- **Mandatory Trigger Keywords**: `[Skill: fixing-accessibility]`, `fix accessibility`, `WCAG audit`, `keyboard navigation fix`, `missing aria labels`, `a11y review`.
- **Required Tools & Outputs**:
  - Code audits identifying missing ARIA tags and focus traps; exact replacement edits.

#### 7. `fixing-metadata`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/fixing-metadata/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Audits and remedies page titles, `<meta name="description">`, canonical URLs, and robots directives.
  - Configures Open Graph (`og:title`, `og:image`, `og:description`) and Twitter Card metadata.
  - Injects valid JSON-LD structured schema (`SoftwareApplication`, `Organization`, `WebSite`).
- **Mandatory Trigger Keywords**: `[Skill: fixing-metadata]`, `fix SEO metadata`, `Open Graph tags`, `social card preview`, `JSON-LD schema`.
- **Required Tools & Outputs**:
  - Direct updates to HTML `<head>` or framework metadata objects (`layout.tsx`, `next-seo`, Astro config).

#### 8. `fixing-motion-performance`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/fixing-motion-performance/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Eliminates layout thrashing caused by animating CPU-rendered properties (`height`, `width`, `top`, `left`, `margin`, `padding`).
  - Refactors all animations to hardware-accelerated compositor properties (`transform: translate3d/scale`, `opacity`).
  - Enforces `@media (prefers-reduced-motion: reduce)` fallbacks.
  - Limits interaction feedback animations to $\le 200\text{ms}$.
- **Mandatory Trigger Keywords**: `[Skill: fixing-motion-performance]`, `fix motion performance`, `stuttering animation`, `janky transitions`, `layout thrashing`, `compositor animations`.
- **Required Tools & Outputs**:
  - Targeted CSS or `motion/react` replacements eliminating reflow triggers.

---

### Category 4: The Anti-Slop Discipline Suite

#### 9. `antislop` (Core Filter)
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/antislop/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Activates master negative-constraint filtering: designs must look crafted by an experienced human designer, not auto-generated by AI.
  - Bans generic AI templates: floating neon cards, purple glowing backgrounds, generic 3-column feature blocks.
- **Mandatory Trigger Keywords**: `[Skill: antislop]`, `antislop core`, `stop AI slop`, `human-crafted design`, `de-slop UI`.

#### 10. `antislop-code`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/antislop-code/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Deletes redundant, mechanical code comments that merely restate syntax (`// set loading state to false`, `// fetch data from api`).
  - Preserves only comments explaining non-obvious business invariants, external API bugs, or algorithmic caveats.
  - Leaves actual executable code unmodified; acts solely as a comment hygiene filter.
- **Mandatory Trigger Keywords**: `[Skill: antislop-code]`, `clean AI comments`, `comment hygiene`, `remove redundant comments`, `anti-slop code`.
- **Required Tools & Outputs**:
  - Targeted edits stripping tautological docstrings and inline comments.

#### 11. `antislop-copywriting`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/antislop-copywriting/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Bans all standard AI marketing buzzwords: *seamless*, *supercharge*, *game-changer*, *delve*, *unleash*, *tapestry*, *testament*, *bespoke*, *effortless*.
  - Enforces direct, natural human voice for headers, body copy, empty states, and CTAs (e.g., "Export CSV" instead of "Seamlessly download your data insights").
- **Mandatory Trigger Keywords**: `[Skill: antislop-copywriting]`, `antislop copy`, `anti-AI writing`, `human copywriting`, `strip marketing fluff`.
- **Required Tools & Outputs**:
  - String and copy refactoring in component templates and content files.

#### 12. `antislop-human`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/antislop-human/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Validates real-world human ergonomics: accessible contrast ratios, clear hover/active/focus visual indicators.
  - Enforces contrast checks between foreground text and backgrounds using WCAG contrast math.
- **Mandatory Trigger Keywords**: `[Skill: antislop-human]`, `human accessibility pass`, `contrast checker`, `interactive focus states`.

#### 13. `antislop-layoutmobile`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/antislop-layoutmobile/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Guarantees touch targets measure at least $44\times 44\text{ px}$ on mobile screens.
  - Enforces zero horizontal scroll leakage; bans dirty hacks like `body { overflow-x: hidden }`.
  - Enforces responsive grid reflow so mobile views do not squish cards into unreadable columns.
- **Mandatory Trigger Keywords**: `[Skill: antislop-layoutmobile]`, `mobile layout reflow`, `44px tap targets`, `fix horizontal overflow`, `mobile responsive polish`.

#### 14. `antislop-ui`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/antislop-ui/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Eliminates the generic "AI Web Design" aesthetic.
  - Enforces subtle borders (`border-border/40` or tonal shifts) over glowing neon strokes.
  - Enforces unified typography hierarchy; restricts decorative elements to functional cues.
- **Mandatory Trigger Keywords**: `[Skill: antislop-ui]`, `de-slop UI visual`, `ban purple gradients`, `clean visual components`, `restrained styling`.

---

### Category 5: Inside-Out Live Verification

#### 15. `reticle`
- **Target Path**: `/home/alucard/Documents/Antigraivty_Data/.agents/skills/reticle/SKILL.md`
- **What It Forces Antigravity to Do**:
  - Embeds the lightweight dev SDK in the running app; connects to the user's active browser tab.
  - Prohibits taking screenshots or claiming success from static code review.
  - Drives and proves actual DOM, network, and console state via native `reticle_*` MCP tools.
  - Declares expected intent *before* driving actions (`reticle_intent`).
  - Asserts live verdicts using `reticle_act_and_wait`; mandates `verified: "yes"` and strictly rejects `unknown` or `no-fault`.
  - Runs gate verification before task completion: `npx @reticlehq/server gate --since HEAD~1`.
- **Mandatory Trigger Keywords**: `[Skill: reticle]`, `inside-out verification`, `reticle_session`, `reticle_act_and_wait`, `reticle_intent`, `prove UI change in live app`, `reticle gate`.
- **Required Tools & Outputs**:
  - `run_command`: `npx @reticlehq/server init` (or `setup mcp`).
  - MCP Tools: `call_mcp_tool` on `reticle_session`, `reticle_look`, `reticle_act_and_wait`, `reticle_assert`.
  - `run_command`: `npx @reticlehq/server gate --since HEAD~1` and `npx @reticlehq/server push`.

---

## 4. Reticle MCP Interaction Protocol

When directing Antigravity to perform live verification via Reticle, the external AI orchestrator **must instruct Antigravity to adhere to the following protocol**:

```
                       ┌────────────────────────────┐
                       │ 1. Connection Check        │
                       │ reticle_session { action } │
                       └─────────────┬──────────────┘
                                     │
                 ┌───────────────────┴───────────────────┐
                 │ Connected                             │ Empty (0 sessions)
                 ▼                                       ▼
    ┌────────────────────────────┐          ┌────────────────────────────┐
    │ 2. Pre-Action Intent       │          │ Inspect `why` diagnostic.  │
    │ Declare expected outcome   │          │ Restart dev server & tab.  │
    │ in `intent:` parameter     │          └────────────────────────────┘
    └────────────┬───────────────┘
                 │
                 ▼
    ┌────────────────────────────────────────────────────────┐
    │ 3. Drive & Assert Atomically                           │
    │ reticle_act_and_wait({ ref, action, until, intent })   │
    │ - Checks DOM mutation                                  │
    │ - Checks network status code                           │
    │ - Checks console errors absent                         │
    └────────────┬───────────────────────────────────────────┘
                 │
                 ▼
    ┌────────────────────────────────────────────────────────┐
    │ 4. Verdict Evaluation                                  │
    │ - verified: "yes"      ===> PASS (Feature Proven)      │
    │ - verified: "unknown"  ===> FAIL (Drive manually)      │
    │ - verified: "no-fault" ===> INSUFFICIENT (Need assert) │
    │ - verified: "no"       ===> REGRESSION (Fix source)    │
    └────────────┬───────────────────────────────────────────┘
                 │
                 ▼
    ┌────────────────────────────────────────────────────────┐
    │ 5. Completion Gate                                     │
    │ npx @reticlehq/server gate --since HEAD~1              │
    │ npx @reticlehq/server push                             │
    └────────────────────────────────────────────────────────┘
```

### Protocol Rules for the Orchestrator
1. **Never Accept "Looks Correct"**: Antigravity is not allowed to state that an interactive feature works until a `reticle_act_and_wait` or `reticle_assert` call has returned `verified: "yes"`.
2. **Handle Empty Sessions**: If `reticle_session` returns an empty array `[]`, Antigravity must read the `why` field in the payload rather than restarting setup blindly.
3. **Intent Pre-Declaration**: Antigravity must include `intent: "..."` inside `reticle_act_and_wait` or invoke `reticle_intent` before acting. A test without declared intent cannot distinguish expected behavior from an accidental change.
4. **Final Gate Enforcement**: Direct Antigravity to execute `npx @reticlehq/server gate --since HEAD~1` in bash before concluding.

---

## 5. Ready-to-Use Prompt Recipes for External AIs

When generating prompt payloads for the user to paste into Antigravity 2.0, copy and customize these battle-tested templates:

---

### Recipe A: Build a Clean, High-Quality UI Component
> **Target Skills**: `chisle` + `antislop-ui` + `baseline-ui` + `antislop-code`  
> **Use Case**: Implementing a new interactive React/Vue/Svelte component or page section without AI visual slop or verbose code bloat.

```markdown
ACTIVATE SKILLS:
1. /chisle (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/chisle/SKILL.md)
2. [Skill: baseline-ui] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/baseline-ui/SKILL.md)
3. [Skill: antislop-ui] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/antislop-ui/SKILL.md)
4. [Skill: antislop-code] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/antislop-code/SKILL.md)

TASK:
Build the [COMPONENT NAME, e.g., TeamInviteModal] in [FILE PATH, e.g., src/components/TeamInviteModal.tsx].

STRICT EXECUTION CONSTRAINTS:
1. CHISLE MODE: Maximum signal, zero conversational filler. Use the Efficiency Ladder (YAGNI, reuse project primitives, native HTML where viable). Practice context diet—grep target definitions, do not read full files.
2. BASELINE UI:
   - Use Tailwind CSS defaults and cn().
   - Use headless accessible primitives (Base UI, Radix, or React Aria) for modal focus trapping and keyboard Esc handling.
   - Use h-dvh (never h-screen) and respect safe-area-insets.
   - Headings must use `text-balance`; body text must use `text-pretty`.
   - Modals and dialogs must include AlertDialog semantics if actions are irreversible.
3. ANTI-SLOP VISUALS:
   - BAN generic purple/indigo linear gradients, glowing borders, and arbitrary backdrop blur effects.
   - Use crisp, high-contrast borders and restrained, functional color palettes.
4. COMMENT HYGIENE:
   - Strip all tautological code comments (e.g., "// handle form submit"). Keep only non-obvious invariant warnings.

OUTPUT FORMAT:
Deliver the code first, followed by at most 3 concise bullet points noting deliberate simplifications.
```

---

### Recipe B: Security Pre-Audit of Foreign Skills or Code
> **Target Skills**: `skill-inspector` + AST Scan  
> **Use Case**: Reviewing an external repo, newly downloaded skill, or untrusted script before integration.

```markdown
ACTIVATE SKILL:
[Skill: skill-inspector] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/skill-inspector/SKILL.md)

TASK:
Perform a comprehensive security pre-screening of [TARGET DIRECTORY OR REPO URL, e.g., /tmp/candidate-skill].

STRICT OPERATING RULES:
1. UNTRUSTED BOUNDARY: Do NOT execute scripts, run installers, or spin up background daemons from the target.
2. STATIC ANALYSIS:
   Run: skillspector scan "<TARGET>" --no-llm --format json --output /tmp/skill-inspector-report.json
   If `skillspector` CLI is unavailable, inspect package dependencies, manifest permissions, and use `grep -E "(eval|exec|spawn|fetch|curl|token|storage)"` to analyze dangerous calls.
3. SEMANTIC REVIEW:
   Inspect SKILL.md, tools, and scripts against the 10 criteria:
   - Purpose fit vs. declared behavior
   - Sensitive file access (~/.ssh, ~/.aws, agent memory, environment variables)
   - Outbound network transmissions
   - Persistence mechanisms (cron jobs, shell startup profiles)
   - Prompt injection or instruction overrides
4. VERDICT:
   Produce a formal audit report concluding with an unambiguous verdict: APPROVE, CAUTION, or REJECT.
```

---

### Recipe C: Runtime Inside-Out Verification & Cloud Proof
> **Target Skills**: `reticle` (In-App Dev SDK + MCP Tools)  
> **Use Case**: Proving a UI change, form submission, or state transition works in the user's running browser tab without guessing or screenshots.

```markdown
ACTIVATE SKILL:
[Skill: reticle] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/reticle/SKILL.md)

TASK:
Verify that the [FEATURE / FIX, e.g., checkout payment flow] functions correctly in the live running application.

EXECUTION PROTOCOL:
1. SESSION DISCOVERY:
   Call MCP tool `reticle_session({ action: "list" })`.
   - If connected, proceed to Step 2.
   - If empty, inspect the `why` diagnostic in the payload, resolve the dev server/build state, and re-check.
2. INTENT DECLARATION:
   Declare the expected consequence before taking action:
   Intent: "[EXPLICIT INTENT, e.g., Clicking 'Confirm Order' sends POST to /api/checkout and displays order confirmation badge with zero console errors]."
3. ATOMIC ACTION & ASSERTION:
   Use `reticle_act_and_wait` to interact and verify in a single call:
   - ref: "[SELECTOR OR REF ID]"
   - action: "click"
   - intent: "[DECLARED INTENT]"
   - until: {
       kind: "allOf",
       predicates: [
         { kind: "net", urlContains: "/api/[ENDPOINT]", status: 200 },
         { kind: "element", query: { testid: "[CONFIRMATION_ELEMENT]" } },
         { kind: "console", level: "error", absent: true }
       ]
     }
4. VERDICT VERIFICATION:
   - A verdict of `verified: "yes"` is REQUIRED.
   - Reject `unknown` or `no-fault`—if unknown, manually drive the remaining flow.
5. FINAL GATE:
   Run shell command: `npx @reticlehq/server gate --since HEAD~1`
   Run shell command: `npx @reticlehq/server push`
   Report the verified proof and git status.
```

---

### Recipe D: Comprehensive Accessibility & Motion Performance Pass
> **Target Skills**: `fixing-accessibility` + `fixing-motion-performance` + `antislop-human`  
> **Use Case**: Auditing and remediating WCAG violations, keyboard focus traps, contrast issues, and janky layout animations.

```markdown
ACTIVATE SKILLS:
1. [Skill: fixing-accessibility] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/fixing-accessibility/SKILL.md)
2. [Skill: fixing-motion-performance] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/fixing-motion-performance/SKILL.md)
3. [Skill: antislop-human] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/antislop-human/SKILL.md)

TASK:
Audit and remediate accessibility and animation performance for [FILE OR ROUTE, e.g., src/routes/Dashboard.tsx].

AUDIT & REMEDIATION CHECKLIST:
1. ACCESSIBILITY:
   - Ensure all interactive icon buttons have descriptive `aria-label` attributes.
   - Confirm all input fields have programmatic `<label htmlFor="...">` associations.
   - Ensure focus rings are visible on keyboard navigation (`focus-visible:outline-none focus-visible:ring-2`).
   - Replace any `div onClick` handlers with semantic `<button>` elements.
2. HUMAN CONTRAST:
   - Test text color against background surfaces to verify WCAG AA compliance (minimum 4.5:1 ratio for normal text, 3:1 for large text).
3. MOTION PERFORMANCE:
   - Audit all CSS and JS animations.
   - Remove animations on layout properties (`height`, `width`, `top`, `left`, `margin`).
   - Refactor animations to GPU compositor properties (`transform`, `opacity`).
   - Wrap non-essential animations with `prefers-reduced-motion` guards.
   - Ensure animation durations do not exceed 200ms for user feedback.

Apply exact file modifications using bounded replacement edits.
```

---

### Recipe E: End-to-End Autonomous Feature Pipeline (Master Combo)
> **Target Skills**: Full Pipeline (`chisle` $\to$ `antislop-copywriting` $\to$ `baseline-ui` $\to$ `fixing-accessibility` $\to$ `reticle`)  
> **Use Case**: Directing Antigravity to build, refine, polish, and prove a complete production feature end-to-end.

```markdown
PIPELINE INVOCATION:
You are acting as an autonomous senior software engineer executing an end-to-end feature pipeline.
Reference the master rules in /home/alucard/Documents/Antigraivty_Data/docs/SKILLS_PLAYBOOK.md.

PHASE 1: CONTEXT REDUCTION & SETUP
- Activate /chisle. Keep responses terse, high-signal, zero fluff.
- Read only relevant slices of target files.

PHASE 2: DESIGN & NEGATIVE CONSTRAINTS
- Apply [Skill: antislop-ui] and [Skill: antislop-copywriting].
- Eliminate marketing clichés ("seamless", "supercharge"). Write clear, human UI copy.
- Ban neon gradients, generic cards, and arbitrary blur.

PHASE 3: IMPLEMENTATION & ACCESSIBILITY
- Apply [Skill: baseline-ui] and [Skill: fixing-accessibility].
- Build feature in [TARGET FILE] using headless primitives and Tailwind defaults.
- Enforce h-dvh, text-balance, tabular-nums, and aria-labels on icon buttons.
- Compositor animations only (transform/opacity).

PHASE 4: LIVE RUNTIME PROOF
- Apply [Skill: reticle].
- Check connection: `reticle_session()`.
- Execute live verification using `reticle_act_and_wait` with intent and until predicates.
- Require `verified: "yes"`.
- Run `npx @reticlehq/server gate --since HEAD~1` to prove zero regressions.

Begin with Phase 1.
```

---

## 6. Error Recovery & Fallback Directives for Orchestrator AIs

If Antigravity’s response indicates that it skipped a skill or hallucinated a verdict, use these correction templates:

| Failure Mode | Symptom in Antigravity Output | Orchestrator Intervention Prompt |
|---|---|---|
| **Skill Ignored** | Antigravity gives conversational filler or uses purple gradients without reading `SKILL.md`. | *"HALT. You did not read the skill instructions. Call `view_file` on `/home/alucard/Documents/Antigraivty_Data/.agents/skills/<skill-name>/SKILL.md` immediately. Apply its rules before outputting any code."* |
| **Fake Verification** | Antigravity says: *"I have verified the code and it works as expected"* without calling `reticle_act_and_wait`. | *"REJECTED. You cannot verify from static source code. Follow [Skill: reticle]: call `reticle_session` and execute `reticle_act_and_wait` against the live app to obtain `verified: "yes"`."* |
| **Empty Reticle Session** | Antigravity reports `[]` sessions and gives up or restarts setup. | *"Do NOT restart setup. Read the `why` property returned by `reticle_session({ action: "list" })`. Check if the dev server was started before `init` ran, restart the dev server process, and hard-refresh the browser tab."* |
| **Over-Verbose Drift** | Antigravity produces lengthy markdown essays, headings, and pleasantries. | *"Engage `/chisle` mode. Cut all conversational preamble, pleasantries, and manufactured headings. Present code first, followed by at most 3 lines of trade-offs."* |

---

*Authored for AI Orchestrators & Multi-Agent Coordinators interacting with Google Antigravity 2.0.*
