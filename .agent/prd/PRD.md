# Alucard AI backend and offline learning

## Objective and scope

Chat users should receive natural, era-appropriate replies even when a free provider is saturated. Returning users with a Supabase identity should be able to inspect and remove their own memories. Operators should be able to rebuild retrieval, train and evaluate an adapter, and review a weekly feedback candidate without updating weights during chat.

Extend the existing FastAPI, Pydantic, HTTPX, Supabase and pytest paths. GSD-00 at 2732bbc identified a Render clone path mismatch, forced brevity, slash-based routing, legacy 768d retrieval, an awaited async generator and shared recall. See the preserved forensics in ../logs/LOG.md. Deployed state requires separate verification.

[Prerequisites and host release checks](PREREQUISITES.md) govern test setup. The CTO directive below is normative. Each numbered GSD is a milestone. The corresponding flow ends when its gate passes. Check off only measured results.

## Usage and handoffs

### FLOW-1 · Chat and operations · GSD-01 · TASK-1–8

1. Operators verify the checkout, start the API and inspect the shared ledger and health response. Render must load the tracked persona.
2. A client submits message (1–2,000 characters) and optional session_id to either chat route. Preserve response, clone_id, session_id, model_used, context_chunks_used and latency_ms on JSON success.
3. Emit validated deltas with stable message ID for SSE. Reject empty sanitized input, preserve unknown-clone 404 and validation errors. Before output, return retryable 503 on exhaustion. After output, terminate with an explicit error event without replaying text.

```mermaid
flowchart LR
  Request --> Validate --> Router --> JSON
  Router --> SSE
  Router --> Exhaustion
```

### FLOW-2 · Install storage · GSD-02 · TASK-9–14

1. A database operator applies both migrations twice to an isolated database. Empty search returns an empty list. Invalid dates and cross-tenant operations fail.
2. Verify ranked RPC results and JWT ownership, then test the count workflow. A failed count fails the job without invoking chat.

```mermaid
flowchart LR
  Migrate --> Search --> Count
  Migrate --> Policies --> Isolation
```

### FLOW-3 · Build the index · GSD-03 · TASK-15–20

1. A curator runs the CPU entry point with reviewed editions. Exclude unverified works, empty text, disallowed sections or undated content with reason counts.
2. Index eligible chunks by stable source, section and ordinal. Pause before exceeding quotas or storage. Resume from committed state without duplicates and report accepted and skipped totals.

```mermaid
flowchart LR
  Manifest --> Filter --> Chunk --> Embed --> Upsert
  Upsert --> Checkpoint --> Chunk
```

### FLOW-4 · Recall and control · GSD-04 · TASK-21–30

1. On either chat route, a verified subject can retrieve private context alongside public passages. Without a bearer, legacy chat stays stateless. Invalid credentials fail. Session IDs never authorize access.
2. Rank and budget evidence, answer, then schedule extraction only after a successful reply. No hits means zero citations or memory hits for the absent tier. Preserve retry evidence on write failure.
3. The owner lists active memories, deletes one by ID or rates an owned message. Validate input and snapshots, deny missing auth, hide foreign IDs and return an empty list when appropriate.

```mermaid
flowchart LR
  Chat --> Retrieval --> Answer --> Extraction
  Extraction --> Memories --> Delete
  Answer --> Feedback
```

### FLOW-6 · Offline supervised training · GSD-06 · TASK-31–35

1. A curator validates labeled examples, splits and protective scenes. Reject empty or leaking splits before allocating compute.
2. An operator runs the notebook within budget. Resume a compatible checkpoint or start fresh, save recoverable state and release the runtime even on failure.

```mermaid
flowchart LR
  Dataset --> Validate --> Train --> Checkpoint --> Release
  Train -->|error| Release
```

### FLOW-7 · Measure a candidate · GSD-07 · TASK-36–40

1. An evaluator selects the locked fixtures and runs the CLI in dry-run mode. Reject missing, empty or changed benchmarks.
2. Compare all five results in JSON and Markdown. Label simulated scores. Never treat a dry run as production quality evidence.

```mermaid
flowchart LR
  Benchmarks --> Suite --> Scorecard
  Suite -->|invalid| Failure
```

### FLOW-8 · Weekly review · GSD-08 · TASK-41–46

1. The scheduler reads feedback into a private scrubber. Drop suspect or injected records before counting. Empty or insufficient votes produce a clean skip with no publication.
2. After passing the privacy, vote and anchor checks, publish only sanitized examples privately and link the notebook from a deduplicated issue. On uncertainty or transport failure, stop before subsequent side effects.
3. An operator starts the offline KTO run within budget, releases compute and evaluates the result through FLOW-7. No automatic promotion.

```mermaid
flowchart LR
  Votes --> Scrub --> Threshold --> Blend --> PrivateDataset --> Issue --> Colab
  Threshold --> Skip
```

## System map

```mermaid
flowchart LR
  F2[FLOW-2] --> F3[FLOW-3] --> F4[FLOW-4]
  F1[FLOW-1] --> F4 --> F8[FLOW-8]
  F6[FLOW-6] --> F7[FLOW-7]
  F6 --> F8 --> F7
```

## Release and rollback

- Add the new schema alongside legacy documents. Verify migrations and tenant policies before cutover. Re-embed approved sources at 512d. Never cast old vectors or import shared memories as owned facts. Roll back to the last compatible app with private recall disabled if necessary. Retain data and RLS.
- Count index and table storage, including checkpoint overhead. Stop at the first applicable limit. Use the directive's quotas as upper bounds and honor stricter service limits.
- Keep publication year, edition rights and narrative era separate. Never relabel later events to fit the cutoff. The SFT percentages have no labels in the directive. Require an ordered five-bucket manifest for real builds and use named fixture buckets in tests.
- Preserve the actual CLONE_DATA_DIR setting when resolving the directive's CLONES_DIR reference. Document exact deployed contracts in AImemory.md Section 2 as implementations land.
- Dry runs use synthetic data and isolated services. A passing PII fixture suite measures that corpus only. Quarantine uncertain records. Never log prompts, snapshots, tokens or secrets.

## Backlog and boundaries

All frontend work, including keepalive, belongs to Antigravity 2.0 in GSD-05. The optional classifier is unnecessary for the initial deterministic guard. No local model enters FastAPI. No live service writes during verification.

# CTO DIRECTIVE — ALUCARD AI ($0/MONTH ZERO-CARD CLOUD TWO-LOOP UPGRADE)

ROLE:
Act as a Principal AI/ML & Backend Staff Engineer executing an atomic, $0/month zero-card production upgrade under Gemini as CTO.

STRICT PRESERVATION RULES (DO NOT BREAK):
1. Preserve existing `POST /chat/{clone_id}` backward compatibility, `GET /health`, `GET /calendar/status/{persona_id}`, `backend/.env.example` env var names, and Render Free deployment (`render.yaml`).
2. STRICT $0 / ZERO-CARD CLOUD RULE: No local ML models in runtime (no Ollama/GGUF/local PyTorch in FastAPI), no Modal/Fireworks paid tiers, no Supabase Pro assumptions.
3. TWO-LOOP RULE: NEVER implement live online weight updates during user chat. Per-user memory lives strictly in Supabase RLS tables; weight updates run weekly offline on Colab L4 via Presidio-scrubbed KTO + >=30% human anchor replay.
4. MULTI-TENANT RLS RULE: NEVER weaken `user_id = auth.uid()` RLS policies on user memory, episodes, or feedback tables.
5. Do NOT touch `frontend/` UI styling or React chat components (reserved for Antigravity 2.0 in GSD-05), EXCEPT fixing `frontend/app/api/keepalive/route.ts` if needed—actually leave ALL `frontend/` files untouched for GSD-05.

## GSD-01: Root-Cause Fixes, Multi-Provider $0 Router, SSE Streaming & `AImemory.md` Contract
- Update `/AImemory.md` at repo root (preserving prior history in an archived section at bottom) to add the CTO Ledger sections: Non-Negotiable Invariants, Live API & Schema Contracts, Model/Corpus Registry, Colab CU Ledger (200 CU/mo cap), GSD Module Board (marking GSD-00 done), and Append-Only Execution Log.
- Fix `render.yaml` so `CLONES_DIR` / clone path resolves to `backend/clones` (never repo-root `clones/`).
- Fix `backend/clones/alucard/config.yaml`, `backend/app/orchestrator.py`, and `backend/app/prompt_builder.py`:
  - Remove stock greetings, the 50-word cap, 1-sentence/4-sentence post-processing truncation, `"The corridors of my memory..."` canned filler, and the contradictory name-dropping instruction.
  - Replace with a crisp 1924 Prague Franz Kafka persona prompt (natural prose, dark quiet irony, zero assistant slop, `enable_thinking=False` / no thought leaks).
- Refactor `backend/app/llm_client.py` into an OpenAI-compatible **$0 Multi-Provider Failover Router** (failing over cleanly on HTTP 429/503/timeout, never returning canned Kafka quotes, returning structured retryable errors on total exhaustion):
  1. Primary: Groq (`qwen/qwen3.8-27b`, env-configurable)
  2. Failover 1: Google AI Studio OpenAI-compat (`gemma-4-31b-it` / `gemini-3.8-flash`)
  3. Failover 2: Cloudflare Workers AI (`@cf/qwen/qwen3.8-27b` or `@cf/openai/gpt-oss-120b`)
  4. Failover 3: OpenRouter (`google/gemma-4-26b-a4b-it:free`)
  5. Optional Custom LoRA Slot: env-configurable `CUSTOM_LORA_BASE_URL` (OpenAI-compat or HF ZeroGPU adapter).
  - Calibrated decoding defaults: `temperature=0.85, top_p=0.92, presence_penalty=0.25, frequency_penalty=0.15, max_tokens=512` (no 120-token truncation).
- Add `POST /api/chat/stream/{clone_id}` returning SSE (`text/event-stream`) emitting `{ token, citations[], memory_hits_count, message_id }` while preserving legacy `POST /chat/{clone_id}` JSON response.
- Update stale `llama-3.1-70b-versatile` references in `backend/tests/`.
- Document exact finalized endpoints & payloads in `/AImemory.md` Section 2.
**Gate:** `pytest` passes for router 429 failover, zero canned fallback replies, non-truncated prose, SSE streaming schema, and Render clone path resolution.

## GSD-02: Supabase Free (<200 MB) `halfvec(512)` Hybrid RRF + 4-Tier RLS Memory Migrations
- Create idempotent SQL migrations in `backend/supabase/migrations/`:
  - `001_hybrid_rag_halfvec.sql`: `knowledge_chunks` with `domain IN ('kafka_canon','classical_antiquity','era_encyclopedia')`, `era_year INT NOT NULL CHECK (era_year <= 1924)`, `context_header TEXT`, `content TEXT`, stored weighted `tsvector` GIN index, `embedding extensions.halfvec(512)` with HNSW (`halfvec_cosine_ops`, m=16, ef_construction=64), and `hybrid_search_kafka` RPC using `SET LOCAL hnsw.iterative_scan = relaxed_order`, `ef_search = 80`, and RRF (`k=60`).
  - `002_four_tier_rls_memory.sql`: RLS-enforced (`USING (user_id = auth.uid())`, supporting Supabase `signInAnonymously()` JWTs) tables: `user_memories` (`valid_from`, `valid_to`, `confidence`, `embedding extensions.halfvec(512)`), `user_episodes` (`importance`, `last_accessed_at`, 90-day TTL index), `user_relationship_state` (JSONB), `message_feedback` (`message_id`, `rating IN ('up','down')`, `reason`, `prompt_snapshot`, `response_snapshot`), and `memory_extraction_dlq` (failed async write audit/retry queue), plus an abuse-cap trigger/check limiting anonymous users to 200 active memories.
- Add `.github/workflows/supabase-keepalive.yml` running `cron: "0 12 */4 * *"` calling Supabase REST `HEAD/GET` count on `knowledge_chunks` (zero LLM calls).
**Gate:** SQL lint/syntax check + pytest migration/RLS unit tests pass; contracts documented in `/AImemory.md`.

## GSD-03: 100% Cloud-Ready Pre-1924 Corpus ETL (`scripts/etl/`) — Capped at 25,000 Chunks
- Build resumable ETL pipeline (`scripts/etl/ingest_pre1924.py`, runnable in Colab CPU or GitHub Actions) ingesting verified PD sources:
  - Layer A (`kafka_canon`): Standard Ebooks *The Castle* (Muir 1930 US PD), *The Metamorphosis* (Johnston PD), German PD works (`kafka.org`/Gutenberg), plus existing clean `backend/clones/alucard/` texts.
  - Layer B (`classical_antiquity`): Plato/Socrates (Jowett), Aristotle, Hesiod/Bulfinch (Apollo/Greek Myth).
  - Layer C (`era_encyclopedia`): `britannica11/eb1911` strictly whitelisted via `topics.json` (Technology, Science, Philosophy, Classical History, Law, Central Europe; excluding colonial/racial ethnography) + 1922 12th ed.
- Chunk to 350–450 tokens (50 overlap) with **zero-cost deterministic structural headers** (`[Source: {title} | Section: {section} | Era: {era_year} | Domain: {domain}]`), enforcing hard `era_year <= 1924` and a **25,000-chunk ceiling** (<200 MB Supabase Free cap).
- Embed EXCLUSIVELY with `gemini-embedding-001` (`output_dimensionality=512`, `RETRIEVAL_DOCUMENT`) in resumable batches of 25 chunks with 25s rate-limit pacing + Supabase checkpointing so Free Tier 30K TPM / 1,000 RPD never crashes progress.
**Gate:** Dry-run pytest on 50 sample docs validates chunk schema, `era_year <= 1924`, 512d vector length, 25k cap guard, and idempotent upsert.

## GSD-04: Dual-Retrieval, Cloudflare Reranker, <50ms TimeChara Guardrail & Fixed Async RLS Memory
- Lock `backend/app/embedder.py` to `gemini-embedding-001` at `512` dims (`RETRIEVAL_QUERY`) and fix the async-generator `TypeError` bug permanently.
- Add Cloudflare Workers AI Stage-2 reranker client (`@cf/baai/bge-reranker-base`, top-40 RRF → top-6 passages, graceful RRF fallback if CF key unset/quota exhausted).
- Implement <50ms pure-Python **TimeChara Temporal Guardrail** run in parallel via `asyncio.gather` alongside RAG + memory reads:
  - Fixed year regex: `\b(192[5-9]|19[3-9]\d|20\d{2}|21\d{2})\b` + post-June-1924 month check.
  - Curated post-1924 entity trie/set + optional lightweight TF-IDF/LogReg classifier (`<5 MB`).
  - Injects `[TEMPORAL_BOUNDARY: ...]` system cue when triggered.
- Rewrite `backend/app/memory_manager.py` to enforce **Supabase JWT `user_id` isolation** (rejecting cross-user reads/deletes):
  - Read Tier 2 active facts (`valid_to IS NULL`) + Tier 3 episodes scored with **30-day half-life decay** (`0.20 * 0.5^(days/30) + 0.30 * (imp/10) + 0.50 * cos_sim`) + Tier 4 relationship state.
  - Replace 30-min volatile RAM flush with immediate post-reply non-blocking `asyncio.create_task()` extraction (ADD/UPDATE/INVALIDATE closing `valid_to=NOW()` / NOOP + episode importance + reflection trigger) with 3x backoff retry and `memory_extraction_dlq` fallback.
  - Enforce 4,100–4,500 token prompt ceiling (safe under Groq's 8K TPM cap).
- Add authenticated endpoints: `POST /api/feedback`, `GET /api/memories`, `DELETE /api/memories/{id}`.
**Gate:** Pytest integration suite passes for RRF+CF reranker, fixed year regex (`1925`–`2099` + July 1924 caught, `1924`/`1911` allowed), 30-day decay math, immediate async `INVALIDATE` setting `valid_to`, zero `TypeError`, and strict user isolation.

## GSD-06: SFT Dataset Builder + Credit-Safe Colab L4 Training Harness (`training/`)
- Build `training/build_sft_dataset.py` assembling the 45/25/15/5/10 mix (including >=150 Character-LLM protective anti-anachronism scenes) on CPU with strict train/val/test split validation.
- Build `training/colab_sft_gemma4_12b.py` and `.ipynb` using Unsloth `gemma-4-12b-it` 4-bit QLoRA, `train_on_responses_only`, `packing=True`, `EarlyStoppingCallback`, dual Drive+HF Hub checkpointing (`save_only_model=False`, `save_total_limit=2`), auto-resume, and mandatory `finally: drive.flush_and_unmount(); runtime.unassign()`.
**Gate:** `py_compile` + pytest validate dataset split schema, masking delimiters, and `finally: runtime.unassign()` guard.

## GSD-07: Automated 5-Gate CTO Evaluation Harness (`eval/`)
- Build `eval/run_suite.py` with locked JSON benchmarks for: (1) PersonaGym 5-axis rubric, (2) TimeChara 50 post-1924 probes, (3) EQ-Bench Slop & 4-gram repetition analyzer, (4) HoneyHive 40-item forgetting canary, and (5) Retrieval Recall@5/MRR@3 evaluator.
- Output structured Markdown + JSON CTO scorecard.
**Gate:** Dry-run executes cleanly and emits a valid CTO scorecard JSON.

## GSD-08: Weekly Cloud KTO Pipeline (`training/weekly_kto.py` + GitHub Actions)
- Build `training/weekly_kto.py` + `.github/workflows/weekly-kto.yml` (Sunday 02:00 UTC):
  - Exports `message_feedback` from Supabase → scrubs 100% of PII via Microsoft Presidio → filters prompt injections → enforces minimum vote gate (`scrubbed_positives >= 50 AND scrubbed_negatives >= 30`) → blends `>=30%` locked human-authored Kafka anchors → pushes to private HF Dataset → opens a GitHub Issue with a 1-click "Open in Colab L4" link for `training/colab_kto_gemma4_12b.ipynb` (with `finally: runtime.unassign()`).
**Gate:** Pytest proves 100% Presidio PII redaction (names/emails/phones), minimum vote gate skip behavior, `>=30%` anchor floor, and `finally: runtime.unassign()` presence.


## GSD-09: Pre-launch and pre-Colab hardening

This addendum supersedes earlier audit assumptions about OpenRouter deployment configuration and Colab budget. The operator reports setting OPENROUTER_API_KEY and OPENROUTER_MODEL=openrouter/free on Render. Never persist or log a key. Colab planning uses approximately 190 CU available from a 200 CU monthly allowance. Limit each run to 40 CU by default and stop before its configured checkpoint deadline.

### FLOW-9 · Hardened service, corpus and candidate lifecycle · GSD-09 · TASK-47–53

1. Verified callers can submit chat and feedback. Browser roles cannot directly insert provenance snapshots. FastAPI writes owner-bound immutable snapshots through a privileged client after Auth verification.
2. Provider truncation is detected before persistence. Exact production CORS origins are configurable. Ordinary chat remains capped at 320 tokens.
3. Curators generate reviewed source manifests and stay within a 930-chunk daily budget. Skipped live sources fail closed by default.
4. A CPU builder assembles 3,000 source-disjoint SFT examples in the fixed 45/25/15/5/10 mix. Colab uses pinned libraries, a 40-CU guard, a runtime deadline and durable checkpoints.
5. Operators evaluate real candidate outputs and verify a digest only after human review of replay anchors. Synthetic scores do not establish candidate quality.

### GSD-09 exit criteria

- TASK-47 applies migration 006 twice, denies authenticated and anonymous-authenticated direct snapshot inserts, and proves server-authored feedback and unknown/foreign ID behavior.
- TASK-48 detects provider truncation before persistence, retains the ordinary 320 ceiling, bounds explicit long-form requests at 640, rejects arbitrary Vercel origins and declares Render variables without values.
- TASK-49 enforces the 930-chunk rolling daily cap, fails closed on skipped live sources by default, builds deterministic source manifests and passes extended strict mypy.
- TASK-50 builds exact 3,000-example category quotas from explicit reviewed sources and validates with the existing split builder.
- TASK-51 enforces the 200 CU monthly and 40 CU per-run caps, checkpoints by time and step, and preserves nested notebook cleanup.
- TASK-52 keeps synthetic mode deterministic, evaluates actual supplied candidate outputs and local adapters, and only prints anchor digests for complete human-reviewed manifests.
- TASK-53 runs all five test groups, Ruff and strict mypy, checks preservation boundaries, refreshes the code-only graph and records measured results.

### Release dependencies and boundaries

Real reviewed corpus content, approved Hugging Face source configuration and human-authored replay anchors must be supplied and reviewed before production dataset generation or KTO publication. Implementation tests use fixtures. No live ingestion, migration, publication, issue creation, deployment or GPU run occurs during verification.

Preserve existing JSON/SSE contracts, backend environment names, CLONE_DATA_DIR, Render Free and all files under frontend/. Never write credentials to project files, task specs, logs or outputs.
