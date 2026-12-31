"""A staged file under a directory the scan skips (build/, dist/, node_modules/, ...) stays unchecked, and the
pre-commit check says so (decisions of 2026-11-15, D1-q): `headrace pre-commit --staged` and the installed hook's check
(run_pre_commit) print for each such file the summary `check <file>` gives it, "⏭️ not checked, under a directory the
scan skips (<name>): <path>", and count it among the files not checked, also when other staged files were checked and
when one of them does not pass; the exit status is unchanged. Without such a file the output is the same as before.

Mutant: the lines of the left-out files not printed (the first three tests fail).
"""
import subprocess
import sys
from pathlib import Path

import pytest

from _size_limits import CLASS, FUNCTION, limit
from headrace import cli

RULES = "size:\n  max_file_lines: 20\nexemptions:\n  - pattern: 'gen/**'\n    reason: generated\n"
CLEAN = "def ok():\n    return 1\n"
MORE = "def more():\n    return 2\n"
LONG = "".join(f"x{i} = {i}\n" for i in range(30))
LEFT_OUT = "⏭️ not checked, under a directory the scan skips ({name}): {path}"


@pytest.fixture
def git_env(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)


def _repo(tmp_path, staged: dict) -> Path:
    """A committed Python project, then the files of staged written and staged"""
    root = tmp_path / "proj"
    for rel, text in {"pyproject.toml": "[project]\nname = 'p'\n", ".headrace/rules.yaml": RULES,
                      "src/app.py": CLEAN}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "initial")
    for rel, text in staged.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    _git(root, "add", *staged)
    return root


def _pre_commit(monkeypatch, capsys, root: Path):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "pre-commit", "--staged"])
    code = cli.main()
    return code, capsys.readouterr().out


def test_a_left_out_file_beside_a_checked_one_is_named_and_counted(tmp_path, git_env, monkeypatch, capsys):
    root = _repo(tmp_path, {"src/more.py": MORE, "build/gen.py": LONG, "node_modules/pkg/x.py": LONG})
    code, out = _pre_commit(monkeypatch, capsys, root)
    assert code == 0
    assert LEFT_OUT.format(name="build", path="build/gen.py") in out.splitlines()
    assert LEFT_OUT.format(name="node_modules", path="node_modules/pkg/x.py") in out.splitlines()
    assert out.rstrip().endswith("✅ check passed: 1 file checked, 2 files not checked")


def test_a_left_out_file_beside_a_file_that_does_not_pass_is_named_and_counted(tmp_path, git_env, monkeypatch,
                                                                                capsys):
    root = _repo(tmp_path, {"src/long.py": LONG, "dist/long.py": LONG})
    code, out = _pre_commit(monkeypatch, capsys, root)
    assert code == 1
    assert LEFT_OUT.format(name="dist", path="dist/long.py") in out.splitlines()
    assert out.rstrip().endswith("❌ check did not pass: 1 file does not pass (src/long.py), 1 file checked, 1 file "
                                 "not checked; fix them and try again")


def test_a_left_out_file_alone_is_named_and_the_hook_says_the_same(tmp_path, git_env, monkeypatch, capsys):
    from headrace.cli_commands import run_pre_commit
    root = _repo(tmp_path, {"build/gen.py": LONG})
    code, out = _pre_commit(monkeypatch, capsys, root)
    assert code == 0
    # with the Thresholds line (step 5 of the result design); the file's note is on its own line alone (ruling G2)
    assert out == (f"\n{LEFT_OUT.format(name='build', path='build/gen.py')}\n\n{THRESHOLDS}\n\n⏭️ no staged file was "
                   "checked (1 staged file)\n")
    assert run_pre_commit(staged=True) == 0 and capsys.readouterr().out == out


def test_the_summary_says_what_check_file_says(tmp_path, git_env, monkeypatch, capsys):
    root = _repo(tmp_path, {"build/gen.py": LONG})
    _, out = _pre_commit(monkeypatch, capsys, root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "build/gen.py"])
    cli.main()
    assert f"Verdict: {LEFT_OUT.format(name='build', path='build/gen.py')}" in capsys.readouterr().out
    assert LEFT_OUT.format(name="build", path="build/gen.py") in out


# Every note of the files and the Thresholds line before the closing line (step 5 of the result design, answer 10 A)
# Python's built-in function and class limits, asked of the product (design A)
THRESHOLDS = (f"Thresholds: file 20 lines, function {limit('python', FUNCTION)} lines, class {limit('python', CLASS)} "
              "methods, range 10 % (.headrace/rules.yaml)")
NOTES = f"\nSkipped: layer dependencies (no layers configured)\n{THRESHOLDS}\n"


@pytest.mark.parametrize("staged, code, expected", [
    ({"src/more.py": MORE}, 0, NOTES + "\n✅ check passed\n"),
    ({"src/long.py": LONG}, 1, "\n⚠️  src/long.py: 1 warning\n   - file exceeds 20 lines (30 lines) [rule: "
                               "size.max_file_lines (.headrace/rules.yaml)]\n"
                               "   ⛔ src/long.py does not pass (100/100, risk score reached threshold 60: naming 150 + "
                               "size 10 + test_presence 5 = 165, counted as 100): 0 errors, "
                               "1 warning, 31 info\n" + NOTES + "\n❌ check did not pass: 1 file does not pass "
                               "(src/long.py); fix them and try again\n"),
], ids=["passes", "does-not-pass"])
def test_without_a_left_out_file_the_output_is_as_before(tmp_path, git_env, monkeypatch, capsys, staged, code,
                                                         expected):
    """Characterisation pin: the output of main for the same staged files, byte for byte, with the lines step 5 of the
    result design adds (NOTES) and the rule of each finding (the designer's answer 2)"""
    root = _repo(tmp_path, staged)
    assert _pre_commit(monkeypatch, capsys, root) == (code, expected)


# Review of wave 1, lens A: O17 (every file no check ran for named as left out) and O18 (the not-checked count made of
# the left-out files alone); other files no check ran for (an exempt source, a file of no checked type) are counted
# and not named


@pytest.mark.parametrize("staged, code, closing", [
    ({"gen/g.py": LONG, "README.md": "# p\n", "build/b.py": LONG}, 0, "⏭️ no staged file was checked (3 staged files)"),
    ({"src/more.py": MORE, "gen/g.py": LONG, "README.md": "# p\n", "build/b.py": LONG}, 0,
     "✅ check passed: 1 file checked, 3 files not checked"),
    ({"src/long.py": LONG, "gen/g.py": LONG, "README.md": "# p\n", "build/b.py": LONG}, 1,
     "❌ check did not pass: 1 file does not pass (src/long.py), 1 file checked, 3 files not checked; fix them and "
     "try again"),
], ids=["alone", "beside-a-checked-file", "beside-a-failing-file"])
def test_only_the_left_out_files_are_named_and_every_unchecked_file_is_counted(tmp_path, git_env, monkeypatch, capsys,
                                                                               staged, code, closing):
    root = _repo(tmp_path, staged)
    got, out = _pre_commit(monkeypatch, capsys, root)
    assert got == code
    assert [line for line in out.splitlines() if line.startswith("⏭️ not checked") or line.startswith("⏭️ exempt")] == [
        LEFT_OUT.format(name="build", path="build/b.py")]
    assert out.rstrip().endswith(closing)
