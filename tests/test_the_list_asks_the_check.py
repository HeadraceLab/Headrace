"""Headrace.skipped_checks makes the check of the code and gives that check's own lines and records (the designer's answer I2 (a)
of 2026-12-25: "one place": "the check's own decisions are the place that knows it"; his rule of 2026-12-08: "Where two things
differ and the kind does not explain it, make them one"). tests/test_lines_of_skipped_checks.py holds the two equal for the
measured inputs; here is what asking the list does and does not do besides."""
import ast
import inspect
import os
import textwrap

import pytest
import yaml

import _lines_of_skipped_checks as table
from _second_opinion_provider import Provider, consent
from headrace import Headrace, core_second_opinion_host as host, core_skips, tree_sitter_parser
from headrace.checkers.coverage import TestCoverageChecker as CoverageChecker
from headrace.checkers.naming import NamingChecker
from headrace.checkers.patterns import ForbiddenPatternChecker
from headrace.core_second_opinion import NOT_CHECKED
from headrace.result_notes import Cut, cut
from test_name_weight import CASES
from test_tree_sitter_worker_handshake import _StubParser, workers  # noqa: F401  (a fixture)

PY = "def first():\n    return 1\n"
NOT_KNOWN = "second opinion of 'reviewer' (only a check of this code starts its command; whether it answers is not known here)"


def _project(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


# ---------- no second hand, no second road ----------

@pytest.mark.parametrize("checker", [NamingChecker, ForbiddenPatternChecker, CoverageChecker], ids=lambda kind: kind.__name__)
def test_what_a_step_of_the_check_names_is_in_the_list_with_no_second_change(tmp_path, monkeypatch, checker):
    """A step that comes to name a cut: the list has its line and its record. Mutant: the list works its notes out itself"""
    record = Cut(cause="budget", rule="a new budget", words="a step read less", checks=(), file="src/a.py")
    original = checker.check

    def naming_a_cut(self, *args, **named):
        cut(record)
        return original(self, *args, **named)
    monkeypatch.setattr(checker, "check", naming_a_cut)
    guard = Headrace(str(_project(tmp_path, {"src/b.py": "x = 1\n"})), language="python")
    lines, records = guard._skipped_checks_and_skips("src/a.py", PY)
    assert lines.count("src/a.py: a step read less") == 1 and records == [record]


def test_a_line_a_step_adds_is_in_the_list(tmp_path, monkeypatch):
    from headrace.checkers.dependency import DependencyChecker
    original = DependencyChecker.check

    def noting(self, *args, skipped=None, **named):
        skipped.append("a line of a new reader")
        return original(self, *args, skipped=skipped, **named)
    monkeypatch.setattr(DependencyChecker, "check", noting)
    guard = Headrace(str(_project(tmp_path, {"src/b.py": "x = 1\n"})), language="python")
    assert guard.skipped_checks("src/a.py", PY).count("a line of a new reader") == 1


def test_a_cut_an_r_check_names_is_in_the_list(tmp_path, monkeypatch):
    """The checks of the r section, which only a file of R takes"""
    from headrace.checkers.r_structure import RStructureChecker
    record = Cut(cause="budget", rule="a new budget", words="a step read less", checks=(), file="a.R")
    original = RStructureChecker.check
    monkeypatch.setattr(RStructureChecker, "check", lambda self, *args: cut(record) and original(self, *args))
    lines, records = Headrace(str(_project(tmp_path, {"b.R": "x <- 1\n"})), language="r")._skipped_checks_and_skips(
        "a.R", "y <- 1\n")
    assert lines.count("a.R: a step read less") == 1 and records == [record]


def test_no_second_road_is_left():
    """The functions of the old road are gone, and what gives the list adds no line of its own"""
    from headrace import core_second_opinion, guard_checks, resolution
    for owner, names in ((core_skips, ("_compared_scan", "_located_scan")), (resolution, ("edges_may_be_cut",)),
                         (core_skips._CoreSkips, ("_edge_cut_skips", "_length_notes", "_left_out_note")),
                         (core_second_opinion._CoreSecondOpinion, ("_opinion_listed",))):
        assert [name for name in names if hasattr(owner, name)] == []
    for function in (core_skips._CoreSkips.listed_result, core_skips._CoreSkips.skipped_checks,
                     guard_checks._HeadraceChecks._skipped_checks_and_skips):
        tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
        assert not [node for node in ast.walk(tree) if isinstance(node, ast.AugAssign) or (
            isinstance(node, ast.Attribute) and node.attr in ("append", "extend", "insert"))], function.__name__


# ---------- code too heavy to walk (ledger row N-350) ----------

@pytest.mark.parametrize("name", [*table.HEAVY, "go"])
def test_the_list_of_code_too_heavy_to_walk_is_an_answer(tmp_path, name):
    """The check answers "code too complex"; the list raised NameTooHeavy, since it walked the code before it asked"""
    language, rel, code = CASES["go"] if name == "go" else table.HEAVY[name]
    guard = Headrace(str(tmp_path), language=language)
    result = guard.check_new_code(rel, code)
    assert [v.type for v in result.violations][:1] == ["parse_error"]
    assert Headrace(str(tmp_path), language=language).skipped_checks(rel, code) == result.skipped_checks


# ---------- a path a check refuses, and a list with no scan results ----------

@pytest.mark.parametrize("path", ["src", "../out.py", "", "src/" + "n" * 300 + ".py"], ids=["directory", "outside", "empty", "long"])
def test_the_list_of_a_path_the_check_refuses_is_the_check_s(tmp_path, path):
    root = _project(tmp_path, {"src/b.py": "x = 1\n", ".headrace/rules.yaml": "sizes: {}\n"})
    result = Headrace(str(root)).check_new_code(path, PY)
    assert [v.type for v in result.violations] == ["path"]
    assert Headrace(str(root)).skipped_checks(path, PY) == result.skipped_checks != []


def test_the_list_of_a_refused_path_has_what_every_result_has(tmp_path):
    """docs/API.md: not the notes of the settings alone, but of the baseline and of a file of the project not used too"""
    root = _project(tmp_path, {"src/B.php": "<?php\nclass B {}\n", ".headrace/rules.yaml": "baseline:\n  file: old.json\n"})
    (root / "composer.json").mkdir()
    lines = Headrace(str(root), language="php").skipped_checks("../out.php", "<?php\n")
    assert [line for line in lines if line.startswith("baseline (") and "old.json does not exist" in line]
    assert [line for line in lines if "composer.json" in line], lines


def test_docs_api_says_that_the_list_gives_what_tree_sitter_could_not_parse():
    """docs/API.md said of four failures of tree-sitter that they are known only after parsing and so not listed, of the
    disabled worker the same, and of a missing grammar that it is listed because it is known before parsing. The list
    makes the check, so it gives each where the check does (tests/_lines_of_skipped_checks.py measures it:
    FAILED_PARSES). And the sentence on the measured inputs gives no number, which moves with the table"""
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    for gone in ("does not list them", "known only after parsing, like the three above", "(known before parsing, so ",
                 "(known after parsing)", "measured inputs of `tests/_lines_of_skipped_checks.py`"):
        assert gone not in text, gone
    for said in (
            "These four are known only after parsing; `skipped_checks(file_path, code)` makes the check of the code, so it "
            "parses the file as that check does and lists them too;",
            "`skipped_checks(file_path, code)` lists it too while the worker is disabled, as a check of the same code "
            "does;",
            "or that the worker process gave no result for; `skipped_checks(file_path, code)` lists it in both cases, as "
            "a check of the same code does;",
            "line for line, for every measured input of `tests/_lines_of_skipped_checks.py`, as new code and on disk"):
        assert said in text, said


@pytest.mark.parametrize("scanned", [False, True])
def test_the_core_s_list_answers_without_scan_results(tmp_path, scanned):
    """CoreChecker.skipped_checks with no scan results: a check with none, on an object that has scanned and on one that has not"""
    root = _project(tmp_path, {"src/b.py": "x = 1\n", "src/c.py": "import src.b\n"})
    guard = Headrace(str(root), language="python")
    if scanned:
        assert guard.project_map
    checker = guard._checker
    assert checker.skipped_checks("src/a.py", "import src.c\n") == \
        checker.check_new_code("src/a.py", "import src.c\n", {}).skipped_checks


# ---------- asking the list changes nothing after it ----------

def _with_an_opinion(tmp_path, monkeypatch, **opinion):
    provider = Provider(tmp_path / "provider")
    rules = {"second_opinion": {"command": provider.command, "name": "reviewer", **opinion}}
    root = _project(tmp_path / "p", {".headrace/rules.yaml": yaml.safe_dump(rules), "src/b.py": "x = 1\n"})
    monkeypatch.setenv(host.ENV, consent(root))
    host.reset()
    return provider, root


def _opinion_lines(lines):
    return [line for line in lines if line.startswith("second opinion")]


def test_the_list_starts_no_program_and_says_that_it_cannot_know(tmp_path, monkeypatch, capfd):
    """The designer: "either run that step or say that the list cannot know". Mutants: the program is started; the outcome of
    the list is kept, so that a recheck would carry it; the list says nothing"""
    provider, root = _with_an_opinion(tmp_path, monkeypatch)
    guard = Headrace(str(root))
    held, answers = {key: list(state) for key, state in host._breaker.items()}, dict(host._answers)
    assert _opinion_lines(guard.skipped_checks("src/a.py", PY)) == [NOT_KNOWN]
    assert provider.starts == [] and "running the command" not in capfd.readouterr().err
    assert guard._checker.second_opinion._last == {} and host._breaker == held and host._answers == answers
    result = guard.check_new_code("src/a.py", PY)
    assert len(provider.starts) == 1 and _opinion_lines(result.skipped_checks) == []
    assert _opinion_lines(guard.skipped_checks("src/a.py", PY)) == []  # an answer of this text is remembered
    assert _opinion_lines(guard.skipped_checks("src/a.py", PY + "\n")) == [NOT_KNOWN]  # and says nothing of another
    assert len(provider.starts) == 1


def test_the_list_says_what_the_check_of_the_same_text_was_told(tmp_path, monkeypatch):
    provider, root = _with_an_opinion(tmp_path, monkeypatch)
    provider.behave(exit=3)
    guard = Headrace(str(root))
    said = _opinion_lines(guard.check_new_code("src/a.py", PY).skipped_checks)
    assert said == ["second opinion of 'reviewer' (the command ended with exit code 3)"]
    assert _opinion_lines(guard.skipped_checks("src/a.py", PY)) == said and len(provider.starts) == 1


def test_a_command_left_alone_is_said_as_the_check_says_it(tmp_path, monkeypatch):
    """The decisions the opinion makes before it starts anything are the list's too: here the breaker's"""
    _, root = _with_an_opinion(tmp_path, monkeypatch)
    monkeypatch.setattr(host, "clock", lambda: 5000.0)
    guard = Headrace(str(root))
    key = host.command_key(guard.project_path, guard._checker.second_opinion.command)
    for _ in range(host.MAX_FAILURES):
        host.note_run(key, 0.1, True)
    said = _opinion_lines(guard.check_new_code("src/a.py", PY).skipped_checks)
    assert len(said) == 1 and "failed at a limit 3 times in a row" in said[0]
    assert _opinion_lines(Headrace(str(root)).skipped_checks("src/a.py", PY)) == said


def test_lists_between_two_checks_move_nothing_of_the_second(tmp_path, monkeypatch):
    """A required opinion whose program hangs: three lists that started it would leave the command alone, and the next check
    would not pass for a program that answers again. The callback of violations hears of checks alone"""
    provider, root = _with_an_opinion(tmp_path, monkeypatch, required=True)
    seen, guard = [], Headrace(str(root))
    guard.set_violation_callback(seen.append)
    bad = "def BadName():\n    return 1\n"
    first = guard.check_new_code("src/a.py", bad)
    heard = len(seen)
    assert heard == len(first.violations) > 0
    provider.behave(kind="sleep", seconds=30)
    for number in range(3):
        guard.skipped_checks("src/a.py", bad + f"# {number}\n")
    provider.findings()
    second = guard.check_new_code("src/a.py", bad + "# last\n")
    assert len(seen) == heard + len(second.violations) and len(provider.starts) == 2
    assert (second.go_ahead, second.risk_score, second.skipped_checks) == (first.go_ahead, first.risk_score, first.skipped_checks)
    assert second.second_opinion["state"] != NOT_CHECKED


def test_the_list_asks_tree_sitter_no_more_often_than_the_check(tmp_path, monkeypatch):
    """The steps the list runs are the check's, once: the measure of the functions is asked as often"""
    from headrace import core_skips as skips
    asked, original = [], skips.measured_function_report
    monkeypatch.setattr(skips, "measured_function_report", lambda *given, **named: asked.append(1) or original(*given, **named))
    root = _project(tmp_path, {"go.mod": "module m\n"})
    code = "package a\n\nfunc First() int {\n\treturn 1\n}\n"
    Headrace(str(root), language="go").check_new_code("a/a.go", code)
    by_the_check = len(asked)
    Headrace(str(root), language="go").skipped_checks("a/a.go", code)
    assert len(asked) == 2 * by_the_check > 0


FAILS = ("def parse(path, content):\n    if 'BAD' in content:\n        os._exit(1)\n    return {'path': path, 'language': "
         "'javascript', 'functions': [{'name': 'f', 'line': 1, 'length': 3}], 'classes': [], 'imports': [], 'exports': [], "
         "'calls': []}\n")


@pytest.mark.parametrize("asked", ["skipped_checks", "check_new_code"])
def test_a_failure_of_tree_sitter_counts_for_a_list_as_for_a_check(tmp_path, monkeypatch, workers, asked):  # noqa: F811
    """The price of a list that runs the step, held as it is: three contents on which the worker fails leave it off for every
    file, whoever asked, and a check in that time says that it measured no function"""
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _StubParser(workers(FAILS, languages=["javascript"])))
    guard = Headrace(str(_project(tmp_path, {"package.json": "{}"})), language="javascript")
    good, note = "function f() {\n  return 1;\n}\n", "function length for JavaScript/TypeScript ("
    assert not [line for line in guard.check_new_code("src/a.js", good).skipped_checks if line.startswith(note)]
    for number in range(3):
        getattr(guard, asked)("src/b.js", good + f"// BAD {number}\n")
    [line] = [line for line in guard.check_new_code("src/a.js", good + "// c\n").skipped_checks if line.startswith(note)]
    assert "disabled after repeated failures" in line


# ---------- the inputs of ledger row N-292 that are not among the measured ones ----------

def test_a_custom_pattern_s_cut_of_the_code_is_in_the_list_of_a_new_object(tmp_path):
    rules = "forbidden_patterns:\n  custom:\n    - id: no-zork\n      regex: 'zork'\n      severity: error\n"
    root = _project(tmp_path, {".headrace/rules.yaml": rules, "src/b.py": "x = 1\n"})
    code = "x = 1\ns = f\"{x:\n}\"\n"
    lines, records = Headrace(str(root), language="python")._skipped_checks_and_skips("src/a.py", code)
    result = Headrace(str(root), language="python").check_new_code("src/a.py", code)
    if any(violation.type == "parse_error" for violation in result.violations):
        pytest.skip("this interpreter does not parse the line break in the field, so no pattern check is made")
    assert lines == result.skipped_checks and records == result.skips != []


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need a privilege on Windows")
def test_a_link_that_leads_outside_is_in_the_list_of_a_third_file(tmp_path):
    """A new object, asked about a file that has nothing to do with the link"""
    root = _project(tmp_path / "p", {"src/b.py": "x = 1\n"})
    (tmp_path / "outside.py").write_text("x = 1\n", encoding="utf-8")
    (root / "src" / "away.py").symlink_to(tmp_path / "outside.py")
    lines, records = Headrace(str(root), language="python")._skipped_checks_and_skips("src/a.py", PY)
    result = Headrace(str(root), language="python").check_new_code("src/a.py", PY)
    assert lines == result.skipped_checks and records == result.skips
    assert [record.source or record.file for record in records] == ["src/away.py"]
