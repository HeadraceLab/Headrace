"""The designer's answer 11 of 2026-12-08 (stream families-words).

1. The no-marker info line of rules check: "when the fallback to Python fires (no marker, no `language`) and the scan
   finds source files of another family, `rules check` gives one info line" (config_lint_families.FALLBACK_LINE). His
   case, a project with `src/a.ts` alone, no marker and no `language`, gets it from `headrace rules check` in text and
   in JSON.
2. The `--families` line of methods per class: for a family of the seven whose check is off (no level writes
   size.max_class_methods for it: config_class_methods.class_methods_limit, the one answer the check and the info
   line of plain rules check ask), the view says `size.max_class_methods = off (the built-in default for this
   family; set it to switch the check on)`, not the 20 that reads as the check running at 20."""
import json
import sys

import pytest

from headrace.config_keys import size_default
from headrace import Headrace, cli, tree_sitter_parser
from headrace.cli_rules import lint_rules
from headrace.config_lint_families import FALLBACK_LINE

OFF = "size.max_class_methods = off (the built-in default for this family; set it to switch the check on)"
SEVEN = "language: [python, typescript, java, kotlin, php, csharp, swift, cpp]\n"
FILES = {"pyproject.toml": "", "src/m.py": "def f():\n    return 1\n", "src/a.ts": "class A {}\n",
         "src/A.java": "class A {}\n", "src/K.kt": "class K\n", "src/a.php": "<?php\nclass A {}\n",
         "src/A.cs": "class A {}\n", "src/a.swift": "class A {}\n", "src/a.cpp": "class A {};\n"}
FAMILIES = ["js = JavaScript + TypeScript", "jvm = Java + Kotlin", "php", "csharp", "swift", "cpp"]
PY_CLASS = size_default("max_class_methods", "python")  # design A


def _write(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _cli(monkeypatch, capsys, *args):
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", *args])
    assert cli.main() == 0
    return capsys.readouterr().out


# ---------- 1. the no-marker line fires for src/a.ts alone ----------

def test_src_a_ts_alone_gets_the_no_marker_line_in_text_and_json(tmp_path, monkeypatch, capsys):
    """The designer's case word for word: no marker, no language key, no rules file, one TypeScript file. Mutant: the
    line not given (fallback_line returns at once)"""
    root = _write(tmp_path / "p", {"src/a.ts": "export function f() { return 1; }\n"})
    monkeypatch.chdir(root)
    assert FALLBACK_LINE == ("no language marker: the primary language is taken as python; shared naming reaches "
                             "python files only; name the language in `language`")
    assert _cli(monkeypatch, capsys).splitlines().count(f"info: {FALLBACK_LINE}") == 1
    findings = json.loads(_cli(monkeypatch, capsys, "--format", "json"))
    assert [f for f in findings if f["message"] == FALLBACK_LINE] == [
        {"level": "info", "message": FALLBACK_LINE, "file": None}]


# ---------- 2. the --families line of methods per class ----------

def _class_lines(root):
    return [f["message"] for f in lint_rules(root, families=True) if "size.max_class_methods = " in f["message"]]


def test_a_family_of_the_seven_whose_check_is_off_says_off_in_the_designer_s_words(tmp_path):
    """Mutant: the view keeps Python's built-in for the seven"""
    lines = _class_lines(_write(tmp_path / "p", {**FILES, ".headrace/rules.yaml": SEVEN}))
    for family in FAMILIES:
        assert f"{family}: {OFF}" in lines
    assert f"python: size.max_class_methods = {PY_CLASS} (built-in defaults; reach all: the shared value reaches every " \
        "family)" in lines
    assert len(lines) == 7


def test_src_a_ts_alone_says_off_for_its_family(tmp_path):
    assert f"js = JavaScript + TypeScript: {OFF}" in _class_lines(_write(tmp_path / "p", {"src/a.ts": "class A {}\n"}))


@pytest.mark.parametrize("written", ["size: {max_class_methods: abc}\n", "size: {max_class_methods: null}\n"],
                         ids=["wrong", "null"])
def test_a_wrong_value_written_is_a_refusal(tmp_path, written):
    """A wrong value written could loosen the gate: the rules file cannot be loaded (design K1, line A1), which rules
    check says as an error; the view then shows the built-in rules"""
    from headrace.cli_rules import lint_rules
    root = _write(tmp_path / "p", {**FILES, ".headrace/rules.yaml": SEVEN + written})
    assert any(f["level"] == "error" and "(size.max_class_methods at line " in f["message"] for f in lint_rules(root))


def test_a_value_written_for_one_family_switches_its_line_alone(tmp_path):
    """Mutant: off for every family of the seven, written or not"""
    rules = SEVEN + "languages: {php: {size: {max_class_methods: 7}}}\n"
    lines = _class_lines(_write(tmp_path / "p", {**FILES, ".headrace/rules.yaml": rules}))
    assert "php: size.max_class_methods = 7 (.headrace/rules.yaml: languages.php; the family's own value governs)" \
        in lines  # design D, ruling 7
    assert [line for line in lines if OFF in line] == [f"{family}: {OFF}" for family in FAMILIES if family != "php"]


def test_a_family_file_writing_the_key_switches_its_line_and_the_check_runs_at_its_value(tmp_path):
    """The family-file level of the one answer (a family's rules come from its family file where one is read): a php
    family file writing size.max_class_methods: 4 makes the view say `= 4 (...)`, not off, and check runs at 4; a
    family file writing other keys only leaves the line off. Mutant: off decided with the family files hidden (the
    independent look's 03b: the view says off while the check runs at 4)"""
    big = "<?php\nclass B {\n" + "".join(f"  public function m{i}() {{ return {i}; }}\n" for i in range(5)) + "}\n"
    files = {**FILES, "src/b.php": big, ".headrace/rules.yaml": SEVEN}
    root = _write(tmp_path / "p", {**files, ".headrace/rules.php.yaml": "size: {max_class_methods: 4}\n"})
    lines = _class_lines(root)
    assert "php: size.max_class_methods = 4 (.headrace/rules.php.yaml; the family's own value governs)" in lines
    assert f"php: {OFF}" not in lines
    other = _write(tmp_path / "q", {**files, ".headrace/rules.php.yaml": "size: {max_function_lines: 40}\n"})
    assert f"php: {OFF}" in _class_lines(other)
    if not tree_sitter_parser.get_tree_sitter_parser().is_available():
        pytest.skip("the check's part: the class records come from the tree-sitter tree (the view's part ran)")
    result = Headrace(str(root)).check_file("src/b.php")
    assert [v.message for v in result.violations if v.type == "size" and "method" in v.message] == [
        "class 'B' exceeds 4 methods (5 methods)"]


def test_a_shared_value_switches_every_family_on(tmp_path):
    lines = _class_lines(_write(tmp_path / "p", {**FILES, ".headrace/rules.yaml": SEVEN + "size: {max_class_methods: 30}\n"}))
    assert not any(OFF in line for line in lines)
    assert "cpp: size.max_class_methods = 30 (.headrace/rules.yaml; reach all: the shared value reaches every family)" \
        in lines


def test_the_cli_says_off_in_text_and_json(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", {**FILES, ".headrace/rules.yaml": SEVEN})
    assert f"info: cpp: {OFF}" in _cli(monkeypatch, capsys, str(root), "--families").splitlines()
    findings = json.loads(_cli(monkeypatch, capsys, str(root), "--families", "--format", "json"))
    assert {"level": "info", "message": f"swift: {OFF}", "file": None} in findings


def test_the_documents_show_the_line():
    """CONFIG.md (section 1, the view of rules check --families), GUIDE's row of rules check and the CHANGELOG give
    the line as the view prints it"""
    from pathlib import Path
    top = Path(__file__).resolve().parents[1]
    config, readme, log = ((top / name).read_text(encoding="utf-8")
                           for name in ("CONFIG.md", "docs/GUIDE.md", "docs/CHANGELOG.md"))
    assert config.count(f"`<family>: {OFF}`") == 1
    assert readme.count(f"`{OFF}`") == 1
    assert log.count(f"`{OFF}`") == 1
