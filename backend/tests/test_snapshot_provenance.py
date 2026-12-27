from pathlib import Path
from unittest.mock import patch

import pytest

from app.auth import create_snapshot_client

from tests.postgres import run_sql
from tests.test_owner_apis import MSG_A, USER_A, USER_B


def test_snapshot_provenance() -> None:
    """Replay the complete schema and exercise both authenticated JWT types."""
    migrations = Path(__file__).parents[1] / "supabase/migrations"
    sql = "\n".join(path.read_text() for path in sorted(migrations.glob("*.sql")))
    denied = f"""
        DO $$
        BEGIN
            BEGIN
                INSERT INTO chat_messages (message_id, clone_id, prompt_snapshot, response_snapshot)
                VALUES ('{MSG_A}', 'alucard', 'fake', 'fake');
                RAISE EXCEPTION 'chat insert allowed';
            EXCEPTION WHEN insufficient_privilege THEN NULL;
            END;
            BEGIN
                INSERT INTO message_feedback (user_id, message_id, rating, prompt_snapshot, response_snapshot)
                VALUES (auth.uid(), '{MSG_A}', 'up', 'fake', 'fake');
                RAISE EXCEPTION 'feedback insert allowed';
            EXCEPTION WHEN insufficient_privilege THEN NULL;
            END;
        END $$;
    """
    output = run_sql(
        f"""
        CREATE ROLE anon;
        CREATE ROLE service_role BYPASSRLS;
        CREATE ROLE authenticated;
        CREATE SCHEMA auth;
        GRANT USAGE ON SCHEMA auth TO authenticated;
        CREATE TABLE auth.users (id uuid PRIMARY KEY, is_anonymous boolean);
        INSERT INTO auth.users VALUES ('{USER_A}', false), ('{USER_B}', true);
        CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$
            SELECT (current_setting('request.jwt.claims', true)::jsonb ->> 'sub')::uuid
        $$;
        {sql}
        {sql}
        SET ROLE authenticated;
        SET request.jwt.claims = '{{"sub":"{USER_A}","is_anonymous":false}}';
        {denied}
        SET request.jwt.claims = '{{"sub":"{USER_B}","is_anonymous":true}}';
        {denied}
        SET ROLE service_role;
        INSERT INTO chat_messages (user_id, message_id, clone_id, prompt_snapshot, response_snapshot)
        VALUES ('{USER_A}', '{MSG_A}', 'alucard', 'hi', 'hello');
        INSERT INTO message_feedback (user_id, message_id, rating, prompt_snapshot, response_snapshot)
        SELECT user_id, message_id, 'up', prompt_snapshot, response_snapshot FROM chat_messages;
        SET ROLE authenticated;
        UPDATE message_feedback SET rating = 'down';
        SET request.jwt.claims = '{{"sub":"{USER_A}","is_anonymous":false}}';
        SELECT rating FROM message_feedback;
        UPDATE message_feedback SET rating = 'down', reason = 'test';
        SELECT rating, reason FROM message_feedback;
        DO $$
        BEGIN
            BEGIN
                UPDATE message_feedback SET prompt_snapshot = 'fake';
                RAISE EXCEPTION 'snapshot update allowed';
            EXCEPTION WHEN insufficient_privilege THEN NULL;
            END;
        END $$;
        DO $$
        BEGIN
            BEGIN
                UPDATE chat_messages SET response_snapshot = 'tampered';
                RAISE EXCEPTION 'update allowed';
            EXCEPTION WHEN insufficient_privilege THEN NULL;
            END;
            BEGIN
                DELETE FROM chat_messages;
                RAISE EXCEPTION 'delete allowed';
            EXCEPTION WHEN insufficient_privilege THEN NULL;
            END;
        END $$;
        SET request.jwt.claims = '{{"sub":"{USER_B}","is_anonymous":true}}';
        SELECT 'b_count', count(*) FROM chat_messages;
        SET request.jwt.claims = '{{"sub":"{USER_A}","is_anonymous":false}}';
        SELECT 'a_count', count(*) FROM chat_messages;
        """
    ).splitlines()
    assert output == ["up", "down|test", "b_count|0", "a_count|1"]


def test_snapshot_client_requires_separate_server_key() -> None:
    """Reject missing credentials without falling back to the public client."""
    with patch("app.auth.get_settings") as settings, patch("app.auth.create_client") as factory:
        config = settings.return_value
        config.supabase_service_role_key = " "
        with pytest.raises(RuntimeError, match="SUPABASE_SERVICE_ROLE_KEY"):
            create_snapshot_client()
        factory.assert_not_called()
        config.supabase_service_role_key = "fixture"
        create_snapshot_client()
        assert factory.call_args.args == (config.supabase_url, "fixture")
        options = factory.call_args.kwargs["options"]
        assert not options.persist_session and not options.auto_refresh_token
