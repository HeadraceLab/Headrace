"""The road on which git left the baseline out without a word (ledger N-101, measured on 2026-12-26): `headrace init`,
`headrace hooks install`, one commit, whose post-commit hook exports graph.json and writes `.headrace/.gitignore`, then
`headrace baseline .` and `git add .headrace`, as CONFIG.md's section 15 has the team commit the directory. The written
file ignored every .json file but the rules files, so `git add` took nothing and said nothing, and `headrace check .`
in a clone failed on every known finding that passed at home. Real programs in real repositories under the test's
temporary directory: the commands, the installed hooks and git."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from _ignored_baseline import BASELINE, git_env  # noqa: F401

SRC = Path(__file__).resolve().parent.parent / "src"
FILES = {"src/app/__init__.py": "", "src/app/core.py": "def total(values):\n    return sum(values)\n",
         "src/app/net.py": "import requests\n\n\ndef fetch(url):\n    return requests.get(url)\n"}


@pytest.fixture
def run(git_env):  # noqa: F811
    """run(directory, *arguments): (the exit status, the output) of a program started there"""
    env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONIOENCODING": "utf-8"}

    def started(directory, *arguments):
        done = subprocess.run(arguments, cwd=str(directory), env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=120)
        return done.returncode, done.stdout.decode("utf-8", "replace")
    return started


def _headrace(run, directory, *arguments):
    return run(directory, sys.executable, "-m", "headrace.cli", *arguments)


def _adopted(run, root):
    """A project with the hooks installed and one commit made through them, and one finding that fails its check"""
    for name, text in FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    assert run(root, "git", "init", "-q")[0] == 0
    assert _headrace(run, root, "init", ".")[0] == 0
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8") + "\nforbidden_packages: [requests]\n", encoding="utf-8")
    status, out = _headrace(run, root, "hooks", "install")
    assert status == 0, out
    assert run(root, "git", "add", ".headrace")[0] == 0
    status, out = run(root, "git", "commit", "-qm", "adopt headrace")
    assert status == 0, out
    assert (root / ".headrace" / ".gitignore").is_file(), out  # the post-commit hook's export wrote it
    status, out = _headrace(run, root, "check", ".")
    assert status == 1 and "requests" in out, out  # the finding the baseline is to hold


def test_the_baseline_taken_after_a_commit_with_the_hooks_reaches_a_clone(tmp_path, run):
    root, clone = tmp_path / "p", tmp_path / "clone"
    root.mkdir()
    _adopted(run, root)
    status, out = _headrace(run, root, "baseline", ".")
    assert status == 0 and (root / BASELINE).is_file(), out
    assert _headrace(run, root, "check", ".")[0] == 0
    assert run(root, "git", "add", ".headrace", "src") == (0, "")
    assert BASELINE in run(root, "git", "ls-files", "--cached")[1].splitlines()
    status, out = run(root, "git", "commit", "-qm", "the baseline")
    assert status == 0, out
    assert run(tmp_path, "git", "clone", "-q", str(root), str(clone))[0] == 0
    status, out = _headrace(run, clone, "check", ".")
    assert status == 0, out
    assert "known finding" in out and "from the baseline not counted" in out, out
