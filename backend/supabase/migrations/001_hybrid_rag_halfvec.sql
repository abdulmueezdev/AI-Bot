CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;

CREATE TABLE IF NOT EXISTS public.knowledge_chunks (
    chunk_key text PRIMARY KEY CHECK (btrim(chunk_key) <> ''),
    domain text NOT NULL CHECK (domain IN (
        'kafka_canon', 'classical_antiquity', 'era_encyclopedia'
    )),
    era_year int NOT NULL CHECK (era_year <= 1924),
    context_header text,
    content text NOT NULL,
    search_vector tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('simple', coalesce(context_header, '')), 'A') ||
        setweight(to_tsvector('simple', content), 'B')
    ) STORED,
    embedding extensions.halfvec(512) NOT NULL
);

CREATE INDEX IF NOT EXISTS knowledge_chunks_search_idx
    ON public.knowledge_chunks USING gin (search_vector);
CREATE INDEX IF NOT EXISTS knowledge_chunks_embedding_idx
    ON public.knowledge_chunks USING hnsw (embedding extensions.halfvec_cosine_ops)
    WITH (m = 16, ef_construction = 64);

ALTER TABLE public.knowledge_chunks ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS knowledge_chunks_read ON public.knowledge_chunks;
CREATE POLICY knowledge_chunks_read ON public.knowledge_chunks FOR SELECT USING (true);
GRANT SELECT ON public.knowledge_chunks TO anon, authenticated;
