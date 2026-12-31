"""Design K1, line C, the sentences (structure/out/design-k1-settings-20261219.md, "Part three" and "Line C"; the
lead's ruling of 2026-12-19, part three "as drafted"; the designer's answers 4 and 5 of 2026-12-19).

- Answer 4 (a): the switch sentence of the MCP instructions says what switching a check on means: the level of its
  findings, their points, and whether they block, derived from the kind table (core_findings), the score's points
  (core_score.SEVERITY_SCORES) and the project's pass threshold, never typed; GUIDE and CONFIG say the same with the
  numbers of the defaults.
- Answer 5 (a): `**` and `*` may be meant, so rules check gives a warning naming what they cover: an exemption or an
  enforcement.ignore_patterns item that covers every scanned file (measured on the walk rules check makes, so `**/*`
  is caught), an ignore item of names that covers every name.
- Answer 5, the kind: the two sentences of CONFIG on the kinds of the two linters (the enforcement file is the gate's
  own layer; the rules file is the project's input), the levels kept.
- C03-8: an enforcement rule's threshold above the cap of the risk score gets a warning (the loader's verdict at level
  warning, no note of a result).
"""
import json
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.cli_rules import lint_rules
from headrace.config_enforcement import DEFAULT_GO_AHEAD_THRESHOLD
from headrace.core_findings import BY_NAME, SCORE_CAP
from headrace.core_score import SEVERITY_SCORES
from headrace.mcp_server import INSTRUCTIONS_MAX_CHARS, server_instructions



def passing_count(points, threshold):
    """core_score.passing_count (imported at the call, so that each test is red on its own before it exists)"""
    from headrace.core_score import passing_count as count
    return count(points, threshold)


REPO = Path(__file__).resolve().parent.parent
DANGER = "Dangerous-call patterns (forbidden_patterns.dangerous_calls)"
UNUSED = "Unused imports check (unused_imports.enabled)"


def _project(root: Path, rules: str = None, enforcement=None, files=("src/a.py", "src/b.py")) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for name in files:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("def f():\n    return 1\n", encoding="utf-8")
    if rules is not None or enforcement is not None:
        (root / ".headrace").mkdir(exist_ok=True)
    if rules is not None:
        (root / ".headrace" / "rules.yaml").write_text("layers: []\n" + rules, encoding="utf-8")
    if enforcement is not None:
        (root / ".headrace" / "enforcement.json").write_text(json.dumps(enforcement), encoding="utf-8")
    return root


def _instructions(root: Path) -> str:
    return server_instructions(Headrace(str(root)))


def _most_passing(points: int, threshold: float):
    """The most findings of points each that a file with no other finding passes with (score < threshold, the score
    capped at SCORE_CAP), counted here by hand: None when the score never reaches the threshold"""
    if threshold > SCORE_CAP:
        return None
    return max(n for n in range(0, SCORE_CAP + 2) if min(n * points, SCORE_CAP) < threshold) if threshold > 0 else -1


# ---------- answer 4: the switch sentence ----------

def test_passing_count_is_the_arithmetic_of_the_pass_rule():
    for points in SEVERITY_SCORES.values():
        for threshold in (0, 1, 5, 10, 45, 55, 60, 60.5, 99, 100, 100.5, 150):
            expected = _most_passing(points, threshold)
            assert passing_count(points, threshold) == (None if expected is None else max(expected, 0)), \
                (points, threshold)


def _clause(level: str, threshold: float) -> str:
    """The sentence after "on" as answer 4 asks it, built from the kind table's numbers"""
    if level == "error":
        return "on, at level error: each finding blocks."
    points = SEVERITY_SCORES[level]
    count = passing_count(points, threshold)
    if count == 0:
        return f"on, at level {level}, {points} points each: one alone reaches the pass threshold."
    head = f"on, at level {level}, {points} points each, not blocking alone: "
    if count is None:
        return head + "the score never reaches the pass threshold; severity: error blocks on each."
    return head + f"a file with no other finding passes with up to {count}; severity: error blocks on each."


def test_dangerous_calls_on_says_its_level_its_points_and_that_it_does_not_block_by_itself(tmp_path):
    root = _project(tmp_path, "forbidden_patterns:\n  dangerous_calls: true\n")
    kind = BY_NAME["pattern"]
    expected = f"{DANGER}: {_clause(kind.severity, DEFAULT_GO_AHEAD_THRESHOLD)}"
    assert expected.endswith("passes with up to 5; severity: error blocks on each.")  # the designer's measurement: five calls pass at risk 50
    assert expected in _instructions(root)


def test_the_sentence_follows_the_level_written(tmp_path):
    root = _project(tmp_path, "forbidden_patterns:\n  dangerous_calls: true\n  severity: error\n")
    assert f"{DANGER}: on, at level error: each finding blocks." in _instructions(root)
    root = _project(tmp_path / "info", "forbidden_patterns:\n  dangerous_calls: true\n  severity: info\n")
    assert f"{DANGER}: {_clause('info', 60)}" in _instructions(root)


def test_the_sentence_follows_the_projects_pass_threshold(tmp_path):
    rule = {"name": "strict", "check_type": "pre-write", "threshold": 45, "blocking": True}
    root = _project(tmp_path, "forbidden_patterns:\n  dangerous_calls: true\n", {"enforcement": {"rules": [rule]}})
    text = _instructions(root)
    assert f"{DANGER}: {_clause('warning', 45)}" in text
    assert "passes with up to 4;" in text
    for threshold, words in ((150, "the score never reaches the pass threshold;"),
                             (10, "one alone reaches the pass threshold.")):
        rule = dict(rule, threshold=threshold)
        root = _project(tmp_path / str(threshold), "forbidden_patterns:\n  dangerous_calls: true\n",
                        {"enforcement": {"rules": [rule]}})
        text = _instructions(root)
        assert f"{DANGER}: {_clause('warning', threshold)}" in text
        assert words in text


def test_unused_imports_on_is_stated_by_the_same_rule(tmp_path):
    root = _project(tmp_path, "unused_imports:\n  enabled: true\n")
    kind = BY_NAME["unused_import"]
    assert f"{UNUSED}: {_clause(kind.severity, 60)}" in _instructions(root)


def test_a_switch_that_is_off_keeps_its_sentence(tmp_path):
    text = _instructions(_project(tmp_path, "naming: {}\n"))
    assert f"{DANGER}: off." in text and f"{UNUSED}: off." in text


def test_both_on_stay_within_the_budget_and_are_sent(tmp_path):
    rules = ("forbidden_patterns:\n  dangerous_calls: true\n  severity: warning\nunused_imports:\n  enabled: true\n"
             "exemptions:\n  - {pattern: 'src/a.py', reason: generated}\n")
    text = _instructions(_project(tmp_path, rules))
    assert len(text) <= INSTRUCTIONS_MAX_CHARS
    assert f"{DANGER}: {_clause('warning', 60)}" in text
    assert f"{UNUSED}: {_clause('info', 60)}" in text


def _doc_phrase() -> str:
    """GUIDE's and CONFIG's sentence of the dangerous-call switch, its numbers from the defaults"""
    kind = BY_NAME["pattern"]
    points = SEVERITY_SCORES[kind.severity]
    count = passing_count(points, DEFAULT_GO_AHEAD_THRESHOLD)
    return (f"the findings of `dangerous_calls` are at `{kind.severity}` level (`{kind.level_keys[0][0]}`), {points} points each, and do not "
            f"block by themselves: at the default pass threshold {DEFAULT_GO_AHEAD_THRESHOLD} a file with no other "
            f"finding passes with up to {count}, and `severity: error` blocks on each")


def test_readme_says_it_in_both_rows_and_config_in_its_section():
    readme = (REPO / "docs/GUIDE.md").read_text(encoding="utf-8")
    rows = [line for line in readme.splitlines() if line.startswith(("| **Forbidden patterns**", "| Forbidden patterns"))]
    assert len(rows) == 2 and all(_doc_phrase() in row for row in rows)
    config = (REPO / "CONFIG.md").read_text(encoding="utf-8")
    section = config.split("## 11. Forbidden patterns", 1)[1].split("\n## ", 1)[0]
    assert _doc_phrase() in section


# ---------- answer 5 (a): what `**` and `*` cover ----------

def _found(root: Path, words: str):
    return [(f["level"], f["message"], f["file"]) for f in lint_rules(root) if words in f["message"]]


COVERS = "covers every scanned file"


def test_an_exemption_that_covers_every_scanned_file_is_a_warning(tmp_path):
    for pattern in ("**", "**/*", "src/**"):
        root = _project(tmp_path / str(len(pattern)), f"exemptions:\n  - {{pattern: '{pattern}', reason: r}}\n")
        assert _found(root, COVERS) == [
            ("warning", f"exemption '{pattern}' covers every scanned file (2 files): no file is checked",
             ".headrace/rules.yaml")], pattern


def test_an_exemption_with_checks_names_them(tmp_path):
    root = _project(tmp_path, "exemptions:\n  - {pattern: '**', reason: r, checks: [size, naming]}\n")
    assert _found(root, COVERS) == [
        ("warning", "exemption '**' covers every scanned file (2 files): the checks it names (size, naming) run for "
                    "no file", ".headrace/rules.yaml")]


def test_an_exemption_that_leaves_a_file_checked_gets_none(tmp_path):
    root = _project(tmp_path, "exemptions:\n  - {pattern: 'src/a.py', reason: r}\n")
    assert _found(root, COVERS) == []
    root = _project(tmp_path / "out", "exemptions:\n  - {pattern: '**', reason: r}\n", files=())
    assert _found(root, COVERS) == []  # nothing scanned: nothing covered


def test_an_ignore_patterns_item_that_covers_every_file_is_a_warning(tmp_path):
    for item in ("**", "*", "*.py"):
        root = _project(tmp_path / str(len(item)), None, {"enforcement": {"ignore_patterns": [item]}})
        assert _found(root, COVERS) == [
            ("warning", f"ignore_patterns '{item}' covers every scanned file (2 files): no file is checked",
             ".headrace/enforcement.json")], item


def test_an_ignore_item_of_names_that_covers_every_name_is_a_warning(tmp_path):
    rules = ("naming:\n  ignore: ['*']\nduplication:\n  ignore: ['?*']\n  content:\n    ignore: '**'\n"
             "forbidden_patterns:\n  ignore_names: ['*', 'os.*']\n")
    found = _found(_project(tmp_path, rules), "covers every name")
    assert found == [
        ("warning", "naming.ignore pattern '*' covers every name: the check reports no name", ".headrace/rules.yaml"),
        ("warning", "duplication.ignore pattern '?*' covers every name: the check reports no name",
         ".headrace/rules.yaml"),
        ("warning", "duplication.content.ignore pattern '**' covers every name: the check reports no name",
         ".headrace/rules.yaml"),
        ("warning", "forbidden_patterns.ignore_names pattern '*' covers every name: the check reports no name",
         ".headrace/rules.yaml")]


def test_a_name_pattern_that_leaves_a_name_out_gets_none(tmp_path):
    rules = "naming:\n  ignore: ['get_*', '??*', '[a-z]*', '*x']\n"
    assert _found(_project(tmp_path, rules), "covers every name") == []


def test_family_rules_are_named_by_their_place(tmp_path):
    rules = "language: [python, go]\nlanguages:\n  go:\n    naming:\n      ignore: ['*']\n"
    assert [message for _, message, _ in _found(_project(tmp_path, rules), "covers every name")] == [
        "languages.go.naming.ignore pattern '*' covers every name: the check reports no name"]


def test_the_cover_warnings_leave_the_exit_code(tmp_path, monkeypatch, capsys):
    import sys
    from headrace.cli import main
    root = _project(tmp_path, "exemptions:\n  - {pattern: '**', reason: r}\nnaming:\n  ignore: ['*']\n")
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check"])
    try:
        code = main()
    except SystemExit as stop:
        code = stop.code
    assert code in (0, None), capsys.readouterr().out


# ---------- C03-8: a threshold above the cap of the score ----------

ABOVE = f"is above {SCORE_CAP}, the highest risk score"


def test_a_blocking_threshold_above_the_cap_is_a_warning_of_rules_check(tmp_path):
    rule = {"name": "strict", "check_type": "pre-write", "threshold": 150, "blocking": True}
    root = _project(tmp_path, None, {"enforcement": {"rules": [rule]}})
    assert _found(root, ABOVE) == [
        ("warning", f"enforcement layer configuration .headrace/enforcement.json: rule 1 'strict': threshold 150 {ABOVE},"
                    " so it never blocks by the score: only an error-level finding blocks",
         ".headrace/enforcement.json")]


def test_a_warning_rule_above_the_cap_says_the_score_never_reaches_it(tmp_path):
    rule = {"name": "soft", "check_type": "post-write", "threshold": 101}
    root = _project(tmp_path, "enforcement:\n  rules:\n    - " + json.dumps(rule) + "\n")
    assert _found(root, ABOVE) == [
        ("warning", f"enforcement layer configuration .headrace/rules.yaml: rule 1 'soft': threshold 101 {ABOVE}, so "
                    "the score never reaches it", ".headrace/rules.yaml")]


def test_a_threshold_at_the_cap_or_below_gets_none(tmp_path):
    rule = {"name": "strict", "check_type": "pre-write", "threshold": SCORE_CAP}
    assert _found(_project(tmp_path, None, {"enforcement": {"rules": [rule]}}), ABOVE) == []


def test_the_threshold_warning_is_no_note_of_a_result_and_the_threshold_applies(tmp_path):
    rule = {"name": "strict", "check_type": "pre-write", "threshold": 150, "blocking": True}
    root = _project(tmp_path, None, {"enforcement": {"rules": [rule]}})
    guard = Headrace(str(root))
    assert guard.go_ahead_threshold == 150
    result = guard.check_file("src/a.py")
    assert not any(ABOVE in note for note in result.skipped_checks)


# ---------- answer 5, the kind of the two linters ----------

ENFORCEMENT_KIND = "The enforcement file is the gate's own layer: every key it does not read is an error."
RULES_KIND = ("The rules file is the project's input, read by Headrace versions older and newer than the one that wrote "
              "it: a key it does not read is a warning, except where its absence widens what the file allows (an "
              "exemption entry without `checks`), which is an error.")


def test_config_writes_the_two_kinds_where_the_designer_named_them():
    config = (REPO / "CONFIG.md").read_text(encoding="utf-8")
    bullet = next(line for line in config.splitlines() if line.startswith("- `error`: every warning that loading"))
    assert ENFORCEMENT_KIND in bullet
    exemptions = config.split("### Exemptions (`exemptions`)", 1)[1].split("\n### ", 1)[0]
    assert RULES_KIND in exemptions


def test_the_levels_the_two_sentences_state_hold(tmp_path):
    rules = "colour: blue\nexemptions:\n  - {pattern: 'src/a.py', reason: r, chekcs: [size]}\n"
    root = _project(tmp_path, rules, {"enforcement": {"rules": [], "colour": 1}})
    levels = {f["message"]: f["level"] for f in lint_rules(root)}
    assert [level for message, level in levels.items() if "colour" in message and "enforcement" in message] == ["error"]
    assert [level for message, level in levels.items()
            if "colour" in message and "enforcement" not in message] == ["warning"]
    assert [level for message, level in levels.items() if "chekcs" in message] and \
        all(level == "error" for message, level in levels.items() if "chekcs" in message)


def test_config_names_the_new_warnings_in_rules_checks_list():
    from headrace.config_lint_coverage import EVERY_NAME
    config = (REPO / "CONFIG.md").read_text(encoding="utf-8")
    bullet = next(line for line in config.splitlines() if line.startswith("- `warning`: an unknown key of the `r`"))
    assert f"naming.ignore pattern '*' {EVERY_NAME}" in bullet
    assert f"exemption '**' {COVERS} (12 files): no file is checked" in bullet
    assert f"`threshold` is above {SCORE_CAP}, the highest risk score" in bullet
    section = config.split("### Enforcement rules (`enforcement.rules`)", 1)[1].split("\n### ", 1)[0]
    assert f"threshold 150 {ABOVE}, so it never blocks by the score: only an error-level finding blocks" in section


def test_readme_quotes_the_instructions_sentence_at_the_defaults():
    kind = BY_NAME["pattern"]
    sentence = f"{DANGER}: {_clause(kind.severity, DEFAULT_GO_AHEAD_THRESHOLD)}"
    assert f"(`{sentence}`, and at level error `on, at level error: each finding blocks.`)" in (REPO / "docs/GUIDE.md").read_text(encoding="utf-8")


# ---------- the lead's ruling of 2026-12-21 on the independent look (finding 4) ----------

def test_the_sentence_says_how_to_block_by_the_value_and_names_no_level_key_at_its_default(tmp_path):
    """His answer 4: "not only 'set `severity: error` to block'", that as well; the value to set is said, the level
    key at its default is not (his rule Q9: a level key is named where it is not its default)"""
    text = _instructions(_project(tmp_path, "forbidden_patterns:\n  dangerous_calls: true\n"))
    assert "; severity: error blocks on each." in text
    assert "forbidden_patterns.severity" not in text


def _layered(root: Path, rules: str, layers: int = 4, family: str = None) -> Path:
    from test_mcp_instructions_weights import project
    project(root, layers)
    path = root / ".headrace" / "rules.yaml"
    path.write_text(path.read_text(encoding="utf-8") + rules, encoding="utf-8")
    if family is not None:
        (root / "svc").mkdir()
        (root / "svc" / "go.mod").write_text("module x\n", encoding="utf-8")
        (root / "svc" / "main.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")
        (root / ".headrace" / "rules.go.yaml").write_text(family, encoding="utf-8")
    return root


ON = "forbidden_patterns:\n  dangerous_calls: true\n"
AT_ERROR = "forbidden_patterns:\n  dangerous_calls: true\n  severity: error\n"
UNUSED_ON = "unused_imports:\n  enabled: true\n"
# The independent look's configurations (look-k1-b-c-20261221.md, section 7), and the neighbours of each
LOOK = {"dangerous calls + layers": (ON, 4, None), "at error + layers": (AT_ERROR, 4, None),
        "both + layers": (ON + UNUSED_ON, 4, None),
        "both + layers, cycles off": (ON + UNUSED_ON + "dependency_cycles:\n  enabled: false\n", 4, None),
        "both + a family file": (ON + UNUSED_ON, 0, "size:\n  max_function_lines: 30\n"),
        "unused imports + layers": (UNUSED_ON, 4, None), "no switch + layers": ("", 4, None),
        "dangerous calls, no layers": (ON, 0, None), "both, no layers": (ON + UNUSED_ON, 0, None),
        "both + eight layers": (ON + UNUSED_ON, 8, None)}


def _without_levels(monkeypatch, guard) -> str:
    """The instructions with the one candidate of line C taken out of the order: the text the base sends"""
    from headrace import mcp_fitting
    made = mcp_fitting._candidates
    with monkeypatch.context() as patch:
        patch.setattr(mcp_fitting, "_candidates", lambda *args, **kwargs: [
            (kind, changes) for kind, changes in made(*args, **kwargs) if kind != "levels"])
        return server_instructions(guard)


def _plain(text: str, guard) -> str:
    """text without what the switches that are on mean, and without the pointer"""
    from headrace import mcp_sections
    from headrace.mcp_deviations import POINTER, SHORT_POINTER
    families = mcp_sections.checked_families(guard)
    for plain, meant in zip(mcp_sections.switch_forms(guard.config, families),
                            mcp_sections.switch_forms(guard.config, families, guard.go_ahead_threshold)):
        for short, long in zip(plain, meant):
            text = text.replace(long, short)
    return "\n".join(line for line in text.splitlines() if line not in (POINTER, SHORT_POINTER))


@pytest.mark.parametrize("width", ["real", "120"])
@pytest.mark.parametrize("name", list(LOOK))
def test_every_piece_the_base_sends_is_sent_and_the_meaning_yields_first(tmp_path, monkeypatch, name, width):
    """Nothing that fitted before line C is pushed out by what the switches mean: it is the piece that yields first,
    sent where it fits beside everything else, and where it does not the pointer stands for it"""
    from headrace import mcp_sections
    from test_mcp_instructions_weights import PATH_120
    if width == "120":
        monkeypatch.setattr(mcp_sections, "path_shown", lambda path: PATH_120)
    rules, layers, family = LOOK[name]
    guard = Headrace(str(_layered(tmp_path / "p", rules, layers, family)))
    base, head = _without_levels(monkeypatch, guard), server_instructions(guard)
    assert _as_ruled(guard, base, head), (name, base, head)


def _as_ruled(guard, base: str, head: str) -> bool:
    """The lead's ruling of 2026-12-21: head is base (what the pass sends, every piece in main's words and order) with
    what each switch that is on means ADDED where it fits beside all of it; where it does not, base with the pointer
    standing for it where base sent none (the longer where it fits); and only in the window (no room even for the short
    pointer) base with the range above the size limits given way and the pointer standing"""
    from _instructions_budget import budgeted_length
    from headrace import mcp_sections
    from headrace.mcp_deviations import POINTER, SHORT_POINTER
    assert budgeted_length(head, guard.project_path) <= INSTRUCTIONS_MAX_CHARS
    families = mcp_sections.checked_families(guard)
    pairs = [(short, long) for plain, meant in zip(mcp_sections.switch_forms(guard.config, families),
                                                   mcp_sections.switch_forms(guard.config, families,
                                                                             guard.go_ahead_threshold))
             for short, long in zip(plain, meant) if short != long]
    added = base
    for short, long in pairs:
        added = added.replace(short, long, 1)
    if not pairs or head == added:
        return head == added and budgeted_length(added, guard.project_path) <= INSTRUCTIONS_MAX_CHARS
    if budgeted_length(added, guard.project_path) <= INSTRUCTIONS_MAX_CHARS:
        return False  # it fitted and was not added
    lines = base.splitlines()
    if {POINTER, SHORT_POINTER} & set(lines):
        return head == base

    def pointed(lines, pointer):
        return "\n".join(lines[:-1] + [pointer] + lines[-1:])
    for pointer in (POINTER, SHORT_POINTER):
        if budgeted_length(pointed(lines, pointer), guard.project_path) <= INSTRUCTIONS_MAX_CHARS:
            return head == pointed(lines, pointer)
    plain, long_size = mcp_sections.size_sentences(guard)
    window = [plain if line == long_size else line for line in lines]
    return head in (pointed(window, POINTER), pointed(window, SHORT_POINTER))


def test_where_everything_fits_the_meaning_is_sent(tmp_path):
    guard = Headrace(str(_layered(tmp_path / "p", ON + UNUSED_ON, 0)))
    text = server_instructions(guard)
    assert f"{DANGER}: {_clause('warning', 60)}" in text and f"{UNUSED}: {_clause('info', 60)}" in text
