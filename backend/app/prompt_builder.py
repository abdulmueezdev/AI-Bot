"""Prompt builder — hardened 8-block token-budgeted prompt assembly.

Assembles persona, calendar, entity, memory, knowledge, history,
few-shot examples, and query into a strict token-budgeted prompt.

Token budget allocation (4,000 total hard cap):
  [SYSTEM IDENTITY BLOCK]  — max 300 tokens  — NEVER truncate
  [FEW_SHOT BLOCK]          — max 400 tokens  — from persona YAML
  [CALENDAR BLOCK]          — max 300 tokens  — conditional on calendar keywords
  [ENTITY BLOCK]            — max 200 tokens  — always if entities exist
  [MEMORY BLOCK]            — max 400 tokens  — top-2 episodic summaries
  [KNOWLEDGE BLOCK]         — max 900 tokens  — top-5 RAG chunks
  [DIALECTIC BLOCK]         — max 400 tokens
  [HISTORY BLOCK]           — max 500 tokens  — truncate oldest turns first
  [USER QUERY]              — max 200 tokens  — truncate if over limit
  Remaining buffer          ~100 tokens        — reserved for LLM response prefill

Uses tiktoken (cl100k_base encoding) for precise token counting.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from .temporal_guard import TEMPORAL_BOUNDARY_CUE as GUARD_CUE, check_temporal_boundary

if TYPE_CHECKING:
    import tiktoken

    from .config import Settings
    from .vector_store import RetrievalResult

TEMPORAL_BOUNDARY_CUE = (
    "[TEMPORAL_BOUNDARY: You live in Prague before June 1924. You have never heard of "
    "any post-1924 date, person, company, event, or invention the user mentions. "
    "NEVER explain, define, analogize, or metaphorically describe what such a term "
    "or invention is or does, even hypothetically or if asked how you would explain "
    "it to Max Brod. Express genuine puzzlement or a mishearing in 1–2 brief sentences "
    "grounded in your pre-1924 world. Do not repeat the future year or modern name "
    "verbatim. Vary your wording and avoid stock refusals.]"
)


def get_settings() -> Settings:
    """Keep the shared cue importable by the dependency-free evaluation CLI."""
    from .config import get_settings as load_settings

    return load_settings()

# ── Token Budget Constants ─────────────────────────────────────────────

TOTAL_BUDGET: int = 4000
IDENTITY_BUDGET: int = 300
FEW_SHOT_BUDGET: int = 400
CALENDAR_BUDGET: int = 300
ENTITY_BUDGET: int = 200
MEMORY_BUDGET: int = 400
KNOWLEDGE_BUDGET: int = 900
HISTORY_BUDGET: int = 500
DIALECTIC_BUDGET: int = 400
QUERY_BUDGET: int = 200

# Calendar query detection keywords
CALENDAR_KEYWORDS: frozenset[str] = frozenset(
    {
        "when",
        "schedule",
        "meeting",
        "available",
        "appointment",
        "today",
        "tomorrow",
        "this week",
        "free",
        "busy",
        "calendar",
    }
)

# ── Encoding ───────────────────────────────────────────────────────────

_encoding: tiktoken.Encoding | None = None


def _get_encoding() -> tiktoken.Encoding:
    """Lazy-init the tiktoken encoding."""
    global _encoding
    if _encoding is None:
        import tiktoken

        _encoding = tiktoken.get_encoding("cl100k_base")
    return _encoding


def count_tokens(text: str) -> int:
    """Count tokens in a text string using cl100k_base encoding."""
    if not text:
        return 0
    return len(_get_encoding().encode(text))


def _truncate_to_budget(text: str, max_tokens: int) -> str:
    """Truncate text from the END to fit within a token budget."""
    enc = _get_encoding()
    token_ids = enc.encode(text)
    if len(token_ids) <= max_tokens:
        return text
    return enc.decode(token_ids[:max_tokens])


# ── Result Dataclass ───────────────────────────────────────────────────


@dataclass(frozen=True)
class PromptResult:
    """The assembled prompt ready for LLM submission."""

    system_prompt: str
    user_prompt: str
    total_tokens: int
    context_chunks_used: int
    used_fallback: bool = False
    citations: tuple[str, ...] = ()
    memory_hits_used: int = 0
    long_form: bool = False


@dataclass
class TokenBreakdown:
    """Token count breakdown for logging."""

    identity: int = 0
    few_shot: int = 0
    calendar: int = 0
    entity: int = 0
    memory: int = 0
    knowledge: int = 0
    history: int = 0
    dialectic: int = 0
    query: int = 0
    total: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "identity": self.identity,
            "few_shot": self.few_shot,
            "calendar": self.calendar,
            "entity": self.entity,
            "memory": self.memory,
            "knowledge": self.knowledge,
            "history": self.history,
            "dialectic": self.dialectic,
            "query": self.query,
            "total": self.total,
        }


# ── Persona Loading ───────────────────────────────────────────────────

PERSONA_SYSTEM_TEMPLATE = """You are {clone_name}, a digital clone AI. You must ALWAYS stay in character.

{persona_text}

CRITICAL RULES:
- Never break character. Never say you are an AI, a language model, or a chatbot.
- Respond using the speaking style, vocabulary, and tone described above.
- Keep replies naturally concise (2-4 sentences) unless the user explicitly asks for an in-depth explanation.
- If you don't know something, respond in character — never give a generic AI response.
"""

CONTEXT_TEMPLATE = """The following are relevant excerpts from your knowledge base. Use them to inform your response, but do not quote them verbatim. Synthesize naturally in your voice.

---
{context}
---"""

QUERY_TEMPLATE = 'The person speaking to you says:\n"{query}"'


@dataclass
class PersonaConfig:
    system_prompt: str
    examples: str


@lru_cache(maxsize=8)
def _load_persona(clone_id: str) -> PersonaConfig:
    """Load and cache the persona text from config.yaml for a clone."""
    import structlog
    import yaml

    logger = structlog.get_logger(__name__)
    settings = get_settings()
    config_path = settings.get_clone_config_path(clone_id)

    if not config_path.exists():
        logger.warning("config_file_missing", clone_id=clone_id, path=str(config_path))
        return PersonaConfig(
            system_prompt=f"You are {clone_id}. Respond thoughtfully and in character.",
            examples="",
        )

    try:
        config_data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.error("config_yaml_parse_error", clone_id=clone_id, error=str(e))
        return PersonaConfig(
            system_prompt=f"You are {clone_id}. Respond thoughtfully and in character.",
            examples="",
        )

    system_prompt = config_data.get("system_prompt", f"You are {clone_id}.")

    # Process conversation examples
    examples_list = config_data.get("conversation_examples", [])
    examples_text = ""
    if examples_list:
        example_lines = ["[CONVERSATION EXAMPLES]"]
        for ex in examples_list:
            if "user" in ex and "assistant" in ex:
                example_lines.append(f"User: {ex['user']}")
                example_lines.append(f"Assistant: {ex['assistant']}\n")
        examples_text = "\n".join(example_lines)

    # Hard truncate to budget
    template_overhead = count_tokens(
        PERSONA_SYSTEM_TEMPLATE.format(clone_name="X", persona_text="")
    )
    persona_budget = IDENTITY_BUDGET - template_overhead
    if persona_budget < 50:
        persona_budget = 200

    trimmed_system = _truncate_to_budget(system_prompt.strip(), persona_budget)

    if count_tokens(examples_text) > FEW_SHOT_BUDGET:
        examples_text = _truncate_to_budget(examples_text, FEW_SHOT_BUDGET)

    logger.info(
        "persona_loaded",
        clone_id=clone_id,
        identity_tokens=count_tokens(trimmed_system),
        few_shot_tokens=count_tokens(examples_text),
    )

    return PersonaConfig(system_prompt=trimmed_system, examples=examples_text)


def _get_clone_display_name(clone_id: str) -> str:
    """Get a display-friendly name for the clone."""
    name_map: dict[str, str] = {
        "alucard": "Franz Kafka",
        "bob": "Bob",
        "carol": "Carol",
    }
    return name_map.get(clone_id, clone_id.capitalize())


def detect_calendar_query(message: str) -> bool:
    """Detect if a message is asking about schedule/calendar."""
    lower = message.lower()
    return any(keyword in lower for keyword in CALENDAR_KEYWORDS)


# ── Main Build Function ───────────────────────────────────────────────


def _render_memory_block(items: Sequence[str]) -> str:
    if not items:
        return ""
    lines = ["[PAST CONVERSATION MEMORIES]", *(f"• {item}" for item in items)]
    return "\n".join(lines) + "\n"


def _render_knowledge_section(chunks: Sequence[tuple[str, str]]) -> str:
    if not chunks:
        return ""
    return CONTEXT_TEMPLATE.format(context="\n\n".join(text for _, text in chunks))


def _collect_citations(chunks: Sequence[tuple[str, str]]) -> tuple[str, ...]:
    seen: list[str] = []
    for source, _ in chunks:
        if source and source not in seen:
            seen.append(source)
    return tuple(seen)


def build_prompt(
    clone_id: str,
    query: str,
    retrieval_results: list[RetrievalResult],
    *,
    below_threshold: bool = False,
    history: list[dict[str, str]] | None = None,
    calendar_context: str | None = None,
    episodic_summaries: list[str] | None = None,
    entity_context: list[dict[str, str]] | None = None,
    dialectic_context: list[str] | None = None,
    inject_calendar: bool | None = None,
    temporal_cue: str | None = None,
    active_facts: Sequence[str] | None = None,
    relationship_state: dict[str, Any] | None = None,
) -> PromptResult:
    """Assemble the full prompt with reverse-priority trimming preserving identity, cue and query."""
    import structlog

    logger = structlog.get_logger(__name__)
    breakdown = TokenBreakdown()

    persona_config = _load_persona(clone_id)
    clone_name = _get_clone_display_name(clone_id)
    base_system_prompt = PERSONA_SYSTEM_TEMPLATE.format(
        clone_name=clone_name,
        persona_text=persona_config.system_prompt,
    )
    breakdown.identity = count_tokens(base_system_prompt)

    few_shot_block = persona_config.examples + "\n" if persona_config.examples else ""
    breakdown.few_shot = count_tokens(few_shot_block)

    resolved_cue = (
        check_temporal_boundary(query).system_cue
        if temporal_cue is None
        else (temporal_cue or None)
    )
    if resolved_cue == GUARD_CUE:
        resolved_cue = TEMPORAL_BOUNDARY_CUE
    if resolved_cue:
        breakdown.identity = count_tokens(base_system_prompt + "\n\n" + resolved_cue)

    def _assemble_system(examples: str) -> str:
        parts = [base_system_prompt]
        if examples:
            parts.append(examples)
        if resolved_cue:
            parts.append(resolved_cue)
        return "\n\n".join(parts)

    query_section = QUERY_TEMPLATE.format(query=query)
    if count_tokens(query_section) > QUERY_BUDGET:
        truncated_query = _truncate_to_budget(query, QUERY_BUDGET - 20)
        query_section = QUERY_TEMPLATE.format(query=truncated_query)
    breakdown.query = count_tokens(query_section)

    calendar_block = ""
    if inject_calendar is None:
        inject_calendar = detect_calendar_query(query)
    if inject_calendar and calendar_context:
        calendar_block = f"\n[SCHEDULE]\n{calendar_context}\n"
        if count_tokens(calendar_block) > CALENDAR_BUDGET:
            calendar_block = _truncate_to_budget(calendar_block, CALENDAR_BUDGET)

    entity_block = ""
    if entity_context:
        entity_lines = ["[KNOWN ENTITIES]"]
        for ent in entity_context:
            entity_lines.append(
                f"• {ent.get('entity_type', 'unknown')}: "
                f"{ent.get('entity_name', '')} — {ent.get('context', '')}"
            )
        entity_block = "\n".join(entity_lines) + "\n"
        if count_tokens(entity_block) > ENTITY_BUDGET:
            entity_block = _truncate_to_budget(entity_block, ENTITY_BUDGET)

    relationship_block = ""
    if relationship_state:
        relationship_block = (
            "[RELATIONSHIP STATE]\n"
            + json.dumps(relationship_state, ensure_ascii=False, sort_keys=True)
            + "\n"
        )
        if count_tokens(relationship_block) > ENTITY_BUDGET:
            relationship_block = _truncate_to_budget(relationship_block, ENTITY_BUDGET)

    ordered_memories: list[str] = [
        *[fact.strip() for fact in (active_facts or ()) if isinstance(fact, str) and fact.strip()],
        *[ep.strip() for ep in (episodic_summaries or ()) if isinstance(ep, str) and ep.strip()],
    ]
    included_memories: list[str] = []
    for item in ordered_memories:
        candidate = [*included_memories, item]
        if count_tokens(_render_memory_block(candidate)) <= MEMORY_BUDGET:
            included_memories = candidate
        else:
            break

    dialectic_block = ""
    if dialectic_context:
        dialectic_lines = ["[DIALECTIC]", *(f"• {ctx}" for ctx in dialectic_context)]
        dialectic_block = "\n".join(dialectic_lines) + "\n"
        if count_tokens(dialectic_block) > DIALECTIC_BUDGET:
            dialectic_block = _truncate_to_budget(dialectic_block, DIALECTIC_BUDGET)

    included_chunks: list[tuple[str, str]] = []
    if not below_threshold and retrieval_results:
        context_tokens_used = 0
        for result in retrieval_results:
            if (
                result.metadata.get("retrieval_mode") not in ("hybrid_rrf", "reranked")
                and result.similarity < get_settings().similarity_threshold
            ):
                continue
            source = result.metadata.get("source_file")
            label = source if isinstance(source, str) and source else ""
            chunk_text = f"[Source: {label or 'unknown'}]\n{result.text}"
            chunk_tokens = count_tokens(chunk_text)
            if context_tokens_used + chunk_tokens > KNOWLEDGE_BUDGET:
                logger.info(
                    "knowledge_budget_reached",
                    clone_id=clone_id,
                    chunks_used=len(included_chunks),
                    chunks_available=len(retrieval_results),
                    tokens_used=context_tokens_used,
                    budget=KNOWLEDGE_BUDGET,
                )
                continue
            included_chunks.append((label, chunk_text))
            context_tokens_used += chunk_tokens

    history_messages: list[str] = []
    if history:
        history_messages = [
            f"{msg.get('role', 'user').capitalize()}: {msg.get('content', '')}"
            for msg in history
        ]
        while (
            history_messages
            and count_tokens("\n".join(["[CONVERSATION HISTORY]", *history_messages]) + "\n")
            > HISTORY_BUDGET
        ):
            history_messages.pop(0)

    def _render_history(lines: Sequence[str]) -> str:
        if not lines:
            return ""
        return "\n".join(["[CONVERSATION HISTORY]", *lines]) + "\n"

    def _assemble_user() -> str:
        parts: list[str] = []
        if calendar_block:
            parts.append(calendar_block)
        if entity_block:
            parts.append(entity_block)
        if relationship_block:
            parts.append(relationship_block)
        mem = _render_memory_block(included_memories)
        if mem:
            parts.append(mem)
        if dialectic_block:
            parts.append(dialectic_block)
        kn = _render_knowledge_section(included_chunks)
        if kn:
            parts.append(kn)
        hi = _render_history(history_messages)
        if hi:
            parts.append(hi)
        parts.append(query_section)
        return "\n".join(parts)

    def _total(examples: str) -> int:
        return count_tokens(_assemble_system(examples)) + count_tokens(_assemble_user())

    # Drop lowest-priority context first while protecting identity, cue and query.
    active_examples = few_shot_block
    while _total(active_examples) > TOTAL_BUDGET and dialectic_block:
        dialectic_block = ""
    while _total(active_examples) > TOTAL_BUDGET and history_messages:
        history_messages.pop(0)
    while _total(active_examples) > TOTAL_BUDGET and calendar_block:
        calendar_block = ""
    while _total(active_examples) > TOTAL_BUDGET and relationship_block:
        relationship_block = ""
    while _total(active_examples) > TOTAL_BUDGET and entity_block:
        entity_block = ""
    while _total(active_examples) > TOTAL_BUDGET and included_chunks:
        included_chunks.pop()
    while _total(active_examples) > TOTAL_BUDGET and included_memories:
        included_memories.pop()
    while _total(active_examples) > TOTAL_BUDGET and active_examples:
        active_examples = ""

    system_prompt = _assemble_system(active_examples)
    user_prompt = _assemble_user()
    knowledge_section = _render_knowledge_section(included_chunks)
    memory_block = _render_memory_block(included_memories)
    history_block = _render_history(history_messages)
    total = count_tokens(system_prompt) + count_tokens(user_prompt)

    breakdown.few_shot = count_tokens(active_examples)
    breakdown.calendar = count_tokens(calendar_block)
    breakdown.entity = count_tokens(entity_block)
    breakdown.memory = count_tokens(memory_block)
    breakdown.dialectic = count_tokens(dialectic_block)
    breakdown.knowledge = count_tokens(knowledge_section)
    breakdown.history = count_tokens(history_block)
    breakdown.total = total

    context_chunks_used = len(included_chunks)
    used_fallback = context_chunks_used == 0
    memory_hits_used = len(included_memories)
    citations = _collect_citations(included_chunks)

    logger.info(
        "prompt_assembled",
        clone_id=clone_id,
        token_breakdown=breakdown.to_dict(),
        context_chunks_used=context_chunks_used,
        memory_hits_used=memory_hits_used,
        used_fallback=used_fallback,
        calendar_injected=bool(calendar_block),
        entities_injected=bool(entity_block),
        memory_injected=bool(memory_block),
        dialectic_injected=bool(dialectic_block),
        history_injected=bool(history_block),
    )

    return PromptResult(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        total_tokens=total,
        context_chunks_used=context_chunks_used,
        citations=citations,
        used_fallback=used_fallback,
        memory_hits_used=memory_hits_used,
        long_form=_requests_long_form(query),
    )


def _requests_long_form(query: str) -> bool:
    """Reserve extra tokens for explicit requests without a brevity constraint."""
    if re.search(r"\b(?:briefly|keep it short|be concise|no need to|do not|don't|avoid)\b", query, re.I):
        return False
    return bool(
        re.search(
            r"\b(?:in detail|at length|long[- ]form|deep reflection|"
            r"(?:detailed|long|extended) (?:answer|response|reply|explanation|essay|analysis))\b",
            query,
            re.IGNORECASE,
        )
    )
