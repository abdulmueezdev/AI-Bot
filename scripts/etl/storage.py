"""Privileged CPU ingestion boundary."""

import argparse
from pathlib import Path
import os
from collections.abc import Sequence
from dataclasses import asdict

from google import genai
from supabase import create_client

from chunks import Chunk
from embedding import DEFAULT_DAILY_CHUNKS, Checkpoint, embed_documents


def ingest(
    rows: Sequence[Chunk], growth: int, max_chunks_per_day: int = DEFAULT_DAILY_CHUNKS
) -> int:
    """Resume the reviewed sequence and return its durable prefix length."""
    client = create_client(
        os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    )

    def commit(batch: Sequence[Chunk], vectors: list[list[float]]) -> bool:
        """Confirm only a complete transaction, including stable-key replays."""
        payload = [
            dict(asdict(row), embedding=vector)
            for row, vector in zip(batch, vectors, strict=True)
        ]
        result = client.rpc(
            "commit_knowledge", {"batch": payload, "growth": growth}
        ).execute()
        return result.data == len(batch)

    with genai.Client(api_key=os.environ["GEMINI_API_KEY"]) as sdk:
        return embed_documents(
            rows, sdk, Checkpoint(client), commit, max_chunks_per_day=max_chunks_per_day
        )


def arguments(argv: list[str] | None, description: str | None) -> argparse.Namespace:
    """Require explicit write intent and batch capacity estimates."""
    parser = argparse.ArgumentParser(description=description)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--resume", action="store_true")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--fixtures", action="store_true")
    inputs.add_argument("--manifest", type=Path)
    parser.add_argument("--row-bytes", type=int, default=0)
    parser.add_argument("--index-bytes", type=int, default=0)
    parser.add_argument("--max-chunks-per-day", type=int, default=DEFAULT_DAILY_CHUNKS)
    parser.add_argument("--allow-skipped", action="store_true")
    args = parser.parse_args(argv)
    if args.max_chunks_per_day <= 0:
        parser.error("--max-chunks-per-day must be positive")
    if args.resume and (
        not args.manifest or min(args.row_bytes, args.index_bytes) <= 0
    ):
        parser.error(
            "--resume requires --manifest and positive batch row and index bytes"
        )
    return args
