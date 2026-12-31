"""Whatever is left out is pointed to (the designer's answer 9 of 2026-12-05, which weighs the silence principle over
his invariant of 2026-11-20, "every line main sent is sent"; the gate's sentence and a required opinion's sentence are
always sent), by the fitting of his answer 2 of 2026-12-06 (headrace.mcp_fitting): the pointer's room first, then each
thing once in one written order, where it fits. The longer forms that state nothing new, the rules sentence of family
files ("the built-in defaults apply wherever the family files set nothing", the designer's Part B 2) and each longer
list, come after everything else of the order, so they never cost anything.

The configurations are the review's 840: the bodies "cycles off", "switches" and "heavy" in 1 to 10 family files of a
project of every language, each also with a shared rules file that cannot be read; four family files of an ordinary
project; a Python and Go project with one family file (a source, empty, broken YAML); no family file with an
unreadable shared file; ten heavy family files of the ordinary project; each with the shown path /p plus 0, 20, 40, 80
or 120 characters (mcp_sections.path_shown replaced) and the real path, in the plain case and the roots case."""

import pytest

from headrace import Headrace, mcp_sections, mcp_server
from headrace.config_files import DEFAULTS_UNDER_FAMILY_FILES
from headrace.languages import FAMILY_NAMES
from _instructions_budget import budgeted_length
from _instructions_fitting import assert_fitted, left_out, pointed, said, summaries

ALL = {
    "pyproject.toml": "[project]\nname='p'\n", "app/a.py": "def f():\n    return 1\n",
    "web/package.json": "{}\n", "web/a.js": "function f() { return 1; }\n",
    "go/go.mod": "module x/g\n\ngo 1.21\n", "go/a.go": "package g\n\nfunc F() int { return 1 }\n",
    "jv/pom.xml": "<project></project>\n", "jv/src/main/java/A.java": "class A { int f() { return 1; } }\n",
    "rs/Cargo.toml": "[package]\nname='r'\nversion='0.1.0'\n", "rs/src/lib.rs": "pub fn f() -> i32 { 1 }\n",
    "ph/composer.json": '{"autoload": {"psr-4": {"A\\\\": "src/"}}}\n', "ph/src/A.php": "<?php\nfunction f() { return 1; }\n",
    "cs/A.csproj": "<Project></Project>\n", "cs/A.cs": "class A { int F() { return 1; } }\n",
    "sw/Package.swift": "// swift-tools-version:5.5\nimport PackageDescription\n",
    "sw/Sources/A/a.swift": "func f() -> Int { return 1 }\n",
    "cp/CMakeLists.txt": "project(c)\n", "cp/a.cpp": "int f() { return 1; }\n",
    "rr/DESCRIPTION": "Package: r\n", "rr/R/a.R": "f <- function() 1\n",
}
ORDINARY = {
    "pyproject.toml": "[project]\nname = 'p'\n", "app/main.py": "def run():\n    return 1\n",
    "web/package.json": "{}\n", "web/index.js": "function mainThing() {\n  return 1;\n}\n",
    "svc/go.mod": "module x/svc\n\ngo 1.21\n", "svc/main.go": "package main\n\nfunc main() {}\n",
    "native/CMakeLists.txt": "project(n)\n", "native/lib.cpp": "int add_one(int x) {\n    return x + 1;\n}\n",
    "cs/App.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n", "cs/Program.cs": "class P { void M() {} }\n",
}
SMALL = {"app/main.py": "def run():\n    return 1\n", "svc/go.mod": "module x/svc\n\ngo 1.21\n",
         "svc/main.go": "package main\n\nfunc main() {}\n"}
HEAVY = ("naming:\n  functions: snake_case\n  classes: PascalCase\n  ignore: [aaa, bbb, ccc]\n"
         "size:\n  max_file_lines: 111\n  max_function_lines: 22\n  warn_function_lines: 20\n  severity: warning\n"
         "duplication:\n  enabled: false\ntest_presence:\n  enabled: true\nunused_imports:\n  enabled: false\n"
         "dependency_cycles:\n  enabled: false\nforbidden_patterns:\n  dangerous_calls: false\n  severity: info\n")
BODIES = {"cyc": "dependency_cycles:\n  enabled: false\n",
          "sw": "dependency_cycles:\n  enabled: false\nunused_imports:\n  enabled: true\nforbidden_patterns:\n"
                "  dangerous_calls: true\nduplication:\n  enabled: false\n",
          "heavy": HEAVY}
FOUR = {"go": "size:\n  max_function_lines: 5\nforbidden_patterns:\n  custom:\n    - id: todo-go\n      regex: 'TODO'\n"
              "      message: no TODO here\n      severity: warning\n",
        "cpp": "naming:\n  functions: snake_case\nsize:\n  max_function_lines: 4\n",
        "csharp": "size:\n  max_function_lines: 3\n", "js": "naming:\n  functions: camelCase\n"}
UNREADABLE = "layers: [unclosed\n"
PATHS = (0, 20, 40, 80, 120, None)  # None: the real path


def _projects():
    """name -> (sources, family files, an unreadable shared file or not): 70 projects"""
    projects = {}
    for body_name, body in BODIES.items():
        for count in range(1, 11):
            for unreadable in (False, True):
                files = {family: body for family in FAMILY_NAMES[-count:]}
                projects[f"{body_name}-{count}-{unreadable}"] = (ALL, files, unreadable)
    for unreadable in (False, True):
        projects[f"four-{unreadable}"] = (ORDINARY, FOUR, unreadable)
        for kind, body in (("source", "size:\n  max_function_lines: 5\n"), ("empty", ""), ("broken", "a: [\n")):
            projects[f"small-{kind}-{unreadable}"] = (SMALL, {"go": body}, unreadable)
    projects["none-True"] = (SMALL, {}, True)
    projects["ten-heavy"] = (ORDINARY, {family: HEAVY for family in FAMILY_NAMES}, False)
    return projects


def _write(root, sources, families, unreadable):
    for rel, text in sources.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / ".headrace").mkdir()
    for family, body in families.items():
        (root / ".headrace" / f"rules.{family}.yaml").write_text(body, encoding="utf-8")
    if unreadable:
        (root / ".headrace" / "rules.yaml").write_text(UNREADABLE, encoding="utf-8")
    return root


def test_projects_and_paths_are_the_review_s_840():
    assert len(_projects()) * len(PATHS) * 2 == 840


NEVER_LEFT_OUT = ("A check passes when ", "second_opinion ")  # the gate's sentence; a required opinion's sentence


def _the_840(tmp_path, monkeypatch):
    """(name, guard, roots) of each of the review's 840 configurations, its shown path set"""
    real_shown = mcp_sections.path_shown
    for name, (sources, families, unreadable) in _projects().items():
        guard = Headrace(str(_write(tmp_path / name, sources, families, unreadable)))
        for padding in PATHS:
            shown = real_shown if padding is None else (lambda path, text="/p" + "x" * padding: text)
            monkeypatch.setattr(mcp_sections, "path_shown", shown)
            for roots in (False, True):
                yield f"{name}|{padding}|{'roots' if roots else 'plain'}", guard, roots


def test_whatever_is_left_out_is_pointed_to_in_the_review_s_840_configurations(tmp_path, monkeypatch):
    """The designer's answer 9 and the first criterion of his answer 2: in each configuration the pointer is sent
    exactly where a line, a piece or a deviation is left out (left_out: the count of his table, in which the
    families' sentence given as its shorter form is a piece left out), and the two lines that are never left out are
    sent. Both forms of the rules sentence are met. Mutants: no pointer's room; the longer rules sentence always"""
    used, unpointed = {True: 0, False: 0}, {}
    for name, guard, roots in _the_840(tmp_path, monkeypatch):
        text, first = mcp_server.server_instructions(guard, roots), 1 if roots else 0
        head = text.splitlines()
        budgeted = budgeted_length(text, guard.project_path)  # the path at the width (answer 9)
        assert budgeted <= mcp_server.INSTRUCTIONS_MAX_CHARS and not text.endswith("..."), name
        assert all(any(h.startswith(line.split(". ")[0]) for h in head)
                   for line in summaries(guard, roots)[(1, False)] if line.startswith(NEVER_LEFT_OUT)), (name, text)
        if pointed(text) != bool(left_out(guard, roots, text)):
            unpointed[name] = text
        used[DEFAULTS_UNDER_FAMILY_FILES in head[first]] += 1
    assert unpointed == {}
    assert used[True] and used[False], used


def test_the_families_sentence_is_sent_whole_where_it_fits_else_as_its_pointer(tmp_path, monkeypatch):
    """The budget swept in steps of 4 characters over three projects (the path counts at the width whatever its
    length, so the budget moves the edge): each text holds what every text of the fitting holds (assert_fitted: the
    full sentence is never left out where it fits beside what is sent), and both forms are met. Mutant: the full
    sentence whatever the length"""
    seen = set()
    for name in ("cyc-1-False", "cyc-2-False", "cyc-1-True"):
        sources, families, unreadable = _projects()[name]
        guard = Headrace(str(_write(tmp_path / name, sources, families, unreadable)))
        for padding in range(0, 160, 4):
            monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 1500 - padding)
            for roots in (False, True):
                text = mcp_server.server_instructions(guard, roots)
                assert_fitted(guard, roots, text)
                seen.add("full" if "Rules per language (" in text else
                         "pointer" if "Family rules apply (" in text else "neither")
    assert {"full", "pointer"} <= seen, seen


@pytest.mark.parametrize("roots", [False, True], ids=["plain", "roots"])
def test_the_longer_sentence_where_it_fits(tmp_path, roots, monkeypatch):
    """A small project with one family file and a short path: the plain case sends the longer rules sentence; the
    roots case, whose first two sentences are longer, has no room for it after the families' sentence and sends the
    shorter one (the path counts at the width, AZ13-5: the budget grows by what the short path saved before, by
    the short pointer, and by the line that rules files are written by hand, always sent since 2026-12-07; and by what
    the size sentence's long form adds, the range above the limits, since a text without it carries the pointer: the
    designer's answer 2 of 2026-12-17)"""
    from headrace.mcp_deviations import SHORT_POINTER
    from headrace.mcp_notes import RULES_BY_HAND
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: "/p")
    guard = Headrace(str(_write(tmp_path / "p", SMALL, {"go": "size:\n  max_function_lines: 5\n"}, False)))
    plain_size, long_size = mcp_sections.size_sentences(guard)
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 1500 + mcp_sections.PATH_WIDTH - 2 + len(SHORT_POINTER) + 1
                        + len(RULES_BY_HAND) + 1 + len(long_size) - len(plain_size))
    lines = mcp_server.server_instructions(guard, roots).splitlines()
    if roots:
        assert lines[1] == "The rules are the built-in default rules (no shared rules file; family files: go)."
        assert "Rules per language (family files) apply to the files of go, laid over the rest of the rules." in lines
    else:
        assert lines[0].endswith(f"the family files (no shared rules file; family files: go); "
                                 f"{DEFAULTS_UNDER_FAMILY_FILES}.")


# ---------- a longer form that states nothing new never costs anything ----------

def _without_longer_forms(monkeypatch):
    """The fitting without its two kinds of longer form that state nothing new: the rules sentence of family files
    and each longer list"""
    from headrace import mcp_fitting
    real = mcp_fitting._candidates
    monkeypatch.setattr(mcp_fitting, "_candidates", lambda *given: [
        (kind, changes) for kind, changes in real(*given) if kind not in ("rules", "lists")])


def _costs(guard, roots: bool, longer: str, shorter: str) -> list:
    """What the text with the longer forms loses against the text without them: a line or a piece, more deviations
    only counted, a pointer where the other needs none"""
    lost = sorted(set(left_out(guard, roots, longer)) - set(left_out(guard, roots, shorter)))
    return lost + (["counted"] if said(longer)[1] > said(shorter)[1] else []) + (
        ["pointer"] if pointed(longer) and not pointed(shorter) else [])


def test_a_longer_form_never_costs_anything_in_the_840(tmp_path, monkeypatch):
    """The rules sentence of family files and each longer list come after every line, piece and deviation of the one
    order (the lead's ruling on Part B 1 and 2, "each longer form ... only where it still fits after them"): the
    text with them sends every line and piece the text without them sends, counts no more deviations and needs no
    pointer the other does not; and they are met, so the comparison is not empty. The third look's example,
    cyc-9-False at padding 0 in the roots case, is held by name below"""
    costly, differing = {}, 0
    for name, guard, roots in _the_840(tmp_path, monkeypatch):
        longer = mcp_server.server_instructions(guard, roots)
        with monkeypatch.context() as patch:
            _without_longer_forms(patch)
            shorter = mcp_server.server_instructions(guard, roots)
        differing += longer != shorter
        lost = _costs(guard, roots, longer, shorter)
        if lost:
            costly[name] = lost
    assert costly == {}, (len(costly), sorted(costly.items())[:3])
    assert differing


def test_the_third_look_s_example_keeps_main_s_switches_line(tmp_path, monkeypatch):
    """cyc-9-False, padding 0, roots: the long rules sentence cost the families' pointer and the switches line (the
    budget grows by the line that rules files are written by hand, always sent since 2026-12-07, and by the quotes
    of the values in the layers' line, there since every value is quoted, 2026-12-12, so that the room the example
    was about stays the same; the first line's length is as before: its directory gained two quotes and its
    "client's" lost two characters, 2026-12-17)"""
    from headrace.mcp_notes import RULES_BY_HAND
    sources, families, unreadable = _projects()["cyc-9-False"]
    guard = Headrace(str(_write(tmp_path / "p", sources, families, unreadable)))
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: "/p")
    quotes = mcp_sections.layers_sentence(list(guard.config.get("layers") or []), 8).count("'")
    assert quotes == 24  # the twelve values of the four built-in default layers
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS",
                        mcp_server.INSTRUCTIONS_MAX_CHARS + len(RULES_BY_HAND) + 1 + quotes)
    lines = mcp_server.server_instructions(guard, True).splitlines()
    assert any(line.startswith("Dangerous-call patterns (") for line in lines), lines
