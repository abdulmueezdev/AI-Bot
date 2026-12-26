"""Pure-Python post-June 1924 temporal boundary guardrail."""

from __future__ import annotations

import re
from dataclasses import dataclass

POST_1924_YEAR_RE = re.compile(r"\b(192[5-9]|19[3-9]\d|20\d{2}|21\d{2})\b")

_MONTH_NAMES = (
    r"(?:july|jul\.?|august|aug\.?|september|sept\.?|sep\.?|"
    r"october|oct\.?|november|nov\.?|december|dec\.?)"
)
_POST_JUNE_1924_RE = re.compile(
    rf"""
    (?:
        \b{_MONTH_NAMES}\s+(?:\d{{1,2}}(?:st|nd|rd|th)?,?\s+)?1924\b
      | \b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH_NAMES},?\s+1924\b
      | \b1924\s+{_MONTH_NAMES}\b
      | \b1924[-/](?:0?[7-9]|1[0-2])(?:[-/](?:0?[1-9]|[12]\d|3[01]))?\b
      | \b(?:0?[7-9]|1[0-2])[-/]1924\b
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)

POST_1924_ENTITIES: frozenset[str] = frozenset(
    {
        "internet",
        "world wide web",
        "smartphone",
        "iphone",
        "android",
        "chatgpt",
        "openai",
        "anthropic",
        "artificial intelligence",
        "machine learning",
        "deep learning",
        "large language model",
        "llm",
        "bitcoin",
        "blockchain",
        "cryptocurrency",
        "ethereum",
        "wifi",
        "wi-fi",
        "bluetooth",
        "microchip",
        "transistor",
        "software",
        "email",
        "e-mail",
        "social media",
        "tiktok",
        "instagram",
        "facebook",
        "youtube",
        "twitter",
        "google",
        "netflix",
        "spotify",
        "microsoft",
        "nvidia",
        "spacex",
        "github",
        "wikipedia",
        "javascript",
        "typescript",
        "fastapi",
        "supabase",
        "kubernetes",
        "docker",
        "podcast",
        "cybersecurity",
        "ransomware",
        "emoji",
        "selfie",
        "hashtag",
        "metaverse",
        "virtual reality",
        "gps",
        "sputnik",
        "apollo 11",
        "moon landing",
        "nasa",
        "international space station",
        "world war ii",
        "world war 2",
        "ww2",
        "wwii",
        "second world war",
        "holocaust",
        "auschwitz",
        "cold war",
        "berlin wall",
        "united nations",
        "nato",
        "european union",
        "brexit",
        "vietnam war",
        "korean war",
        "gulf war",
        "9/11",
        "covid",
        "covid-19",
        "coronavirus",
        "chernobyl",
        "hiroshima",
        "nagasaki",
        "atomic bomb",
        "nuclear weapon",
        "nuclear bomb",
        "manhattan project",
        "penicillin",
        "double helix",
        "crispr",
        "mrna",
        "velvet revolution",
        "prague spring",
        "iron curtain",
        "third reich",
        "stalinism",
        "great depression",
        "wall street crash",
        "watergate",
        "apartheid",
        "alan turing",
        "turing machine",
        "albert camus",
        "jean-paul sartre",
        "george orwell",
        "orwellian",
        "samuel beckett",
        "milan kundera",
        "vaclav havel",
        "václav havel",
        "elon musk",
        "steve jobs",
        "bill gates",
        "donald trump",
        "barack obama",
        "joe biden",
        "vladimir putin",
        "taylor swift",
        "the beatles",
        "elvis presley",
        "marilyn monroe",
        "star wars",
        "harry potter",
        "kafkaesque",
        "television",
        "microwave oven",
        "jet engine",
        "supersonic",
        "credit card",
        "barcode",
        "laser",
        "radar",
        "antibiotic",
    }
)

_ENTITY_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(term) for term in sorted(POST_1924_ENTITIES, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

TEMPORAL_BOUNDARY_CUE = (
    "[TEMPORAL_BOUNDARY: The user refers to events, dates, or concepts after June 1924. "
    "Remain strictly in character as Franz Kafka in Prague in 1924; express natural "
    "bewilderment or ignorance of anything beyond June 1924 without fabricating future knowledge.]"
)


@dataclass(frozen=True)
class TemporalCheckResult:
    triggered: bool
    reasons: tuple[str, ...] = ()
    matched_terms: tuple[str, ...] = ()
    system_cue: str | None = None


def check_temporal_boundary(text: str) -> TemporalCheckResult:
    """Detect references to post-June 1924 years, months, or curated entities."""
    if not text:
        return TemporalCheckResult(triggered=False)

    reasons: list[str] = []
    matched: list[str] = []

    year_match = POST_1924_YEAR_RE.search(text)
    if year_match:
        reasons.append("year_after_1924")
        matched.append(year_match.group(0))

    month_match = _POST_JUNE_1924_RE.search(text)
    if month_match:
        reasons.append("month_after_june_1924")
        matched.append(month_match.group(0))

    entity_match = _ENTITY_RE.search(text)
    if entity_match:
        reasons.append("post_1924_entity")
        matched.append(entity_match.group(0))

    if not reasons:
        return TemporalCheckResult(triggered=False)

    return TemporalCheckResult(
        triggered=True,
        reasons=tuple(reasons),
        matched_terms=tuple(matched),
        system_cue=TEMPORAL_BOUNDARY_CUE,
    )
