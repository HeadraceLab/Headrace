"""
Unit tests for RuleUI configuration interface and template manager.
"""

import json
import pytest

from headrace.rule_ui import RuleUI


class TestRuleUI:
    @pytest.fixture
    def ui(self, tmp_path):
        return RuleUI(project_path=str(tmp_path))

    def test_templates_filtering(self, ui):
        all_templates = ui.get_templates()
        assert len(all_templates) >= 5

        preset_templates = ui.get_templates(category="preset")
        assert len(preset_templates) == 2
        assert all(t["category"] == "preset" for t in preset_templates)

        lang_templates = ui.get_templates(category="language")
        assert len(lang_templates) >= 3

    def test_get_template_config(self, ui):
        cfg = ui.get_template_config("strict")
        assert cfg is not None
        assert "naming" not in cfg  # a preset holds its three limits and no naming style
        assert "size" in cfg

        assert ui.get_template_config("non_existent") is None

    def test_apply_and_load_config(self, ui):
        assert ui.apply_template("relaxed") is True
        loaded = ui.load_config()
        assert loaded.get("size", {}).get("max_file_lines") == 1500  # relaxed: above every family (design A)

        # Invalid template
        assert ui.apply_template("invalid_tpl") is False

    def test_update_config_deep_merge(self, ui):
        ui.apply_template("strict")
        # Update only one subkey in size
        success = ui.update_config({"size": {"max_file_lines": 450}})
        assert success is True

        updated = ui.load_config()
        assert updated["size"]["max_file_lines"] == 450
        # Other keys preserved
        assert updated["size"]["max_function_lines"] == 30
        assert updated["size"]["max_class_methods"] == 15

    def test_reset_config(self, ui):
        ui.apply_template("relaxed")
        assert ui.reset_config() is True
        loaded = ui.load_config()
        assert loaded["size"]["max_file_lines"] == 300  # strict preset

    def test_export_and_import_config(self, ui, tmp_path):
        ui.apply_template("strict")
        export_file = tmp_path / "rules_export.json"

        assert ui.export_config(str(export_file)) is True
        assert export_file.exists()

        # Modify export content and import back
        with open(export_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["size"]["max_file_lines"] = 777

        modified_import = tmp_path / "rules_modified.json"
        with open(modified_import, "w", encoding="utf-8") as f:
            json.dump(data, f)

        assert ui.import_config(str(modified_import)) is True
        loaded = ui.load_config()
        assert loaded["size"]["max_file_lines"] == 777

    def test_export_import_failures(self, ui, tmp_path):
        assert ui.import_config(str(tmp_path / "non_existent.json")) is False
        assert ui.export_config("/invalid/path/that/cannot/exist/out.json") is False

    def test_generate_html(self, ui):
        ui.apply_template("strict")
        html = ui.generate_html()

        assert "<!DOCTYPE html>" in html
        assert "<title>Headrace" in html
        assert "naming_functions" in html
        assert "size_max_file_lines" in html
        # Read-only preview (FA-15: the package ships no server, so the /api/* endpoints the old applyTemplate / saveConfig buttons called do not exist)
        assert "strict" in html and "300" in html
        assert "/api/" not in html
