# Prerequisites for the two-loop upgrade

The directive authorizes sandbox development and offline verification. Provided means supplied or reported by the operator. TASK-1 checks actual sandbox access. Planned rows describe test infrastructure and integration contracts. They make no claim about live credentials, pricing, model availability or deployment.

| ID | Item | Why needed | Tier | Owner | How to verify | Status | Approved |
|---|---|---|---|---|---|---|---|
| P-1 | Checkout, sbx, Codex login | Run Ralph | required | user | Host launches Ralph. Inside it verify Git HEAD, readable graph, AImemory.md and writable project | provided | CTO directive |
| P-2 | Python and API test environment | Backend smoke | required | agent | TASK-1 checks backend/requirements.txt, pytest, Ruff, mypy and curl of /health against Uvicorn using dummy settings | planned | — |
| P-3 | Provider request fixtures | Free failover | required | agent | TASK-4 exercises Groq and OpenRouter transports, TASK-5 adds Google, Cloudflare and optional adapter | planned | — |
| P-4 | Disposable PostgreSQL with vector extension, auth roles and two JWT identities | SQL and RLS integration | required | agent | TASK-9 verifies halfvec and HNSW settings. TASK-11 tests authenticated, anonymous JWT and missing identity | planned | — |
| P-5 | Rights manifest, CPU corpus fixtures and quota counters | Reproducible ETL | required | agent | TASK-15 validates provenance, TASK-18 exercises batch limits, TASK-20 replays 50 inputs | planned | — |
| P-6 | Training manifests, CPU fixtures and Colab lifecycle doubles | Test without GPU allocation | required | agent | TASK-31 checks split provenance. TASK-33 forces failure during save and cleanup | planned | — |
| P-7 | Locked benchmark sets | Reproducible dry run | required | agent | TASK-36 validates benchmark integrity and deterministic fixtures | planned | — |
| P-8 | Synthetic votes, trusted anchors and offline Presidio | Verify privacy before release | required | agent | TASK-41 runs actual scrubber against seeded sensitive fields, TASK-42 validates human anchor provenance | planned | — |

## Configuration boundary

Keep the backend Settings loader and backend/.env.example as the single template. Preserve GROQ_API_KEY, OPENROUTER_API_KEY, GEMINI_API_KEY, SUPABASE_URL, SUPABASE_KEY, ENVIRONMENT, LOG_LEVEL, CHROMA_PERSIST_DIR and CLONE_DATA_DIR. Use GROQ_MODEL and OPENROUTER_MODEL overrides. Document new Google and Cloudflare model overrides, Cloudflare account and token, CUSTOM_LORA_BASE_URL and any optional adapter auth where consumed. Never copy live env files into fixtures.

Use public Supabase client configuration plus each verified bearer for user traffic. Keep privileged export or ingestion credentials out of FastAPI. Keepalive needs only read access to public corpus counts. Workflows use scoped secrets for the export, private HF dataset and GitHub issue creation. Colab needs approved Drive and private Hub destinations plus an available L4 within the CU ledger. Test via isolated fixtures. Never print credentials or include them in URLs.

## Host release checks

Before any live use, confirm free/no-card access, endpoint and model IDs, rate limits, database capabilities and available bytes, edition rights and dates, SFT bucket mapping, anchor provenance, private destinations and training budget. Refuse unverified sources and fail closed on missing permissions. Record an unavailable required sandbox check as BLOCKED with the exact host check to run. No live import, issue, publish, deployment or GPU run is part of a dry run.
