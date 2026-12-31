"""rule_id and rule_source on the findings a rule makes (the designer's answer 2; design-finding-source section 1, tests
4 to 8 and 11, as the lead's rulings S1 to S8, S-a and S-b read them): the id names the key of the table of keys whose
value makes the finding, with the entry of a list in brackets; the source names where that value is set, in the words
of thresholds.sources; neither is on a finding no rule makes."""
import json

from conformance.entry_calls import cli, tool
from headrace import Headrace

SHARED = ".headrace/rules.yaml"
BUILT_IN = "built-in defaults"


def _project(tmp_path, rules, files, family_files=None):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    if rules is not None:
        (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for family, text in (family_files or {}).items():
        (tmp_path / ".headrace" / f"rules.{family}.yaml").write_text(text, encoding="utf-8")
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _rules(result, kind=None):
    """(type, rule_id, rule_source) of each finding, the keys read from the finding's own attributes"""
    return [(v.type, v.__dict__.get("rule_id"), v.__dict__.get("rule_source")) for v in result.violations
            if kind is None or v.type == kind]


def _check(root, path):
    return Headrace(str(root)).check_file(path)


# ---------- 4. A layer finding names its pair; two custom patterns give two ids; a built-in call the switch ----------

_LAYERS = ("layers:\n  - name: views\n    pattern: 'src/views/**'\n    forbidden_dependencies: [repositories]\n"
           "    forbidden_packages: [yaml]\n  - name: repositories\n    pattern: 'src/repositories/**'\n"
           "forbidden_packages: [requests]\n")
_PATTERNS = ("forbidden_patterns:\n  dangerous_calls: true\n  custom:\n    - id: no-print\n      regex: 'print\\('\n"
             "    - id: no-todo\n      regex: 'todo ='\n")
_VIEW = ("import requests\nimport yaml\nfrom src.repositories.store import load\n\n\n"
         "def show(text):\n    todo = print(load())\n    return eval(text) or todo\n")


def test_a_layer_finding_names_its_pair_and_each_package_entry_its_own(tmp_path):
    root = _project(tmp_path, _LAYERS, {"src/repositories/store.py": "def load():\n    return 1\n",
                                        "src/views/show.py": _VIEW})
    found = _rules(_check(root, "src/views/show.py"), "dependency")
    assert sorted(found) == sorted([
        ("dependency", "layers[views].forbidden_dependencies[repositories]", SHARED),
        ("dependency", "layers[views].forbidden_packages[yaml]", SHARED),
        ("dependency", "forbidden_packages[requests]", SHARED)])


def test_the_built_in_default_layers_are_named_as_the_built_in_defaults(tmp_path):
    root = _project(tmp_path, None, {"src/repositories/store.py": "def load():\n    return 1\n",
                                     "src/views/show.py": "from src.repositories.store import load\n\n\n"
                                                          "def show():\n    return load()\n"})
    assert _rules(_check(root, "src/views/show.py"), "dependency") == [
        ("dependency", "layers[views].forbidden_dependencies[repositories]", BUILT_IN)]


def test_layers_of_the_wrong_shape_are_a_refusal_and_the_built_in_layers_are_named_as_the_built_in_defaults(
        tmp_path):
    """A layers section of the wrong shape, where the built-in layers applied beside the file, is a refusal (design
    K1, line A1): the file is not used, and the built-in layers are named as the built-in defaults"""
    root = _project(tmp_path, "layers: 5\n", {"src/repositories/store.py": "def load():\n    return 1\n",
                                              "src/views/show.py": "from src.repositories.store import load\n\n\n"
                                                                   "def show():\n    return load()\n"})
    result = _check(root, "src/views/show.py")
    assert result.thresholds["source"] == BUILT_IN and len(_rules(result, "rules_file")) == 1
    assert _rules(result, "dependency") == [
        ("dependency", "layers[views].forbidden_dependencies[repositories]", BUILT_IN)]


def test_two_custom_patterns_give_two_ids_and_a_built_in_call_the_switch(tmp_path):
    root = _project(tmp_path, "layers: []\n" + _PATTERNS, {"src/run.py": _VIEW.split("\n\n\n")[1]})
    assert sorted(_rules(_check(root, "src/run.py"), "pattern")) == sorted([
        ("pattern", "forbidden_patterns.custom[no-print]", SHARED),
        ("pattern", "forbidden_patterns.custom[no-todo]", SHARED),
        ("pattern", "forbidden_patterns.dangerous_calls", SHARED)])


# ---------- 5. A style from languages, from a family file, from the built-in defaults; a limit from an entry ----------

_CAMEL_FAMILY = "naming:\n  functions: camelCase\n"


def test_a_style_from_languages_names_the_section_of_the_shared_file(tmp_path):
    root = _project(tmp_path, "layers: []\nlanguages:\n  python:\n    naming:\n      functions: camelCase\n",
                    {"src/a.py": "def do_thing():\n    return 1\n"})
    assert _rules(_check(root, "src/a.py"), "naming") == [
        ("naming", "naming.functions", ".headrace/rules.yaml: languages.python")]


def test_a_style_from_a_family_file_names_the_file(tmp_path):
    root = _project(tmp_path, "layers: []\n", {"src/a.py": "def do_thing():\n    return 1\n"},
                    {"python": _CAMEL_FAMILY})
    assert _rules(_check(root, "src/a.py"), "naming") == [("naming", "naming.functions", ".headrace/rules.python.yaml")]


def test_a_default_no_file_sets_is_the_built_in_defaults_beside_a_rules_file(tmp_path):
    root = _project(tmp_path, "layers: []\nsize:\n  max_file_lines: 400\n",
                    {"src/a.py": "def ShowCart():\n    return 1\n\n\nclass bad_name:\n    pass\n"})
    result = _check(root, "src/a.py")
    assert result.thresholds["source"] == SHARED
    assert _rules(result, "naming") == [("naming", "naming.functions", BUILT_IN), ("naming", "naming.classes", BUILT_IN)]


def test_a_limit_set_by_an_overrides_entry_names_the_entry_and_its_suffix_the_same_pattern(tmp_path):
    long_function = "def f():\n" + "    x = 1\n" * 6
    root = _project(tmp_path, "layers: []\noverrides:\n  - pattern: 'src/big.py'\n    max_function_lines: 3\n"
                              "  - pattern: 'src/other.py'\n    max_file_lines: 300\n",
                    {"src/big.py": long_function, "src/other.py": "def g():\n" + "    y = 2\n" * 80})
    big = _check(root, "src/big.py")
    assert _rules(big, "size") == [("size", "size.max_function_lines", "overrides 'src/big.py'")]
    assert big.violations[0].message.endswith("; set by overrides 'src/big.py'")  # ruling S-b: the same pattern
    # an entry that matches the file and does not set the key the finding is about leaves the level below
    assert ("size", "size.max_function_lines", BUILT_IN) in _rules(_check(root, "src/other.py"), "size")


def test_a_limit_of_size_overrides_names_its_entry_in_its_own_words(tmp_path):
    root = _project(tmp_path, "layers: []\nsize:\n  overrides:\n    - pattern: 'src/big.py'\n"
                              "      max_function_lines: 3\n", {"src/big.py": "def f():\n" + "    x = 1\n" * 6})
    assert _rules(_check(root, "src/big.py"), "size") == [
        ("size", "size.max_function_lines", "size.overrides 'src/big.py'")]


def test_a_naming_style_set_by_an_overrides_entry_names_the_entry(tmp_path):
    root = _project(tmp_path, "layers: []\noverrides:\n  - pattern: 'src/n.py'\n    functions: camelCase\n",
                    {"src/n.py": "def do_thing():\n    return 1\n\n\nclass bad_name:\n    pass\n"})
    result = _check(root, "src/n.py")
    assert _rules(result, "naming") == [("naming", "naming.functions", "overrides 'src/n.py'"),
                                        ("naming", "naming.classes", BUILT_IN)]
    assert [v.message.endswith("; set by overrides 'src/n.py'") for v in result.violations if v.type == "naming"] \
        == [True, False]


def test_each_size_finding_names_the_limit_its_message_is_about(tmp_path):
    methods = "class Big:\n" + "".join(f"    def m{i}(self):\n        return {i}\n" for i in range(4))
    nested = "def deep(a):\n    if a:\n        if a:\n            if a:\n                return 1\n    return 0\n"
    root = _project(tmp_path, "layers: []\nsize:\n  max_file_lines: 15\n  warn_file_lines: 10\n"
                              "  max_class_methods: 3\n  max_nesting: 1\n  max_function_lines: 4\n"
                              "  warn_function_lines: 3\n",
                    {"src/a.py": methods + "\n\n" + nested + "\n" * 2 + "".join(f"V_{i} = {i}\n" for i in range(5)),
                     "src/b.py": "".join(f"V_{i} = {i}\n" for i in range(12))})
    ids = {rule for _, rule, _ in _rules(_check(root, "src/a.py"), "size")}
    assert {"size.max_class_methods", "size.max_nesting", "size.max_function_lines", "size.max_file_lines"} <= ids
    assert {rule for _, rule, _ in _rules(_check(root, "src/b.py"), "size")} == {"size.warn_file_lines"}
    small = _project(tmp_path / "soft", "layers: []\nsize:\n  max_function_lines: 10\n  warn_function_lines: 3\n",
                     {"src/c.py": "def f():\n" + "    x = 1\n" * 5})
    assert _rules(_check(small, "src/c.py"), "size") == [("size", "size.warn_function_lines", SHARED)]


# ---------- 6. A custom pattern overridden by id in family rules names the family; its neighbour the shared file ----

def test_a_custom_pattern_names_the_source_of_the_entry_in_effect(tmp_path):
    rules = ("layers: []\nforbidden_patterns:\n  custom:\n    - id: aaa\n      regex: 'AAA'\n"
             "    - id: bbb\n      regex: 'BBB'\nlanguages:\n  python:\n    forbidden_patterns:\n      custom:\n"
             "        - id: aaa\n          regex: 'AAA'\n          message: from the family\n")
    root = _project(tmp_path, rules, {"src/a.py": "AAA = 1\nBBB = 2\n"})
    assert sorted(_rules(_check(root, "src/a.py"), "pattern")) == [
        ("pattern", "forbidden_patterns.custom[aaa]", ".headrace/rules.yaml: languages.python"),
        ("pattern", "forbidden_patterns.custom[bbb]", SHARED)]


# ---------- 7. parse_error, file, path and R's manifest findings carry neither key, at every entry point ----------

NO_RULE = ("parse_error", "file", "path")


def _no_keys(items):
    return all("rule_id" not in item and "rule_source" not in item for item in items)


def test_a_finding_no_rule_makes_carries_neither_key_at_every_entry_point(tmp_path):
    root = _project(tmp_path, "layers: []\n", {"src/broken.py": "def broken(:\n    return 1\n",
                                               "../outside/o.py": "V = 1\n"})
    guard = Headrace(str(root))
    for path in ("src/broken.py", "src/missing.py", "../outside/o.py"):
        api = [v for v in guard.check_file(path).violations if v.type in NO_RULE]
        assert api and _no_keys(v.__dict__ for v in api), path
        for name in ("check_file", "pre_flight_check"):
            answer = tool(root, name, {"file_path": path, "code": "V = (\n"} if name == "pre_flight_check"
                          else {"file_path": path})
            assert _no_keys(v for v in answer["violations"] if v["type"] in NO_RULE), (name, path)
    for command in ("check", "report"):  # a path that names nothing or lies outside is an error of the command line
        answer = json.loads(cli(root, command, "src/broken.py", "--format", "json")[1])
        found = [v for v in answer["violations"] if v["type"] in NO_RULE]
        assert found and _no_keys(found), command


def test_r_manifest_findings_carry_neither_key(tmp_path):
    root = _project(tmp_path, "language: r\n", {"DESCRIPTION": "Package: demo\nVersion: 0.1\n",
                                                "R/use.R": "library(dplyr)\nuse_it <- function() {\n  1\n}\n"})
    result = _check(root, "R/use.R")
    manifest = [v for v in result.violations if v.type == "dependency"]
    assert manifest and _no_keys(v.__dict__ for v in manifest)
    answer = json.loads(cli(root, "check", "R/use.R", "--format", "json")[1])
    assert _no_keys(v for v in answer["violations"] if v["type"] == "dependency")


# ---------- 8. The baseline: neither key enters it; a known finding stays known when its rule moves ----------

def test_a_baseline_knows_the_same_findings_after_the_rule_moves_to_a_family_file(tmp_path):
    root = _project(tmp_path, "layers: []\nnaming:\n  functions: camelCase\n",
                    {"src/a.py": "def do_thing():\n    return 1\n"})
    assert cli(root, "baseline")[0] == 0
    written = (root / ".headrace" / "baseline.json").read_text(encoding="utf-8")
    assert "rule_id" not in written and "rule_source" not in written
    before = _check(root, "src/a.py")
    assert [(v.__dict__.get("baseline"), v.__dict__.get("rule_source")) for v in before.violations
            if v.type == "naming"] == [("known", SHARED)]
    (root / ".headrace" / "rules.yaml").write_text("layers: []\nlanguage: python\n", encoding="utf-8")
    (root / ".headrace" / "rules.python.yaml").write_text(_CAMEL_FAMILY, encoding="utf-8")
    after = _check(root, "src/a.py")
    assert [(v.__dict__.get("baseline"), v.__dict__.get("rule_source")) for v in after.violations
            if v.type == "naming"] == [("known", ".headrace/rules.python.yaml")]


def test_a_known_size_finding_stays_known_when_an_overrides_entry_sets_its_limit(tmp_path):
    root = _project(tmp_path, "layers: []\nsize:\n  max_function_lines: 3\n",
                    {"src/big.py": "def f():\n" + "    x = 1\n" * 6})
    assert cli(root, "baseline")[0] == 0
    (root / ".headrace" / "rules.yaml").write_text(
        "layers: []\noverrides:\n  - pattern: 'src/big.py'\n    max_function_lines: 4\n", encoding="utf-8")
    after = _check(root, "src/big.py")
    assert [(v.__dict__.get("baseline"), v.__dict__.get("rule_source")) for v in after.violations
            if v.type == "size"] == [("known", "overrides 'src/big.py'")]


# ---------- 11. SARIF: the two properties on each result, ruleId unchanged; check_naming with and without a path ----

def test_sarif_gives_the_two_keys_as_properties_and_keeps_the_kind_as_rule_id(tmp_path):
    root = _project(tmp_path, "layers: []\n", {"src/a.py": "def DoThing():\n    return 1\n"})
    log = json.loads(cli(root, "check", "src/a.py", "--format", "sarif")[1])
    results = log["runs"][0]["results"]
    naming = [item for item in results if item["ruleId"] == "naming"]
    assert naming and all(item["properties"]["rule_id"] == "naming.functions"
                          and item["properties"]["rule_source"] == BUILT_IN for item in naming)
    others = [item for item in results if item["ruleId"] != "naming"]
    assert all({"rule_id", "rule_source"} <= set(item["properties"]) for item in others)


def test_check_naming_gives_the_keys_with_and_without_a_path(tmp_path):
    root = _project(tmp_path, "layers: []\noverrides:\n  - pattern: 'src/n.py'\n    functions: camelCase\n", {})
    with_path = tool(root, "check_naming", {"code": "def do_thing():\n    return 1\n", "file_path": "src/n.py"})
    assert [(v["rule_id"], v["rule_source"]) for v in with_path["violations"]] == [
        ("naming.functions", "overrides 'src/n.py'")]
    without = tool(root, "check_naming", {"code": "def DoThing():\n    return 1\n"})
    assert [(v["rule_id"], v["rule_source"]) for v in without["violations"]] == [("naming.functions", BUILT_IN)]
    api = Headrace(str(root)).check_naming("def DoThing():\n    return 1\n")
    assert [(v.__dict__.get("rule_id"), v.__dict__.get("rule_source")) for v in api] == [("naming.functions", BUILT_IN)]


def test_a_project_finding_of_the_r_section_names_the_r_familys_source(tmp_path):
    root = _project(tmp_path, "language: r\n", {"DESCRIPTION": "Package: demo\nVersion: 0.1\n",
                                                "R/f.R": "f <- function() {\n  1\n}\n"},
                    {"r": "r:\n  require:\n    renv_lock: true\n  entry_points: [run.R]\n"})
    answer = json.loads(cli(root, "check", ".", "--format", "json")[1])
    found = {(v["file"], v.get("rule_id"), v.get("rule_source")) for v in answer["violations"]
             if v["type"] == "script_structure"}
    assert found == {("renv.lock", "r.require", ".headrace/rules.r.yaml"),
                     ("run.R", "r.entry_points", ".headrace/rules.r.yaml")}
