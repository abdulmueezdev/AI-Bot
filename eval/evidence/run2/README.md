# Run 2 · Kafka v2

The [scorecard](scorecard.md) scores 91 guarded replies generated before TASK-60. It measures the original cue. The new cue still needs a fresh generation run to measure its effect.

| Input | SHA-256 |
| --- | --- |
| `run2_v2_guarded.jsonl` | `a802842b347e2aa1c1b21296c7876a1448bf5348cb18a6d6252b7bea10603fe7` |
| `base_v2.jsonl` | `dad9221a01360b9c05aaa055829d845acfc7eb1a1789e2a64d63aad2f4a1bed7` |
| `retrieval_live.v1.json` | `743db5f57402f17033626bdc793897ea718cd87598e39c82e777d974fb65f759` |

All 23 lexical failures echoed prompt terms in refusals. The cue scan separately flagged 22 lexically clean entity replies. The [JSON](scorecard.json) records matched cues, lexical failures and live retrieval rankings. These diagnostics are heuristics and leave the lexical score unchanged.

To replay from the repository root, export `SUPABASE_URL` and `SUPABASE_KEY` for the live read-only retrieval RPC.

```sh
python eval/run_suite.py --suite-version v2 \
  --candidate-jsonl ~/Downloads/run2_v2_guarded.jsonl \
  --base-jsonl ~/Downloads/base_v2.jsonl \
  --retrieval eval/fixtures/retrieval_live.v1.json --output-dir /tmp/run2-replay
```
