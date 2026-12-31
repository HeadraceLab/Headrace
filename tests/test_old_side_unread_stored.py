"""A run that takes an unread old file from the stored scan of an earlier process judges as one that reads the file itself
(ledger row N-439): the numbers of its words (file_info.FileInfo.unread_names) are kept in the scan caches beside the
entry. A cache that lost them would make every import of the file possible, and a cycle that is certainly new would read
as one that cannot be determined."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import headrace
from cycle_commits import git_env  # noqa: F401  (a fixture)
from headrace.scanner import ProjectScanner
from old_side_unread import BASE, CLOSES, STAGED, TOOLS, fn, judged, offer, project

pytestmark = pytest.mark.usefixtures("git_env")
# Of legacy.py, which the change leaves alone: its broken text names neither file of the cycle, or one of them
TEXTS = {"names neither": fn("old", broken=True), "names a": fn("old", "a", broken=True),
         "names both": fn("old", "a", "b", broken=True)}
HEAD = {"a.py": fn("one", "legacy", "b"), "b.py": fn("two", "legacy")}
NEW = fn("two", "legacy", "a")


def _both(tmp_path, monkeypatch, text, change, ask):
    """What ask(root) answers in two copies of a project: one with no stored scan, one whose scan another process stored"""
    env = dict(os.environ, PYTHONPATH=str(Path(headrace.__file__).resolve().parents[1]))
    read, parse = [], ProjectScanner.parse_path
    monkeypatch.setattr(ProjectScanner, "parse_path", lambda self, rel, *more: read.append(rel) or parse(self, rel, *more))
    answers = []
    for stored in (False, True):
        place = tmp_path / ("stored" if stored else "fresh")
        place.mkdir()
        root = project(place, {**HEAD, "legacy.py": text}, change=change)
        for rel in ("a.py", "b.py", "legacy.py"):
            os.utime(root / rel, (1_600_000_000, 1_600_000_000))
        if stored:
            subprocess.run([sys.executable, "-m", "headrace", "check", "."], cwd=root, env=env, capture_output=True, timeout=120)
        else:
            shutil.rmtree(root / ".headrace" / "cache", ignore_errors=True)
        read.clear()
        answers.append(ask(root))
        assert ("legacy.py" in read) is not stored, (stored, read)  # whose scan of the file was used
    return answers


@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize("road", (STAGED, BASE))
def test_at_a_commit_a_stored_scan_judges_as_a_fresh_one(tmp_path, monkeypatch, capsys, road, text):
    fresh, stored = _both(tmp_path, monkeypatch, TEXTS[text], {"b.py": NEW},
                          lambda root: judged(monkeypatch, capsys, root, road))
    assert stored == fresh
    if text == "names neither":
        assert CLOSES.search(fresh[1]) and fresh[0] == 1, fresh


@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize("tool", TOOLS)
def test_before_a_write_a_stored_scan_judges_as_a_fresh_one(tmp_path, monkeypatch, tool, text):
    fresh, stored = _both(tmp_path, monkeypatch, TEXTS[text], None, lambda root: offer(root, tool, "b.py", NEW))
    assert stored == fresh
    if text == "names neither":
        assert CLOSES.search(str(fresh)), fresh
