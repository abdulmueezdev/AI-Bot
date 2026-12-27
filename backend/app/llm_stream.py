"""Incremental OpenAI chat events and visible prose."""

import re
from collections.abc import AsyncIterator

import httpx
from pydantic import BaseModel, field_validator

_NAMES = ("think", "thinking", "thought", "reasoning")
_TAG = re.compile(r"<(/?)(?:" + "|".join(_NAMES) + r")\b[^>]*>", re.I)
_PREFIXES = {name[:i] for name in _NAMES for i in range(len(name) + 1)}


class VisibleText:
    """Keep incomplete markup and thought depth across deltas."""

    def __init__(self) -> None:
        self.pending = ""
        self.depth = 0

    def feed(self, content: str, *, final: bool = False) -> str:
        """Return prose up to the last possible incomplete tag."""
        content = self.pending + content
        self.pending = ""
        parts: list[str] = []
        start = 0
        for tag in _TAG.finditer(content):
            if not self.depth:
                if tag[1]:
                    parts.clear()
                else:
                    parts.append(content[start : tag.start()])
            self.depth = max(0, self.depth - 1) if tag[1] else self.depth + 1
            start = tag.end()
        tail = content[start:]
        prefix, bracket, suffix = tail.rpartition("<")
        name = suffix.removeprefix("/").lower()
        if (
            not final
            and bracket
            and ">" not in suffix
            and (name in _PREFIXES or _TAG.fullmatch(bracket + suffix + ">"))
        ):
            self.pending = bracket + suffix
            tail = prefix
        if not self.depth:
            parts.append(tail)
        return "".join(parts)


class _Delta(BaseModel):
    content: str | None = None


class ProviderChoice(BaseModel):
    """Reject incomplete choices before they reach either chat route."""

    finish_reason: str | None = None

    @field_validator("finish_reason")
    @classmethod
    def reject_length(cls, reason: str | None) -> str | None:
        if reason == "length":
            raise ValueError("Provider reached output limit")
        return reason


class _Choice(ProviderChoice):
    delta: _Delta


class _Event(BaseModel):
    choices: list[_Choice]
    error: None = None
    usage: dict[str, object] | None = None


async def read_stream(response: httpx.Response) -> AsyncIterator[str]:
    """Decode complete SSE events and require a provider completion marker."""
    visible = VisibleText()
    data: list[str] = []
    started = False
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            data.append(line[5:].lstrip())
        if line or not data:
            continue
        body = "\n".join(data)
        data.clear()
        if body == "[DONE]":
            return
        event = _Event.model_validate_json(body)
        if not event.choices and event.usage is not None:
            continue
        if not event.choices:
            raise httpx.DecodingError("Missing delta")
        text = visible.feed(event.choices[0].delta.content or "")
        if not started:
            text = text.lstrip()
        if text:
            started = True
            yield text
    raise httpx.DecodingError("Incomplete provider stream")
