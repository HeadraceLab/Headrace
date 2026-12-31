"""The general line of the custom patterns (ledger row N-23, the designer's answer 3 of 2026-12-17: "Reading (a) puts one
true sentence in the result: 'N custom patterns passed the test for backtracking; they run without a time limit.'",
with a pointer to the GUIDE item; the lead's rulings of 2026-12-18 on the case where no separate process can be
started and on the mixed case).

A custom pattern that passes both admissions (the static reading and the test for backtracking) can still be slow on
a text the test does not build (kind 3: `(?:[qx]y|x|y)+$`, slow on `xyxy...`), and it cannot be told from an honest
pattern by its text. Until the custom patterns run with a time limit, every check of a project whose rules hold a
custom pattern in use says so once, with their number: in the loader's log, among the notes of every result (a check
of a file, a directory's own result, each item of a report, the MCP tools, the command line) and as an info line of
rules check. One line for a check: the sentence of the patterns that passed the test, the sentence of those that were
not tested (no separate process could be started), or, when both kinds are in use, one sentence that holds both
counts. No line for a project without a custom pattern in use.

The pathological regex below runs only inside the probe's subprocess, never in this interpreter.
"""
import json
import logging

import pytest

from headrace import repository_regex  # the one exchange with a limited child (it starts the probe's child)
from headrace.checkers import patterns, regex_probe
from headrace.config import ConfigManager
from headrace.config_lint import lint_rules

KEY = "forbidden_patterns.custom: "
POINTER = "(see the list of parts known not to be linear in docs/GUIDE.md's Known limitations)"
PASSED_TWO = (f"{KEY}2 custom patterns passed the test for backtracking; they run without a time limit {POINTER}")
PASSED_ONE = (f"{KEY}1 custom pattern passed the test for backtracking; it runs without a time limit {POINTER}")
UNTESTED_TWO = (f"{KEY}2 custom patterns were not tested for backtracking (no separate process could be started); "
                f"they run without a time limit {POINTER}")
UNTESTED_ONE = (f"{KEY}1 custom pattern was not tested for backtracking (no separate process could be started); "
                f"it runs without a time limit {POINTER}")
MIXED_ONE_ONE = (f"{KEY}1 custom pattern passed the test for backtracking and 1 was not tested (no separate process "
                 f"could be started); they run without a time limit {POINTER}")
NINTH = r"b+c+d+e+f+g+h+i+(a|aa)+$"  # kind 1: in use, warned by its own line; counted here too
SLOW_ALTERNATION = "(a|aa)+$"  # passes the static reading; does not finish on its test line (run in the child only)


@pytest.fixture(autouse=True)
def _fresh_probe_cache():
    patterns._probe_verdicts.clear()
    yield
    patterns._probe_verdicts.clear()


def _rules(*items, tail=""):
    lines = ["forbidden_patterns:", "  custom:"]
    for name, regex, *enabled in items:
        lines += [f"    - id: {name}", f"      regex: '{regex}'"]
        lines += [f"      enabled: {enabled[0]}"] if enabled else []
    return "\n".join(lines) + "\ntest_presence:\n  enabled: false\n" + tail


def _project(tmp_path, rules, extra=None):
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "a.py").write_text("x = 1\n", encoding="utf-8")
    if rules is not None:
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for name, text in (extra or {}).items():
        (root / name).write_text(text, encoding="utf-8")
    return root


def _general(lines):
    return [line for line in lines if KEY in line and "time limit" in line and "item '" not in line]


def _result_notes(root):
    from headrace import Headrace
    return Headrace(str(root)).check_file(str(root / "a.py")).skipped_checks


def _logged(root, caplog):
    with caplog.at_level(logging.INFO, logger="headrace"):
        ConfigManager(root).config
    return [record.getMessage() for record in caplog.records]


def test_the_line_of_the_patterns_that_passed_is_given_once_on_the_loader_s_road_and_in_a_result(tmp_path, caplog):
    """Two patterns in use (one of them warned for a budget of the test, kind 1), one switched off: N is 2, in the
    log, the result's notes and rules check (an info). Mutants: no line; the switched-off one counted; the warned one
    left out; the line given twice"""
    root = _project(tmp_path, _rules(("wide", NINTH), ("todo", r"\bTODO\b"), ("switched", "FIXME", "false")))
    assert _general(_logged(root, caplog)) == [PASSED_TWO]
    assert _general(_result_notes(root)) == [PASSED_TWO]
    findings = [f for f in lint_rules(root) if KEY in f["message"] and "item '" not in f["message"]]
    assert [(f["level"], f["message"]) for f in findings] == [("info", PASSED_TWO)], findings


def test_one_pattern_is_said_in_the_singular(tmp_path):
    """Mutant: the plural for one"""
    root = _project(tmp_path, _rules(("todo", r"\bTODO\b")))
    assert _general(_result_notes(root)) == [PASSED_ONE]


@pytest.mark.parametrize("rules", [None, "test_presence:\n  enabled: false\n",
                                   _rules(("switched", "FIXME", "false")),
                                   _rules(("slow", SLOW_ALTERNATION))])
def test_no_line_without_a_custom_pattern_in_use(tmp_path, caplog, rules):
    """No rules file; rules without custom patterns; every pattern switched off; the only pattern skipped by the test.
    Mutant: a line for N = 0"""
    root = _project(tmp_path, rules)
    assert _general(_logged(root, caplog)) == []
    assert _general(_result_notes(root)) == []
    assert _general(f["message"] for f in lint_rules(root)) == []


def test_the_shared_rules_the_languages_section_and_a_family_file_are_counted_together(tmp_path):
    """One line for the check, whatever level wrote the patterns. Mutants: only the shared file's counted; one line
    for each level"""
    rules = _rules(("todo", r"\bTODO\b"),
                   tail="languages:\n  go:\n    forbidden_patterns:\n      custom:\n        - id: nopanic\n"
                        "          regex: 'panic\\('\n")
    family = "forbidden_patterns:\n  custom:\n    - id: noprint\n      regex: 'print\\('\n"
    root = _project(tmp_path, rules, {".headrace/rules.python.yaml": family})
    notes = _result_notes(root)
    assert _general(notes) == [f"{KEY}3 custom patterns passed the test for backtracking; they run without a time "
                               f"limit {POINTER}"], notes


def test_a_pattern_switched_off_in_the_shared_rules_and_on_in_a_family_is_counted(tmp_path):
    """A family's entry that only switches a shared one (id, enabled) makes it run in that family. Mutant: an entry
    counted only where its regex is written"""
    rules = _rules(("todo", r"\bTODO\b", "false"),
                   tail="languages:\n  python:\n    forbidden_patterns:\n      custom:\n        - id: todo\n"
                        "          enabled: true\n")
    root = _project(tmp_path, rules)
    assert _general(_result_notes(root)) == [PASSED_ONE]


def test_a_pattern_switched_on_only_for_a_family_its_languages_leave_out_is_not_counted(tmp_path):
    """A shared pattern for Go only, switched off, and switched on for the Python family: it runs on no file. Mutant:
    the pattern's languages not asked"""
    rules = _rules(("todo", r"\bTODO\b", "false"),
                   tail="languages:\n  python:\n    forbidden_patterns:\n      custom:\n        - id: todo\n"
                        "          enabled: true\n").replace("      enabled: false\n", "      enabled: false\n"
                                                              "      languages: [go]\n", 1)
    root = _project(tmp_path, rules)
    assert _general(_result_notes(root)) == []
    on_for_go = rules.replace("  python:\n", "  go:\n")
    assert _general(_result_notes(_project(tmp_path / "go", on_for_go))) == [PASSED_ONE]


def test_where_no_separate_process_can_be_started_the_line_says_the_patterns_were_not_tested(tmp_path, caplog,
                                                                                               monkeypatch):
    """The lead's ruling of 2026-12-18 (b): "passed the test" would be false there. Mutants: the passed sentence
    given; no line"""
    from headrace import parse_isolation
    monkeypatch.setattr(parse_isolation, "python_child_check", lambda: (False, "sys.executable is empty"))
    root = _project(tmp_path, _rules(("todo", r"\bTODO\b"), ("x", "x+")))
    assert _general(_logged(root, caplog)) == [UNTESTED_TWO]
    assert _general(_result_notes(root)) == [UNTESTED_TWO]
    assert [f["level"] for f in lint_rules(root) if f["message"] == UNTESTED_TWO] == ["info"]


def test_where_the_process_cannot_be_started_one_pattern_is_said_in_the_singular(tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise OSError(24, "Too many open files")
    monkeypatch.setattr(repository_regex.subprocess, "Popen", refuse)
    root = _project(tmp_path, _rules(("todo", r"\bTODO\b")))
    assert _general(_result_notes(root)) == [UNTESTED_ONE]


def test_a_first_child_answers_and_a_later_one_cannot_be_started_one_line_holds_both_counts(tmp_path, monkeypatch):
    """The first child answers for TODO, gives no answer for the slow alternation within its own limit (remembered,
    skipped) and is killed; the child started for the rest is refused, so FIXME is used untested. One line, both
    counts (the lead's ruling of 2026-12-18 (a)); never the two sentences. Mutants: the untested one counted as
    passed; two lines"""
    from headrace import parse_isolation
    monkeypatch.setattr(regex_probe, "PROBE_PATTERN_SECONDS", 0.3)
    # the interpreter's own check (it starts a process through Popen too) made before the count, so that the first
    # start counted is the probe's
    assert parse_isolation.python_child_check()[0] is True
    real, started = repository_regex.subprocess.Popen, []

    def first_only(*args, **kwargs):
        started.append(1)
        if len(started) > 1:
            raise OSError(24, "Too many open files")
        return real(*args, **kwargs)
    monkeypatch.setattr(repository_regex.subprocess, "Popen", first_only)
    root = _project(tmp_path, _rules(("todo", "TODO"), ("slow", SLOW_ALTERNATION), ("fixme", "FIXME")))
    config = ConfigManager(root).config
    assert [item["id"] for item in config["forbidden_patterns"]["custom"]] == ["todo", "fixme"]
    assert len(started) == 2  # (FIXME's untested state is not kept: the next load asks again, and is refused again)
    notes = _result_notes(root)
    assert _general(notes) == [MIXED_ONE_ONE], notes


def test_a_verdict_kept_for_the_process_counts_as_tested_at_a_later_load(tmp_path, monkeypatch):
    """TODO tested at a first load; at a second load no process can be started and FIXME is new: mixed. Mutant: a
    kept verdict not read as tested"""
    _result_notes(_project(tmp_path / "one", _rules(("todo", "TODO"))))

    def refuse(*args, **kwargs):
        raise OSError(24, "Too many open files")
    monkeypatch.setattr(repository_regex.subprocess, "Popen", refuse)
    root = _project(tmp_path / "two", _rules(("todo", "TODO"), ("fixme", "FIXME")))
    assert _general(_result_notes(root)) == [MIXED_ONE_ONE]


# ---------- the other roads that carry a result's notes: each gives the line once ----------

def _road_project(tmp_path):
    return _project(tmp_path, _rules(("wide", NINTH), ("todo", r"\bTODO\b")))


def test_the_directory_result_gives_the_line_once(tmp_path):
    from conformance.entry_calls import cli
    answer = json.loads(cli(_road_project(tmp_path), "check", "--format", "json", ".")[1])
    assert _general(answer["skipped_checks"]) == [PASSED_TWO], answer["skipped_checks"]


def test_the_command_line_check_prints_the_line_once(tmp_path):
    from conformance.entry_calls import cli
    root = _road_project(tmp_path)
    for argv in (("check", "a.py"), ("check", "."), ("check", "--format", "markdown", ".")):
        out = cli(root, *argv)[1]
        assert sum(PASSED_TWO in line for line in out.splitlines()) == 1, (argv, out)


def test_each_item_of_a_report_gives_the_line_once(tmp_path):
    from conformance.entry_calls import cli
    root = _road_project(tmp_path)
    for name in ("big.py",):
        (root / name).write_text("".join(f"x{i} = {i}\n" for i in range(1100)), encoding="utf-8")
    answer = json.loads(cli(root, "report", "--format", "json", ".")[1])
    items = [item for key in ("suggestions", "refactoring_suggestions") for item in answer.get(key) or []]
    assert items, sorted(answer)
    for item in items:
        assert _general(item.get("skipped_checks", [])) == [PASSED_TWO], item


@pytest.mark.parametrize("name, arguments", [("check_file", {"file_path": "a.py"}),
                                             ("pre_flight_check", {"file_path": "a.py", "code": "x = 1\n"}),
                                             ("check_project", {})])
def test_the_mcp_tools_give_the_line_once(tmp_path, name, arguments):
    from conformance.entry_calls import tool
    answer = tool(_road_project(tmp_path), name, arguments)
    assert _general(answer.get("skipped_checks", [])) == [PASSED_TWO], answer


def test_the_counts_and_the_words_agree():
    """count_noun for the patterns, was or were for the untested of a mixed line, the pronoun by the total. Mutants:
    a count swapped; the pronoun by one count"""
    line = regex_probe.custom_patterns_line
    assert line(0, 0) is None
    assert line(2, 0) == PASSED_TWO and line(1, 0) == PASSED_ONE
    assert line(0, 2) == UNTESTED_TWO and line(0, 1) == UNTESTED_ONE and line(1, 1) == MIXED_ONE_ONE
    assert line(3, 2) == (f"{KEY}3 custom patterns passed the test for backtracking and 2 were not tested (no separate "
                          f"process could be started); they run without a time limit {POINTER}")
    assert line(1, 2).startswith(f"{KEY}1 custom pattern passed the test for backtracking and 2 were not tested")


def test_config_quotes_the_three_sentences_and_the_pointer_leads_to_the_readme_item():
    """CONFIG section 11 gives the line as the program writes it in each case; the item the pointer names stands under
    GUIDE's Known limitations and says what the result says for kind 3. Mutants: a sentence changed in the code alone;
    the item renamed"""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    section = config[config.index("## 11."):config.index("## 12.")]
    for counts in ((2, 0), (0, 2), (1, 1)):
        assert f"`{regex_probe.custom_patterns_line(*counts)}`" in section, counts
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    limitations = readme[readme.index("## Known limitations"):]
    item = next(line for line in limitations.splitlines()
                if line.startswith("- **Scan time on crafted repositories: the parts known not to be linear**"))
    assert "(?:[qx]y|x|y)+$" in item and "says once how many there are" in item and "points to this item" in item


def test_a_family_file_alone_gives_the_line(tmp_path):
    """The first look at rd3, m-01 (w72 point 9): with no shared rules file, a family file's custom pattern is in use
    and the line says so. Mutant: no line where the rules come from a family file alone"""
    family = "forbidden_patterns:\n  custom:\n    - id: noprint\n      regex: 'print\\('\n"
    root = _project(tmp_path, None, {".headrace/rules.python.yaml": family})
    assert _general(_result_notes(root)) == [PASSED_ONE]


def test_two_regexes_under_one_id_are_two_patterns(tmp_path):
    """The first look at rd3, m-02 (w72 point 9): a family's own regex for a shared id is a second pattern in use,
    each counted once by id and regex. Mutant: the patterns counted by id alone"""
    rules = _rules(("todo", r"\bTODO\b"))
    family = "forbidden_patterns:\n  custom:\n    - id: todo\n      regex: 'FIXME'\n"
    root = _project(tmp_path, rules, {".headrace/rules.python.yaml": family})
    assert _general(_result_notes(root)) == [PASSED_TWO]


def test_two_ids_with_one_regex_are_two_patterns(tmp_path):
    """The first look at rd3, m-03 (w72 point 9): two items with one regex and two ids are two patterns in use.
    Mutant: the patterns counted by regex alone"""
    root = _project(tmp_path, _rules(("one", r"\bTODO\b"), ("two", r"\bTODO\b")))
    assert _general(_result_notes(root)) == [PASSED_TWO]


def test_the_line_is_given_once_on_every_road_of_the_table(tmp_path):
    """The general line on the one table of the roads (tests/_custom_roads.py, the first look at rd3, F8), as the
    skipped and the warned patterns are asserted there"""
    from _custom_roads import roads
    for road, notes in roads(_road_project(tmp_path)).items():
        assert sum(PASSED_TWO in note for note in notes) == 1, (road, notes)
