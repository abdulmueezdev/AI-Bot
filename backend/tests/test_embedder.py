"""Tests for the embedder module."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from app import embedder
from app.config import get_settings
from app.embedder import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    embed_query,
    embed_texts,
)


@pytest.fixture(autouse=True)
def _clear_embedding_cache() -> Generator[None, None, None]:
    embedder._embedding_cache.clear()
    yield
    embedder._embedding_cache.clear()


def _make_client(vectors: list[Any] | None) -> MagicMock:
    mock_instance = MagicMock()
    mock_response = MagicMock()
    if vectors is None:
        mock_response.embeddings = None
    else:
        mock_embeddings = []
        for values in vectors:
            emb = MagicMock()
            emb.values = values
            mock_embeddings.append(emb)
        mock_response.embeddings = mock_embeddings
    mock_instance.models.embed_content.return_value = mock_response
    return mock_instance


def test_settings_embedding_defaults() -> None:
    settings = get_settings()
    assert settings.embedding_model == "gemini-embedding-001"
    assert settings.embedding_dimensions == 512
    assert EMBEDDING_MODEL == "gemini-embedding-001"
    assert EMBEDDING_DIMENSIONS == 512


@pytest.mark.asyncio
class TestEmbedder:
    """Tests for query and document embedding behavior."""

    @patch("app.embedder._get_client")
    async def test_embed_query_uses_query_mode_and_caches(
        self, mock_get_client: MagicMock
    ) -> None:
        mock_instance = _make_client([[0.1] * 512])
        mock_get_client.return_value = mock_instance

        result = await embed_query("What is hope?", clone_id="alucard")
        assert len(result) == 512
        assert all(isinstance(v, float) for v in result)

        call_kwargs = mock_instance.models.embed_content.call_args.kwargs
        assert call_kwargs["model"] == "gemini-embedding-001"
        assert call_kwargs["config"].task_type == "RETRIEVAL_QUERY"
        assert call_kwargs["config"].output_dimensionality == 512

        result[0] = 9.9
        cached = await embed_query("What is hope?", clone_id="alucard")
        assert cached[0] == 0.1
        assert mock_instance.models.embed_content.call_count == 1

    @patch("app.embedder._get_client")
    async def test_embed_texts_uses_document_mode(
        self, mock_get_client: MagicMock
    ) -> None:
        mock_instance = _make_client([[0.2] * 512, [0.3] * 512])
        mock_get_client.return_value = mock_instance

        results: list[list[float]] = []
        async for batch_embeddings, tokens in embed_texts(
            ["Text 1", "Text 2"], clone_id="alucard"
        ):
            assert tokens > 0
            results.extend(batch_embeddings)

        assert len(results) == 2
        assert len(results[0]) == 512
        assert len(results[1]) == 512
        call_kwargs = mock_instance.models.embed_content.call_args.kwargs
        assert call_kwargs["model"] == "gemini-embedding-001"
        assert call_kwargs["config"].task_type == "RETRIEVAL_DOCUMENT"
        assert call_kwargs["config"].output_dimensionality == 512

    @patch("app.embedder._get_client")
    async def test_empty_and_invalid_inputs_skip_sdk(
        self, mock_get_client: MagicMock
    ) -> None:
        collected: list[list[float]] = []
        async for batch, _ in embed_texts([], clone_id="alucard"):
            collected.extend(batch)
        assert collected == []

        with pytest.raises(ValueError):
            await embed_query("", clone_id="alucard")
        with pytest.raises(ValueError):
            await embed_query("   ", clone_id="alucard")
        with pytest.raises(ValueError):
            async for _ in embed_texts(["   "], clone_id="alucard"):
                pass
        with pytest.raises(ValueError):
            async for _ in embed_texts(
                ["valid"], clone_id="alucard", task_type="INVALID_MODE"
            ):
                pass

        mock_get_client.assert_not_called()

    @pytest.mark.parametrize(
        "vectors",
        [
            None,
            [],
            [[0.1] * 512, [0.2] * 512],
            [[0.1] * 768],
            [[0.1] * 511],
            [None],
            [[float("nan")] * 512],
            [[float("inf")] * 512],
            [[True] * 512],
        ],
    )
    @patch("app.embedder._get_client")
    async def test_malformed_sdk_response_raises(
        self, mock_get_client: MagicMock, vectors: list[Any] | None
    ) -> None:
        mock_get_client.return_value = _make_client(vectors)
        with pytest.raises(RuntimeError, match="Malformed embedding response"):
            await embed_query("Valid query", clone_id="alucard")
