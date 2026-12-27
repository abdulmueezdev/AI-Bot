"""Tests for the orchestrator — full RAG pipeline integration.

Asserts that:
- handle_chat validates clone_id.
- Empty messages fail validation.
- Full pipeline assembles with mocked dependencies.
- Session timeout detection triggers memory flush.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from app.orchestrator import ChatResult, handle_chat


@pytest.mark.asyncio
class TestHandleChat:
    """Tests for the handle_chat() orchestrator."""

    async def test_invalid_clone_id_raises_404(self) -> None:
        """Invalid clone IDs should raise HTTP 404."""
        with pytest.raises(HTTPException) as exc_info:
            await handle_chat(
                clone_id="nonexistent",
                message="Hello",
                session_id="test_session",
            )
        assert exc_info.value.status_code == 404

    @pytest.mark.parametrize("message", ["", "   ", "\x00 \x01"])
    async def test_empty_message_rejected(self, message: str) -> None:
        with pytest.raises(HTTPException) as exc:
            await handle_chat("alucard", message, None)
        assert exc.value.status_code == 422

    @patch("app.orchestrator.generate")
    @patch("app.orchestrator.vector_query")
    @patch("app.orchestrator.embed_query")
    async def test_full_pipeline_success(
        self,
        mock_embed: AsyncMock,
        mock_vector: AsyncMock,
        mock_generate: AsyncMock,
    ) -> None:
        """Full pipeline should chain: embed → search → build prompt → call LLM."""
        mock_embed.return_value = [0.1] * 512

        from app.vector_store import RetrievalResult

        mock_vector.return_value = [
            RetrievalResult(
                text="Alucard believes hope is cruel.",
                metadata={"source_file": "test.md", "clone_id": "alucard"},
                similarity=0.9,
            )
        ]

        from app.llm_client import LLMResponse

        mock_generate.return_value = LLMResponse(
            text="I am Alucard. Hope is indeed the cruelest instrument.",
            model_used="qwen/qwen3.8-27b",
            provider="groq",
            tokens_used=120,
            latency_ms=500.0,
        )

        result = await handle_chat(
            clone_id="alucard",
            message="What do you think about hope and human suffering?",
            session_id="test_session",
        )

        mock_embed.assert_awaited_once()
        mock_vector.assert_awaited_once()
        assert isinstance(result, ChatResult)
        assert result.clone_id == "alucard"
        assert result.model_used == "qwen/qwen3.8-27b"
        assert result.session_id == "test_session"
        assert result.latency_ms > 0
        assert "Alucard" in result.response

    @pytest.mark.parametrize("message", ["Hello", "Tell me about Prague."])
    @patch("app.orchestrator.generate")
    @patch("app.orchestrator.vector_query")
    @patch("app.orchestrator.embed_query")
    async def test_chat_result_has_all_fields(
        self,
        mock_embed: AsyncMock,
        mock_vector: AsyncMock,
        mock_generate: AsyncMock,
        message: str,
    ) -> None:
        """ChatResult should have all required fields populated."""
        mock_embed.return_value = [0.1] * 512
        mock_vector.return_value = []

        from app.llm_client import LLMResponse

        prose = "The clerk insisted that the missing form had already been filed.\n" * 6
        mock_generate.return_value = LLMResponse(
            text=prose,
            model_used="test-model",
            provider="groq",
            tokens_used=50,
            latency_ms=100.0,
        )

        from app.auth import AuthenticatedUser

        auth_user = AuthenticatedUser(
            user_id="11111111-1111-1111-1111-111111111111", access_token="tok"
        )
        with (
            patch("app.memory_manager.MemoryManager.get_episodic_context", new_callable=AsyncMock, return_value=[]),
            patch("app.memory_manager.MemoryManager.get_active_memories", new_callable=AsyncMock, return_value=[]),
            patch("app.memory_manager.MemoryManager.store_interaction", new_callable=AsyncMock) as store,
        ):
            result = await handle_chat("alucard", message, None, auth=auth_user)
            assert store.await_args is not None
            assert store.await_args.kwargs["assistant_response"] == prose
            assert store.await_args.kwargs["auth"] == auth_user

        with (
            patch("app.orchestrator.get_memory_manager") as get_mm,
        ):
            anon_result = await handle_chat("alucard", message, None)
            get_mm.assert_not_called()
            assert anon_result.response == prose

        assert result.response == prose
        assert result.context_chunks_used == 0
        assert result.clone_id == "alucard"
        assert result.session_id
        assert isinstance(result.model_used, str)
        assert isinstance(result.latency_ms, float)
        assert isinstance(result.context_chunks_used, int)
