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
    output = run_sql(sql)
    assert "hnsw.iterative_scan|relaxed_order" in output
    assert "hnsw.ef_search|80" in output
    assert "USING gin (search_vector)" in output
    assert (
        "USING hnsw (embedding halfvec_cosine_ops) WITH (m='16', ef_construction='64')"
        in output
    )
    assert "legacy|42" in output
    assert "1|'judge':2B 'trial':1A" in output


def run_sql(sql: str) -> str:
    """Run a script on a fresh offline cluster and return psql rows."""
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
    return result.stdout


def test_hybrid_search() -> None:
    """Reverse lexical and cosine leaders and check their tied fusion."""
    vector = "array_fill(1::real, ARRAY[512])::extensions.halfvec"
    search = f"hybrid_search_kafka('court', {vector}"
    output = run_sql(f"""
        CREATE ROLE anon;
        CREATE ROLE authenticated;
        {MIGRATION.read_text()}
        SET hnsw.iterative_scan = off;
        SET hnsw.ef_search = 37;
        SELECT count(*) FROM {search});
        INSERT INTO knowledge_chunks VALUES
            ('b', 'kafka_canon', 1911, NULL, 'court', DEFAULT, {vector}),
            ('a', 'kafka_canon', 1911, 'court', 'trial', DEFAULT,
             array_fill(1::real, ARRAY[256]) || array_fill(0::real, ARRAY[256])),
            ('c', 'kafka_canon', 1911, NULL, 'trial', DEFAULT,
             array_fill(-1::real, ARRAY[512]));
        SET ROLE anon;
        SELECT chunk_key, score FROM {search});
        SELECT chunk_key FROM {search}, 1);
        SELECT count(*) FROM {search}, -1);
        SET ROLE authenticated;
        SELECT chunk_key FROM hybrid_search_kafka('court', NULL);
        SELECT proconfig FROM pg_proc WHERE proname = 'hybrid_search_kafka';
        SHOW hnsw.iterative_scan;
        SHOW hnsw.ef_search;
    """).splitlines()
    tied = 1 / 61 + 1 / 62
    assert output[:8] == ["0", f"a|{tied}", f"b|{tied}", f"c|{1 / 63}", "a", "0", "a", "b"]
    assert "hnsw.iterative_scan=relaxed_order" in output[8]
    assert "hnsw.ef_search=80" in output[8]
    assert output[9:] == ["off", "37"]
