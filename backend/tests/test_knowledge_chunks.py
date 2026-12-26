from pathlib import Path
import subprocess

MIGRATION = Path(__file__).parents[1] / "supabase/migrations/001_hybrid_rag_halfvec.sql"


def test_knowledge_chunks() -> None:
    """Apply twice in isolated PostgreSQL and exercise the corpus contract."""
    migration = MIGRATION.read_text()
    sql = f"""
    CREATE ROLE anon;
    CREATE ROLE authenticated;
    CREATE TABLE documents (id int);
    INSERT INTO documents VALUES (42);
    {migration}
    INSERT INTO knowledge_chunks (chunk_key, domain, era_year, context_header,
                                  content, embedding)
    VALUES ('book/1', 'kafka_canon', 1924, 'Trial', 'Court', array_fill(1::real, ARRAY[512]));
    {migration}
    SET search_path = public, extensions;
    SET hnsw.iterative_scan = relaxed_order;
    SET hnsw.ef_search = 80;
    SELECT embedding <=> embedding FROM knowledge_chunks;
    SELECT name, setting FROM pg_settings WHERE name IN
        ('hnsw.iterative_scan', 'hnsw.ef_search') ORDER BY name;
    SELECT indexdef FROM pg_indexes WHERE tablename = 'knowledge_chunks';
    INSERT INTO knowledge_chunks (chunk_key, domain, era_year, context_header,
                                  content, embedding)
    SELECT chunk_key, domain, era_year, context_header, 'Judge', embedding
    FROM knowledge_chunks ON CONFLICT (chunk_key) DO UPDATE SET content = excluded.content;
    SELECT 'legacy', id FROM documents;
    SET ROLE anon;
    SELECT count(*), min(search_vector::text) FROM knowledge_chunks;
    RESET ROLE;
    DO $$
    BEGIN
        BEGIN
            UPDATE knowledge_chunks SET era_year = 1925;
            RAISE EXCEPTION 'future accepted';
        EXCEPTION WHEN check_violation THEN NULL;
        END;
        BEGIN
            UPDATE knowledge_chunks SET era_year = NULL;
            RAISE EXCEPTION 'null accepted';
        EXCEPTION WHEN not_null_violation THEN NULL;
        END;
        BEGIN
            UPDATE knowledge_chunks SET domain = 'unknown';
            RAISE EXCEPTION 'invalid domain accepted';
        EXCEPTION WHEN check_violation THEN NULL;
        END;
        BEGIN
            UPDATE knowledge_chunks SET embedding = '[1,2]';
            RAISE EXCEPTION 'invalid dimensions accepted';
        EXCEPTION WHEN data_exception THEN NULL;
        END;
        SET LOCAL ROLE anon;
        BEGIN
            DELETE FROM knowledge_chunks;
            RAISE EXCEPTION 'anonymous deletion allowed';
        EXCEPTION WHEN insufficient_privilege THEN NULL;
        END;
    END $$;
    """
    result = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "-i",
            "--network=none",
            "--user=postgres",
            "pgvector/pgvector:pg17",
            "bash",
            "-ec",
            "initdb -D /tmp/db >/dev/null; "
            "pg_ctl -D /tmp/db -l /tmp/server.log -w start >/dev/null; "
            "psql -XqAt -v ON_ERROR_STOP=1",
        ],
        input=sql,
        text=True,
        capture_output=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    output = result.stdout
    assert "hnsw.iterative_scan|relaxed_order" in output
    assert "hnsw.ef_search|80" in output
    assert "USING gin (search_vector)" in output
    assert (
        "USING hnsw (embedding halfvec_cosine_ops) WITH (m='16', ef_construction='64')"
        in output
    )
    assert "legacy|42" in output
    assert "1|'judge':2B 'trial':1A" in output
