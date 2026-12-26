"""Authenticated owner endpoints for active memories and message feedback."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.auth import AuthenticatedUser, require_auth
from app.owner_service import (
    delete_owner_memory,
    list_owner_memories,
    submit_message_feedback,
)

router = APIRouter(prefix="/api", tags=["memories"])


class MemoryItem(BaseModel):
    id: str
    content: str
    confidence: float
    valid_from: str | None = None


class MemoryListResponse(BaseModel):
    memories: list[MemoryItem]
    count: int


class DeleteMemoryResponse(BaseModel):
    id: str
    deleted: bool


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: UUID
    rating: Literal["up", "down"]
    reason: str | None = Field(default=None, max_length=500)


class FeedbackResponse(BaseModel):
    message_id: str
    rating: Literal["up", "down"]
    reason: str | None = None
    created_at: str
    updated: bool


@router.get(
    "/memories",
    response_model=MemoryListResponse,
    status_code=status.HTTP_200_OK,
    summary="List caller's active memories",
)
async def get_memories(
    auth: AuthenticatedUser = Depends(require_auth),
) -> MemoryListResponse:
    """Return active memories scoped strictly to the verified JWT subject."""
    items = [MemoryItem(**row) for row in await list_owner_memories(auth)]
    return MemoryListResponse(memories=items, count=len(items))


@router.delete(
    "/memories/{memory_id}",
    response_model=DeleteMemoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete an owned active memory",
)
async def delete_memory(
    memory_id: UUID,
    auth: AuthenticatedUser = Depends(require_auth),
) -> DeleteMemoryResponse:
    """Delete one memory belonging to the caller; hide foreign IDs as 404."""
    deleted = delete_owner_memory(auth, memory_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found.",
        )
    return DeleteMemoryResponse(id=str(memory_id), deleted=True)


@router.post(
    "/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_200_OK,
    summary="Rate an owned assistant message",
)
async def post_feedback(
    request: FeedbackRequest,
    auth: AuthenticatedUser = Depends(require_auth),
) -> FeedbackResponse:
    """Record or update rating/reason against server-verified message snapshots."""
    try:
        result = submit_message_feedback(
            auth,
            message_id=request.message_id,
            rating=request.rating,
            reason=request.reason,
        )
    except LookupError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found.",
        ) from None
    return FeedbackResponse(**result)
