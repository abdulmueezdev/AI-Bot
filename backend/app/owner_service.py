"""Owner-scoped memory management and verified message feedback service."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID

import structlog
from postgrest.types import ReturnMethod

from app.auth import AuthenticatedUser, create_snapshot_client, create_user_supabase_client
from app.memory_manager import get_memory_manager
from app.safety import sanitize_input

logger = structlog.get_logger(__name__)


def record_completed_message(
    *,
    auth: AuthenticatedUser,
    message_id: str,
    clone_id: str,
    prompt_snapshot: str,
    response_snapshot: str,
) -> None:
    """Persist insert-only server provenance for an authenticated reply."""
    if not prompt_snapshot.strip() or not response_snapshot.strip():
        return
    try:
        canonical_id = str(UUID(message_id))
        client = create_snapshot_client()
        client.table("chat_messages").insert(
            {
                "user_id": auth.user_id,
                "message_id": canonical_id,
                "clone_id": clone_id,
                "prompt_snapshot": prompt_snapshot,
                "response_snapshot": response_snapshot,
            }
        ).execute()
    except Exception as exc:
        logger.warning(
            "chat_message_record_failed",
            clone_id=clone_id,
            error_type=type(exc).__name__,
        )


async def list_owner_memories(auth: AuthenticatedUser) -> list[dict[str, Any]]:
    """Return active user_memories metadata owned by the verified caller."""
    rows = await get_memory_manager().get_active_memories(auth=auth)
    return [
        {
            "id": str(row.get("id") or ""),
            "content": str(row["content"]),
            "confidence": float(row.get("confidence", 1.0))
            if not isinstance(row.get("confidence", 1.0), bool)
            else 1.0,
            "valid_from": str(row["valid_from"])
            if row.get("valid_from") is not None
            else None,
        }
        for row in rows
        if row.get("id") and isinstance(row.get("content"), str)
    ]


def delete_owner_memory(auth: AuthenticatedUser, memory_id: UUID) -> bool:
    """Delete an owned memory row; return False when absent or foreign."""
    client = create_user_supabase_client(auth)
    response = (
        client.table("user_memories")
        .delete()
        .eq("id", str(memory_id))
        .eq("user_id", auth.user_id)
        .execute()
    )
    return bool(response.data)


def _normalize_reason(reason: str | None) -> str | None:
    if reason is None:
        return None
    cleaned = sanitize_input(reason).strip()
    if not cleaned:
        return None
    return cleaned[:500]


def submit_message_feedback(
    auth: AuthenticatedUser,
    *,
    message_id: UUID,
    rating: Literal["up", "down"],
    reason: str | None,
) -> dict[str, Any]:
    """Create or update owner feedback using immutable server-side message snapshots."""
    canonical_id = str(message_id)
    clean_reason = _normalize_reason(reason)
    client = create_user_supabase_client(auth)

    msg_resp = (
        client.table("chat_messages")
        .select("user_id, message_id, prompt_snapshot, response_snapshot")
        .eq("message_id", canonical_id)
        .eq("user_id", auth.user_id)
        .execute()
    )
    msg_row: dict[str, Any] | None = None
    for row in msg_resp.data or []:
        if (
            isinstance(row, dict)
            and row.get("user_id") == auth.user_id
            and isinstance(row.get("prompt_snapshot"), str)
            and row["prompt_snapshot"].strip()
            and isinstance(row.get("response_snapshot"), str)
            and row["response_snapshot"].strip()
        ):
            msg_row = row
            break
    if msg_row is None:
        raise LookupError("Message not found.")

    existing_resp = (
        client.table("message_feedback")
        .select("user_id, message_id, rating, reason, created_at")
        .eq("message_id", canonical_id)
        .eq("user_id", auth.user_id)
        .execute()
    )
    existing_row: dict[str, Any] | None = None
    for row in existing_resp.data or []:
        if isinstance(row, dict) and row.get("user_id") == auth.user_id:
            existing_row = row
            break

    now_iso = datetime.now(timezone.utc).isoformat()
    if existing_row is not None:
        (
            client.table("message_feedback")
            .update({"rating": rating, "reason": clean_reason}, returning=ReturnMethod.minimal)
            .eq("message_id", canonical_id)
            .eq("user_id", auth.user_id)
            .execute()
        )
        return {
            "message_id": canonical_id,
            "rating": rating,
            "reason": clean_reason,
            "created_at": str(existing_row.get("created_at") or now_iso),
            "updated": True,
        }

    insert_resp = (
        create_snapshot_client().table("message_feedback")
        .insert(
            {
                "user_id": auth.user_id,
                "message_id": canonical_id,
                "rating": rating,
                "reason": clean_reason,
                "prompt_snapshot": msg_row["prompt_snapshot"],
                "response_snapshot": msg_row["response_snapshot"],
            }
        )
        .execute()
    )
    inserted_created_at = now_iso
    if insert_resp.data and isinstance(insert_resp.data[0], dict):
        inserted_created_at = str(insert_resp.data[0].get("created_at") or now_iso)
    return {
        "message_id": canonical_id,
        "rating": rating,
        "reason": clean_reason,
        "created_at": inserted_created_at,
        "updated": False,
    }
