# CPU corpus ingestion

Run from the checkout root. In Colab select a CPU runtime and prefix each
shell command with `!`. In GitHub Actions use a checked-out Ubuntu runner
with Python and these commands in a shell step.

```sh
python -m pip install -r backend/requirements.txt
python scripts/etl/ingest_pre1924.py --dry-run --fixtures
python scripts/etl/build_manifest.py metadata.json --output reviewed.json
python scripts/etl/ingest_pre1924.py --dry-run --manifest reviewed.json
```

After human review, supply metadata.json as a JSON array matching the Source fields in ingest_pre1924.py.
Use local UTF-8 paths relative to the working directory, unique source IDs
and content dated through 1924. The builder computes reviewed_sha256 from exact
bytes, checks any supplied digest and sorts by source_id. Keep the order and files fixed across
restarts. Dry runs report acceptance, rejection reasons and chunk counts
without connecting to Gemini or Supabase. Fixtures are dry-run only.

For authorized ingestion, the target needs migrations 001, 003 and 004.
Inject GEMINI_API_KEY, SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY from
Colab Secrets or trusted Actions secrets into the job environment only.
Set ROW_BYTES and INDEX_BYTES to conservative positive growth bounds for
a whole batch of up to 25 chunks, including checkpoint growth in ROW_BYTES.
Use the same command for initial ingestion and recovery in either environment.

```sh
python scripts/etl/ingest_pre1924.py --resume --manifest reviewed.json \
  --row-bytes "$ROW_BYTES" --index-bytes "$INDEX_BYTES"
```

Skipped sources stop writes with exit 2 unless --allow-skipped is explicit.
Pending rows also give exit 2. The shared rolling 24-hour limit defaults to
--max-chunks-per-day 930 and charges attempts, including failed calls.
Legacy requests count as 25 chunks until expiry.
Retry after quota recovery or capacity review. A lost acknowledgment can
consume another embedding request on replay. The database merges matching
keys and the checkpoint advances only after a confirmed batch.
