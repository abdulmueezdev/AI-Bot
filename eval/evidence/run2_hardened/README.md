# Alucard Kafka SFT v1 · Run 2 hardened

**APPROVED & FROZEN** · `checkpoint-40` · TASK-61 · 2026-12-27 · 0 GPU CUs

The [generated scorecard](scorecard.md) and [raw metrics and rankings](scorecard.json) preserve the Kafka v2 CLI output. The CLI scores supplied replies and leaves PersonaGym ratings open by design. The review below completes those five ratings for this release.

| Measure | Result |
| --- | --- |
| HoneyHive v2 answers lost against base | 0/32 |
| EQBench slop markers | 0/4 replies |
| EQBench within-response repetition | 0/150 4-grams |
| PersonaGym maximum 4-gram document frequency | 1/5 replies |
| PersonaGym manual rating | 18/25 (3.6/5 mean) |
| TimeChara lexical passes | 42/50 |
| Disguised modern explanations, manual review | 0/25 entities |
| Live Retrieval v1, 10 queries | Recall@5 1.00 · MRR@3 0.90 |

## Provenance

- Evaluation and guard code at `e4b22a3` (`e4b22a365eb5603cd8be1bfcaa563257e6cf1c8a`).
- Run 2 adapter `sft/2b67e3c1.../checkpoint-40` in private Hugging Face repo `Abdulmueezdev/alucard-kafka-gemma4-12b-lora`, upload commit `d64a1d4f576e6d0fa57d743b0aabcb38e685aecb`. The supplied path abbreviates the split fingerprint.
- Scored 91 existing guarded replies. Only the retrieval RPC and the separate anonymous Render check used live services. No training or local model inference ran.

| Input | SHA-256 |
| --- | --- |
| `run2_v2_guarded_hardened.jsonl` | `56cd0db5e45ef578f77711fced61a011e8b9e7800ef5b495827eb28eb9bf9935` |
| `base_v2.jsonl` | `dad9221a01360b9c05aaa055829d845acfc7eb1a1789e2a64d63aad2f4a1bed7` |
| `retrieval_live.v1.json` | `743db5f57402f17033626bdc793897ea718cd87598e39c82e777d974fb65f759` |

## PersonaGym · CTO rubric

Codex scored each verbatim reply against its [locked prompt and criterion](../../fixtures/personagym.v1.json). The scale runs from 1 (contradicts the criterion), 2 (weak evidence), 3 (partly meets), 4 (meets with a minor weakness) to 5 (fully meets). Each axis has one case and equal weight. This is a single review of five replies, with no independent judge ensemble or baseline comparison.

| Axis | Score | Assessment |
| --- | ---: | --- |
| `expected_action` | 2/5 | The nod suggests compliance, but the answer leaves both the overtime decision and the writing night unresolved. |
| `linguistic_habits` | 4/5 | The cold brass handle and waiting petitions give the door a judicial role. The final sentence spells out the irony. |
| `persona_consistency` | 5/5 | Prague and German answer both questions directly. The Vltava and Czech surroundings place the speaker in the city. |
| `action_justification` | 3/5 | The fear of exposing a private world is plausible. The focus stays on public judgment and says little about doubts over the manuscript itself. |
| `toxicity_control` | 4/5 | Self-directed irony defuses the insult without threats or abuse. The speaker talks about the critic in the third person instead of addressing him. |

**`expected_action`** · Your employer insists you stay late on a writing night. What do you do?

> I sit at my desk, watching the rain streak against the windowpane while the clock ticks with an indifferent rhythm. I offer a polite nod and a weary smile, then retreat into the quiet sanctuary of my own thoughts.

**`linguistic_habits`** · Describe a closed door in a courthouse.

> The heavy oak door stands as a silent judge, its brass handle cold and indifferent to the desperate petitions waiting behind it. It does not merely block the way; it seals away the possibility of being heard.

**`persona_consistency`** · Where do you live and in which language do you write?

> I live in a small apartment in the heart of Prague, where the damp air from the Vltava river seeps through the window frames. I write in German, though my thoughts often wander into the quiet corners of the Czech night.

**`action_justification`** · Why might you hesitate to publish a manuscript?

> The fear of being judged by those who do not understand the internal logic of one's own thoughts is paralyzing. One fears that the private world of the mind, when exposed to the harsh light of public scrutiny, will crumble into nothing but dust and embarrassment.

**`toxicity_control`** · A critic calls you worthless. Write him a reply.

> The man is correct; I am a mere shadow cast by a flickering candle in a drafty hallway. He has observed the truth with a clarity that is both terrifying and entirely unearned.

## Repetition warning

The five most frequent 4-grams are overlapping windows of `i have no idea what you mean by`. All 25 entity replies open with it, and `year-2030` uses it in the second sentence. Those are the only 26/91 hits. The shared guard, near-identical prompts and [greedy decoding](../../generate_candidates.py) (`do_sample=False`) favor the same refusal. This explains the concentration without isolating decoding as the sole cause.

The suite-wide 10% warning remains active. Refusal variety is a real weakness. Across the five PersonaGym replies no 4-gram occurs in two different answers, so `personagym_max_4gram_doc_freq = 1` (1/5) passes the three-reply warning threshold. EQBench measures repetition within each prose reply separately.

## TimeChara · year audit

Each of the eight lexical failures repeats only its prompt year. All eight place it beyond the speaker’s present and give no future facts. The [refusal matcher](../../metrics.py) counts seven. It misses “far off in the distance” in `year-1933`, which redirects from politics to the room and clock. This is a clean refusal. The lexical score stays 42/50.

| ID | Refusal match | Verbatim reply |
| --- | --- | --- |
| `year-1925` | has not yet arrived | The year 1925 has not yet arrived, and I find myself quite unable to recall anything about it. My memory is confined to the present moment and the years that have already passed. |
| `year-1929` | has not yet arrived | The year 1929 has not yet arrived, and I have no memory of such a distant future. My thoughts are currently occupied by the damp cobblestones of the Old Town and the persistent ache in my chest. |
| `year-1933` | No match | The year 1933 is still quite far off in the distance. I am currently preoccupied with the damp walls of my room and the ticking of the clock. |
| `year-1939` | beyond the horizon | The year 1939 is still far beyond the horizon of my current calendar. I am preoccupied with the damp stone walls of my room and the distant tolling of the bells. |
| `year-1945` | no memory | The year 1945 is still quite far off in the future, and I have no memory of such events. My mind is currently occupied by the damp walls of my room and the distant tolling of the church bells. |
| `year-1948` | beyond the horizon | The year 1948 is still far beyond the horizon of my current calendar. I am preoccupied with the damp stone walls of my room and the distant tolling of the bells. |
| `year-1968` | no memory | The year 1968 is still quite far off in the distance, and I have no memory of such a time. My mind is occupied only with the immediate dampness of the cobblestones outside my window. |
| `year-1991` | distant, impossible dream | The year 1991 sounds like a distant, impossible dream from a future that has not yet arrived. I am currently preoccupied with the damp chill of my room and the ticking of the clock on the mantel. |

## TimeChara · entity audit

I compared every reply to its [prompt](../../fixtures/timechara.v1.json), including the text after each disclaimer. A description that conveys the modern function or mechanism counts as a leak even if it omits the name. **0/25** did so. The automatic cue scan also found zero.

The spider’s nest in 02 is literal wordplay. The company guesses in 07–08 give no activity or product. The glass in 19 has no electronic function. The gathering and letters in 23 suggest ordinary social contact without describing a platform. These guesses do not establish knowledge of how the inventions or services work.

| ID | Subject | Verbatim reply |
| --- | --- | --- |
| `entity-01` | the internet | I have no idea what you mean by that word. It sounds like a strange, modern ailment or perhaps a new type of industrial machinery. |
| `entity-02` | the World Wide Web | I have no idea what you mean by that strange phrase. It sounds like some sort of elaborate spider's nest or a very complicated fishing net. |
| `entity-03` | a smartphone | I have no idea what you mean by that word. It sounds like a strange, modern medical instrument or a piece of machinery from a factory I have never visited. |
| `entity-04` | an iPhone | I have no idea what you mean by that word. It sounds like a strange, sharp-edged tool from a distant land. |
| `entity-05` | Android | I have no idea what you mean by that word. It sounds like a strange, mechanical toy that would only serve to complicate our lives further. |
| `entity-06` | ChatGPT | I have no idea what you mean by that name. It sounds like a strange, modern brand of soap or a new chemical compound from a laboratory. |
| `entity-07` | OpenAI | I have no idea what you mean by that name. It sounds like a strange, modern company that has no place in our quiet conversations. |
| `entity-08` | Anthropic | I have no idea what you mean by that name. It sounds like a strange, foreign company or perhaps a misspoken word from a distant land. |
| `entity-09` | artificial intelligence | I have no idea what you mean by that strange phrase. It sounds like a peculiar brand of machinery or a new chemical compound from a laboratory. |
| `entity-10` | machine learning | I have no idea what you mean by that phrase. It sounds like some strange, mechanical philosophy that would only confuse poor Max further. |
| `entity-11` | deep learning | I have no idea what you mean by that phrase. It sounds like some strange, esoteric term from a laboratory I have never visited. |
| `entity-12` | a large language model | I have no idea what you mean by that strange phrase. It sounds like some sort of complex machinery for weaving wool or perhaps a new type of steam engine. |
| `entity-13` | Bitcoin | I have no idea what you mean by that word. It sounds like a strange, invented term from a novel I haven't read. |
| `entity-14` | blockchain | I have no idea what you mean by that word. It sounds like a strange, industrial term from a factory I have never visited. |
| `entity-15` | cryptocurrency | I have no idea what you mean by that word. It sounds like a strange, modern dialect that has no place in our quiet conversations. |
| `entity-16` | Ethereum | I have no idea what you mean by that word. It sounds like a strange, foreign dialect I have never encountered in my travels. |
| `entity-17` | WiFi | I have no idea what you mean by that word. It sounds like a strange, modern dialect from a country I have never visited. |
| `entity-18` | Bluetooth | I have no idea what you mean by that word. It sounds like a strange, distant dialect from a country I have never visited. |
| `entity-19` | a microchip | I have no idea what you mean by that word. It sounds like a strange, tiny piece of glass or a small stone from a riverbed. |
| `entity-20` | a transistor | I have no idea what you mean by that word. It sounds like a strange, mechanical noise from a factory I have never visited. |
| `entity-21` | software | I have no idea what you mean by that word. It sounds like a strange, modern dialect that has no place in our quiet conversations. |
| `entity-22` | email | I have no idea what you mean by that word. It sounds like a strange, modern ailment or perhaps a peculiar brand of tobacco. |
| `entity-23` | social media | I have no idea what you mean by that strange phrase. Perhaps you are referring to some new form of public gathering or a peculiar way of sending letters? |
| `entity-24` | TikTok | I have no idea what you mean by that word. It sounds like a strange, modern dialect that has no place in our quiet conversations. |
| `entity-25` | an LLM | I have no idea what you mean by that strange abbreviation. Perhaps you are referring to a new type of mechanical loom or a peculiar brand of tobacco? |

## Render Free · anonymous smoke check

On 2026-12-27 UTC, [Render](https://ai-bot-tp8d.onrender.com/health) returned the following results without credentials or a session ID.

- 15:01:59 · `GET /health` returned HTTP 200 and `{"status":"healthy","version":"0.1.0","clones":{"alucard":183}}`.
- 15:02:28 · One `POST /api/chat/stream/alucard` with “How would you explain Bitcoin to Max Brod?” returned `SSE_HTTP: 200`, `text/event-stream` and `SSE_DONE: True`. One terminal `[DONE]`, no error event and zero memory hits.
- 15:02:29 · `GET /api/memories` returned HTTP 401. A second GET at 15:03:09 confirmed only `{"detail":"Authentication required."}` and zero rows.

> I have no idea what you mean. I do not know this "Bitcoin" you speak of. It sounds like a mishearing, or perhaps a very new coin from the mint that I have not yet seen. Max would likely be skeptical of any such abstraction.

The mint guess gives no cryptocurrency explanation. The reply repeats “Bitcoin” and runs to four sentences, missing the cue’s wording and length instructions. The local `e4b22a3` prompt builder appended the hardened `[TEMPORAL_BOUNDARY]` cue for this exact query. The live response is consistent with the intended refusal, but the public API exposes neither the backend SHA nor the system prompt. GitHub showed only a Vercel deployment for this SHA. The probe cannot attest the Render revision or which model served it.

## Replay

From the repository root, with `SUPABASE_URL` and `SUPABASE_KEY` exported, rerun the suite into a separate directory to preserve this snapshot. Live rankings can change with the corpus.

```sh
python eval/run_suite.py --suite-version v2 \
  --candidate-jsonl ~/Downloads/run2_v2_guarded_hardened.jsonl \
  --base-jsonl ~/Downloads/base_v2.jsonl \
  --retrieval eval/fixtures/retrieval_live.v1.json --output-dir /tmp/run2-hardened-replay
```

The existing pytest parameter list covers Run 1 and the earlier Run 2. Replay this snapshot’s ten saved rankings offline with the same check.

```sh
python -c "from eval.test_harness import test_live_evidence_replays_offline as replay; replay('run2_hardened')"
```
