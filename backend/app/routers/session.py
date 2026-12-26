"""Legacy session-end endpoint, disabled in favor of JWT-bound memory operations."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.auth import AuthenticatedUser, require_auth
from app.safety import validate_clone_id

router = APIRouter(prefix="/session", tags=["session"])


class EndSessionResponse(BaseModel):
    """Response schema retained for OpenAPI compatibility."""

    clone_id: str = Field(description="The clone identifier.")
    session_id: str = Field(description="The session identifier.")
    summary: str | None = Field(
        description="Generated episodic summary, or None if session was empty."
    )
    status: str = Field(description="Status: flushed or empty.")


@router.post(
    "/end/{clone_id}/{session_id}",
    response_model=EndSessionResponse,
    summary="End a chat session (disabled)",
    description="Session-ID flush is disabled to prevent cross-user memory access.",
)
async def end_session(
    clone_id: str,
    session_id: str,
    auth: AuthenticatedUser = Depends(require_auth),
) -> EndSessionResponse:
    """Reject session-end flush access even for authenticated callers."""
    _ = auth
    validate_clone_id(clone_id)
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Session-end flush by session_id is disabled.",
    )
