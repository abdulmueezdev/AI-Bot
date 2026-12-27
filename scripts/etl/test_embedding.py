import json
from copy import deepcopy
from unittest.mock import MagicMock

import httpx
import pytest
from google import genai
from google.genai import types

from chunks import Chunk
from embedding import Checkpoint, State, embed_documents


class Memory(Checkpoint):
    def __init__(self) -> None:
        self.state = State(0, [], {})

    def load(self) -> State:
        return deepcopy(self.state)

    def save(self, state: State) -> None:
        self.state = deepcopy(state)


class Run:
    def __init__(self) -> None:
        self.now = 100000.0
        self.store = Memory()
        self.calls: list[tuple[float, int]] = []
        self.rows = [
            Chunk(str(i), "kafka_canon", 1911, "header", "x" * 600) for i in range(51)
        ]
        self.commit = MagicMock(return_value=True)
        self.status = 200
        self.width = 512

    def respond(self, request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("gemini-embedding-001:batchEmbedContents")
        docs = json.loads(request.content)["requests"]
        for doc in docs:
            assert doc["taskType"] == "RETRIEVAL_DOCUMENT"
            assert doc["outputDimensionality"] == 512
            assert doc["content"]["parts"][0]["text"].startswith("header\n")
        self.calls.append((self.now, len(docs)))
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"code": self.status}})
        return httpx.Response(
            200, json={"embeddings": [{"values": [1.0] * self.width}] * len(docs)}
        )

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def run(self, **limits: int) -> int:
        options: types.HttpOptionsDict = {
            "client_args": {"transport": httpx.MockTransport(self.respond)}
        }
        with genai.Client(api_key="dummy", http_options=options) as sdk:
            return embed_documents(
                self.rows,
                sdk,
                self.store,
                self.commit,
                lambda: self.now,
                self.sleep,
                **limits,
            )


def test_limits_tail_and_restart() -> None:
    run = Run()
    assert run.run() == run.run() == 51
    assert run.calls == [(100000, 25), (100060, 25), (100085, 1)]
    assert run.commit.call_args.args[0] == run.rows[-1:]


def test_daily_limit() -> None:
    run = Run()
    run.store.state.requests = [[run.now - 100, 1, 1]] * 999
    assert run.run(max_chunks_per_day=1100) == run.run(max_chunks_per_day=1100) == 25
    assert len(run.calls) == 1
    run.now += 86400
    assert run.run() == 51
    assert run.commit.call_args_list[1].args[0] == run.rows[25:50]


def test_retry_pending() -> None:
    run = Run()
    run.status = 429
    assert run.run() == 0
    assert len(run.calls) == 1
    run.status = 200
    run.width = 511
    with pytest.raises(ValueError, match="512d"):
        run.run()
    run.commit.assert_not_called()
    run.width = 512
    run.commit.side_effect = [True, False, True, True]
    assert run.run() == 25
    assert run.run() == 51
    assert run.commit.call_args_list[1] == run.commit.call_args_list[2]
    assert len(run.store.state.requests) == 6


def test_stale_reservation() -> None:
    client = MagicMock()
    table = client.table.return_value
    table.select.return_value.single.return_value.execute.return_value.data = {
        "revision": 7,
        "requests": [],
        "offsets": {},
    }
    update = table.update.return_value
    update.eq.return_value.execute.return_value.data = []
    store = Checkpoint(client)
    with pytest.raises(RuntimeError, match="Checkpoint changed"):
        store.save(store.load())
    update.eq.assert_called_once_with("revision", 7)


def test_rolling_chunks_and_legacy_restart() -> None:
    run = Run()
    run.store.state.requests = [[run.now - 100, 1]] * 37
    assert run.run() == run.run() == 5
    assert run.calls == [(100000, 5)]
    run.now += 86300
    assert run.run() == 51
    assert run.calls[1][1] == 25


def test_failed_attempt_consumes_custom_budget() -> None:
    run = Run()
    run.status = 429
    assert run.run(max_chunks_per_day=3) == 0
    run.status = 200
    assert run.run(max_chunks_per_day=3) == 0
    assert run.calls == [(100000, 3)]
