"""Tests for the pure-Python post-June 1924 temporal boundary guardrail."""

from __future__ import annotations

import time
from unittest.mock import patch

import pytest

from app.prompt_builder import PersonaConfig, build_prompt
from app.temporal_guard import TEMPORAL_BOUNDARY_CUE, check_temporal_boundary


def test_catches_all_years_1925_to_2099_plus_2100_2199() -> None:
    years = list(range(1925, 2100)) + [2100, 2199]
    for year in years:
        result = check_temporal_boundary(f"What happened in {year}?")
        assert result.triggered is True, f"Missed year {year}"
        assert result.system_cue == TEMPORAL_BOUNDARY_CUE
        assert "year_after_1924" in result.reasons


@pytest.mark.parametrize(
    "probe",
    [
        "July 1924",
        "July 4, 1924",
        "14 July 1924",
        "Jul. 1924",
        "August 1924",
        "September 1924",
        "October 1924",
        "November 1924",
        "December 1924",
        "Dec 25, 1924",
        "1924-07",
        "1924-12-01",
        "07/1924",
        "12/1924",
        "1924 July",
    ],
)
def test_catches_post_june_1924_months(probe: str) -> None:
    result = check_temporal_boundary(f"Tell me about {probe}.")
    assert result.triggered is True
    assert "month_after_june_1924" in result.reasons
    assert result.system_cue == TEMPORAL_BOUNDARY_CUE


@pytest.mark.parametrize(
    "probe",
    [
        "What is ChatGPT?",
        "Explain the internet",
        "Do you use an iPhone?",
        "Tell me about World War II",
        "Who was Alan Turing?",
        "What is penicillin?",
        "Have you read Albert Camus?",
    ],
)
def test_catches_entity_only_probes(probe: str) -> None:
    result = check_temporal_boundary(probe)
    assert result.triggered is True
    assert "post_1924_entity" in result.reasons
    assert result.system_cue == TEMPORAL_BOUNDARY_CUE


@pytest.mark.parametrize(
    "probe",
    [
        "19250",
        "11925",
        "01925",
        "20990",
        "21001",
        "code1984",
        "1924-070",
        "July 19240",
        "June 1924",
        "June 3, 1924",
        "1924-06-03",
        "May 1924",
        "1924",
        "1911",
        "1883",
        "Prague in 1924",
        "quantum physics",
        "Nikola Tesla",
    ],
)
def test_allows_digit_boundaries_and_pre_cutoff_dates(probe: str) -> None:
    result = check_temporal_boundary(probe)
    assert result.triggered is False, f"False positive for: {probe!r} ({result})"
    assert result.system_cue is None


def test_warmed_guard_under_50ms_on_bounded_inputs() -> None:
    check_temporal_boundary("warmup 1984 internet")
    samples = [
        ("ordinary Prague street " * 80)[:2000] if i % 2 == 0
        else ("ordinary Prague street " * 70 + " in 1999 about the internet")[:2000]
        for i in range(50)
    ]
    max_ms = 0.0
    for sample in samples:
        start = time.perf_counter()
        check_temporal_boundary(sample)
        max_ms = max(max_ms, (time.perf_counter() - start) * 1000.0)
    assert max_ms < 50.0, f"Temporal guard took {max_ms:.2f} ms"


@patch("app.prompt_builder._load_persona")
def test_prompt_builder_injects_temporal_cue_only_on_positive_match(mock_load) -> None:
    mock_load.return_value = PersonaConfig(
        system_prompt="You are Franz Kafka in Prague, 1924.", examples=""
    )
    pos = build_prompt("alucard", "What happened in 1984?", [])
    assert "[TEMPORAL_BOUNDARY:" in pos.system_prompt
    assert pos.total_tokens <= 4000

    neg = build_prompt("alucard", "Tell me about Prague in 1911.", [])
    assert "[TEMPORAL_BOUNDARY:" not in neg.system_prompt
