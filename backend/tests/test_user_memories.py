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


def test_user_memories() -> None:
    """Replay the migration and race two authenticated sessions for slot 200."""
    migration = (MIGRATIONS / "002_four_tier_rls_memory.sql").read_text()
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
    {(MIGRATIONS / "001_hybrid_rag_halfvec.sql").read_text()}
    {migration}
    {guest}
    INSERT INTO user_memories(content) SELECT 'guest' FROM generate_series(1,199);
    RESET ROLE;
    {migration}
    SET ROLE authenticated;
    SET request.jwt.claims = '{{"sub":"{MEMBER}","is_anonymous":false}}';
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
    assert "visible|201" in output
    assert "missing|0" in output
    assert "Anonymous memory limit exceeded" in output
    assert "active|200" in output
