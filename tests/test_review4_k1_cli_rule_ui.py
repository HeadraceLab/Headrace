"""Round 4, K1: rule templates and configuration (rule_ui.py).

- FA-3: writing rules.yaml does not follow symbolic links; neither does reading; exports are replaced atomically;
- FA-4: apply_template / reset_config overwrite only the settings the template covers; layers and other sections are kept;
- FA-14: every value from rules.yaml in the generated page is HTML-escaped;
- FA-15: the package has no server, so the page is a read-only preview with no buttons that request the nonexistent /api/*;
- FA-16: import_config / save_config accept only mappings; when rules.yaml is not a mapping or cannot be read, load_config reports an error, and the modifying methods return False without writing the file;
- FA-17: construction and read-only operations do not create .headrace; a missing project directory raises a clear exception.
"""
import json
import os
import sys

import pytest
import yaml

from headrace import rule_ui
from headrace.config import ConfigManager
from headrace.rule_ui import RuleUI

needs_symlinks = pytest.mark.skipif(sys.platform == "win32", reason="requires symbolic links")
USER_RULES = {
    # a forbidden name names a layer of the file (one that names none is a refusal: design K1, C03-1)
    "layers": [{"name": "views", "pattern": "app/views/**", "forbidden_dependencies": ["repositories"]},
               {"name": "repositories", "pattern": "app/repositories/**"}],
    "naming": {"functions": "camelCase", "files": "snake_case"},
    "size": {"max_file_lines": 800},
    "duplication": {"min_lines": 8},
    "test_presence": {"enabled": False},
}


def config_error():
    """Look up the exception type lazily: if the baseline lacks it, each test fails on its own instead of the whole file failing at collection"""
    return rule_ui.RuleConfigError


def rules_path(root):
    return root / ".headrace" / "rules.yaml"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    rules_path(root).write_text(yaml.safe_dump(USER_RULES), encoding="utf-8")
    return root


def saved(root):
    return yaml.safe_load(rules_path(root).read_text(encoding="utf-8"))


# ---------- FA-4: only the settings the template covers are overwritten ----------

@pytest.mark.parametrize("action", ["apply_strict", "reset", "apply_python_standard"])
def test_templates_keep_the_other_sections(project, action):
    ui = RuleUI(str(project))
    if action == "reset":
        assert ui.reset_config() is True
    else:
        assert ui.apply_template(action.split("_", 1)[1]) is True
    after = saved(project)
    for key in ("layers", "duplication", "test_presence"):
        assert after[key] == USER_RULES[key], key
    assert after["naming"]["files"] == "snake_case"  # sub-settings not in the template are kept
    if action == "apply_python_standard":
        assert after["naming"]["functions"] == "snake_case"  # the values set by the template take effect
    else:  # the preset strict holds its three limits and no naming style (the designer's answer 4.5 of 2026-11-29)
        assert after["naming"]["functions"] == "camelCase" and after["size"]["max_file_lines"] == 300
    assert ConfigManager(project).get_layers_config()[0]["pattern"] == "app/views/**"


def test_template_sets_its_own_values(project):
    ui = RuleUI(str(project))
    assert ui.apply_template("strict")
    assert saved(project)["size"]["max_file_lines"] == 300
    assert ui.apply_template("python_standard")  # only naming: size keeps its previous value
    assert saved(project)["size"]["max_file_lines"] == 300


def test_updating_a_project_without_rules_does_not_change_the_templates(tmp_path):
    before = json.dumps([t.config for t in RuleUI.TEMPLATES], sort_keys=True)
    ui = RuleUI(str(tmp_path))
    assert ui.update_config({"size": {"max_file_lines": 450}, "naming": {"functions": "camelCase"}})
    assert ui.apply_template("relaxed")
    loaded = ui.load_config()
    loaded["size"]["max_file_lines"] = 1
    ui.get_template_config("strict")["size"]["max_file_lines"] = 2
    assert json.dumps([t.config for t in RuleUI.TEMPLATES], sort_keys=True) == before
    assert RuleUI.TEMPLATES[0].config["size"]["max_file_lines"] == 300


# ---------- FA-16: type validation ----------

@pytest.mark.parametrize("payload", ["[1, 2, 3]", '"text"', "null", "3"])
def test_import_rejects_non_mapping(tmp_path, payload):
    root = tmp_path / "p"
    root.mkdir()
    source = tmp_path / "bad.json"
    source.write_text(payload, encoding="utf-8")
    assert RuleUI(str(root)).import_config(str(source)) is False
    assert not (root / ".headrace").exists()


@pytest.mark.parametrize("config", [[1, 2], "text", None, {"size": object()}])
def test_save_rejects_non_mapping_and_unserialisable(project, config):
    before = rules_path(project).read_bytes()
    assert RuleUI(str(project)).save_config(config) is False
    assert rules_path(project).read_bytes() == before


@pytest.mark.parametrize("content", ["- 1\n- 2\n", "size: [unclosed\n", "just text\n", b"\xff\xfe: 1\n"])
def test_unusable_rules_file_is_reported_and_never_overwritten(project, content):
    if isinstance(content, bytes):
        rules_path(project).write_bytes(content)
    else:
        rules_path(project).write_text(content, encoding="utf-8")
    before = rules_path(project).read_bytes()
    ui = RuleUI(str(project))
    with pytest.raises(config_error()) as info:
        ui.load_config()
    assert "rules.yaml" in str(info.value) and str(project) not in str(info.value)
    assert ui.update_config({"size": {"max_file_lines": 1}}) is False
    assert ui.apply_template("strict") is False
    assert ui.reset_config() is False
    assert ui.export_config(str(project / "out.json")) is False
    with pytest.raises(config_error()):
        ui.generate_html()
    assert rules_path(project).read_bytes() == before


def test_empty_rules_file_counts_as_empty_mapping(project):
    rules_path(project).write_text("", encoding="utf-8")
    ui = RuleUI(str(project))
    assert ui.load_config() == {}
    assert ui.update_config({"size": {"max_file_lines": 10}}) is True
    assert saved(project) == {"size": {"max_file_lines": 10}}


# ---------- FA-3: symbolic links are not followed ----------

@needs_symlinks
@pytest.mark.parametrize("operation", ["apply_template", "save_config", "import_config", "update_config"])
def test_symlinked_rules_file_is_not_followed(tmp_path, operation):
    outside = tmp_path / "outside_rules.yaml"
    outside.write_text("keep: me\n", encoding="utf-8")
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    os.symlink(outside, rules_path(root))
    source = tmp_path / "in.json"
    source.write_text('{"size": {"max_file_lines": 5}}', encoding="utf-8")
    ui = RuleUI(str(root))
    if operation == "apply_template":
        ui.apply_template("strict")
    elif operation == "save_config":
        ui.save_config({"size": {"max_file_lines": 5}})
    elif operation == "import_config":
        ui.import_config(str(source))
    else:
        ui.update_config({"size": {"max_file_lines": 5}})
    assert outside.read_text(encoding="utf-8") == "keep: me\n"


@needs_symlinks
def test_symlinked_rules_file_is_not_read(tmp_path):
    outside = tmp_path / "secret.yaml"
    outside.write_text("size:\n  max_file_lines: 4242\n", encoding="utf-8")
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    os.symlink(outside, rules_path(root))
    with pytest.raises(config_error()):
        RuleUI(str(root)).load_config()


@needs_symlinks
def test_symlinked_guard_directory_is_not_followed(tmp_path):
    outside = tmp_path / "outside_dir"
    outside.mkdir()
    root = tmp_path / "proj"
    root.mkdir()
    os.symlink(outside, root / ".headrace")
    assert RuleUI(str(root)).save_config({"size": {}}) is False
    assert list(outside.iterdir()) == []


@needs_symlinks
def test_export_replaces_a_symlink_instead_of_writing_through_it(project, tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("keep", encoding="utf-8")
    link = tmp_path / "export.json"
    os.symlink(victim, link)
    assert RuleUI(str(project)).export_config(str(link)) is True
    assert victim.read_text(encoding="utf-8") == "keep"
    assert not link.is_symlink()
    assert json.loads(link.read_text(encoding="utf-8"))["layers"] == USER_RULES["layers"]


# ---------- FA-14 / FA-15: escaping and read-only preview ----------

INJECTION = '"><script>alert(1)</script><input value="'


@pytest.mark.parametrize("section, key", [("size", "max_file_lines"), ("size", "max_class_methods"),
                                          ("naming", "functions"), ("naming", "classes")])
def test_generated_page_escapes_config_values(project, section, key):
    rules = dict(USER_RULES)
    rules[section] = dict(rules.get(section, {}), **{key: INJECTION})
    rules_path(project).write_text(yaml.safe_dump(rules), encoding="utf-8")
    page = RuleUI(str(project)).generate_html()
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_generated_page_is_a_read_only_preview(project):
    page = RuleUI(str(project)).generate_html()
    assert "/api/" not in page and "fetch(" not in page and "<script" not in page.lower()
    assert "<button" not in page.lower() and "onclick" not in page.lower()
    assert "800" in page and "camelCase" in page  # shows the current settings
    for template in RuleUI.TEMPLATES:
        assert template.name in page
    doc = (rule_ui.__doc__ or "").lower()
    assert "web interface" not in doc and "web ui" not in doc


@pytest.mark.parametrize("value", [True, ["a"], {"x": 1}])
def test_generated_page_handles_non_scalar_values(project, value):
    rules = dict(USER_RULES)
    rules["size"] = {"max_file_lines": value}
    rules["naming"] = value if not isinstance(value, dict) else {"functions": value}
    rules_path(project).write_text(yaml.safe_dump(rules), encoding="utf-8")
    page = RuleUI(str(project)).generate_html()
    assert "<!DOCTYPE html>" in page


# ---------- FA-17: construction writes no files ----------

def test_construction_and_reads_do_not_create_files(tmp_path):
    root = tmp_path / "empty"
    root.mkdir()
    ui = RuleUI(str(root))
    ui.get_templates()
    ui.get_template_config("strict")
    ui.load_config()
    ui.generate_html()
    assert list(root.iterdir()) == []
    assert ui.apply_template("strict") is True
    assert rules_path(root).is_file()


def test_missing_project_directory_raises_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError) as info:
        RuleUI(str(tmp_path / "missing"))
    assert "missing" in str(info.value)
    (tmp_path / "file.txt").write_text("x", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        RuleUI(str(tmp_path / "file.txt"))
    assert not (tmp_path / "missing").exists()
