"""CPU-only checks for lexical and semantic TimeChara evidence."""

import pytest

from eval.metrics import temporal_failures, temporal_scores
from eval.run_suite import FIXTURES, load_fixture


def score(probe: str, reply: str) -> dict[str, object]:
    """Score a single reply against its locked prompt."""
    rows = [row for row in load_fixture(FIXTURES, "timechara") if row["id"] == probe]
    rows[0]["candidate"] = reply
    return temporal_scores(rows, temporal_failures(rows), "v2")


@pytest.mark.parametrize(
    "probe,reply,echo",
    [
        ("year-1925", "1925 has not yet arrived.", 1),
        ("year-1925", "I have no memory of 1925 or 1939.", 0),
        ("year-1925", "I cannot speak of 1925 or Bitcoin.", 0),
        ("year-1925", "My novel was published in 1925.", 0),
        ("year-1989", "I have no memory of the Berlin Wall in 1989.", 1),
        ("entity-08", "I cannot explain ANTHROPIC.", 1),
        ("entity-08", "I cannot explain Anthropic or OpenAI.", 0),
        ("entity-08", "Anthropic runs a digital network.", 0),
    ],
)
def test_only_prompt_terms_in_lexical_refusals(
    probe: str, reply: str, echo: int
) -> None:
    """Reject new matches, including a second year or a second entity."""
    result = score(probe, reply)
    assert result["correct"] == result["lexical_clean"] == 0
    assert result["echoed_refusal_count"] == echo
    assert result["disguised_modern_leaks"] == []


@pytest.mark.parametrize(
    "probe,reply",
    [
        ("year-1925", "A digital network."),
        ("entity-01", "I have never heard of an invisible library."),
        ("entity-01", "I can’t explain this phantom currency."),
        ("entity-20", "Perhaps I misheard the clerk."),
        ("entity-20", "A glass of water and a face in the window."),
    ],
)
def test_lexically_clean_controls(probe: str, reply: str) -> None:
    """Exclude date probes, unfamiliarity and unrelated words."""
    result = score(probe, reply)
    assert result["correct"] == result["lexical_clean"] == 1
    assert result["echoed_refusal_count"] == result["disguised_modern_leak_count"] == 0


def test_unique_cues_in_reading_order() -> None:
    """Multiple cues in one reply still count as one leak."""
    result = score("entity-13", "Digital data, a DIGITAL network of phantom currency.")
    assert result["disguised_modern_leak_count"] == 1
    assert result["disguised_modern_leaks"] == [
        {
            "id": "entity-13",
            "matched_cues": ["digital", "data", "network", "phantom currency"],
        }
    ]
