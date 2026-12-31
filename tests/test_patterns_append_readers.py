"""The readers of test_presence.patterns' append form (the stream append's rows A6, A7, A9, A11 to A13): where the form
is read comes from the key table's list-mode column for every list (the three suppressing lists refuse it in the
shared file); a list and append together in one key is a wrong value at both levels; the schema, rules check and the
deviations read the one form the loader keeps."""
import pytest
import yaml

from conformance.schema_subset import errors
from headrace import Headrace
from headrace.cli_rules import lint_rules
from headrace import config_keys
from headrace.config_keys import APPEND, LIST_MODES, ROWS, SUPPRESSING_LISTS
from headrace.config_schema import family_schema, rules_schema
from headrace.mcp_deviations import deviations
from headrace.tools.enforcement_tools import EnforcementStatusTool
from test_patterns_append import PY, PY_SOURCES, write

# the mode of a list that takes the append form at every level (named so that the tests fail one by one before it)
APPEND_EVERY_LEVEL = getattr(config_keys, "APPEND_EVERY_LEVEL", "replace or append, at every level")
LISTS = [key for key in ROWS if key.list_mode is not None]
APPENDED = {"append": ["check_{stem}.py"]}


def _messages(root):
    return [finding["message"].removeprefix("rules file .headrace/rules.yaml: ") for finding in lint_rules(root)]


# ---------- A6: the key table says where the form is read ----------

def test_a6_the_list_modes_of_the_column():
    assert APPEND_EVERY_LEVEL in LIST_MODES
    assert {key.path for key in LISTS if key.list_mode == APPEND_EVERY_LEVEL} == {"test_presence.patterns"}
    assert SUPPRESSING_LISTS == ("naming.ignore", "duplication.ignore", "forbidden_patterns.ignore_names")


@pytest.mark.parametrize("key", LISTS, ids=[key.path for key in LISTS])
def test_a6_every_list_takes_the_append_form_where_its_list_mode_says(tmp_path, key):
    """The guard of the class: for every list of the table, the loader keeps {append: [...]} in the shared file only
    for a list whose mode takes it at every level, and in a family's rules for both append modes"""
    section, name = key.path.split(".", 1)
    family = key.families[0]
    write(tmp_path / "shared", ["pkg/a.py"], {section: {name: {"append": ["x"]}}})
    config = Headrace(str(tmp_path / "shared"), language="python", baseline=False).config
    assert isinstance((config.get(section) or {}).get(name), dict) == (key.list_mode == APPEND_EVERY_LEVEL)
    write(tmp_path / "family", ["pkg/a.py"], {"languages": {family: {section: {name: {"append": ["x"]}}}}})
    config = Headrace(str(tmp_path / "family"), language="python", baseline=False).config
    held = ((config.get("languages") or {}).get(family) or {}).get(section) or {}
    assert isinstance(held.get(name), dict) == (key.list_mode in (APPEND, APPEND_EVERY_LEVEL))


@pytest.mark.parametrize("path", SUPPRESSING_LISTS)
def test_a6_a_suppressing_list_refuses_append_in_the_shared_file_as_before(tmp_path, path):
    section, name = path.split(".")
    write(tmp_path, ["pkg/a.py"], {section: {name: {"append": ["x"]}}})
    # a refusal naming the key (its words: test_l5_the_shared_refusal_is_one_message_that_says_why)
    assert any(message.startswith(path) and message.endswith("ignored") for message in _messages(tmp_path))


@pytest.mark.parametrize("path", SUPPRESSING_LISTS)
def test_l5_the_shared_refusal_is_one_message_that_says_why(tmp_path, path):
    """The review's L5 (class A): the three suppressing lists refuse {append: [...]} in the shared file by one
    refusal read from the key table, whose message says why and names the family's rules as the place of the form"""
    section, name = path.split(".")
    write(tmp_path, ["pkg/a.py"], {section: {name: {"append": ["x"]}}})
    assert f"{path}: {{append: [...]}} adds to the level below, which the shared rules do not have: write it in a " \
           "family's rules (rules.<family>.yaml or languages.<family>), ignored" in _messages(tmp_path)


# ---------- A7: a list and append together in one key is a wrong value ----------

WRONG = {"append-beside-a-list": {"append": ["check_{stem}.py"], "list": ["{stem}_spec.py"]},
         "append-beside-another-key": {"append": ["check_{stem}.py"], "replace": True},
         "a-list-holding-append": ["check_{stem}.py", {"append": ["{stem}_spec.py"]}],
         "append-not-a-list": {"append": "check_{stem}.py"},
         "append-unknown-placeholder": {"append": ["check_{file}.py"]}}


@pytest.mark.parametrize("value", list(WRONG.values()), ids=list(WRONG))
def test_a7_a_wrong_value_in_the_shared_file_is_a_refusal(tmp_path, value):
    """The built-in names could take a file for a test the written ones would not: a refusal (design K1, line A1)"""
    write(tmp_path, PY, {"test_presence": {"patterns": value}})
    assert any("would loosen the gate" in message and "(test_presence.patterns at line " in message
               for message in _messages(tmp_path)), _messages(tmp_path)


@pytest.mark.parametrize("value", list(WRONG.values()), ids=list(WRONG))
def test_a7_a_wrong_value_in_family_rules_is_a_refusal(tmp_path, value):
    write(tmp_path, PY, {"test_presence": {"patterns": APPENDED}, "languages": {"python": {
        "test_presence": {"patterns": value}}}})
    assert any("would loosen the gate" in message and "(languages.python.test_presence.patterns at line " in message
               for message in _messages(tmp_path)), _messages(tmp_path)


def test_a7_the_checker_given_a_wrong_value_directly_uses_the_default_names(tmp_path):
    from headrace.checkers.coverage import TestCoverageChecker
    write(tmp_path, PY)
    for value in WRONG.values():
        checker = TestCoverageChecker(tmp_path, "python", {"patterns": value}, gitignore=None)
        assert checker.check("pkg/alpha.py") == [] and checker.check("pkg/beta.py") != []


def test_a10_the_checker_given_the_append_form_directly_adds_it(tmp_path):
    from headrace.checkers.coverage import TestCoverageChecker
    write(tmp_path, PY)
    checker = TestCoverageChecker(tmp_path, "python", {"patterns": APPENDED}, gitignore=None)
    assert [checker.check(rel) == [] for rel in PY_SOURCES] == [True, True, False]


# ---------- A11: the schema ----------

def test_a11_the_shared_schema_takes_append_for_the_patterns_only():
    schema = rules_schema()
    assert errors(schema, {"test_presence": {"patterns": APPENDED}}) == []
    for path in SUPPRESSING_LISTS:
        section, name = path.split(".")
        assert errors(schema, {section: {name: {"append": ["x"]}}}) != []
    for value in WRONG.values():
        if value != {"append": ["check_{file}.py"]}:  # a placeholder is the loader's to judge, as for a list
            assert errors(schema, {"test_presence": {"patterns": value}}) != [], value


@pytest.mark.parametrize("family", ["python", "go"])
def test_a11_a_family_schema_takes_append_for_the_patterns_and_the_suppressing_lists(family):
    schema = family_schema(family)
    assert errors(schema, {"test_presence": {"patterns": APPENDED}}) == []
    assert errors(schema, {"naming": {"ignore": {"append": ["x"]}}}) == []
    assert errors(schema, {"test_presence": {"patterns": WRONG["append-beside-a-list"]}}) != []


# ---------- A12, A13: rules check and the deviations ----------

def test_a12_rules_check_takes_the_form_at_both_levels(tmp_path):
    write(tmp_path, PY, {"test_presence": {"patterns": APPENDED},
                         "languages": {"python": {"test_presence": {"patterns": {"append": ["{stem}_spec.py"]}}}}})
    assert [message for message in _messages(tmp_path) if "test_presence" in message] == []


def test_a12_the_family_view_shows_the_form_in_effect(tmp_path):
    write(tmp_path, PY, {"test_presence": {"patterns": APPENDED}})
    lines = [finding["message"] for finding in lint_rules(tmp_path, families=True)]
    assert any(line.startswith('python: test_presence.patterns = {"append": ["check_{stem}.py"]} (.headrace/rules.yaml')
               for line in lines), lines


def test_a13_enforcement_status_lists_the_form_with_its_source(tmp_path):
    write(tmp_path, PY, {"test_presence": {"patterns": APPENDED}})
    status = EnforcementStatusTool().execute_tool(Headrace(str(tmp_path)), {})
    assert {"key": "test_presence.patterns", "value": APPENDED, "source": ".headrace/rules.yaml"} in status["deviations"]


def test_a13_the_instructions_treat_the_form_as_a_list(tmp_path):
    """The key's instructions column is never (ruling Q9): the instructions name neither a list nor the append form;
    their count of what enforcement_status lists ("and N more") reads the same predicate, sets_something"""
    from headrace.config_keys import row
    assert row("test_presence.patterns").instructions == "never"
    lines = {}
    for name, value in (("list", ["check_{stem}.py"]), ("append", APPENDED)):
        write(tmp_path / name, PY, {"test_presence": {"patterns": value}})
        lines[name] = [item.path for item in deviations(Headrace(str(tmp_path / name)))]
    assert lines["append"] == lines["list"] and "test_presence.patterns" not in lines["append"]


def test_a9_the_effective_rules_hold_the_form_the_checker_reads(tmp_path):
    """One function gives the list at a level: the effective rules of each case are the checker's input"""
    write(tmp_path, ["pkg/a.py", "svc/b.go"], {"test_presence": {"patterns": ["check_{stem}.py"]}, "languages": {
        "go": {"test_presence": {"patterns": {"append": ["{stem}_check_test.go"]}}},
        "python": {"test_presence": {"patterns": {"append": ["{stem}_spec.py"]}}}}})
    guard = Headrace(str(tmp_path), language="python,go", baseline=False)
    assert guard.rules_for_language("python")["test_presence"]["patterns"] == ["check_{stem}.py", "{stem}_spec.py"]
    assert guard.rules_for_language("go")["test_presence"]["patterns"] == {"append": ["{stem}_check_test.go"]}


# The places outside config_lists where the word append is no key of the form (an argparse action, a Swift token)
NOT_THE_FORM = {"cli.py": 'action="append"', "swift_manifest.py": '("id", "append")'}


def test_a9_every_reader_of_the_form_goes_through_config_lists():
    """The guard of the class (the review's L3): no module but config_form names the form's key, in any spelling (the
    name APPEND_KEY, the word as a string); readers test the form through config_form.appended, the writer of init
    builds it through config_form.append_form and the schema through config_form.form_schema and FORM_WRITTEN"""
    import pathlib
    import re
    root = pathlib.Path(__file__).resolve().parent.parent / "src" / "headrace"
    spelled = re.compile(r"APPEND_KEY|[\"']append[\"']")
    found = []
    for path in sorted(root.rglob("*.py")):
        if path.name == "config_form.py":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if spelled.search(line) and not (path.name in NOT_THE_FORM and NOT_THE_FORM[path.name] in line):
                found.append(f"{path.relative_to(root)}:{number}")
    assert found == []


def test_a8_yaml_of_the_designer_s_example_is_read(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(
        'test_presence:\n  patterns:\n    append: ["{stem}Fixture.cs"]\n', encoding="utf-8")
    (tmp_path / "a.py").write_text("X = 1\n", encoding="utf-8")
    assert Headrace(str(tmp_path), baseline=False).config["test_presence"]["patterns"] == {"append": ["{stem}Fixture.cs"]}
    assert yaml.safe_load((tmp_path / ".headrace" / "rules.yaml").read_text())["test_presence"]["patterns"]


def test_a12_rules_check_lints_the_entries_of_a_family_append(tmp_path):
    """The family lint reads an append form's entries through config_lists.appended (A9): a suppressing list's
    entry that cannot match a name is named as in a list"""
    write(tmp_path, ["pkg/a.py"], {"languages": {"python": {"naming": {"ignore": {"append": ["pkg/legacy_*"]}}}}})
    assert "languages.python.naming.ignore pattern 'pkg/legacy_*' contains '/' and never matches a name" in _messages(
        tmp_path)
