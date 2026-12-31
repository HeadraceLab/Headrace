"""A switch section (duplication, test_presence, unused_imports, dependency_cycles) reads the true-or-false keys the
table gives it and no other: a name of another switch section's key written there with a value that is no boolean is
an unknown key of that section, left to rules check's unknown-key line as on main, and the file loads on every road
(finding k1a1-1 of the look at line A1: the loop asked the table for a row of a pair it does not hold and every road
ended in an internal error)."""

import ast
import json
import re
from pathlib import Path

import pytest

from conformance.entry_calls import cli, git_staged, tool
from headrace import config_keys

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"

# The nine pairs of a switch section and a name of the old loop that the section does not read
UNREAD = (("duplication", "layers"), ("duplication", "commits"), ("test_presence", "skip_common_names"),
          ("test_presence", "layers"), ("test_presence", "commits"), ("unused_imports", "skip_common_names"),
          ("unused_imports", "layers"), ("unused_imports", "commits"), ("dependency_cycles", "skip_common_names"))


def _project(root: Path, section: str, name: str) -> Path:
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(
        f"{section}:\n  enabled: true\n  {name}:\n    - name: views\n      pattern: src/views/**\n", encoding="utf-8")
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    return root


def _unknown(section, name):
    return f"unknown key '{name}' in the {section} section of .headrace/rules.yaml has no effect"


def _said(section, name):
    return f"rules file .headrace/rules.yaml: {section}.{name} should be true or false, using the default value"


def test_the_nine_pairs_are_the_ones_the_table_does_not_hold():
    for section, name in UNREAD:
        assert f"{section}.{name}" not in config_keys.KEY_PATHS


@pytest.mark.parametrize("section,name", UNREAD)
def test_rules_check_gives_main_s_two_lines_and_exits_1(tmp_path, section, name):
    """The lead's ruling of 2026-12-22 on k1a1-1: main's outputs exactly, the error and the unknown-key warning"""
    code, out = cli(_project(tmp_path, section, name), "rules", "check")
    assert "internal error" not in out and "cannot be loaded" not in out, out
    assert f"error: {_said(section, name)}" in out.splitlines(), out
    assert f"warning: {_unknown(section, name)}" in out.splitlines(), out
    assert code == 1, out


@pytest.mark.parametrize("section,name", UNREAD)
def test_check_loads_the_file_and_notes_the_unknown_key(tmp_path, section, name):
    code, out = cli(_project(tmp_path, section, name), "check", "app.py", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"]) == (0, True), answer
    assert "rules_file" not in [v["type"] for v in answer["violations"]], answer["violations"]
    assert _unknown(section, name) in answer["skipped_checks"], answer["skipped_checks"]
    assert f"{section}.{name} should be true or false, using the default value" in answer["skipped_checks"], answer


@pytest.mark.parametrize("section,name", UNREAD)
def test_the_hook_and_an_mcp_tool_load_the_file(tmp_path, section, name):
    root = _project(tmp_path, section, name)
    git_staged(root, "app.py")
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 0 and "internal error" not in out and "KeyError" not in out, out
    answer = tool(root, "pre_flight_check", {"file_path": "new.py", "code": "def other():\n    return 2\n"})
    assert answer["go_ahead"] is True, answer
    assert not [v for v in answer["violations"] if v["type"] == "rules_file"], answer


def test_a_wrong_value_of_a_switch_the_section_reads_still_refuses(tmp_path):
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text("dependency_cycles:\n  layers: 3\n", encoding="utf-8")
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    code, out = cli(root, "rules", "check")
    assert code == 1 and "dependency_cycles.layers" in out, out


# The guard: every call of config_keys.wrong hands a key the table holds. A key written as a constant is checked
# against the table as it stands; a key built from parts (an f-string) is checked by its shape, each part standing for
# any name, against the table's paths; a key in a variable cannot be known statically and is listed with its site
def _calls():
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {alias.asname or alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                 and (node.module or "").endswith("config_keys") for alias in node.names if alias.name == "wrong"}
        if path.name == "config_keys.py":
            names.add("wrong")
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in names:
                key = node.args[1] if len(node.args) > 1 else next(
                    (word.value for word in node.keywords if word.arg == "key"), None)
                yield f"{path.relative_to(SRC)}:{node.lineno}", key


def _shape(joined: ast.JoinedStr) -> str:
    return "".join(re.escape(part.value) if isinstance(part, ast.Constant) else r"[^.]+(?:\.[^.]+)*"
                   for part in joined.values)


def test_every_constant_key_handed_to_wrong_is_a_key_of_the_table():
    held = set(config_keys.KEY_PATHS) | {key.path for key in config_keys.RENAMED_ROWS}
    calls = list(_calls())
    assert len(calls) > 50, calls  # the walk found the sites
    for site, key in calls:
        if isinstance(key, ast.Constant):
            assert key.value in held, (site, key.value)
        elif isinstance(key, ast.JoinedStr):
            assert any(re.fullmatch(_shape(key), path) for path in held), (site, ast.unparse(key))


@pytest.mark.parametrize("section", config_keys.SWITCH_SECTIONS)
def test_every_switch_name_of_the_table_written_in_every_switch_section_loads(tmp_path, section):
    """What the constant check cannot see (a key built from a section's name and a name of a loop): every name the
    table gives any switch section, written with a value that is no boolean in this section, loads without an
    internal error"""
    from headrace.config import ConfigManager
    names = sorted({path.split(".")[1] for path in config_keys.KEY_PATHS
                    if path.split(".")[0] in config_keys.SWITCH_SECTIONS and path.count(".") == 1})
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(
        f"{section}:\n" + "".join(f"  {name}: [[]]\n" for name in names), encoding="utf-8")
    manager = ConfigManager(str(root))
    assert isinstance(manager.config, dict)
