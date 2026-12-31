"""An unknown key of the rules joins the notes' road (the designer's answer 7 (a) of 2026-12-08: "an unknown key joins
the road, with one exemption ... The note is one line per unknown key, in the words `rules check` already uses. Keys
that begin with `x-` or `.` are the project's own ... and are never reported ... It is output only for a project that
has such a key ... The kind of key to read is at the level the key table knows; a key in an unknown family file is the
existing case"), and suggest_refactoring says where the notes are (7 (b)).

The words are rules check's by construction (the lead's ruling: the notes are collected by running rules check's own
key lints, filtered to the unknown-key findings, once per load); the derived test below holds that every unknown-key
finding of rules check is a note of a check result, once, and nothing else of that class is."""
import inspect
import json
import os
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.cli_rules import lint_rules

API_MD = Path(__file__).resolve().parents[1] / "docs" / "API.md"
UNKNOWN = ("unknown key '", "unknown top-level key '")

# Every level the key table knows, a misspelt key at each (and the project's own keys beside them)
RULES = """\
forbiden_packages: [os]
x-note: mine
.anchor: &three 3
size:
  max_file_line: 10
  x-size: 1
duplication:
  content:
    min_line: 5
layers:
  - name: a
    pattern: "src/**"
    forbidden_dependencies: [b]
    colour: red
    x-layer: 1
    allowed_dependencies:
      - {from: src/one.py, to: b, reason: kept, why: x, x-why: 1}
  - name: b
    pattern: "lib/**"
    forbidden_dependencies: []
forbidden_patterns:
  custom:
    - {id: no-eval, regex: "eval\\\\(", mesage: x}
exemptions:
  - {pattern: src/one.py, reason: r, chek: size, x-own: 1}
languages:
  go:
    size:
      max_function_line: 3
      .own: 1
r:
  x-r: 1
"""
TOP_OVERRIDES = "overrides:\n  - {pattern: \"src/**\", max_file_lines: 30, bogus: 1, x-o: 1}\n"
SIZE_OVERRIDES = "  overrides:\n    - {pattern: \"src/**\", max_file_lines: 30, bogs: 1, .o: 1}\n"
FAMILY = "forbiden: 1\nx-family: 1\nsize:\n  max_file_line: 2\n"
ENFORCEMENT = {"enforcment": {}, "x-tool": 1, "enforcement": {"rule": [], ".own": 1, "rules": [
    {"name": "strict", "action": "pre_write", "threshold": 50, "threshhold": 1, "x-own": 1}]}}


def _project(root: Path, rules: str = RULES, family: str = FAMILY, enforcement=ENFORCEMENT, unknown_family=None):
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    if family is not None:
        (root / ".headrace" / "rules.go.yaml").write_text(family, encoding="utf-8")
    if unknown_family is not None:
        (root / ".headrace" / "rules.zzz.yaml").write_text(unknown_family, encoding="utf-8")
    if enforcement is not None:
        (root / ".headrace" / "enforcement.json").write_text(json.dumps(enforcement), encoding="utf-8")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src").mkdir()
    (root / "lib").mkdir()
    for name in ("src/one.py", "src/other.py", "lib/b.py"):
        (root / name).write_text("x = 1\n", encoding="utf-8")
    return root


def _notes(root, name: str = "src/other.py"):
    return list(Headrace(str(root)).check_file(name).skipped_checks)


def _unknown_findings(root):
    return [f["message"] for f in lint_rules(root) if f["message"].startswith(UNKNOWN)]


@pytest.mark.parametrize("rules", [RULES + TOP_OVERRIDES, RULES.replace("  x-size: 1\n", "  x-size: 1\n" + SIZE_OVERRIDES)],
                         ids=["the top-level overrides", "size.overrides"])
def test_every_unknown_key_rules_check_names_is_a_note_once_in_its_words(tmp_path, rules):
    root = _project(tmp_path / "p", rules)
    findings, notes = _unknown_findings(root), _notes(root)
    assert len(findings) >= 12, findings  # every level of the fixture is linted
    assert [note for note in notes if note.startswith(UNKNOWN)] == list(dict.fromkeys(findings)), (findings, notes)
    for misspelt in ("forbiden_packages", "max_file_line", "min_line", "colour", "why", "mesage", "chek",
                     "max_function_line", "forbiden", "enforcment", "rule", "threshhold"):
        assert any(f"'{misspelt}'" in note for note in notes), misspelt
    assert ("bogus" in str(notes)) or ("bogs" in str(notes))


def test_a_misspelt_gate_key_is_said_in_check_s_result(tmp_path):
    root = _project(tmp_path / "p", "size:\n  max_file_lines: 300\n", None,
                    {"enforcement": {"rules": [{"name": "s", "action": "pre_write", "threshold": 50,
                                                "blocking": True, "blokcing": False}]}})
    said = "unknown key 'blokcing' in enforcement rule 1 's' of .headrace/enforcement.json has no effect"
    assert said in _unknown_findings(root)
    assert _notes(root).count(said) == 1
    assert said in Headrace(str(root)).check_new_code("src/other.py", "x = 1\n").skipped_checks


OWN_EVERYWHERE = """\
'{own}': 1
size:
  max_file_lines: 300
  '{own}': 1
  overrides:
    - {{pattern: "lib/**", max_file_lines: 30, '{own}': 1}}
duplication:
  content:
    '{own}': 1
layers:
  - name: a
    pattern: "src/**"
    forbidden_dependencies: [b]
    '{own}': 1
    allowed_dependencies:
      - {{from: src/one.py, to: b, reason: kept, '{own}': 1}}
  - name: b
    pattern: "lib/**"
    forbidden_dependencies: []
forbidden_patterns:
  custom:
    - {{id: no-eval, regex: "eval\\\\(", '{own}': 1}}
exemptions:
  - {{pattern: src/one.py, reason: r, '{own}': 1}}
languages:
  go:
    '{own}': 1
    size:
      '{own}': 1
r:
  '{own}': 1
"""


@pytest.mark.parametrize("own", ["x-anything", ".anchor", "x-", "."])
@pytest.mark.parametrize("overrides", ["", "overrides:\n  - {{pattern: \"src/**\", max_file_lines: 30, '{own}': 1}}\n"],
                         ids=["size.overrides", "the top-level overrides"])
def test_the_project_s_own_keys_are_never_reported(tmp_path, own, overrides):
    rules = (OWN_EVERYWHERE + overrides).format(own=own)
    root = _project(tmp_path / "p", rules, f"'{own}': 1\nsize:\n  '{own}': 1\n",
                    {own: 1, "enforcement": {own: 1, "rules": [{"name": "s", "action": "pre_write", "threshold": 50,
                                                                own: 1}]}})
    assert not [f for f in lint_rules(root) if f"'{own}'" in f["message"] or f"r.{own} " in f["message"]]
    assert not [note for note in _notes(root) if f"'{own}'" in note or f"r.{own} " in note]


def test_a_project_with_no_unknown_key_has_no_such_note(tmp_path):
    root = _project(tmp_path / "p", "x-mine: 1\nsize:\n  max_file_lines: 300\n", None, None)
    bare = _project(tmp_path / "q", "size:\n  max_file_lines: 300\n", None, None)
    assert _notes(root) == _notes(bare)
    assert not [note for note in _notes(root) if note.startswith(UNKNOWN)]


def test_a_key_in_an_unknown_family_file_is_the_existing_case(tmp_path):
    root = _project(tmp_path / "p", "size:\n  max_file_lines: 300\n", None, None, unknown_family="forbiden: 1\n")
    notes = _notes(root)
    assert any(note.startswith("rules file .headrace/rules.zzz.yaml is not named for a language family") for note in notes)
    assert not [note for note in notes if note.startswith(UNKNOWN)], notes


def test_the_notes_are_collected_once_per_load(tmp_path, monkeypatch):
    import headrace.guard as guard_module
    calls = []
    original = guard_module.unknown_key_notes
    monkeypatch.setattr(guard_module, "unknown_key_notes", lambda manager: (calls.append(1), original(manager))[1])
    guard = Headrace(str(_project(tmp_path / "p", "forbiden_packages: [os]\n", None, None)))
    for _ in range(3):
        assert list(guard.check_file("src/other.py").skipped_checks).count(
            "unknown top-level key 'forbiden_packages' in .headrace/rules.yaml has no effect") == 1
    guard.skipped_checks("src/other.py", "x = 1\n")
    assert len(calls) == 1


def test_suggest_refactoring_s_docstring_and_api_paragraph_say_where_the_notes_are():
    doc = inspect.getdoc(Headrace.suggest_refactoring)
    assert "Headrace.not_read_notes" in doc, doc
    row = next(line for line in API_MD.read_text(encoding="utf-8").splitlines()
               if line.startswith("| `suggest_refactoring() -> List[Dict]` |"))
    assert "the notes of the rules' settings that are not read are on `Headrace.not_read_notes`" in row


def test_only_the_unknown_key_findings_of_rules_check_join(tmp_path):
    root = _project(tmp_path / "p", "forbiden_packages: [os]\nenforcement:\n  rules: []\n", None,
                    {"enforcement": {"rules": [{"name": "s", "action": "pre_write", "threshold": 50}]}})
    no_effect = [f["message"] for f in lint_rules(root) if "section of .headrace/rules.yaml has no effect" in f["message"]]
    assert no_effect, lint_rules(root)  # a warning of the same lint that is not an unknown key
    notes = _notes(root)
    assert "unknown top-level key 'forbiden_packages' in .headrace/rules.yaml has no effect" in notes
    assert not [note for note in notes if note in no_effect], notes


def test_rules_in_memory_read_no_file_s_unknown_keys(tmp_path):
    from headrace.config import rules_in_memory
    root = _project(tmp_path / "p", "forbiden_packages: [os]\n", None, None)
    with rules_in_memory({"size": {"max_file_lines": 300}}):
        notes = _notes(root)
    assert not [note for note in notes if note.startswith(UNKNOWN)], notes


# The fix round (the look's H1, H2, M1, M2 and L1; the lead's rulings of 2026-12-09). The rule: where the keys of a
# mapping are Headrace's own words, a key that begins with x- or . is not read, not reported (no warning of rules check,
# no note, admitted by the schema) and leaves the rest of the mapping read as without it; where they are the project's
# names, every key is data. One own key at every row of the first kind, each named apart so that a report of it in any
# wording is found ("planted")
OWN_EVERY_ROW = """\
'{own}': 1
size:
  max_file_lines: 300
  '{own}': 1
  severity: {{file: error, '{own}': warning}}
  overrides:
    - {{pattern: "lib/**", max_file_lines: 30, '{own}': 1, severity: {{function: error, '{own}': info}}}}
duplication:
  content:
    '{own}': 1
layers:
  - name: a
    pattern: "src/**"
    forbidden_dependencies: [b]
    '{own}': 1
    allowed_dependencies:
      - {{from: src/one.py, to: b, reason: kept, '{own}': 1}}
  - name: b
    pattern: "lib/**"
    forbidden_dependencies: []
forbidden_patterns:
  custom:
    - {{id: no-eval, regex: "eval\\\\(", message: no eval, '{own}': 1}}
exemptions:
  - {{pattern: src/one.py, reason: r, '{own}': 1}}
languages:
  '{own}': {{size: {{max_file_lines: 3}}}}
  go:
    '{own}': 1
    size:
      '{own}': 1
      severity: {{class: error, '{own}': 1}}
r:
  '{own}': 1
  implicit_globals: {{enabled: true, '{own}': 1}}
  artifacts: {{allowed: [a.rds], '{own}': 1}}
  require: {{renv_lock: true, '{own}': 1}}
  top_level: [{{paths: [R/a.R], '{own}': 1}}]
  side_effects: [{{paths: [R/a.R], '{own}': 1}}]
"""
OWN_FAMILY = """\
'{own}': 1
size:
  '{own}': 1
naming:
  ignore: {{append: [Foo], '{own}': 1}}
forbidden_patterns:
  custom:
    - {{id: no-eval, enabled: false, '{own}': 1}}
"""


def _own_project(root: Path, own: str) -> Path:
    enforcement = {own: 1, "safe_write": {own: 1, "allow_extensions": [".txt"]}, "enforcement": {
        own: 1, "rules": [{"name": "s", "check_type": "pre-write", "threshold": 50, own: 1}]}}
    _project(root, OWN_EVERY_ROW.format(own=own), None, enforcement)
    (root / ".headrace" / "rules.python.yaml").write_text(OWN_FAMILY.format(own=own), encoding="utf-8")
    (root / "R").mkdir()
    (root / "R" / "a.R").write_text("x <- 1\n", encoding="utf-8")
    return root


@pytest.mark.parametrize("own", ["x-planted", ".planted"])
def test_an_own_key_at_every_row_of_headrace_s_words_is_not_reported_and_the_rest_is_read(tmp_path, own):
    root = _own_project(tmp_path / "p", own)
    assert not [f["message"] for f in lint_rules(root) if "planted" in f["message"]]
    guard = Headrace(str(root))
    assert not [note for note in guard.check_file("src/other.py").skipped_checks if "planted" in note]
    config = guard._config_manager.config
    assert sorted(config["languages"]) == ["go", "python"]  # the own key of languages is no family, and not said
    assert config["size"]["severity"] == {"file": "error"}
    assert config["size"]["overrides"][0].get("severity") == {"function": "error"}
    assert config["languages"]["go"]["size"]["severity"] == {"class": "error"}
    python = config["languages"]["python"]
    assert "Foo" in str(python.get("naming", {}).get("ignore"))  # the append form still appends
    custom = python.get("forbidden_patterns", {}).get("custom", [])
    assert [entry["enabled"] for entry in custom if entry["id"] == "no-eval"] == [False]  # still a switch
    r = config["r"]
    assert r["implicit_globals"]["enabled"] is True and r["artifacts"]["allowed"] == ["a.rds"]
    assert r["require"]["renv_lock"] is True
    assert [entry["paths"] for entry in r["top_level"] + r["side_effects"]] == [["R/a.R"], ["R/a.R"]]


@pytest.mark.parametrize("own", ["x-planted", ".planted"])
def test_the_schemas_admit_the_own_keys_at_every_row(tmp_path, own):
    import yaml
    from conformance.schema_subset import errors
    from headrace.config_schema import enforcement_schema, family_schema, rules_schema
    root = _own_project(tmp_path / "p", own)
    for schema, name, parse in ((rules_schema(), "rules.yaml", yaml.safe_load),
                                (family_schema("python"), "rules.python.yaml", yaml.safe_load),
                                (enforcement_schema(), "enforcement.json", json.loads)):
        assert errors(schema, parse((root / ".headrace" / name).read_text(encoding="utf-8"))) == [], name


def _closed_objects(node):
    """Every object of a schema that refuses some keys: one with additionalProperties false, or with propertyNames"""
    if isinstance(node, dict):
        if node.get("additionalProperties") is False or "propertyNames" in node:
            yield node
        for value in node.values():
            yield from _closed_objects(value)
    elif isinstance(node, list):
        for value in node:
            yield from _closed_objects(value)


def test_the_schema_s_pattern_is_the_predicate_and_every_closed_object_admits_it():
    import re
    from headrace.config_own_keys import own_key
    from headrace.config_schema import copies, schema_of
    from headrace.config_schema_kinds import OWN_KEYS
    [pattern] = OWN_KEYS
    for name, own in (("x-", True), ("x-a", True), (".", True), (".a", True), ("X-a", False), ("xa", False),
                      ("a.b", False), ("-x", False)):
        assert own_key(name) is own and bool(re.search(pattern, name)) is own, name
    for _, document, family in copies():
        closed = list(_closed_objects(schema_of(document, family)))
        assert closed
        for node in closed:
            if "propertyNames" in node:
                assert {"pattern": pattern} in node["propertyNames"]["anyOf"], node
            else:
                assert node["patternProperties"] == OWN_KEYS, node


@pytest.mark.parametrize("key, shown", [("X-upper", "X-upper"), ("1", "1"), ("null", "None"),
                                        ("max-x-lines", "max-x-lines"), ("size.max_file_line", "size.max_file_line"),
                                        ("a.b", "a.b")])
def test_a_key_that_does_not_begin_with_x_dash_or_a_dot_is_reported(tmp_path, key, shown):
    root = _project(tmp_path / "p", f"{key}: 1\nsize:\n  max_file_lines: 300\n", None, None)
    said = f"unknown top-level key '{shown}' in .headrace/rules.yaml has no effect"
    assert said in _unknown_findings(root)
    assert _notes(root).count(said) == 1


def test_a_rules_file_at_another_place_in_the_project_is_named_by_its_path_in_every_entry_s_note(tmp_path):
    root = _project(tmp_path / "p", "size:\n  max_file_lines: 300\n", None, None)
    (root / "conf").mkdir()
    (root / "conf" / "custom.yaml").write_text(
        RULES + TOP_OVERRIDES.replace("bogus", "bogos") + "  - {pattern: \"lib/**\", max_file_lines: 30, bogus: 1}\n",
        encoding="utf-8")
    config = str(root / "conf" / "custom.yaml")
    findings = [f["message"] for f in lint_rules(root, config) if f["message"].startswith(UNKNOWN)]
    notes = [note for note in Headrace(str(root), config).check_file("src/other.py").skipped_checks
             if note.startswith(UNKNOWN)]
    assert notes == list(dict.fromkeys(findings))
    for key in ("bogos", "bogus", "why", "forbiden_packages"):
        assert [note for note in notes if f"'{key}'" in note and "conf/custom.yaml" in note], (key, notes)
    assert not [note for note in notes if ".headrace/rules.yaml" in note], notes


def test_a_misspelt_gate_key_of_a_project_with_only_enforcement_json_is_said(tmp_path):
    root = _project(tmp_path / "p", "", None, {"enforcement": {"rules": [
        {"name": "s", "check_type": "pre-write", "threshold": 50, "blokcing": False}]}})
    (root / ".headrace" / "rules.yaml").unlink()
    said = "unknown key 'blokcing' in enforcement rule 1 's' of .headrace/enforcement.json has no effect"
    assert said in _unknown_findings(root)
    assert _notes(root).count(said) == 1


def _outside(tmp_path):
    root = _project(tmp_path / "p", "size:\n  max_file_lines: 300\n", None, None)
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared" / "outside.yaml").write_text("forbiden_packages: [os]\nsize:\n  max_file_line: 1\n",
                                                      encoding="utf-8")
    return root


@pytest.mark.parametrize("given", ["absolute", "relative"])
def test_a_rules_file_outside_the_project_is_the_rules_file_in_a_note_and_its_path_in_rules_check(tmp_path, given,
                                                                                                    monkeypatch):
    import subprocess
    import sys
    root = _outside(tmp_path)
    config = str(tmp_path / "shared" / "outside.yaml") if given == "absolute" else "../shared/outside.yaml"
    expected = ["unknown top-level key 'forbiden_packages' in the rules file has no effect",
                "unknown key 'max_file_line' in the size section of the rules file has no effect"]
    run = subprocess.run([sys.executable, "-m", "headrace", "check", "src/other.py", "--config", config, "--format",
                          "json"], cwd=root, capture_output=True, text=True, check=False,
                         env={**os.environ, "PYTHONPATH": str(API_MD.parents[1] / "src")})
    notes = json.loads(run.stdout)["skipped_checks"]
    assert [note for note in notes if note.startswith(UNKNOWN)] == expected, notes
    assert not [note for note in notes if str(tmp_path) in note or "outside.yaml" in note], notes
    from headrace import mcp_server
    from headrace.tools.check_tools import CheckFileTool
    monkeypatch.setenv("HEADRACE_CONFIG", config)
    monkeypatch.chdir(root)
    tool = CheckFileTool()
    import io
    saved, buffer = sys.stdout, io.StringIO()
    sys.stdout = buffer
    try:
        mcp_server._handle_tool_call(1, {"name": tool.get_name(), "arguments": {"file_path": "src/other.py"}},
                                     mcp_server._guard_at(str(root)), {tool.get_name(): tool})
    finally:
        sys.stdout = saved
    answer = json.loads(buffer.getvalue())["result"]["content"][0]["text"]
    for note in expected:
        assert note in answer
    assert "outside.yaml has no effect" not in answer
    lines = [f["message"] for f in lint_rules(root, config) if f["message"].startswith(UNKNOWN)]
    assert lines and all("outside.yaml" in line for line in lines), lines  # rules check's own line keeps its path


def test_a_key_that_is_the_project_s_name_stays_data(tmp_path):
    """The second kind: where the values are the project's names (a layer's name, a path, a package), an x- or .
    name is data, read as any other"""
    rules = ("layers:\n  - {name: x-api, pattern: \"src/**\", forbidden_dependencies: [.lib]}\n"
             "  - {name: .lib, pattern: \"lib/**\", forbidden_dependencies: []}\n"
             "exemptions:\n  - {pattern: .github/**, reason: ci}\n")
    root = _project(tmp_path / "p", rules, None, None)
    (root / "src" / "one.py").write_text("import lib.b\n", encoding="utf-8")
    (root / ".github").mkdir()
    (root / ".github" / "x.py").write_text("x = 1\n", encoding="utf-8")
    guard = Headrace(str(root))
    assert [layer["name"] for layer in guard._config_manager.config["layers"]] == ["x-api", ".lib"]
    assert [entry["pattern"] for entry in guard._config_manager.get_exemptions()] == [".github/**"]
    found = [v for v in guard.check_file("src/one.py").violations if "lib" in str(getattr(v, "message", v))]
    assert found, guard.check_file("src/one.py").violations


def test_the_notes_lint_the_files_as_the_load_parsed_them(tmp_path, monkeypatch):
    """The look's L2: the collector reads no rules file or family file a second time (the load's parse is used)"""
    import headrace.config_lint as config_lint
    root = _project(tmp_path / "p", RULES.replace("r:\n  x-r: 1\n", "enforcement:\n  rules: []\n"), FAMILY, None)
    parsed = []
    original = config_lint._parse_yaml
    monkeypatch.setattr(config_lint, "_parse_yaml", lambda text: (parsed.append(1), original(text))[1])
    notes = list(Headrace(str(root)).check_file("src/other.py").skipped_checks)
    assert "unknown top-level key 'forbiden' in .headrace/rules.go.yaml has no effect" in notes
    assert "unknown key 'max_file_line' in the size section of .headrace/rules.yaml has no effect" in notes
    assert parsed == []
