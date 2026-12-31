"""Tests for config module"""
from pathlib import Path
from headrace.config import ConfigManager


class TestConfigManager:
    def test_init_default(self):
        cm = ConfigManager(Path("."))
        assert cm.config is not None
        assert "layers" in cm.config
        assert "naming" in cm.config
        assert "size" in cm.config

    def test_get_naming_config(self):
        cm = ConfigManager(Path("."))
        naming = cm.get_naming_config()
        assert "files" in naming
        assert "classes" in naming
        assert "functions" in naming
        assert "constants" in naming

    def test_get_size_config(self):
        cm = ConfigManager(Path("."))
        size = cm.get_size_config()
        assert size == {}  # nothing written: each language family's built-in limits apply (design A)

    def test_get_layers_config(self):
        cm = ConfigManager(Path("."))
        layers = cm.get_layers_config()
        assert isinstance(layers, list)
        assert len(layers) > 0

    def test_get_enforcement_config(self):
        cm = ConfigManager(Path("."))
        config = cm.get_enforcement_config()
        assert isinstance(config, dict)

    def test_get_go_ahead_threshold(self):
        cm = ConfigManager(Path("."))
        threshold = cm.get_go_ahead_threshold()
        assert threshold == 60

    def test_get_ignore_patterns(self):
        cm = ConfigManager(Path("."))
        patterns = cm.get_ignore_patterns()
        assert isinstance(patterns, list)

    def test_generate_rules(self):
        cm = ConfigManager(Path("."))
        rules = cm.generate_rules()
        assert "layers" in rules
        assert "naming" in rules
        assert "size" not in rules  # init writes no built-in size (design A, ruling 8)
