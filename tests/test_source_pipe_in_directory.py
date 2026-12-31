"""A source file that is not a regular file once links are resolved (a named pipe b.py, or a link to one) gives the
`file` error at 100 points and does not pass, in a check of its directory as in a check of the file itself (line
R-C, the lead's correction of ruling 1: README "Unreadable files and unusable paths"; the designer, 2026-11-29: "A
source file that cannot be read already fails at risk 100"). A check of the directory passed it in silence before.

Every check runs in a child process with a hard time limit; the pipe is made here and never opened by this process."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system"),
              pytest.mark.skipif(sys.platform == "win32", reason="named pipes and symbolic links of POSIX")]

SRC = Path(__file__).resolve().parents[1] / "src"
LIMIT = 10


def _project(tmp_path: Path, through_link: bool) -> Path:
    root = tmp_path / "proj"
    (root / ".git").mkdir(parents=True)
    (root / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    if through_link:
        (root / "pipes").mkdir()  # inside the project: a link out of it is a `path` error of its own
        os.mkfifo(root / "pipes" / "elsewhere.pipe")
        (root / "b.py").symlink_to(root / "pipes" / "elsewhere.pipe")
    else:
        os.mkfifo(root / "b.py")
    return root


def _child(root: Path, args) -> subprocess.CompletedProcess:
    try:
        return subprocess.run([sys.executable, *args], capture_output=True, text=True, timeout=LIMIT, cwd=root,
                              env=dict(os.environ, PYTHONPATH=str(SRC)), stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        pytest.fail(f"the check blocked on a named pipe (the child was stopped after {LIMIT} s)")


def _file_errors(data: dict) -> list:
    """(file, score points) of the pipe's result: b.py, or for a link the file it leads to (a link is checked as the
    file it leads to, one file one entry)"""
    rows = data.get("files") or []
    return sorted((row["file"], row.get("score_points")) for row in rows
                  if row.get("file") in ("b.py", "pipes/elsewhere.pipe"))


@pytest.mark.parametrize("through_link", [False, True], ids=["pipe", "link-to-pipe"])
def test_the_command_line_check_of_the_directory_gives_the_file_error(tmp_path, through_link):
    root = _project(tmp_path, through_link)
    done = _child(root, ["-m", "headrace", "check", str(root), "--format", "json"])
    data = json.loads(done.stdout)
    assert done.returncode == 1, done.stdout
    assert _file_errors(data) == [("pipes/elsewhere.pipe" if through_link else "b.py", {"file": 100})]
    assert data["go_ahead"] is False


@pytest.mark.parametrize("through_link", [False, True], ids=["pipe", "link-to-pipe"])
def test_the_mcp_check_of_the_project_gives_the_file_error(tmp_path, through_link):
    root = _project(tmp_path, through_link)
    script = ("import json; from headrace.tools import get_all_tools; from headrace import Headrace; "
              "tools = {tool.get_name(): tool for tool in get_all_tools()}; "
              f"print(json.dumps(tools['check_project'].execute(Headrace({str(root)!r}), {{}}), default=str))")
    done = _child(root, ["-c", script])
    assert done.returncode == 0, done.stderr
    data = json.loads(done.stdout)
    assert _file_errors(data) == [("pipes/elsewhere.pipe" if through_link else "b.py", {"file": 100})]
    assert data["go_ahead"] is False


def test_the_check_of_the_file_still_gives_the_file_error(tmp_path):
    root = _project(tmp_path, False)
    done = _child(root, ["-m", "headrace", "check", str(root / "b.py"), "--format", "json"])
    data = json.loads(done.stdout)
    assert (done.returncode, data["score_points"], data["go_ahead"]) == (1, {"file": 100}, False)


def test_the_mcp_check_of_a_single_pipe_path_gives_check_files_answer(tmp_path):
    """check_project with path b.py (a named pipe, which the project's listing names) answers as check_file does:
    "not a file", the `file` error at 100, and it does not pass (the review of line R-C, L1; ruling M1)"""
    root = _project(tmp_path, False)
    script = ("import json; from headrace.tools import get_all_tools; from headrace import Headrace; "
              "tools = {tool.get_name(): tool for tool in get_all_tools()}; "
              f"guard = Headrace({str(root)!r}); "
              "print(json.dumps([tools['check_project'].execute(guard, {'path': 'b.py'}), "
              "tools['check_file'].execute(guard, {'file_path': 'b.py'})], default=str))")
    done = _child(root, ["-c", script])
    assert done.returncode == 0, done.stderr
    project, file = json.loads(done.stdout)
    assert (project["go_ahead"], project["risk_score"]) == (False, 100)
    messages = [violation["message"] for violation in project.get("violations", [])]
    assert messages == [violation["message"] for violation in file["violations"]] == ["not a file: b.py"]
