"""Step 5 of the design of the result of a check (design-target-result, the outputs for a person; the designer's answers
2 A, 5 A and 10 A of 2026-11-27; the lead's reading Q5 of 2026-11-28): the mandatory set in every output for a person.

- `check --format markdown` ends with the words of the text's Thresholds line, `**Thresholds**: ...` (for a directory
  after the "Skipped checks" section, one line per family of `by_family` after it, as the text prints them).
- Both reports, Markdown and HTML, for a file and a directory, carry two lines after the Verdict line: the Risk score
  (a directory's: the highest) and the Thresholds line, in `check`'s words for the same target.
- `pre-commit` (staged, working tree, and the installed hook, which calls the same function) prints every note of the
  checked files merged as `check <dir>` merges them, then the Thresholds line as `check <dir>` prints it, before the
  closing line; and under the messages of every file that has a header line and passes, its verdict line in the
  failing file's form. A file with only info findings, or none, gets no such line.

The example is the design's: seven Python files, two layers, at most 40 lines per file, dangerous calls on, a
baseline that accepts the one finding of src/legacy.py. Each docstring names the mutant run against the implementation.
"""
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from headrace import cli

from _hooks_sh_wrapper import git_env  # noqa: F401  (the fixture)
from _size_limits import CLASS, FUNCTION, limit

RULES = {"layers": [{"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["repositories"]},
                    {"name": "repositories", "pattern": "src/repositories/**", "forbidden_dependencies": []}],
         "size": {"max_file_lines": 40}, "forbidden_patterns": {"dangerous_calls": True}}
LEGACY = '"""Legacy module."""\n\n' + "".join(f"def f{i}():\n    return {i}\n" for i in range(21)) + "X = 1\n"
FILES = {"src/views/cart.py": "from src.repositories.store import load\n\n\ndef ShowCart():\n    return eval(load())\n",
         "src/pricing.py": "def Total(a, b):\n    return a + b\n", "src/legacy.py": LEGACY,
         "src/repositories/store.py": "def load():\n    return \"1\"\n",
         "tests/test_pricing.py": "def test_pricing():\n    assert True\n",
         "tests/test_legacy.py": "def test_legacy():\n    assert True\n",
         "tests/test_store.py": "def test_store():\n    assert True\n"}
# Python's built-in function and class limits, asked of the product (design A)
THRESHOLDS = (f"Thresholds: file 40 lines, function {limit('python', FUNCTION)} lines, class {limit('python', CLASS)} "
              "methods, range 10 % (.headrace/rules.yaml)")
SKIPPED = ("Skipped: layer dependencies: 5 files match no layer (src/legacy.py, src/pricing.py, tests/test_legacy.py, "
           "...)")
PRE_COMMIT = f"""
ℹ️  src/legacy.py: 1 known warning from the baseline
   - [baseline] file exceeds 40 lines (45 lines) [rule: size.max_file_lines (.headrace/rules.yaml)]
   ℹ️ src/legacy.py: 1 known finding from the baseline not counted
   ✅ src/legacy.py passes (0/100): 0 errors, 0 warnings, 0 info

⚠️  src/pricing.py: 1 warning
   - function name 'Total' does not follow the naming convention [rule: naming.functions (built-in defaults)]
   ✅ src/pricing.py passes (10/100): 0 errors, 1 warning, 0 info

❌ src/views/cart.py: 1 error
   - dependency from the 'views' layer on the 'repositories' layer is forbidden (from src.repositories.store import load) [rule: layers[views].forbidden_dependencies[repositories] (.headrace/rules.yaml)]

⚠️  src/views/cart.py: 2 warnings
   - function name 'ShowCart' does not follow the naming convention [rule: naming.functions (built-in defaults)]
   - forbidden pattern 'eval': dangerous call [rule: forbidden_patterns.dangerous_calls (.headrace/rules.yaml)]
   ⛔ src/views/cart.py does not pass (55/100, error-level violations exist): 1 error, 2 warnings, 1 info

{SKIPPED}
{THRESHOLDS}

❌ check did not pass: 1 file does not pass (src/views/cart.py); fix them and try again
"""


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True)


def _write(root: Path, files: dict) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


def _run(monkeypatch, capsys, root: Path, *argv: str):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


@pytest.fixture
def example(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """The design's example: the rules file and the baseline committed, the seven files staged"""
    root = tmp_path / "example"
    _write(root, {".headrace/rules.yaml": yaml.safe_dump(RULES, sort_keys=False), **FILES})
    assert _run(monkeypatch, capsys, root, "baseline", "src/legacy.py")[0] == 0
    for rel in FILES:
        (root / rel).unlink()
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "initial", "--no-verify")
    _write(root, FILES)
    _git(root, "add", "-A")
    return root


def _bold(line: str) -> str:
    label, rest = line.split(": ", 1)
    return f"**{label}**: {rest}"


def test_check_markdown_of_a_file_ends_with_the_thresholds_line(example, monkeypatch, capsys):
    """The design: one line at the end, after an empty line, the words of the text's Thresholds line. Mutant: the line
    not printed"""
    _, out = _run(monkeypatch, capsys, example, "check", "src/views/cart.py", "--format", "markdown")
    assert out.splitlines()[-3:] == [
        "| test_presence | info | no test file named after this file was found (the check goes by file name) | - "
        "| test_presence.enabled (built-in defaults) |",
        "", _bold(THRESHOLDS)]


def test_check_markdown_of_a_directory_has_it_after_the_skipped_checks(example, monkeypatch, capsys):
    """Section 5.5: after the "Skipped checks" section. Mutant: the line printed before the section"""
    _, out = _run(monkeypatch, capsys, example, "check", ".", "--format", "markdown")
    assert out.splitlines()[-5:] == ["## Skipped checks", "", "- " + SKIPPED[len("Skipped: "):], "", _bold(THRESHOLDS)]


FAMILY_FILES = {"pyproject.toml": "[project]\nname = 'p'\n", "src/core.py": "def f():\n    return 1\n",
                "svc/go.mod": "module ex/svc\n", "svc/gen/gen.go": "package gen\n\nfunc Make() int {\n\treturn 1\n}\n"}
FAMILY_RULES = {"size": {"overrides": [{"pattern": "svc/gen/**", "max_function_lines": 100, "reason": "generated"}]},
                "languages": {"go": {"size": {"max_file_lines": 400, "max_function_lines": 80}}}}


@pytest.fixture
def families(tmp_path, monkeypatch):
    """A project of Python and Go whose rules give Go limits of its own and a size override"""
    root = tmp_path / "families"
    _write(root, {".headrace/rules.yaml": yaml.safe_dump(FAMILY_RULES, sort_keys=False), **FAMILY_FILES})
    monkeypatch.setenv("HEADRACE_LANGUAGE", "python,go")
    return root


def _text_thresholds(out: str) -> list:
    return [line for line in out.splitlines() if line.startswith("Thresholds")]


@pytest.mark.parametrize("target", [".", "svc/gen/gen.go", "src/core.py"])
def test_check_markdown_has_the_text_s_thresholds_lines_word_for_word(families, monkeypatch, capsys, target):
    """Where the text has the lines, the Markdown has them in the same words, the line of each family included (a
    directory) and the per-value sources of a file under an override. Mutants: the family lines left out (the
    directory fails); the file's path not handed to the line (the Go file fails)"""
    _, text = _run(monkeypatch, capsys, families, "check", target, "--no-baseline")
    _, markdown = _run(monkeypatch, capsys, families, "check", target, "--no-baseline", "--format", "markdown")
    expected = _text_thresholds(text)
    assert expected and len(expected) == (2 if target == "." else 1)
    # The Analysis line of step 5b follows them where the text prints it (answer 7 A: Go read by the own reader alone)
    analysis = [line for line in text.splitlines() if line.startswith("Analysis: ")]
    expected += analysis
    assert markdown.splitlines()[-len(expected):] == [_bold(line) for line in expected]
    assert markdown.splitlines()[-len(expected) - 1] == ""


def _overview(report: str) -> list:
    lines = report.splitlines()
    start = lines.index("## Overview")
    return lines[start:lines.index("", start + 2)]


@pytest.mark.parametrize("target", ["src/views/cart.py", "."])
def test_the_markdown_report_has_the_risk_score_and_the_thresholds_after_the_verdict(example, monkeypatch, capsys,
                                                                                     target):
    """The design: two lines after the Verdict line, the risk score (a directory's: the highest) and the rules'
    source. Mutants: the two lines swapped; the Risk score line left out"""
    _, out = _run(monkeypatch, capsys, example, "report", target, "--format", "markdown")
    overview = _overview(out)
    assert overview[-3:] == ["- **Verdict**: ❌ 1 file does not pass: src/views/cart.py", "- **Risk score**: 55/100",
                             "- " + _bold(THRESHOLDS)]


@pytest.mark.parametrize("target", ["src/views/cart.py", "."])
def test_the_html_report_has_the_two_paragraphs_after_the_verdict(example, monkeypatch, capsys, target):
    """The design: the same two paragraphs after the Verdict paragraph. Mutant: the paragraphs left out"""
    _, out = _run(monkeypatch, capsys, example, "report", target, "--format", "html")
    assert ("    <p><strong>Verdict</strong>: ❌ 1 file does not pass: src/views/cart.py</p>\n"
            "    <p><strong>Risk score</strong>: 55/100</p>\n"
            f"    <p><strong>Thresholds</strong>: {THRESHOLDS[len('Thresholds: '):]}</p>\n") in out


def test_a_directory_report_names_the_highest_risk(example, monkeypatch, capsys):
    """A directory whose files pass: the highest of their scores (10, src/pricing.py), not the first or the last.
    Mutant: the risk of the first file"""
    _, out = _run(monkeypatch, capsys, example, "report", "src", "--format", "markdown")
    assert "- **Risk score**: 55/100" in _overview(out)
    (example / "src/views/cart.py").write_text("def show_cart():\n    return 1\n", encoding="utf-8")
    (example / "tests/test_cart.py").write_text("def test_cart():\n    assert True\n", encoding="utf-8")
    _, out = _run(monkeypatch, capsys, example, "report", ".", "--format", "markdown")
    assert "- **Risk score**: 10/100" in _overview(out)


@pytest.mark.parametrize("fmt", ["markdown", "html"])
@pytest.mark.parametrize("target", [".", "svc/gen/gen.go"])
def test_the_reports_give_the_thresholds_in_check_s_words(families, monkeypatch, capsys, fmt, target):
    """The reports' Thresholds lines are check's for the same target, the line of each family included. Mutant: the
    project's thresholds for a one-file report (the Go file fails)"""
    _, text = _run(monkeypatch, capsys, families, "check", target, "--no-baseline")
    _, report = _run(monkeypatch, capsys, families, "report", target, "--no-baseline", "--format", fmt)
    for line in _text_thresholds(text):
        label, rest = line.split(": ", 1)
        shown = f"- **{label}**: {rest}" if fmt == "markdown" else f"<p><strong>{label}</strong>: {rest}</p>"
        assert shown in report.replace("&#x27;", "'")


@pytest.mark.parametrize("mode", [("--staged",), ()], ids=["staged", "working_tree"])
def test_pre_commit_prints_what_the_design_shows(example, monkeypatch, capsys, mode):
    """The design with the seven files staged; the working tree run (the files staged empty, their content in the
    working tree) prints the same. Mutants: the pass line left out; the Skipped block of the unmeasured notes alone;
    the Thresholds line left out; the Thresholds line after the closing line"""
    if not mode:
        _write(example, {rel: "" for rel in FILES})
        _git(example, "add", "-A")
        _write(example, FILES)
    code, out = _run(monkeypatch, capsys, example, "pre-commit", *mode)
    assert code == 1
    assert out == PRE_COMMIT


def test_the_installed_hook_s_function_prints_the_same(example, monkeypatch, capsys):
    """run_pre_commit, which the installed hook calls, prints what the command prints"""
    from headrace.cli_commands import run_pre_commit
    monkeypatch.chdir(example)
    assert run_pre_commit(staged=True) == 1
    assert capsys.readouterr().out == PRE_COMMIT


def test_a_file_with_only_info_findings_or_none_gets_no_pass_line(example, monkeypatch, capsys):
    """Ruling Q5: src/repositories/store.py (no finding) and a file whose one finding is info get no line. Mutant: the
    line printed for every file that passes"""
    (example / "src/views/cart.py").write_text("def show_cart():\n    return 1\n", encoding="utf-8")
    _git(example, "add", "-A")
    code, out = _run(monkeypatch, capsys, example, "pre-commit", "--staged")
    assert code == 0
    passes = [line for line in out.splitlines() if line.startswith("   ✅ ")]
    assert passes == ["   ✅ src/legacy.py passes (0/100): 0 errors, 0 warnings, 0 info",
                      "   ✅ src/pricing.py passes (10/100): 0 errors, 1 warning, 0 info"]
    assert "cart.py" not in out and "store.py" not in out


def test_pre_commit_without_a_note_still_prints_the_thresholds_line(example, monkeypatch, capsys):
    """Without a note the Thresholds line follows an empty line, as in check's text. Mutant: no empty line"""
    rules = {**RULES, "layers": [{"name": "all", "pattern": "**", "forbidden_dependencies": []}]}
    (example / ".headrace/rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    _git(example, "reset", "-q")
    _git(example, "add", "src/repositories/store.py")
    code, out = _run(monkeypatch, capsys, example, "pre-commit", "--staged")
    assert code == 0
    assert out == f"\n{THRESHOLDS}\n\n✅ check passed\n"


def test_the_plain_mode_replaces_the_new_symbol(example, monkeypatch, capsys):
    """The plain mode goes on replacing the symbols in whatever pre-commit prints, the pass line's too"""
    _, out = _run(monkeypatch, capsys, example, "pre-commit", "--staged", "--plain")
    assert "✅" not in out
    assert any(line.startswith("   ") and "src/pricing.py passes (10/100)" in line for line in out.splitlines())


def test_a_staged_r_artifact_with_a_warning_that_passes_gets_the_line(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """The artifact rule's paths of an R project are staged files with a header line too (cli_r_findings). Mutant: the
    line left out there"""
    from test_r_entry_point_every_check import WARNING, _committed, _project
    root = _committed(_project(tmp_path))
    _write(root, {"scripts/cache.rds": "placeholder\n"})
    _git(root, "add", "scripts/cache.rds")
    code, out = _run(monkeypatch, capsys, root, "pre-commit", "--staged")
    lines = out.splitlines()
    assert code == 0
    at = lines.index(WARNING.format("scripts/cache.rds"))
    assert lines[at + 1].startswith("   ✅ scripts/cache.rds passes (") and lines[at + 1].endswith(
        "/100): 0 errors, 1 warning, 0 info")


def test_a_note_pre_commit_prints_on_a_line_of_its_own_is_not_repeated_in_the_block(example, monkeypatch, capsys):
    """The lead's ruling G2: the note of a baseline that cannot be used and the note of a file under a directory the
    scan skips keep the lines pre-commit gave them before step 5 and are left out of the Skipped block; every note
    appears once in the whole output, the other notes in the block. Mutant: the filter left out (both appear twice)"""
    (example / ".headrace/baseline.json").write_text("garbage\n", encoding="utf-8")
    _write(example, {"build/gen.py": "def gen():\n    return 1\n"})
    _git(example, "add", "-A")
    _, out = _run(monkeypatch, capsys, example, "pre-commit", "--staged")
    lines = out.splitlines()
    baseline = "baseline (.headrace/baseline.json cannot be used: not valid JSON; every finding is counted)"
    left_out = "⏭️ not checked, under a directory the scan skips (build): build/gen.py"
    assert sum(baseline in line for line in lines) == 1 and f"ℹ️ {baseline}" in lines
    assert sum("under a directory the scan skips (build)" in line for line in lines) == 1 and left_out in lines
    assert lines.count(SKIPPED) == 1
    assert [line for line in lines if line.startswith("Skipped: ")] == [SKIPPED]


@pytest.mark.parametrize("fmt", ["markdown", "html"])
def test_a_report_of_a_file_nothing_checked_has_no_risk_score(example, monkeypatch, capsys, fmt):
    """The lead's ruling G1: no Risk score line or paragraph when no check ran (a "⏭️" verdict), as check shows no
    score then; a 0/100 there would read as a pass. Mutant: the "⏭️" guard removed"""
    _write(example, {"docs/notes.txt": "notes\n"})
    _, out = _run(monkeypatch, capsys, example, "report", "docs/notes.txt", "--format", fmt)
    assert "⏭️" in out and "Verdict" in out
    assert "Risk score" not in out and "0/100" not in out


def test_the_conformance_helper_leaves_the_two_notes_of_their_own_lines_out_of_pre_commit_s_block():
    """tests/conformance/results.shown_notes says what pre-commit prints on its Skipped lines (ruling G2): an unusable
    baseline's note and the note of a file under a skipped directory are left out, the others merged"""
    from conformance.results import shown_notes
    from headrace.baseline import UNUSABLE_NOTE
    unusable = UNUSABLE_NOTE.format(shown=".headrace/baseline.json", reason="not valid JSON")
    notes = [unusable, "file under a directory the scan skips (build)", "unused imports (off)"]
    for entry in ("cli.pre-commit", "cli.pre-commit.worktree"):
        assert shown_notes(entry, notes, file="src/a.py") == ["unused imports (off)"]
    assert shown_notes("cli.check.text", notes) == notes
