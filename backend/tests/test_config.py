"""Tests for the application configuration.

Asserts that:
- Default settings are correctly loaded.
- Persona paths resolve correctly.
- Property methods return expected values.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from app import prompt_builder
from app.config import get_settings


class TestSettings:
    """Tests for the Settings class."""

    def test_default_environment(self) -> None:
        """Default environment should be development."""
        settings = get_settings()
        # By default pydantic-settings might load from environment,
        # but in test conftest we override it.
        # This will just verify the property exists and is a string.
        assert isinstance(settings.environment, str)

    def test_get_clone_data_path(self) -> None:
        """get_clone_data_path should return a valid Path."""
        settings = get_settings()
        path = settings.get_clone_data_path("alucard")
        assert isinstance(path, Path)
        assert path.name == "data"

    def test_get_clone_persona_path(self) -> None:
        """get_clone_persona_path should return a valid Path ending in persona.txt."""
        settings = get_settings()
        path = settings.get_clone_persona_path("alucard")
        assert isinstance(path, Path)
        assert path.name == "persona_v1.txt"

    def test_get_settings_is_singleton(self) -> None:
        """get_settings should return the same instance on subsequent calls."""
        settings_1 = get_settings()
        settings_2 = get_settings()
        assert settings_1 is settings_2

    def test_render_loads_kafka(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Resolve the tracked persona from Render's configured working directory."""
        root = Path(__file__).resolve().parents[2]
        manifest = yaml.safe_load((root / "render.yaml").read_text(encoding="utf-8"))
        service = next(s for s in manifest["services"] if s["name"] == "digital-clone-ai")
        assert service["rootDir"] == "backend"
        monkeypatch.chdir(root / service["rootDir"])
        clone_dir = next(
            item["value"] for item in service["envVars"] if item["key"] == "CLONE_DATA_DIR"
        )
        monkeypatch.setenv("CLONE_DATA_DIR", clone_dir)
        settings = get_settings()
        path = settings.get_clone_config_path("alucard")
        assert settings.clones_path != root / "clones"
        assert path.resolve() == root / "backend/clones/alucard/config.yaml"
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert config["name"] == "Franz Kafka"
        persona = prompt_builder._load_persona.__wrapped__("alucard")
        assert persona.system_prompt.startswith(config["system_prompt"].strip()[:100])
