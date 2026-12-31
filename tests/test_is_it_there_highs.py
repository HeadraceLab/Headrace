"""IT-2 of the queue, the five highs of the review of is-it-there-readers (2026-12-03): a directory whose contents
cannot be told (mode 0, a symbolic link that leads nowhere, a link loop) is never read as "not there", as a pass or as
"no marker". Each test puts the directory in each of the three ways and holds the answer: the state's sentence of
headrace.unsearchable naming the directory, one exit code, nothing passed and nothing removed. The grid's row one-answer
holds the same cells for every entry point (tests/conformance/state_reach.py)."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from conformance.entry_calls import _request, cli, recorded

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")

WAYS = ("mode 0", "a link that leads nowhere", "a link loop")
RULES = "forbidden_patterns:\n  dangerous_calls: true\n  severity: error\n"
BAD = "def bad_value(text):\n    return eval(text)\n"
GIT = ("git", "-c", "user.name=t", "-c", "user.email=t@example.com")
STATE = r"(?:the directory )?{name} (?:cannot be searched|cannot be listed|is a symbolic link that leads nowhere) \("


@pytest.fixture(autouse=True)
def _no_root():
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("a root user searches every directory")


def _project(root: Path, git: bool = True) -> Path:
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace/rules.yaml").write_text(RULES, encoding="utf-8")
    (root / "pkg").mkdir()
    (root / "pkg/bad.py").write_text(BAD, encoding="utf-8")
    if git:
        for argv in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "start"]):
            subprocess.run([*GIT, "-C", str(root), *argv], check=True, capture_output=True)
    return root


def _put(held: Path, way: str):
    """held in the way; returns what gives it back"""
    if way == WAYS[0]:
        held.chmod(0)
        return lambda: held.chmod(0o755)
    moved = held.with_name(held.name + "-moved")
    held.rename(moved)
    os.symlink(held.name if way == WAYS[2] else "nowhere", held)

    def back():
        held.unlink()
        moved.rename(held)
    return back


def _cli(where: Path, *argv: str):
    """(exit code, standard output, standard error) of headrace argv run in where"""
    (code, out), side = recorded(cli, where, *argv)
    return code, out, side["stderr"]


def _plain(text: str) -> str:
    """text with the state (any of the three ways) and the system's words in parentheses made one"""
    text = re.sub(r"(?:the directory )?[^\s(]\S* (?:cannot be searched|cannot be listed|is a symbolic link that leads nowhere)",
                  "<the state>", text)
    return re.sub(r"\((?:[^()]|\([^()]*\))*\)", "(...)", text)


@pytest.mark.parametrize("way", WAYS)
def test_h1_a_headrace_that_cannot_be_told_still_marks_the_root(tmp_path, way):
    """H1: .headrace the only marker: `check` from a subdirectory finds the root and gives the rules_file finding naming
    the directory, never 'no project marker found' and a pass on the defaults"""
    root = _project(tmp_path / "p", git=False)
    back = _put(root / ".headrace", way)
    try:
        for argv in (("check", "bad.py"), ("check", ".")):
            code, out, err = _cli(root / "pkg", *argv)
            assert "no project marker" not in err, (argv, err)
            assert code == 1 and re.search(STATE.format(name=r"\.headrace"), out + err), (argv, code, out, err)
    finally:
        back()


def test_h2_check_project_of_a_directory_that_cannot_be_told_answers_one_state(tmp_path):
    """H2: the MCP's check_project of pkg in the three ways (a session's guard built before): never go_ahead true or
    'no file under pkg was checked'; one answer that names the directory's state"""
    from headrace import Headrace
    answers = []
    for way in WAYS:
        root = _project(tmp_path / way.replace(" ", "_"))
        guard = Headrace(str(root))
        back = _put(root / "pkg", way)
        try:
            response = _request(root, "tools/call", {"name": "check_project", "arguments": {"path": "pkg"}}, guard)
            found = json.loads(response["result"]["content"][0]["text"])
        finally:
            back()
        assert found.get("go_ahead") is not True and "was checked" not in json.dumps(found), (way, found)
        assert re.search(STATE.format(name="pkg"), json.dumps(found)), (way, found)
        answers.append(_plain(json.dumps(found)))
    assert answers[1:] == answers[:1] * 2


@pytest.mark.parametrize("way", WAYS)
def test_h3_hooks_uninstall_does_not_say_none_where_it_cannot_tell(tmp_path, way):
    """H3: with hooks installed and the hooks directory in the way, `hooks uninstall` stops with the state's sentence
    and exit 2 (never '✅ no hooks to uninstall', exit 0), and removes nothing"""
    root = _project(tmp_path / "p")
    assert _cli(root, "hooks", "install")[0] == 0
    back = _put(root / ".git/hooks", way)
    try:
        code, out, err = _cli(root, "hooks", "uninstall")
    finally:
        back()
    assert code == 2 and "no hooks" not in out and re.search(STATE.format(name=r"\.git/hooks"), err), (code, out, err)
    assert (root / ".git/hooks/pre-commit").is_file()


@pytest.mark.parametrize("way", WAYS)
def test_h4_baseline_update_does_not_say_no_baseline_where_it_cannot_tell(tmp_path, way):
    """H4: a named baseline's directory in the way: `baseline --update` stops with the state's sentence and exit 2,
    as at mode 0, never 'no baseline to update'"""
    root = _project(tmp_path / "p")
    (root / ".headrace/rules.yaml").write_text(RULES + "baseline:\n  file: kept/baseline.json\n", encoding="utf-8")
    (root / "kept").mkdir()
    assert _cli(root, "baseline")[0] == 0
    back = _put(root / "kept", way)
    try:
        code, out, err = _cli(root, "baseline", "--update")
    finally:
        back()
    assert code == 2 and "no baseline" not in err, (code, err)
    assert re.search("kept/baseline.json cannot be read: " + STATE.format(name="kept"), err), err


@pytest.mark.parametrize("way", WAYS)
def test_h5_graph_validate_does_not_say_does_not_exist_where_it_cannot_tell(tmp_path, way):
    """H5: graph validate of a file under a directory in the way: the sentence of every reader of graph.json,
    '❌ graph.json cannot be read: <path> (<the state>)', exit 1, never 'does not exist'"""
    (tmp_path / "data").mkdir()
    (tmp_path / "data/g.json").write_text('{"directed": true, "nodes": [], "links": []}', encoding="utf-8")
    back = _put(tmp_path / "data", way)
    try:
        code, out, err = _cli(tmp_path, "graph", "validate", "data/g.json")
    finally:
        back()
    assert code == 1 and "does not exist" not in out, (code, out)
    assert re.search(r"❌ graph\.json cannot be read: data/g\.json \(" + STATE.format(name="data"), out), out
