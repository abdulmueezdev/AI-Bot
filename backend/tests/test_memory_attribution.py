"""User facts must be grounded in the user's disclosure, never Kafka's reaction."""

import json
from unittest.mock import AsyncMock, patch

import pytest

from app.auth import AuthenticatedUser
from app.llm_client import LLMResponse
from app.memory_extractor import MemoryExtractor
from app.memory_plan import build_extraction_prompt, parse_extraction_plan
from tests.test_memory_extraction import FACT_1, MSG_1, NOW, USER_A, _recording_db

QUESTION = "What do you think of Socrates' position in Plato's Apology?"
REACTION = "I find Socrates' position in Plato's Apology both amusing and deeply unsettling."
FALSE_MEMORY = (
    "The user finds Socrates' position in Plato's Apology both amusing and deeply unsettling"
)


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["ADD", "UPDATE", "INVALIDATE"])
@pytest.mark.parametrize("content", [FALSE_MEMORY, REACTION, QUESTION, "Socrates' position"])
async def test_apology_question_cannot_save_kafkas_opinion(
    operation: str, content: str,
) -> None:
    """Reject the reported false memory even if the model proposes a write."""
    db, calls = _recording_db([
        {"id": FACT_1, "user_id": USER_A, "content": "I like tea.", "valid_to": None},
    ])
    response = LLMResponse(
        text=json.dumps({"operations": [
            {"op": operation, "content": content, "target_id": FACT_1},
        ]}),
        model_used="fixture", provider="groq", tokens_used=1, latency_ms=1.0,
    )
    with (
        patch("app.memory_extractor.create_user_supabase_client", return_value=db),
        patch("app.memory_extractor.generate", new_callable=AsyncMock, return_value=response),
        patch("app.memory_extractor._embed_document_text", new_callable=AsyncMock) as embed,
    ):
        task = MemoryExtractor().schedule(
            auth=AuthenticatedUser(user_id=USER_A, access_token="fixture"),
            clone_id="alucard", session_id="fixture", message_id=MSG_1,
            user_message=QUESTION, assistant_response=REACTION, clock=lambda: NOW,
        )
        assert task is not None
        await task
        embed.assert_not_awaited()
    assert calls == {"insert": [], "update": [], "upsert": []}


@pytest.mark.parametrize("operation", ["ADD", "UPDATE", "INVALIDATE"])
@pytest.mark.parametrize("content", [None, "", " ", FALSE_MEMORY, REACTION, QUESTION, "Socrates' position"])
def test_ungrounded_fact_becomes_noop(operation: str, content: str | None) -> None:
    """An unsupported update cannot expire an existing fact."""
    plan = parse_extraction_plan(
        json.dumps({"operations": [{"op": operation, "content": content}]}),
        user_message=QUESTION,
    )
    assert [op.op for op in plan.operations] == ["NOOP"]


def test_quoted_kafka_reaction_is_not_a_user_disclosure() -> None:
    """Do not save Kafka's quoted words when the user repeats them."""
    plan = parse_extraction_plan(
        json.dumps({"operations": [{"op": "ADD", "content": REACTION}]}),
        user_message=f'Kafka replied, "{REACTION}"',
    )
    assert [op.op for op in plan.operations] == ["NOOP"]


@pytest.mark.parametrize("operation", ["ADD", "UPDATE"])
def test_explicit_disclosure_survives_alongside_a_question(operation: str) -> None:
    """Keep the user's actual belief without importing the assistant's response."""
    disclosure = "I find Socrates' position unsettling."
    plan = parse_extraction_plan(
        '```json\n' + json.dumps({"operations": [
            {"op": operation, "content": disclosure},
            {"op": "ADD", "content": FALSE_MEMORY},
        ]}) + '\n```',
        user_message=disclosure + " " + QUESTION,
    )
    assert [(op.op, op.content) for op in plan.operations] == [(operation, disclosure)]


def test_prompt_requires_self_disclosure_and_separates_speakers() -> None:
    """Make provenance and the question-only NOOP rule explicit to the provider."""
    prompt = build_extraction_prompt([], QUESTION)
    assert json.loads(prompt.user_prompt)["user_message"] == QUESTION
    assert "assistant_response" not in json.loads(prompt.user_prompt)
    for rule in (
        "only explicit personal facts", "verbatim", "Without a disclosure",
        "Never attribute assistant or", "quoted speech",
    ):
        assert rule in prompt.system_prompt
