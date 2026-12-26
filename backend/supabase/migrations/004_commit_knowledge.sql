BEGIN;
GRANT USAGE ON SCHEMA extensions TO service_role;
GRANT SELECT, INSERT, UPDATE ON public.knowledge_chunks TO service_role;

CREATE OR REPLACE FUNCTION public.commit_knowledge(batch jsonb, growth bigint)
RETURNS integer LANGUAGE plpgsql SECURITY INVOKER
SET search_path = pg_catalog, public, extensions AS $$
DECLARE
    written integer;
    additions integer;
BEGIN
    IF growth IS NULL OR growth <= 0 OR batch IS NULL
       OR jsonb_array_length(batch) NOT BETWEEN 1 AND 25 THEN
        RAISE EXCEPTION 'Invalid ETL reservation';
    END IF;
    LOCK TABLE public.knowledge_chunks IN SHARE ROW EXCLUSIVE MODE;
    SELECT count(*) INTO additions FROM jsonb_array_elements(batch) item
    WHERE NOT EXISTS (SELECT FROM public.knowledge_chunks
                      WHERE chunk_key = item->>'chunk_key');
    IF (SELECT count(*) FROM public.knowledge_chunks) + additions > 25000
       OR pg_total_relation_size('public.knowledge_chunks')
        + pg_total_relation_size('public.etl_checkpoint') + growth >= 200000000 THEN
        RETURN 0;
    END IF;

    INSERT INTO public.knowledge_chunks AS k
        (chunk_key, domain, era_year, context_header, content, embedding)
    SELECT chunk_key, domain, era_year, context_header, content, embedding::halfvec(512)
    FROM jsonb_to_recordset(batch) AS r(
        chunk_key text, domain text, era_year integer, context_header text,
        content text, embedding text)
    ON CONFLICT (chunk_key) DO UPDATE SET
        domain = excluded.domain, era_year = excluded.era_year,
        context_header = excluded.context_header, content = excluded.content,
        embedding = excluded.embedding;
    GET DIAGNOSTICS written = ROW_COUNT;
    IF pg_total_relation_size('public.knowledge_chunks')
       + pg_total_relation_size('public.etl_checkpoint') >= 200000000 THEN
        RAISE EXCEPTION 'Knowledge capacity reached';
    END IF;
    RETURN written;
END;
$$;
REVOKE ALL ON FUNCTION public.commit_knowledge(jsonb, bigint) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.commit_knowledge(jsonb, bigint) TO service_role;
COMMIT;
