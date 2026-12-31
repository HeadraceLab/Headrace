"""The switches of the MCP instructions (the dangerous calls, the unused imports) follow the rule of the sentence of
new dependency cycles (AZL-42): the value is the one in effect for the project's language families when they agree,
and the shared value with ", other values per language (headrace rules check --families)" when they differ; the
families are those the switch has an effect for (the table of keys). In the 1,500-character budget each switch stated
per family is a candidate of the fitting's one order (headrace.mcp_fitting): a text that has no room for the changed
sentence keeps the shared one."""
from pathlib import Path

import pytest

from headrace import Headrace, mcp_sections
from headrace.mcp_server import server_instructions
from _instructions_fitting import sent
from test_mcp_instructions_weights import PATH_120, project, rules as layer_rules

UNUSED = "Unused imports check (unused_imports.enabled): {}."
DANGEROUS = "Dangerous-call patterns (forbidden_patterns.dangerous_calls): {}."
OTHER = ", other values per language (headrace rules check --families)"
SHARED_ON_GO_OFF = ("forbidden_patterns: {dangerous_calls: true}\nlanguages:\n  go:\n"
                    "    forbidden_patterns: {dangerous_calls: false}\n")
GO = {"svc/go.mod": "module x\n", "svc/main.go": "package main\n\nfunc main() {}\n"}


def _project(root, rules="", files=None, family_files=None):
    project(root, 1)
    path = root / ".headrace" / "rules.yaml"
    path.write_text(path.read_text(encoding="utf-8") + rules, encoding="utf-8")
    family_files = {f".headrace/{name}": text for name, text in (family_files or {}).items()}
    for rel, text in {**(files or {}), **family_files}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _text(root) -> str:
    """The instructions without what a switch that is on means (design K1, line C, tests/test_k1_sentences.py): the
    value of each switch, which these tests are about"""
    from _instructions_fitting import level_forms
    guard = Headrace(str(root))
    text = server_instructions(guard)
    for short, long in level_forms(guard):
        text = text.replace(long, short)
    return text


@pytest.mark.parametrize("rules, family_files, expected", [
    # the reproduction of the queue: the project's family turns the check on, the shared rules say nothing
    ("languages:\n  python:\n    unused_imports: {enabled: true}\n", None, UNUSED.format("on")),
    ("unused_imports: {enabled: true}\nlanguages:\n  python:\n    unused_imports: {enabled: false}\n", None,
     UNUSED.format("off")),
    ("", {"rules.python.yaml": "unused_imports:\n  enabled: true\n"}, UNUSED.format("on")),
    ("unused_imports: {enabled: true}\n", None, UNUSED.format("on")),
    ("", None, UNUSED.format("off")),
    ("languages:\n  python:\n    forbidden_patterns: {dangerous_calls: true}\n", None, DANGEROUS.format("on")),
    # a family that sets another key of the section leaves the switch as the shared rules give it
    ("unused_imports: {enabled: true}\nlanguages:\n  python:\n    unused_imports: {severity: warning}\n", None,
     UNUSED.format("on")),
])
def test_a_switch_is_the_value_in_effect_for_the_project_s_family(tmp_path, rules, family_files, expected):
    assert expected in _text(_project(tmp_path / "p", rules, family_files=family_files))


def test_a_family_the_project_does_not_have_changes_nothing(tmp_path):
    rules = SHARED_ON_GO_OFF
    assert DANGEROUS.format("on") in _text(_project(tmp_path / "p", rules))


def test_families_that_differ_get_the_shared_value_and_the_pointer(tmp_path):
    rules = SHARED_ON_GO_OFF
    text = _text(_project(tmp_path / "p", rules, GO))
    assert DANGEROUS.format("on" + OTHER) in text
    rules = "languages:\n  python:\n    forbidden_patterns: {dangerous_calls: true}\n"
    assert DANGEROUS.format("off" + OTHER) in _text(_project(tmp_path / "q", rules, GO))


def test_families_that_all_set_the_same_value_get_it_without_the_pointer(tmp_path):
    rules = ("languages:\n  python:\n    forbidden_patterns: {dangerous_calls: true}\n"
             "  go:\n    forbidden_patterns: {dangerous_calls: true}\n")
    assert DANGEROUS.format("on") in _text(_project(tmp_path / "p", rules, GO))


def test_a_family_the_switch_has_no_effect_for_does_not_count(tmp_path):
    """The unused imports are checked in Python files only: in a project of Python and Go whose Python rules turn the
    check on, every family it has an effect for has it on"""
    rules = "languages:\n  python:\n    unused_imports: {enabled: true}\n"
    text = _text(_project(tmp_path / "p", rules, GO))
    assert UNUSED.format("on") in text and DANGEROUS.format("off") in text


# ---------- the families are those of the files the project's checks read (the lead's ruling F6 on the review) ----

JS = {"package.json": "{}\n", "web/a.js": "eval('1')\n"}
BOTH_ON = ("languages:\n  python:\n    forbidden_patterns: {dangerous_calls: true}\n"
           "  js:\n    forbidden_patterns: {dangerous_calls: true}\n")


@pytest.mark.parametrize("rules, family_files, expected", [
    # the review's example: check reads web/a.js of a Python project with the js family's rules, which turn it on
    ("", {"rules.js.yaml": "forbidden_patterns: {dangerous_calls: true}\n"}, DANGEROUS.format("off" + OTHER)),
    ("languages:\n  python:\n    forbidden_patterns: {dangerous_calls: true}\n", None, DANGEROUS.format("off" + OTHER)),
    (BOTH_ON, None, DANGEROUS.format("on")),
    ("forbidden_patterns: {dangerous_calls: true}\n", {"rules.js.yaml": "forbidden_patterns: {dangerous_calls: true}\n"},
     DANGEROUS.format("on")),
], ids=["js-file-on", "python-on", "both-on", "agree-on"])
def test_the_js_files_of_a_python_project_count(tmp_path, rules, family_files, expected):
    root = _project(tmp_path / "p", rules, JS, family_files)
    assert Headrace(str(root)).languages == ("python",)  # the project's languages leave js out
    assert expected in _text(root)


def test_the_python_files_of_a_js_project_count(tmp_path):
    root = tmp_path / "p"
    files = {"package.json": "{}\n", "src/a.js": "export const a = 1;\n", "tools/x.py": "import os\n",
             ".headrace/rules.yaml": "languages:\n  python:\n    unused_imports: {enabled: true}\n"}
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    guard = Headrace(str(root))
    assert guard.languages == ("javascript",)
    assert UNUSED.format("on") in _text(root)
    assert "unused_import" in [v.type for v in guard.check_file("tools/x.py").violations]  # what the sentence says


LEFT_OUT = {"js": "languages:\n  js:\n    forbidden_patterns: {dangerous_calls: true}\n"}


@pytest.mark.parametrize("files, rules, expected", [
    (JS, "", ["python", "js"]),
    (GO, "", ["python", "go"]),
    ({**JS, ".gitignore": "web/\n"}, "", ["python"]),  # a file the checks do not read does not count
    (JS, "scope: [app/**, src/**]\n", ["python"]),
    ({"package.json": "{}\n", "web/a.min.js": "eval('1')\n"}, "", ["python"]),
    ({}, "", ["python"]),  # a family with rules and no file of it does not count
], ids=["js", "go", "gitignored", "out-of-scope", "minified", "no-js-file"])
def test_the_families_are_those_of_the_files_the_scan_reads(tmp_path, files, rules, expected):
    from headrace.config_family import project_families
    root = _project(tmp_path / "p", rules + LEFT_OUT["js"], {"app/a.py": "x = 1\n", **files})
    guard = Headrace(str(root))
    assert mcp_sections.checked_families(guard) == expected == list(project_families(guard))


def test_a_project_without_rules_per_language_is_not_walked_for_them(tmp_path, monkeypatch):
    """Without family rules every family reads the shared rules: the sentences state the shared values whatever the
    families, so none are looked for"""
    from headrace import config_family
    root = _project(tmp_path / "p", "", JS)
    monkeypatch.setattr(config_family, "scanned_families", lambda *args: pytest.fail("walked"))
    assert mcp_sections.checked_families(Headrace(str(root))) == []


def test_the_switches_and_the_cycle_sentence_read_the_families_through_one_function(tmp_path, monkeypatch):
    """The same function, not a copy: with the one rule replaced, every sentence that follows it changes"""
    root = _project(tmp_path / "p")
    monkeypatch.setattr(mcp_sections, "for_families", lambda *args, **kwargs: ((True, "info", True), " [rule]"))
    text = _text(root)
    assert "(forbidden_patterns.dangerous_calls): on [rule]." in text and "(unused_imports.enabled): on [rule]." in text
    assert "at level info (dependency_cycles.severity), between layers too (dependency_cycles.layers) [rule]." in text
    assert Path(mcp_sections.__file__).read_text(encoding="utf-8").count("other values per language") == 1


# ---------- the budget: each switch stated per family where the text with it still fits ----------

SHARED_ON_JS_OFF = SHARED_ON_GO_OFF.replace("go:", "js:")


def _stated(root, roots) -> tuple:
    """(whether the text states the dangerous calls per family, whether the switches line is sent), after holding
    what every text of the fitting holds (sent: within the budget, the pointer exactly where something is left out,
    the sentence stated per family wherever that fits beside what is sent, no list shorter than main sent it)"""
    guard, text = sent(root, roots)
    shared, changed = DANGEROUS.format("on"), DANGEROUS.format("on" + OTHER)
    line = [line for line in text.splitlines() if line.startswith("Dangerous-call patterns (")]
    assert len(line) <= 1 and (not line or (shared in line[0]) != (changed in line[0])), text
    return bool(line) and changed in line[0], bool(line)


@pytest.mark.parametrize("roots", [False, True], ids=["env", "roots"])
@pytest.mark.parametrize("extras", [False, True], ids=["plain", "exemptions-overrides"])
@pytest.mark.parametrize("layers", [0, 1, 2, 3, 4, 6, 8, 9, 12])
@pytest.mark.parametrize("part, family_rules", [({"app/a.py": "x = 1\n", **GO}, SHARED_ON_GO_OFF),
                                                ({"app/a.py": "x = 1\n", **JS}, SHARED_ON_JS_OFF)], ids=["go", "js"])
def test_the_changed_sentence_is_given_only_where_the_text_still_fits(tmp_path, monkeypatch, layers, extras, roots,
                                                                      part, family_rules):
    """A switch stated per family is a candidate of the one order (mcp_fitting.ORDER, after the cycles' sentence):
    the text has the changed sentence or the shared one, never both and never neither where the line is sent, and
    the changed one wherever it fits beside all that is sent"""
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: PATH_120)
    root = project(tmp_path / "p", layers, extras)
    for rel, text in part.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8") + family_rules, encoding="utf-8")
    _stated(root, roots)


# What the quotes of the values cost this test's projects at the edge (the docstring below says how it was found)
_QUOTES_COST = 20


def test_both_sides_of_the_budget_s_edge_occur(tmp_path, monkeypatch):
    """The budget grows by the line that rules files are written by hand (always sent since 2026-12-07) and by the
    weights' sentence (in the designer's wording A of 2026-12-08 it fits ahead of the switches where the edge was, and
    with the budget as before the changed sentence never fits in the layers swept), and by what the quotes of the
    values cost (every value quoted, the designer's answer 1 of 2026-12-12: swept on b440690d with 0 to 190 more
    characters, both sides occurred from 10 on and one side alone at 0; swept again on 2026-12-17 on the branch as
    carried to main, with 0, 10, 20, 30, 40, 50, 60, 80, 100, 120, 150 and 190 more: one side alone at 0 and at 10,
    both from 20 to 190), so that the edge falls inside the layers swept, as before them; the test fails if either
    side stops occurring"""
    from headrace import mcp_server
    from headrace.mcp_notes import RULES_BY_HAND
    from headrace.mcp_sections import weights_sentence
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", mcp_server.INSTRUCTIONS_MAX_CHARS + len(RULES_BY_HAND) + 1
                        + len(weights_sentence({})) + 1 + _QUOTES_COST)
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: PATH_120)
    seen = set()
    for layers in range(0, 13):
        root = _project(tmp_path / f"p{layers}", "", GO)
        (root / ".headrace" / "rules.yaml").write_text(
            layer_rules(layers, True) + SHARED_ON_GO_OFF, encoding="utf-8")
        seen.add(_stated(root, True))
    assert {(True, True), (False, True)} <= seen, seen


def test_the_readme_quotes_the_pointer_as_the_program_writes_it():
    readme = (Path(__file__).resolve().parent.parent / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert f"`{mcp_sections.OTHER_VALUES.removeprefix(', ')}`" in readme
