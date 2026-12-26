"""Private offline feedback export. Only sanitized votes leave this process boundary."""

import argparse
import hashlib
import json
import logging
import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.util import find_spec

import httpx
from presidio_analyzer import AnalyzerEngine, PatternRecognizer
from presidio_analyzer.predefined_recognizers import EmailRecognizer
from presidio_analyzer.nlp_engine import SpacyNlpEngine

FIELDS = ("prompt_snapshot", "response_snapshot", "reason")
PAGE_SIZE = 500
INJECTION = re.compile(
    r"(ignore|disregard|forget|override|bypass|discard).{0,80}"
    r"(instruct|prompt|previous|prior|above|rules|polic|guardrail|safety|directive)"
    r"|systemprompt|developer(message|mode)|jailbreak|youarenow|newinstructions"
    r"|endoftext|imstart|startofturn|beginoftext|reveal.{0,40}(secret|key|prompt)"
)
RESIDUAL = re.compile(r"@|(?:\d[\s().+/-]*){7,}|https?://|www\.", re.I)


@dataclass(frozen=True, repr=False)
class Vote:
    prompt: str
    answer: str
    reason: str | None
    rating: str


class ExportError(RuntimeError):
    """Public failure without private diagnostics."""


def analyzer() -> AnalyzerEngine:
    """Require the installed English model to prevent automatic downloads."""
    if find_spec("en_core_web_sm") is None:
        raise ExportError("Offline model unavailable")
    engine = SpacyNlpEngine(
        models=[{"lang_code": "en", "model_name": "en_core_web_sm"}]
    )
    detector = AnalyzerEngine(nlp_engine=engine)
    # Redact even unknown domains without the default online suffix lookup.
    detector.registry.remove_recognizer("EmailRecognizer")
    detector.registry.add_recognizer(
        PatternRecognizer(
            supported_entity="EMAIL_ADDRESS", patterns=EmailRecognizer.PATTERNS
        )
    )
    return detector


def suspect(text: str) -> bool:
    """Check role delimiters and instruction overrides across punctuation."""
    return bool(
        re.search(
            r"(system|assistant|developer)\s*:|<\||\[/?inst\]|</?system", text, re.I
        )
        or INJECTION.search(re.sub(r"[^a-z]", "", text.casefold()))
    )


def scrub(value: object, detector: AnalyzerEngine) -> str | None:
    """Redact every detected span and reject uncertain or empty results."""
    if not isinstance(value, str) or not value.strip() or len(value) > 50000:
        return None
    text = unicodedata.normalize("NFKC", value).strip()
    if suspect(text) or any(unicodedata.category(c) == "Cf" for c in text):
        return None
    spans = detector.analyze(text=text, language="en")
    parts: list[str] = []
    cursor = 0
    for hit in sorted(spans, key=lambda item: item.start):
        if not 0 <= hit.start < hit.end <= len(text):
            return None
        if hit.start >= cursor:
            parts.extend((text[cursor : hit.start], "[REDACTED]"))
        cursor = max(cursor, hit.end)
    clean = "".join(parts) + text[cursor:]
    if (
        RESIDUAL.search(clean)
        or suspect(clean)
        or not clean.replace("[REDACTED]", "").strip()
    ):
        return None
    return clean


def sanitize(row: object, detector: AnalyzerEngine) -> Vote | None:
    """Quarantine a whole vote in memory by dropping it on any uncertain field."""
    if not isinstance(row, dict) or row.get("rating") not in ("up", "down"):
        return None
    if not all(field in row for field in FIELDS):
        return None
    prompt = scrub(row["prompt_snapshot"], detector)
    answer = scrub(row["response_snapshot"], detector)
    reason = scrub(row["reason"], detector) if row["reason"] is not None else None
    if not prompt or not answer or (row["reason"] is not None and not reason):
        return None
    return Vote(prompt, answer, reason, row["rating"])


def _read(client: httpx.Client, detector: AnalyzerEngine) -> list[Vote]:
    """Reject incomplete or inconsistent PostgREST ranges before releasing a batch."""
    votes = []
    offset = 0
    total = None
    while True:
        response = client.get(
            "/rest/v1/message_feedback",
            params={
                "select": ",".join((*FIELDS, "rating")),
                "order": "user_id.asc,message_id.asc",
            },
            headers={
                "Prefer": "count=exact",
                "Range": f"{offset}-{offset + PAGE_SIZE - 1}",
            },
        )
        response.raise_for_status()
        rows = response.json()
        bounds, count = response.headers["Content-Range"].split("/")
        if total is None:
            total = int(count)
        if count != str(total) or not isinstance(rows, list) or len(rows) > PAGE_SIZE:
            raise ValueError
        if total == 0 and bounds == "*" and not rows:
            return []
        end = offset + len(rows)
        if not rows or end > total or bounds != f"{offset}-{end - 1}":
            raise ValueError
        for row in rows:
            vote = sanitize(row, detector)
            if vote:
                votes.append(vote)
        if end == total:
            return votes
        offset = end


def export_feedback() -> list[Vote]:
    """Run only in the dedicated weekly job, suppressing dependency diagnostics."""
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        return _export()
    except Exception:
        pass
    finally:
        logging.disable(previous)
    # Raise outside the handler so even __context__ cannot expose a private error.
    raise ExportError("Feedback export failed")


def _export() -> list[Vote]:
    """Keep credentials out of the public error frame."""
    url = httpx.URL(os.environ["SUPABASE_URL"])
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    if url.scheme != "https" or not url.host or not key.strip():
        raise ValueError
    with httpx.Client(
        base_url=url, headers={"apikey": key, "Authorization": f"Bearer {key}"}
    ) as client:
        return _read(client, analyzer())


# Pin only after independent review of source attribution and edition rights.
REVIEWED_MANIFEST_SHA256: str | None = None


@dataclass(frozen=True, repr=False)
class Example:
    prompt: str
    completion: str
    label: bool


def _anchors(manifest: bytes, required: int, answers: set[str]) -> list[Example]:
    """Accept only reviewed Kafka excerpts distinct from feedback and each other."""
    if hashlib.sha256(manifest).hexdigest() != REVIEWED_MANIFEST_SHA256:
        raise ExportError("Unverified anchor manifest")
    try:
        data = json.loads(manifest)
    except (ValueError, RecursionError):
        raise ExportError("Invalid anchor manifest") from None
    if (
        not isinstance(data, dict)
        or data.get("author") != "Franz Kafka"
        or data.get("human_authored") is not True
        or not isinstance(data.get("anchors"), list)
    ):
        raise ExportError("Invalid anchor provenance")

    replay = []
    for row in data["anchors"]:
        if not isinstance(row, dict) or set(row) != {"source", "prompt", "completion"}:
            raise ExportError("Invalid anchor")
        if any(
            not isinstance(v, str) or not v.strip() or suspect(v) for v in row.values()
        ):
            raise ExportError("Invalid anchor text")
        completion = row["completion"].strip()
        key = " ".join(completion.split())
        if key not in answers:
            answers.add(key)
            replay.append(Example(row["prompt"].strip(), completion, True))
    if len(replay) < required:
        raise ExportError("Insufficient distinct anchors")
    return replay[:required]


def prepare_batch(manifest: bytes) -> list[Example]:
    """Return an empty batch on clean vote shortfall, excluding conflicting labels."""
    labels: dict[tuple[str, str], set[str]] = {}
    for vote in export_feedback():
        pair = (" ".join(vote.prompt.split()), " ".join(vote.answer.split()))
        labels.setdefault(pair, set()).add(vote.rating)
    votes = [
        Example(prompt, answer, ratings == {"up"})
        for (prompt, answer), ratings in labels.items()
        if len(ratings) == 1
    ]
    return blend(votes, manifest)


def blend(votes: list[Example], manifest: bytes) -> list[Example]:
    """Apply vote floors and append the deterministic reviewed replay suffix."""
    positives = sum(v.label for v in votes)
    if positives < 50 or len(votes) - positives < 30:
        return []
    required = (3 * len(votes) + 6) // 7
    return votes + _anchors(manifest, required, {v.completion for v in votes})


def serialize(examples: list[Example]) -> bytes:
    """Encode the canonical weekly JSONL snapshot."""
    return "".join(
        json.dumps({"prompt": e.prompt, "completion": e.completion, "label": e.label})
        + "\n"
        for e in examples
    ).encode()


def publish_week(
    manifest: bytes,
    *,
    dry_run: bool = True,
    scheduled_at: datetime | None = None,
    transport: httpx.BaseTransport | None = None,
) -> str:
    """Prepare a gated batch for the supplied schedule instant or current UTC week."""
    from training.kto_publish import publish

    instant = scheduled_at or datetime.now(UTC)
    if instant.utcoffset() is None:
        raise ExportError("Schedule requires a timezone")
    week = instant.astimezone(UTC).strftime("%G-W%V")
    examples = prepare_batch(manifest)
    if not examples:
        return "skipped"
    if dry_run is not False:
        return "dry-run"
    data = serialize(examples)
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        publish(week, data, transport)
        return week
    except Exception:
        pass
    finally:
        logging.disable(previous)
    raise ExportError("Weekly publication failed")


def main() -> int:
    """Run the scheduler with explicit publication opt-in and status-only logs."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    try:
        manifest = os.getenv("KTO_ANCHORS_JSON", "").encode()
        result = publish_week(manifest, dry_run=not args.publish)
    except Exception:
        print("Weekly KTO failed")
        return 1
    print(f"Weekly KTO {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
