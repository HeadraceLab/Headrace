"""The installed Git hooks write through the replacement of unencodable characters the CLI uses (rework RF1,
review round 2 C-1; ruling D9.2): on a stream whose encoding cannot show the hooks' symbols (GBK, ASCII) a commit is
judged by the verdict, never stopped by a UnicodeEncodeError.

The hooks are installed with `headrace hooks install` into a scratch repository and run by `git commit`, with
PYTHONIOENCODING set for the hook's interpreter. Mutant: the reconfiguration taken out of the hooks' code (the state
of e62d1e7a) -> the passing commit is blocked with "the check raised an error (UnicodeEncodeError ...)", and the
post-commit hook ends in a traceback.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="runs the hooks through git and sh")


@pytest.fixture
def repo(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)
    root = tmp_path / "repo"
    (root / "src" / "repositories").mkdir(parents=True)
    (root / "src" / "views").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'shop'\n", encoding="utf-8")
    (root / "src" / "repositories" / "store.py").write_text("def load():\n    return 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "initial", "--no-verify"], check=True)
    installed = subprocess.run([sys.executable, "-m", "headrace.cli", "hooks", "install", "--path", str(root)],
                               capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(SRC)})
    assert installed.returncode == 0, installed.stderr
    return root


def _commit(repo, encoding, rel, text):
    path = repo / rel
    path.write_text(text, encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", rel], check=True)
    env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONIOENCODING": encoding}
    env.pop("HEADRACE_HOOK_LENIENT", None)
    return subprocess.run(["git", "-C", str(repo), "commit", "-qm", "c"], capture_output=True, env=env)


def _head(repo):
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout


@pytest.mark.parametrize("encoding", ["gbk", "ascii"])
def test_a_passing_commit_is_accepted_and_the_post_commit_hook_exports(repo, encoding):
    before = _head(repo)
    result = _commit(repo, encoding, "src/views/page.py", "def show():\n    return 1\n")
    # git hands a hook's standard output to its standard error
    out, err = result.stdout.decode(encoding), result.stderr.decode(encoding)
    assert result.returncode == 0, (out, err)
    assert _head(repo) != before
    assert "UnicodeEncodeError" not in out + err and "Traceback" not in err
    # The pre-commit verdict and the post-commit export, their symbols replaced
    assert "? check passed" in err
    assert "? exported graph.json: " in err
    assert (repo / ".headrace" / "graph.json").is_file()


@pytest.mark.parametrize("encoding", ["gbk", "ascii"])
def test_a_failing_commit_is_refused_by_the_verdict(repo, encoding):
    before = _head(repo)
    result = _commit(repo, encoding, "src/views/broken.py",
                     "from repositories.store import load\n\n\ndef show():\n    return load()\n")
    # git hands a hook's standard output to its standard error
    out, err = result.stdout.decode(encoding), result.stderr.decode(encoding)
    assert result.returncode != 0
    assert _head(repo) == before
    assert "UnicodeEncodeError" not in out + err and "raised an error" not in err and "Traceback" not in err
    assert "? check did not pass: 1 file does not pass (src/views/broken.py)" in err, err
