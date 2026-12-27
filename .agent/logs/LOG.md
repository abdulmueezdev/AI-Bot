# Project Build Log

`Current Status`
=================
**Last Updated:** 2026-12-27
**Tasks Completed:** 53
**Current Task:** TASK-53 Complete (GSD-09 verified offline)

----------------------------------------------

## Session Log
- 2026-12-27 TASK-53 complete. Pytest passed 269 backend, 28 ETL, 104 training, 54 evaluation and 1 two-loop (456 total). Disposable PostgreSQL, HTTP JSON/SSE, Uvicorn health and fixture CLI smoke passed. Ruff and strict mypy passed for release modules and walkthrough. Code-only Graphify refreshed locally (1,744 nodes, 4,080 edges).

- 2026-12-27 TASK-52 complete. Candidate scorecards and anchor verification. Pytest 158 eval and training passed. CLI smoke, Ruff, strict mypy and compilation passed. Adapter and RPC mocked. No digest pinned.

- 2026-12-27 TASK-51 complete. Enforced Colab caps, deadline saves and weekly Drive recovery. Pytest 100 training passed. CPU notebook and SFT CLI smoke, Python 3.12 dependency resolution, Ruff, compilation and mypy passed.

- 2026-12-27 TASK-50 complete. CPU assembly verified with 3,000 synthetic records and mocked Hub loading. Pytest 93 training passed (17 focused). Assembly and split CLI smoke, Ruff, strict mypy and compilation passed.

- 2026-12-27 TASK-49 complete. Rolling 930-chunk reservations, skipped-source guard and reviewed manifest builder verified. Pytest 28 ETL, 1 backend checkpoint and 11 SFT checkpoint passed. Disposable PostgreSQL, CLI dry runs, Ruff and strict mypy passed.

- 2026-12-27 TASK-48 complete. Rejected truncated replies before persistence and restricted CORS. Pytest 269 backend passed (27 focused). JSON/SSE and preflight smoke, Render YAML, Ruff and mypy passed.

- 2026-12-27 TASK-48 blocked for duplicate invocation. Concurrent Codex edits observed in the same checkout. No tests run by this invocation. Let the original run finish before restarting Ralph.

- 2026-12-27 TASK-47 complete. Service-only snapshot inserts verified. Pytest 262 backend passed (32 focused). HTTP chat and feedback smoke, disposable 001–006 replay twice, Ruff and strict mypy passed.

- 2026-12-27 TASK-46 complete. All seven offline gates passed. Pytest 261 backend, 155 training/eval/ETL and 1 walkthrough passed. Uvicorn JSON/SSE and CLI smoke passed. 50/29 skipped without publication. Revised owner vote reached 50/30 with 35 anchors. No serving model change. Ruff, mypy, compilation, workflow YAML and disposable PostgreSQL checks passed. Frontend unchanged.

- 2026-12-27 TASK-45 complete. Training pytest 86 passed. YAML, Ruff, mypy and py_compile passed. Isolated CLI smoke skipped empty feedback. Synthetic privacy failure blocked publication and eligible retry produced one upload and issue.

- 2026-12-27 TASK-44 complete. Training pytest 85 passed. CPU API smoke passed with Presidio and 50/30 votes plus 35 anchors. Notebook shutdown verified on training and flush failures. Ruff, mypy and py_compile passed. No GPU run.

- 2026-12-27 TASK-43 complete. Training pytest 78 passed. Isolated API smoke passed with zero dry-run writes and one private revision and issue on replay. Ruff, mypy and py_compile passed.

- 2026-12-27 TASK-42 complete. Training pytest 69 passed. Synthetic API smoke skipped 49/30 and blended 35 locked fixture anchors at 50/30. Ruff, mypy and py_compile passed.

- 2026-12-27 TASK-41 complete. Training pytest 60 passed. Synthetic API smoke passed. Presidio removed all seeded names, emails and phones across three fields. Injection and failure checks, py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-40 complete. GSD-07 passed. Two CLI smoke runs produced identical simulated JSON and matching Markdown. All 25 damaged input cases failed without reports. Eval pytest 44 passed. py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-39 complete. Offline CLI smoke passed with matching JSON and Markdown across five simulated gates. Eval pytest 43 passed. py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-38 complete. Synthetic CLI smoke matched Recall@5 0.7 and MRR@3 4/15. Eval pytest 42 passed. py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-37 complete. Synthetic CLI smoke matched slop 1/4, repeated four-grams 1/8 and forgetting 2/40. Eval pytest 25 passed. py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-36 complete. Locked five Kafka axes and 50 temporal probes. Eval pytest 12 passed. Synthetic CLI smoke, py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-35 complete. GSD-06 passed. CLI and notebook doubles rejected split overlap and resumed masked training from the last complete checkpoint after interruption. Training pytest 35 passed. CLI --dry-run smoke, notebook guards, py_compile, Ruff and mypy passed. Zero paid calls, no GPU allocation or live training.

- 2026-12-27 TASK-34 complete. Colab notebook and CLI verified with CPU doubles through split validation, trainer setup and single release on success and errors. Training pytest 31 passed. CLI --dry-run smoke, py_compile, Ruff and mypy passed. No GPU run.

- 2026-12-27 TASK-33 complete. CPU doubles verified L4 and CU preflight, Drive/private Hub recovery and release on errors. Training pytest 25 passed. CLI --dry-run smoke, py_compile, Ruff and mypy passed. No GPU run.

- 2026-12-27 TASK-32 complete. Verified packed assistant-only masks and trainer setup with CPU doubles. Training pytest 14 passed. CLI --dry-run smoke, py_compile, Ruff and mypy passed. No GPU run.

- 2026-12-27 TASK-31 complete. Built deterministic source-grouped CPU SFT splits with role, mix, provenance and hash validation. Training pytest 10 passed. CLI smoke passed (1200 train, 156 val, 144 test), py_compile, Ruff and mypy passed.

- 2026-12-26 TASK-30 complete. GSD-04 passed. Added backend/tests/test_e2e_gsd04.py verifying HTTP JSON/SSE transports, real isolated PostgreSQL RLS (migrations 001/002/005), RRF+CF reranker & 429 fallback, post-June 1924 temporal guard, 30-day decay/90-day TTL, immediate async INVALIDATE + 512d episode embed, two-user isolation, owner delete/feedback and legacy compatibility. Backend pytest 261 passed, 36 warnings. Ruff, mypy (15 files) and Uvicorn smoke (health=200, calendar=200, memories=401, delete=401, feedback=401, session_end=401, bad_bearer=401, x_user_id=403, body_user_id=422) passed.

- 2026-12-26 TASK-29 complete. Refactored orchestrator._prepare to run temporal guard, public RAG+reranker, private memory load_private_context and calendar concurrently via asyncio.gather; added reverse-priority prompt trimming in prompt_builder.py protecting identity, temporal cue and query with exact surviving citations and memory_hits_used; finalized SSE contract in AImemory.md Section 2. Backend pytest 259 passed, 36 warnings. Ruff, mypy and parallel pipeline smoke (6 passed) passed.

- 2026-12-26 TASK-28 complete. Added migration 005_chat_message_records.sql (insert-only owner RLS), owner_service.py, routers/memories.py (GET /api/memories, DELETE /api/memories/{memory_id}, POST /api/feedback with extra=forbid and server snapshots) and exact GSD-05 contracts in AImemory.md Section 2. Backend pytest 253 passed, 28 warnings. Ruff, mypy and owner API + PostgreSQL RLS smoke (4 passed) passed.

- 2026-12-26 TASK-27 complete. Added backend/app/memory_extractor.py (retained asyncio.create_task jobs, ADD/UPDATE/INVALIDATE/NOOP validation against owned active IDs, immediate valid_to updates, episode importance + reflection trigger, dedup by (user_id, message_id), cancellation-safe, 3 backoff retries 1s/2s/4s then single DLQ row) and wired message_id through orchestrator. Backend pytest 249 passed, 12 warnings. Ruff, mypy and offline smoke (invalidated=1, sleeps=[1.0,2.0,4.0], dlq=1) passed.

- 2026-12-26 TASK-26 complete. Implemented request-local active facts, 30-day half-life decayed episode scoring (90-day TTL, bounded importance, cosine sim, deterministic ties) and copied relationship state JSONB in memory_manager.py. Backend pytest 244 passed, 4 warnings. Ruff, mypy and decay smoke (d0=0.20, d30=0.10, d60=0.05, d90=None) passed.

- 2026-12-26 TASK-25 complete. Added backend/app/auth.py (stateless Supabase /auth/v1/user JWT verification, request-scoped anon-key RLS clients, forged identity rejection), disabled process-global buffers, legacy shared recall and POST /session/end (401/403), kept missing-bearer chat stateless. Backend pytest 241 passed, 4 warnings. Ruff, mypy, isolated PostgreSQL RLS check and Uvicorn HTTP smoke (health=200, session_end=401, bad_bearer=401, x_user_id=403, body_user_id=422) passed.

- 2026-12-26 TASK-24 complete. Added backend/app/temporal_guard.py (pure-Python post-June 1924 regex, month checks, curated entity set, zero I/O/classifiers) and wired [TEMPORAL_BOUNDARY: ...] system cue injection into prompt_builder.py on positive matches only. Backend pytest 227 passed, 10 warnings. Ruff, mypy and warmed latency smoke (max 0.929 ms < 50 ms) passed.

- 2026-12-26 TASK-23 complete. Added backend/app/reranker.py (@cf/baai/bge-reranker-base, top-40 public candidates to top-6 cited passages, bounded timeout, private metadata excluded, zero HTTP calls without creds, strict index validation with RRF fallback). Backend pytest 184 passed, 10 warnings. Ruff, mypy and offline MockTransport smoke passed.

- 2026-12-26 TASK-22 complete. Routed alucard retrieval through hybrid_search_kafka (512d validation, top-40 default, clamped 0-80, deterministic tie order, provenance metadata) and alucard counts to knowledge_chunks HEAD exact count; preserved match_documents for non-Kafka clones. Backend pytest 168 passed, 10 warnings. Ruff, mypy and isolated PostgreSQL hybrid RPC smoke (3 passed) passed.

- 2026-12-26 TASK-21 complete. Locked embedder and config defaults to gemini-embedding-001 (512d), validated task types and finite 512d responses, fixed async generator iteration in memory_manager._store_episodic_memory. Backend pytest 164 passed, 10 warnings. Ruff, mypy (via python -m mypy) and offline mocked-SDK smoke passed (query/doc modes, 512d, no TypeError).

- 2026-12-26 TASK-20 complete. GSD-03 CLI replay accepted 46 of 50 inputs across three layers. Identical rows after lost acknowledgment and 25,000-row pause. ETL pytest twice, each 25 passed, 1 warning. Backend pytest 151 passed, 10 warnings. Ruff, mypy, py_compile and isolated Uvicorn health smoke passed.

- 2026-12-26 TASK-19 complete. CLI replay after lost acknowledgment matched clean PostgreSQL rows. Dry-run isolation and capacity pause passed. Backend pytest 151 passed, 10 warnings. ETL pytest 24 passed, 1 warning. Ruff, mypy, py_compile and isolated Uvicorn health smoke passed.

- 2026-12-26 TASK-18 complete. Verified Gemini SDK with mock transport, quota pauses, confirmed resume and disposable SQL replay and grants. Backend pytest 151 passed, 10 warnings. ETL pytest 23 passed, 1 warning. Ruff, mypy, py_compile, fixture CLI and isolated Uvicorn health smoke passed.

- 2026-12-26 TASK-17 complete. Verified chunk headers, overlap, tails and resumed row and byte limits. ETL pytest 19 passed. Backend pytest 150 passed, 10 warnings. Ruff, mypy, py_compile, 13-chunk fixture CLI and isolated Uvicorn health smoke passed.

- 2026-12-26 TASK-16 complete. Dry run accepted 12 Britannica sections across both editions and one Kafka fixture. Excluded, missing and unknown metadata cases rejected. Backend pytest 150 passed, 10 warnings. ETL pytest 8 passed. Ruff, mypy, py_compile and isolated Uvicorn health smoke passed.

- 2026-12-26 TASK-15 complete. Source review CLI accepted 1 fixture and withheld 25 unverified candidates. Backend pytest 150 passed, 10 warnings. ETL pytest 6 passed. Ruff, mypy, py_compile and isolated Uvicorn health smoke passed.

- 2026-12-26 TASK-14 complete. Both migrations replayed without row changes across six tables. RPC, RLS, cap, grants and keepalive passed. Backend pytest 150 passed, 10 warnings, 0 skipped. Ruff, mypy and disposable psql smoke passed.

- 2026-12-26 TASK-13 complete. Backend pytest 150 passed, 10 warnings. Ruff and mypy passed. Local workflow CLI smoke passed with migrated anonymous counts (empty and populated), 206 success and 302/401/503 failure. No chat or inference calls.

- 2026-12-26 TASK-12 complete. Owner isolation, snapshot protection, ratings, migration replay and 90-day index verified. Backend pytest 149 passed, 10 warnings. Ruff, mypy and disposable PostgreSQL CLI smoke passed (5 RLS tables).

- 2026-12-26 TASK-11 complete. Migration replay, owner RLS and concurrent anonymous cap verified. Backend pytest 149 passed, 10 warnings. Ruff, mypy and disposable PostgreSQL CLI smoke passed (owner insert, read and delete).

- 2026-12-26 TASK-10 complete. Hybrid RRF ranking, grants and scoped HNSW verified. Backend pytest 148 passed, 10 warnings. Ruff, mypy and disposable PostgreSQL CLI smoke passed (80 capped, 10 default).

- 2026-12-26 TASK-9 complete. Migration replay, constraints, weighted GIN, cosine HNSW and anonymous access verified. Backend pytest 147 passed, 10 warnings. Ruff, mypy and disposable PostgreSQL CLI smoke passed (anonymous count 0).

- 2026-12-26 TASK-8 complete. GSD-01 passed. Backend pytest 146 passed, 10 warnings. Ruff, mypy and isolated Uvicorn smoke passed (health, calendar, full prose and retryable 503 on JSON and SSE). No stale model references. UI-only Playwright scripts do not assert the backend contract and were not run.

- 2026-12-26 TASK-7 complete. Shared JSON and SSE pipeline. Backend pytest 135 passed, 10 warnings with shortened retry delays. Ruff, mypy and controlled Uvicorn smoke passed (first delta before completion, stable ID, metadata, JSON, health and calendar).

- 2026-12-26 TASK-6 complete. Provider deltas stream with thought filtering and failover before visible output only. Backend pytest 130 passed, 10 warnings with shortened retry delays. Ruff, mypy and offline CLI smoke passed (two visible deltas, clean closure).

- 2026-12-26 TASK-5 complete. Five-slot failover and thought filtering. Backend pytest 124 passed, 10 warnings with shortened retry delays. Ruff, mypy and fixture POST /chat/alucard smoke passed (retryable 503 after five attempts).

- 2026-12-26 TASK-4 complete. Explicit Groq and OpenRouter failover. Backend pytest 122 passed, 10 warnings with shortened retry delays. Ruff, mypy and fixture POST /chat/alucard smoke passed (retryable 503 on exhaustion).

- 2026-12-26 TASK-3 complete. Kafka prose preserved through chat and memory. Backend pytest 119 passed, 10 warnings with shortened retry delays. Ruff, mypy and fixture POST /chat/alucard smoke passed (200 complete prose, 422 sanitized blank).

- 2026-12-26 TASK-2 complete. Render loads tracked Kafka config locally. Backend pytest 116 passed, 8 warnings with shortened retry delays. Ruff, mypy and isolated curl GET /health JSON passed.

- 2026-12-26 TASK-1 complete. P-1 and P-2 verified, planned references resolved. Ledger and structure initialized, archive byte-identical. Isolated requirements compatible, Ruff and mypy available. tests/test_config.py 4 passed, isolated curl GET /health HTTP 200, JSON passed.

## GSD-00 — CTO Forensics Brief

**Three findings at `2732bbc`.** The UI turns distinct failures into “THE SYSTEM IS UNRESPONSIVE.” Render’s clone path misses the tracked Kafka configuration. Episodic writes fail before insertion, and durable recall is shared across sessions.

### 1. Repo & Git hygiene

`git status --short` before logging

```text
?? .agent/
?? .agents/
?? .claude/
?? .gemini/
?? .mcp.json
?? AGENTS.md
?? AI_ORCHESTRATOR_GUIDE.md
?? CLAUDE.md
?? alucard_ai_research.md
?? cto_orchestrator_playbook.md
?? graphify-out/
?? lib/
?? ralph.sh
?? scripts/assets/
?? scripts/lib/
```

`git log --oneline -n 10`

```text
2732bbc feat: v3.0 Persona & Memory Polish Tuned RAG prompt to stop formulaic philosopher name-dropping Added 1-hour TTL to episodic memory retrieval Verified natural conversation flow (no more 'I, Franz Kafka') Ready for production deployment
e236edc fix: resolve Next.js build errors for Vercel deployment
4f3942c fix: resolve ruff linting errors
df1f5f7 chore: apply foolproof filter to ingest.py and finalize v3.0 release notes
8f161d9 feat: v3.0 Philosophy Expansion & Production Polish Expanded corpus with 6 philosophers (Aristotle, Plato, Nietzsche, etc.) Refactored useStreamParser for O(1) performance & case-insensitivity Added strict file extension whitelist to ingestion pipeline Passed comprehensive Playwright E2E QA suite (XSS, Overflow, UI Effects) DB verified: 4,348 total chunks, 0 duplicates
3cb5487 docs: update LLM and embedding model details to match codebase
5601b96 Delete Antigravity_Project_Handoff.docx
e30eaae Delete Abdul_Project_Explainer.docx
f979a91 fix(latency): skip groq and avoid exponential backoff when openrouter model is configured
e9b0ecb fix(latency): aggressive keep-alive, groq tokens, embed cache, and config model
```

`git ls-files` found no tracked `client_secret_*.json` or live env files. Only `backend/.env.example` and `frontend/.env.local.example` are tracked. Ignore rules appear at `.gitignore:2–4,27,95` and `frontend/.gitignore:29`.

Top-level contents, including ignored entries

```text
backend/ .coverage .env .env.example .mypy_cache/ .pytest_cache/ .ruff_cache/ .venv/ Dockerfile __pycache__/ app/ check_count.py chroma_data/ clones/ diagnostic_test.py extract_pdfs.py fix_patch.py freeze.txt ingestion_day1.log ingestion_day2.log ingestion_day3.log ingestion_day4.log ingestion_test.log mock_deps.py patch.py patch_llm.py probe.py pyproject.toml requirements.txt run_tests.py scratch/ scratch.py scratch_count_chunks.py scripts/ server_test.log server_test_qa.log test_db.py tests/ tmp_venv/ venv/
frontend/ .env.local .env.local.example .eslintrc.json .gitignore .next/ README.md app/ components/ e2e.js e2e_final.spec.js hooks/ lib/ next-env.d.ts next.config.mjs node_modules/ package-lock.json package.json postcss.config.mjs screenshot.js tailwind.config.ts tsconfig.json tsconfig.tsbuildinfo vercel.json
clones/ alucard/
scripts/ assets/ lib/ office/ reingest.py smoke_test.py
```

### 2. Inference & repeated sentences

- **Direct replies.** A 90-second timeout triggers “Waking up the system, please wait...” and one retry. Failed retries and other errors display “THE SYSTEM IS UNRESPONSIVE.” The UI discards HTTP details (`frontend/lib/api.ts:17–51`, `frontend/app/page.tsx:99–136`). Only input emptied by sanitization gets the backend’s fixed “Even silence has weight” reply without inference (`backend/app/orchestrator.py:129–143`).
- **Generated replies.** Kafka’s prompt gives stock greetings and a 50-word cap. Postprocessing keeps one sentence for greetings and four otherwise (`backend/clones/alucard/config.yaml:9–19`, `backend/app/orchestrator.py:43–69,198–206`). Weak, missing or over-budget retrieval injects “The corridors of my memory…” as context. Generation still runs (`backend/app/prompt_builder.py:152–162,341–381`).
- **Routing.** With `backend/clones/alucard/config.yaml:5–7`, the slash in `meta-llama/llama-4-scout-17b-16e-instruct` selects OpenRouter alone at temperature 0.4 and 120 output tokens. Without overrides, Groq `llama-3.3-70b-versatile` falls back to that OpenRouter model at 0.7 and 512 tokens. Only Groq sets frequency/presence penalties 0.6/0.4. Neither sets top-p (`backend/app/config.py:36–42,57–58,76–84`, `backend/app/llm_client.py:53–98,114–157,210–245`).
- **Retired IDs.** [Groq lists 3.3](https://console.groq.com/docs/models). [Retired](https://console.groq.com/docs/deprecations) `llama-3.1-70b-versatile` occurs only in `backend/tests/test_orchestrator.py:82,96` and `backend/tests/test_router.py:98`. No runtime `llama3-70b-8192` or `llama3-8b-8192` found.
- **Persona.** No loader references `Clone1_PersonaDocument.md:1–75`. Ingestion includes `backend/clones/alucard/persona_v1.txt` when present (`backend/app/ingest.py:191–213`). The cached YAML loader trims identity to a 300-token budget including the wrapper, appends optional examples, and sends context, history and query as the user message. Missing/unreadable YAML or absent prompt gives generic identity. System rules discourage naming Kafka while the query template demands names (`backend/app/prompt_builder.py:37–46,140–149,164–168,177–242,270–285,414–456`).

**Exception and fallback inventory** — paths below are relative to `backend/`.

| File and lines | Behavior |
|---|---|
| `app/llm_client.py:60,69–98,127,157,176–194,223,250–290` | Ignore override errors. Groq null content becomes empty text. Retry provider errors three attempts by default, waiting 15/30 seconds. Close Groq in `finally`. OpenRouter non-200 raises. Exhaustion raises `LLMUnavailableError`. |
| `app/safety.py:31–40`, `app/router.py:119–132,155–176` | Unknown clone 404. Preserve HTTP errors. Provider exhaustion 503. Unexpected chat/ingest errors or zero chunks with errors 500. |
| `app/embedder.py:110–124,134–160,179–180`, `app/vector_store.py:42–46,131–148,219–220,243–244,263–264,282–289` | Empty embeddings yield no vectors or query failure. Quota and other SDK errors raise without retry. Missing DB settings raise before RPC. Search errors return [], counts return 0, deletes return false/0. |
| `app/memory_manager.py:171–176,223–229,320–326,375–381,428–434,496–501,524–528,567–573,585–586` | Empty/stale history, failed reads, invalid entity JSON or no opposites yield []. Empty flush or failed summary yields None. Write/extraction errors logged and swallowed. |
| `app/calendar_sync.py:32–40,90–119,137–155,169–174,200–213,225–226,270–286`, `app/main.py:73–79,93–98` | Missing service skips refresh. Cached errors inject unavailability instructions. Empty schedule normally omitted. Separate fallback quote unused. Bad dates use raw text. Job/scheduler failures logged. |
| `app/ingest.py:65–69,86–95,150–152,165–168,243–255,276–284,338–348` | Reset corrupt state, omit unreadable metadata, skip bad files or report errors. Missing data/no chunks returns stats. Daily cap/quota saves progress. Explicit daily exception propagates. Other runtime errors recorded. |
| `app/prep_corpus.py:113–117`, `app/corpus_budget.py:72–73,90–97`, `scripts/run_ingestion.py:31–33,39–41,52–57` | Skip read/estimate errors. Budget excess raises. CLI pauses on daily limit and exits 1 on other failures. |
| `probe.py:16–17`, `run_tests.py:37–39`, `scratch_count_chunks.py:17–18` | Print failure, exit 1, silently skip respectively. |

### 3. RAG & Supabase

- Ingestion uses 512-token chunks with 64 overlap and batches of 15. Google Gemini `gemini-embedding-001` is hardcoded despite the `gemini-embedding-2` setting. Document/query tasks request 768 dimensions by default (`backend/app/ingest.py:113–121,260,289–291`, `backend/app/embedder.py:39–44,113–117,168–176`, `backend/app/config.py:44–50`).
- `documents` upserts on clone/file/chunk. `match_documents` fetches 20 by clone, deduplicates, filters at ≥0.55 and keeps up to five, retaining the best and sampling the rest (`backend/app/vector_store.py:81–96,126–148,161–187`, `backend/app/config.py:65–69`).
- The client serializes vectors as JSON for pgvector. Only generated columns and uniqueness appear in `backend/scripts/add_unique_constraint.sql:5–13`. Exact deployed column type/dimensions, RPC bodies and RLS status are unverified. No RLS policies or Supabase Auth integration found in the repo. The server uses a shared client (`backend/app/config.py:98–104`, `backend/app/vector_store.py:39–51`).

### 4. Memory & tenancy

- React holds messages. Tab `sessionStorage` holds a UUID. The server accepts a supplied ID or generates 12 hex characters (`frontend/app/page.tsx:27–41`, `frontend/lib/api.ts:7–14,29–34`, `backend/app/router.py:98`). Ten turns live in process per clone/session. The next request after 30 idle minutes triggers a flush. The one-hour guard applies to local history (`backend/app/memory_manager.py:28–32,80–84,111–145,168–202`, `backend/app/orchestrator.py:147–151`).
- **Episodic writes fail.** Flush awaits an async generator, catches the resulting TypeError before `episodic_memory` insertion, then proceeds to entity extraction and clears the buffer (`backend/app/embedder.py:39–44,82`, `backend/app/memory_manager.py:242–258,346–381`).
- **No per-user isolation.** `match_episodic_memory` requests two summaries by clone, accepting similarity >0.5 with no client age filter. `entity_memory` upserts by clone/name and reads five latest by clone. Sessions can share recall. Session end returns a summary without an ownership check (`backend/app/memory_manager.py:405–418,479–488,550–558`, `backend/app/routers/session.py:42–60`).

### 5. Deployment & API

- `render.yaml:4–38` defines free Oregon Python 3.11.9, root `backend/`, pip requirements, Uvicorn on `$PORT`, health at `/health`. Groq, OpenRouter and Gemini secrets are external. Calendar and Supabase entries are commented out. `/opt/render/project/src/clones` points to repo-root `clones/alucard/`, containing only `ingestion_state.json`. Without overrides, this misses `backend/clones/alucard/config.yaml:1–9` and data, selecting generic identity and Groq first (`backend/app/config.py:127–141`).
- `backend/requirements.txt:5–51` pins FastAPI 0.136.3, Uvicorn 0.34.3, Pydantic 2.13.4, Groq 1.4.0, HTTPX 0.28.1, Google GenAI 2.7.0 and Supabase 2.30.1, plus tokenization, calendar, testing and lint tools. `frontend/package.json:5–32` uses Next 14.2.35, React 18, TypeScript 5, Tailwind 3, Markdown, Motion and Playwright. Scripts are dev/build/start/lint.
- **JSON only.** `POST /chat/{clone_id}` accepts `message` (1–2,000 characters) and optional `session_id`. It returns `response, clone_id, session_id, model_used, context_chunks_used, latency_ms`. Also `POST /ingest/{clone_id}` with optional `force`, `GET /health`, `POST /session/end/{clone_id}/{session_id}` and `GET /calendar/status/{persona_id}` (`backend/app/router.py:32–65,89–119,135–198`, `backend/app/routers/session.py:18–42`, `backend/app/routers/calendar.py:18–51`). Next `GET /api/keepalive` posts a chat. The UI parses completed JSON without streaming (`frontend/app/api/keepalive/route.ts:3–13`, `frontend/lib/api.ts:29–44`, `frontend/components/ChatMessage.tsx:6`).
- `AImemory.md:1–47,48–78,79–120,121–127` records investigation, ingestion plans/approvals, QA/coverage and architecture decisions, then v3.0 release notes.

Static audit using `graphify-out/graph.json` and source. `graphify-out/GRAPH_REPORT.md` was absent. Live settings, database and the reported chat symptom were not verified.
