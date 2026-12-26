import pytest
import types
from dataclasses import dataclass

import app.vector_store as vector_store

# simple fake response container to emulate supabase execute() return
@dataclass
class FakeResponse:
    data: list | None = None
    count: int | None = None

# Fake client that exposes .table(...).insert(...).execute(), .rpc(...).execute() patterns
class FakeTableClient:
    def __init__(self, parent, behavior):
        self._parent = parent
        self._name = None
        self._behavior = behavior
        self._eq_filters = []

    def table(self, name):
        self._name = name
        return self

    def insert(self, rows):
        self._parent._last_insert_rows = rows
        return self

    def upsert(self, rows, on_conflict=None):
        self._parent._last_insert_rows = rows
        return self

    def execute(self):
        if self._behavior.get("raise_exception"):
            raise RuntimeError("Database error")
        return FakeResponse(data=self._behavior.get("insert_response", []))

    def select(self, *args, **kwargs):
        self._last_select = True
        return self

    def eq(self, key, val):
        self._eq_filters.append((key, val))
        return self

    def delete(self):
        self._last_delete = True
        return self

class FakeRPCClient:
    def __init__(self, response_data, should_raise=False):
        self._response_data = response_data
        self._should_raise = should_raise

    def rpc(self, name, params):
        self._last_rpc_name = name
        self._last_rpc_params = params
        
        class ExecWrapper:
            def __init__(self, data, should_raise):
                self.data = data
                self._should_raise = should_raise
            def execute(self):
                if self._should_raise:
                    raise RuntimeError("RPC error")
                return FakeResponse(data=self.data)
        return ExecWrapper(self._response_data, self._should_raise)

class FakeCountClient:
    def __init__(self, count, should_raise=False):
        self._count = count
        self._should_raise = should_raise
    def table(self, name):
        self._name = name
        return self
    def select(self, *args, **kwargs):
        return self
    def eq(self, key, val):
        return self
    def execute(self):
        if self._should_raise:
            raise RuntimeError("Count error")
        return FakeResponse(data=[], count=self._count)

@pytest.mark.asyncio
async def test_add_documents_calls_insert_and_returns_count(monkeypatch):
    fake = types.SimpleNamespace()
    fake._last_insert_rows = None
    fake_client = FakeTableClient(fake, behavior={"insert_response": []})

    vector_store._client = fake_client

    chunks = ["a", "b"]
    embeddings = [[0.1, 0.2], [0.3, 0.4]]
    metadatas = [{"source_file": "f1"}, {"source_file": "f2"}]
    ids = ["id1", "id2"]

    count = await vector_store.add_documents("clone_x", chunks=chunks, embeddings=embeddings, metadatas=metadatas, ids=ids)
    assert count == 2
    assert isinstance(fake._last_insert_rows, list)
    assert fake._last_insert_rows[0]["clone_id"] == "clone_x"
    assert fake._last_insert_rows[0]["metadata"]["doc_id"] == "id1"

@pytest.mark.asyncio
async def test_query_returns_filtered_results_and_dedup(monkeypatch):
    rows = [
        {"content": "same", "metadata": {"source_file": "f"}, "similarity": "0.95"},
        {"content": "same", "metadata": {"source_file": "f"}, "similarity": "0.90"},
        {"content": "other", "metadata": {"source_file": "f"}, "similarity": "0.85"},
        {"content": "low", "metadata": {"source_file": "f"}, "similarity": "0.10"},
    ]
    fake_rpc_client = FakeRPCClient(rows)
    monkeypatch.setattr(vector_store, "_get_client", lambda: fake_rpc_client)

    class FakeSettings:
        top_k_results = 2
        similarity_threshold = 0.5
    monkeypatch.setattr(vector_store, "get_settings", lambda: FakeSettings())

    import random
    monkeypatch.setattr(random, "sample", lambda pool, k: pool[:k])

    results = await vector_store.query("clone_a", [0.1, 0.2], top_k=2)
    assert len(results) <= 2
    assert any(r.text == "same" for r in results)
    assert all(r.similarity >= FakeSettings.similarity_threshold for r in results)

@pytest.mark.asyncio
async def test_query_returns_empty_list_on_exception(monkeypatch):
    fake_rpc_client = FakeRPCClient([], should_raise=True)
    monkeypatch.setattr(vector_store, "_get_client", lambda: fake_rpc_client)

    class FakeSettings:
        top_k_results = 2
        similarity_threshold = 0.5
    monkeypatch.setattr(vector_store, "get_settings", lambda: FakeSettings())

    results = await vector_store.query("clone_a", [0.1, 0.2], top_k=2)
    assert results == []

@pytest.mark.asyncio
async def test_get_counts_and_deletes(monkeypatch):
    monkeypatch.setattr(vector_store, "_get_client", lambda: FakeCountClient(count=5))
    cnt = await vector_store.get_collection_count("clone_x")
    assert cnt == 5

    monkeypatch.setattr(vector_store, "_get_client", lambda: FakeCountClient(count=3))
    cnt2 = await vector_store.get_file_chunk_count("clone_x", "myfile.py")
    assert cnt2 == 3

    class FakeDelClient:
        def table(self, name):
            return self
        def delete(self):
            return self
        def eq(self, k, v):
            return self
        def execute(self):
            return FakeResponse(data=[{"id": 1}, {"id": 2}])
            
    monkeypatch.setattr(vector_store, "_get_client", lambda: FakeDelClient())
    deleted = await vector_store.delete_collection("clone_x")
    assert deleted is True
    deleted_count = await vector_store.delete_file_chunks("clone_x", "f")
    assert deleted_count == 2

@pytest.mark.asyncio
async def test_get_counts_and_deletes_exceptions(monkeypatch):
    monkeypatch.setattr(vector_store, "_get_client", lambda: FakeCountClient(count=5, should_raise=True))
    cnt = await vector_store.get_collection_count("clone_x")
    assert cnt == 0

    cnt2 = await vector_store.get_file_chunk_count("clone_x", "myfile.py")
    assert cnt2 == 0

    class FakeDelClientThrows:
        def table(self, name):
            return self
        def delete(self):
            return self
        def eq(self, k, v):
            return self
        def execute(self):
            raise RuntimeError("Delete error")
            
    monkeypatch.setattr(vector_store, "_get_client", lambda: FakeDelClientThrows())
    deleted = await vector_store.delete_collection("clone_x")
    assert deleted is False
    deleted_count = await vector_store.delete_file_chunks("clone_x", "f")
    assert deleted_count == 0

@pytest.mark.asyncio
async def test_delete_with_no_data(monkeypatch):
    class FakeDelClientEmpty:
        def table(self, name):
            return self
        def delete(self):
            return self
        def eq(self, k, v):
            return self
        def execute(self):
            return FakeResponse(data=[])
            
    monkeypatch.setattr(vector_store, "_get_client", lambda: FakeDelClientEmpty())
    deleted = await vector_store.delete_collection("clone_x")
    assert deleted is False
    deleted_count = await vector_store.delete_file_chunks("clone_x", "f")
    assert deleted_count == 0

def test_get_client(monkeypatch):
    # Test that _get_client creates client successfully
    class FakeSettings:
        supabase_url = "http://fake-url.com"
        supabase_key = "fake-key"
    monkeypatch.setattr(vector_store, "get_settings", lambda: FakeSettings())
    
    # Reset the global
    vector_store._client = None
    
    def fake_create_client(url, key):
        return "fake_supabase_client"
    
    monkeypatch.setattr(vector_store, "create_client", fake_create_client)
    
    client = vector_store._get_client()
    assert client == "fake_supabase_client"
    
    # Next call should return same client
    client2 = vector_store._get_client()
    assert client2 == "fake_supabase_client"

def test_get_client_raises(monkeypatch):
    # Test that _get_client raises if variables are missing
    class FakeSettings:
        supabase_url = None
        supabase_key = None
    monkeypatch.setattr(vector_store, "get_settings", lambda: FakeSettings())
    
    vector_store._client = None
    
    with pytest.raises(RuntimeError, match="SUPABASE_URL and SUPABASE_KEY must be set in environment variables."):
        vector_store._get_client()


@pytest.mark.asyncio
async def test_kafka_hybrid_rpc_args_ties_and_provenance(monkeypatch):
    import json

    rows = [
        {
            "chunk_key": "k/b",
            "domain": "kafka_canon",
            "era_year": 1924,
            "context_header": "[Source: The Trial | Section: Ch 1 | Era: 1924 | Domain: kafka_canon]",
            "content": "Joseph K. awoke.",
            "score": 1 / 61 + 1 / 62,
        },
        {
            "chunk_key": "k/a",
            "domain": "classical_antiquity",
            "era_year": 1911,
            "context_header": "[Source: Republic | Section: Book I | Era: 1911 | Domain: classical_antiquity]",
            "content": "Justice examined.",
            "score": 1 / 61 + 1 / 62,
        },
        {
            "chunk_key": "k/c",
            "domain": "era_encyclopedia",
            "era_year": 1911,
            "context_header": "Prague entry",
            "content": "Bohemia capital.",
            "score": 1 / 63,
        },
    ]
    fake_rpc_client = FakeRPCClient(rows)
    monkeypatch.setattr(vector_store, "_get_client", lambda: fake_rpc_client)

    results = await vector_store.query("alucard", [0.1] * 512, query_text="  court  ")
    assert fake_rpc_client._last_rpc_name == "hybrid_search_kafka"
    params = fake_rpc_client._last_rpc_params
    assert params["query_text"] == "court"
    assert isinstance(params["query_embedding"], str)
    assert len(json.loads(params["query_embedding"])) == 512
    assert params["match_count"] == 40
    assert [r.metadata["chunk_key"] for r in results] == ["k/a", "k/b", "k/c"]
    assert [r.metadata["rrf_rank"] for r in results] == [1, 2, 3]
    assert results[0].metadata["source_file"] == "Republic"
    assert results[1].metadata["source_file"] == "The Trial"
    assert results[2].metadata["source_file"] == "Prague entry"
    assert results[0].metadata["domain"] == "classical_antiquity"
    assert results[0].metadata["era_year"] == 1911
    assert results[0].metadata["retrieval_mode"] == "hybrid_rrf"
    assert results[0].similarity == pytest.approx(1 / 61 + 1 / 62, abs=1e-12)


@pytest.mark.asyncio
async def test_kafka_hybrid_limits_and_edge_cases(monkeypatch):
    many_rows = [
        {
            "chunk_key": f"k/{i:03d}",
            "domain": "kafka_canon",
            "era_year": 1924,
            "context_header": "[Source: Castle | Section: Ch 1]",
            "content": f"passage {i}",
            "score": 1.0 / (60 + i + 1),
        }
        for i in range(60)
    ]
    fake_rpc_client = FakeRPCClient(many_rows)
    monkeypatch.setattr(vector_store, "_get_client", lambda: fake_rpc_client)

    default_results = await vector_store.query("alucard", [0.1] * 512, query_text="castle")
    assert len(default_results) == 40
    assert fake_rpc_client._last_rpc_params["match_count"] == 40

    await vector_store.query("alucard", [0.1] * 512, query_text="castle", top_k=120)
    assert fake_rpc_client._last_rpc_params["match_count"] == 80

    assert await vector_store.query("alucard", [0.1] * 512, top_k=0) == []
    assert await vector_store.query("alucard", None, query_text="   ") == []

    with pytest.raises(ValueError, match="512"):
        await vector_store.query("alucard", [0.1] * 768, query_text="court")

    failing_client = FakeRPCClient([], should_raise=True)
    monkeypatch.setattr(vector_store, "_get_client", lambda: failing_client)
    assert await vector_store.query("alucard", [0.1] * 512, query_text="court") == []

    empty_client = FakeRPCClient([])
    monkeypatch.setattr(vector_store, "_get_client", lambda: empty_client)
    assert await vector_store.query("alucard", [0.1] * 512, query_text="court") == []


@pytest.mark.asyncio
async def test_kafka_collection_count_uses_knowledge_chunks(monkeypatch):
    recorded: dict = {}

    class RecordingCountClient:
        def table(self, name):
            recorded["table"] = name
            return self

        def select(self, *args, **kwargs):
            recorded["select_args"] = args
            recorded["select_kwargs"] = kwargs
            return self

        def eq(self, key, val):
            recorded["eq"] = (key, val)
            return self

        def execute(self):
            return FakeResponse(data=[], count=17)

    monkeypatch.setattr(vector_store, "_get_client", lambda: RecordingCountClient())
    assert await vector_store.get_collection_count("alucard") == 17
    assert recorded["table"] == "knowledge_chunks"
    assert recorded["select_args"] == ("chunk_key",)
    assert recorded["select_kwargs"] == {"count": "exact", "head": True}
    assert "eq" not in recorded


@pytest.mark.asyncio
async def test_kafka_hybrid_smoke_against_isolated_postgres(monkeypatch):
    import json
    from pathlib import Path
    from tests.postgres import run_sql

    migration = (
        Path(__file__).parents[1] / "supabase/migrations/001_hybrid_rag_halfvec.sql"
    ).read_text(encoding="utf-8")

    def sql_literal(value: str | None) -> str:
        return "NULL" if value is None else "'" + value.replace("'", "''") + "'"

    class PsqlClient:
        def rpc(self, name, params):
            assert name == "hybrid_search_kafka"
            vec = params["query_embedding"]
            vec_sql = "NULL" if vec is None else f"{sql_literal(vec)}::extensions.halfvec(512)"
            sql = f"""
            CREATE ROLE anon;
            CREATE ROLE authenticated;
            {migration}
            INSERT INTO knowledge_chunks (chunk_key, domain, era_year, context_header, content, embedding)
            VALUES
              ('b', 'kafka_canon', 1924, '[Source: Trial | Section: Ch 1]', 'court', array_fill(1::real, ARRAY[512])),
              ('a', 'classical_antiquity', 1911, '[Source: Republic | Section: Book I]', 'trial court',
               array_fill(1::real, ARRAY[256]) || array_fill(0::real, ARRAY[256]));
            SET ROLE anon;
            SELECT coalesce(json_agg(t), '[]'::json) FROM (
                SELECT chunk_key, domain, era_year, context_header, content, score
                FROM public.hybrid_search_kafka(
                    {sql_literal(params["query_text"])}, {vec_sql}, {int(params["match_count"])}
                )
            ) t;
            """
            raw = run_sql(sql).strip()
            return type("Exec", (), {"execute": lambda self: FakeResponse(data=json.loads(raw))})()

        def table(self, name):
            assert name == "knowledge_chunks"
            return self

        def select(self, *args, **kwargs):
            return self

        def execute(self):
            sql = f"""
            CREATE ROLE anon;
            CREATE ROLE authenticated;
            {migration}
            INSERT INTO knowledge_chunks (chunk_key, domain, era_year, context_header, content, embedding)
            VALUES
              ('b', 'kafka_canon', 1924, '[Source: Trial | Section: Ch 1]', 'court', array_fill(1::real, ARRAY[512])),
              ('a', 'classical_antiquity', 1911, '[Source: Republic | Section: Book I]', 'trial court',
               array_fill(1::real, ARRAY[256]) || array_fill(0::real, ARRAY[256]));
            SET ROLE anon;
            SELECT count(*) FROM public.knowledge_chunks;
            """
            count = int(run_sql(sql).strip().splitlines()[-1])
            return FakeResponse(data=[], count=count)

    monkeypatch.setattr(vector_store, "_get_client", lambda: PsqlClient())
    results = await vector_store.query("alucard", [1.0] * 512, query_text="court")
    assert [r.metadata["chunk_key"] for r in results] == ["a", "b"]
    assert [r.metadata["rrf_rank"] for r in results] == [1, 2]
    assert await vector_store.get_collection_count("alucard") == 2
