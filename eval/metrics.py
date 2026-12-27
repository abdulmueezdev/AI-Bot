"""Shared reply metrics for locked and measured candidates."""

import re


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


def forgetting(rows: list[dict[str, str]]) -> dict[str, object]:
    """Measure losses only on previously correct one-word answers."""
    if len(rows) != 40 or any(
        len({r[k] for r in rows}) != 40 for k in ("id", "prompt")
    ):
        raise ValueError("Expected 40 distinct HoneyHive canaries")
    known = [r for r in rows if tokens(r["baseline"]) == tokens(r["expected"])]
    if not known:
        raise ValueError("No correct HoneyHive baseline answers")
    lost = sum(tokens(r["candidate"]) != tokens(r["expected"]) for r in known)
    return rate(lost, len(known), 0, len(known))
