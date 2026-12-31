"""forbidden_patterns.custom regexes cannot run away: Python's re has no timeout, so

- a regex longer than MAX_CUSTOM_REGEX_CHARS (1,000) characters is skipped with a config warning;
- a line is matched on its first MAX_CUSTOM_LINE_CHARS (10,000) characters only;
- when the rules file is read, each custom regex is probed in a subprocess (the trial-parse subprocess's limits) on a
  few short lines made of its own characters (at most PROBE_LINE_CHARS each); a regex whose fastest of several runs on
  one of them exceeds PROBE_BUDGET_SECONDS, or that does not finish within PROBE_PATTERN_SECONDS (the subprocess is
  killed), is skipped with a config warning naming it, which headrace rules check reports as an error. The probe as a
  whole stops after PROBE_TOTAL_SECONDS (the regexes not probed by then are skipped too), its verdicts are kept for
  the process, and nothing raises: when no subprocess can be started, the regexes are kept unprobed.

The pathological regexes below run only inside the probe's subprocess, never in this interpreter.
"""
import logging
import time

import pytest

from headrace import repository_regex  # the one exchange with a limited child (it starts the probe's child)
from headrace.checkers import patterns, regex_probe
from headrace.checkers.patterns import ForbiddenPatternChecker
from headrace.cli_commands import lint_rules
from headrace.config import ConfigManager

CATASTROPHIC = "(a+)+$"
# Finishes, but takes far longer than the budget on a line of 256 characters (cubic backtracking); never run here
OVER_BUDGET = "x*x*x*#"
ORDINARY = [r"console\.log\(", r"print\(", r"\bTODO\b", r"\s+$", r".*TODO.*FIXME", r"\w+\s*=\s*\w+\s*;",
            r"(?i)password\s*=\s*['\"][^'\"]+", r"\bdebugger\b", r"^\s*import\s+\*", r"eval\s*\(",
            r"new\s+Function\s*\(", r"setTimeout\(\s*['\"]", r"\bvar\s+\w+", r"==\s*null", r"localStorage\.",
            r"document\.write\(", r"\bany\b", r"@ts-ignore", r"process\.env\.\w+", r"innerHTML\s*=",
            r"eval\((\w+)\)", r"^import \w+(\.\w+)*;$", r"TODO:(\s+\w+)*$", r"x(ab)+y"]
# A repeated group that backtracks after a literal prefix: caught only on lines that start with that prefix; never run
# here
PREFIXED = [r"x(a+)+y", r"eval\((\w+,?)*\)", r"TODO:(\s*\w+)*$", r"^import (\w+\.?)*;$", r"#(a|aa)+$"]


@pytest.fixture(autouse=True)
def _fresh_probe_cache():
    patterns._probe_verdicts.clear()
    yield
    patterns._probe_verdicts.clear()


def _rules(*items):
    lines = ["forbidden_patterns:", "  custom:"]
    for name, regex in items:
        lines += [f"    - id: {name}", f"      regex: '{regex}'"]
    return "\n".join(lines) + "\ntest_presence:\n  enabled: false\n"


def _project(tmp_path, rules):
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _load(tmp_path, rules, caplog):
    root = _project(tmp_path, rules)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        config = ConfigManager(root).config
    kept = [item["id"] for item in config.get("forbidden_patterns", {}).get("custom", [])]
    return kept, [record.getMessage() for record in caplog.records]


# ---------- the length caps ----------

def test_a_regex_longer_than_the_cap_is_skipped_with_a_warning(tmp_path, caplog):
    kept, warnings = _load(tmp_path, _rules(("long", "a" * (patterns.MAX_CUSTOM_REGEX_CHARS + 1)),
                                            ("fits", "b" * patterns.MAX_CUSTOM_REGEX_CHARS)), caplog)
    assert patterns.MAX_CUSTOM_REGEX_CHARS == 1000
    assert kept == []  # a refusal of the rules file (design K1, line A1): a pattern dropped forbids less
    assert any("(forbidden_patterns.custom[1].regex at line " in w and "longer than 1,000 characters" in w
               for w in warnings), warnings


def test_the_checker_skips_an_overlong_regex_it_is_given_directly():
    checker = ForbiddenPatternChecker({"custom": [{"id": "long", "regex": "a" * 1001}, {"id": "ok", "regex": "a"}]})
    assert [item[0] for item in checker.custom] == ["ok"]


def test_the_checker_given_its_section_directly_admits_as_the_loader_does_and_names_what_it_drops(caplog):
    """F5 of the first look (w72 point 5, ledger row N-32): one admission of a custom pattern, used by the loader and
    by ForbiddenPatternChecker given its section directly (the Python API): the empty-line refusal and the probe apply
    there too, and every pattern it does not use is named in the log in the loader's words. The probe runs in its
    limited child, on short lines. Mutants: the class without the empty-line refusal; without the probe; a refusal
    not logged"""
    slow = "(a|aa)+$"  # no nested repetition: the static reading keeps it, the probe skips it
    patterns._probe_verdicts.pop(slow, None)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        checker = ForbiddenPatternChecker({"custom": [{"id": "empty", "regex": "x*"}, {"id": "todo", "regex": "TODO"},
                                                      {"id": "slow", "regex": slow}, {"id": "bad", "regex": "("}]})
    assert [item[0] for item in checker.custom] == ["todo"]
    logged = [record.getMessage() for record in caplog.records]
    for name, words in (("empty", "matches an empty line"), ("slow", "backtracks too much"),
                        ("bad", "cannot be compiled")):
        assert any(f"forbidden_patterns.custom item '{name}': regex {words}" in message for message in logged), \
            (name, logged)


def test_the_loader_and_the_checker_share_one_admission():
    """F5 (w72 point 5): "may this custom pattern run?" is decided in one place, which both call; neither applies a
    part of it itself"""
    import inspect
    from headrace import config_normalize
    from headrace.checkers import regex_probe
    assert callable(getattr(regex_probe, "admit_custom_patterns", None))
    for source in (inspect.getsource(ForbiddenPatternChecker.__init__),
                   inspect.getsource(config_normalize._ConfigNormalize._normalize_forbidden_patterns)):
        assert "admit_custom_patterns(" in source
    for source in (inspect.getsource(ForbiddenPatternChecker.__init__), inspect.getsource(config_normalize)):
        for own in ("admitted_regex(", "probe_custom_regexes(", 'search("")', "MAX_CUSTOM_REGEX_CHARS:"):
            assert own not in source, own


def test_a_line_is_matched_on_its_first_10000_characters():
    assert patterns.MAX_CUSTOM_LINE_CHARS == 10_000
    checker = ForbiddenPatternChecker({"custom": [{"id": "f", "regex": "FORBID"}]})
    near = "x = '" + "y" * 10 + "'; FORBID\n"
    far = "z" * 10_000 + "FORBID\n"
    edge = "z" * (10_000 - len("FORBID")) + "FORBID\n"
    assert [v.line for v in checker.check(near + far + edge, "javascript", file_path="a.js")] == [1, 3]


# ---------- the probe ----------

def test_the_probe_inputs_are_short_lines_of_the_regex_own_characters():
    inputs = patterns.probe_inputs(r"^(\s*\w+)*$")
    assert inputs and all(len(text) <= patterns.PROBE_LINE_CHARS + 1 for text in inputs)
    assert patterns.PROBE_LINE_CHARS <= 300
    assert any(text.startswith("a" * 100) for text in inputs) and any(text.startswith(" " * 100) for text in inputs)
    assert any(text.startswith("a" * 100) for text in patterns.probe_inputs(CATASTROPHIC))
    assert patterns.probe_inputs("") and patterns.probe_inputs("[")  # nothing raises


def test_the_probe_inputs_put_a_shortest_match_of_the_prefix_before_each_repeated_group():
    inputs = patterns.probe_inputs(r"eval\((\w+,?)*\)")
    assert all(len(text) <= patterns.PROBE_LINE_CHARS + 1 for text in inputs)
    assert any(text.startswith("eval(" + "a" * 100) and not text.endswith(")") for text in inputs), inputs
    assert any(text.startswith("TODO:" + "a" * 100) for text in patterns.probe_inputs(r"TODO:(\s*\w+)*$"))
    assert any(text.startswith("import " + "a" * 100) for text in patterns.probe_inputs(r"^import (\w+\.?)*;$"))
    assert any(text.startswith("x" + "ab" * 50) for text in patterns.probe_inputs(r"x(ab)+y"))
    assert any(text.startswith("#" + "a" * 100) for text in patterns.probe_inputs(r"#(a|aa)+$"))
    assert any(text.startswith("k" + "0" * 100) for text in patterns.probe_inputs(r"k[^a-z](\d+)+!"))


@pytest.mark.parametrize("regex", PREFIXED)
def test_a_backtracking_group_after_a_literal_prefix_is_skipped(regex):
    reasons = patterns.probe_custom_regexes([regex])  # runs only inside the bounded probe subprocess
    assert "backtracks too much" in reasons.get(regex, ""), reasons


def test_a_catastrophic_regex_is_skipped_at_load_with_a_warning(tmp_path, caplog):
    started = time.monotonic()
    kept, warnings = _load(tmp_path, _rules(("nested", CATASTROPHIC), ("todo", r"\bTODO\b")), caplog)
    assert time.monotonic() - started < 5.0
    assert kept == []  # refused before the probe, by the reading: a refusal of the rules file (design K1, line A1)
    assert any("(forbidden_patterns.custom[1].regex at line " in w and "backtrack" in w for w in warnings), warnings


def test_a_regex_over_the_budget_is_skipped_too(tmp_path, caplog, monkeypatch):
    monkeypatch.setattr(regex_probe, "PROBE_PATTERN_SECONDS", 5.0)  # it finishes: the budget decides, not the time limit
    kept, warnings = _load(tmp_path, _rules(("cubic", OVER_BUDGET), ("todo", r"\bTODO\b")), caplog)
    assert kept == ["todo"]
    assert any("item 'cubic'" in w and "ms, more than 5 ms" in w and "skipped" in w for w in warnings), warnings


def test_ordinary_regexes_are_kept_and_the_probe_is_quick(tmp_path, caplog):
    items = [(f"p{i}", regex.replace("'", "''")) for i, regex in enumerate(ORDINARY)]
    started = time.monotonic()
    kept, warnings = _load(tmp_path, _rules(*items), caplog)
    elapsed = time.monotonic() - started
    assert kept == [name for name, _ in items], warnings
    assert elapsed < 2.0


def test_rules_check_reports_the_skipped_regex(tmp_path):
    root = _project(tmp_path, _rules(("nested", CATASTROPHIC)))
    findings = lint_rules(root)
    assert any(f["level"] == "error" and "(forbidden_patterns.custom[1].regex at line " in f["message"]
               and "backtrack" in f["message"] for f in findings), findings


def test_the_verdicts_are_kept_for_the_process(tmp_path, caplog, monkeypatch):
    _load(tmp_path / "one", _rules(("nested", CATASTROPHIC), ("todo", "TODO")), caplog)
    monkeypatch.setattr(repository_regex.subprocess, "Popen", lambda *a, **k: pytest.fail("no probe should be started"))
    caplog.clear()
    kept, warnings = _load(tmp_path / "two", _rules(("nested", CATASTROPHIC), ("todo", "TODO")), caplog)
    assert any("(forbidden_patterns.custom[1].regex at line " in w for w in warnings)  # a refusal (A1)


# Exponential without a nested repetition (overlapping alternatives): the static refusal lets them through to the probe
ALTERNATING = ["(a|aa)+$", "(b|bb)+$", "(c|cc)+$"]


def test_the_probe_stops_at_its_total_limit(tmp_path, caplog, monkeypatch):
    monkeypatch.setattr(regex_probe, "PROBE_PATTERN_SECONDS", 0.3)
    monkeypatch.setattr(regex_probe, "PROBE_TOTAL_SECONDS", 0.5)
    started = time.monotonic()
    kept, warnings = _load(tmp_path, _rules(("n1", ALTERNATING[0]), ("n2", ALTERNATING[1]), ("n3", ALTERNATING[2]),
                                            ("todo", "TODO")), caplog)
    assert time.monotonic() - started < 4.0
    assert kept == []  # what the probe could not test in time is skipped as well
    assert any("item 'todo'" in w and "could not be tested" in w for w in warnings), warnings
    assert patterns._probe_verdicts.get(ALTERNATING[0])  # n1 timed out: remembered
    assert ALTERNATING[2] not in patterns._probe_verdicts and "TODO" not in patterns._probe_verdicts  # not tested


# ---------- the static refusal before the probe (line R-D, ruling C4 as narrowed; C08-1 to C08-3, one fault) ----------

# Refused before the probe: a lookbehind the probe gives nothing (C08-1), eight harmless groups before the ninth
# (C08-2), a negated set that refuses every probe character (C08-3), 17-7's line and a negated run. Never run here
PAST_THE_PROBE = [r"(?<=x)(a+)+$", r"(b+)?(c+)?(d+)?(e+)?(f+)?(g+)?(h+)?(i+)?(a+)+$", r"([^a0 !#~xZ_\x00]+)+$",
                  r"(a+)+b", r"([^x]+)+$"]
# Kept: a repetition inside a repetition whose iterations a text cuts one way only
NESTED_BUT_ORDINARY = [r"^import \w+(\.\w+)*;$", r"TODO:(\s+\w+)*$", r"(\w+\.)*\w+;"]


def test_a_group_cut_into_iterations_in_many_ways_is_skipped_before_the_probe(tmp_path, caplog):
    """The probe let the first three through; each of the five is refused before it, whatever the probe's lines, and
    the three ordinary ones beside them are kept. Mutant: the refusal not called, a lookaround not entered, or every
    repetition inside a repetition refused"""
    refused = [(f"n{i}", regex) for i, regex in enumerate(PAST_THE_PROBE)]
    kept_ones = [(f"o{i}", regex) for i, regex in enumerate(NESTED_BUT_ORDINARY)]
    kept, warnings = _load(tmp_path, _rules(*refused, *kept_ones, ("todo", "TODO")), caplog)
    assert kept == [], warnings  # a refusal of the rules file (design K1, line A1), one for each refused pattern
    for index in range(1, len(refused) + 1):
        assert any(f"(forbidden_patterns.custom[{index}].regex at line " in w and "nests a repetition inside a "
                   "repetition" in w for w in warnings), (index, warnings)
    assert not any(f"(forbidden_patterns.custom[{len(refused) + 1}]" in w for w in warnings), warnings


def test_the_checker_given_a_nested_repetition_skips_it(caplog):
    """The checker given its section directly (the Python API) refuses it too, by the reading, before the probe (the
    one admission; the log names why). Mutant: only the loader refuses"""
    with caplog.at_level(logging.WARNING, logger="headrace"):
        checker = ForbiddenPatternChecker({"custom": [{"id": "n", "regex": PAST_THE_PROBE[0]},
                                                      {"id": "t", "regex": "TODO"}]})
    assert [item[0] for item in checker.custom] == ["t"]
    assert any("item 'n'" in record.getMessage() and "nests a repetition inside a repetition" in record.getMessage()
               for record in caplog.records), [record.getMessage() for record in caplog.records]


def test_nothing_raises_when_no_probe_can_be_started(tmp_path, caplog, monkeypatch):
    def refuse(*args, **kwargs):
        raise OSError(24, "Too many open files")
    monkeypatch.setattr(repository_regex.subprocess, "Popen", refuse)
    kept, warnings = _load(tmp_path, _rules(("todo", "TODO"), ("x", "x+")), caplog)
    assert kept == ["todo", "x"]
    assert patterns._probe_verdicts == {}  # not remembered: the next load tries again


def test_nothing_raises_when_the_interpreter_cannot_run_a_subprocess(tmp_path, caplog, monkeypatch):
    from headrace import parse_isolation
    monkeypatch.setattr(parse_isolation, "python_child_check", lambda: (False, "sys.executable is empty"))
    kept, _ = _load(tmp_path, _rules(("todo", "TODO")), caplog)
    assert kept == ["todo"]


def test_a_refused_regex_is_told_how_to_rewrite_it(tmp_path, caplog):
    """The look at rd2, H1: a bounded outer repeat over a group with a repetition, behind a lookbehind, which the probe
    passed (2.35 s, 6.73 s, then the wall on a 37-byte file), is refused before the probe; the warning says how to
    rewrite a refused regex. Mutant: only an unbounded outer repeat refused; the advice dropped"""
    kept, warnings = _load(tmp_path, _rules(("bounded", "(?<=x)(a+){2,64}$"), ("todo", "TODO")), caplog)
    assert kept == [], warnings  # a refusal (design K1, line A1) whose reason keeps the advice
    told = [w for w in warnings if "(forbidden_patterns.custom[1].regex at line " in w]
    assert told and "nests a repetition inside a repetition" in told[0] and "rewrite it" in told[0], told


def test_the_checker_never_runs_what_the_rule_refuses():
    """The checker given the bounded-repeat regex directly (the Python API) skips it too; nothing is matched. Mutant:
    only an unbounded outer repeat refused"""
    checker = ForbiddenPatternChecker({"custom": [{"id": "b", "regex": "(?<=x)(a+){2,64}$"},
                                                  {"id": "t", "regex": "TODO"}]})
    assert [item[0] for item in checker.custom] == ["t"]


# ---------- what stands before a repeated group (ledger row N-16 and the three shapes found on 2026-12-17; the lead's
# ruling A of that day): the probe's lines carry a lookbehind's text before the run, a lookahead's after it, and the
# whole of a prefix longer than 64 characters ----------

# Each passed the static refusal (no repetition whose last run takes the next iteration's first character) and the
# probe (its lines never entered the group), and doubles its time every few characters, or grows as a fifth power
GUARDED = [r"(?<=x)(a|aa)+$", r"(?<=x)(a+a)+$", r"(?=.*y)(a|aa)+$", r"x{65}(a|aa)+$", r"(?<=x)a*a*a*a*a*$"]
# Honest patterns of the same forms (a lookaround or a long prefix before a repeated group that cuts one way)
HONEST_GUARDED = [r"(?<=\.)(\w+,)*\w+$", r"(?<!\w)(foo|bar)+\b", r"(?<=import )(\w+\.)*\w+",
                  r"(?=.*TODO)(\w+\s+)*FIXME", r"(?<=@)[\w.]+", r"(?<![\w.])(\w+\.)+\w+@", r"x{65}(\w+\.)*\w+$",
                  r"(?<=\()(\w+, )*\w+(?=\))", r"x{5000}(\w+\.)*\w+$", r"x{9000}(\w+\.)*\w+$",
                  r"(?<=q)x{300}(\w+\.)*\w+$"]


def test_the_probe_inputs_put_what_a_lookaround_asks_for_around_the_run():
    """A lookbehind's shortest text stands before the run, a lookahead's after the character that does not match (and
    right after the run on a second line); the lines are no longer than every probe line. Mutants: a lookbehind given
    no text; a lookahead's text left out"""
    behind = patterns.probe_inputs(r"(?<=x)(a|aa)+$")
    assert any(text.startswith("x" + "a" * 100) for text in behind), behind
    ahead = patterns.probe_inputs(r"(?=.*y)(a|aa)+$")
    assert any(text.startswith("a" * 100) and text.endswith("y") and text[-2] != "a" for text in ahead), ahead
    assert any(text.startswith("a" * 100) and text.endswith("ay") for text in ahead), ahead
    assert any(text.startswith("xy" + "a" * 100) for text in patterns.probe_inputs(r"(?<=x)y(a|aa)+$"))
    assert any(text.startswith("foo" + "a" * 100) for text in patterns.probe_inputs(r"foo(?<=o)(a|aa)+$"))
    for regex in GUARDED + HONEST_GUARDED:
        assert all(len(text) <= patterns.PROBE_LINE_CHARS + 1 for text in patterns.probe_inputs(regex)), regex


def test_a_prefix_longer_than_a_probe_prefix_is_written_whole_on_a_line_tried_from_its_start():
    """The group of x{65}(a|aa)+$ is entered only after 65 x: its line holds them all, then a run of 192, and is
    tried once from the line's start (a search would read a long honest prefix again from every start). A prefix that
    leaves no room for a run within the 10,000 characters a line is matched on gives no line. Mutants: the prefix
    cut to 64 characters; the long line searched"""
    lines = regex_probe.probe_inputs_from_the_start(r"x{65}(a|aa)+$")
    assert ("x" * 65 + "a" * 192 + "\x00", 0) in lines, [(text[:70], at) for text, at in lines]
    assert regex_probe.probe_inputs_from_the_start(r"(?<=q)x{65}(a|aa)+$")[0][1] == 1  # after the lookbehind's text
    assert regex_probe.probe_inputs_from_the_start(r"x(a|aa)+$") == []
    assert all(len(text) <= regex_probe.MAX_CUSTOM_LINE_CHARS
               for text, _ in regex_probe.probe_inputs_from_the_start(r"x{9990}(a|aa)+$"))
    assert regex_probe.probe_inputs_from_the_start(r"x{10000}(a|aa)+$") == []
    assert regex_probe.probe_inputs_from_the_start(r"x{9999}(a|aa)+$") == []  # room for the tail, none for a run
    assert regex_probe.probe_inputs_from_the_start(r"x{9998}(a|aa)+$") == [("x" * 9998 + "a" + "\x00", 0)]


def test_the_probe_s_child_tries_a_line_given_with_a_position_once_from_there(monkeypatch):
    """The child's script, run here on a recording stand-in for re (no regex runs): a text is searched; a text with
    a position is tried once from the position (match) and, when it is over the budget, answered with its length.
    Mutant: the long line searched from the position on (every later start read too)"""
    import io
    import json
    import sys
    import types
    calls = []

    class Compiled:
        def search(self, text, *at):
            calls.append(("search", text, at))

        def match(self, text, *at):
            calls.append(("match", text, at))

    def run(budget, lines):
        request = json.dumps({"budget": budget, "runs": 1, "items": [["r", lines]]}) + "\n"
        streams = types.SimpleNamespace(stdin=io.StringIO(request), stdout=io.StringIO())
        monkeypatch.setitem(sys.modules, "re", types.SimpleNamespace(compile=lambda regex: Compiled()))
        try:
            exec(regex_probe._PROBE_SCRIPT, {"sys": streams})
        finally:
            monkeypatch.undo()
        return streams.stdout.getvalue().splitlines()

    assert run(60.0, ["plain", ["long", 3]]) == ["ready", "null"]
    assert calls == [("search", "plain", ()), ("match", "long", (3,))]
    ready, answer = run(-1.0, [["long", 3]])
    assert json.loads(answer)[1] == len("long")


@pytest.mark.parametrize("regex", GUARDED)
def test_a_backtracking_group_behind_what_stands_before_it_is_skipped(regex):
    reasons = patterns.probe_custom_regexes([regex])  # runs only inside the bounded probe subprocess
    assert "backtracks too much" in reasons.get(regex, ""), reasons


def test_honest_groups_behind_a_lookaround_or_a_long_prefix_are_kept():
    """No honest pattern is skipped for what stands before its group: the pattern as written is measured on a line it
    can meet. Mutant: the long line searched from every start (x{5000} is then read 5,000 times)"""
    assert patterns.probe_custom_regexes(HONEST_GUARDED) == {}


def test_a_slow_long_line_is_said_with_its_own_length(monkeypatch):
    """The reason names the length of the line that was slow, not the 256 characters of the other lines"""
    monkeypatch.setattr(regex_probe, "PROBE_BUDGET_SECONDS", 0.0)  # every line is over: the long one is the only one
    real = regex_probe._built  # the lines tried from their start only: the long one is the only line
    monkeypatch.setattr(regex_probe, "_built", lambda regex: (
        [line for line in real(regex)[0] if not isinstance(line, str)], real(regex)[1]))
    reason = patterns.probe_custom_regexes([r"x{300}(\w+\.)*\w+$"])[r"x{300}(\w+\.)*\w+$"]
    assert "on a test line of 493 characters made of its own characters" in reason, reason


@pytest.mark.parametrize("regex", GUARDED)
def test_the_result_names_a_pattern_skipped_for_what_stands_before_its_group(tmp_path, caplog, regex):
    """The designer's condition (his answers of 2026-12-12 and 2026-12-17): a pattern dropped is named in the result,
    never dropped in silence. On every road a custom pattern is read: the loader's warning, the note every result of
    a check carries on every road of the table (tests/_custom_roads.py), and rules check's error"""
    _skipped_and_named_on_every_road(tmp_path, caplog, regex)


def _skipped_and_named_on_every_road(tmp_path, caplog, regex):
    """A custom regex the probe skips is not in use, and the loader's warning, the notes of a check's result and
    rules check (as an error) each name its item and say why"""
    from headrace import Headrace
    rules = _rules(("guarded", regex), ("todo", r"\bTODO\b"))
    kept, warnings = _load(tmp_path, rules, caplog)
    assert kept == ["todo"]
    assert any("item 'guarded'" in w and "backtracks too much" in w and "skipped" in w for w in warnings), warnings
    root = tmp_path / "proj"
    (root / "a.py").write_text("x = 1\n", encoding="utf-8")
    result = Headrace(str(root)).check_file(str(root / "a.py"))
    notes = [note for note in result.skipped_checks if "item 'guarded'" in note]
    assert len(notes) == 1 and "backtracks too much" in notes[0] and notes[0].endswith(", skipped"), result.skipped_checks
    assert any(f["level"] == "error" and "item 'guarded'" in f["message"] and "backtracks too much" in f["message"]
               for f in lint_rules(root)), lint_rules(root)
    _named_once_on_every_road(root, "item 'guarded'", "backtracks too much")


def _named_once_on_every_road(root, item, said):
    """Every road of the table (tests/_custom_roads.py, the first look at rd3, F8) names the item once, with what is
    said of it"""
    from _custom_roads import roads
    for road, notes in roads(root).items():
        named = [note for note in notes if item in note]
        assert len(named) == 1 and said in named[0], (road, notes)


# ---------- the probe's two budgets are said (the lead's ruling of 2026-12-17, on the designer's condition of
# 2026-12-12: "a pattern dropped, a budget reached or a file not used must be named in the result, never dropped in
# silence"): a regex with more repetitions than the probe builds lines for, or with a repeated group of more
# characters than it tries, stays in use and is named in a warning ----------

NINTH = r"b+c+d+e+f+g+h+i+(a|aa)+$"   # nine repetitions: the slow one is the ninth (found 2026-12-17)
SEVENTH = r"(?:b|c|d|e|f|g|a|aa)+$"   # seven different characters in one repeated group: the slow run is on the last
# Eight repetitions; six different characters in one repeated group (an alternative of two characters among them:
# re reads alternatives of one character each as one set, which the probe tries as one character)
WITHIN = [r"b+c+d+e+f+g+h+(a|ab)+", r"(?:b|c|d|e|f|aa)+!", r"\w+\s*=\s*\w+\s*;", r"^import \w+(\.\w+)*;$"]
RUNS_UNTESTED = "was not tried, and the regex runs without a time limit"


def test_the_untried_parts_are_counted_at_the_budgets_themselves():
    """Eight repetitions and six characters are within the budgets, nine and seven are past them. Mutants: either
    comparison moved by one, either way"""
    untried = regex_probe.untried_parts
    assert untried(r"b+c+d+e+f+g+h+(a|ab)+") == [] and untried(r"(?:b|c|d|e|f|aa)+!") == []
    assert len(untried(r"(?:b|c|d|e|f|g|aa)+!")) == 1
    ninth, seventh = untried(NINTH), untried(SEVENTH)
    assert len(ninth) == 1 and "for 8 of the 9 repetitions" in ninth[0] and ninth[0].endswith(RUNS_UNTESTED), ninth
    assert len(seventh) == 1 and "6 of the characters of a repeated group" in seventh[0] \
        and seventh[0].endswith(RUNS_UNTESTED), seventh
    assert len(untried(r"b+c+d+e+f+g+h+i+(?:b|c|d|e|f|g|a|aa)+$")) == 1  # the group past the eighth has no line at all
    assert len(untried(r"(?:b|c|d|e|f|g|a|aa)+b+c+d+e+f+g+h+i+")) == 2
    assert untried("[") == [] and untried("") == []


@pytest.mark.parametrize("regex, said", [(NINTH, "for 8 of the 9 repetitions"),
                                         (SEVENTH, "6 of the characters of a repeated group")])
def test_a_regex_past_a_budget_of_the_probe_stays_in_use_and_is_named_on_every_road(tmp_path, caplog, regex, said):
    """The pattern is not refused (an honest one with nine repetitions must still work); the loader's warning, the
    note of every result on every road of the table (tests/_custom_roads.py) and rules check name the item and say what
    was not tried; rules check reports a warning, not an error. Mutants: the regex past a budget skipped; nothing said; rules check failing on it"""
    from headrace import Headrace
    kept, warnings = _load(tmp_path, _rules(("wide", regex), ("todo", r"\bTODO\b")), caplog)
    assert kept == ["wide", "todo"]
    told = [w for w in warnings if "item 'wide'" in w]
    assert len(told) == 1 and said in told[0] and told[0].endswith(RUNS_UNTESTED), warnings
    root = tmp_path / "proj"
    (root / "a.py").write_text("x = 1\n", encoding="utf-8")
    result = Headrace(str(root)).check_file(str(root / "a.py"))
    notes = [note for note in result.skipped_checks if "item 'wide'" in note]
    assert len(notes) == 1 and said in notes[0] and notes[0].endswith(RUNS_UNTESTED), result.skipped_checks
    findings = [f for f in lint_rules(root) if "item 'wide'" in f["message"]]
    assert [f["level"] for f in findings] == ["warning"] and said in findings[0]["message"], findings
    assert not any(f["level"] == "error" for f in lint_rules(root)), lint_rules(root)
    _named_once_on_every_road(root, "item 'wide'", said)


def test_a_regex_within_both_budgets_gets_no_such_warning(tmp_path, caplog):
    """Mutant: every regex with a repetition named"""
    items = [(f"p{i}", regex) for i, regex in enumerate(WITHIN)]
    kept, warnings = _load(tmp_path, _rules(*items), caplog)
    assert kept == [name for name, _ in items] and not any("time limit" in w for w in warnings), warnings


def test_building_the_lines_of_what_stands_before_a_group_joins_no_long_text_again_and_again(monkeypatch):
    """The lines are built in the process that reads the rules file, outside the probe's time limits, so their cost is
    counted (no clock): behind a prefix of 9,000 characters, no group is handed more than the last
    _PROBE_PREFIX_CHARS characters of the text before it, and a regex of single characters builds no text at all.
    Mutants: the whole text before handed down to every group; a text built for every character"""
    handed, whole = [], []
    real = regex_probe._shortest

    def counted(items, depth=0, limit=regex_probe._PROBE_PREFIX_CHARS, behind=False, before="", record=None):
        handed.append(len(before))
        whole.append(limit)
        return real(items, depth, limit, behind, before, record)
    monkeypatch.setattr(regex_probe, "_shortest", counted)
    lines = regex_probe.probe_inputs_from_the_start("x{9000}(?:" + "(?<=x)(b)" * 40 + ")(a|aa)+$")
    assert lines and max(handed) <= regex_probe._PROBE_PREFIX_CHARS, max(handed)
    whole.clear()
    assert regex_probe.probe_inputs_from_the_start("a" * 900) == []
    assert regex_probe.MAX_CUSTOM_LINE_CHARS not in whole, len(whole)


# ---------- a repetition inside a lookahead (ledger row N-24; found on 2026-12-17 by reading the change of option A
# line by line for the account; the lead's ruling of that day): the probe walks into a lookahead as it walks into a
# group, so the repetition there gets its line and counts toward the budget of repetitions ----------

# Each passed the static refusal (no repetition inside the repetition) and the probe (no line of its own: the probe
# never walked into a lookaround, and the lines of single characters do not put the x before the run)
INSIDE_A_LOOKAHEAD = [r"x(?=(a|aa)+$)", r"x(?!(a|aa)+$)", r"bcdefg(?=(a|aa)+$)"]
HONEST_INSIDE_A_LOOKAHEAD = [r"(?=\w+@)\w+", r"x(?!(ab)+c)", r"\b(?=\w*\d)\w+", r"q(?=(\w+\.)*\w+$)",
                             r"^(?=.*\d)(?=.*[a-z])(?=.*[A-Z]).{8,}$", r"(?=.*\d)(?=.*[a-z]).{8,}"]


def test_the_probe_inputs_enter_a_lookahead():
    """A repetition inside a lookahead gets the line a repetition inside a group gets: a shortest match of what
    stands before the lookahead, a run of its characters, a character that does not match. Mutant: a lookahead not
    walked into"""
    assert any(text.startswith("x" + "a" * 100) for text in patterns.probe_inputs(r"x(?=(a|aa)+$)"))
    assert any(text.startswith("x" + "a" * 100) for text in patterns.probe_inputs(r"x(?!(a|aa)+$)"))
    assert any(text.startswith("bcdefg" + "a" * 100) for text in patterns.probe_inputs(r"bcdefg(?=(a|aa)+$)"))
    for regex in INSIDE_A_LOOKAHEAD + HONEST_INSIDE_A_LOOKAHEAD:
        assert all(len(text) <= patterns.PROBE_LINE_CHARS + 1 for text in patterns.probe_inputs(regex)), regex


@pytest.mark.parametrize("regex", INSIDE_A_LOOKAHEAD)
def test_a_backtracking_group_inside_a_lookahead_is_skipped_and_named_on_every_road(tmp_path, caplog, regex):
    _skipped_and_named_on_every_road(tmp_path, caplog, regex)


def test_honest_repetitions_inside_a_lookahead_are_kept():
    """The pattern as written is measured on a line it can meet, so an honest lookahead costs nothing. Mutant: a
    regex with a repetition inside a lookahead skipped as such"""
    assert patterns.probe_custom_regexes(HONEST_INSIDE_A_LOOKAHEAD) == {}


def test_a_repetition_inside_a_lookahead_counts_toward_the_budget_of_repetitions():
    """Eight repetitions with one of them inside a lookahead are within the budget; a ninth inside a lookahead is
    past it and is named, as a ninth anywhere is. Mutant: the count not walking into a lookahead"""
    untried = regex_probe.untried_parts
    assert untried(r"b+c+d+e+f+g+h+(?=i+)") == []
    ninth = untried(r"b+c+d+e+f+g+h+i+(?=(a|aa)+$)")
    assert len(ninth) == 1 and "for 8 of the 9 repetitions" in ninth[0] and ninth[0].endswith(RUNS_UNTESTED), ninth


def test_a_regex_the_probe_skips_is_not_also_said_to_run_without_a_time_limit(tmp_path, caplog):
    """The first look at rd3, m-04 (w72 point 9): a regex skipped by the probe is not in use, so no sentence of a
    budget says it runs without a time limit, even when it is past a budget (nine repetitions here). The slow one runs
    only in the probe's child. Mutant: the budgets said of a skipped regex too"""
    skipped = r"(a|aa)+b+c+d+e+f+g+h+i+$"
    patterns._probe_verdicts.pop(skipped, None)
    kept, warnings = _load(tmp_path, _rules(("both", skipped), ("todo", r"\bTODO\b")), caplog)
    assert kept == ["todo"]
    told = [w for w in warnings if "item 'both'" in w]
    assert len(told) == 1 and "skipped" in told[0] and not told[0].endswith(RUNS_UNTESTED), told


def test_the_number_the_cap_s_warning_writes_is_the_cap():
    """The warning of a regex past the cap is written whole for the documents' sake (it writes 1,000 with its comma):
    the number in that literal is MAX_CUSTOM_REGEX_CHARS, so the two cannot part (the lead, 2026-12-18). Mutant: the
    cap changed alone"""
    import inspect
    import re
    from headrace.checkers import regex_probe
    source = inspect.getsource(regex_probe._refused_sentence)
    written = re.findall(r"regex is longer than ([\d,]+) characters", source)
    assert written == [f"{regex_probe.MAX_CUSTOM_REGEX_CHARS:,}"], written
