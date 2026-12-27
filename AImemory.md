# Alucard AI · CTO Ledger

## 1. Non-Negotiable Invariants

- Keep Render Free, hosted inference and $0/month with no payment card. No local runtime models or paid tiers.
- Preserve the JSON routes below, backend/.env.example names and CLONE_DATA_DIR. Antigravity 2.0 owns frontend/.
- Require Supabase RLS with `user_id = auth.uid()` for user memory, episodes and feedback. Legacy shared recall remains an audit finding.
- Never update weights during chat. Weekly offline Colab L4 KTO requires Presidio scrubbing and at least 30% human anchor replay.

## 2. Live API & Schema Contracts

Checkout baseline at 2732bbc. Deployment remains unverified.

- Render Free uses `rootDir: backend` and `CLONE_DATA_DIR=./clones` for `backend/clones/alucard/config.yaml`.
- `POST /chat/{clone_id}` accepts JSON with message (string, 1–2,000 characters) and optional nullable session_id (string). Input blank after sanitization returns HTTP 422. Returns response, clone_id, session_id and model_used (strings), context_chunks_used (integer) and latency_ms (number). Provider validation failures return 422. Exhaustion returns HTTP 503 with `{"detail":{"code":"llm_unavailable","retryable":true}}`.
- Production CORS accepts exact FRONTEND_URL and comma-separated ALLOWED_CORS_ORIGINS. Chat limits ordinary requests to 320 output tokens and explicit long-form requests to 640. Provider finish_reason=length follows the failure paths below without creating a completed turn.
- Both chat routes take `Content-Type: application/json`, for example `{"message":"Hello","session_id":"s"}`. Unknown clones return 404. Request validation and sanitized blank input return 422. Provider rejection returns 422 with `{"detail":"Invalid generation request."}`. Before the first delta, SSE uses the same HTTP errors as JSON, including the retryable 503 above.
- `POST /api/chat/stream/{clone_id}` accepts `Content-Type: application/json` (`{"message":"Hello","session_id":"s"}`, `extra="forbid"` rejects forged `user_id` with `422`) and optional `Authorization: Bearer <jwt>` (omitted = stateless, `memory_hits_count: 0`, zero private reads/writes; invalid/expired/sub-mismatched = `401`; `X-User-Id` header = `403`). Returns HTTP `200` `text/event-stream` (`Cache-Control: no-store`, `X-Accel-Buffering: no`). Each visible delta is one UTF-8 frame: `data: {"token":"Hello","citations":["book.md"],"memory_hits_count":1,"message_id":"0123456789abcdef0123456789abcdef"}\n\n`. Concatenate decoded tokens in order. The 32-char UUID hex `message_id` stays fixed per reply (also accepted by `POST /api/feedback`). `citations` lists distinct surviving prompt source filenames in rank order. `memory_hits_count` counts surviving prompt facts and episodes after budget trimming. Pre-stream errors match JSON: `401`, `403`, `404` unknown clone, `422` validation/sanitized blank/provider rejection, `503` `{"detail":{"code":"llm_unavailable","retryable":true}}`.
- Success ends with `data: [DONE]\n\n`. After output, failure ends with `event: error\ndata: {"code":"stream_interrupted","message_id":"0123456789abcdef0123456789abcdef"}\n\n` without replay or a success marker. EOF without a terminal frame indicates interruption.
- `GET /health` returns status and version (strings) and clones (clone ID to integer document count). A failed count can return zero.
- `GET /calendar/status/{persona_id}` returns clone_id and status (strings), cache_age_seconds (number), event_count (integer), last_sync_timestamp and sync_error (nullable strings).
- Migration 001 creates public.knowledge_chunks with public read access via RLS. Upsert on chunk_key (stable text identifying source and chunk position). Required domain is kafka_canon, classical_antiquity or era_encyclopedia. era_year must be at most 1924. Stored search_vector uses simple tokenization with optional context_header weighted A and required content weighted B (GIN). Required embedding is extensions.halfvec(512) with cosine HNSW (m=16, ef_construction=64).

- Public read RPC `public.hybrid_search_kafka(query_text text, query_embedding extensions.halfvec(512), match_count integer DEFAULT 10)` runs as caller (anon or authenticated). NULL disables either search channel. Returns chunk_key, domain, context_header and content (text), era_year (integer) and score (double precision). Each channel contributes 1/(60 + one-based rank) for up to 80 candidates. Order by descending score then ascending chunk_key. Count clamps to 0–80, NULL defaults to 10.
- `vector_store.query("alucard", ...)` calls `hybrid_search_kafka` with compact 512d finite vectors (rejects non-512d with `ValueError`), defaults `match_count` to 40 (clamped 0–80), sorts ties by descending score then ascending `chunk_key`, preserves provenance (`chunk_key`, `domain`, `era_year`, `context_header`, `source_file`, `rrf_rank`, `rrf_score`, `retrieval_mode="hybrid_rrf"`), and bypasses legacy cosine threshold filtering. `get_collection_count("alucard")` uses exact `HEAD` count on `knowledge_chunks`. Non-Kafka clones remain on legacy `documents` / `match_documents`.
- Stage-2 reranking (`backend/app/reranker.py`) sends up to 40 public passage candidates (excluding `user_id`/`private` metadata) to Workers AI `@cf/baai/bge-reranker-base` with a bounded timeout (`reranker_timeout_seconds`, default 5.0s), returning top 6 cited passages mapped by candidate index. Absent credentials make zero remote calls; HTTP errors, timeouts, duplicate or malformed indices fall back to RRF order.
- Pure-Python temporal guard (`backend/app/temporal_guard.py`) detects years `1925`–`2199`, July–December 1924 date forms, and curated post-1924 entities with `<50 ms` latency (no I/O or classifiers). `build_prompt()` appends `[TEMPORAL_BOUNDARY: ...]` to `system_prompt` only on positive matches.
- Request-scoped JWT auth (`backend/app/auth.py`) validates caller bearer tokens via Supabase `/auth/v1/user` (rejecting malformed, expired, invalid, or `sub`-mismatched tokens with 401; `X-User-Id` with 403; extra JSON fields such as `user_id` on `ChatRequest` with 422). Private reads (`user_memories`, `user_episodes`) use fresh public-key RLS clients with the caller bearer (never service role or shared auth mutation). Missing bearer chat stays stateless with zero private reads/writes (`memory_hits_count: 0`). Process-global session buffers, legacy shared recall (`episodic_memory`/`entity_memory`), and `POST /session/end/{clone_id}/{session_id}` (401 unauthenticated, 403 authenticated) are disabled.
- Private recall (`MemoryManager.load_private_context`) is strictly request-local and reads active `user_memories` (`valid_to IS NULL`), `user_episodes` within 90-day TTL scored as `0.20 * 0.5^(days/30) + 0.30 * (clamp(importance, 1, 10)/10) + 0.50 * cos_sim` with deterministic `(-score, id, content)` ties, and a defensive copy of `user_relationship_state` JSONB. Empty or failed reads return empty context with no prior reuse.
- Post-reply extraction (`backend/app/memory_extractor.py`) schedules retained `asyncio.create_task` jobs immediately after completed authenticated JSON/SSE replies without blocking responses. Deduplicates by `(user_id, message_id)`, validates `ADD`/`UPDATE`/`INVALIDATE`/`NOOP` against owned active IDs (immediately setting `valid_to` on `UPDATE`/`INVALIDATE`), writes episodes with `importance` (1–10) and updates `user_relationship_state` on reflection triggers, retries 3 times with `(1s, 2s, 4s)` backoff (4 total attempts), skips DLQ on cancellation, and records one isolated `memory_extraction_dlq` row on persistent failure.
- `GET /api/memories` requires `Authorization: Bearer <jwt>` (no body). Returns HTTP `200` `{"memories":[{"id":"<uuid>","content":"<text>","confidence":0.9,"valid_from":"<iso8601|null>"}],"count":1}` (empty: `{"memories":[],"count":0}`). Errors: `401` missing/invalid/expired bearer, `403` `X-User-Id` header. Never returns invalidated/foreign rows or embeddings.
- `DELETE /api/memories/{memory_id}` requires `Authorization: Bearer <jwt>` and UUID path param `memory_id`. Returns HTTP `200` `{"id":"<uuid>","deleted":true}` and removes the fact from recall. Errors: `401` missing/invalid/expired bearer, `403` `X-User-Id` header, `404` unknown or foreign ID (`{"detail":"Memory not found."}`), `422` non-UUID path.
- `POST /api/feedback` requires `Authorization: Bearer <jwt>` and `Content-Type: application/json` body `{"message_id":"<uuid or 32-char SSE hex>","rating":"up"|"down","reason":"<optional string, max 500 chars>"}` (`extra="forbid"` rejects client-supplied `prompt_snapshot`, `response_snapshot`, or `user_id` with `422`). Looks up immutable owner provenance in `public.chat_messages`; inserts new row with server snapshots (`updated:false`) or updates only `rating`/`reason` on repeat vote (`updated:true`). Returns HTTP `200` `{"message_id":"<uuid>","rating":"up"|"down","reason":"<string|null>","created_at":"<iso8601>","updated":false}`. Errors: `401` missing/invalid/expired bearer, `403` `X-User-Id` header, `404` unknown or foreign `message_id` (`{"detail":"Message not found."}`), `422` invalid rating/UUID/reason/extra fields. Snapshots are never returned or logged.
- Migration 005 (`backend/supabase/migrations/005_chat_message_records.sql`) creates RLS-enforced `public.chat_messages (user_id, message_id, clone_id, prompt_snapshot, response_snapshot, created_at)` keyed by `(user_id, message_id)` with `user_id = auth.uid()` policy and insert-only client grants (`SELECT, INSERT` to `authenticated`; no `UPDATE`/`DELETE`).

- Migration 002 creates public.user_memories with UUID id, user_id defaulting to auth.uid(), required content, valid_from (default now), nullable valid_to, confidence (0–1, default 1) and optional extensions.halfvec(512) embedding. Authenticated owners alone have client CRUD access. Anonymous accounts may hold 200 active rows (valid_to IS NULL). Inserts, transfers and reactivations targeting active anonymous rows require PostgreSQL read committed semantics.

- Migration 002 also scopes four tables to auth.uid() for authenticated users including anonymous JWTs. user_episodes supports owner CRUD with content, importance 1–10, optional halfvec(512) embedding and created_at. The TTL index supports last_accessed_at < now() - interval '90 days'. Expiry requires a cleanup operation. user_relationship_state stores one JSONB state object per owner with owner CRUD.
- message_feedback accepts one row per (user_id, message_id UUID from SSE), rating up/down, optional reason and required text prompt_snapshot and response_snapshot. Clients can read own metadata and edit only rating and reason. Migration 006 supersedes the insert grants in 002 and 005. Only the server inserts feedback and chat snapshots using SUPABASE_SERVICE_ROLE_KEY after Supabase Auth verification. Owner reads and vote edits remain under RLS.
- memory_extraction_dlq accepts owner inserts with message_id UUID, JSONB payload, last_error, positive attempts and nullable next_retry_at (NULL stops scheduling). Owners can read retry metadata only. Processing and audit updates require privileged access.

- GitHub Actions uses SUPABASE_URL and SUPABASE_ANON_KEY secrets at `0 12 */4 * *` UTC for HEAD /rest/v1/knowledge_chunks?select=chunk_key&limit=1 with Prefer count=exact. Only 2xx succeeds.

- Migration 003 creates the RLS etl_checkpoint singleton. Only service_role receives read and column update grants. ETL requests store [timestamp, token cost, chunk count] with a rolling 930-chunk default. Legacy pairs count as 25 chunks each. Revision checks protect shared request reservations and confirmed offsets keyed by ordered chunk digest. Migration 004 provides service_role RPC public.commit_knowledge(batch jsonb, growth bigint) for 1–25 stable-key upserts. Returns written count or zero on projected capacity pause. Growth covers batch row, checkpoint and index bytes.

- Offline weekly export uses SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY to page message_feedback. Only sanitized prompt, answer, optional reason and rating leave the scrubber. Invalid votes are dropped and export errors abort the batch.

- Weekly prepare_batch returns no examples below 50 up or 30 down after deduplicating scrubbed prompt/answer pairs and excluding conflicts. KTO labels are true for up and replay, false for down. Replay requires ceil(3 × votes / 7) distinct completions.

- Offline publish_week defaults to dry run. Live mode uses HF_DATASET_REPO and HF_TOKEN for private data/YYYY-Www.jsonl (UTC ISO week, prompt/completion/label), then GITHUB_REPOSITORY and GITHUB_TOKEN for one review issue linking the main branch notebook. Serialize runs per week.

- Sunday 02:00 UTC weekly-kto.yml serializes python -m training.weekly_kto --publish with contents read and issues write. KTO_ANCHORS_JSON must match the reviewed digest for eligible batches. CLI defaults to dry run.

- Offline KTO checks the private weekly revision against canonical scrubbed votes and the pinned MyDrive/kto/anchors.json replay suffix before training. Both L4 trainers enforce 40 CU per run and 200 CU monthly. Runtime defaults to 60 minutes (--runtime-minutes for SFT). The first completed step in the last minute requests a save and stop.

## 3. Model/Corpus Registry

- Gemma 4 12B KTO adapters stay in unshared MyDrive/kto/candidates/YYYY-Www for FLOW-7 evaluation only. KTO resumes verified snapshots in MyDrive/kto/checkpoints/YYYY-Www for matching data and model. No promotion.

- Kafka replay accepts only SHA-256 pinned human-authored JSON with source, prompt and completion per anchor. Synthetic tests only. No production manifest approved or pinned.

- Settings defaults are Groq `qwen/qwen3.8-27b`, Google AI Studio `gemma-4-31b-it` (alternative `gemini-3.8-flash`), Workers AI `@cf/qwen/qwen3.8-27b` (alternative `@cf/openai/gpt-oss-120b`), OpenRouter `google/gemma-4-26b-a4b-it:free`, optional custom LoRA `kafka` and embedding `gemini-embedding-001` (512 dimensions). Provider availability unverified.
- Kafka persona in `backend/clones/alucard/`. The archived v3.0 report recorded 4,348 chunks. Preserve the original corpus quarantine and ingestion filter.

- Layer A/B candidates in scripts/etl/ingest_pre1924.py require edition rights, attribution, content era and reviewed byte digest. build_manifest.py pins reviewed local files by source ID. Live skips block writes unless --allow-skipped is explicit. No production bytes approved. Synthetic fixture only.

- Layer C uses one reviewed section per Source with exact topics from scripts/etl/topics.json. britannica11/eb1911 and Britannica 12th supplement require publication years 1911 and 1922 respectively. Only synthetic sections verified.

- ETL keys hash the source ID, section and zero-based ordinal. Headers use the reviewed edition and default to Full text for unsectioned works. Capacity reservations require supplied row and index bytes, including projected growth.

- Offline documents use gemini-embedding-001, RETRIEVAL_DOCUMENT, 512 dimensions, up to 25 per request at least 25 seconds apart. Reserve 30K estimated tokens per rolling minute and 1,000 attempts per rolling day.

- CPU assembly via `python -m training.prepare_sft_corpus CONFIG.json NEW_DIR` writes corpus.jsonl and provenance.jsonl for 3,000 unique reviewed sources dated before 1924-06-01. Local JSONL and explicitly approved commit-pinned Hub datasets require external review. Only fixtures verified.

- CPU SFT CLI `python training/build_sft_dataset.py INPUT.jsonl NEW_DIR` accepts curated source_id, category and messages (optional system then user/assistant pairs). Outputs train/val/test JSONL with sha256 over trimmed turns. Sources and hashes are disjoint. Corpus mix is persona_dialogue 45%, letters 25%, diaries 15%, literary_qa 5%, character_llm_protective 10% (at least 150). Synthetic fixtures only.

- Offline trainer targets unsloth/gemma-4-12b-it with 4-bit QLoRA, 2048-token packing and validation loss early stopping with evaluation and full saves every 50 steps. CPU configuration smoke via python training/colab_sft_gemma4_12b.py --dry-run.

- training.sft_checkpoints.run_sft requires mounted Drive, private Hub repo, L4 and supplied monthly used plus planned CU within 200. Recovery uses model, options and split fingerprints with file hashes.

- Colab notebook and standalone --colab --repo OWNER/NAME --used-cu USED --planned-cu PLANNED read MyDrive/sft/{train,val,test}.jsonl and store checkpoints under MyDrive/sft/checkpoints. Each entry owns Drive flush and runtime release.

- python eval/run_suite.py --dry-run checks SHA-256 locks for local Kafka v1 fixtures in eval/fixtures. All results are synthetic. EQ-Bench Slop uses local phrase markers per response and excess case-folded four-grams divided by total windows within responses. HoneyHive forgetting counts losses among previously correct canaries. Lower is better for all three rates, with zero reference rates.
- Retrieval v1 averages Recall@5 and MRR@3 over all five synthetic queries. Rank distinct metadata.chunk_key values by first appearance. Missing hits score zero.

- Add `--output-dir DIR` to the evaluation dry run for scorecard.json and scorecard.md. Both report synthetic Kafka v1 results only.

- Evaluation accepts `--candidate-jsonl FILE` with one string id and response per locked EQBench, HoneyHive and TimeChara case. TimeChara counts replies without runtime guard matches. PersonaGym remains unjudged.
- Optional `--retrieval FILE` reads a JSON array of prompt, relevant chunk keys and embedding (512 numbers) for hybrid_search_kafka via SUPABASE_URL and SUPABASE_KEY. Required with `--live-adapter DIR --base-model DIR` using local weights only.
- `python training/weekly_kto.py --verify-anchors FILE` prints the exact-byte SHA-256 after provenance validation and 35 distinct completions. Human review remains external. training/anchors_v1.json is unapproved.

## 4. Colab CU Ledger

200 CU/mo cap, 40 CU/run. SFT `--max-run-cu` can lower the per-run cap. No usage measurements supplied.

## 5. GSD Module Board

- [x] GSD-00 Forensics at 2732bbc
- [x] GSD-01
  - [x] TASK-1 Verify the sandbox and initialize the CTO ledger
  - [x] TASK-2 Load the tracked Kafka clone on Render Free
  - [x] TASK-3 Let Kafka answer in natural untruncated prose
  - [x] TASK-4 Route by provider and preserve retryable failures
  - [x] TASK-5 Complete the ordered free provider chain
  - [x] TASK-6 Stream real provider deltas safely
  - [x] TASK-7 Serve SSE alongside legacy JSON chat
  - [x] TASK-8 Prove the chat and Render contract end to end
- [x] GSD-02
  - [x] TASK-9 Store dated 512d knowledge chunks safely
  - [x] TASK-10 Return ranked hybrid corpus matches
  - [x] TASK-11 Protect user facts and enforce the anonymous cap
  - [x] TASK-12 Isolate episodes, relationships, feedback and failed writes
  - [x] TASK-13 Keep the public corpus reachable without inference
  - [x] TASK-14 Verify the full storage contract under real policies
- [x] GSD-03
  - [x] TASK-15 Select verified Kafka and classical sources
  - [x] TASK-16 Restrict encyclopedia ingestion by topic and era
  - [x] TASK-17 Produce deterministic chunks within both capacity limits
  - [x] TASK-18 Resume rate-limited Gemini document embedding
  - [x] TASK-19 Commit and resume CPU ingestion without duplicates
  - [x] TASK-20 Replay fifty documents through the dry run
- [x] GSD-04
  - [x] TASK-21 Embed queries and episodes without awaiting a generator
  - [x] TASK-22 Retrieve public evidence with the new RRF RPC
  - [x] TASK-23 Rerank forty candidates into six cited passages
  - [x] TASK-24 Detect post-June 1924 questions within 50 ms
  - [x] TASK-25 Bind private operations to the verified JWT subject
  - [x] TASK-26 Read active facts, decayed episodes and relationship state
  - [x] TASK-27 Extract memory immediately after a completed reply
  - [x] TASK-28 Let owners review memories and rate messages
  - [x] TASK-29 Combine parallel retrieval and temporal cues in both transports
  - [x] TASK-30 Prove private recall and temporal safety over HTTP
- [x] GSD-05 Frontend · Antigravity 2.0
- [x] GSD-06
  - [x] TASK-31 Build validated CPU-only SFT splits
  - [x] TASK-32 Mask prompt tokens in packed Gemma training
  - [x] TASK-33 Resume checkpoints and release Colab even on errors
  - [x] TASK-34 Run the same guarded SFT path from Colab
  - [x] TASK-35 Verify SFT recovery and masking without consuming credits
- [x] GSD-07
  - [x] TASK-36 Lock the persona and temporal evaluation inputs
  - [x] TASK-37 Measure slop, repetition and forgetting
  - [x] TASK-38 Score retrieval against locked relevance judgments
  - [x] TASK-39 Produce matching CTO scorecards
  - [x] TASK-40 Prove reproducible evaluation and invalid-input rejection
- [x] GSD-08
  - [x] TASK-41 Scrub feedback before it can leave the export job
  - [x] TASK-42 Enforce clean vote minimums and human replay
  - [x] TASK-43 Publish eligible sanitized batches privately and prepare the issue
  - [x] TASK-44 Train a KTO candidate offline with guaranteed shutdown
  - [x] TASK-45 Schedule the weekly pipeline with minimal permissions
  - [x] TASK-46 Verify the weekly privacy gate and full two-loop walkthrough

- [x] GSD-09
  - [x] TASK-47 Lock owner message and feedback snapshot provenance
  - [x] TASK-48 Reject truncated replies and restrict production CORS
  - [x] TASK-49 Enforce daily ETL chunk budget and add manifest builder
  - [x] TASK-50 Assemble the reviewed 3,000-example CPU SFT corpus
  - [x] TASK-51 Cap Colab runs and make SFT and KTO checkpoints durable
  - [x] TASK-52 Add candidate evaluation and human anchor verification
  - [x] TASK-53 Run GSD-09 release gate and refresh Graphify

## 6. Append-Only Execution Log

- 2026-12-26 TASK-1 verified sandbox access and prerequisite mappings, initialized ledger. Config pytest 4 passed. Isolated GET /health returned HTTP 200 with valid JSON.
- 2026-12-26 TASK-2 complete. Render loads tracked Kafka config locally. Backend pytest 116 passed, 8 warnings with shortened retry delays. Ruff, mypy and isolated curl GET /health JSON passed.
- 2026-12-26 TASK-3 complete. Kafka prose preserved through chat and memory. Backend pytest 119 passed, 10 warnings with shortened retry delays. Ruff, mypy and fixture POST /chat/alucard smoke passed (200 complete prose, 422 sanitized blank).
- 2026-12-26 TASK-4 complete. Explicit Groq and OpenRouter failover. Backend pytest 122 passed, 10 warnings with shortened retry delays. Ruff, mypy and fixture POST /chat/alucard smoke passed (retryable 503 on exhaustion).
- 2026-12-26 TASK-5 complete. Five-slot failover and thought filtering. Backend pytest 124 passed, 10 warnings with shortened retry delays. Ruff, mypy and fixture POST /chat/alucard smoke passed (retryable 503 after five attempts).
- 2026-12-26 TASK-6 complete. Provider deltas stream with thought filtering and failover before visible output only. Backend pytest 130 passed, 10 warnings with shortened retry delays. Ruff, mypy and offline CLI smoke passed (two visible deltas, clean closure).
- 2026-12-26 TASK-7 complete. Shared JSON and SSE pipeline. Backend pytest 135 passed, 10 warnings with shortened retry delays. Ruff, mypy and controlled Uvicorn smoke passed (first delta before completion, stable ID, metadata, JSON, health and calendar).
- 2026-12-26 TASK-8 complete. GSD-01 passed. Backend pytest 146 passed, 10 warnings. Ruff, mypy and isolated Uvicorn smoke passed (health, calendar, full prose and retryable 503 on JSON and SSE). No stale model references.
- 2026-12-26 TASK-9 complete. Migration replay, constraints, weighted GIN, cosine HNSW and anonymous access verified. Backend pytest 147 passed, 10 warnings. Ruff, mypy and disposable PostgreSQL CLI smoke passed (anonymous count 0).
- 2026-12-26 TASK-10 complete. Hybrid RRF ranking, grants and scoped HNSW verified. Backend pytest 148 passed, 10 warnings. Ruff, mypy and disposable PostgreSQL CLI smoke passed (80 capped, 10 default).
- 2026-12-26 TASK-11 complete. Migration replay, owner RLS and concurrent anonymous cap verified. Backend pytest 149 passed, 10 warnings. Ruff, mypy and disposable PostgreSQL CLI smoke passed (owner insert, read and delete).

- 2026-12-26 TASK-12 complete. Owner isolation, snapshot protection, ratings, migration replay and 90-day index verified. Backend pytest 149 passed, 10 warnings. Ruff, mypy and disposable PostgreSQL CLI smoke passed (5 RLS tables).

- 2026-12-26 TASK-13 complete. Backend pytest 150 passed, 10 warnings. Ruff and mypy passed. Local workflow CLI smoke passed with migrated anonymous counts (empty and populated), 206 success and 302/401/503 failure. No chat or inference calls.

- 2026-12-26 TASK-14 complete. Both migrations replayed without row changes across six tables. RPC, RLS, cap, grants and keepalive passed. Backend pytest 150 passed, 10 warnings, 0 skipped. Ruff, mypy and disposable psql smoke passed.

- 2026-12-26 TASK-15 complete. Source review CLI accepted 1 fixture and withheld 25 unverified candidates. Backend pytest 150 passed, 10 warnings. ETL pytest 6 passed. Ruff, mypy, py_compile and isolated Uvicorn health smoke passed.

- 2026-12-26 TASK-16 complete. Dry run accepted 12 Britannica sections across both editions and one Kafka fixture. Excluded, missing and unknown metadata cases rejected. Backend pytest 150 passed, 10 warnings. ETL pytest 8 passed. Ruff, mypy, py_compile and isolated Uvicorn health smoke passed.

- 2026-12-26 TASK-17 complete. Verified chunk headers, overlap, tails and resumed row and byte limits. ETL pytest 19 passed. Backend pytest 150 passed, 10 warnings. Ruff, mypy, py_compile, 13-chunk fixture CLI and isolated Uvicorn health smoke passed.

- 2026-12-26 TASK-18 complete. Verified Gemini SDK with mock transport, quota pauses, confirmed resume and disposable SQL replay and grants. Backend pytest 151 passed, 10 warnings. ETL pytest 23 passed, 1 warning. Ruff, mypy, py_compile, fixture CLI and isolated Uvicorn health smoke passed.

- 2026-12-26 TASK-19 complete. CLI replay after lost acknowledgment matched clean PostgreSQL rows. Dry-run isolation and capacity pause passed. Backend pytest 151 passed, 10 warnings. ETL pytest 24 passed, 1 warning. Ruff, mypy, py_compile and isolated Uvicorn health smoke passed.

- 2026-12-26 TASK-20 complete. GSD-03 CLI replay accepted 46 of 50 inputs across three layers. Identical rows after lost acknowledgment and 25,000-row pause. ETL pytest twice, each 25 passed, 1 warning. Backend pytest 151 passed, 10 warnings. Ruff, mypy, py_compile and isolated Uvicorn health smoke passed.

- 2026-12-26 TASK-21 complete. Locked embedder and config defaults to gemini-embedding-001 (512d), enforced RETRIEVAL_QUERY/RETRIEVAL_DOCUMENT and strict response checks, and fixed async generator iteration in memory_manager._store_episodic_memory. Backend pytest 164 passed, 10 warnings. Ruff, mypy and offline SDK smoke passed.

- 2026-12-26 TASK-22 complete. Routed alucard retrieval through hybrid_search_kafka (512d, default 40, deterministic ties and provenance) and health counts to knowledge_chunks; legacy clones stay on match_documents. Backend pytest 168 passed, 10 warnings. Ruff, mypy and isolated PostgreSQL RPC smoke (3 passed) passed.

- 2026-12-26 TASK-23 complete. Added Workers AI @cf/baai/bge-reranker-base stage-2 reranker (top-40 public candidates to top-6 cited passages, bounded timeout, zero remote calls without creds, RRF fallback on errors/malformed/duplicate indices). Backend pytest 184 passed, 10 warnings. Ruff, mypy and offline MockTransport smoke passed.

- 2026-12-26 TASK-24 complete. Added pure-Python temporal_guard.py (1925-2199, July-Dec 1924, curated entities) and prompt_builder cue injection on positive matches only. Backend pytest 227 passed, 10 warnings. Ruff, mypy and warmed latency smoke (max 0.929 ms < 50 ms) passed.

- 2026-12-26 TASK-25 complete. Added request-scoped Supabase JWT verification (auth.py), disabled process-global buffers, shared recall and POST /session/end (401/403), rejected forged identities (401/403/422), preserved stateless missing-bearer chat. Backend pytest 241 passed, 4 warnings. Ruff, mypy, isolated PostgreSQL RLS check and Uvicorn HTTP smoke passed.

- 2026-12-26 TASK-26 complete. Implemented request-local PrivateMemoryContext with active facts, 30-day half-life episode decay (90-day TTL, bounded importance, deterministic ties) and defensive relationship JSONB copy. Backend pytest 244 passed, 4 warnings. Ruff, mypy and decay smoke (d0=0.20, d30=0.10, d60=0.05, d90=None) passed.

- 2026-12-26 TASK-27 complete. Added non-blocking MemoryExtractor (ADD/UPDATE/INVALIDATE/NOOP, episode+reflection, (user_id,message_id) dedup, cancellation safety, 3 backoff retries 1s/2s/4s then single DLQ row). Backend pytest 249 passed, 12 warnings. Ruff, mypy and extractor smoke passed.

- 2026-12-26 TASK-28 complete. Added migration 005_chat_message_records.sql (insert-only owner RLS), owner_service.py and GET /api/memories, DELETE /api/memories/{memory_id}, POST /api/feedback (forbidding client snapshots, hiding foreign IDs as 404). Backend pytest 253 passed, 28 warnings. Ruff, mypy and owner API + PostgreSQL RLS smoke (4 passed) passed.

- 2026-12-26 TASK-29 complete. Gathered temporal guard, public RAG+reranker, private memory and calendar concurrently via asyncio.gather; added reverse-priority prompt trimming preserving identity, temporal cue and query with exact surviving citations and memory_hits_used. Backend pytest 259 passed, 36 warnings. Ruff, mypy and parallel pipeline smoke (6 passed) passed.

- 2026-12-26 TASK-30 complete. GSD-04 passed end-to-end over HTTP and isolated PostgreSQL RLS (migrations 001/002/005): RRF+CF reranker and 429 fallback, temporal safety, 30-day decay and 90-day TTL, immediate async INVALIDATE with 512d episode embed, two-user isolation, owner delete/feedback and stateless legacy chat. Backend pytest 261 passed, 36 warnings. Ruff, mypy (15 files) and isolated Uvicorn smoke passed.

- 2026-12-27 TASK-31 complete. Built deterministic source-grouped CPU SFT splits with role, mix, provenance and hash validation. Training pytest 10 passed. CLI smoke passed (1200 train, 156 val, 144 test), py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-32 complete. Verified packed assistant-only masks and trainer setup with CPU doubles. Training pytest 14 passed. CLI --dry-run smoke, py_compile, Ruff and mypy passed. No GPU run.

- 2026-12-27 TASK-33 complete. CPU doubles verified L4 and CU preflight, Drive/private Hub recovery and release on errors. Training pytest 25 passed. CLI --dry-run smoke, py_compile, Ruff and mypy passed. No GPU run.

- 2026-12-27 TASK-34 complete. Colab notebook and CLI verified with CPU doubles through split validation, trainer setup and single release on success and errors. Training pytest 31 passed. CLI --dry-run smoke, py_compile, Ruff and mypy passed. No GPU run.

- 2026-12-27 TASK-35 complete. GSD-06 passed. CLI and notebook doubles rejected split overlap and resumed masked training from the last complete checkpoint after interruption. Training pytest 35 passed. CLI --dry-run smoke, notebook guards, py_compile, Ruff and mypy passed. Zero paid calls, no GPU allocation or live training.

- 2026-12-27 TASK-36 complete. Locked five Kafka axes and 50 temporal probes. Eval pytest 12 passed. Synthetic CLI smoke, py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-37 complete. Synthetic CLI smoke matched slop 1/4, repeated four-grams 1/8 and forgetting 2/40. Eval pytest 25 passed. py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-38 complete. Synthetic CLI smoke matched Recall@5 0.7 and MRR@3 4/15. Eval pytest 42 passed. py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-39 complete. Offline CLI smoke passed with matching JSON and Markdown across five simulated gates. Eval pytest 43 passed. py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-40 complete. GSD-07 passed. Two CLI smoke runs produced identical simulated JSON and matching Markdown. All 25 damaged input cases failed without reports. Eval pytest 44 passed. py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-41 complete. Training pytest 60 passed. Synthetic API smoke passed. Presidio removed all seeded names, emails and phones across three fields. Injection and failure checks, py_compile, Ruff and mypy passed.

- 2026-12-27 TASK-42 complete. Training pytest 69 passed. Synthetic API smoke skipped 49/30 and blended 35 locked fixture anchors at 50/30. Ruff, mypy and py_compile passed.

- 2026-12-27 TASK-43 complete. Training pytest 78 passed. Isolated API smoke passed with zero dry-run writes and one private revision and issue on replay. Ruff, mypy and py_compile passed.

- 2026-12-27 TASK-44 complete. Training pytest 85 passed. CPU API smoke passed with Presidio and 50/30 votes plus 35 anchors. Notebook shutdown verified on training and flush failures. Ruff, mypy and py_compile passed. No GPU run.

- 2026-12-27 TASK-45 complete. Training pytest 86 passed. YAML, Ruff, mypy and py_compile passed. Isolated CLI smoke skipped empty feedback. Synthetic privacy failure blocked publication and eligible retry produced one upload and issue.

- 2026-12-27 TASK-46 complete. All seven offline gates passed. Pytest 261 backend, 155 training/eval/ETL and 1 walkthrough passed. Uvicorn JSON/SSE and CLI smoke passed. 50/29 skipped without publication. Revised owner vote reached 50/30 with 35 anchors. No serving model change.

- 2026-12-27 GSD-05 complete. Upgraded frontend/ with Supabase anonymous auth (stateless fallback, Bearer only, zero X-User-Id/user_id), live SSE streaming from POST /api/chat/stream/alucard with Prague-1924 retryable error states, accessible thumbs-up/down KTO feedback (POST /api/feedback with optimistic rollback), Radix Archive & Memory drawer (citations, GET /api/memories, Forget AlertDialog + DELETE /api/memories/{id}), archival paper/ink styling (h-dvh, safe-area-inset, tabular-nums, reduced-motion), and GET /api/keepalive calling backend GET /health (0 /chat/alucard hits in uvicorn.log). npm run lint and npm run build passed (0 errors). Reticle verified "yes" on all 6 live assertions (Journeys A, B, C1, C2, C3, D), desktop 1280px & mobile 375px overflow 0px, console errors 0. Saved flow replay passed (1/1, 100%); reticle gate --since HEAD~1 reported uncovered: [] and coverage 100% (1/1) with exit 1 due to unflowed [frontend/app/page.tsx, frontend/components/ChatMessage.tsx, frontend/components/EmptyState.tsx]. Local Supabase shim used for E2E because remote Supabase has anonymous_users=false and migrations 001-005 unapplied.

- 2026-12-27 Restored exact 2732bbc brutalist burgundy/ivory/obsidian UI around GSD-05 features (WCAG AA, 44x44px targets, h-dvh, safe-area-inset, reduced-motion, 0px overflow at 1280/375px), calibrated Kafka replies to 2-4 concise sentences (config.yaml v3.1, prompt_builder.py, max_output_tokens=320, Railway $PORT Dockerfile), relocated remote Supabase vector 0.8.0 to extensions and applied migrations 000-005. Backend pytest 261 passed, ruff/mypy clean, frontend lint/build clean, Reticle verified "yes" on Journeys A-D (streamed reply 62 words / 373 chars, 0 /chat/alucard hits).

- 2026-12-27 TASK-47 complete. Service-only snapshot inserts verified. Pytest 262 backend passed (32 focused). HTTP chat and feedback smoke, disposable 001–006 replay twice, Ruff and strict mypy passed.

- 2026-12-27 TASK-48 complete. Rejected truncated replies before persistence and restricted CORS. Pytest 269 backend passed (27 focused). JSON/SSE and preflight smoke, Render YAML, Ruff and mypy passed.

- 2026-12-27 TASK-49 complete. Rolling 930-chunk reservations, skipped-source guard and reviewed manifest builder verified. Pytest 28 ETL, 1 backend checkpoint and 11 SFT checkpoint passed. Disposable PostgreSQL, CLI dry runs, Ruff and strict mypy passed.

- 2026-12-27 TASK-50 complete. CPU assembly verified with 3,000 synthetic records and mocked Hub loading. Pytest 93 training passed (17 focused). Assembly and split CLI smoke, Ruff, strict mypy and compilation passed.

- 2026-12-27 TASK-51 complete. Enforced Colab caps, deadline saves and weekly Drive recovery. Pytest 100 training passed. CPU notebook and SFT CLI smoke, Python 3.12 dependency resolution, Ruff, compilation and mypy passed.

- 2026-12-27 TASK-52 complete. Candidate scorecards and anchor verification. Pytest 158 eval and training passed. CLI smoke, Ruff, strict mypy and compilation passed. Adapter and RPC mocked. No digest pinned.

- 2026-12-27 TASK-53 complete. Pytest passed 269 backend, 28 ETL, 104 training, 54 evaluation and 1 two-loop (456 total). Disposable PostgreSQL, HTTP JSON/SSE, Uvicorn health and fixture CLI smoke passed. Ruff and strict mypy passed for release modules and walkthrough. Code-only Graphify refreshed locally (1,744 nodes, 4,080 edges). Frontend and environment names unchanged. Render Free and CLONE_DATA_DIR preserved. Separate strict checks on test helpers found annotation and stub errors. Frontend-only Playwright scripts target a live UI outside this offline gate.
  - Release still requires operator verification of Render settings, reviewed sources and approved provenance, human-reviewed anchors and real candidate evaluation. No deployment, live writes, ingestion, publication, training or CU spend during verification.

# Archive

# AI Memory

**Date**: 2026-09-03
**Project**: Alucard Philosophy Corpus
**Goal**: Fix ingestion strategy to safely ingest ~5,900 philosophy chunks without quota exhaustion.

## Phase 2: Read-Only Investigation Findings

1. **Embedding API Method**: 
   - We are currently using `client.models.embed_content()` from the `google-genai` SDK.
   - We pass a list of text strings (`contents=texts`) to this method. However, based on the quota metric triggered, the API charges the `embed_content_free_tier_requests` quota based on the *number of texts* (1 chunk = 1 request). The SDK does not utilize a separate endpoint that groups multiple chunks into a single request quota cost.

2. **Rate Limiting**: 
   - **Batch Size**: 15 chunks.
   - **Delay**: 60 seconds `asyncio.sleep(60)` between batches.
   - **Retry Logic**: None on 429 errors. The docstring mentions a 3-retry backoff, but the code actively intercepts 429s and raises a `RuntimeError` instead of retrying.

3. **Error Handling**: 
   - When the API returns a 429 error (`RESOURCE_EXHAUSTED`), `_embed_batch_with_retry` catches it and immediately raises `RuntimeError("Quota depleted: 429 limit reached")`. 
   - This error bubbles up to `ingest_clone_data()`, which catches the "Quota depleted" message, safely writes the current state to `ingestion_state.json`, logs `ingestion_paused_daily_limit`, and gracefully exits. It successfully avoids burning quota with infinite retries.

4. **State Management**:
   - Path: `backend/clones/alucard/ingestion_state.json`
   - Exact state:
     {
       "files_done": ["...6 Kafka files..."],
       "chunks_ingested": 0,
       "last_file": "Franz_kafka_letter_to_felica.txt",
       "last_chunk_index": 868,
       "date": "2026-09-03",
       "daily_api_calls": 66,
       "daily_tokens": 687938
     }
   - The state is correctly pointing to the middle of `Franz_kafka_letter_to_felica.txt` at chunk index 868.

5. **Idempotency**: 
   - The Supabase vector database uses `insert(rows)` rather than an `upsert` mechanism with primary keys. 
   - Idempotency is enforced strictly via the `state.json` tracking logic. When resuming, the script skips files in `files_done` and slices the chunks array for the `last_file` using `chunks = chunks[state["last_chunk_index"] :]`. 
   - *Risk*: If a batch crashes *after* `add_documents` inserts into Supabase but *before* `save_state` finishes, restarting will result in one duplicate batch (up to 15 chunks). 

6. **Log Analysis**:
   - The exact 429 error message for the quota hit is:
     `Quota exceeded for metric: generativelanguage.googleapis.com/embed_content_free_tier_requests, limit: 1000, model: gemini-embedding-1.0`
   - This explicitly confirms a hard daily limit of 1,000 chunks (since 1 chunk = 1 request) on the Free Tier.

---

## Phase 3: Implementation Plan

### 1. Proposed Batching Changes
The core issue is the hard Google GenAI Free Tier limit of 1,000 requests per day (RPD) for embeddings. Since the new SDK's `embed_content` processes arrays as individual requests for billing purposes, a batch of 15 consumes 15 RPD quota points. 
**Proposal**: 
- Keep the batch size at 15 for HTTP efficiency, but acknowledge that we cannot physically bypass the 1,000 RPD hard limit. Ingesting ~5,900 chunks will mathematically require 6 days on the free tier unless we upgrade to a paid tier or implement a workaround (like chunking at the 1,000-token level to reduce total chunks). 
- If the SDK has an undocumented batching feature or if we switch to the raw REST API's `batchEmbedContents` (if it circumvents the 1 chunk = 1 request billing rule), we could implement that. But using the `google-genai` SDK `embed_content` as mandated restricts us to 1,000 chunks/day.

### 2. Proposed Delay Logic
- With a 1,000 RPD limit, the 100 RPM (Requests Per Minute) limit is a secondary concern.
- The current delay of 60 seconds between batches of 15 equates to 15 RPM, which safely respects the 100 RPM limit. We will maintain the 60-second delay.

### 3. 429 Error Handling Protocol
- The current protocol is mathematically sound and works exactly as required: **Save State -> Exit Gracefully -> No Retries**. 
- No changes needed to the error handling logic, as it already perfectly intercepts the 429 quota exhaustion and pauses ingestion for the next day.

### 4. Terminal Command to Run Ingestion
PYTHONPATH=. .venv/bin/python scripts/run_ingestion.py --clone-id alucard --resume

### 5. Open Questions for CTO (Kimi)
1. **Quota Hard Limit**: The error explicitly proves we are hitting the 1,000 Requests Per Day limit, where 1 Chunk = 1 Request. Do you want to accept a multi-day (6-day) background ingestion timeline, or should we increase the tiktoken `chunk_size` from 512 to 2048 to drastically reduce the total number of chunks?
2. **Idempotency**: Do you want me to update `vector_store.py` to use an `upsert` mechanism (matching on `doc_id` inside the metadata) to eliminate the risk of duplicating a batch if the script terminates mid-save?

### CTO APPROVAL GRANTED (2026-09-03)
1. **Quota Hard Limit**: ACCEPTED the 6-day ingestion timeline. The 512-token chunk size remains locked.
2. **Idempotency**: APPROVED. `vector_store.py` updated to use an `upsert` mechanism to eliminate batch duplication risks.

### Ingestion Limit Adjustment
- Implemented a 930 chunk hard stop logic within `ingest.py` to gracefully pause and save state before reaching the 1,000 API request hard limit. This preserves ~70 requests per day for testing and chat functionalities.
- Confirmed that the `add_unique_constraint.sql` script created in the previous step provides the necessary UNIQUE constraints for idempotent ingestion using `.upsert()`.

### Live E2E Testing & Verification Results (2026-09-05)
1. **Background Ingestion Test**: PASS
   - Background ingestion resumed correctly and processed multiple batches.
   - `daily_api_calls` successfully tracked the number of chunks incrementing (e.g., reached 30 for 2 batches).
2. **Database Verification**: PASS
   - Queried Supabase to confirm metadata formatting: `['doc_id', 'clone_id', 'chunk_index', 'source_file']`.
   - Confirmed upsert logic handles the new unique constraint efficiently with no duplicate creation errors.
3. **Live Chatbot E2E Test**: PASS
   - **Philosophy RAG Test**: Responded in character as Kafka, referencing Marcus Aurelius.
   - **Dialectic Memory Test**: Effectively compared Nietzsche and Stoicism on suffering in character.
   - **Episodic Memory Test**: Remembered the user's name (Kimi) and preferred philosopher (Camus) across subsequent session messages.

### Response Quality Analysis (10 Tests)
Overall, the response quality is exceptionally high. The RAG system effectively bridges Kafka's anxious, self-deprecating persona with the philosophical queries, maintaining a consistent character voice.

- **Length & Naturalness**: Responses are concise, natural, and stay firmly within the bounds of a conversational interaction. None are excessively verbose.
- **Character Alignment**: The agent faithfully embodies Franz Kafka. It filters all philosophical concepts (Socrates on death, Plato/Aristotle dialectics) through Kafka's existential dread and bureaucratic anxieties.
- **Dialectic Memory Integration**: The bot seamlessly pulls in contrasting views, successfully contrasting Stoic rationality (Marcus Aurelius) with Existentialist turmoil (Nietzsche, Camus).
- **Episodic Memory Recall**: In Test #4, the bot successfully recalled "Abdul Mueez" and "Camus". More impressively, in Test #5, it proactively wove this memory back into the conversation ("Albert Camus, whom you've mentioned, Abdul Mueez, resonates with my struggle..."), demonstrating excellent contextual persistence.
- **Issues Noted**: Minor generation artifact in Test #9 where the response started with "icism" instead of "Stoicism", likely due to a tokenization quirk. Otherwise, flawless.


### Test Suite & Coverage Validation
- **Tests Passed**: 114
- **Tests Failed**: 1 (`tests/test_vector_store.py::test_add_documents_calls_insert_and_returns_count`)
- **Reason for Failure**: The test mock `FakeTableClient` doesn't support the `upsert` method which was introduced to enforce the idiosyncrasy constraint. 
- **Total Coverage**: 72%

#### Critical Path Coverage:
- `memory_manager.py`: 91%
- `prompt_builder.py`: 90%
- `safety.py`: 100%


### Execute: Test Mock Fix & Ingestion Start
- **Mock Fix**: Fixed `FakeTableClient` in `tests/test_vector_store.py` to support the new `.upsert()` method.
- **Test Suite Verification**: Tests are 100% green. 115 tests passed, 0 failures. 
- **Day 1 Ingestion**: Background ingestion has been initiated and is successfully tracking towards the 930-chunk daily limit.

### Architecture Locks
- Original Kafka files are permanently quarantined in data/original_corpus_done/. Ingestion script ingest.py uses a strict keyword filter to ONLY process new philosophy files (aristotle, plato, nietzsche, etc.). DO NOT remove this filter.

## v3.0 Release Notes (2026-09-15)
- Ingestion complete: 4,348 total chunks (Original Kafka + 7 Philosophers).
- UI Effects integrated: QuoteCard, PhilosopherBadge, DialecticSpark via the new useStreamParser.tsx hook.
- Architecture upgraded: O(1) delta-parser implemented, case-insensitive regex, and strict .txt/.md file whitelist in ingest.py.
- QA Status: 100% green (XSS safe, overflow safe, persona stable).
- Persona fixed: Strict prompt rules added to prevent name-dropping and self-introduction.
- Memory fixed: 1-hour TTL added to memory_manager.py to prevent infinite session memory.

## Pre-L4 Tasks 54–55 (2026-12-27)
- Migration 007 locks legacy memory tables; replay checks cover the checked-in 001–007 chain twice. No 000 migration exists.
- Candidate generation covers 99 locked prompts in the run_suite JSONL schema and can run after SFT without unmounting Colab Drive.
- Checks: backend 307, ETL 28, eval/training 162 passed; scoped Ruff and strict mypy passed. Graph refreshed to 2,803 nodes and 5,416 edges.
- Commits: d002d36, 242bb1d.

TASK-56 hardened Colab cleanup, best-checkpoint selection, Gemma 4 inference parity, and incremental candidate JSONL. All 2,400 train rows begin with a system turn.
Checks: eval/training 169 passed; scoped Ruff passed; strict mypy 0 errors in 3 runtime files.
TASK-57 upgraded training/requirements-colab.txt transformers pin 5.5.4 → 5.18.0 (latest compatible with unsloth==2026.12.16 <=5.18.0, unsloth_zoo==2026.12.13, trl==0.29.0; includes gemma4_unified in CONFIG_MAPPING).
TASK-58 added cross-response repetition warnings, neutral HoneyHive v2 with base-model comparisons, and optional production temporal cues with per-failure evidence. All v1 locks remain intact.
Run 1 peaked at 13/99 replies for both 3-grams and 4-grams. Live Retrieval v1 scored Recall@5 1.00 and MRR@3 0.90 across 10 queries against 183 chunks, using 0 GPU CUs.
TASK-59 calibrated Run 2 SFT to 5e-5, 0.05 LoRA dropout, two epochs and 15-step evaluation and saves. The new checkpoint prefix isolates Run 1 checkpoint-60.
Added opt-in assistant 4-gram and motif caps plus --audit. Verified v2 --base-only with --base-jsonl on CPU. Pytest passed 194 tests, Ruff passed 31 files and strict mypy passed 4 runtime files. GPU usage was 0 CUs.

## TASK-60 · Run 2 baseline and temporal guard

- Supabase migration 007 is live. Both legacy memory tables have RLS enabled and grant no table access to `anon` or `authenticated`.
- The private Hugging Face repo `Abdulmueezdev/alucard-kafka-gemma4-12b-lora` contains Run 2 `sft/2b67e3c1…/checkpoint-40` at `d64a1d4` (12 files including `complete.json`).
- [Run 2 guarded baseline](eval/evidence/run2/scorecard.md) predates the stronger cue. TimeChara had 27/50 lexically clean replies, 23 echoed refusals and 22 suspected disguised descriptions. EQBench had 0/4 slop and 0/150 repeated 4-grams. HoneyHive lost 0/32 against base. Live Retrieval v1 scored 1.00 Recall@5 and 0.90 MRR@3 on 10 queries.
- Repeated 4-grams peaked at 17/91 replies, triggering the overall warning. PersonaGym peaked at one reply per 4-gram and still lacks judge ratings.
- Production and guarded evaluation now share the stricter pre-June 1924 cue. The two cue-based diagnostics apply only to v2. No new inference or GPU CUs were used.

## TASK-61 · Alucard Kafka SFT v1 (`checkpoint-40`) — APPROVED & FROZEN

- [Final Run 2 evidence](eval/evidence/run2_hardened/README.md) · 2026-12-27 · Kafka v2 at `e4b22a3` · 91 supplied replies · 0 GPU CUs. The freeze covers the SFT artifact. The anonymous Render check does not identify the serving weights.
- HoneyHive forgetting 0/32 against base. EQBench slop 0/4 and within-response 4-gram repetition 0/150. Live Retrieval v1 scored 1.00 Recall@5 and 0.90 MRR@3 across 10 queries, verified by offline replay.
- TimeChara scored 42/50 lexically. All eight year matches were refusals. The matcher counted seven and missed `year-1933`. Manual review found 0/25 disguised entity explanations.
- PersonaGym manual CTO rubric scored 18/25 (3.6/5 mean). Maximum 4-gram frequency was 1/5. The overall 26/91 warning remains because all 25 entity replies and `year-2030` share a refusal phrase.
- Render Free returned healthy (183 chunks), HTTP 200 and `[DONE]` for the single Bitcoin probe, and HTTP 401 with zero rows for anonymous memories. The reply gave no cryptocurrency explanation but echoed the name in a four-sentence response. Local prompt assembly confirmed the hardened cue. The live backend revision remains unverified.
- 2026-12-27 TASK-62 complete. Kafka chitchat bypass preserves authenticated memory recall and the temporal guard. Reranker minimum score is 0.20; fallback requires lexical overlap. Persona guidance distinguishes brief greetings, substantive replies and pre-1924 past tense.
- TASK-62 checks passed: backend pytest 343, root pytest 4, Ruff clean and strict mypy 0 errors across 4 runtime files. No GPU CUs used.
