"""The analysis line in the outputs for a person beside check's text (step 5b of the accepted design of the result,
its second part; the designer's answer 7 A of 2026-11-27).

`check`'s text prints "Analysis: own reader" (a file) or the files per mode (a directory) after its Thresholds lines
when a file of a language whose row names a grammar was read by the own reader alone. `check`'s Markdown, both reports
(Markdown and HTML) and `pre-commit` (staged, the working tree and the installed hook) print the same line, after their
Thresholds line, in their own form, with the words and counts of `check`'s text for the same target: one function,
`core_analysis_mode.analysis_line`, called everywhere. A project of Python or R files never sees it.

The JS files lie over a size limit of 10 bytes (HEADRACE_TREE_SITTER_MAX_KB=0.01), so tree-sitter does not read them in
either environment and they answer the mode `own`: every test but the tree-sitter one runs in both environments.
"""
import sys
from pathlib import Path

import pytest

from headrace import cli, tree_sitter_parser
from headrace.hooks import GitHooks

from _hooks_sh_wrapper import _commit, _head, git_env, needs_sh  # noqa: F401  (git_env is a fixture)
from test_pre_commit_unmeasured_notes import _repo

TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
JS = "export function load(a) {\n  return a + 1;\n}\n"
PY = "def f():\n    return 1\n"
MIXED = {"pyproject.toml": "", "src/a.py": PY, "web/a.js": JS, "web/b.js": JS}
FILE_LINE = "Analysis: own reader"
COUNTS = "Analysis: own reader 2 files, ast 1 file"


@pytest.fixture
def over_limit(monkeypatch):
    """Every JS file of the test over tree-sitter's size limit: read by the own reader alone"""
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "0.01")


def write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def run(root: Path, monkeypatch, capsys, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def lines(root, monkeypatch, capsys, *argv) -> list:
    return run(root, monkeypatch, capsys, *argv)[1].splitlines()


def text_line(root, monkeypatch, capsys, target):
    """check's text line for the target (None without one)"""
    found = [line for line in lines(root, monkeypatch, capsys, "check", target) if line.startswith("Analysis:")]
    assert len(found) <= 1
    return found[0] if found else None


def after_last(found: list, starts: str) -> str:
    """The line after the last line that starts with starts"""
    at = max(i for i, line in enumerate(found) if line.startswith(starts))
    return found[at + 1]


def markdown(line: str) -> str:
    label, words = line.split(": ", 1)
    return f"**{label}**: {words}"


# ---------- check's Markdown ----------

@pytest.mark.parametrize("target,expected", [("web/a.js", FILE_LINE), (".", COUNTS)])
def test_check_markdown_prints_the_text_s_line_after_the_thresholds(tmp_path, monkeypatch, capsys, over_limit,
                                                                   target, expected):
    write(tmp_path, MIXED)
    assert text_line(tmp_path, monkeypatch, capsys, target) == expected
    found = lines(tmp_path, monkeypatch, capsys, "check", target, "--format", "markdown")
    assert after_last(found, "**Thresholds") == markdown(expected)
    assert sum("Analysis" in line for line in found) == 1


# ---------- both reports ----------

@pytest.mark.parametrize("target,expected", [("web/a.js", FILE_LINE), (".", COUNTS)])
def test_the_markdown_report_s_overview_prints_the_line_after_the_thresholds(tmp_path, monkeypatch, capsys,
                                                                            over_limit, target, expected):
    write(tmp_path, MIXED)
    assert text_line(tmp_path, monkeypatch, capsys, target) == expected
    found = lines(tmp_path, monkeypatch, capsys, "report", target, "--format", "markdown")
    assert after_last(found, "- **Thresholds") == "- " + markdown(expected)
    assert sum("Analysis" in line for line in found) == 1


@pytest.mark.parametrize("target,expected", [("web/a.js", FILE_LINE), (".", COUNTS)])
def test_the_html_report_s_overview_prints_the_line_after_the_thresholds(tmp_path, monkeypatch, capsys, over_limit,
                                                                        target, expected):
    write(tmp_path, MIXED)
    assert text_line(tmp_path, monkeypatch, capsys, target) == expected
    found = [line.strip() for line in lines(tmp_path, monkeypatch, capsys, "report", target, "--format", "html")]
    label, words = expected.split(": ", 1)
    assert after_last(found, "<p><strong>Thresholds") == f"<p><strong>{label}</strong>: {words}</p>"
    assert sum("Analysis" in line for line in found) == 1


# ---------- pre-commit ----------

STAGED = {"src/a.py": PY, "src/a.js": JS, "src/b.js": JS}


@pytest.mark.parametrize("mode", [("--staged",), ()], ids=["staged", "working_tree"])
def test_pre_commit_prints_the_counts_after_the_thresholds(tmp_path, git_env, monkeypatch, capsys, over_limit,  # noqa: F811  (the fixture)
                                                           mode):
    root = _repo(tmp_path, "package.json", STAGED)
    assert text_line(root, monkeypatch, capsys, ".") == COUNTS
    found = lines(root, monkeypatch, capsys, "pre-commit", *mode)
    assert after_last(found, "Thresholds") == COUNTS
    assert sum(line.startswith("Analysis:") for line in found) == 1


def test_pre_commit_counts_even_one_staged_file(tmp_path, git_env, monkeypatch, capsys, over_limit):  # noqa: F811  (the fixture)
    root = _repo(tmp_path, "package.json", {"src/a.js": JS})
    assert after_last(lines(root, monkeypatch, capsys, "pre-commit", "--staged"), "Thresholds") == \
        "Analysis: own reader 1 file"


@needs_sh
def test_the_installed_hook_prints_the_counts(tmp_path, git_env, monkeypatch, over_limit):  # noqa: F811  (the fixture)
    root = _repo(tmp_path, "package.json", STAGED)
    assert GitHooks(str(root)).install(["pre-commit"])["success"] is True
    before = _head(root)
    result = _commit(root)
    assert result.returncode == 0 and _head(root) != before, result.stdout + result.stderr
    # git sends a hook's standard output to its standard error
    assert after_last(result.stderr.splitlines(), "Thresholds") == COUNTS


# ---------- the filter of answer 7 A, in every output ----------

def every_output(root, monkeypatch, capsys, target) -> str:
    return "\n".join(run(root, monkeypatch, capsys, *argv)[1] for argv in (
        ("check", target), ("check", target, "--format", "markdown"), ("report", target, "--format", "markdown"),
        ("report", target, "--format", "html")))


@pytest.mark.parametrize("target", ["src/a.py", "."])
def test_a_python_project_never_sees_the_line(tmp_path, monkeypatch, capsys, over_limit, target):
    write(tmp_path, {"pyproject.toml": "", "src/a.py": PY, "src/b.py": PY})
    assert "Analysis" not in every_output(tmp_path, monkeypatch, capsys, target)


def test_a_python_project_s_pre_commit_never_sees_the_line(tmp_path, git_env, monkeypatch, capsys, over_limit):  # noqa: F811  (the fixture)
    root = _repo(tmp_path, "pyproject.toml", {"src/a.py": PY, "src/b.py": PY})
    for mode in (("--staged",), ()):
        assert "Analysis" not in run(root, monkeypatch, capsys, "pre-commit", *mode)[1]


def test_an_r_project_never_sees_the_line(tmp_path, monkeypatch, capsys, over_limit):
    write(tmp_path, {"DESCRIPTION": "Package: p\n", "R/a.R": "f <- function(x) {\n  x + 1\n}\n"})
    for target in ("R/a.R", "."):
        assert "Analysis" not in every_output(tmp_path, monkeypatch, capsys, target)


@pytest.mark.skipif(not TREE_SITTER, reason="the tree-sitter extra is not installed")
def test_files_tree_sitter_read_get_no_line_anywhere(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    write(tmp_path, MIXED)
    for target in ("web/a.js", "."):
        assert "Analysis" not in every_output(tmp_path, monkeypatch, capsys, target)
    root = _repo(tmp_path, "package.json", STAGED)
    assert "Analysis" not in run(root, monkeypatch, capsys, "pre-commit", "--staged")[1]
