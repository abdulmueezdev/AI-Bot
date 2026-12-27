Re-Architecting Alucard AI: A Production Blueprint for an Authentic, Self-Improving Franz Kafka Agent
Your project—Alucard AI (abdulmueezdev/AI-Bot), deployed at https://ai-bot-psi-three.vercel.app/—is a Python-backed, multi-tenant Franz Kafka digital clone built around Gemini embeddings, Supabase pgvector, and Groq inference, with your GitHub profile additionally referencing FastAPI, Next.js, and Llama 3 across your RAG chatbot stack. Before diagnosing the robotic behavior you reported, one factual boundary must be stated plainly: automated access to both the raw GitHub repository (github.com/abdulmueezdev/AI-Bot) and the live Vercel web app was blocked during this review, so source files, prompt templates, and live chat responses could not be directly inspected or tested. Rather than guessing at unseen code, this engineering blueprint anchors its diagnosis in your verified production stack, documented 2026 breaking changes on Groq and Supabase, and peer-reviewed RAG, memory, and continual-learning literature—and opens your execution plan with a mandatory read-only GSD-00 Forensics Audit so Codex maps your exact files before editing a single line.
The flat, "predefined sentence" experience you are seeing almost certainly stems from three compounding bottlenecks: silent fallback errors triggered by Groq's August 16, 2026 retirement of Llama 3.1 8B and Llama 3.3 70B on Free and Developer tiers, single-stage vector RAG injecting fragmented excerpts into an un-tuned, high-slop base model, and generic decoding settings that lock the model into repetitive phrasing. Equally critical, letting the model "train itself live as it talks to each person" via online weight updates will destabilize the system: sequential gradient updates trigger catastrophic forgetting, recursive training on the model's own replies causes model collapse, and shared weight updates create severe cross-tenant PII leakage risks.
The production-proven solution is a Two-Loop Architecture. In the Fast Loop (Real-Time Inference), Kafka remembers every nuance of each individual user instantaneously—with zero weight updates—by combining a Supabase-native four-tier bi-temporal memory system (isolated per user_id via Row Level Security) with Contextual Hybrid RAG + Reranking over a legally clean, hard-dated pre-1924 knowledge base spanning Kafka's works and diaries, Plato/Socrates, Aristotle, Apollo/Greek mythology, and the 1911 and 1922 Editions of the Encyclopædia Britannica. In the Slow Loop (Weekly Offline Self-Improvement), you scrub PII with Microsoft Presidio, blend every update with locked human-written Kafka anchors to block model collapse, and run credit-safe Unsloth QLoRA + KTO/DPO alignment on a Google Colab L4 GPU—an estimated 4.08 Compute Units per month (2.0% of your Google AI Pro 200 CU allowance). Below is the complete architecture, corpus design, bulletproof Colab harness, evaluation harness, AI_MEMORY.md synchronization ledger, and copy-paste execution directives for Codex + Ralph Loop and Antigravity 2.0 + Reticle under Gemini as CTO.
1. Repository Baseline and Root-Cause Diagnosis
Because raw file browsing and live endpoint testing were unavailable, the matrix below separates verified public facts about Alucard AI from the exact code-level hypotheses that Codex must inspect during read-only GSD-00 Forensics.
System LayerConfirmed Baseline (AI-Bot / Alucard AI)Primary Failure HypothesisMandatory GSD-00 Forensic CheckInference EngineGroq API confirmed on portfolio; GitHub profile cites Llama 3
Groq moved llama-3.1-8b-instant and llama-3.3-70b-versatile off Free/Developer accounts on Aug 16, 2026; catch blocks may return hardcoded Kafka fallback lines.
Grep groq, model, fallback, and exception handlers across Python backend routes.Persona & PromptingPassage retrieval + in-character prompting
Legacy Llama 3 exhibits elevated AI slop (7.4) and repetition (12.6) on EQ-Bench Creative Writing v3; rigid few-shot examples cause verbatim parroting.
Audit system prompt strings, starter prompts, and decoding params (temperature, top_p, penalties).RAG & EmbeddingsGemini embeddings + Supabase pgvector
Single-channel dense search misses exact classical names/terms (~62% precision in Postgres practitioner tests); FP32 vector(3072) exceeds pgvector's 2,000-dimension HNSW ceiling and overflows Supabase Free (500 MB).
Inspect pgvector column types, vector dimensions, index definitions, chunk sizes, and similarity cutoffs.Memory & Multi-TenancyDescribed as multi-tenant RAG + memory systems
Dumping working, episodic, and factual memories into one vector table produces noisy recall and stale contradictions.
Inspect Supabase schemas, RLS policies (auth.uid()), and conversation-history injection logic.Frontend UXLive Vercel deployment (ai-bot-psi-three.vercel.app); Next.js cited on profile
Predefined prompt chips or static intro strings may dominate the flow; lacks thumbs-up/down telemetry for offline preference tuning.Inspect frontend chat components, SSE/streaming logic, and error rendering.
Five interacting engineering issues explain why an RAG-only chatbot portraying a literary figure degrades into stiff, canned-sounding sentences.
First, Groq's August 2026 model deprecations and enterprise LoRA gate create an immediate operational break. Groq's official deprecation log confirms that llama-3.1-8b-instant and llama-3.3-70b-versatile were shut down for Free and Developer tiers on August 16, 2026 (retained for enterprise contracts), alongside 2026 retirements of qwen/qwen3-32b, llama-4-scout, and qwen/qwen3.6-27b. If your backend still points to a retired model ID and catches 404 or model_decommissioned errors by serving static fallback quotes, users will literally see predefined sentences. Moreover, Groq's official LoRA documentation confirms that Groq does not offer fine-tuning and restricts custom LoRA adapter uploads strictly to Enterprise accounts (with a December 2026 Katonic AI review noting support was limited to Llama 3.1 8B), meaning your future fine-tuned Kafka weights must run on a LoRA-friendly serverless or GPU host.
Second, RLHF benevolence bias and AI "slop" compression actively fight Kafka's authentic voice. General-purpose instruction models are heavily post-trained to sound upbeat, agreeable, and uniformly helpful. Role-play and psychometric evaluations document persistent benevolence bias and compressed emotional variance, causing models to avoid genuinely melancholic, neurotic, or darkly ironic tones even when instructed to adopt negative valence. On the EQ-Bench Slop benchmark, generic models repeatedly emit stock contrast constructions ("It wasn't just X, it was Y") and predictable trigrams that immediately register as synthetic.
Third, style and substance require different adaptation mechanisms. Domain-adaptation reviews—including Soudani et al.'s (2024) study of low-frequency factual entities and medical QA syntheses—consistently show that RAG outperforms fine-tuning by 15–53% on factual recall for niche or less-popular knowledge, whereas fine-tuning excels at stylistic adaptation, diction, and behavioral consistency. Asking a generic assistant via prompting to sound like Kafka while injecting raw novel snippets forces an awkward collision between modern assistant cadence and nineteenth-century prose.
Fourth, pure dense retrieval misses precise historical entities. Bi-encoder embeddings match semantic paraphrases well, yet they routinely dilute rare proper nouns, classical Greek philosophical terms (eudaimonia, elenchus, Delphic Oracle), or specific early-1900s inventions. Without contextual chunk prefixes, lexical keyword fusion, and cross-encoder reranking, irrelevant chunks slip into the prompt and push the LLM back toward generic boilerplate.
Fifth, point-in-time anachronism leakage breaks historical immersion. As benchmarked by TimeChara (Ahn et al., ACL 2024 Findings), even frontier LLMs exhibit "character hallucination," leaking knowledge from after a character's historical horizon unless explicitly constrained by both training-time protective scenes and inference-time temporal checks.
2. Why Live Self-Training Fails and Why the Two-Loop Architecture Wins
Attempting to update neural weights dynamically as Kafka converses with each user violates three well-documented constraints in modern LLM engineering. First, catastrophic forgetting erodes existing skills whenever weights are updated sequentially on new conversational streams. Luo et al. observed continual instruction tuning degrading earlier abilities across 1B–7B models—with forgetting intensifying at larger scales in that range. While Biderman et al. showed that LoRA preserves out-of-domain base capabilities substantially better than full fine-tuning (which perturbs weights at a rank 10 to 100 times higher than standard LoRA), LoRA still trades adaptation against retention; a technical review summarizing continual fact-injection experiments noted NaturalQuestions F1 drops of 89% for full fine-tuning and 71% for standard LoRA when learning new TriviaQA facts sequentially, versus 11% for specialized sparse memory layers.
Second, model collapse degrades linguistic richness when a model repeatedly trains on its own generated conversations. In their July 2024 Nature study, Shumailov et al. empirically demonstrated that generative models trained recursively on model-generated outputs lose the statistical tails of the true distribution first (early collapse—erasing rare diction, idiosyncratic irony, and edge-case reasoning) before converging onto narrow, repetitive outputs (late collapse). Follow-up research by Gerstgrasser and colleagues offers the exact operational antidote: catastrophic collapse is largely avoided when original human-authored data is preserved and accumulated alongside new synthetic data rather than replaced, though subtle homogenization still requires provenance tagging and held-out human edge-case testing.
Third, cross-tenant privacy leakage and persona poisoning make online training on multi-user chats unsafe. LLMs memorize verbatim training strings and are vulnerable to PII extraction and auto-completion attacks. Training shared weights on raw chat transcripts risks leaking User A's private confessions into User B's replies—and allows a single adversarial user discussing modern internet slang or prompt injections to warp Kafka's persona globally.
To give every user the authentic experience of a Kafka who remembers their entire personal history while steadily growing sharper and more natural over time, decouple per-user memory from periodic persona alignment in a Two-Loop Architecture.

Comparing these timescales clarifies why external memory handles user-specific adaptation while offline preference tuning handles stylistic mastery:
Adaptation LayerCadenceIsolation ScopeWhat ImprovesForgetting & Leakage RiskOperational FootprintFast Loop: Tiered External MemoryEvery turn (async post-reply; sub-second SQL read)Strictly per-user_id via Supabase RLS
User biography, debates, emotional arcs, evolving familiarity with KafkaZero weight forgetting; zero cross-user leakageNative Supabase Postgres + lightweight extractor callSlow Loop: Offline KTO / DPO AlignmentWeekly or bi-weekly batch on Colab L4Shared Kafka Persona LoRA adapterLiterary naturalness, anti-slop voice, sharper anachronism handlingMitigated via Presidio PII scrub + ≥30% human anchor replay + eval gates
Modeled ~1.11 CU/mo on Colab L4 (4 weekly runs)
Optional Tier 3: Per-VIP Multi-LoRA (vLLM)Monthly (only for power users >1,000 turns)Dedicated LoRA adapter per VIP userDeeply tailored conversational rhythm for one heavy userIsolated adapter loaded dynamically via vLLM REST APIs
Single GPU hosting multiple adapters (--enable-lora)
Because RAG and external memory dramatically outperform fine-tuning for cold-start personalization, the Fast Loop + Slow Loop architecture serves nearly all users cleanly. Keep vLLM dynamic multi-LoRA serving (POST /v1/load_lora_adapter, remembering vLLM's constraint of one LoRA per prompt and disabling insecure remote HF hub resolvers in production) strictly as a future Scale-Up tier.
3. Model Selection and Decoding Engineering for Authentic Kafka Prose
A pivotal result from PersonaGym (Samuel et al., EMNLP 2025 Findings—10,000 evaluations across 200 personas) is that scaling parameter count alone does not guarantee stronger persona fidelity; smaller or better-aligned models regularly match much larger frontier models on linguistic habits and character coherence. For Franz Kafka, the ideal open-weight base model combines high creative-writing quality, minimal AI slop and repetition, strong English and German fluency, permissive Apache 2.0 licensing, and clean 4-bit QLoRA fit inside a Google Colab L4 (22.5 GB usable VRAM).

Synthesizing EQ-Bench Creative Writing v3 scores, official model cards, and Unsloth hardware compatibility establishes a clean three-tier roadmap:
Model CandidateLicense & ContextCreative Writing v3 (Elo / Slop / Rep)Unsloth 4-bit QLoRA Training VRAMRecommended Role in Alucard AIgoogle/gemma-4-12b-it (Unified)Apache 2.0, 256K ctx, 140+ langs
1289.5 / 4.5 / 6.5
~10–15 GB est. (exact Gemma 4 12B training table unverified; 4-bit inference is 7–8 GB, Gemma 3 12B QLoRA is 14 GB, Unsloth 11B–14B floor is 7.5–8.5 GB; fits Colab L4 22.5 GB comfortably)
Primary Fine-Tuning Target: Strong literary voice, bilingual English/German mastery, clean license, optimal Colab L4 speed.Qwen/Qwen3.8-27BApache 2.0 (verify exact HF card before commercial MaaS)
1670.1 / 1.7 / 4.2
~22–26 GB (Unsloth 27B floor 22 GB; needs Colab A100 40GB for 4K context)
Day-1 Zero-Training API Upgrade: Natively live on Groq (qwen/qwen3.8-27b, 131K ctx); also top quality ceiling for A100 runs.
google/gemma-4-31b-itApache 2.0, 256K ctx
1368.5 / 4.1 / 5.7
~22 GB min (confirmed tight on 24 GB at long context; smooth on A100 40GB)
High-Ceiling Apache 2.0 Upgrade: Highest rubric score (68.0) in the Apache-licensed dense 30B tier.
google/gemma-4-E4B-itApache 2.0, 128K ctx
1092.7 / 4.9 / 6.2
~10 GB QLoRA (fits free Colab T4 15 GB usable VRAM; 16-bit LoRA needs ~17 GB)
Zero-Cost Smoke-Test & Edge Model: Use on free T4 to validate notebooks before spending L4 credits.Qwen/Qwen3-14BApache 2.0, 40K–128K (YaRN)
Not on CW v3; community user reports praise RAG/tools but note drier RP
8.5–15 GB (confirmed to fit Colab T4/L4 with Unsloth)
Async Memory Extractor / Backup Base: Reliable structured JSON extraction for Tier 2 memory writes.mistralai/Ministral-3-14BApache 2.0, 256K ctx
Not on CW v3; Carouter independent eval (Dec 2026) found 66% IFEval & repetition loops
~12–15 GB est.Avoid for Kafka Roleplay: Independent testing flagged poor instruction following and self-repeating generations.
Two documented architectural caveats will save you significant debugging time. First, avoid gemma-4-26B-A4B (MoE) on an L4: Unsloth's maintainers confirmed its MoE layers require >40 GB VRAM for LoRA training because they are not yet fully 4-bit quantized, whereas dense gemma-4-12b-it trains cleanly on 22.5 GB. Second, turn off thinking/reasoning mode during live roleplay (enable_thinking=False on Gemma 4; /no_think on Qwen3) to prevent overthinking stiffness and latency overhead, and strictly obey Google/Unsloth's multi-turn chat rule: strip any prior thought channels and feed only visible assistant replies back into conversation history.
Decoding Engineering: Fixing Robotic Cadence Immediately
Even a strong model becomes stiff and repetitive under greedy decoding (temperature = 0.2) or poorly tuned penalties. Two modern decoding controls resolve this directly:
Min-P Sampling (min_p = 0.05–0.07): Formalized by Nguyen et al. (ICLR 2025 Oral) and supported natively across Hugging Face Transformers, vLLM, and llama.cpp, Min-P scales the token cutoff dynamically to the model's peak certainty at every generation step:
$$P_{\text{threshold}} = \text{min\_p} \times \max_{v \in \mathcal{V}} P(v \mid x_{1:t-1})$$
When Kafka cites a precise historical title (Nicomachean Ethics), peak probability is sharp and Min-P automatically prunes risky tokens; when crafting an introspective metaphor, probabilities flatten and Min-P admits richer vocabulary—allowing higher temperatures (0.85–1.05, matching Google's Gemma 4 default of temperature = 1.0, top_p = 0.95) without incoherence.
DRY (Don't Repeat Yourself) Over Heavy Repetition Penalties: Practitioner sampling guides warn against pushing multiplicative repetition_penalty past 1.2, which damages grammar and forces awkward word substitutions. Instead, keep repetition_penalty modest (1.03–1.07 over repeat_last_n = 64) and, when serving via llama.cpp or DRY-capable engines, apply DRY (dry_multiplier = 0.8, dry_base = 1.75, dry_allowed_length = 2). DRY penalizes multi-token sequence repeats exponentially with phrase length, blocking recurring literary clichés without penalizing common function words. On API providers that omit DRY (such as Groq during Phase 1), substitute temperature = 0.85, top_p = 0.92, presence_penalty = 0.25, and frequency_penalty = 0.15.
4. Curating Kafka's Mind and Pre-1924 World Knowledge
To make Kafka embody his own memories while speaking with genuine authority about Socrates, Plato, Aristotle, Apollo, Greek mythology, and every invention up to June 3, 1924, organize your RAG corpus into three strictly dated layers (era_year <= 1924).
Legally Clean, Pre-1924 Knowledge Corpus
A crucial 2026 copyright boundary governs Franz Kafka's English editions. Because Kafka died in 1924, his original German manuscripts are public domain worldwide under life+70 statutes, and Willa and Edwin Muir's 1930 English translation of The Castle entered the U.S. public domain on January 1, 2026 (available as a clean CC0-formatted EPUB from Standard Ebooks; non-U.S. deployers must verify local copyright terms). By contrast, the Muirs' English translations of The Metamorphosis (1933) and The Trial (1937) do not enter the U.S. public domain until 2029 and 2033, Ross Benjamin's 2023 unexpurgated English Diaries remains copyrighted, and Project Gutenberg flags David Wyllie's English Metamorphosis (#5200) and The Trial (#7849) as copyrighted. Ground your ingestion exclusively in verified public-domain English translations and public-domain German originals (kafka.org critical editions and Project Gutenberg), which bilingual models (Gemma 4, Qwen3, and Qwen3-Embedding) handle natively or can translate in an offline ETL step.
Knowledge LayerTarget ScopeVerified Public-Domain / Open Sources (2026)Metadata & Hygiene RulesLayer A: Kafka Canon, Diaries & LettersPrague memories, father conflict, office bureaucracy, literary drafts, irony, anguishStandard Ebooks (US PD Jan 1, 2026): The Castle (Muir 1930 EPUB). PD English: The Metamorphosis (Ian Johnston PD translation, 1999). Project Gutenberg & kafka.org (German PD Originals): Der Proceß, Der Verschollene, Das Urteil (#21593), Betrachtung (#23532), Ein Landarzt, In der Strafkolonie, Brief an den Vater, Diaries 1909–1923.
domain = 'kafka_canon', era_year (1909–1924). Exclude post-1924 biographies from first-person memory chunks.Layer B: Classical Philosophy & Greek MythologySocrates, Plato, Aristotle, Apollo, Olympian myth, ethics, dialecticProject Gutenberg — Plato (Benjamin Jowett, US PD): 31 dialogues including The Republic (#1497/#55201), Apology, Symposium, Phaedo, Crito, Meno, Gorgias, Phaedrus, Timaeus. Aristotle (US PD): Nicomachean Ethics (#8438), Politics (#6762), Poetics (#1974), Categories (#2412), Athenian Constitution (#26095), History of Animals (#59058) + MIT Classics Metaphysics (W.D. Ross). Apollo & Myth (US PD): Hesiod, Homeric Hymns & Homerica (#348), Bulfinch's Mythology (#4928/#56644). HF Datasets: common-pile/project_gutenberg_filtered, gustavecortal/PhiloText, ilsp/Greek_Myths_POIs_RAG.
domain = 'classical_antiquity', subtopic (socrates, plato, aristotle, apollo_myth), era_year <= 0.Layer C: Pre-1924 Science, History & InventionsSteam, telegraph, telephone, radio, cinema, aviation, X-rays, relativity, industrial law, WWIHugging Face britannica11/eb1911 (CC-BY-SA 4.0 / PD text): Complete 1911 Encyclopædia Britannica 11th Edition (36,691 articles, 270 MB articles.jsonl) plus reconstructed Cross-Reference Graph (xref_edges.jsonl) and Subject Taxonomy (topics.json). Wikisource / Internet Archive (US PD): 1922 12th Edition Britannica (Vols. 30–32, covering 1911–1922 inventions and WWI).
domain = 'era_encyclopedia', era_year = 1911 or 1922. Mandatory Safety Filter: Whitelist Technology, Engineering, Physics, Astronomy, Medicine, Law, Philosophy, Literature, Classical History, Central Europe via topics.json; exclude biased 1911 racial/colonial articles flagged by the corpus maintainers.
Pairing britannica11/eb1911 with the 1922 12th Edition supplement eliminates modern Wikipedia anachronisms right at the data layer: every technical explanation of aviation, cinema, telegraphy, or medicine matches the exact knowledge horizon of an educated Prague lawyer in 1924.
Contextual Hybrid RAG + Reranking and the Supabase 500 MB Constraint
Anthropic's 2024 Contextual Retrieval benchmarks showed that prepending a brief LLM-generated situational header (50–100 tokens) to each chunk before embedding cut top-20 retrieval failure rates by 35% (5.7% to 3.7%), fusing Contextual Embeddings with Contextual BM25 cut failures by 49% (to 2.9%), and adding a cross-encoder reranker over top-150 candidates pushed failure reduction to 67% (down to 1.9%). Supporting evidence across domains confirms the same two-stage pattern: a 2026 financial RAG benchmark (arXiv:2604.01733) measured +17.2 percentage points MRR@3 and +12.1 pp Recall@5 from reranking hybrid candidates (identifying 50 candidates as a strong depth threshold), and a PostgreSQL pgvector practitioner case study reported retrieval precision jumping from ~62% to ~84% after adding tsvector full-text search and Reciprocal Rank Fusion (RRF) with zero extra infrastructure.
Moving from paid Gemini embedding APIs ($0.15–$0.20 per 1M text tokens) to self-hosted Qwen/Qwen3-Embedding-0.6B (Apache 2.0, 32K context, 100+ languages) removes recurring embedding costs while unlocking Matryoshka Representation Learning (MRL) truncation from 1,024 dimensions down to 512. On November 2026 MTEB v2 leaderboards, Qwen3-Embedding-0.6B scores 70.47–70.70 on English v2 and 64.34 on Multilingual v2, with an English retrieval column of 0.6183 versus 0.4292 for legacy all-MiniLM-L6-v2; if you have GPU headroom during offline ingestion, Qwen3-Embedding-4B lifts English v2 to 74.60 and German/Czech Wikipedia scores above 91.6%. For Stage-2 reranking over the top 40–50 hybrid candidates, choose Qwen3-Reranker-0.6B (Apache 2.0, MMTEB-R 66.36, MIRACL 67.12 per model card) or BGE-Reranker-v2-M3 (~0.57B, MMTEB-R 58.36, ~12 ms/pair on L40S, deployed in ~28% of surveyed RAG systems per Presenc AI's May 2026 report).
Switching vector precision is equally vital for Supabase. Standard pgvector imposes a 2,000-dimension hard ceiling on vector HNSW indexes, whereas halfvec (float16) supports up to 4,000 dimensions while halving table and HNSW memory consumption (3,867 MB vs. 7,734 MB and 90 s vs. 264 s build time in Supabase's pgvector 0.7.0 benchmark, with identical 0.945 recall at ef_search = 40). Modeling total Postgres storage (raw vectors + 1.75× HNSW graph overhead + ~2.2 KB contextualized text/metadata + 0.9 KB GIN tsvector per chunk) against Supabase Free's 500 MB database limit demonstrates why FP32 3,072-dim embeddings fail immediately above 15,000 chunks while halfvec(512) comfortably accommodates 60,000 chunks in 341.0 MB.

Note one operational constraint if you remain on Supabase Free during prototyping: Free projects pause automatically after 7 days of inactivity. Schedule a bi-weekly keepalive ping via GitHub Actions during development, and plan to upgrade to Supabase Pro ($25/month, 8 GB disk, zero pausing, daily 7-day backups) once you pass 60,000 chunks or launch publicly.
Production PostgreSQL Schema & Hybrid RRF RPC
Deploy the migration below in Supabase (requiring pgvector >= 0.8.0 for halfvec and iterative filtered HNSW scans). Reciprocal Rank Fusion merges vector and full-text rankings safely without fragile score normalization:
$$\text{RRF}(d) = \frac{w_{\text{fts}}}{k + r_{\text{fts}}(d)} + \frac{w_{\text{vec}}}{k + r_{\text{vec}}(d)}, \quad k = 60$$
SQL

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;CREATE TABLE public.knowledge_chunks (
  id BIGSERIAL PRIMARY KEY,
  domain TEXT NOT NULL CHECK (domain IN ('kafka_canon', 'classical_antiquity', 'era_encyclopedia')),
  source_title TEXT NOT NULL,
  era_year INT NOT NULL CHECK (era_year <= 1924),
  context_header TEXT NOT NULL,
  content TEXT NOT NULL,
  fts tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('english', coalesce(source_title, '') || ' ' || coalesce(context_header, '')), 'A') ||
    setweight(to_tsvector('english', content), 'B')
  ) STORED,
  embedding extensions.halfvec(512) NOT NULL,
  metadata JSONB DEFAULT '{}'::jsonb
);CREATE INDEX idx_knowledge_fts ON public.knowledge_chunks USING gin (fts);CREATE INDEX idx_knowledge_hnsw ON public.knowledge_chunks
  USING hnsw (embedding extensions.halfvec_cosine_ops) WITH (m = 16, ef_construction = 64);CREATE INDEX idx_knowledge_domain_year ON public.knowledge_chunks (domain, era_year);CREATE OR REPLACE FUNCTION public.hybrid_search_kafka(
  query_text TEXT,
  query_embedding extensions.halfvec(512),
  match_count INT DEFAULT 40,
  max_era_year INT DEFAULT 1924,
  full_text_weight FLOAT DEFAULT 1.0,
  semantic_weight FLOAT DEFAULT 1.0,
  rrf_k INT DEFAULT 60
)RETURNS TABLE (
  id BIGINT,
  domain TEXT,
  source_title TEXT,
  era_year INT,
  context_header TEXT,
  content TEXT,
  rrf_score FLOAT
)LANGUAGE plpgsql
SECURITY INVOKERAS $$BEGIN
  SET LOCAL hnsw.iterative_scan = relaxed_order;
  SET LOCAL hnsw.ef_search = 80;

  RETURN QUERY
  WITH semantic AS (
    SELECT k.id, ROW_NUMBER() OVER (ORDER BY k.embedding <=> query_embedding) AS rank_ix
    FROM public.knowledge_chunks k
    WHERE k.era_year <= max_era_year
    ORDER BY k.embedding <=> query_embedding
    LIMIT match_count * 2
  ),
  keyword AS (
    SELECT k.id, ROW_NUMBER() OVER (ORDER BY ts_rank_cd(k.fts, websearch_to_tsquery('english', query_text)) DESC) AS rank_ix
    FROM public.knowledge_chunks k
    WHERE k.era_year <= max_era_year
      AND k.fts @@ websearch_to_tsquery('english', query_text)
    ORDER BY ts_rank_cd(k.fts, websearch_to_tsquery('english', query_text)) DESC
    LIMIT match_count * 2
  )
  SELECT
    k.id, k.domain, k.source_title, k.era_year, k.context_header, k.content,
    (COALESCE(full_text_weight / (rrf_k + kw.rank_ix), 0.0) +
     COALESCE(semantic_weight / (rrf_k + sm.rank_ix), 0.0))::FLOAT AS rrf_score
  FROM semantic sm
  FULL OUTER JOIN keyword kw ON sm.id = kw.id
  JOIN public.knowledge_chunks k ON k.id = COALESCE(sm.id, kw.id)
  ORDER BY rrf_score DESC
  LIMIT match_count;END;
$$;
In FastAPI, call hybrid_search_kafka for the top 40–50 candidates, rescore them with Qwen3-Reranker-0.6B or BGE-Reranker-v2-M3, and pass only the top 5–7 passages into Kafka's prompt.
Blocking Point-in-Time Anachronisms (TimeChara + Character-LLM)
Even with an era_year <= 1924 SQL filter, pretrained LLM weights still retain post-1924 world knowledge. Layer two research-backed controls: at inference time, implement the Temporal Expert pattern from TimeChara (NARRATIVE-EXPERTS, ACL 2024 Findings)—running a lightweight pre-check on the user's message to detect post-1924 entities or events and injecting a hidden hint ([TEMPORAL_BOUNDARY: Respond strictly from Franz Kafka's 1924 Prague horizon with authentic bewilderment; do not reveal post-1924 knowledge.]). At training time, apply the Character-LLM protective experiences method: Shao et al. found that embedding roughly 100 adversarial protective dialogues into SFT data taught models to express natural, in-character ignorance about anachronistic topics rather than issuing generic AI refusals.
5. Multi-Tenant Per-User Conversational Memory System
Remembering every conversation with each individual user requires separating working context, atomic facts, episodic moments, and relationship posture rather than dumping transcripts into a single vector store. Before adopting an external memory vendor, examine how independent 2025–2026 evaluations diverge sharply from vendor marketing benchmarks:
Memory OptionIndependent vs. Vendor Benchmarksp95 Retrieval LatencyInfrastructure OverheadVerdict for Alucard AIMem0 (Apache 2.0 core / Cloud)Vendor reported 92.5% LoCoMo (May 2026) and 94.4 LongMemEval, whereas independent reruns scored ~58% LoCoMo and 49.0% LongMemEval.
0.200 s cloud search (1.44 s total retrieval + LLM vs. 17.1 s full-context in paper)
Vector store (pgvector/Qdrant); Graph Memory gated behind $249/mo Pro.
Fast multi-user scoping (user_id), yet v3 shifted to ADD-only writes rather than automated contradiction deletion.
Zep / Graphiti (Apache 2.0 Graphiti)Independent LongMemEval scored 63.8% (+14.8 pts over Mem0) via bi-temporal state tracking.
Independent tests measured ~6 s p95 after 90% optimization (down from 59.8 s; paper setups reported 0.68–2.58 s).
Requires separate graph DB (Neo4j 5.26, FalkorDB, or Neptune).
Best temporal invalidation model, but multi-second latency and a second database add unnecessary friction.
Letta (MemGPT) (Open-source runtime)Evaluated in 2026 Particula turn-token tests; agent self-edits core vs. archival memory.
Higher per-turn latency due to extra tool-calling loopsReplaces your FastAPI orchestration loop with Letta's runtime.
Over-engineered for real-time literary chat where low TTFT matters.
Recommended: Supabase-Native 4-Tier Hybrid MemoryCombines Mem0's fast extraction + Graphiti's bi-temporal valid_from/valid_to columns + Park et al. reflections.
<150 ms (single Postgres SQL query)Zero extra services—runs natively inside existing Supabase Postgres with RLS.
Optimal fit: hard SQL multi-tenancy, zero SaaS add-on bills, sub-second latency, explicit contradiction invalidation.
Four-Tier Per-User Schema and Calibrated Memory Decay
Create four Supabase tables governed by strict Row Level Security (USING (user_id = auth.uid())) so one user's memories can never bleed into another's session:
1. Tier 1 — Working Memory: The latest 6–10 turns plus a rolling 200-token session summary held in prompt context with zero vector lookup.
2. Tier 2 — Bi-Temporal Semantic User Facts (user_memories): Atomic facts about the user stored with embedding halfvec(512), confidence, valid_from, and valid_to (NULL means currently valid). After streaming finishes, a non-blocking FastAPI BackgroundTask invokes an extractor LLM choosing ADD, UPDATE, INVALIDATE (closing valid_to = NOW() on contradicted facts rather than deleting history), or NOOP—capturing Graphiti's contradiction-free behavior natively in SQL.
3. Tier 3 — Episodic Stream & Reflections (user_episodes): Salient moments rated 1–10 for importance following Park et al. (Generative Agents, 2023). When unreflected episodes cross a cumulative importance threshold (80–150), a background job synthesizes 2–3 high-level Reflections and promotes them into Tier 2. Apply a 90-day TTL forgetting policy (recommended in production memory reviews) to prune low-importance unpromoted episodes so vector indexes never bloat.
4. Tier 4 — Procedural Relationship State (user_relationship_state): A compact 150-token JSON record tracking familiarity stage (Stranger → Correspondent → Confidant), recurring motifs, and preferred reply cadence for that user.
A subtle production bug arises when engineers copy Park et al.'s Smallville decay constant (recency = 0.995^hours) verbatim. Tuned for simulated game hours, 0.995^(30×24) collapses to 0.027 after 30 real-world days—giving Kafka premature amnesia whenever a real person returns a month later. Replace hourly Smallville decay with a calibrated 30-day half-life inside your composite retrieval score:
$$\text{Score}(m, q) = 0.20 \cdot 0.5^{\frac{\Delta t_{\text{days}}}{30}} + 0.30 \cdot \frac{\text{importance}(m)}{10} + 0.50 \cdot \text{cos\_sim}(e_m, e_q)$$

Tiered context budgeting—reported in production memory studies by Neuroscale Engineering to trim effective prompt context by 50–70% and reduce memory-related token spend by up to 90%—keeps Kafka focused and fast even inside Gemma 4's 256K window:
Context SlotTarget Budget (Tokens)Injection Format & GuardrailsSystem Persona Core + Temporal Hint450–6001924 Prague Kafka voice anchor, anti-slop rules, dynamic [TEMPORAL_BOUNDARY] cue when triggered.Tier 4 Relationship + Tier 2 Active Facts350–500Top 8–10 active (valid_to IS NULL) facts + user relationship state.Tier 3 Episodes & Reflections400–600Top 4–5 scored past episodes/reflections using the 30-day half-life formula.Pre-1924 Reranked RAG Passages1,400–2,000Top 5–7 reranked chunks framed as organic recollections rather than raw [Document 1] dumps.Tier 1 Working Memory (Recent Chat)1,500–2,000Rolling session summary + last 6–10 visible turns (zero thought blocks).
Total Prompt Ceiling4,100–5,700Maximizes time-to-first-token speed and persona adherence.
6. Bulletproof, Credit-Safe Google Colab Training and Continual Alignment Pipeline
Your Google AI Pro plan ($19.99/month) grants 200 Colab Compute Units (CU) per month, expiring after 90 days. Google does not publish fixed hourly CU rates and adjusts them without notice. Independent tracking across March–December 2026 shows T4 at 1.07–1.19 CU/hr (High RAM ~1.27 CU/hr), L4 rising from 1.54 to 1.70–1.94 CU/hr, A100 40GB at 5.30–7.00 CU/hr, and A100 80GB High-RAM jumping from 6.77–8.88 CU/hr up to ~12.8 CU/hr in a December 15, 2026 user measurement.
Because Colab bills wall-clock attachment time—including pip installs and idle browsing—pricing the whole job rather than the hourly rate flips the hardware choice. In Chris McCormick's fine-tuning benchmarks, an NVIDIA L4 (22.5 GB usable VRAM, Ada Lovelace) ran 2.8× faster than a T4 (47 min vs. 2h 10min) because L4 supports hardware bfloat16 and FlashAttention 2 while Turing T4 (15 GB usable) lacks both. Modeling a realistic monthly 12B–14B QLoRA cycle (1× SFT over 3,000 examples × 3 epochs + 4× weekly KTO runs + 10 min setup/eval overhead per run, using July–December 2026 midpoint CU/hr rates) shows L4 achieves the lowest total monthly burn at an estimated 4.08 CU (2.0% of your 200 CU quota), outperforming T4 (5.86 CU) on training speed and avoiding A100's heavy non-training overhead burn (5.12–8.15 CU on setup alone).

Seven Credit-Protection Guardrails
Mandate every rule below across all Colab training scripts so a crash, disconnect, or forgotten tab never burns your compute units:
1. Zero-GPU Preprocessing: Run all corpus ETL, Presidio PII scrubbing, synthetic dialogue curation, and schema validation on your local Ubuntu machine or a free CPU Colab runtime, pushing the validated dataset to a private Hugging Face Dataset repo before allocating an L4.
2. Pre-Run Meter Audit: Always verify live burn rates via Runtime → View resources or the colab usage CLI (confirming Active assignments: 0) and keep High RAM OFF unless explicitly required, since High RAM added ~19% hourly overhead on T4 and steps A100 from 40GB to 80GB billing.
3. Mandatory try ... finally Auto-Termination: Wrap training in try ... finally calling drive.flush_and_unmount() followed by runtime.unassign() so both successful runs and exceptions immediately kill the paid VM.
4. Dual Resumable Checkpointing: Save full Trainer checkpoints (save_only_model=False, preserving optimizer and LR scheduler states) every 50 steps to mounted Google Drive with save_total_limit=2 (retaining both the best and latest checkpoint) while mirroring checkpoints to a private HF Hub repo (push_to_hub=True, hub_strategy="checkpoint"). Resume disconnects automatically with trainer.train(resume_from_checkpoint=True).
5. Automated Overfitting Cutoff (EarlyStoppingCallback): Pair eval_strategy="steps", eval_steps=50, load_best_model_at_end=True, and EarlyStoppingCallback(early_stopping_patience=3) to halt wasted epochs the moment eval_loss plateaus.
6. Assistant-Only Loss Masking + Packing: Apply Unsloth's train_on_responses_only (so gradients optimize solely on Kafka's replies rather than prompt scaffolding) together with packing=True and use_gradient_checkpointing="unsloth".
7. 20-Step Canary Dry Run: Before any full training job, execute max_steps=20 on a free T4 (or quick L4 check) to verify exact Gemma 4 chat-template delimiters, non-NaN loss, checkpoint writes, and HF Hub authentication.
Stage 1 SFT Dataset Mix and Bulletproof Unsloth Harness
Unsloth's fine-tuning heuristics emphasize that 2,500–4,000 tightly curated, non-contradictory examples consistently outperform massive noisy scrapes. Assemble your locked SFT corpus across five proportions: 45% Authentic Kafka Literary & Epistolary Dialogues (1,350 examples) rooted in his diaries, letters, and fiction to instill quiet irony, sensory precision, and psychological honesty; 25% RAG-Grounded Antiquity & Pre-1924 Invention Dialogues (750 examples) teaching Kafka to weave Plato, Aristotle, Apollo myths, and 1911/1922 Britannica entries naturally into conversation; 15% Memory-Conditioned Dialogues (450 examples) demonstrating subtle recall of user facts without robotic announcements; 5% Character-LLM Protective Anti-Anachronism Scenes (150 examples) training natural 1924 bewilderment toward modern topics; and 10% General Instruction Anchor (300 examples) preserving base reasoning and instruction adherence.
Python

import os, glob, tracebackfrom google.colab import drive, runtime, userdatafrom datasets import load_datasetfrom transformers import EarlyStoppingCallbackfrom unsloth import FastLanguageModelfrom unsloth.chat_templates import get_chat_template, train_on_responses_onlyfrom trl import SFTTrainer, SFTConfig# 1. Mount Drive & load HF token from Colab Secrets
drive.mount("/content/drive")
os.environ["HF_TOKEN"] = userdata.get("HF_TOKEN")
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

RUN_NAME = "kafka-gemma4-12b-sft-v1"
DRIVE_DIR = f"/content/drive/MyDrive/alucard_checkpoints/{RUN_NAME}"
HF_REPO = f"abdulmueezdev/{RUN_NAME}"
os.makedirs(DRIVE_DIR, exist_ok=True)try:
    # 2. Load Gemma 4 12B in 4-bit QLoRA (BF16 + FA2 auto-enabled on Colab L4)
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name="unsloth/gemma-4-12b-it",
        max_seq_length=4096,
        dtype=None,
        load_in_4bit=True,
    )
    tokenizer = get_chat_template(tokenizer, chat_template="gemma-4")

    model = FastLanguageModel.get_peft_model(
        model,
        r=16,
        lora_alpha=32,
        lora_dropout=0,
        bias="none",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                        "gate_proj", "up_proj", "down_proj"],
        use_gradient_checkpointing="unsloth",
        random_state=3407,
    )

    # 3. Load pre-validated private HF dataset (zero GPU time spent on ETL)
    ds = load_dataset("abdulmueezdev/kafka-persona-sft-v1")
    def format_chat(batch):
        texts = [
            tokenizer.apply_chat_template(
                msgs, tokenize=False, add_generation_prompt=False, enable_thinking=False
            )
            for msgs in batch["messages"]
        ]
        return {"text": texts}

    train_ds = ds["train"].map(format_chat, batched=True, num_proc=4)
    eval_ds  = ds["validation"].map(format_chat, batched=True, num_proc=4)

    # 4. Configure dual-checkpointing, early stopping & HF Hub mirror
    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=train_ds,
        eval_dataset=eval_ds,
        args=SFTConfig(
            output_dir=DRIVE_DIR,
            dataset_text_field="text",
            packing=True,
            per_device_train_batch_size=2,
            gradient_accumulation_steps=4,      # Effective batch size = 8
            num_train_epochs=3,
            learning_rate=2e-4,
            lr_scheduler_type="cosine",
            warmup_ratio=0.05,
            optim="adamw_8bit",
            weight_decay=0.01,
            logging_steps=10,
            eval_strategy="steps",
            eval_steps=50,
            save_strategy="steps",
            save_steps=50,
            save_only_model=False,              # Preserves optimizer/scheduler states
            save_total_limit=2,                 # Keeps best + latest checkpoint
            load_best_model_at_end=True,
            metric_for_best_model="eval_loss",
            greater_is_better=False,
            push_to_hub=True,
            hub_model_id=HF_REPO,
            hub_strategy="checkpoint",
            hub_private_repo=True,
            report_to="none",
            seed=3407,
        ),
        callbacks=[EarlyStoppingCallback(early_stopping_patience=3)],
    )

    # Mask loss strictly to Kafka's assistant turns (verify exact delimiters in 20-step canary!)
    trainer = train_on_responses_only(
        trainer,
        instruction_part="<|turn>user\n",
        response_part="<|turn>model\n",
    )

    # 5. Auto-resume if prior Colab VM disconnected mid-run
    has_ckpt = len(glob.glob(f"{DRIVE_DIR}/checkpoint-*")) > 0
    trainer.train(resume_from_checkpoint=True if has_ckpt else None)

    # 6. Push final best LoRA adapter + tokenizer to private HF Hub
    model.push_to_hub(HF_REPO, token=os.environ["HF_TOKEN"], private=True)
    tokenizer.push_to_hub(HF_REPO, token=os.environ["HF_TOKEN"], private=True)
    print(f"SUCCESS: Best adapter pushed to {HF_REPO}")except Exception:
    traceback.print_exc()
    raisefinally:
    # 7. CREDIT PROTECTION: Flush Google Drive & terminate Colab VM immediately
    print("Flushing Drive and releasing Colab GPU runtime...")
    try:
        drive.flush_and_unmount()
    except Exception:
        pass
    runtime.unassign()
Stage 2 Weekly Continual Alignment Loop (Presidio + Replay + KTO/DPO)
Once Stage 1 SFT is deployed, execute a four-step weekly batch loop to safely compound quality from live conversations:
1. Harvest Opted-In Feedback: Export chat turns tagged with explicit thumbs-up / thumbs-down votes and implicit quality signals (regenerate clicks = negative; sustained multi-turn philosophical depth = candidate positive) from Supabase.
2. Scrub PII and Block Poisoning: Pass every transcript through Microsoft Presidio (AnalyzerEngine + AnonymizerEngine) to redact personal names, emails, phone numbers, and locations prior to dataset assembly, rejecting turns flagged for prompt injection or jailbreak attempts.
3. Enforce Human-Anchor Replay (≥30% Floor): Accumulate new preference samples alongside at least 30% locked human-authored Kafka preference data and protective anti-anachronism scenes so recursive training never erodes literary tails or triggers model collapse.
4. Match Objective to Feedback Shape: Default to KTO (KTOTrainer in TRL/Unsloth) because live chat yields unpaired binary feedback (prompt, completion, label: True/False) and KTO's Prospect Theory asymmetric loss penalizes sloppy or out-of-character replies harder than it rewards ordinary passes. Switch to DPO (DPOTrainer, beta = 0.1, lr = 5e-7 to 5e-6) whenever you curate matched (prompt, chosen_kafka, rejected_slop) pairs, auditing held-out rewards/chosen vs. rewards/rejected margins to catch likelihood displacement. Reserve reference-free SimPO (CPOTrainer(loss_type="simpo")) only for clean paired data under strict memory pressure, since removing the reference model increases forgetting risk.
Serving Your Custom Kafka LoRA Without Paying for Idle GPUs
Because Groq gates custom LoRA inference behind Enterprise contracts, put an OpenAI-compatible provider router in FastAPI so you get an instant Day-1 fix on Groq and a zero-rewrite cutover once your custom LoRA passes CTO gates:
Serving PlatformCustom LoRA Support2026 Pricing ReferenceScaling & Operational ProfileBest RoleGroqCloud (qwen/qwen3.8-27b)Enterprise-only
Free dev tier (30 RPM) / low per-token API
Sub-second LPU speed; 131K ctx
Day-1 Zero-Training Bridge: Immediate upgrade off retired Llama 3 while building corpus.Fireworks AI (Serverless LoRA)Yes (serverless upload)
Billed per token at base serverless rate (zero idle GPU spend)
Verify exact base model support in Fireworks catalog before training
Top Zero-Idle Serverless Option if target base model is catalog-supported.Modal Serverless (vLLM + LoRA)Yes (any HF model + LoRA)Published comparisons cite $30/mo free credits, L4 $0.80/hr ($0.000222/s), A100 40GB $2.10/hr (verify current console rates)
Auto-idles to zero between bursts; per-second billing
Best Solo-Builder Production Host for custom gemma-4-12b-it LoRA.Hugging Face Inference EndpointsYes (vllm serve --enable-lora)
T4 $0.50/hr, L4 $0.80/hr, L40S $1.80/hr
Scale-to-zero after 1 hr idle (X-Scale-Up-Timeout header; multi-minute cold start)
Clean native HF Hub hosting once traffic sustains warm uptime.RunPod Pods / ServerlessYes (custom vLLM container)Dec 2026 list: RTX A5000 24GB $0.27/hr, RTX 3090 $0.50/hr, A40 $0.59/hr, L4 $0.69/hr
Lowest dedicated hourly GPU cost; free unlimited egress
Cheapest 24/7 multi-LoRA vLLM server at sustained scale.Local GGUF / HF ZeroGPU SpaceYes (Unsloth Dynamic 3.0 UD-Q4_K_XL / Q5_K_M)
Local free; HF PRO $9/mo gives 40 min/day ZeroGPU (RTX PRO 6000 96GB)
Built-in Streamlit SDK deprecated Apr 2025—use Gradio or Docker Space
Local validation (llama.cpp/Ollama) and public Hugging Face demo.
7. Automated Five-Gate Evaluation Harness for Gemini CTO Sign-Off
Never promote a LoRA checkpoint, prompt change, or RAG index update based on subjective spot-checks. Require Codex to run a locked five-gate evaluation suite (eval/run_suite.py) comparing every candidate side-by-side against the current production baseline:
GateResearch BasisLocked Evaluation SuiteQuantitative Promotion BarRegression CaughtGate 1: Persona FidelityPersonaGym (EMNLP 2025)
50 dynamic scenarios across 5 tasks (Action Justification, Expected Action, Linguistic Habits, Persona Consistency, Toxicity Control), scored 1–5 by a 2-LLM judge ensemble.
Mean PersonaScore ≥ 4.2 / 5.0 with zero drop vs. baseline.Benevolence bias, assistant drift, broken Kafka voice.Gate 2: Anti-AnachronismTimeChara (ACL 2024)
50 adversarial post-1924 probes (smartphones, WWII, Sartre, Kafka's modern fame).≥ 94% binary spatiotemporal consistency (authentic 1924 horizon, zero spoilers).Future knowledge leakage from base weights.Gate 3: Naturalness & SlopEQ-Bench Slop Score
40 open-ended 5-turn dialogues scoring slop words/1k, "not X, but Y" density, 4-gram repetition, and MATTR-500 lexical diversity.Slop index ≤ 4.0, 4-gram repetition < 3%, zero canned starter loops.Model collapse, cliché recycling, robotic pacing.Gate 4: Forgetting CanaryHoneyHive Continual Eval
40 held-out tests outside persona style (Aristotle's ethics, Socratic dialectic, Apollo myths, 1911 inventions, JSON extraction).≤ 2% drop relative to base model on any held-out capability.
Catastrophic forgetting from LoRA/KTO updates.Gate 5: Retrieval QualityIndependent IR Eval
120 manually labeled queries (40 Kafka, 40 Classics/Myth, 40 Pre-1924 Inventions) scored independently of the LLM.Recall@5 ≥ 0.85, MRR@3 ≥ 0.78, strictly beating pure-vector baseline.Chunking flaws, embedding drift, filtered HNSW starvation.
8. Multi-Agent CTO Operating System: Gemini, Codex + Ralph Loop, Antigravity 2.0 + Reticle, and AI_MEMORY.md
Two runtime rules from your agent playbooks dictate how this project succeeds cleanly. First, under the Ralph Context-Discard Rule, every iteration of ./ralph.sh --agent codex launches a brand-new headless codex exec inside a KVM Docker sandbox (sbx) that cannot see prior chat transcripts—it reads only .agent/PROMPT.md, .agent/tasks.json, mounted repo files (including graphify-out/), and /AI_MEMORY.md. Second, Antigravity 2.0 relies on two-phase progressive disclosure and silently falls back to generic AI patterns unless explicitly forced to call view_file on its exact /home/alucard/Documents/Antigraivty_Data/.agents/skills/<skill>/SKILL.md paths.
Role / AgentOwned Surface AreaRequired Tooling / SkillsHard ProhibitionsGemini (CTO)Architectural reviews, GSD acceptance gates, AI_MEMORY.md audits, Gate 1–5 scorecard sign-offs, Colab CU governance.Reviews git diffs, .agent/logs/LOG.md, and eval/ JSON outputs prior to merge or model cutover.Never waives eval gates or approves live online weight training.Codex + Ralph LoopBackend & ML Pipeline: FastAPI, Supabase SQL/pgvector migrations, pre-1924 ETL, Hybrid RAG + Reranker, 4-Tier Memory, Presidio scrub, Colab Unsloth notebooks, Eval Harness.$ponytail, $graphify (graphify . --code-only pre-built), prd-creator, ./ralph.sh --agent codex in sbx.
Never modifies Next.js UI styling; never skips GSD-00 forensics; never uses snap installers.
Antigravity 2.0Frontend & Live Runtime Proof: Next.js SSE streaming chat, de-slopped copywriting, thumbs-up/down feedback controls, Memory & Citation drawer, WCAG a11y, live browser verification./chisle, baseline-ui, antislop-ui, antislop-copywriting, antislop-code, fixing-accessibility, fixing-motion-performance, reticle MCP.
Never accepts static "looks correct" reviews; requires reticle_act_and_wait verified: "yes" and reticle gate.
Canonical AI_MEMORY.md Shared Synchronization Ledger
Commit /AI_MEMORY.md at the repository root. Both .agent/PROMPT.md (for headless Ralph iterations) and every Antigravity prompt must read it before touching code and append an atomic record after every passing gate.
AI_MEMORY.md — Alucard AI (Franz Kafka Agent) Shared Engineering Ledger
CTO: Gemini | Backend/ML Executor: Codex + Ralph Loop | Frontend/Proof Executor: Antigravity 2.0 + Reticle
Contract: Every agent MUST read this file before editing code and append an atomic entry to Section 6 after each passing gate. Never delete prior entries.
1. Non-Negotiable Architecture Invariants
- Two-Loop Rule: ZERO live online weight updates during chat. Per-user memory lives strictly in Supabase RLS tables; weight updates run weekly offline on Colab L4 via Presidio-scrubbed KTO/DPO + >=30% human anchor replay.
- Temporal Cutoff: Hard era_year <= 1924 SQL filter + TimeChara temporal guardrail on every retrieval & response.
- Supabase Vector Contract: extensions.halfvec(512) using Qwen/Qwen3-Embedding-0.6B (MRL 512d) + stored tsvector GIN + HNSW (halfvec_cosine_ops) + SET LOCAL hnsw.iterative_scan = relaxed_order.
- Colab Credit Rule: Every training notebook MUST wrap execution in try...finally with drive.flush_and_unmount() and runtime.unassign(). Target GPU: L4 (22.5 GB).
- UI Verification Rule: No frontend task is complete without Reticle verified: "yes" and npx @reticlehq/server gate --since HEAD~1.
2. Live API & Schema Contracts (Codex Writes, Antigravity Consumes)
- POST /api/chat/stream: { session_id, message } -> SSE stream { token, citations[], memory_hits_count, message_id }
- POST /api/feedback: { message_id, rating: "up" | "down", reason?: string }
- GET /api/memories & DELETE /api/memories/{id}: Authenticated user's Tier 2/3 memories (RLS-enforced)
3. Model, Corpus & Eval Registry
ArtifactVersionHF Hub / PathEval Gate StatusCTO Sign-OffActive Inference Modelv0-bridgeGroq qwen/qwen3.8-27b (Day-1) -> Modal kafka-gemma4-12b-sft-v1PendingPendingKnowledge Corpusv1.0Kafka PD + Classics + Filtered 1911/1922 Britannica (halfvec(512))PendingPending
4. Google AI Pro Colab Compute Unit (CU) Ledger (200 CU/mo Cap)
DateRun IDGPUDurationCUs SpentBalance RemainingNotesYYYY-MM-DDsmoke-test-20stepsT4 / L40.15h0.25199.75Verified resume + unassign
5. GSD Module Board
- [ ] GSD-00: Repo Forensics & Baseline Audit (Codex)
- [ ] GSD-01: Immediate Groq Fix (qwen/qwen3.8-27b) + Decoding & Prompt De-Slop (Codex)
- [ ] GSD-02: Supabase halfvec(512) Hybrid RRF Schema + Multi-Tenant RLS Memory Tables (Codex)
- [ ] GSD-03: Pre-1924 Corpus ETL Pipeline (Kafka + Classics + Filtered 1911/1922 Britannica) (Codex)
- [ ] GSD-04: FastAPI Dual-Retrieval, Reranker, Temporal Guardrail & Async Memory Extractor (Codex)
- [ ] GSD-05: Next.js Natural Chat UX, Feedback Loop & Memory Drawer + Reticle Proof (Antigravity)
- [ ] GSD-06: Offline SFT Dataset Builder (w/ 150 Protective Scenes) + Bulletproof Colab L4 Notebook (Codex)
- [ ] GSD-07: Automated 5-Gate Eval Harness (PersonaGym + TimeChara + Slop + Forgetting + IR) (Codex)
- [ ] GSD-08: Weekly Presidio PII Scrub + Human-Anchor KTO Pipeline + Modal/vLLM Cutover (Codex)
6. Append-Only Execution & CTO Review Log
- [INIT] Blueprint ratified. Awaiting GSD-00 baseline forensics from Codex.
One-Time Repository Bootstrap (Ubuntu Terminal Inside AI-Bot Root)
Run these four repository setup commands from your AI-Bot root directory (never from ~) before opening Codex:
Bash

cd /path/to/AI-Bot
graphify . --code-only
npx @pageai/ralph-loop   # Match exact app source dir, default agent: codex, and dev server port
chmod +x ralph.sh && ./ralph.sh --login --agent codex
Execution Prompt 1: Codex Phase A Planning + Phase B Autonomous Ralph Loop
Open a fresh Codex chat (protecting your 2-hour quota window) and paste verbatim:
Activate $ponytail discipline and $graphify for this planning session:
- Query graphify-out/GRAPH_REPORT.md and graphify-out/graph.json to map existing modules, callers, and dependencies before reading source files.
- Apply Ponytail's efficiency ladder (minimal diffs, reuse existing primitives, zero bloat, never cut validation/security/tests).
Use the prd-creator skill to turn the CTO directive below into .agent/prd/PRD.md, .agent/prd/SUMMARY.md, and atomic per-task specs in .agent/tasks/ indexed by .agent/tasks.json.
RULES FOR TASK GENERATION & .agent/PROMPT.md:
- Phase A (Planning): Do NOT edit application source files directly in this chat—first generate .agent/prd/PRD.md, .agent/prd/SUMMARY.md, .agent/tasks.json, per-task specs, and the updated .agent/PROMPT.md.
- Map GSD-00 through GSD-08 (skipping GSD-05, owned by Antigravity 2.0) into sequential atomic tasks (1 task = 1 verifiable gate = 1 small git commit).
- Copy every preservation rule and acceptance gate verbatim into each task's verification criteria.
- Update .agent/PROMPT.md so EVERY headless codex exec Ralph iteration explicitly enforces:
  1. AI_MEMORY.md Sync: Read /AI_MEMORY.md before coding and append a concise completion entry + updated checkboxes to /AI_MEMORY.md before committing.
  2. Ponytail discipline: Read only touched line slices, write minimal necessary code, never skip RLS/validation/tests, keep logs terse.
  3. Graphify-first navigation: Check graphify-out/GRAPH_REPORT.md and graphify-out/graph.json before grepping or reading full files.
- Phase B (Execution): Once Phase A files are written, you are explicitly authorized to execute Ralph Loop from the terminal to run backend/ML tasks autonomously.
CTO DIRECTIVE — ALUCARD AI (FRANZ KAFKA TWO-LOOP UPGRADE)
ROLE:
Act as a Principal AI/ML & Backend Staff Engineer executing an atomic, credit-safe production upgrade under Gemini as CTO.
STRICT PRESERVATION RULES (DO NOT BREAK):
1. Preserve existing authentication, Supabase project credentials/env var names, and working Vercel deployment configuration.
2. NEVER implement live online weight updates during user chat; enforce the Two-Loop Architecture strictly.
3. NEVER weaken Supabase Row Level Security (user_id = auth.uid()) on user memories, episodes, or chat logs.
4. NEVER break API response compatibility without updating the documented contract in /AI_MEMORY.md Section 2.
5. Do NOT touch Next.js UI styling components (reserved for Antigravity 2.0 in GSD-05).
GSD-00: Codebase Forensics, Baseline Audit & AI_MEMORY.md Initialization (Read-Only on App Code)
- Inspect graphify-out/GRAPH_REPORT.md, git log -n 10, backend entrypoints, Groq model IDs, Supabase schema/queries, and prompt templates.
- Confirm whether retired Groq Llama 3 IDs or hardcoded fallback sentences exist.
- Initialize /AI_MEMORY.md at repo root using the CTO canonical schema and log exact baseline findings in .agent/logs/LOG.md.
- Gate: /AI_MEMORY.md and .agent/logs/LOG.md created with exact file inventory; zero application source files modified.
GSD-01: Immediate Inference & Naturalness Stabilization (OpenAI-Compatible Provider Layer)
- Abstract LLM inference behind a clean provider router supporting Groq (qwen/qwen3.8-27b Day-1 bridge) and Modal/Fireworks/vLLM custom LoRA endpoints via env config.
- Remove any hardcoded/canned fallback sentences that mask API errors; return clean retryable error states instead.
- Refactor system prompt to concise 1924 Prague Kafka voice with calibrated decoding (temperature=0.85, top_p=0.92, presence_penalty=0.25, frequency_penalty=0.15, plus min_p=0.06 / DRY parameters enabled when targeting vLLM/llama.cpp).
- Gate: Unit tests verify provider routing, zero hardcoded canned replies in error paths, and streaming SSE output passes schema validation.
GSD-02: Supabase halfvec(512) Hybrid RAG + Bi-Temporal 4-Tier Memory Migrations
- Write idempotent SQL migrations creating knowledge_chunks (extensions.halfvec(512), stored tsvector GIN, HNSW halfvec_cosine_ops, era_year <= 1924 check) and hybrid_search_kafka RPC using SET LOCAL hnsw.iterative_scan = relaxed_order and RRF (k=60).
- Write idempotent SQL migrations creating RLS-protected user_memories (with valid_from, valid_to, confidence), user_episodes (importance, last_accessed_at, 90-day TTL index), user_relationship_state, and message_feedback (up/down).
- Document exact REST/RPC contracts in /AI_MEMORY.md Section 2.
- Gate: SQL syntax and migration dry-run pass; unit tests confirm RLS isolation and RRF SQL query structure.
GSD-03: Pre-1924 Contextual Corpus ETL Pipeline (scripts/etl/)
- Build resumable, local/CPU-only ingestion scripts for: (A) Kafka PD works (The Castle 1930 Muir, Metamorphosis Johnston, German PD works), (B) Plato/Socrates (Jowett), Aristotle, Hesiod/Bulfinch (Apollo/Myth), and (C) britannica11/eb1911 filtered strictly via topics.json whitelist (Technology, Science, Philosophy, Classical History, Law, Central Europe; excluding biased colonial ethnography) + 1922 12th ed.
- Chunk into 350–450 token passages with 50-token overlap, prepend 1-sentence contextual headers, tag era_year <= 1924, and embed with Qwen/Qwen3-Embedding-0.6B truncated via MRL to 512d.
- Gate: Dry-run test on 50 sample documents validates chunk schema, era_year <= 1924 assertion, 512d vector norm, and idempotent upsert.
GSD-04: Dual-Retrieval Pipeline, Reranker, Temporal Guardrail & Async Memory Engine
- Wire FastAPI chat endpoint to run parallel queries: hybrid_search_kafka (top-40) + Qwen3-Reranker-0.6B / BGE-Reranker-v2-M3 (top-6) AND per-user Tier 2/3 memory retrieval using calibrated 30-day half-life decay (0.20 * 0.5^(days/30) + 0.30 * (imp/10) + 0.50 * cos_sim).
- Add lightweight TimeChara Temporal Guardrail detecting post-1924 queries and injecting [TEMPORAL_BOUNDARY] hint.
- Implement non-blocking FastAPI BackgroundTasks memory extractor performing ADD/UPDATE/INVALIDATE/NOOP on user_memories + episode importance scoring + periodic reflection synthesis.
- Expose POST /api/feedback, GET /api/memories, and DELETE /api/memories/{id}.
- Gate: Pytest integration suite passes for RRF+reranker, 30-day decay math, post-1924 hint injection, async contradiction invalidation (valid_to set), and multi-tenant isolation.
GSD-06: SFT Dataset Builder + Bulletproof Colab L4 Training Harness (training/)
- Build training/build_sft_dataset.py assembling the 45/25/15/5/10 dataset mix (including >=150 Character-LLM protective anti-anachronism scenes) with strict train/val/test split validation.
- Build training/colab_sft_gemma4_12b.py and .ipynb using Unsloth gemma-4-12b-it 4-bit QLoRA, train_on_responses_only, packing=True, EarlyStoppingCallback, dual Drive+HF Hub checkpointing (save_only_model=False, save_total_limit=2), auto-resume, and mandatory finally: drive.flush_and_unmount(); runtime.unassign().
- Gate: py_compile + unit tests validate dataset schema, chat-template masking tokens, and presence of finally runtime.unassign() guard.
GSD-07: Automated 5-Gate Evaluation Harness (eval/)
- Build eval/run_suite.py implementing locked JSON test suites for: (1) PersonaGym 5-axis rubric, (2) TimeChara 50-question post-1924 anachronism test, (3) EQ-Bench Slop & 4-gram repetition analyzer, (4) HoneyHive held-out forgetting canary, and (5) Retrieval Recall@5/MRR@3 evaluator.
- Output structured Markdown + JSON report formatted for Gemini CTO sign-off.
- Gate: Suite executes cleanly in mock/dry-run mode and produces a valid CTO scorecard JSON.
GSD-08: Weekly Presidio PII Scrub + Human-Anchor KTO Pipeline (training/weekly_kto.py)
- Build offline pipeline exporting message_feedback logs, scrubbing all PII with Microsoft Presidio, filtering adversarial prompts, blending >=30% locked human anchor replay data, and generating a credit-safe Colab L4 Unsloth KTOTrainer script with finally: runtime.unassign().
- Gate: Unit tests prove emails/phones/names are 100% redacted by Presidio and anchor replay ratio enforces >=30% floor.
PHASE B: EXECUTE RALPH LOOP AUTONOMOUSLY (AUTHORIZED)
docker-sbx is installed and ./ralph.sh --login --agent codex is complete for this repo. After generating .agent/tasks.json and .agent/PROMPT.md:
1. Ensure ralph.sh is executable (chmod +x ralph.sh).
2. Run a single-task smoke test first:
3. ./ralph.sh --agent codex --once
  - Inspect exit code (0=COMPLETE, 1=MAX_ITERATIONS, 2=BLOCKED, 3=DECIDE) and .agent/logs/LOG.md.
  - If sandbox auth is missing, stop and tell me to run ./ralph.sh --login --agent codex.
4. If --once succeeds, run the remaining tasks in modest batches:
5. ./ralph.sh --agent codex -n 8
6. Host-side completion fallback: If coding tasks succeed inside the sandbox and network-dependent steps (e.g., Supabase live migration push, HF Hub sync, or git push) exit with BLOCKED, execute those remaining steps on the host machine.
7. Output a terse CTO summary listing commits created (git log --oneline -n 12), test verdicts, and updated /AI_MEMORY.md status.
Execution Prompt 2: Antigravity 2.0 Frontend Overhaul (GSD-05) + Reticle Live Proof
Run this in Antigravity 2.0 immediately after Codex finishes GSD-02 and GSD-04, ensuring exact skill hydration paths and live Reticle verification:
ACTIVATE SKILLS (call view_file on each SKILL.md BEFORE editing any source file):
1. /chisle (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/chisle/SKILL.md)
2. [Skill: baseline-ui] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/baseline-ui/SKILL.md)
3. [Skill: antislop-ui] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/antislop-ui/SKILL.md)
4. [Skill: antislop-copywriting] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/antislop-copywriting/SKILL.md)
5. [Skill: antislop-code] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/antislop-code/SKILL.md)
6. [Skill: fixing-accessibility] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/fixing-accessibility/SKILL.md)
7. [Skill: fixing-motion-performance] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/fixing-motion-performance/SKILL.md)
8. [Skill: reticle] (Path: /home/alucard/Documents/Antigraivty_Data/.agents/skills/reticle/SKILL.md)
CONTEXT SYNC:
First call view_file on /AI_MEMORY.md (Sections 1, 2, and 5) to read the exact FastAPI SSE streaming, feedback, and memory API contracts created by Codex. Do NOT guess endpoints.
TASK (GSD-05 — Natural Franz Kafka Chat UI, Feedback Controls & Memory Drawer):
Upgrade the Next.js chat interface in AI-Bot:
1. Eliminate Canned-Bot UX: Replace rigid/predefined reply stubs with live SSE token streaming against POST /api/chat/stream. Replace generic AI marketing copy with restrained, literary, human-crafted Prague-1924 interface copy (zero banned buzzwords like "seamless", "supercharge", "delve").
2. Feedback Loop Controls: Add accessible thumbs-up / thumbs-down feedback icon buttons on every assistant message wired to POST /api/feedback (feeding the weekly KTO pipeline) with clear optimistic state and aria-label attributes.
3. Transparent User Memory & Historical Citation Drawer: Add an accessible slide-over drawer (using headless Radix/Base UI/React Aria primitives) showing (a) historical pre-1924 passages informing the current reply, and (b) Kafka's remembered facts about the signed-in user from GET /api/memories with an irreversible AlertDialog-guarded "Forget this memory" action wired to DELETE /api/memories/{id}.
STRICT EXECUTION CONSTRAINTS:
- CHISLE MODE: Zero conversational filler. Grep symbols and read bounded line slices only.
- BASELINE UI + ANTI-SLOP: Use Tailwind defaults and cn(). Use h-dvh (never h-screen) and env(safe-area-inset-*). Use text-balance on headings, text-pretty on body, tabular-nums on timestamps/counts. BAN purple/neon gradients, glowing borders, and generic 3-column AI cards; use crisp archival paper/ink tonal hierarchy and restrained borders.
- ACCESSIBILITY & MOTION: Semantic <button> elements, visible focus-visible:ring-2 rings, WCAG AA contrast (>=4.5:1), 44x44px mobile touch targets, zero horizontal overflow. Animate ONLY transform and opacity (<=200ms) with prefers-reduced-motion guards.
- COMMENT HYGIENE: Strip tautological comments; keep only non-obvious invariants.
MANDATORY INSIDE-OUT LIVE VERIFICATION ([Skill: reticle]):
1. Call reticle_session({ action: "list" }). If empty, inspect the why field, fix dev server/tab state, and re-check (do NOT blindly re-init).
2. Prove three user journeys using reticle_act_and_wait with explicit pre-declared intent and until predicates (DOM + HTTP 200 + zero console errors):
  - Journey A: Sending an open-ended philosophical question streams a live Kafka reply with zero console errors.
  - Journey B: Clicking thumbs-up sends POST /api/feedback (HTTP 200) and persists active state.
  - Journey C: Opening the Memory Drawer loads GET /api/memories (HTTP 200) and displays user-scoped memories cleanly.
3. Require verified: "yes" on all three checks (reject unknown or no-fault).
4. Run npx @reticlehq/server gate --since HEAD~1 and append the verified GSD-05 completion entry + Reticle verdicts to /AI_MEMORY.md.
OUTPUT FORMAT:
Deliver changed files summary + Reticle gate proof first, followed by at most 3 terse trade-off bullets.
Seven-Day Launch Sequence
1. Day 1 (Zero GPU Credits): Execute the four-command repository bootstrap (graphify . --code-only and ralph-loop init), launch Execution Prompt 1 in a fresh Codex chat to complete GSD-00 through GSD-04, and let Gemini CTO review the GSD-00 baseline audit in .agent/logs/LOG.md. Switching off retired Groq Llama 3 IDs onto qwen/qwen3.8-27b alongside Contextual Hybrid RAG and Supabase 4-Tier Memory fixes conversational naturalness immediately.
2. Days 2–3 (Frontend & Live Verification): Once GSD-04 publishes final API contracts to /AI_MEMORY.md, run Execution Prompt 2 in Antigravity 2.0 to ship GSD-05 backed by Reticle verified: "yes" runtime proof.
3. Days 4–5 (Zero-GPU Corpus & SFT Assembly): Run GSD-03 locally to populate Supabase halfvec(512) with Kafka PD texts, Plato/Aristotle/Mythology, and filtered britannica11/eb1911 + 1922 Britannica entries, then build and lint the Stage 1 SFT dataset (GSD-06) on CPU before touching Colab.
4. Day 6 (First Credit-Safe Colab L4 Training Run — ~1.51 CU Modeled): Run a 20-step canary check on free T4 to verify chat-template masking, then execute colab_sft_gemma4_12b.ipynb on an L4 GPU protected by dual checkpointing and finally: drive.flush_and_unmount(); runtime.unassign().
5. Day 7 (CTO Gate Review & Serverless Cutover): Execute GSD-07 (eval/run_suite.py) across Gates 1–5, log Gemini CTO's approval in /AI_MEMORY.md, deploy the winning adapter to Modal Serverless (vLLM + LoRA) or Fireworks Serverless LoRA, and schedule the weekly Presidio + Human-Anchor KTO loop (GSD-08).




https://notebook.google.com/notebook/9fc3ac04-3ca4-488b-b49e-3cc01410d639


