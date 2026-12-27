"""Offline Batch 1 retrieval through the shared JSON and streaming prompt path."""

from unittest.mock import MagicMock, patch

import pytest

from app.auth import AuthenticatedUser
from app.config import Settings
from app.orchestrator import _prepare
from app.prompt_builder import TEMPORAL_BOUNDARY_CUE
from app.reranker import should_skip_retrieval
from app.temporal_guard import check_temporal_boundary

APOLOGY = "Apology of Socrates, Dialogues 3rd ed."
POETICS = "Poetics, 4th ed."
FABLE = "The Age of Fable, Apollo and Daphne"
VERWANDLUNG = "Die Verwandlung, German original"


@pytest.fixture
def batch_one(mock_supabase_client: MagicMock) -> MagicMock:
    """Give even the unrelated first hit a strong RRF score."""
    passages = {
        APOLOGY: "I do not know what you know. The voice kept me from politics.",
        POETICS: "Unity of plot concerns one action, not the life of one hero.",
        FABLE: "The chase was like that of a hound and a hare.",
        VERWANDLUNG: "Gregor Samsa erwachte aus unruhigen Träumen.",
    }
    mock_supabase_client.rpc.return_value.execute.return_value.data = [
        {
            "chunk_key": str(index),
            "context_header": f"[Source: {title} | Section: Full text]",
            "content": text,
            "score": 0.032 - index * 0.001,
        }
        for index, (title, text) in enumerate(passages.items())
    ]
    return mock_supabase_client


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query,source,search",
    [
        ("hi", None, False),
        ("why so long sentences", None, False),
        ("do you know napoleon", None, False),
        ("Describe Napoleon's Russian campaign", None, True),
        (
            "Does Socrates limit philosophical conversation to people who can pay him?",
            APOLOGY,
            True,
        ),
        (
            "Why does Aristotle distinguish unity of plot from telling the life of one hero?",
            POETICS,
            True,
        ),
        ("Aristotle?", POETICS, True),
        (
            "Which two animals illustrate the chase between Apollo and Daphne?",
            FABLE,
            True,
        ),
        ("Die Verwandlung", VERWANDLUNG, True),
        ("Gregor?", VERWANDLUNG, True),
    ],
)
async def test_batch_one_prompt(
    query: str,
    source: str | None,
    search: bool,
    batch_one: MagicMock,
    mock_settings: Settings,
) -> None:
    mock_settings.cloudflare_api_token = ""
    with (
        patch("app.orchestrator.embed_query", return_value=[0.1] * 512) as embed,
        patch("app.vector_store._get_client", return_value=batch_one),
        patch("app.reranker.get_settings", return_value=mock_settings),
    ):
        prompt = (await _prepare("alucard", query, "session")).prompt

    assert prompt.citations == ((source,) if source else ())
    assert prompt.context_chunks_used == int(source is not None)
    assert prompt.user_prompt.count("[Source:") == prompt.context_chunks_used
    if source is None:
        assert "knowledge base" not in prompt.user_prompt
    if search:
        embed.assert_awaited_once()
        batch_one.rpc.assert_called_once()
    else:
        embed.assert_not_awaited()
        batch_one.rpc.assert_not_called()


@pytest.mark.parametrize(
    "query",
    [
        "Hello!",
        "HEY",
        "How are you?",
        "Thanks so much",
        "ok",
        "bye",
        "red moon",
        "Keep your answers short",
        "Why do you write such long sentences?",
    ],
)
def test_short_turns_skip_retrieval(query: str) -> None:
    assert should_skip_retrieval(query)


@pytest.mark.parametrize(
    "query",
    [
        "Kafka",
        "Gregor",
        "Socrates",
        "Plato's Apology",
        "Aristotle",
        "Apollo",
        "Daphne",
        "Prague",
        "Milena",
        "Felice",
        "Brod",
        "Die Verwandlung",
        "red winter moon",
    ],
)
def test_corpus_names_and_three_keywords_keep_retrieval(query: str) -> None:
    assert not should_skip_retrieval(query)


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["hi", "Bitcoin?"])
async def test_bypass_keeps_private_recall_and_guard(
    query: str, memory: MagicMock
) -> None:
    auth = AuthenticatedUser(
        user_id="11111111-1111-1111-1111-111111111111", access_token="tok"
    )
    with (
        patch("app.orchestrator.vector_query") as search,
        patch("app.orchestrator.rerank_passages") as rerank,
        patch(
            "app.orchestrator.check_temporal_boundary", wraps=check_temporal_boundary
        ) as guard,
    ):
        chat = await _prepare("alucard", query, "session", auth=auth)

    guard.assert_called_once_with(query)
    assert (TEMPORAL_BOUNDARY_CUE in chat.prompt.system_prompt) == (query == "Bitcoin?")
    memory.load_private_context.assert_awaited_once_with(
        "alucard", query, auth=auth, query_embedding=[0.1] * 512
    )
    assert chat.memory_hits_count == 1
    assert "episode" in chat.prompt.user_prompt
    assert chat.prompt.citations == ()
    search.assert_not_awaited()
    rerank.assert_not_awaited()
