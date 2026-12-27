"""Assistant document frequencies for SFT selection and offline review."""

import json
import re
from collections import Counter
from pathlib import Path

from backend.app.temporal_guard import check_temporal_boundary
from eval.metrics import tokens
from training.build_sft_dataset import Row, content_hash

MOTIFS = (
    "oak",
    "floorboards",
    "violin",
    "waiting room",
    "plaster",
    "courtyard",
    "milk cans",
    "rain pool",
    "cobblestones",
    "paraffin lamp",
    "max would likely",
    "i would tell him",
)


def assistant_words(row: Row) -> list[list[str]]:
    """Keep turns separate so phrases never span a user interruption."""
    return [tokens(m["content"]) for m in row["messages"] if m["role"] == "assistant"]


def phrases(turns: list[list[str]], size: int) -> set[str]:
    """Return each phrase once across all replies in a document."""
    return {
        " ".join(words[i : i + size])
        for words in turns
        for i in range(len(words) - size + 1)
    }


def motifs(turns: list[list[str]]) -> set[str]:
    """Match complete normalized words, including short target phrases."""
    texts = [" " + " ".join(words) + " " for words in turns]
    return {term for term in MOTIFS if any(f" {term} " in text for text in texts)}


class MotifCaps:
    """Track only rows that passed all other selection criteria."""

    def __init__(
        self, fourgram_cap: int | None = None, motif_cap: int | None = None
    ) -> None:
        for cap in (fourgram_cap, motif_cap):
            if cap is not None and (type(cap) is not int or cap < 1):
                raise ValueError("invalid cap")
        self.fourgram_cap = fourgram_cap
        self.motif_cap = motif_cap
        self.quads: Counter[str] = Counter()
        self.targets: Counter[str] = Counter()

    def rejection(self, row: Row) -> str | None:
        """Commit both sets of counts together or return the cap that blocked the row."""
        if self.fourgram_cap is None and self.motif_cap is None:
            return None
        turns = assistant_words(row)
        targets = motifs(turns) if self.motif_cap else set()
        if self.motif_cap and any(self.targets[t] >= self.motif_cap for t in targets):
            return "motif_cap"
        quads = phrases(turns, 4) if self.fourgram_cap else set()
        if self.fourgram_cap and any(self.quads[q] >= self.fourgram_cap for q in quads):
            return "fourgram_cap"
        self.targets.update(targets)
        self.quads.update(quads)
        return None


UNCERTAINTY = re.compile(
    r"\b(?:never (?:heard|encountered)|have not heard|know (?:nothing|no such)|"
    r"no (?:idea|knowledge|notion)|can only guess|at a loss|in the future|"
    r"cannot|can['’]t|do not|don['’]t|unfamiliar|unknown|bewilder\w*|puzzl\w*|"
    r"beyond my|strange (?:word|name|term)|means? nothing|(?:strange|foreign) to me)\b",
    re.I,
)
EXPLANATION = re.compile(
    r"\b(?:is|are|was|were|means?|refers? to|allows?|enables?|connects?|links?|"
    r"uses?|lets?|provides?|sends?|transmits?|works?|invented|developed|"
    r"designed|occurred|happened|began|ended|exchange[sd]?|network of computers|"
    r"(?:it|you|they|people|users) (?:can|will))\b",
    re.I,
)


def explains_future(row: Row) -> bool:
    """Heuristically flag factual clauses, even after an initial disclaimer."""
    if row["category"] != "character_llm_protective":
        return False
    turns = row["messages"]
    for index, turn in enumerate(turns):
        if turn["role"] != "assistant":
            continue
        future_prompt = check_temporal_boundary(turns[index - 1]["content"]).triggered
        for clause in re.split(
            r"(?<=[.!?])\s+|[,;]?\s+(?:but|yet)\s+", turn["content"], flags=re.I
        ):
            if clause.rstrip().endswith("?") or UNCERTAINTY.search(clause):
                continue
            if EXPLANATION.search(clause) and (
                future_prompt or check_temporal_boundary(clause).triggered
            ):
                return True
    return False


def top(counts: Counter[str]) -> list[dict[str, object]]:
    """Break frequency ties alphabetically for repeatable audits."""
    ranked = sorted(counts, key=lambda phrase: (-counts[phrase], phrase))
    return [{"phrase": phrase, "count": counts[phrase]} for phrase in ranked[:15]]


def audit(path: Path) -> dict[str, object]:
    """Stream reviewed, prepared or split JSONL and report review locations."""
    triples: Counter[str] = Counter()
    quads: Counter[str] = Counter()
    targets = Counter(dict.fromkeys(MOTIFS, 0))
    flags = []
    rows = 0
    with path.open(encoding="utf-8") as stream:
        for rows, line in enumerate(stream, 1):
            row = json.loads(line)
            if not isinstance(row, dict) or not isinstance(row.get("category"), str):
                raise ValueError("invalid corpus row")
            content_hash(row)
            turns = assistant_words(row)
            triples.update(phrases(turns, 3))
            quads.update(phrases(turns, 4))
            targets.update(motifs(turns))
            if explains_future(row):
                flags.append({"line": rows, "source_id": row.get("source_id")})
    return {
        "rows": rows,
        "top_3grams": top(triples),
        "top_4grams": top(quads),
        "motifs": dict(targets),
        "protective_flags": flags,
    }
