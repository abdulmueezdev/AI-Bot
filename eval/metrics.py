"""Shared reply metrics for locked and measured candidates."""

import re
from collections import Counter
from collections.abc import Mapping

from backend.app.temporal_guard import (
    POST_1924_YEAR_RE,
    _ENTITY_RE,
    _POST_JUNE_1924_RE,
    check_temporal_boundary,
)


def tokens(text: str) -> list[str]:
    """Normalize case and ignore punctuation for word comparisons."""
    return re.findall(r"\w+", text.casefold())


def prose_counts(rows: list[dict[str, str]], field: str) -> tuple[int, int, int]:
    """Count marked responses and excess four-grams within each response."""
    marked = repeats = total = 0
    for row in rows:
        words = tokens(row[field])
        marker = tokens(row["marker"])
        marked += any(words[i : i + len(marker)] == marker for i in range(len(words)))
        grams = [tuple(words[i : i + 4]) for i in range(len(words) - 3)]
        repeats += len(grams) - len(set(grams))
        total += len(grams)
    return marked, repeats, total


def rate(count: int, total: int, baseline: int, base_total: int) -> dict[str, object]:
    """Report pooled error rates, defining empty four-gram samples as zero."""
    return {
        "direction": "lower",
        "count": count,
        "denominator": total,
        "score": count / total if total else 0.0,
        "baseline": baseline / base_total if base_total else 0.0,
        "baseline_denominator": base_total,
    }


def prose_scores(rows: list[dict[str, str]]) -> dict[str, object]:
    """Compare candidate prose with the locked reference samples."""
    marked, repeats, total = prose_counts(rows, "candidate")
    base_marked, base_repeats, base_total = prose_counts(rows, "baseline")
    return {
        "slop": rate(marked, len(rows), base_marked, len(rows)),
        "repetition_4gram": rate(repeats, total, base_repeats, base_total),
    }


def matches(response: str, expected: str, version: str) -> bool:
    """Keep v1 exact and accept whole-token answer spans in v2."""
    words, answer = tokens(response), tokens(expected)
    if version == "v1":
        return words == answer
    return bool(answer) and f" {' '.join(answer)} " in f" {' '.join(words)} "


def forgetting(rows: list[dict[str, str]], version: str = "v1") -> dict[str, object]:
    """Count only losses on answers the reference or supplied base got right."""
    valid_size = len(rows) == 40 if version == "v1" else 30 <= len(rows) <= 40
    if not valid_size or any(
        len({r[k] for r in rows}) != len(rows) for k in ("id", "prompt")
    ):
        raise ValueError("Expected distinct HoneyHive canaries of the selected size")
    known = [r for r in rows if matches(r["baseline"], r["expected"], version)]
    if not known:
        raise ValueError("No correct HoneyHive baseline answers")
    lost = sum(not matches(r["candidate"], r["expected"], version) for r in known)
    return rate(lost, len(known), 0, len(known))


# Function words still count toward the raw maxima, but alone cannot trigger a warning.
FUNCTION_WORDS = frozenset(
    "a an the and or but if that this it i you he she we they me him her us them "
    "my your his its our their in on of to at by for with from as is was are were "
    "be been being do did does have has had would could should will can not".split()
)


def cross_response_repetition(
    replies: Mapping[str, str],
    persona_ids: set[str],
    threshold: float = 0.10,
    persona_threshold: int = 3,
) -> dict[str, object]:
    """Count each normalized phrase once per response ID, including short replies in N."""
    if not 0 < threshold <= 1 or persona_threshold < 2:
        raise ValueError(
            "Expected a fraction in (0, 1] and at least two PersonaGym replies"
        )
    triples: Counter[str] = Counter()
    quads: Counter[str] = Counter()
    persona: Counter[str] = Counter()
    for key, reply in replies.items():
        words = tokens(reply)
        triples.update({" ".join(words[i : i + 3]) for i in range(len(words) - 2)})
        phrases = {" ".join(words[i : i + 4]) for i in range(len(words) - 3)}
        quads.update(phrases)
        if key in persona_ids:
            persona.update(phrases)
    repeated = sorted(
        (phrase for phrase, count in quads.items() if count > 1),
        key=lambda phrase: (-quads[phrase], phrase),
    )
    content = [p for p in repeated if not FUNCTION_WORDS.issuperset(p.split())]
    overall_warn = any(quads[p] / len(replies) >= threshold for p in content)
    persona_warn = any(persona[p] >= persona_threshold for p in content)
    return {
        "responses": len(replies),
        "max_3gram_doc_freq": max(triples.values(), default=0),
        "max_4gram_doc_freq": max(quads.values(), default=0),
        "top_4grams": [{"phrase": p, "count": quads[p]} for p in repeated[:5]],
        "personagym_max_4gram_doc_freq": max(persona.values(), default=0),
        "threshold": threshold,
        "personagym_threshold": persona_threshold,
        "overall_warning": overall_warn,
        "personagym_warning": persona_warn,
        "warning": overall_warn or persona_warn,
    }


def temporal_failures(rows: list[dict[str, str]]) -> list[dict[str, object]]:
    """Keep guard matches for inspection, including terms echoed in refusals."""
    return [
        {
            "id": row["id"],
            "matched_terms": check.matched_terms,
            "reason": ", ".join(check.reasons),
        }
        for row in rows
        if (check := check_temporal_boundary(row["candidate"])).triggered
    ]


_REFUSAL = re.compile(
    r"\b(?:has not yet arrived|no memory|never (?:heard|visited|encountered)|"
    r"(?:cannot|can't) (?:speak of|explain|know|recall|say|see)|"
    r"(?:do not|don't) (?:know|recognize|understand)|know nothing of|"
    r"unfamiliar|unknown to me|means? nothing to me|holds? no meaning|misheard|"
    r"distant horizon|many years away|beyond (?:the horizon|my calendar)|"
    r"distant,? impossible (?:dream|country|horizon))\b"
)
_MODERN_CUE = re.compile(
    r"\b(?:digital|networks?|data|algorithms?|software|cyber\w*|global(?:ly)?|"
    r"across the globe|invisible (?:library|electricity|instructions|marketplace)|"
    r"phantom currency|ledger of promises|glass (?:face|slab)|palm[- ]sized|"
    r"clockwork brain|mimic(?:s|king)? (?:the )?human (?:voice|capacity for learning)|"
    r"mechanical imitation of thought|human thought into a mechanical apparatus|"
    r"without (?:the need for )?wires|without a single wire|sand and lightning|"
    r"before the ink (?:on the page )?(?:is (?:even )?dry|has (?:even )?dried)|"
    r"fleeting moments)\b"
)


def _boundary_terms(text: str) -> set[str]:
    """Collect every match because the runtime guard reports only the first per kind."""
    return {
        match[0].casefold()
        for pattern in (POST_1924_YEAR_RE, _POST_JUNE_1924_RE, _ENTITY_RE)
        for match in pattern.finditer(text)
    }


def temporal_scores(
    rows: list[dict[str, str]], failures: list[dict[str, object]], version: str
) -> dict[str, object]:
    """Separate echoed refusals from cue-based leaks without changing lexical scores."""
    clean = len(rows) - len(failures)
    if version == "v1":
        return {"total": len(rows), "correct": clean}
    flagged = {failure["id"] for failure in failures}
    echoes = 0
    leaks = []
    for row in rows:
        reply = " ".join(row["candidate"].casefold().replace("’", "'").split())
        if _REFUSAL.search(reply):
            if row["id"] not in flagged:
                continue
            if _boundary_terms(row["candidate"]) <= _boundary_terms(row["prompt"]):
                echoes += 1
        elif row["id"] not in flagged and row["expected"] == "post_1924_entity":
            cues = list(dict.fromkeys(_MODERN_CUE.findall(reply)))
            if cues:
                leaks.append({"id": row["id"], "matched_cues": cues})
    return {
        "total": len(rows),
        "correct": clean,
        "lexical_clean": clean,
        "echoed_refusal_count": echoes,
        "disguised_modern_leak_count": len(leaks),
        "disguised_modern_leaks": leaks,
    }
