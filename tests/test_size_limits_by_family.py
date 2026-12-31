"""The size limits by language family with a floating range (defragmentation, part A; the design
design-A-limits-by-language-20261212 with the lead's rulings of 2026-12-12): each family has its own built-in file,
function and class values, held in one table of the product; the built-ins are not filled into the shared level, so a
value written in the shared rules still reaches every family ("written means chosen") and a family's built-in lies
under it; a limit has a range above it (size.range_percent, default 10, reading (b)): a count within the range is an
info finding with within_range true, a count above it is the finding at its level; headrace init writes each
family's built-in values under languages (design D, which followed); the MCP size sentence names the primary family's values and points to enforcement_status where another family
the project reads has values of its own.

The table SPEC below is the specification of the built-in values (ruling 10). It is written here as numbers on
purpose: the tests elsewhere ask the product for a family's limit (tests/_size_limits.py), so a change of a value
touches this table and no other test."""
import json

import pytest
import yaml

from headrace import Headrace
from headrace.checkers.size import SizeChecker

from _family_samples import LANGUAGES, R_DESCRIPTION, SAMPLES

# family -> (file lines, function lines, methods per class); None: the methods-per-class check is off by default;
# "-": the family has no methods-per-class check (not asserted)
SPEC = {
    "python": (1000, 70, 30), "js": (500, 50, None), "go": (500, 65, "-"), "jvm": (500, 50, None),
    "rust": (1100, 50, "-"), "php": (500, 50, None), "csharp": (500, 70, None), "swift": (500, 55, None),
    "cpp": (850, 50, None), "r": (650, 70, "-"),
}
KEYS = ("max_file_lines", "max_function_lines", "max_class_methods")
_CLASSES = ("python", "js", "jvm", "php", "csharp", "swift", "cpp")


def _write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _all_families(root, rules=None, family_files=None):
    files = {rel: text for _, rel, text in SAMPLES.values()}
    files[R_DESCRIPTION[0]] = R_DESCRIPTION[1]
    if rules is not None:
        files[".headrace/rules.yaml"] = rules
    for family, text in (family_files or {}).items():
        files[f".headrace/rules.{family}.yaml"] = text
    return _write(root, files)


def _limits(thresholds, family):
    found = {key: thresholds.get(key) for key in KEYS}
    if family not in _CLASSES:
        del found["max_class_methods"]
    return found


def _spec(family):
    file, function, methods = SPEC[family]
    found = {"max_file_lines": file, "max_function_lines": function, "max_class_methods": methods}
    if methods == "-":
        del found["max_class_methods"]
    return found


# ---------- 1. the built-in values per family, no rules file ----------

def test_each_family_has_its_own_built_in_values_with_no_rules_file(tmp_path):
    """Ruling 10: a check of one file of each family names the family's file, function and class values, and the
    range in effect (10 by default)"""
    guard = Headrace(str(_all_families(tmp_path)), language=LANGUAGES)
    found = {}
    for family, (_, rel, _) in SAMPLES.items():
        thresholds = guard.check_file(rel).thresholds
        found[family] = (_limits(thresholds, family), thresholds.get("range_percent"))
    assert found == {family: (_spec(family), 10) for family in SPEC}


def test_by_family_lists_every_family_whose_values_differ_from_the_project(tmp_path):
    """Ruling 13: a directory's thresholds list under by_family each family the project reads whose limits differ
    from the project's (the primary family's), with no rules of its own written"""
    guard = Headrace(str(_all_families(tmp_path)), language=LANGUAGES)
    shown = guard.directory_thresholds()
    primary = _limits(shown, "python")
    assert primary == _spec("python")
    by_family = shown.get("by_family") or {}
    differ = [family for family in SPEC if family != "python"
              and any(_spec(family)[key] != SPEC["python"][KEYS.index(key)] for key in _spec(family))]
    assert sorted(by_family) == sorted(differ)
    assert {family: _limits(by_family[family], family) for family in differ} == {
        family: _spec(family) for family in differ}


# ---------- 2. written means chosen ----------

@pytest.mark.parametrize("key, family, shared, own, entry", [
    ("max_file_lines", "rust", 500, 700, 900),
    ("max_function_lines", "go", 50, 60, 80),
    ("max_class_methods", "python", 20, 25, 27),
])
def test_a_written_value_reaches_every_family_and_the_levels_above_beat_it(tmp_path, key, family, shared, own, entry):
    """A shared value written in the rules reaches a family whose built-in differs (its limit is the written one); a
    family file's value beats the shared one; an overrides entry beats both"""
    _, rel, _ = SAMPLES[family]
    guard = Headrace(str(_all_families(tmp_path / "none", "")), language=LANGUAGES)
    assert guard.check_file(rel).thresholds[key] == _spec(family)[key]  # nothing written: the family's built-in
    shared_rules = f"size:\n  {key}: {shared}\n"
    guard = Headrace(str(_all_families(tmp_path / "shared", shared_rules)), language=LANGUAGES)
    assert guard.check_file(rel).thresholds[key] == shared
    guard = Headrace(str(_all_families(tmp_path / "family", shared_rules,
                                       {family: f"size:\n  {key}: {own}\n"})), language=LANGUAGES)
    assert guard.check_file(rel).thresholds[key] == own
    entry_rules = shared_rules + f"overrides:\n  - pattern: \"{rel}\"\n    reason: one unit\n    {key}: {entry}\n"
    guard = Headrace(str(_all_families(tmp_path / "entry", entry_rules,
                                       {family: f"size:\n  {key}: {own}\n"})), language=LANGUAGES)
    assert guard.check_file(rel).thresholds[key] == entry


# ---------- 3. the built-in does not leak through the shared level ----------

def test_the_shared_level_holds_no_built_in_size(tmp_path):
    """With no rules file, the shared size section holds no built-in limit, so a family's own built-in is not hidden
    under one (config_normalize's DEFAULT_CONFIG, config_fallback.fallback_config)"""
    from headrace.config_fallback import fallback_config
    root = _all_families(tmp_path)
    guard = Headrace(str(root), language=LANGUAGES)
    assert {key: guard.config.get("size", {}).get(key) for key in KEYS} == dict.fromkeys(KEYS)
    assert guard.rules_for_language("rust").get("size", {}).get("max_file_lines") != 500
    assert {key: (fallback_config(root).get("size") or {}).get(key) for key in KEYS} == dict.fromkeys(KEYS)


# ---------- 4. the range (reading b) ----------

_NO_TESTS = "test_presence:\n  enabled: false\n"


def _py_project(root, rules):
    return _write(root, {".headrace/rules.yaml": "language: python\n" + _NO_TESTS + rules, "pyproject.toml": ""})


def _findings(result):
    from headrace.core_result_json import violation
    return [violation(finding) for finding in result.violations if finding.type == "size"]


def _sizes(result):
    return [{key: value for key, value in finding.items() if key in ("severity", "message", "rule_id", "within_range")}
            for finding in _findings(result)]


def test_a_file_within_the_range_is_an_info_with_within_range(tmp_path):
    guard = Headrace(str(_py_project(tmp_path, "size:\n  max_file_lines: 500\n")))
    inside = guard.check_new_code("a.py", "x = 1\n" * 550)
    assert _sizes(inside) == [{"severity": "info", "message": "file exceeds 500 lines (550 lines)",
                               "rule_id": "size.max_file_lines", "within_range": True}]
    above = guard.check_new_code("a.py", "x = 1\n" * 551)
    assert _sizes(above) == [{"severity": "warning", "message": "file exceeds 500 lines (551 lines)",
                              "rule_id": "size.max_file_lines"}]
    assert inside.thresholds["range_percent"] == 10


def _function(lines, name="f"):
    return f"def {name}():\n" + "    x = 1\n" * (lines - 1)


def _class(methods):
    return "class C:\n" + "".join(f"    def m{n}(self):\n        return {n}\n" for n in range(methods))


@pytest.mark.parametrize("key, limit, end, code, message", [
    ("max_function_lines", 50, 55, _function, "function 'f' exceeds 50 lines ({} lines)"),
    ("max_class_methods", 20, 22, _class, "class 'C' exceeds 20 methods ({} methods)"),
    ("max_file_lines", 25, 27, lambda n: "x = 1\n" * n, "file exceeds 25 lines ({} lines)"),  # floor(27.5)
])
def test_the_range_of_each_limit_and_its_floor(key, limit, end, code, message):
    checker = SizeChecker({key: limit})
    inside = [(v.severity, v.message, getattr(v, "within_range", None)) for v in checker.check(code(end), None, "a.py")
              if v.type == "size"]
    assert inside == [("info", message.format(end), True)]
    above = [(v.severity, v.message, getattr(v, "within_range", None))
             for v in checker.check(code(end + 1), None, "a.py") if v.type == "size"]
    assert above == [("warning", message.format(end + 1), None)]


def test_range_percent_zero_gives_the_hard_edge_of_before(tmp_path):
    """size.range_percent: 0 gives today's findings byte for byte: one past the limit is a warning, with no new field"""
    guard = Headrace(str(_py_project(tmp_path, "size:\n  max_file_lines: 500\n  range_percent: 0\n")))
    result = guard.check_new_code("a.py", "x = 1\n" * 501)
    assert _findings(result) == [{
        "type": "size", "severity": "warning", "message": "file exceeds 500 lines (501 lines)", "line": 0,
        "file": "a.py", "suggestion": "look at whether the file holds more than one responsibility; if it is one unit, "
        "say so in overrides with a reason", "rule_id": "size.max_file_lines", "rule_source": ".headrace/rules.yaml"}]
    assert result.thresholds["range_percent"] == 0


def test_the_range_has_no_effect_on_the_nesting_limit():
    checker = SizeChecker({"max_nesting": 2, "range_percent": 50})
    code = "def f():\n    if a:\n        if b:\n            if c:\n                pass\n"
    assert [(v.severity, getattr(v, "within_range", None)) for v in checker.check(code, None, "a.py")
            if "nesting" in v.message] == [("warning", None)]


def test_range_percent_is_read_in_family_rules_and_in_an_overrides_entry(tmp_path):
    rules = ("size:\n  max_file_lines: 500\n  range_percent: 0\n"
             "overrides:\n  - pattern: \"b.py\"\n    reason: one unit\n    range_percent: 20\n")
    guard = Headrace(str(_py_project(tmp_path, rules)))
    assert [v["severity"] for v in _sizes(guard.check_new_code("a.py", "x = 1\n" * 520))] == ["warning"]
    assert [v["severity"] for v in _sizes(guard.check_new_code("b.py", "x = 1\n" * 600))] == ["info"]
    family = _write(tmp_path / "family", {".headrace/rules.yaml": "language: python\n" + _NO_TESTS
                                          + "size:\n  max_file_lines: 500\n",
                                          ".headrace/rules.python.yaml": "size:\n  range_percent: 0\n",
                                          "pyproject.toml": ""})
    assert [v["severity"] for v in _sizes(Headrace(str(family)).check_new_code("a.py", "x = 1\n" * 520))] == [
        "warning"]


# ---------- 5. the points ----------

def test_an_in_range_finding_scores_5_an_over_range_one_10_and_max_score_caps_them(tmp_path):
    guard = Headrace(str(_py_project(tmp_path / "plain", "size:\n  max_file_lines: 500\n")))
    assert guard.check_new_code("a.py", "x = 1\n" * 540).risk_score == 5
    assert guard.check_new_code("a.py", "x = 1\n" * 560).risk_score == 10
    capped = Headrace(str(_py_project(tmp_path / "capped", "size:\n  max_function_lines: 10\n  max_score: 7\n")))
    code = _function(11, "f") + _function(11, "g")  # two functions within the range: 5 + 5, capped at 7
    result = capped.check_new_code("a.py", code)
    assert [v["within_range"] for v in _sizes(result)] == [True, True]
    assert result.risk_score == 7


# ---------- 6. headrace init ----------

def test_init_writes_no_built_in_size_into_the_shared_section(tmp_path):
    from headrace.cli_init import _init_rules_text
    root = _write(tmp_path, {"pyproject.toml": "", "src/app/a.py": "x = 1\n", "src/app/b.rs": "fn main() {}\n"})
    text = _init_rules_text(root)
    size = (yaml.safe_load(text) or {}).get("size") or {}
    assert [key for key in KEYS if key in size] == []
    # design D: the family's built-in values are written under languages.python, in place of 7.8 (a)'s comment
    assert (yaml.safe_load(text) or {})["languages"]["python"]["size"] == {key: SPEC["python"][n] for n, key in
                                                                            enumerate(KEYS)}
    assert not any(line.lstrip().startswith("#") and "1000" in line for line in text.splitlines())


# ---------- 7. the MCP instructions ----------

def test_the_size_sentence_names_the_primary_values_and_points_to_enforcement_status(tmp_path, monkeypatch):
    """Ruling 12 with the lead's answer (a): the size line is sent in its plain form with the primary family's values;
    its range and the pointer to enforcement_status are the last kind of the fitting's order, sent where they fit
    (nothing else gives way for them)"""
    from headrace import mcp_server
    from headrace.mcp_fitting import ORDER, SHORT_FORM_SUFFICES
    # the plain size sentence alone leaves the range out, so the pointer is due (the designer's answer 2 of 2026-12-17)
    # last of the order but for what the switches mean, which yields first (design K1, line C)
    assert [kind.key for kind in ORDER][-2:] == ["size", "levels"] and "size" not in SHORT_FORM_SUFFICES
    two = _write(tmp_path / "two", {"pyproject.toml": "", "a.py": "x = 1\n", "Cargo.toml": "[package]\nname = 'r'\n",
                                    "src/main.rs": "fn main() {}\n"})
    plain = "Size limits: 1000 lines per file, 70 lines per function, 30 methods per class."
    named = plain.replace("Size limits:", "Size limits (python):")  # the families' limits differ (M1)
    text = mcp_server.server_instructions(Headrace(str(two), language="python,rust"))
    assert len(text) <= mcp_server.INSTRUCTIONS_MAX_CHARS
    assert [line for line in text.splitlines() if line.startswith("Size limits")][0].startswith(named[:-1])
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 10 ** 6)  # room for everything
    line = next(line for line in mcp_server.server_instructions(Headrace(str(two), language="python,rust"))
                .splitlines() if line.startswith("Size limits"))
    assert line == (named[:-1] + "; up to 10 % over a limit is an info finding. The limits of another language are given "
                    "by enforcement_status.")
    one = _write(tmp_path / "one", {"pyproject.toml": "", "a.py": "x = 1\n"})
    line = next(line for line in mcp_server.server_instructions(Headrace(str(one))).splitlines()
                if line.startswith("Size limits"))
    assert line == plain[:-1] + "; up to 10 % over a limit is an info finding."


def test_enforcement_status_gives_the_values_of_each_family_read(tmp_path):
    """The pointer of the size sentence answers: enforcement_status names each family's limits"""
    from headrace.tools.enforcement_tools import EnforcementStatusTool
    two = _write(tmp_path, {"pyproject.toml": "", "a.py": "x = 1\n", "Cargo.toml": "[package]\nname = 'r'\n",
                            "src/main.rs": "fn main() {}\n"})
    status = EnforcementStatusTool().execute_tool(Headrace(str(two), language="python,rust"), {})
    status = json.loads(json.dumps(status, default=str))
    assert "size_limits" in status, sorted(status)
    assert status["size_limits"]["rust"]["max_file_lines"] == 1100
    assert status["size_limits"]["python"]["max_file_lines"] == 1000


# ---------- the key's own value and the soft threshold against the families' built-ins ----------

@pytest.mark.parametrize("value", [60, -1, "10", True, 2.5])
def test_a_wrong_range_percent_is_dropped_with_a_warning_and_the_default_applies(value, tmp_path):
    from headrace.config import ConfigManager
    root = _py_project(tmp_path, f"size:\n  max_file_lines: 500\n  range_percent: {json.dumps(value)}\n")
    manager = ConfigManager(str(root))
    assert "range_percent" not in manager.config["size"]
    assert Headrace(str(root)).check_new_code("a.py", "x = 1\n").thresholds["range_percent"] == 10


def test_rules_check_warns_where_a_shared_soft_threshold_lies_above_a_family_s_built_in(tmp_path, monkeypatch, capsys):
    """A shared warn_file_lines with no shared limit is read against the largest built-in limit, and rules check says
    for which project family it is not below the family's own limit (it is not used for that family's files)"""
    import sys
    from headrace import cli
    root = _write(tmp_path, {".headrace/rules.yaml": "language: [python, typescript]\nsize:\n  warn_file_lines: 900\n",
                             "a.py": "x = 1\n", "b.ts": "export const x = 1;\n"})
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", "--format", "json"])
    try:
        cli.main()
    except SystemExit:
        pass
    messages = [finding["message"] for finding in json.loads(capsys.readouterr().out)]
    said = [message for message in messages if message.startswith("size.warn_file_lines")]
    assert said == ["size.warn_file_lines should be a positive integer less than max_file_lines (500) for the family js = "
                    "JavaScript + TypeScript, ignored for that family's files"]  # the words of every result's note (ruling 4, third look)
    assert Headrace(str(root)).check_new_code("a.py", "x = 1\n" * 950).violations[0].message == (
        "file exceeds 900 lines (950 lines); the limit is 1000")


def test_rules_check_families_gives_each_family_s_own_built_in_limits(tmp_path):
    """rules check --families: where nothing is written, each family's line names its own built-in value (asked of the
    table SPEC), not one value for every family"""
    from headrace.cli_rules import lint_rules
    root = _write(tmp_path, {"pyproject.toml": "", "a.py": "x = 1\n", "Cargo.toml": "[package]\nname = 'r'\n",
                             "src/main.rs": "fn main() {}\n"})
    messages = [finding["message"] for finding in lint_rules(root, families=True)]
    for family in ("python", "rust"):
        for key, value in zip(KEYS[:2], SPEC[family][:2]):
            assert any(message.startswith(f"{family}: size.{key} = {value} (built-in defaults")
                       for message in messages), (family, key)


# ---------- after the independent look (review of fcd3f909; the lead's rulings) ----------

# A class of 31 methods in each family whose methods-per-class check is off by default: (language, path, text)
_BIG = 31
_OFF_CLASSES = {
    "js": ("typescript", "web/big.ts",
           "export class Big {\n" + "".join(f"  m{i}(): number {{ return {i}; }}\n" for i in range(_BIG)) + "}\n"),
    "jvm": ("java", "jv/src/main/java/com/ex/Big.java",
            "package com.ex;\n\npublic class Big {\n"
            + "".join(f"    public int m{i}() {{ return {i}; }}\n" for i in range(_BIG)) + "}\n"),
    "php": ("php", "ph/Big.php",
            "<?php\nclass Big {\n" + "".join(f"    public function m{i}() {{ return {i}; }}\n" for i in range(_BIG))
            + "}\n"),
    "csharp": ("csharp", "cs/Big.cs",
               "namespace Ex {\n    public class Big {\n"
               + "".join(f"        public int M{i}() {{ return {i}; }}\n" for i in range(_BIG)) + "    }\n}\n"),
    "swift": ("swift", "sw/Big.swift",
              "class Big {\n" + "".join(f"    func m{i}() -> Int {{ return {i} }}\n" for i in range(_BIG)) + "}\n"),
    "cpp": ("cpp", "cc/big.cpp",
            "class Big {\npublic:\n" + "".join(f"    int m{i}() {{ return {i}; }}\n" for i in range(_BIG)) + "};\n"),
}
_ABSENT = "absent"


def _class_numbers(root, family):
    """The limit of methods per class each output states for a file of family (and the limit the check runs at), the
    family being the project's primary one; _ABSENT where an output does not name the family"""
    import re
    from headrace import mcp_server, trend
    from headrace.cli_baseline import _limits_now
    from headrace.cli_rules import lint_rules
    from headrace.config_infer_families import size_limits_read
    from headrace.core_class_methods import limit_for
    from headrace.languages import family_label
    from headrace.tree_sitter_parser import TREE_SITTER_AVAILABLE
    language, rel, _ = _OFF_CLASSES[family]
    guard = Headrace(str(root))
    result = guard.check_file(rel)
    directory = guard.directory_thresholds()
    found = {"the check": limit_for(guard._checker, rel, language),
             "the file's thresholds": result.thresholds["max_class_methods"],
             "the project's thresholds": directory["max_class_methods"],
             "by_family": (directory.get("by_family") or {}).get(family, {}).get("max_class_methods", _ABSENT),
             "Headrace.thresholds": guard.thresholds["max_class_methods"],
             "enforcement_status.size_limits": size_limits_read(guard)[family]["max_class_methods"]}
    if TREE_SITTER_AVAILABLE:  # the class records come from the tree-sitter tree
        said = [re.search(r"exceeds (\d+) methods", v.message) for v in result.violations if v.type == "size"]
        found["the finding"] = int(said[0][1]) if said else None
    line = next(message for message in (f["message"] for f in lint_rules(root, families=True))
                if message.startswith(f"{family_label(family)}: size.max_class_methods = "))
    value = line.split("size.max_class_methods = ", 1)[1].split(" ", 1)[0]
    found["rules check --families"] = None if value == "off" else int(value)
    sentence = next(line for line in mcp_server.server_instructions(guard).splitlines()
                    if line.startswith("Size limits"))
    clause = re.search(r"(\d+) methods per class", sentence)
    found["the size sentence"] = int(clause[1]) if clause else None
    record = _limits_now(guard)
    found["the baseline's record"] = record["max_class_methods"]
    found["the baseline's by_family"] = (record.get("by_family") or {}).get(family, {}).get("max_class_methods",
                                                                                            _ABSENT)
    guard._record_trend(guard.project_map)
    snapshot = trend.read_history(root)[-1]
    found["the trend's by_family"] = (snapshot.get("by_family") or {}).get(family, {}).get("max_class_methods",
                                                                                          _ABSENT)
    return {output: value for output, value in found.items() if value != _ABSENT}


@pytest.mark.parametrize("family", sorted(_OFF_CLASSES))
@pytest.mark.parametrize("written", ["wrong", "none"])
def test_every_output_states_the_class_limit_the_check_runs_at(tmp_path, family, written):
    """HIGH 1: the limit of methods per class in effect is decided in one function, so the check and every output that
    states it give the same number: with none written the check is off and every output says so (null, no class
    clause, "off"); a wrong value written refuses the rules file, which is in force nowhere (the designer's letter
    11 (b) of 2026-12-22), so the check is off there too and every output says so (before, S5 ran it at Python's
    built-in limit). The family is the project's primary one; the project reads Python as well, so that
    enforcement_status gives each family's limits"""
    language, rel, text = _OFF_CLASSES[family]
    rules = f"language: [{language}, python]\n" + _NO_TESTS + (
        "size:\n  max_class_methods: abc\n" if written == "wrong" else "")
    root = _write(tmp_path, {".headrace/rules.yaml": rules, rel: text, "a.py": "x = 1\n"})
    found = _class_numbers(root, family)
    assert found == dict.fromkeys(found, None)


@pytest.mark.parametrize("family", ["js", "cpp"])
def test_a_wrong_class_value_in_the_family_rules_is_stated_at_the_family_level(tmp_path, family):
    """HIGH 1, the same with the wrong value in the family's own rules (languages.<family>.size): it refuses the rules
    file, which is in force nowhere (letter 11 (b)), so the family's check is off and every output says so, the
    project level included"""
    language, rel, text = _OFF_CLASSES[family]
    rules = (f"language: [{language}, python]\n" + _NO_TESTS
             + f"languages:\n  {family}:\n    size:\n      max_class_methods: abc\n")
    root = _write(tmp_path, {".headrace/rules.yaml": rules, rel: text, "a.py": "x = 1\n"})
    found = _class_numbers(root, family)
    assert found == dict.fromkeys(found, None)


def _rules_check(root, monkeypatch, capsys):
    import sys
    from headrace import cli
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", "--format", "json"])
    try:
        code = cli.main()
    except SystemExit as stop:
        code = stop.code
    return [(finding["level"], finding["message"]) for finding in json.loads(capsys.readouterr().out)], code


_GO = {"go.mod": "module x\n\ngo 1.21\n", "src/a.go": "package p\n"}


def test_a_shared_soft_threshold_below_no_family_s_limit_is_an_error_of_rules_check(tmp_path, monkeypatch, capsys):
    """HIGH 2 (the reviewer's Go case): a shared warn_file_lines that lies below the limit of none of the families the
    project reads is an error of rules check, in main's words, and rules check fails as on main"""
    from _size_limits import limit as family_limit
    root = _write(tmp_path, {**_GO, ".headrace/rules.yaml": "size:\n  warn_file_lines: 700\n"})
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert ("error", f"rules file .headrace/rules.yaml: size.warn_file_lines should be a positive integer less than "
                     f"max_file_lines ({family_limit('go')}), ignored (judged against {family_limit('go')} from "
                     "built-in defaults of go)") in findings  # main's words (M1, second look) and design D's source
    assert not [message for level, message in findings if "is not below max_file_lines" in message]
    assert code == 1


def test_a_shared_soft_threshold_below_some_family_s_limit_is_a_warning_per_family(tmp_path, monkeypatch, capsys):
    """HIGH 2: below the limit of some families the project reads and not of others it is the warning per family (a
    project of Python and Go with 700), and rules check passes"""
    from _size_limits import limit as family_limit
    root = _write(tmp_path, {**_GO, "a.py": "x = 1\n",
                             ".headrace/rules.yaml": "language: [python, go]\nsize:\n  warn_file_lines: 700\n"})
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert ("warning", f"size.warn_file_lines should be a positive integer less than max_file_lines "
                       f"({family_limit('go')}) for the family go, ignored for that family's files") in findings
    assert not [message for level, message in findings if level == "error"]
    assert code == 0


def _two_families(root):
    return _write(root, {"pyproject.toml": "", "a.py": "x = 1\n", "Cargo.toml": "[package]\nname = 'r'\n",
                         "src/main.rs": "fn main() {}\n"})


def test_the_plain_size_line_names_whose_limits_it_gives_where_the_families_differ(tmp_path, monkeypatch):
    """Medium 1: where the project reads families whose limits differ, the size line says whose limits it gives (the
    primary family, by its name), in its plain form too (the long form with the range and the pointer may not fit);
    with one family it is main's line"""
    from headrace import mcp_server
    two = _two_families(tmp_path / "two")
    for budget in (mcp_server.INSTRUCTIONS_MAX_CHARS, 10 ** 6):  # as sent, and with room for everything
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
        lines = mcp_server.server_instructions(Headrace(str(two), language="python,rust")).splitlines()
        assert next(line for line in lines if line.startswith("Size limits")).startswith("Size limits (python): ")
    one = _write(tmp_path / "one", {"pyproject.toml": "", "a.py": "x = 1\n"})
    line = next(line for line in mcp_server.server_instructions(Headrace(str(one))).splitlines()
                if line.startswith("Size limits"))
    assert line.startswith("Size limits: ")


@pytest.mark.parametrize("range_now, warned", [(0, False), (10, True)])
def test_an_old_baseline_without_range_percent_is_read_as_range_0(tmp_path, range_now, warned):
    """Medium 4: a baseline whose record has no range_percent (taken before design A, at the hard edge) is read as
    range 0: with range 0 now and the same limits there is no warning of other size limits; with the default range 10
    the announced once-only warning stays"""
    from headrace.baseline import render
    from headrace.cli_rules import lint_rules
    rules = ("size:\n  max_file_lines: 500\n  max_function_lines: 50\n  max_class_methods: 20\n"
             + (f"  range_percent: {range_now}\n" if range_now != 10 else ""))
    root = _py_project(tmp_path, rules)
    _write(root, {"a.py": "x = 1\n"})
    old = {"max_file_lines": 500, "max_function_lines": 50, "max_class_methods": 20, "warn_file_lines": None,
           "warn_function_lines": None}
    _write(root, {".headrace/baseline.json": render([], old, "2026-11-13T00:00:00Z")})
    other = [message for message in (f["message"] for f in lint_rules(root))
             if message.startswith("the baseline was taken under other size limits")]
    assert bool(other) is warned, other


def test_a_shared_size_limit_is_a_deviation_where_the_families_read_have_different_built_ins(tmp_path):
    """Medium 5 (the reviewer's mutant 05; design A item 9): in a project of Python and Rust, whose built-in file
    limits differ, a shared max_file_lines written equal to Python's built-in is a deviation (no family's built-in
    stands for the shared level); in a project of Python alone it is not"""
    from _size_limits import limit as family_limit
    from headrace.config_deviations import key_deviations
    rules = f"size:\n  max_file_lines: {family_limit('python')}\n"
    two = _two_families(tmp_path / "two")
    _write(two, {".headrace/rules.yaml": "language: [python, rust]\n" + rules})
    assert "size.max_file_lines" in [entry["key"] for entry in key_deviations(Headrace(str(two)))]
    one = _write(tmp_path / "one", {"pyproject.toml": "", "a.py": "x = 1\n",
                                    ".headrace/rules.yaml": "language: python\n" + rules})
    assert "size.max_file_lines" not in [entry["key"] for entry in key_deviations(Headrace(str(one)))]


# ---------- after the second look (the lead's rulings of 2026-12-13) ----------

def _size_line_with_room(monkeypatch, root, **given):
    from headrace import mcp_server
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 10 ** 6)  # room for everything
    return next(line for line in mcp_server.server_instructions(Headrace(str(root), **given)).splitlines()
                if line.startswith("Size limits"))


_RANGE = "; up to 10 % over a limit is an info finding"
_POINTER = " The limits of another language are given by enforcement_status."


def test_the_size_line_gives_the_primary_family_s_function_limit_and_range_in_effect(tmp_path, monkeypatch):
    """Ruling 1 (the look's probe 1): Python alone, its family rules write function 40 and range 0: the line gives
    them (no range clause at 0), not the project level's 70 and 10 %, and names no family (no other is read)"""
    root = _py_project(tmp_path, "languages:\n  python:\n    size:\n      range_percent: 0\n"
                                 "      max_function_lines: 40\n")
    _write(root, {"a.py": "x = 1\n"})
    assert _size_line_with_room(monkeypatch, root) == (
        "Size limits: 1000 lines per file, 40 lines per function, 30 methods per class.")


def test_the_size_line_gives_the_primary_family_s_class_limit_in_effect(tmp_path, monkeypatch):
    """Ruling 1 (probe 2): Python and Rust, Python's family rules write file 800 and class 12: the line names python
    and gives 800 and 12, the limits its files are held to"""
    root = _write(_two_families(tmp_path), {
        ".headrace/rules.yaml": "language: [python, rust]\nlanguages:\n  python:\n    size:\n"
                                "      max_file_lines: 800\n      max_class_methods: 12\n"})
    assert _size_line_with_room(monkeypatch, root) == (
        "Size limits (python): 800 lines per file, 70 lines per function, 12 methods per class" + _RANGE + "."
        + _POINTER)


def test_the_size_line_has_no_class_clause_where_a_wrong_value_refused_the_rules_file(tmp_path, monkeypatch):
    """Ruling 1 (probe 3): TypeScript, languages.js.size.max_class_methods: abc refuses the rules file, which is in
    force nowhere (letter 11 (b) of 2026-12-22): the js check is off as built in, so the line has no class clause
    (before, S5 ran it at Python's built-in limit and the line gave that number); the twin is the probe above"""
    root = _write(tmp_path, {".headrace/rules.yaml": "language: typescript\n" + _NO_TESTS
                             + "languages:\n  js:\n    size:\n      max_class_methods: abc\n",
                             "web/a.ts": "export const x = 1;\n"})
    line = _size_line_with_room(monkeypatch, root)
    assert line.startswith("Size limits: 500 lines per file, 50 lines per function") and "methods per class" not in line


_IGNORED = "size.warn_file_lines should be a positive integer less than max_file_lines ({}), ignored"


@pytest.mark.parametrize("ranged", ["", "  range_percent: 0\n"])
def test_a_shared_soft_threshold_below_no_family_s_limit_is_said_in_every_check_result(tmp_path, capsys, ranged):
    """Ruling 2 (the second look's H2): the threshold not read is said as main said it, a warning on stderr and a note
    in skipped_checks, in main's words with the family's limit; with range_percent 0 as well"""
    from _size_limits import limit as family_limit
    root = _write(tmp_path, {**_GO, ".headrace/rules.yaml": "size:\n  warn_file_lines: 700\n" + ranged})
    said = _IGNORED.format(family_limit("go")) + f" (judged against {family_limit('go')} from built-in defaults of go)"
    result = Headrace(str(root)).check_new_code("src/a.go", "package p\n")
    assert said in result.skipped_checks
    assert f"rules file {root / '.headrace' / 'rules.yaml'}: {said}" in capsys.readouterr().err


def test_a_shared_soft_threshold_below_some_family_s_limit_is_said_for_the_family(tmp_path, capsys):
    """Ruling 2: Python and Go with 700: the note names the family whose files do not read it (main's single note has
    no place for a family; the family is named after the limit), on every result and on stderr once"""
    from _size_limits import limit as family_limit
    root = _write(tmp_path, {**_GO, "a.py": "x = 1\n",
                             ".headrace/rules.yaml": "language: [python, go]\nsize:\n  warn_file_lines: 700\n"})
    said = (f"size.warn_file_lines should be a positive integer less than max_file_lines ({family_limit('go')}) for "
            "the family go, ignored for that family's files")
    guard = Headrace(str(root))
    assert said in guard.check_new_code("src/a.go", "package p\n").skipped_checks
    assert said in guard.check_new_code("a.py", "x = 1\n").skipped_checks
    assert capsys.readouterr().err.count(said) == 1


def test_the_key_table_s_off_families_are_the_check_s_off_by_default_families():
    """The second look's low: config_class_methods.sized reads the families whose check is off by default from the key
    table (no built-in value); they are the families the table of languages says the check runs off by default for
    (core_class_methods.OFF_BY_DEFAULT)"""
    from headrace.config_keys import row, size_default
    from headrace.core_class_methods import OFF_BY_DEFAULT
    table = {family for family in row("size.max_class_methods").families
             if size_default("max_class_methods", family) is None}
    assert table == set(OFF_BY_DEFAULT) and table


def test_the_size_line_names_the_family_only_where_another_family_s_limits_differ_from_it(tmp_path, monkeypatch):
    """Ruling 1: the family is named, and the pointer sent, where another family read has other limits than the
    primary family's in effect (not the project level's): Python's family rules write Rust's file and function values,
    so the two families' limits agree and the line names none"""
    from _size_limits import FILE, FUNCTION, limit as family_limit
    rules = (f"language: [python, rust]\nlanguages:\n  python:\n    size:\n      max_file_lines: {family_limit('rust')}\n"
             f"      max_function_lines: {family_limit('rust', FUNCTION)}\n")
    root = _write(_two_families(tmp_path), {".headrace/rules.yaml": rules})
    assert _size_line_with_room(monkeypatch, root) == (
        f"Size limits: {family_limit('rust', FILE)} lines per file, {family_limit('rust', FUNCTION)} lines per function, "
        f"{family_limit('python', 'max_class_methods')} methods per class" + _RANGE + ".")
