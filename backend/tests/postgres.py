import subprocess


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
