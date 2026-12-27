# Run 1 · Kafka v1

The original 99 replies came from `candidates.jsonl` (SHA-256 `ded02079d8c60ff0281eb7963c7478cc421c76e993597e1153877f57b1c863bc`). The HoneyHive score uses v1 fixture answers. This run predates neutral routing and has no measured base-model comparison. All 13 TimeChara matches echo years in the questions. The guard counts a refusal that repeats a year as a match.

## Live Retrieval v1

We reviewed passages in the 183-row Supabase corpus and chose ten questions before ranking. Three cover *Die Verwandlung*, three cover *Poetics*, two cover *Apology of Socrates* and two cover *Apollo and Daphne*. Four judgments include overlapping chunks containing the target passage, for 14 relevant keys total. The unity-of-plot judgment includes the chunk that states the distinction and the one that also explains it.

The fixture contains 512-dimensional `gemini-embedding-001` vectors made with `RETRIEVAL_QUERY`. The read-only `hybrid_search_kafka` RPC returned all 14 keys within the top five. The first relevant key ranked first eight times and second twice. The saved JSON includes the rankings for offline verification.

With `SUPABASE_URL` and `SUPABASE_KEY` exported, rerun from the repository root into a fresh directory.

```sh
python eval/run_suite.py --candidate-jsonl ~/Downloads/candidates.jsonl \
  --retrieval eval/fixtures/retrieval_live.v1.json --output-dir eval/replay
```

For a new comparison, use `--suite-version v2` on both CLIs. Generate the base JSONL with `--base-only` and the candidate with `--adapter-path`. Pass both files to the scorer with `--base-jsonl` and `--candidate-jsonl`. Use separate output files and scorecard directories for runs with and without `--with-temporal-guard`.
