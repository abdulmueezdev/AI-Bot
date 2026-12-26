from pathlib import Path

from tests.postgres import run_sql

MIGRATIONS = Path(__file__).parents[1] / "supabase/migrations"
GUEST = "00000000-0000-0000-0000-000000000001"
MEMBER = "00000000-0000-0000-0000-000000000002"


def denied(statement: str, error: str = "insufficient_privilege") -> str:
    """Require a specific PostgreSQL rejection in a subtransaction."""
    return f"""
    DO $$
    BEGIN
        {statement};
        RAISE EXCEPTION 'unexpected success';
    EXCEPTION WHEN {error} THEN NULL;
    END $$;
    """


def test_storage_contract() -> None:
    """Replay both migrations and race two authenticated sessions for slot 200."""
    migrations = "\n".join(
        (MIGRATIONS / name).read_text()
        for name in ("001_hybrid_rag_halfvec.sql", "002_four_tier_rls_memory.sql")
    )
    seeds, checks = tenant_checks()
    snapshot = storage_snapshot()
    guest = f"""SET ROLE authenticated;
        SET request.jwt.claims = '{{"sub":"{GUEST}","is_anonymous":true}}';"""
    transfer = f"UPDATE user_memories SET user_id = '{GUEST}'"
    forged = f"INSERT INTO user_memories(user_id,content) VALUES ('{GUEST}','forged')"
    output = run_sql(f"""
    CREATE EXTENSION dblink;
    CREATE ROLE anon;
    CREATE ROLE authenticated;
    CREATE SCHEMA auth;
    GRANT USAGE ON SCHEMA auth TO authenticated;
    CREATE TABLE auth.users (id uuid PRIMARY KEY, is_anonymous boolean);
    INSERT INTO auth.users VALUES ('{GUEST}', true), ('{MEMBER}', false);
    CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$
        SELECT (current_setting('request.jwt.claims', true)::jsonb ->> 'sub')::uuid
    $$;
    {migrations}
    SET ROLE anon;
    SELECT 'empty', count(*) FROM hybrid_search_kafka('court', NULL);
    RESET ROLE;
    INSERT INTO knowledge_chunks(chunk_key,domain,era_year,content,embedding)
    VALUES ('trial','kafka_canon',1924,'court',array_fill(1::real, ARRAY[512]));
    {guest}
    {seeds}
    INSERT INTO user_memories(content) SELECT 'guest' FROM generate_series(1,199);
    RESET ROLE;
    CREATE TEMP TABLE original AS {snapshot};
    {migrations}
    SELECT 'changed', count(*) FROM (TABLE original EXCEPT ALL ({snapshot})) AS differences;
    SELECT 'added', count(*) FROM (({snapshot}) EXCEPT ALL TABLE original) AS differences;
    SET ROLE anon;
    SELECT 'public', chunk_key FROM hybrid_search_kafka('court', NULL);
    {denied("DELETE FROM knowledge_chunks")}
    RESET ROLE;
    {checks}
    SET ROLE authenticated;
    SET request.jwt.claims = '{{"sub":"{MEMBER}","is_anonymous":false}}';
    SELECT 'hybrid', chunk_key, abs(score - 2.0/61) < 1e-10
    FROM hybrid_search_kafka('court', array_fill(1::real, ARRAY[512])::extensions.halfvec);
    {denied("UPDATE knowledge_chunks SET content='changed'")}
    INSERT INTO user_memories(content) SELECT 'member' FROM generate_series(1,201);
    SELECT 'visible', count(*) FROM user_memories;
    DO $$
    BEGIN
        UPDATE user_memories SET content = 'edited' WHERE user_id = '{GUEST}';
        IF FOUND THEN RAISE EXCEPTION 'foreign update'; END IF;
        DELETE FROM user_memories WHERE user_id = '{GUEST}';
        IF FOUND THEN RAISE EXCEPTION 'foreign delete'; END IF;
    END $$;
    {denied(forged)}
    {denied(transfer)}
    SET request.jwt.claims = '{{}}';
    SELECT 'missing', count(*) FROM user_memories;
    {denied("INSERT INTO user_memories(content) VALUES ('missing')")}
    RESET ROLE;
    SET ROLE anon;
    {denied("PERFORM 1 FROM user_memories")}
    RESET ROLE;

    SELECT dblink_connect('peer', 'dbname=postgres application_name=peer');
    SELECT dblink_exec('peer', $$ {guest} $$);
    BEGIN;
    {guest}
    INSERT INTO user_memories(content) VALUES ('last');
    RESET ROLE;
    SELECT dblink_send_query('peer', $$INSERT INTO user_memories(content) VALUES ('race')$$);
    DO $$
    BEGIN
        FOR i IN 1..100 LOOP
            PERFORM pg_stat_clear_snapshot();
            IF EXISTS (SELECT FROM pg_stat_activity WHERE application_name = 'peer'
                       AND wait_event = 'advisory') THEN RETURN; END IF;
            PERFORM pg_sleep(0.02);
        END LOOP;
        RAISE EXCEPTION 'concurrent writer did not wait';
    END $$;
    COMMIT;
    SELECT * FROM dblink_get_result('peer', false) AS result(status text);
    SELECT dblink_error_message('peer');
    {denied(transfer + " WHERE content = 'member'", "check_violation")}
    {guest}
    UPDATE user_memories SET valid_to = now() WHERE content = 'last';
    INSERT INTO user_memories(content) VALUES ('replacement');
    {denied("UPDATE user_memories SET valid_to = NULL WHERE content = 'last'", "check_violation")}
    SELECT 'active', count(*) FROM user_memories WHERE valid_to IS NULL;
    """)
    assert set(output.splitlines()).issuperset(
        {
            "empty|0",
            "changed|0",
            "added|0",
            "public|trial",
            "hybrid|trial|t",
        }
    )
    assert "user_episodes_ttl_90d" in output
    assert "visible|201" in output
    assert "missing|0" in output
    assert "Anonymous memory limit exceeded" in output
    assert "active|200" in output


def storage_snapshot() -> str:
    """Compare complete rows as administrator, including restricted columns."""
    tables = (
        "knowledge_chunks",
        "user_memories",
        "user_episodes",
        "user_relationship_state",
        "message_feedback",
        "memory_extraction_dlq",
    )
    return " UNION ALL ".join(
        f"SELECT '{table}', to_jsonb(t) FROM public.{table} AS t" for table in tables
    )


def tenant_checks() -> tuple[str, str]:
    """Check replayed guest rows and member operations across the new tables."""
    message = "12345678123456781234567812345678"
    tables = {
        "user_episodes": ("content,importance", "'episode',8", "importance=7"),
        "user_relationship_state": ("state", "'{}'", "state='{}'"),
        "message_feedback": (
            "message_id,rating,prompt_snapshot,response_snapshot",
            f"'{message}','up','prompt','reply'",
            "rating='down'",
        ),
        "memory_extraction_dlq": (
            "message_id,payload,last_error",
            f"'{message}','{{}}','failure'",
            "attempts=2",
        ),
    }
    seeds = ""
    checks = ""
    for table, (columns, values, change) in tables.items():
        insert = f"INSERT INTO {table} ({columns}) VALUES ({values})"
        seeds += insert + ";\n"
        forged = f"INSERT INTO {table} (user_id,{columns}) VALUES ('{GUEST}',{values})"
        update = f"UPDATE {table} SET {change}"
        delete = f"DELETE FROM {table}"
        mutable = table.startswith("user_")
        mutations = ""
        for statement, allowed in [
            (update, table != "memory_extraction_dlq"),
            (delete, mutable),
        ]:
            if allowed:
                mutations += f"""
                DO $$ BEGIN
                    {statement};
                    IF FOUND THEN RAISE EXCEPTION 'foreign mutation'; END IF;
                END $$;
                """
            else:
                mutations += denied(statement)
        checks += f"""
        SET ROLE authenticated;
        SET request.jwt.claims = '{{"sub":"{GUEST}","is_anonymous":true}}';
        DO $$ BEGIN
            IF (SELECT count(user_id) FROM {table}) <> 1 THEN RAISE EXCEPTION 'lost row'; END IF;
        END $$;
        SET request.jwt.claims = '{{"sub":"{MEMBER}","is_anonymous":false}}';
        DO $$ BEGIN
            IF EXISTS (SELECT user_id FROM {table}) THEN RAISE EXCEPTION 'leak'; END IF;
        END $$;
        {mutations}
        {denied(forged)}
        {insert};
        {denied(f"UPDATE {table} SET user_id='{GUEST}'")}
        SET request.jwt.claims = '{{}}';
        DO $$ BEGIN
            IF EXISTS (SELECT user_id FROM {table}) THEN RAISE EXCEPTION 'missing uid'; END IF;
        END $$;
        RESET ROLE;
        SET ROLE anon;
        {denied(f"PERFORM user_id FROM {table}")}
        {denied(insert)}
        RESET ROLE;
        """
    return (
        seeds,
        f"""
    {checks}
    SET ROLE authenticated;
    SET request.jwt.claims = '{{"sub":"{MEMBER}","is_anonymous":false}}';
    UPDATE message_feedback SET rating='down';
    {denied("UPDATE message_feedback SET rating='bad'", "check_violation")}
    {denied("PERFORM prompt_snapshot FROM message_feedback")}
    {denied("PERFORM response_snapshot FROM message_feedback")}
    {denied("UPDATE message_feedback SET response_snapshot='other'")}
    {denied("UPDATE message_feedback SET message_id=gen_random_uuid()")}
    {denied("PERFORM payload FROM memory_extraction_dlq")}
    {denied("UPDATE memory_extraction_dlq SET attempts=2")}
    RESET ROLE;
    SET enable_seqscan = off;
    EXPLAIN SELECT id FROM user_episodes WHERE last_accessed_at < now() - interval '90 days';
    RESET enable_seqscan;
    """,
    )
