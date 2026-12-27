# Decisions

Judgment calls the agent made instead of stopping to ask. Review them now and then:
tick `[x]` once you agree (or change course and note why). Ralph stops when too many
unticked `high` decisions pile up (`--max-open-decisions`, default 3).

Format: `- [ ] high|low | TASK-ID | decision — why (alternative: …)`

## Open
- [ ] low | TASK-52 | Score temporal compliance by scanning replies with the runtime guard and require operator judgments and embeddings for real retrieval (alternative: use an external judge and embedding provider).
- [ ] low | TASK-51 | Default to 60 minutes and request a save at the first step boundary in the last minute to allow Drive cleanup (alternative: require an explicit duration on every CLI run).
- [ ] low | TASK-49 | Charge legacy reservations at 25 chunks until expiry because batch sizes were unknown (alternative: risk undercounting).
- [ ] low | TASK-48 | Detect explicit long-form wording in the current query and favor brevity on conflicting cues — preserves the existing JSON request schema (alternative: add a length field).
- [x] low | TASK-4 | Use one attempt per provider and Settings for generation defaults — immediate failover bounds calls and avoids stale clone overrides (alternative: retry each provider first)
- [x] low | TASK-5 | Reuse GEMINI_API_KEY for AI Studio and allow blank GOOGLE_MODEL to skip chat there — preserves the existing Google credential contract (alternative: require a separate chat key)
- [x] low | TASK-6 | Require [DONE] for provider stream success — a dropped connection can otherwise look complete (alternative: accept EOF)
- [x] low | TASK-7 | Count retrieved episodes and entities and cite distinct prompt source files — separates memory hits from knowledge retrieval without exposing memory text (alternative: count session messages too)
- [x] low | TASK-9 | Use a caller-supplied stable chunk_key primary key — source and chunk position survive content corrections (alternative: content hash)
- [x] low | TASK-10 | Limit each search channel and results to 80 to match the HNSW search budget (alternative: unbounded lexical candidates)
- [x] low | TASK-11 | Require read committed semantics for anonymous capacity checks — a fixed snapshot can miss commits after waiting on the owner lock (alternative: maintain per-account counters)
- [x] low | TASK-12 | Scope feedback UUIDs to the owner and restrict client reads to metadata — prevents cross-owner ID conflicts and snapshot disclosure (alternative: globally unique message IDs)
- [x] low | TASK-15 | Pin reviewed edition bytes separately from stable source IDs — a changed translation needs fresh review even at the same URL (alternative: trust URL alone).
- [x] low | TASK-17 | Require caller-supplied table and index growth below 200,000,000 total bytes to avoid undercounting storage (alternative: estimate from source files).
- [x] low | TASK-18 | Reserve UTF-8 byte estimates plus overhead and count attempts for a rolling day to avoid tokenizer and reset-time assumptions (alternative: local token counts and calendar days).
- [x] low | TASK-19 | Serialize batch capacity checks and stable-key writes in one service-role RPC — concurrent clients can race between separate reads and writes (alternative: client-side capacity check).
- [ ] low | TASK-21 | Lock embedder.py to gemini-embedding-001 at 512d regardless of stale env overrides — prevents silent 768d/512d mismatch against halfvec(512) (alternative: read model and dimension from Settings at call time)
- [ ] low | TASK-22 | Route alucard retrieval and health counts to knowledge_chunks/hybrid_search_kafka while keeping other clones on legacy documents — avoids mixing 512d and legacy 768d vectors (alternative: migrate all clones at once)
- [ ] low | TASK-23 | Treat duplicate or out-of-range reranker candidate indexes as malformed and fall back to RRF order — prevents duplicate passages and preserves deterministic citations (alternative: deduplicate partial provider ranks)
- [ ] low | TASK-25 | Verify bearer JWTs via stateless Supabase /auth/v1/user and reject POST /session/end with 401/403 — enforces real signature/expiry/anonymous checks without shared client mutation or session-ID authorization (alternative: local JWT decode with shared secret or removing /session/end route)
- [ ] low | TASK-27 | Run 1 initial attempt plus 3 exponential backoff retries (1s/2s/4s) before inserting one deduplicated memory_extraction_dlq row — bounds transient errors while keeping replies non-blocking (alternative: inline synchronous retries)
- [ ] low | TASK-28 | Persist server-verified chat_messages under insert-only owner RLS (migration 005) and forbid client-supplied snapshots on POST /api/feedback — prevents snapshot forgery and cross-owner rating while surviving restarts without service role (alternative: ephemeral in-memory message cache)
- [ ] low | TASK-31 | Map 45/25/15/5/10 to persona dialogue, letters, diaries, literary QA and protective scenes across the corpus — PRD leaves labels open and whole sources may vary in size (alternative: require identical ratios within every split)
- [ ] low | TASK-32 | Reject examples over 2048 tokens and verify packed labels against complete turns — truncation could remove assistant targets (alternative: split long conversations at turn boundaries)
- [ ] low | TASK-36 | Use original Kafka prompts with 25 year and 25 entity cases and synthetic 1–5 persona ratings — covers both guard triggers equally without external datasets (alternative: weight by observed traffic)
- [ ] low | TASK-37 | Use original synthetic examples with one target phrase per response and pooled excess four-grams — deterministic offline scoring without an external judge (alternative: judge-rated slop).
- [x] low | TASK-41 | Drop suspect votes in memory and redact email matches even for unknown domains to avoid retaining private data or refreshing suffix lists online (alternative: persist a quarantine queue).
- [x] low | TASK-42 | Exclude contradictory labels on identical scrubbed pairs and count each replay completion once to prevent inflated thresholds (alternative: count each distinct rating and source).
- [x] low | TASK-43 | Freeze the first private upload per UTC ISO week and require identical bytes on replay to avoid changing an existing review batch (alternative: overwrite on retry).
- [x] low | TASK-44 | Rebuild the canonical weekly replay suffix from the pinned manifest to verify anchors without changing the published schema (alternative: add row provenance fields).
- [ ] low | TASK-47 | Replay all supplied migrations (001–006) twice after the disposable Supabase Auth bootstrap — no 000 SQL exists in this checkout or Git history (alternative: invent a baseline).
