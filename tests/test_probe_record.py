"""The record of what the test for backtracking leaves out of a custom regex (the first look at line rd3 of
2026-12-18, F2, F11 and F12; the lead's order w72, point 4, and his ruling (c) of that day): one walk of the parsed
regex that knows every kind of node the parser gives; a part it cannot read makes the pattern "not tested" (the
general line says so); every budget its lines reach is recorded where the cut is made and said pattern by pattern;
the lines of one regex are built once, within a budget that grows with the regex.

No test here runs a slow regex: the record is read from the lines the probe builds, and a probe that runs (the
loader's) runs only in its limited child, on short lines.
"""
import logging

import pytest

from headrace.checkers import regex_probe
from headrace.config import ConfigManager

UNTRIED_TAIL = "was not tried, and the regex runs without a time limit"

# One regex for each construct of re's syntax (the parser's node kinds: literal, not-literal, any, set, category,
# anchor, group, non-capturing group, branch, the three repeats, atomic group, the four lookarounds, back-reference,
# conditional group)
EVERY_SYNTAX = [r"a", r"[^a]", r".", r"[a-z\d]", r"\w\s\b^$\A\Z", r"(a)", r"(?:a)", r"a|b", r"a*b+?c{2,3}",
                r"(?P<n>a)(?P=n)", r"(a)?(?(1)b|c)", r"(?=a)(?!b)(?<=c)(?<!d)", r"(?i:a)", r"(a)\1"]
try:  # Python 3.11 and later: atomic groups and possessive repeats
    import re
    re.compile(r"(?>a)a*+")
    EVERY_SYNTAX.append(r"(?>a)a*+")
except Exception:  # noqa: BLE001
    pass

# The three shapes the look found by reading (F2, K5 to K7): each passed both admissions unwarned on b744c5d9
K5 = r"c(?<=(?:a.|.a){60}bc)"  # a bounded repetition of overlapping alternatives inside a lookbehind
K6 = r"(b)\1(a|aa)+$"  # a slow group behind a back-reference
K7 = r"(?=.*y{70})(a|aa)+$"  # a slow group behind a lookahead that asks for more than 64 characters
HONEST = [r"\bTODO\b", r"^import \w+(\.\w+)*;$", r"(?=.*\d)(?=.*[a-z]).{8,}", r"(?<=x)y(a|aa)+$",
          r"^(\w+)\s+\1$", r"x(?=(ab)+c)", r"console\.log\(", r"x(?<=a?x)"]
DEEP = "(" * 41 + "a+" + ")" * 41 + "$"  # a repetition 41 groups deep (_PROBE_MAX_DEPTH is 40; nesting below 50)
LONG_PREFIX = "x{9000}" + "(?:ab|cd|ef)+" * 7  # 98 characters: the look's F12


def _kinds(items, found):
    for node in items:
        found.add(regex_probe._op(node))
        op, value = regex_probe._op(node), node[1]
        if op in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
            _kinds(value[2], found)
        elif op == "SUBPATTERN":
            _kinds(value[-1], found)
        elif op == "ATOMIC_GROUP":
            _kinds(value, found)
        elif op == "BRANCH":
            for alternative in value[1]:
                _kinds(alternative, found)
        elif op == "GROUPREF_EXISTS":
            for part in value[1:]:
                if part is not None:
                    _kinds(part, found)
        elif op in ("ASSERT", "ASSERT_NOT"):
            _kinds(value[1], found)
    return found


def test_the_walk_knows_every_kind_of_node_the_parser_gives():
    """The walk is total: every kind of node the parser gives for re's syntax is in the one table (a kind a later
    Python adds is a red test here, not a tenth shape). Mutant: a kind left out of the table"""
    table = getattr(regex_probe, "_HOLDS", {})
    for regex in EVERY_SYNTAX:
        found = _kinds(list(regex_probe._sre_parser().parse(regex)), set())
        assert found <= set(table), (regex, found - set(table))


def test_a_kind_the_walk_does_not_know_makes_the_pattern_not_tested(monkeypatch):
    """A node of a kind the table does not hold is not passed over: the regex holds a part the test cannot read.
    Mutant: an unknown kind read as a leaf"""
    monkeypatch.setattr(regex_probe, "_HOLDS", {k: v for k, v in getattr(regex_probe, "_HOLDS", {}).items()
                                                if k != "BRANCH"}, raising=False)
    getattr(regex_probe, "_records", {}).clear()
    unread = getattr(regex_probe, "unread_parts", lambda regex: [])("x(ab|cd)+$")
    assert any("BRANCH" in part for part in unread), unread


@pytest.mark.parametrize("regex, part", [(K5, "lookbehind"), (K6, "back-reference")])
def test_a_part_the_test_cannot_read_makes_the_pattern_not_tested(regex, part):
    """K5 and K6: the probe writes no line into a lookbehind and no text for a back-reference, so it cannot tell;
    the pattern is not passed as tested even when the probe let it pass. Mutants: a lookbehind not read; a
    back-reference read as an empty text"""
    getattr(regex_probe, "_records", {}).clear()
    unread = getattr(regex_probe, "unread_parts", lambda regex: [])(regex)
    assert any(part in found for found in unread), unread
    regex_probe._probe_verdicts[regex] = None  # as if the probe had let it pass
    try:
        assert regex_probe.tested_for_backtracking(regex) is False
    finally:
        regex_probe._probe_verdicts.pop(regex, None)


CONDITIONAL = r"(a)?(?(1)(b|bb)+|c)$"  # the second look's P4: a slow group in the branch of a conditional on a group
SLOW_GROUP = "(a|aa)+$"
# For each kind of node that refers to a group and holds parts of its own: a regex with a slow group inside it
INSIDE = {"GROUPREF_EXISTS": CONDITIONAL}


def _referring_kinds():
    """The kinds of node the parser gives for re's syntax (EVERY_SYNTAX) whose match depends on what a group captured:
    the parser's own name for them is a group reference (GROUPREF, a back-reference; GROUPREF_EXISTS, a conditional on
    a group), and each sample of the syntax that holds one"""
    kinds = {}
    for regex in EVERY_SYNTAX:
        for kind in _kinds(list(regex_probe._sre_parser().parse(regex)), set()):
            if kind.startswith("GROUPREF"):
                kinds.setdefault(kind, []).append(regex)
    return kinds


def test_every_kind_of_node_that_depends_on_a_capture_is_a_part_the_test_cannot_read():
    """The second look's P4 (brief w77, ruling 2): one rule for the class, derived from the parser's node kinds. The
    test writes no text that a group captured, so a repeated group the regex reaches through a node that depends on
    one (after it, or inside it) is a part the test cannot read, and the pattern is not tested, whatever the probe said;
    the same node before no repeated group leaves the regex tested. Mutants: a conditional not recorded; a group inside
    a conditional read; a back-reference read as an empty text; such a node before a group that is not repeated
    recorded (the look's l-06)"""
    kinds = _referring_kinds()
    assert {"GROUPREF", "GROUPREF_EXISTS"} <= set(kinds), kinds
    assert set(getattr(regex_probe, "_ON_A_CAPTURE", ())) == set(kinds), kinds
    holding = {kind for kind in kinds if regex_probe._HOLDS.get(kind) is not None}
    assert holding == set(INSIDE), holding
    shapes = [sample + SLOW_GROUP for samples in kinds.values() for sample in samples] + list(INSIDE.values())
    for regex in shapes:
        getattr(regex_probe, "_records", {}).clear()
        unread = getattr(regex_probe, "unread_parts", lambda regex: [])(regex)
        assert unread, regex
        regex_probe._probe_verdicts[regex] = None  # as if the probe had let it pass
        try:
            assert regex_probe.tested_for_backtracking(regex) is False, regex
        finally:
            regex_probe._probe_verdicts.pop(regex, None)
    for regex in [sample + "(x)" for samples in kinds.values() for sample in samples]:  # the look's l-06
        getattr(regex_probe, "_records", {}).clear()
        assert regex_probe.unread_parts(regex) == [], regex


def test_a_slow_group_inside_a_conditional_is_said_as_not_tested_by_the_general_line(tmp_path):
    """P4: the look's shape passed both admissions and was counted as passed, with no warning; it is exponential on
    'a' + 'b' * n + '!' (the look's figures). The probe runs here in its limited child, on its short lines, which all
    lack the 'a'. Mutant: a conditional not recorded"""
    root = _project(tmp_path, [("conditional", CONDITIONAL)])
    manager = ConfigManager(str(root))
    kept = [item["id"] for item in manager.config.get("forbidden_patterns", {}).get("custom", [])]
    assert kept == ["conditional"], kept
    assert manager.custom_patterns_line is not None and manager.custom_patterns_line.startswith(
        "forbidden_patterns.custom: 1 custom pattern was not tested for backtracking (the test cannot read every part "
        "of it)"), manager.custom_patterns_line


def test_the_walk_enters_the_branches_of_a_conditional():
    """The second look's l-04: the repetition in a conditional's branch is counted and gets its line (a run of its
    characters after the 'a'), so a cut there is counted too. Mutant: a conditional walked as a leaf"""
    lines, record = regex_probe._built(r"(a)(?(1)(b|bb)+|c)$")
    assert record.repetitions == 1, record.repetitions
    assert any(isinstance(line, str) and line.startswith("ab" + "b" * 50) for line in lines), lines


def test_a_lookahead_that_asks_for_more_than_a_line_carries_is_a_cut_said_by_its_warning():
    """K7: the lookahead's text is cut to _PROBE_PREFIX_CHARS; that is a budget reached, said pattern by pattern.
    Mutant: the cut of the lookahead's text not recorded"""
    said = regex_probe.untried_parts(K7)
    assert any("lookahead" in sentence and sentence.endswith(UNTRIED_TAIL) for sentence in said), said


def test_a_walk_past_its_depth_is_a_cut_said_by_its_warning():
    """A repetition nested deeper than _PROBE_MAX_DEPTH: the depth is said as the cut it is (the look's m-06: before,
    only the count of repetitions said it, by chance). Mutant: the depth cut not recorded"""
    said = regex_probe.untried_parts(DEEP)
    assert any(f"depth of {regex_probe._PROBE_MAX_DEPTH} groups" in sentence and sentence.endswith(UNTRIED_TAIL)
               for sentence in said), said


@pytest.mark.parametrize("regex", HONEST)
def test_an_honest_regex_has_no_part_the_test_cannot_read_and_no_cut(regex):
    """A back-reference after the repeated groups, a lookbehind with no repetition (an optional item, at most once,
    is none: the look's l-12), a short lookahead: nothing left out. Mutants: every back-reference unread; every
    lookbehind unread; an optional item in a lookbehind taken for a repetition"""
    getattr(regex_probe, "_records", {}).clear()
    assert getattr(regex_probe, "unread_parts", lambda regex: ["absent"])(regex) == []
    assert regex_probe.untried_parts(regex) == []


def test_the_lines_of_one_regex_stay_within_a_budget_that_grows_with_it_and_the_cut_is_said():
    """F12: one regex of 98 characters asked for 457,077 characters of lines; the lines hold at most
    probe_line_budget(regex) characters together, and the lines not built are said. Mutants: the budget not asked;
    a line that does not fit taken"""
    budget = getattr(regex_probe, "probe_line_budget", lambda regex: 0)(LONG_PREFIX)
    lines = regex_probe.probe_inputs(LONG_PREFIX) + regex_probe.probe_inputs_from_the_start(LONG_PREFIX)
    built = sum(len(line if isinstance(line, str) else line[0]) for line in lines)
    assert 0 < built <= budget, (built, budget)
    assert budget == regex_probe.PROBE_LINE_CHARS * (72 + len(LONG_PREFIX))
    said = regex_probe.untried_parts(LONG_PREFIX)
    assert any(f"budget of {budget:,} characters" in sentence and sentence.endswith(UNTRIED_TAIL)
               for sentence in said), said


def test_the_probe_builds_the_lines_of_each_regex_once_whatever_the_children(monkeypatch):
    """F12: the lines are built in one place and not again for each child the probe starts (here every regex runs out
    of its time, so a child is started for each). Mutant: the lines built again for every child"""
    monkeypatch.setattr(regex_probe, "_PROBE_SCRIPT",
                        "\nsys.stdout.write('ready\\n')\nsys.stdout.flush()\nsys.stdin.readline()\nsys.stdin.read()\n")
    monkeypatch.setattr(regex_probe, "PROBE_PATTERN_SECONDS", 0.1)
    built = []
    real = getattr(regex_probe, "_built", None)

    def counted(regex):
        built.append(regex)
        return real(regex)
    monkeypatch.setattr(regex_probe, "_built", counted, raising=False)
    regexes = [f"^look-f12-{index}$" for index in range(3)]
    for regex in regexes:
        regex_probe._probe_verdicts.pop(regex, None)
    try:
        regex_probe.probe_custom_regexes(regexes)
        assert sorted(built) == regexes, built
    finally:
        for regex in regexes:
            regex_probe._probe_verdicts.pop(regex, None)


@pytest.mark.parametrize("counts, line", [
    ((0, 0, 1), "1 custom pattern was not tested for backtracking (the test cannot read every part of it); it runs "
                "without a time limit"),
    ((0, 0, 2), "2 custom patterns were not tested for backtracking (the test cannot read every part of them); they "
                "run without a time limit"),
    ((3, 0, 2), "3 custom patterns passed the test for backtracking and 2 were not tested (the test cannot read every "
                "part of them); they run without a time limit"),
    ((1, 1, 1), "1 custom pattern passed the test for backtracking and 2 were not tested (no separate process could "
                "be started; the test cannot read every part of it); they run without a time limit"),
])
def test_the_general_line_says_the_patterns_the_test_cannot_read(counts, line):
    """The lead's wording of 2026-12-18 (ruling (c)): the cause of the patterns not tested, both causes in one
    parenthesis. Mutant: an unreadable pattern counted as passed"""
    try:
        made = regex_probe.custom_patterns_line(*counts)
    except TypeError:  # the line before: two counts only
        made = None
    assert made == f"forbidden_patterns.custom: {line} {regex_probe.CUSTOM_LINE_POINTER}"


def _project(tmp_path, items):
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    body = "".join(f"    - id: {name}\n      regex: '{regex}'\n" for name, regex in items)
    (root / ".headrace" / "rules.yaml").write_text(f"forbidden_patterns:\n  custom:\n{body}", encoding="utf-8")
    return root


def test_no_pattern_with_a_cut_counts_as_passed_without_the_warning_that_names_the_cut(tmp_path, caplog):
    """The lead's condition on ruling (c): a pattern counted as passed that has a cut in its record carries, in the
    same load, a warning that names it; and a pattern with a part the test cannot read is not counted as passed.
    The probe runs here in its limited child, on its short lines. Mutant: an unreadable pattern counted as passed"""
    items = [("ahead", K7), ("deep", DEEP), ("long", LONG_PREFIX), ("back", K6), ("todo", r"\bTODO\b")]
    root = _project(tmp_path, items)
    with caplog.at_level(logging.INFO, logger="headrace"):
        manager = ConfigManager(str(root))
        kept = [item["id"] for item in manager.config.get("forbidden_patterns", {}).get("custom", [])]
    warnings = [record.getMessage() for record in caplog.records if record.levelno >= logging.WARNING]
    passed = 0
    for name, regex in items:
        if name not in kept:
            continue
        if regex_probe.tested_for_backtracking(regex):
            passed += 1
            for sentence in regex_probe.untried_parts(regex):
                assert any(f"item '{name}': {sentence}" in warning for warning in warnings), (name, warnings)
        if getattr(regex_probe, "unread_parts", lambda regex: [])(regex):
            assert not regex_probe.tested_for_backtracking(regex), name
    assert "back" in kept and not regex_probe.tested_for_backtracking(K6)
    assert manager.custom_patterns_line is not None and f"{passed} custom pattern" in manager.custom_patterns_line, \
        manager.custom_patterns_line
    assert "the test cannot read every part of" in manager.custom_patterns_line, manager.custom_patterns_line


def test_the_text_a_lookahead_inside_a_group_asks_for_is_on_the_line():
    """The first look at rd3, m-11 (w72 point 9): a lookahead inside a group before the repeated group asks for its
    text after the run, as one at the top does. Mutant: the lookaheads inside groups not collected"""
    lines = regex_probe.probe_inputs(r"(?:q(?=yy))?(a|aa)+$")
    assert any(line.endswith("a" * 50 + "yy") or line.endswith("yy") and "a" * 50 in line for line in lines), lines


def test_the_documents_say_what_the_test_is_and_quote_what_it_says():
    """w72 point 4: GUIDE and CONFIG no longer give a closed list of kinds; they say what the test is (a reading and a
    recipe that catch the common shapes), name the parts it cannot read and its budgets, and CONFIG quotes each
    sentence the record makes, and the general line of the patterns it cannot read. Mutant: a sentence changed in the
    code alone"""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    section = config[config.index("## 11."):config.index("## 12.")]
    for text in (readme, section):
        assert "Three kinds of such a" not in text and "a reading and a recipe" in text
        for example in (K5, K6, K7):
            assert f"`{example}`" in text, example
    for regex in (r"b+c+d+e+f+g+h+i+(a|aa)+$", r"(?:b|c|d|e|f|g|a|aa)+$", K7, DEEP):
        for sentence in regex_probe.untried_parts(regex):
            assert sentence in section, sentence
    lines = regex_probe.untried_parts(LONG_PREFIX)[-1]
    built = lines.split(" built ")[1].split(" of its lines")[0]
    budget = lines.split("budget of ")[1].split(" characters")[0]
    assert lines.replace(f" built {built} ", " built <N> ").replace(f"budget of {budget} ", "budget of <B> ") in section
    for counts in ((0, 0, 1), (1, 1, 1)):
        assert f"`{regex_probe.custom_patterns_line(*counts)}`" in section, counts
    assert ("regex could not be tested for backtracking (its test process ended before it answered)" in section)
