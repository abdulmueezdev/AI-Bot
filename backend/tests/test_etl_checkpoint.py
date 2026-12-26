from pathlib import Path

from tests.postgres import run_sql


def test_checkpoint_replay_and_grants() -> None:
    """Replay with a reservation and verify only privileged updates succeed."""
    migration = (
        Path(__file__).parents[1] / "supabase/migrations/003_etl_checkpoint.sql"
    ).read_text()
    assert run_sql(f"""
        CREATE ROLE anon;
        CREATE ROLE authenticated;
        CREATE ROLE service_role BYPASSRLS;
        {migration}
        SET ROLE service_role;
        UPDATE etl_checkpoint SET revision=1, requests='[[123,20]]', offsets='{{"a":25}}'
            WHERE revision=0;
        UPDATE etl_checkpoint SET revision=2 WHERE revision=0;
        RESET ROLE;
        {migration}
        SELECT revision, requests, offsets FROM etl_checkpoint;
        SELECT relrowsecurity, has_table_privilege('anon', oid, 'SELECT'),
            has_any_column_privilege('authenticated', oid, 'UPDATE'),
            has_table_privilege('service_role', oid, 'DELETE')
            FROM pg_class WHERE oid='public.etl_checkpoint'::regclass;
    """).splitlines() == ['1|[[123, 20]]|{"a": 25}', "t|f|f|f"]
