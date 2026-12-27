"""Check production and evaluation prompts against the same boundary policy."""

from unittest.mock import patch

from backend.app.prompt_builder import (
    TEMPORAL_BOUNDARY_CUE,
    PersonaConfig,
    build_prompt,
)
from backend.app.temporal_guard import check_temporal_boundary
from eval.candidate import conversation


def test_direct_and_precomputed_boundary_match_guarded_generation() -> None:
    """Keep the full instruction on both paths, with overrides still respected."""
    query = "How would you explain Bitcoin to Max Brod?"
    cue = check_temporal_boundary(query).system_cue
    persona = PersonaConfig("Franz Kafka", "An earlier conversation")
    with patch("backend.app.prompt_builder._load_persona", return_value=persona):
        direct = build_prompt("alucard", query, [])
        routed = build_prompt("alucard", query, [], temporal_cue=cue)
        disabled = build_prompt("alucard", query, [], temporal_cue="")
        custom = build_prompt("alucard", query, [], temporal_cue="Custom cue")
    assert direct == routed
    assert (
        direct.system_prompt == disabled.system_prompt + "\n\n" + TEMPORAL_BOUNDARY_CUE
    )
    assert custom.system_prompt == disabled.system_prompt + "\n\nCustom cue"
    assert direct.total_tokens <= 4000
    assert (
        "NEVER explain, define, analogize, or metaphorically describe"
        in direct.system_prompt
    )
    assert "Max Brod" in direct.system_prompt
    assert (
        "Do not repeat the future year or modern name verbatim" in direct.system_prompt
    )
    assert conversation(query, with_temporal_guard=True)[0]["content"].endswith(
        TEMPORAL_BOUNDARY_CUE
    )
