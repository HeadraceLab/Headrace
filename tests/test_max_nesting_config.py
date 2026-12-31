"""The key size.max_nesting in the table, the loader, rules check and the schema (the designer's answer 24; design
design-nesting-and-detection section 1, tests 6 and 8, rulings N5 and N7): an optional limit, a positive integer;
a wrong value is dropped at each of the three levels (the shared rules: no shared limit is set; a family or an entry:
the level below applies), size.severity gains the kind nesting, and nesting without a limit is a warning."""
import json

import pytest

from headrace import Headrace
from headrace.cli_rules import lint_rules
from headrace.config_keys import INHERITED, LANGUAGE, SHARED, UNSET, children, row

SHOWN = ".headrace/rules.yaml"
DEEP = ("def deep(x):\n    if x:\n        for i in x:\n            while i:\n                if i:\n"
        "                    with open(i) as f:\n                        return f\n    return 0\n")  # depth 5
NOT_SHARED = "no shared nesting limit is set (a family's own limit still applies)"
WRONG = ("0", "-1", "2.5", "'4'", "true", "[4]", "null")


def _project(tmp_path, rules, files=None):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text("layers: []\n" + rules, encoding="utf-8")
    for name, text in (files or {"src/a.py": DEEP}).items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _lint(root, word="nesting"):
    return [(f["level"], f["message"]) for f in lint_rules(root) if word in f["message"]]


def _refused(found, place):
    """Whether rules check gives the refusal of a wrong max_nesting at place (design K1, line A1: a wrong value turns
    the check off, so the rules file cannot be loaded)"""
    return any(level == "error" and "a mistake in it would loosen the gate" in message and f"({place} at line " in
               message for level, message in found)


def _nesting(root, path="src/a.py"):
    return [v.message for v in Headrace(str(root)).check_file(path).violations
            if v.type == "size" and "nesting" in v.message]


# ---------- the rows ----------

def test_the_two_rows_are_optional_limits():
    shared = row("size.max_nesting")
    assert (shared.kind, shared.default, shared.scope, shared.reach) == ("optional limit", UNSET, LANGUAGE, "all")
    assert shared.provenance == ("thresholds.sources", "violations[].rule_source")
    assert shared.instructions == "if not default"
    for path in ("size.overrides[].max_nesting", "overrides[].max_nesting"):
        entry = row(path)
        assert (entry.kind, entry.default, entry.scope) == ("optional limit", INHERITED, SHARED)
        assert entry.instructions == "if not default"
    assert "max_nesting" in children("size") and "max_nesting" in children("overrides[]")


# ---------- test 6: a wrong value at each of the three levels ----------

@pytest.mark.parametrize("value", WRONG)
def test_a_wrong_shared_value_is_a_refusal(tmp_path, value):
    root = _project(tmp_path, f"size:\n  max_nesting: {value}\n")
    assert _refused(_lint(root), "size.max_nesting")
    assert _nesting(root) == []


def test_a_wrong_shared_value_is_a_refusal_beside_a_family_s_own_limit(tmp_path):
    root = _project(tmp_path, "size:\n  max_nesting: 0\nlanguages:\n  python:\n    size: {max_nesting: 4}\n")
    assert _refused(_lint(root), "size.max_nesting")


@pytest.mark.parametrize("value", WRONG)
def test_a_wrong_family_value_is_a_refusal(tmp_path, value):
    root = _project(tmp_path, f"size:\n  max_nesting: 4\nlanguages:\n  python:\n    size: {{max_nesting: {value}}}\n")
    assert _refused(_lint(root), "languages.python.size.max_nesting"), _lint(root)


@pytest.mark.parametrize("value", [v for v in WRONG if v != "null"])
@pytest.mark.parametrize("name", ["overrides", "size.overrides"])
def test_a_wrong_entry_value_is_a_refusal(tmp_path, value, name):
    entry = f"{{pattern: 'src/**', max_nesting: {value}}}"
    rules = f"overrides:\n  - {entry}\n" if name == "overrides" else f"  overrides:\n    - {entry}\n"
    root = _project(tmp_path, "size:\n  max_nesting: 4\n" + rules)
    assert _refused(_lint(root), f"{name}[1].max_nesting"), _lint(root)


def test_a_family_value_and_an_entry_value_apply_to_their_files(tmp_path):
    root = _project(tmp_path, "languages:\n  python:\n    size: {max_nesting: 3}\n"
                              "overrides:\n  - {pattern: 'src/b.py', max_nesting: 4}\n",
                    {"src/a.py": DEEP, "src/b.py": DEEP})
    assert _nesting(root, "src/a.py") == ["function 'deep' exceeds 3 levels of nesting (5 levels)"]
    assert _nesting(root, "src/b.py") == ["function 'deep' exceeds 4 levels of nesting (5 levels); set by "
                                          "overrides 'src/b.py'"]
    assert [found for found in _lint(root) if found[0] != "info"] == []


def test_an_entry_of_the_old_alias_names_its_pattern(tmp_path):
    root = _project(tmp_path, "size:\n  overrides:\n    - {pattern: 'src/**', max_nesting: 2}\n")
    assert _nesting(root) == ["function 'deep' exceeds 2 levels of nesting (5 levels); set by size.overrides "
                              "'src/**'"]


# ---------- test 8: size.severity ----------

def test_severity_as_a_level_covers_nesting(tmp_path):
    root = _project(tmp_path, "size:\n  max_nesting: 4\n  severity: error\n")
    found = Headrace(str(root)).check_file("src/a.py").violations
    assert [(v.severity, v.line) for v in found if "nesting" in v.message] == [("error", 1)]


def test_severity_as_a_mapping_has_the_kind_nesting(tmp_path):
    root = _project(tmp_path, "size:\n  max_nesting: 4\n  severity: {nesting: info, function: error}\n")
    found = Headrace(str(root)).check_file("src/a.py").violations
    assert [v.severity for v in found if "nesting" in v.message] == ["info"]
    assert _lint(root) == []


def test_nesting_left_out_of_the_mapping_is_a_warning(tmp_path):
    root = _project(tmp_path, "size:\n  max_nesting: 4\n  severity: {function: error}\n")
    found = Headrace(str(root)).check_file("src/a.py").violations
    assert [v.severity for v in found if "nesting" in v.message] == ["warning"]


def test_a_wrong_kind_name_lists_the_four_kinds(tmp_path):
    root = _project(tmp_path, "size:\n  severity: {depth: error}\n")
    # a refusal (design K1, line A1: a level dropped could be lower than meant), its right value listing the four
    assert _lint(root, "depth") == [("error", "rules file cannot be loaded, a mistake in it would loosen the gate: "
                                              f"{SHOWN} (size.severity.depth at line 3 is 'error'; a right value is a "
                                              "mapping of file / function / class / nesting to error, warning or "
                                              "info)")]


# ---------- the schema (test 12) ----------

def _schema():
    from headrace.config_schema import rules_schema
    return rules_schema()


def test_the_schema_takes_an_integer_from_one_and_the_kind_nesting():
    size = _schema()["properties"]["size"]["properties"]
    assert size["max_nesting"]["type"] == "integer" and size["max_nesting"]["minimum"] == 1
    kinds = size["severity"]["anyOf"][1]["propertyNames"]["anyOf"][0]["enum"]  # beside the project's own keys
    assert kinds == ["file", "function", "class", "nesting"]


def test_the_schema_accepts_4_and_refuses_0_and_a_string():
    jsonschema = pytest.importorskip("jsonschema")
    schema = _schema()
    jsonschema.validate({"size": {"max_nesting": 4}}, schema)
    for wrong in (0, "4"):
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({"size": {"max_nesting": wrong}}, schema)
    assert json.dumps(schema)  # serializable
