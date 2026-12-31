"""`headrace pre-commit` names the checks that could not measure a file it checked (queue row AZL-16, rulings Q1 to Q5).

Without the tree-sitter extra, `headrace check app.js` and `headrace check <dir>` list the function length check among the
skipped checks, and `headrace pre-commit` printed only "check passed": the gate of every commit measured less without a
word. Both modes of `pre-commit`, and with them the installed Git hook, which runs the same function, print the notes
of the kind "could not measure" (skip_notes.Unmeasured, the distinction cli_baseline.fully_checked makes): merged and
worded by the function `check <dir>` uses (core_directory_summary.directory_skips, with its parameter unmeasured) and
printed by the function its text output uses (cli_check_output.print_skipped), after the lines of the files and before
the last line. Since step 5 of the design of the result (the designer's answer 10 A of 2026-11-27) it prints every
note of the files, merged as `check <dir>` merges them, the notes of the configuration (a check that is off, a file
that matches no layer) included, then the Thresholds line of `check <dir>`; no note changes the exit code.

Every test runs in every environment and states what that environment prints. The JS files lie over a size limit of
10 bytes (HEADRACE_TREE_SITTER_MAX_KB=0.01): without the tree-sitter extra the notes name the extra (the case of the
defect), with it they name the limit. The PHP files hold three functions tree-sitter cannot read: with the extra and
its PHP grammar the notes are the counted ones of a directory, without it they name the extra.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from headrace import cli, tree_sitter_parser
from headrace.core_directory_summary import directory_skips
from headrace.hooks import GitHooks
from headrace.skip_notes import NO_LAYER_NOTE, Unmeasured, function_length_skip

from _hooks_sh_wrapper import _commit, _head, git_env, needs_sh  # noqa: F401  (git_env is a fixture)
from test_check_unmeasured_functions import BODIES, LENGTH, ONE, TWO

LAYERS = "layers:\n  - name: app\n    pattern: 'src/**'\n"
ADD = "function add(a, b) {\n  return a + b;\n}\nmodule.exports = { add };\n"
SUB = "function sub(a, b) {\n  return a - b;\n}\nmodule.exports = { sub };\n"
INSTALL = ("install the tree-sitter extra: '/path/to/headrace[tree-sitter]' with pip install, pipx install --force or uv "
           "tool install")
TOO_LARGE = "file larger than HEADRACE_TREE_SITTER_MAX_KB"
PASSED = "✅ check passed"


def _reads(name: str) -> bool:
    """Whether tree-sitter reads a file of this name here: the extra and the grammar of the language are installed"""
    parser = tree_sitter_parser.get_tree_sitter_parser()
    return parser.is_available() and parser.supports_file(name)


def _lines(label: str, reason: str) -> list:
    """The lines of the two checks that rest on measured functions, for a language label and a reason"""
    return [f"Skipped: {check} for {label} ({reason})" for check in ("function length", "duplicate bodies")]


@pytest.fixture
def notes(monkeypatch) -> list:
    """The two lines of a JS file whose functions this environment does not measure, every JS file of the test being
    over the size limit: without the tree-sitter extra they name the extra, with it the limit"""
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "0.01")
    return _lines("JavaScript/TypeScript", TOO_LARGE if _reads("a.js") else INSTALL)


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)


def _repo(tmp_path, marker: str, files: dict, rules: str = LAYERS) -> Path:
    """A repository of one commit (the project marker and the rules file) in which files are staged and then get one
    more empty line in the working tree: the staged check and the check of the working tree both read every one"""
    root = tmp_path / "proj"
    for rel, text in {marker: "{}\n", ".headrace/rules.yaml": rules}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "initial")
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    _git(root, "add", *files)
    for rel, text in files.items():
        (root / rel).write_text(text + "\n", encoding="utf-8")
    return root


def _run(monkeypatch, capsys, root: Path, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def _skipped(out: str) -> list:
    return [line for line in out.splitlines() if line.startswith("Skipped: ")]


def _thresholds(out: str) -> list:
    return [line for line in out.splitlines() if line.startswith("Thresholds")]


def _analysis(out: str) -> list:
    return [line for line in out.splitlines() if line.startswith("Analysis: ")]


def _tail(checked: str) -> str:
    """What pre-commit prints before its closing line for the files check <dir> printed checked for: every Skipped
    line, then the Thresholds lines (step 5 of the result design) and the Analysis line (step 5b, answer 7 A)"""
    return "\n" + "\n".join(_skipped(checked) + _thresholds(checked) + _analysis(checked)) + "\n"


def _unmeasured(out: str) -> list:
    """The Skipped lines of check <dir> that pre-commit prints: without the notes of the checks not made for a
    language (ruling Q10 (a)) and of methods per class off by default (class-methods-check), which say nothing could
    not be measured"""
    return [line for line in _skipped(out) if ": not made for " not in line and ": off by default for " not in line]


@pytest.mark.parametrize("mode", [("--staged",), ()], ids=["staged", "working_tree"])
def test_pre_commit_names_the_checks_that_could_not_measure_a_file(tmp_path, git_env, monkeypatch, capsys, notes,  # noqa: F811  (the fixture)
                                                                    mode):
    """Both modes print the notes in the form of check's directory output, between the lines of the files and the
    last line. Mutants: the notes not printed (both fail); printed for --staged alone (working_tree fails)"""
    root = _repo(tmp_path, "package.json", {"src/app.js": ADD})
    _, checked = _run(monkeypatch, capsys, root, "check", ".")
    code, out = _run(monkeypatch, capsys, root, "pre-commit", *mode)
    assert code == 0
    assert set(notes) <= set(_skipped(out))
    assert out == _tail(checked) + "\n" + PASSED + "\n"


def test_a_state_of_the_configuration_is_printed_too(tmp_path, git_env, monkeypatch, capsys, notes):  # noqa: F811  (the fixture)
    """check lists the layer note of a file that matches no layer, and pre-commit prints it too, with or without an
    unmeasured note (the answer 10 A). Mutant: the unmeasured notes alone printed"""
    root = _repo(tmp_path, "package.json", {"lib/app.js": ADD, "lib/tool.py": "def ok():\n    return 1\n"})
    _, checked = _run(monkeypatch, capsys, root, "check", ".")
    assert any(line.startswith("Skipped: layer dependencies") for line in _skipped(checked))
    _, out = _run(monkeypatch, capsys, root, "pre-commit", "--staged")
    assert set(notes) <= set(_skipped(out))
    assert out == _tail(checked) + "\n" + PASSED + "\n"
    _git(root, "reset", "-q", "lib/app.js")
    _, out = _run(monkeypatch, capsys, root, "pre-commit", "--staged")
    assert any(line.startswith("Skipped: layer dependencies: 1 file matches no layer (lib/tool.py)")
               for line in _skipped(out))
    assert not set(notes) & set(_skipped(out))


def test_the_notes_stand_between_the_lines_of_the_files_and_the_verdict(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811  (the fixture)
                                                                         notes):
    """With a file that does not pass and one under a directory the scan skips: the lines of the files first, then
    the notes, then the verdict, and the exit code is that of the files (0 with a note in the first test, 1 here).
    The last note is of the commit alone: the scan cannot read src/bad.py, so the cycle check did not run for it.
    Mutant: the notes printed after the verdict"""
    root = _repo(tmp_path, "package.json", {"src/app.js": ADD, "src/bad.py": "def f(:\n", "build/gen.js": ADD})
    code, out = _run(monkeypatch, capsys, root, "pre-commit", "--staged")
    lines = out.splitlines()
    _, checked = _run(monkeypatch, capsys, root, "check", "src")
    assert set(notes) <= set(_skipped(checked))
    tail = ["⏭️ not checked, under a directory the scan skips (build): build/gen.js", "",
            *_skipped(checked), next(line for line in lines if line.startswith(
                "Skipped: the dependency cycle check of this commit did not run for src/bad.py: ")),
            *_thresholds(checked), *_analysis(checked), "",
            "❌ check did not pass: 1 file does not pass (src/bad.py), 2 files checked, 1 file not checked; fix them "
            "and try again"]
    assert code == 1
    assert lines[-len(tail):] == tail
    assert any(line.startswith("   ⛔ src/bad.py does not pass") for line in lines[:-len(tail)])


def test_pre_commit_prints_the_notes_check_prints_for_the_same_files(tmp_path, git_env, monkeypatch, capsys, notes):  # noqa: F811  (the fixture)
    """The two cannot drift: for the same files, the Skipped lines of both modes of pre-commit are those of
    check <dir>, each once, in the same order. Mutant: pre-commit lists each file's notes itself (the notes of the two
    files twice)"""
    root = _repo(tmp_path, "package.json", {"src/app.js": ADD, "src/more.js": SUB})
    _, checked = _run(monkeypatch, capsys, root, "check", ".")
    assert _unmeasured(checked) == notes
    for mode in (("--staged",), ()):
        _, out = _run(monkeypatch, capsys, root, "pre-commit", *mode)
        assert _skipped(out) == _skipped(checked)


def test_functions_tree_sitter_cannot_read_are_counted_as_check_counts_them(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """Two PHP files with three functions tree-sitter cannot read. With the extra, their notes are merged per check
    and language into the counted notes of check <dir> ("... could not read 3 functions in 2 files"), not listed per
    file; without it, the notes that name the extra, each once. Mutant: the notes taken from the files without the
    directory's merge"""
    counted = [f"Skipped: {LENGTH}", f"Skipped: {BODIES}"]
    expected = counted if _reads("a.php") else _lines("PHP", INSTALL)
    root = _repo(tmp_path, "composer.json", {"src/Two.php": TWO, "src/One.php": ONE})
    _, checked = _run(monkeypatch, capsys, root, "check", ".")
    for mode in (("--staged",), ()):
        code, out = _run(monkeypatch, capsys, root, "pre-commit", *mode)
        assert code == 0
        assert _unmeasured(out) == expected == _unmeasured(checked)
        assert _skipped(out) == _skipped(checked)
        assert out.rstrip().endswith(PASSED)


def test_directory_skips_gives_the_unmeasured_notes_alone_after_the_same_merge():
    """The one parameter of the function check <dir> words its notes with (ruling Q2): the notes of the kind "could
    not measure", merged as before; without it the function answers as it did. Mutant: the parameter ignored"""
    limit = function_length_skip("Go", tree_sitter_parser.TOO_LARGE)
    results = [SimpleNamespace(file="a.php", skipped_checks=[
                   NO_LAYER_NOTE, function_length_skip("PHP", tree_sitter_parser.UNREADABLE, 2)]),
               SimpleNamespace(file="b.php", skipped_checks=[
                   "unused imports (off)", function_length_skip("PHP", tree_sitter_parser.UNREADABLE, 1), limit])]
    counted = "function length for PHP (tree-sitter could not read 3 functions in 2 files)"
    assert directory_skips(results, unmeasured=True) == [counted, limit]
    assert directory_skips(results) == ["layer dependencies: 1 file matches no layer (a.php)", counted,
                                        "unused imports (off)", limit]
    assert all(isinstance(note, Unmeasured) for note in directory_skips(results, unmeasured=True))


@needs_sh
def test_the_installed_hook_prints_the_notes(tmp_path, git_env, monkeypatch, capsys, notes):  # noqa: F811  (the fixture)
    """The hook itself, run by git commit: it prints what the command prints, and the commit is made. Mutant: the
    notes not printed"""
    root = _repo(tmp_path, "package.json", {"src/app.js": ADD})
    assert GitHooks(str(root)).install(["pre-commit"])["success"] is True
    _, command = _run(monkeypatch, capsys, root, "pre-commit", "--staged")
    before = _head(root)
    result = _commit(root)
    assert result.returncode == 0 and _head(root) != before, result.stdout + result.stderr
    # git sends a hook's standard output to its standard error
    assert _skipped(result.stderr) == _skipped(command)
    assert set(notes) <= set(_skipped(command))
    assert result.stderr.rstrip().endswith(PASSED)
