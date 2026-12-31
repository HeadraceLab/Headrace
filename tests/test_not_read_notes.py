"""Every "not read" fact of the rules loader is said in the result (the designer's answers of 2026-12-07, 1c and 1e:
"a change in what a result says, caused by a setting that is not read, is said in the result"; "A loader warning that
goes to standard error once per process and into no result is a silence that a script and an agent never see").

One road (the lead's invariant A): the loader records a note where it warns, in its own words (no machine path; a
family file's note names the file as rules check does, the lead's Q2), and one function adds the notes to a result,
once each, where the set-aside note of size.overrides was added. The standard-error warnings stay as they are. The
class that joins is the lead's Q1 (b): every warning the rules loader writes about the rules file and the family files;
the renamed section written twice (BOTH_WRITTEN, NO_MAPPING: Q4) and the set-aside size.overrides, which the loader
writes no warning for, join through the same function; 1e: a value under size.overrides that is not a list."""
import json
import logging

import pytest

from conformance.entry_calls import cli, tool
from headrace import Headrace
from headrace.cli_rules import lint_rules

TOP = "overrides:\n  - {pattern: src/one.py, max_file_lines: 20, reason: one parser}\n"
NOT_A_LIST = "size.overrides is not read: overrides is used (a value that is not a list set aside)"
FAMILY_SOURCE = "languages.go is not read: rules.go.yaml is used"
# A wrong value of a key whose fallback checks as much (a key that loosens is a refusal: design K1, line A1)
WRONG = "naming:\n  ignore: 5\n"
WRONG_VALUE = "naming.ignore should be a string or a list of strings, ignored"
BOTH_WRITTEN = "test_coverage is not read: test_presence is used"
NO_MAPPING = "test_presence is not a mapping and is not read: test_coverage is read in its place"


def _project(root, rules: str, family: str = None):
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    if family is not None:
        (root / ".headrace" / "rules.go.yaml").write_text(family, encoding="utf-8")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src").mkdir()
    for name in ("one.py", "other.py"):
        (root / "src" / name).write_text("x = 1\n" * 15, encoding="utf-8")
    return root


def _notes(root, name: str = "src/other.py"):
    return list(Headrace(str(root)).check_file(name).skipped_checks)


@pytest.mark.parametrize("rules, family, said", [
    (WRONG, None, WRONG_VALUE),
    ("languages:\n  go:\n    size:\n      max_file_lines: 30\n", "size:\n  max_file_lines: 40\n", FAMILY_SOURCE),
    ("test_coverage:\n  enabled: false\ntest_presence:\n  enabled: true\n", None, BOTH_WRITTEN),
    ("test_coverage:\n  enabled: false\ntest_presence: 5\n", None, NO_MAPPING),
    (TOP + "size:\n  overrides: src/**\n", None, NOT_A_LIST),
], ids=["a wrong value", "the family file beside its section", "the renamed section written twice",
        "the new name no mapping", "size.overrides not a list"])
def test_each_fact_is_said_once_in_a_check_result(tmp_path, rules, family, said):
    assert _notes(_project(tmp_path / "p", rules, family)).count(said) == 1


def test_a_family_file_s_note_names_the_file_as_rules_check_does(tmp_path):
    root = _project(tmp_path / "p", "size:\n  max_file_lines: 300\n", "duplication:\n  enabled: maybe\n")
    said = [note for note in _notes(root) if "duplication.enabled" in note]
    assert len(said) == 1 and said[0].startswith("rules file .headrace/rules.go.yaml: duplication.enabled "), said


def test_no_note_carries_the_machine_s_path_for_rules_inside_the_project(tmp_path):
    root = _project(tmp_path / "p", WRONG, "duplication:\n  enabled: maybe\n")
    notes = _notes(root)
    assert len(notes) >= 2 and not [note for note in notes if str(tmp_path) in note], notes


def test_the_not_a_list_case_keeps_rules_check_s_error(tmp_path):
    root = _project(tmp_path / "p", TOP + "size:\n  overrides: src/**\n")
    assert [f["level"] for f in lint_rules(root) if "size.overrides is not read" in f["message"]] == ["error"]


def test_nothing_is_said_for_a_rules_file_the_loader_reads_whole(tmp_path):
    rules = "size:\n  max_file_lines: 300\ntest_presence:\n  enabled: true\n" + TOP
    assert _notes(_project(tmp_path / "p", rules)) == _notes(_project(tmp_path / "q", "size:\n  max_file_lines: 300\n"))


class _Records(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


# A rules file with a warning of every kind the shared loader writes about a setting whose fallback checks as much (a
# wrong value of a key that loosens is a refusal, design K1, line A1: no warning of it is left to say)
EVERY_KIND = """version: abc
scope: 5
scan:
  js_workspaces: 3
  js_aliases: no-thanks
naming:
  ignore: 5
  override_bases: 5
size:
  max_score: 300
duplication:
  enabled: maybe
  ignore: 5
  content:
    enabled: maybe
    ignore: 5
dependency_cycles:
  enabled: maybe
  commits: maybe
exemptions:
  - {pattern: src/one.py}
forbidden_patterns:
  ignore_names: 5
"""


def test_every_warning_the_loader_writes_about_the_rules_file_is_a_note_of_the_result(tmp_path):
    """Derived, not listed: each warning line of the load that names the rules file is, without its path prefix,
    a note of every result (and the warnings stay on the log, as before)"""
    root = _project(tmp_path / "p", EVERY_KIND)
    handler, logger = _Records(), logging.getLogger("headrace")
    logger.addHandler(handler)
    try:
        guard = Headrace(str(root))
        notes = guard.check_file("src/other.py").skipped_checks
    finally:
        logger.removeHandler(handler)
    prefix = f"rules file {root / '.headrace' / 'rules.yaml'}: "
    warned = [message[len(prefix):] for message in handler.messages if message.startswith(prefix)]
    assert len(warned) >= 15, handler.messages
    assert [said for said in warned if said not in notes] == [], notes


def test_the_api_s_skipped_checks_says_what_the_check_says(tmp_path):
    guard = Headrace(str(_project(tmp_path / "p", WRONG)))
    assert WRONG_VALUE in guard.skipped_checks("src/other.py", "x = 1\n")


def test_a_directory_s_text_says_each_note_once(tmp_path):
    root = _project(tmp_path / "p", WRONG)
    _, output = cli(root, "check", "src")
    assert output.count(WRONG_VALUE) == 1, output


# The three answers that changed silently: a project whose two files exceed the stricter limit only because the
# entries under size.overrides are set aside
SET_ASIDE = TOP + "size:\n  max_file_lines: 10\n  overrides:\n    - {pattern: src/other.py, max_file_lines: 20}\n"
SET_ASIDE_NOTE = "size.overrides is not read: overrides is used (1 entry set aside)"


def test_suggest_refactoring_s_size_suggestions_carry_the_notes(tmp_path):
    suggestions = Headrace(str(_project(tmp_path / "p", SET_ASIDE))).suggest_refactoring()
    sized = [item for item in suggestions if item["type"] == "large_file"]
    assert sized and all(item.get("skipped_checks") == [SET_ASIDE_NOTE] for item in sized), suggestions


def test_no_suggestion_carries_skipped_checks_under_rules_read_whole(tmp_path):
    suggestions = Headrace(str(_project(tmp_path / "p", "size:\n  max_file_lines: 10\n"))).suggest_refactoring()
    assert suggestions and not [item for item in suggestions if "skipped_checks" in item]


@pytest.mark.parametrize("name", ["suggest_refactoring", "analyze_architecture"])
def test_the_two_mcp_answers_end_with_the_notes(tmp_path, name):
    answer = tool(_project(tmp_path / "p", SET_ASIDE), name, {})
    # the notes end the answer, followed only by their count (the designer's answer 21 (a) of 2026-12-22)
    assert list(answer)[-2:] == ["skipped_checks", "skipped_checks_count"], answer
    assert answer["skipped_checks"] == [SET_ASIDE_NOTE] and answer["skipped_checks_count"] == 1, answer


@pytest.mark.parametrize("name", ["suggest_refactoring", "analyze_architecture"])
def test_the_two_mcp_answers_say_the_notes_with_no_suggestion_too(tmp_path, name):
    """A setting not read can take suggestions away: the answer says it with none left"""
    answer = tool(_project(tmp_path / "p", WRONG), name, {})
    assert answer["skipped_checks"] == [WRONG_VALUE], answer


@pytest.mark.parametrize("name", ["suggest_refactoring", "analyze_architecture"])
def test_the_two_mcp_answers_have_no_key_under_rules_read_whole(tmp_path, name):
    assert "skipped_checks" not in tool(_project(tmp_path / "p", "size:\n  max_file_lines: 10\n"), name, {})


def test_report_s_suggestions_carry_the_notes_in_json_and_markdown(tmp_path):
    root = _project(tmp_path / "p", SET_ASIDE)
    report = json.loads(cli(root, "report", "--format", "json")[1])
    sized = [item for item in report["suggestions"] if item["type"] == "large_file"]
    assert sized and all(item["skipped_checks"] == [SET_ASIDE_NOTE] for item in sized), report["suggestions"]
    _, markdown = cli(root, "report", "--format", "markdown")
    section = markdown.split("## Refactoring Suggestions", 1)[1].split("\n## ", 1)[0]
    assert section.count(f"- Skipped: {SET_ASIDE_NOTE}") == 1, section


def test_a_file_the_checks_leave_out_carries_the_notes_in_the_check_and_the_api(tmp_path):
    """Every result carries the notes, one whose checks did not run too (the look's H2, the lead's ruling of 2026-12-08:
    the documents say "every check result"); the API's list is the check's"""
    guard = Headrace(str(_project(tmp_path / "p", "scope: [src/one.py]\n" + WRONG)))
    said = guard.check_new_code("src/other.py", "x = 1\n").skipped_checks
    assert said == ["file outside scope", WRONG_VALUE] and guard.skipped_checks("src/other.py", "x = 1\n") == said
    assert WRONG_VALUE in guard.skipped_checks("src/one.py", "x = 1\n")


def _refusals(result) -> list:
    return [v.message for v in result.violations if v.type == "rules_file"]


def test_a_wrong_language_is_a_refusal_the_result_says(tmp_path):
    """language: golang could leave the Go files unchecked (the detected languages are Python): a refusal (design K1,
    line A1), where the result said with a note that the setting was not read (the look's probe8); the Go file's
    result fails with the rules file's finding"""
    root = _project(tmp_path / "p", "language: golang\n")
    (root / "src" / "a.go").write_text("package a\n", encoding="utf-8")
    result = Headrace(str(root)).check_file("src/a.go")
    said = _refusals(result)
    assert len(said) == 1 and "(language at line 1 is 'golang'; a right value is " in said[0], said
    assert not [note for note in result.skipped_checks if note.startswith("language should be")], result.skipped_checks


def test_a_wrong_gitignore_switch_is_a_refusal_the_result_says(tmp_path):
    """scan.gitignore: maybe could leave files out: a refusal (design K1, line A1), where the default (true) applied
    with a note; the ignored file's result fails with the rules file's finding"""
    root = _project(tmp_path / "p", "scan:\n  gitignore: maybe\n")
    (root / ".gitignore").write_text("src/other.py\n", encoding="utf-8")
    result = Headrace(str(root)).check_file("src/other.py")
    said = _refusals(result)
    assert len(said) == 1 and "(scan.gitignore at line 2 is 'maybe'; a right value is true or false)" in said[0], said
    assert result.skipped_checks == ["file ignored by .gitignore"], result.skipped_checks


ENFORCEMENT_CASES = [
    ("enforcement.json", '{"enforcement": {"ignore_patterns": 5}}',
     "enforcement layer configuration enforcement.json: ignore_patterns should be a string or a list of strings, "
     "ignored"),
    ("enforcement.json", '{"enforcement": {"enabled": "maybe"}}',
     "enforcement layer configuration enforcement.json: enabled should be true or false, treated as true (the "
     "enforcement layer blocks as usual)"),
]


@pytest.mark.parametrize("name, text, said", ENFORCEMENT_CASES, ids=["ignore_patterns", "enabled"])
def test_the_enforcement_loader_s_warnings_are_notes_too(tmp_path, name, text, said):
    """The look's H1, the lead's ruling of 2026-12-08 (Q3 reversed): the enforcement section's settings not read join
    the one road, in a check result and in enforcement_check's answer"""
    root = _project(tmp_path / "p", text if name == "rules.yaml" else "size:\n  max_file_lines: 300\n")
    if name != "rules.yaml":
        (root / ".headrace" / name).write_text(text, encoding="utf-8")
    assert _notes(root).count(said) == 1
    answer = tool(root, "enforcement_check", {"file_path": "src/new.py", "content": "x = 1\n"})
    assert said in json.dumps(answer), answer


@pytest.mark.parametrize("name, text, said", [
    ("enforcement.json", '{"enforcement": {"rules": "x"}}', "enforcement.rules at line 1 is 'x'"),
    ("enforcement.json", '{"enforcement": 5}', "enforcement at line 1 is 5"),
    ("rules.yaml", "enforcement:\n  rules: x\n", "enforcement.rules at line 2 is 'x'"),
], ids=["rules no list", "section no mapping", "in rules.yaml"])
def test_a_mistake_in_the_enforcement_settings_that_would_loosen_the_gate_is_a_refusal(tmp_path, name, text, said):
    """Rules that are no list, or a section that is no mapping, held the rules that block: a refusal (design K1, line
    A1), where the default rules applied with a note; the check result and enforcement_check's answer fail with the
    file's finding"""
    root = _project(tmp_path / "p", text if name == "rules.yaml" else "size:\n  max_file_lines: 300\n")
    if name != "rules.yaml":
        (root / ".headrace" / name).write_text(text, encoding="utf-8")
    found = _refusals(Headrace(str(root)).check_file("src/other.py"))
    assert len(found) == 1 and f".headrace/{name} cannot be loaded ({said}" in found[0], found
    answer = tool(root, "enforcement_check", {"file_path": "src/new.py", "content": "x = 1\n"})
    assert [v for v in answer["violations"] if v["type"] == "rules_file" and said in v["message"]], answer


def test_an_enforcement_file_that_cannot_be_parsed_is_the_finding_not_a_note(tmp_path):
    root = _project(tmp_path / "p", "size:\n  max_file_lines: 300\n")
    (root / ".headrace" / "enforcement.json").write_text("{not json", encoding="utf-8")
    result = Headrace(str(root)).check_file("src/other.py")
    assert not [note for note in result.skipped_checks if "enforcement layer configuration" in note]
    assert [v for v in result.violations if v.type == "rules_file"]


def test_every_size_suggestion_carries_the_notes(tmp_path):
    """Two files over the stricter limit: both suggestions carry them (the look's R04)"""
    rules = TOP + "size:\n  max_file_lines: 10\n  overrides:\n    - {pattern: src/other.py, max_file_lines: 20}\n"
    root = _project(tmp_path / "p", rules)
    (root / "src" / "third.py").write_text("x = 1\n" * 15, encoding="utf-8")
    sized = [item for item in Headrace(str(root)).suggest_refactoring() if item["type"] == "large_file"]
    assert len(sized) >= 2 and all(item.get("skipped_checks") == [SET_ASIDE_NOTE] for item in sized), sized


def test_an_old_name_that_is_read_is_no_note(tmp_path):
    """test_coverage alone is read under its old name: the setting IS read (the look's R05)"""
    notes = _notes(_project(tmp_path / "p", "test_coverage:\n  enabled: false\n"))
    assert not [note for note in notes if "test_coverage" in note or "test_presence" in note], notes


def test_a_dropped_reason_is_no_note(tmp_path):
    """A reason that is not a string is ignored with a warning, and changes nothing a result says: no note (the
    lead's ruling of 2026-12-08 on the look's L3; his rule is "a change in what a result says")"""
    notes = _notes(_project(tmp_path / "p", "overrides:\n  - {pattern: src/one.py, max_file_lines: 20, reason: 5}\n"))
    assert not [note for note in notes if "reason" in note], notes


def test_a_family_file_beside_an_outside_config_is_shown_as_rules_check_shows_it(tmp_path):
    """--config outside the project: the note names the family file through rules check's one function, as given (the
    person's own input echoed back, as thresholds.source does; the lead's ruling on M2 of 2026-12-08)"""
    root = _project(tmp_path / "p", "size:\n  max_file_lines: 300\n")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "rules.yaml").write_text("duplication:\n  enabled: true\n", encoding="utf-8")
    (outside / "rules.go.yaml").write_text("duplication:\n  enabled: maybe\n", encoding="utf-8")
    notes = Headrace(str(root), config_path=str(outside / "rules.yaml")).check_file("src/other.py").skipped_checks
    shown = str(outside / "rules.go.yaml")  # as given: the --config's own directory, as the person typed it
    assert [note for note in notes if "duplication.enabled" in note] == [
        f"rules file {shown}: duplication.enabled should be true or false, using the value of the shared rules"], notes


@pytest.mark.parametrize("name, words", [("rules.zzz.yaml", "is not named for a language family, ignored"),
                                         ("rules.javascript.yaml", "is reserved, not read")])
def test_a_family_file_that_is_not_read_is_named_in_the_project(tmp_path, name, words):
    root = _project(tmp_path / "p", "size:\n  max_file_lines: 300\n")
    (root / ".headrace" / name).write_text("size: {}\n", encoding="utf-8")
    said = [note for note in _notes(root) if words in note]
    assert len(said) == 1 and said[0].startswith(f"rules file .headrace/{name} {words}"), said


@pytest.mark.parametrize("rules, path, first", [
    (WRONG, "src/other.py", []),
    ("scope: [src/one.py]\n" + WRONG, "src/other.py", ["file outside scope"]),
], ids=["names checked", "a file the checks leave out"])
def test_check_naming_ends_with_the_notes_in_the_api_and_the_tool(tmp_path, rules, path, first):
    """The lead's ruling of 2026-12-08 on check_naming: his rule reaches every answer a setting not read can change (a
    naming override set aside changes what check_naming says), so its skipped_checks end with the notes too"""
    root = _project(tmp_path / "p", rules)
    assert Headrace(str(root)).naming_skips("x = 1\n", path) == [*first, WRONG_VALUE]
    answer = tool(root, "check_naming", {"code": "x = 1\n", "file_path": path})
    assert answer["skipped_checks"] == [*first, WRONG_VALUE], answer


def test_check_dependency_s_answer_ends_with_the_notes(tmp_path):
    """check_dependency's answer says the settings not read (the look's second read, probe9; the lead's ruling of
    2026-12-08); its example was a layer without a pattern, which is a refusal now (design K1, line A1)"""
    root = _project(tmp_path / "p", WRONG)
    answer = tool(root, "check_dependency", {"source": "src/one.py", "target": "src/other.py"})
    # the notes end the answer, followed only by their count (and bound) and the records of cuts that K3's layout
    # puts right after them
    from headrace.core_result_layouts import MCP_SKIPS
    keys = list(answer)
    after = keys[keys.index("skipped_checks") + 1:]
    assert after == [key for key in ("skipped_checks_count", "skipped_checks_omitted",
                                     *(entry.split("@")[0] for entry in MCP_SKIPS)) if key in answer], answer
    assert answer["skipped_checks"] == [WRONG_VALUE], answer


def test_check_dependency_s_answer_has_no_notes_under_rules_read_whole(tmp_path):
    answer = tool(_project(tmp_path / "p", "size:\n  max_file_lines: 300\n"), "check_dependency",
                  {"source": "src/one.py", "target": "src/other.py"})
    assert "skipped_checks" not in answer, answer


def test_a_directory_with_no_file_says_the_notes(tmp_path):
    """A directory's notes are not only its files': the directory result carries the loader's notes itself"""
    root = _project(tmp_path / "p", WRONG)
    (root / "empty").mkdir()
    _, output = cli(root, "check", "empty")
    assert output.count(WRONG_VALUE) == 1, output
    assert WRONG_VALUE in json.loads(cli(root, "check", "empty", "--format", "json")[1])["skipped_checks"]
