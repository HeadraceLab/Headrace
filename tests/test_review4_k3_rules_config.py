"""Round 4, K3: reading the rules file and the enforcement layer configuration.

- FB-14: when a section of the rules file has the wrong type, warn and fall back to the default instead of letting Headrace construction or checks raise;
- FB-15: when the rules file cannot be read, fails to parse, or its top level is not a mapping, so the default rules are used, loaded_from is None and the default layers are not reported as "unmatched";
- Round-3 leftover: no hang when rules.yaml, enforcement.json or --config point to a named pipe;
- FC-20 / FC-21 / FC-22: direct tests for three branches: top level not a mapping, --config missing, and a non-blocking pre_write_check.
"""
import copy
import json
import logging
import os
import sys
import threading

import pytest

from _size_limits import CLASS, FILE, FUNCTION, limit
from headrace import Headrace, cli
from headrace.config import ConfigManager
from headrace.enforcement import EnforcementLayer

DEFAULT = ConfigManager.DEFAULT_CONFIG
VIEW_CODE = "from src.repositories.repo import load\n\n\ndef BadName():\n    return load()\n"


def _project(root, rules=None, enforcement=None):
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "views" / "page.py").write_text(VIEW_CODE, encoding="utf-8")
    (root / "src" / "repositories").mkdir(parents=True)
    (root / "src" / "repositories" / "repo.py").write_text("def load():\n    return 1\n", encoding="utf-8")
    if rules is not None or enforcement is not None:
        (root / ".headrace").mkdir()
    if rules is not None:
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    if enforcement is not None:
        text = enforcement if isinstance(enforcement, str) else json.dumps(enforcement)
        (root / ".headrace" / "enforcement.json").write_text(text, encoding="utf-8")
    return root


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def _exercise(guard):
    """Every entry point works (nothing raises)"""
    result = guard.check_file("src/views/page.py")
    guard.check_new_code("src/views/new.py", "def ok():\n    return 1\n")
    guard.check_naming("def BadName():\n    pass\n", "src/views/page.py")
    guard.suggest_refactoring()
    guard.get_dependency_report()
    guard.visualize("dependencies")
    guard.visualize("cycles")
    guard.generate_rules()
    return result


# ---------- FB-14: type validation for each section ----------

BAD_SECTIONS = {
    "naming_list": "naming: [a, b]\n",
    "naming_str": "naming: snake_case\n",
    "layers_dict": "layers: {name: x}\n",
    "layers_str": "layers: views\n",
    "layers_items_str": "layers: [views, services]\n",
    "layer_missing_name": "layers:\n  - pattern: 'src/**'\n",
    "layer_name_not_str": "layers:\n  - name: [a]\n    pattern: 'src/**'\n",
    "layer_pattern_dict": "layers:\n  - name: views\n    pattern: {a: 1}\n",
    "size_list": "size: [1, 2]\n",
    "size_str": "size: big\n",
    "size_str_values": "size:\n  max_file_lines: 'many'\n  max_function_lines: null\n",
    "size_negative": "size:\n  max_file_lines: -5\n  max_class_methods: true\n",
    "naming_functions_int": "naming:\n  functions: 5\n  classes: null\n",
    "naming_ignore_int": "naming:\n  ignore: 5\n",
    "naming_ignore_dict": "naming:\n  ignore: {a: 1}\n",
    "duplication_list": "duplication: [1]\n",
    "duplication_values": "duplication:\n  enabled: 'no'\n  severity: critical\n",
    "test_coverage_str": "test_presence: off\n",
    "forbidden_int": "layers:\n  - name: views\n    pattern: 'src/views/**'\n    forbidden_dependencies: 5\n",
    "size_null": "size: null\n",
    "naming_null": "naming: null\n",
}


@pytest.mark.parametrize("name", sorted(BAD_SECTIONS))
def test_malformed_sections_do_not_crash(tmp_path, name, caplog):
    _project(tmp_path, BAD_SECTIONS[name])
    with caplog.at_level("WARNING", logger="headrace"):
        guard = Headrace(str(tmp_path), language="python")
        _exercise(guard)
    if not name.endswith("_null"):
        assert any("rules.yaml" in m for m in _warnings(caplog)), _warnings(caplog)


def _config(tmp_path, rules):
    _project(tmp_path, rules)
    return Headrace(str(tmp_path), language="python").config


@pytest.mark.parametrize("name", ["naming_list", "naming_str"])
def test_bad_naming_section_uses_default(tmp_path, name):
    assert _config(tmp_path, BAD_SECTIONS[name])["naming"] == DEFAULT["naming"]


def _guard(tmp_path, rules):
    _project(tmp_path, rules)
    return Headrace(str(tmp_path), language="python")


def _limits(guard):
    checker = guard.size_checker
    return checker.max_file_lines, checker.max_function_lines, checker.max_class_methods


@pytest.mark.parametrize("name", ["size_list", "size_str", "size_null"])
def test_bad_size_section_uses_default(tmp_path, name):
    guard = _guard(tmp_path, BAD_SECTIONS[name])
    assert _limits(guard) == (limit("python", FILE), limit("python", FUNCTION), limit("python", CLASS))  # Python's built-ins (design A)
    assert guard._config_manager.get_size_config() == DEFAULT["size"]


def test_bad_size_values_are_a_refusal(tmp_path):
    """A wrong limit could check less: the rules file cannot be loaded and the built-in limits apply, the good one
    written beside it too (design K1, line A1), where each wrong value fell back one by one"""
    guard = _guard(tmp_path, "size:\n  max_file_lines: 'many'\n  max_function_lines: 7\n  max_class_methods: 0\n")
    assert guard._config_manager.loaded_from is None
    assert _limits(guard) == (limit("python", FILE), limit("python", FUNCTION), limit("python", CLASS))


def test_size_values_must_be_positive_integers_not_booleans(tmp_path):
    assert _limits(_guard(tmp_path, BAD_SECTIONS["size_negative"])) == (limit("python", FILE), limit("python", FUNCTION), limit("python", CLASS))


@pytest.mark.parametrize("name", ["layers_dict", "layers_str"])
def test_layers_not_a_list_uses_default_layers(tmp_path, name):
    assert _config(tmp_path, BAD_SECTIONS[name])["layers"] == DEFAULT["layers"]


def test_malformed_layer_items_are_a_refusal(tmp_path):
    """A layer that is no mapping, has no name or a pattern of the wrong type could forbid less: the rules file cannot
    be loaded and the default layers apply (design K1, line A1), where the item was skipped"""
    rules = ("layers:\n"
             "  - views\n"
             "  - pattern: 'x/**'\n"
             "  - name: views\n    pattern: 'src/views/**'\n    forbidden_dependencies: [repositories]\n"
             "  - name: repositories\n    pattern: ['src/repositories/**']\n"
             "  - name: broken\n    pattern: {a: 1}\n")
    guard = _guard(tmp_path, rules)
    assert guard._config_manager.loaded_from is None and guard.config["layers"] == DEFAULT["layers"]


def test_valid_layers_keep_working_next_to_bad_ones(tmp_path):
    rules = ("layers:\n  - 3\n"
             "  - name: views\n    pattern: 'src/views/**'\n    forbidden_dependencies: [repositories]\n"
             "  - name: repositories\n    pattern: 'src/repositories/**'\n")
    _project(tmp_path, rules)
    result = Headrace(str(tmp_path), language="python").check_file("src/views/page.py")
    assert any(v.type == "dependency" for v in result.violations)


def test_forbidden_dependencies_as_string_is_a_list_of_names(tmp_path):
    """A string is treated as comma-separated layer names, without substring matching ('repositories_v2' does not match 'repositories')"""
    rules = ("layers:\n  - name: views\n    pattern: 'src/views/**'\n    forbidden_dependencies: repositories\n"
             "  - name: repositories\n    pattern: 'src/repositories/**'\n")
    config = _config(tmp_path, rules)
    assert config["layers"][0]["forbidden_dependencies"] == ["repositories"]
    result = Headrace(str(tmp_path), language="python").check_file("src/views/page.py")
    assert any(v.type == "dependency" for v in result.violations)


def test_forbidden_string_does_not_match_substrings(tmp_path):
    # repositories_v2 is a layer of the file (a forbidden name that names no layer is a refusal: design K1, line A1)
    rules = ("layers:\n  - name: views\n    pattern: 'src/views/**'\n    forbidden_dependencies: repositories_v2\n"
             "  - name: repositories\n    pattern: 'src/repositories/**'\n"
             "  - name: repositories_v2\n    pattern: 'src/repositories_v2/**'\n")
    _project(tmp_path, rules)
    result = Headrace(str(tmp_path), language="python").check_file("src/views/page.py")
    assert not any(v.type == "dependency" for v in result.violations)


def test_bad_forbidden_dependencies_type_is_a_refusal(tmp_path):
    """An empty list would forbid nothing: the rules file cannot be loaded and the default layers apply (design K1, line
    A1), where the layer forbade nothing"""
    guard = _guard(tmp_path, BAD_SECTIONS["forbidden_int"])
    assert guard._config_manager.loaded_from is None and guard.config["layers"] == DEFAULT["layers"]


def test_bad_naming_values_are_a_refusal(tmp_path):
    """A wrong style could check less: the rules file cannot be loaded and the built-in styles apply (design K1, line
    A1), where each wrong value fell back per key; null alone, which means "do not check", is kept"""
    guard = _guard(tmp_path, BAD_SECTIONS["naming_functions_int"])
    assert guard._config_manager.loaded_from is None
    assert guard.naming_checker.config["functions"] == "snake_case"
    names = [v.message for v in guard.check_naming("def BadName():\n    pass\n", "src/views/page.py")]
    assert any("BadName" in m for m in names)
    assert _guard(tmp_path / "null", "naming:\n  classes: null\n").naming_checker.config["classes"] is None


@pytest.mark.parametrize("name", ["naming_ignore_int", "naming_ignore_dict"])
def test_bad_naming_ignore_is_dropped(tmp_path, name):
    assert "ignore" not in _config(tmp_path, BAD_SECTIONS[name])["naming"]


def test_naming_ignore_list_keeps_only_strings(tmp_path):
    naming = _config(tmp_path, "naming:\n  ignore: [legacyFunc, {a: 1}, BadName]\n")["naming"]
    assert naming["ignore"] == ["legacyFunc", "BadName"]


def test_bad_duplication_and_coverage_sections_are_a_refusal(tmp_path):
    """A wrong level, or a section of the wrong shape that holds one, could check less: the rules file cannot be
    loaded and the defaults apply (design K1, line A1), where the sections were emptied"""
    for name, rules in (("duplication", "duplication:\n  enabled: 'no'\n  severity: critical\n"),
                        ("test_presence", "test_presence: off\n")):
        guard = _guard(tmp_path / name, rules)
        assert guard._config_manager.loaded_from is None
        assert guard.config.get(name) == DEFAULT.get(name), name


def test_valid_custom_sections_are_kept(tmp_path):
    rules = ("naming:\n  functions: camelCase\n  ignore: legacyFunc\n"
             "size:\n  max_file_lines: 9\n"
             "duplication:\n  enabled: false\n  severity: error\n"
             "test_presence:\n  enabled: false\n")
    config = _config(tmp_path, rules)
    assert config["naming"] == {"functions": "camelCase", "ignore": "legacyFunc"}
    assert config["size"] == {"max_file_lines": 9}
    assert config["duplication"] == {"enabled": False, "severity": "error"}
    assert config["test_presence"] == {"enabled": False}


def test_server_starts_with_malformed_size(tmp_path, monkeypatch):
    """FB-14 check: with size: [1, 2], creating a Headrace instance in the MCP server no longer raises"""
    from headrace import mcp_server
    _project(tmp_path, BAD_SECTIONS["size_list"])
    monkeypatch.setenv("HEADRACE_PROJECT", str(tmp_path))
    guard = mcp_server.create_guard_from_env()
    assert guard.config["size"] == DEFAULT["size"]


# ---------- FB-14: types of the enforcement.json entries ----------

def test_ignore_patterns_string_is_one_pattern(tmp_path):
    """A string is a single pattern; splitting it into characters would yield '*' and exempt every file"""
    _project(tmp_path, enforcement={"enforcement": {"ignore_patterns": "*.md"}})
    guard = Headrace(str(tmp_path), language="python")
    result = guard.check_file("src/views/page.py")
    assert result.violations, result.summary
    assert not result.summary.startswith("⏭️")


@pytest.mark.parametrize("enforcement", [
    {"enforcement": {"rules": 5}},
    {"enforcement": {"rules": [1, "x", None]}},
    {"enforcement": {"rules": [{"name": "pre_write_check", "blocking": True, "threshold": "40"}]}},
    {"enforcement": {"rules": [{"name": "pre_write_check", "blocking": True, "threshold": True}]}},
    {"enforcement": {"rules": [{"name": "pre_write_check", "blocking": True, "threshold": -1}]}},
    {"enforcement": {"ignore_patterns": 5}},
    {"enforcement": {"ignore_patterns": [None, 3]}},
    {"enforcement": []},
    [1, 2],
    "not json",
])
def test_malformed_enforcement_config_does_not_crash(tmp_path, enforcement):
    _project(tmp_path, enforcement=enforcement)
    guard = Headrace(str(tmp_path), language="python")
    result = _exercise(guard)
    assert guard._checker.go_ahead_threshold == 60
    assert result.risk_score >= 0
    layer = EnforcementLayer(str(tmp_path), guard=guard)
    assert layer.safe_write("src/views/new.py", "def ok():\n    return 1\n")["action"] in ("written", "blocked")


def test_bad_enforcement_rules_are_a_refusal_in_layer(tmp_path):
    """Enforcement layer rules: a rule that is no mapping, or a non-numeric threshold, could block less: the
    enforcement file cannot be loaded and the default rules apply (design K1, line A1; no TypeError at write time),
    where the rule was skipped or the threshold took the default 60 (brief cfg of 2026-11-23, item 2); valid rules
    take effect as usual"""
    defaults = [(r.name, r.threshold) for r in EnforcementLayer(str(_project(tmp_path / "none"))).rules]
    for name, bad in (("threshold", {"name": "x", "description": "d", "check_type": "pre-write", "threshold": "60"}),
                      ("junk", "junk")):
        rules = [bad, {"name": "y", "check_type": "pre-write", "threshold": 10, "blocking": True}]
        _project(tmp_path / name, enforcement={"enforcement": {"rules": rules}})
        layer = EnforcementLayer(str(tmp_path / name))
        assert [(r.name, r.threshold) for r in layer.rules] == defaults, name
        # the file that cannot be loaded is an error of every check: no write passes until a person repairs it
        assert layer.safe_write("src/views/new.py", "def ok():\n    return 1\n")["action"] == "blocked", name
    _project(tmp_path / "valid", enforcement={"enforcement": {"rules": [
        {"name": "y", "check_type": "pre-write", "threshold": 10, "blocking": True}]}})
    layer = EnforcementLayer(str(tmp_path / "valid"))
    assert [(r.name, r.threshold) for r in layer.rules] == [("y", 10)]
    assert layer.safe_write("src/views/new.py", "def BadName():\n    return 1\n")["action"] == "blocked"


# ---------- FB-15: when falling back to the default rules, loaded_from is None and default layers are not reported as unmatched ----------

@pytest.mark.parametrize("rules", ["layers: [\n", "- a\n- b\n", "just a string\n", "42\n", b"\xff\xfe bad"])
def test_fallback_to_defaults_clears_loaded_from(tmp_path, rules, caplog):
    (tmp_path / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    target = tmp_path / ".headrace" / "rules.yaml"
    if isinstance(rules, bytes):
        target.write_bytes(rules)
    else:
        target.write_text(rules, encoding="utf-8")
    with caplog.at_level("WARNING", logger="headrace"):
        guard = Headrace(str(tmp_path), language="python")
        guard.check_file("app.py")
    assert guard._config_manager.loaded_from is None
    assert guard.config["layers"] == DEFAULT["layers"]
    messages = _warnings(caplog)
    assert any("using the default rules" in m for m in messages), messages
    assert not any("matches none of the scanned files" in m for m in messages), messages


def test_default_layers_after_bad_layers_section_are_not_reported_unmatched(tmp_path, caplog):
    (tmp_path / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("layers: views\n", encoding="utf-8")
    with caplog.at_level("WARNING", logger="headrace"):
        guard = Headrace(str(tmp_path), language="python")
        guard.check_file("app.py")
    assert guard._config_manager.loaded_from is None  # a refusal (design K1, line A1)
    assert not any("matches none of the scanned files" in m for m in _warnings(caplog))


def test_user_layers_that_match_nothing_are_still_reported(tmp_path, caplog):
    (tmp_path / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(
        "layers:\n  - name: ghost\n    pattern: 'nowhere/**'\n", encoding="utf-8")
    with caplog.at_level("WARNING", logger="headrace"):
        Headrace(str(tmp_path), language="python").check_file("app.py")
    assert any("'ghost'" in m and "matches none of the scanned files" in m for m in _warnings(caplog))


# ---------- FC-20: top level is not a mapping ----------

@pytest.mark.parametrize("text", ["- a\n- b\n", "hello\n", "3.5\n"])
def test_top_level_not_mapping_uses_defaults(tmp_path, text, caplog):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    with caplog.at_level("WARNING", logger="headrace"):
        guard = Headrace(str(tmp_path), language="python")
    assert guard.config["layers"] == DEFAULT["layers"]
    assert guard.config["naming"] == DEFAULT["naming"]
    assert any("rules file top level should be a mapping, using the default rules: " in m for m in _warnings(caplog))


# ---------- FC-21: a missing --config falls back to the project's own rules ----------

def test_missing_config_path_falls_back_to_project_rules(tmp_path, caplog):
    _project(tmp_path, "size:\n  max_file_lines: 7\n")
    missing = tmp_path / "missing.yaml"
    with caplog.at_level("WARNING", logger="headrace"):
        guard = Headrace(str(tmp_path), config_path=str(missing), language="python")
    assert guard.config["size"]["max_file_lines"] == 7
    assert guard._config_manager.loaded_from == str(tmp_path / ".headrace" / "rules.yaml")
    assert any("specified rules file does not exist" in m for m in _warnings(caplog))


def test_cli_check_missing_config_uses_project_rules(tmp_path, monkeypatch, capsys):
    _project(tmp_path, "size:\n  max_file_lines: 3\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "src/views/page.py", "--config", "missing.yaml",
                                      "--format", "json"])
    cli.main()
    data = json.loads(capsys.readouterr().out)
    assert any(v["type"] == "size" and "3 lines" in v["message"] for v in data["violations"]), data["violations"]


# ---------- FC-22: only a blocking pre_write_check sets the go-ahead threshold ----------

@pytest.mark.parametrize("blocking,expected", [(False, 60), (True, 10)])
def test_go_ahead_threshold_only_from_blocking_rule(tmp_path, blocking, expected):
    _project(tmp_path, enforcement={"enforcement": {"rules": [
        {"name": "pre_write_check", "description": "d", "check_type": "pre-write", "threshold": 10,
         "blocking": blocking}]}})
    assert ConfigManager(tmp_path).get_go_ahead_threshold() == expected
    assert Headrace(str(tmp_path), language="python")._checker.go_ahead_threshold == expected


# ---------- Round-3 leftover: no hang when the rules file is a named pipe ----------

needs_fifo = pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="the platform does not support named pipes")


def _finishes(func, timeout=5.0):
    """Run func in a thread; return (True, result) if it finishes within timeout seconds, otherwise (False, None)."""
    box = {}

    def run():
        try:
            box["value"] = func()
        except BaseException as e:  # record it for the assertions
            box["error"] = e

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout)
    if "error" in box:
        raise box["error"]
    return not thread.is_alive(), box.get("value")


def _release(fifo):
    """Open the write end of the pipe and close it again, so a reader stuck in open() gets EOF (on failure the test itself has already gone red)"""
    try:
        fd = os.open(str(fifo), os.O_WRONLY | os.O_NONBLOCK)
        os.close(fd)
    except OSError:
        pass


@needs_fifo
def test_rules_yaml_fifo_does_not_hang(tmp_path, caplog):
    (tmp_path / ".headrace").mkdir()
    fifo = tmp_path / ".headrace" / "rules.yaml"
    os.mkfifo(str(fifo))
    try:
        with caplog.at_level("WARNING", logger="headrace"):
            done, guard = _finishes(lambda: Headrace(str(tmp_path), language="python"))
        assert done, "hung when rules.yaml is a named pipe"
        assert guard.config["layers"] == DEFAULT["layers"]
        assert guard._config_manager.loaded_from is None
        # Without enforcement.json, the enforcement layer reads the enforcement section of rules.yaml, which must not hang either
        done, layer = _finishes(lambda: EnforcementLayer(str(tmp_path)))
        assert done, "EnforcementLayer hung on the named pipe while reading rules.yaml"
        assert [r.name for r in layer.rules] == [r.name for r in EnforcementLayer.DEFAULT_RULES]
    finally:
        _release(fifo)


@needs_fifo
def test_config_path_fifo_does_not_hang(tmp_path):
    fifo = tmp_path / "custom.yaml"
    os.mkfifo(str(fifo))
    try:
        done, guard = _finishes(lambda: Headrace(str(tmp_path), config_path=str(fifo), language="python"))
        assert done, "hung when --config points to a named pipe"
        assert guard._config_manager.loaded_from is None
    finally:
        _release(fifo)


@needs_fifo
def test_enforcement_json_fifo_does_not_hang(tmp_path):
    (tmp_path / ".headrace").mkdir()
    fifo = tmp_path / ".headrace" / "enforcement.json"
    os.mkfifo(str(fifo))
    try:
        done, threshold = _finishes(lambda: ConfigManager(tmp_path).get_go_ahead_threshold())
        assert done, "get_enforcement_config hung on the named pipe"
        assert threshold == 60
        done, layer = _finishes(lambda: EnforcementLayer(str(tmp_path)))
        assert done, "EnforcementLayer._load_rules hung on the named pipe"
        assert [r.name for r in layer.rules] == [r.name for r in EnforcementLayer.DEFAULT_RULES]
    finally:
        _release(fifo)


def test_oversized_rules_file_falls_back(tmp_path, caplog):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("# " + "x" * (2 << 20) + "\n", encoding="utf-8")
    with caplog.at_level("WARNING", logger="headrace"):
        guard = Headrace(str(tmp_path), language="python")
    assert guard._config_manager.loaded_from is None
    assert any("using the default rules" in m for m in _warnings(caplog))


def test_rules_yaml_with_bom_is_read(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_bytes("﻿size:\n  max_file_lines: 11\n".encode("utf-8"))
    assert Headrace(str(tmp_path), language="python").config["size"]["max_file_lines"] == 11


def test_default_config_constant_is_not_mutated(tmp_path):
    before = copy.deepcopy(DEFAULT)
    _config(tmp_path, BAD_SECTIONS["layers_dict"])
    assert ConfigManager.DEFAULT_CONFIG == before


@pytest.mark.parametrize("threshold,expected", [(0, 0), (35.5, 35.5), ("NaN", 60), ("40", 60), (None, 60)])
def test_go_ahead_threshold_values(tmp_path, threshold, expected):
    """0 is a valid way to say "block everything"; a non-numeric threshold (including NaN) triggers a warning, and the default of 60 is used"""
    rule = {"name": "pre_write_check", "description": "d", "check_type": "pre-write", "blocking": True}
    text = json.dumps({"enforcement": {"rules": [dict(rule, threshold="__T__")]}})
    text = text.replace('"__T__"', "NaN" if threshold == "NaN" else json.dumps(threshold))
    _project(tmp_path, enforcement=text)
    assert ConfigManager(tmp_path).get_go_ahead_threshold() == expected
