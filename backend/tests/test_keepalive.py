import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import yaml

from tests.postgres import run_sql
from tests.test_knowledge_chunks import MIGRATION

WORKFLOW = Path(__file__).parents[2] / ".github/workflows/supabase-keepalive.yml"


def test_keepalive() -> None:
    """Exercise the scheduled command with anonymous counts and HTTP failures."""
    workflow = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
    assert workflow["on"] == {"schedule": [{"cron": "0 12 */4 * *"}]}
    assert workflow["permissions"] == {}
    (job,) = workflow["jobs"].values()
    (step,) = job["steps"]
    assert step["env"] == {
        name: "${{ secrets." + name + " }}"
        for name in ("SUPABASE_URL", "SUPABASE_ANON_KEY")
    }
    counts = run_sql(f"""
        CREATE ROLE anon;
        CREATE ROLE authenticated;
        {MIGRATION.read_text()}
        SET ROLE anon;
        SELECT count(*) FROM knowledge_chunks;
        RESET ROLE;
        INSERT INTO knowledge_chunks (chunk_key, domain, era_year, context_header,
                                      content, embedding)
        VALUES ('book/1', 'kafka_canon', 1924, 'Trial', 'Court', array_fill(1::real, ARRAY[512]));
        SET ROLE anon;
        SELECT count(*) FROM knowledge_chunks;
    """).splitlines()
    assert counts == ["0", "1"]
    requests = []

    class CountHandler(BaseHTTPRequestHandler):
        def do_HEAD(self) -> None:
            """Return PostgREST count headers without a response body."""
            requests.append(
                (self.path, self.headers.get("Prefer"), self.headers.get("apikey"))
            )
            self.send_response(status)
            self.send_header("Content-Range", content_range)
            self.end_headers()

    with HTTPServer(("127.0.0.1", 0), CountHandler) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            for status, content_range in [
                (200, f"*/{counts[0]}"),
                (200, f"0-0/{counts[1]}"),
                (206, "0-0/2"),
                (302, ""),
                (401, ""),
                (503, ""),
            ]:
                requests.clear()
                result = subprocess.run(
                    ["bash", "-e", "-c", step["run"]],
                    env={
                        "SUPABASE_URL": f"http://127.0.0.1:{server.server_port}/",
                        "SUPABASE_ANON_KEY": "fixture-key",
                    },
                    capture_output=True,
                    timeout=5,
                )
                assert requests == [
                    (
                        "/rest/v1/knowledge_chunks?select=chunk_key&limit=1",
                        "count=exact",
                        "fixture-key",
                    )
                ]
                assert (result.returncode == 0) == (200 <= status < 300)
                assert b"fixture-key" not in result.stdout + result.stderr
        finally:
            server.shutdown()
            thread.join()
