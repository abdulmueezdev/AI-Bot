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

GRANT USAGE ON SCHEMA extensions TO anon, authenticated;

CREATE OR REPLACE FUNCTION public.hybrid_search_kafka(
    query_text text, query_embedding extensions.halfvec(512), match_count integer DEFAULT 10
) RETURNS TABLE (
    chunk_key text, domain text, era_year integer, context_header text,
    content text, score double precision
)
LANGUAGE sql STABLE SECURITY INVOKER
SET search_path = pg_catalog, pg_temp
SET hnsw.iterative_scan = relaxed_order
SET hnsw.ef_search = 80
AS $$
    WITH lexical AS (
        SELECT c.chunk_key, row_number() OVER (
            ORDER BY ts_rank_cd(c.search_vector, q) DESC, c.chunk_key
        ) AS pos
        FROM public.knowledge_chunks c, plainto_tsquery('simple', query_text) q
        WHERE c.search_vector @@ q
        ORDER BY pos
        LIMIT 80
    ), nearest AS MATERIALIZED (
        SELECT c.chunk_key, c.embedding OPERATOR(extensions.<=>) query_embedding AS distance
        FROM public.knowledge_chunks c
        WHERE query_embedding IS NOT NULL
        ORDER BY distance
        LIMIT 80
    ), semantic AS (
        -- Relaxed HNSW scans can emit candidates out of distance order.
        SELECT chunk_key, row_number() OVER (ORDER BY distance, chunk_key) AS pos
        FROM nearest
        WHERE distance < 'NaN'::float8
    ), fused AS (
        SELECT chunk_key, sum(1::float8 / (60 + pos)) AS score
        FROM (
            SELECT * FROM lexical
            UNION ALL
            SELECT * FROM semantic
        ) ranks
        GROUP BY chunk_key
        ORDER BY score DESC, chunk_key
        LIMIT greatest(0, least(coalesce(match_count, 10), 80))
    )
    SELECT c.chunk_key, c.domain, c.era_year, c.context_header, c.content, f.score
    FROM fused f JOIN public.knowledge_chunks c USING (chunk_key)
    ORDER BY f.score DESC, c.chunk_key;
$$;

REVOKE ALL ON FUNCTION public.hybrid_search_kafka(text, extensions.halfvec, integer)
    FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.hybrid_search_kafka(text, extensions.halfvec, integer)
    TO anon, authenticated;
