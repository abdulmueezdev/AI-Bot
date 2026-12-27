"""Request-scoped Supabase bearer verification and RLS client factory."""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import httpx
from fastapi import Depends, Header, HTTPException, status
from supabase import Client, ClientOptions, create_client

from app.config import get_settings


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified Supabase caller identity bound to one request."""

    user_id: str
    access_token: str = field(repr=False)
    is_anonymous: bool = False


def extract_bearer_token(authorization: str | None) -> str | None:
    """Return the bearer token or None if header is absent; reject malformed values."""
    if authorization is None:
        return None
    if "\r" in authorization or "\n" in authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header.",
        )
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header.",
        )
    return parts[1]


def _decode_jwt_claims(token: str) -> dict[str, Any] | None:
    """Decode unverified JWT payload only for fast expiry and sub cross-checks."""
    segments = token.split(".")
    if len(segments) != 3:
        return None
    payload = segments[1]
    padded = payload + "=" * (-len(payload) % 4)
    try:
        decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
        claims = json.loads(decoded.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(claims, dict):
        return None
    exp = claims.get("exp")
    if isinstance(exp, (int, float)) and not isinstance(exp, bool) and exp <= time.time():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials.",
        )
    return claims


def _canonical_uuid(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return str(UUID(value))
    except ValueError:
        return None


async def verify_bearer_token(token: str) -> AuthenticatedUser:
    """Validate a caller JWT via Supabase Auth without trusting unverified claims."""
    settings = get_settings()
    if not settings.supabase_url.strip() or not settings.supabase_key.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials.",
        )

    claims = _decode_jwt_claims(token)
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"
    headers = {
        "apikey": settings.supabase_key,
        "Authorization": f"Bearer {token}",
    }

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0)) as client:
            response = await client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials.",
        ) from exc

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials.",
        )

    try:
        data = response.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials.",
        ) from exc

    user_id = _canonical_uuid(data.get("id") if isinstance(data, dict) else None)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials.",
        )

    if claims is not None and "sub" in claims:
        claim_sub = _canonical_uuid(claims.get("sub"))
        if claim_sub != user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired credentials.",
            )

    return AuthenticatedUser(
        user_id=user_id,
        access_token=token,
        is_anonymous=bool(data.get("is_anonymous", False)),
    )


def reject_forged_identity(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> None:
    """Reject client-supplied user identity override headers."""
    if x_user_id is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Client-supplied user identity headers are forbidden.",
        )


async def get_optional_auth(
    authorization: str | None = Header(default=None),
    _: None = Depends(reject_forged_identity),
) -> AuthenticatedUser | None:
    """Verify bearer token when supplied; allow unauthenticated stateless chat."""
    token = extract_bearer_token(authorization)
    if token is None:
        return None
    return await verify_bearer_token(token)


async def require_auth(
    authorization: str | None = Header(default=None),
    _: None = Depends(reject_forged_identity),
) -> AuthenticatedUser:
    """Require a verified bearer token."""
    token = extract_bearer_token(authorization)
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return await verify_bearer_token(token)


def create_user_supabase_client(auth: AuthenticatedUser) -> Client:
    """Build a fresh public-key Supabase client scoped to the caller JWT for RLS."""
    settings = get_settings()
    if not settings.supabase_url.strip() or not settings.supabase_key.strip():
        raise RuntimeError("SUPABASE_URL and SUPABASE_KEY must be set.")
    options = ClientOptions(
        auto_refresh_token=False,
        persist_session=False,
        headers={"Authorization": f"Bearer {auth.access_token}"},
    )
    return create_client(settings.supabase_url, settings.supabase_key, options=options)


def create_snapshot_client() -> Client:
    """Create an isolated service client for server-authored snapshot inserts."""
    settings = get_settings()
    key = settings.supabase_service_role_key.strip()
    if not settings.supabase_url.strip() or not key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set.")
    options = ClientOptions(auto_refresh_token=False, persist_session=False)
    return create_client(settings.supabase_url, key, options=options)


def assert_subject_match(
    auth: AuthenticatedUser | None,
    expected_user_id: str | None = None,
) -> AuthenticatedUser:
    """Ensure private operations bind strictly to the verified caller subject."""
    if auth is None:
        raise PermissionError("Verified user identity is required.")
    if expected_user_id is not None and expected_user_id != auth.user_id:
        raise PermissionError("Caller subject does not match requested user_id.")
    return auth
