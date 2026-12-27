# Project Structure

```
.github/workflows/    CI, scheduled Supabase corpus count and weekly KTO preparation
backend/              FastAPI service
  app/                Chat, retrieval, memory and ingestion
    routers/          Calendar, session and owner memory/feedback endpoints
  clones/             Tracked personas and corpus data
  scripts/            Backend operations
  supabase/migrations/ PostgreSQL corpus and tenant memory schemas, indexes, RLS and snapshot grants
clones/               Legacy root clone assets
eval/                 Evaluation CLI, shared reply metrics, local adapter and hybrid retrieval inputs, locked fixtures and regression tests
frontend/             Next.js client
  app/                Pages and API routes
  components/         Interface components
  hooks/              React hooks
  lib/                Shared client utilities
scripts/              Repository maintenance and smoke checks, including test_two_loop.py (backend and KTO dependencies)
  etl/                CPU source review, build_manifest.py byte pinning, storage.py ingestion and README.md commands, embedding.py quota and resume, chunks.py windows and capacity, topics.json policy and dry-run fixtures
  office/             Document tools
training/             requirements-colab.txt trainer pins, CPU SFT corpus preparation and split builder, packed Gemma trainer, guarded Colab notebook and CLI, checkpoint recovery and CPU regression tests, anchor_manifest.py validation and unapproved anchors_v1.json template, offline Presidio feedback export, private weekly dataset publication and issue notification, guarded offline KTO notebook and adapter training
scratch/              Document generation experiments
```
