"""The cache directory written by the first MCP tool calls stays out of git status: .headrace/cache gets its .gitignore
(containing *) before scan_cache.json is written, so a fresh repository shows no untracked files after check_file and
scan_project."""
import os
import shutil
import subprocess

import pytest

from headrace import Headrace
from headrace import incremental
from headrace.tools.check_tools import CheckFileTool
from headrace.tools.scan_tools import ScanProjectTool

HAS_GIT = shutil.which("git") is not None
GIT_ENV = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "lib").mkdir(parents=True)
    (root / "server.js").write_text("function register(app) {}\nmodule.exports = { register };\n", encoding="utf-8")
    (root / "lib" / "util.js").write_text("export function helper() { return 1; }\n", encoding="utf-8")
    return root


def test_marker_exists_before_the_cache_file_is_written(project, monkeypatch):
    written = []
    original = incremental.write_text_in_dir

    def spy(directory, name, text):
        written.append((name, (directory / ".gitignore").read_text(encoding="utf-8")))
        return original(directory, name, text)

    monkeypatch.setattr(incremental, "write_text_in_dir", spy)
    guard = Headrace(str(project), language="javascript")
    CheckFileTool().execute(guard, {"file_path": "server.js"})
    ScanProjectTool().execute(guard, {})
    guard.post_call_sensing_and_sync()
    assert written and all(marker == "*\n" for name, marker in written if name == "scan_cache.json"), written


@pytest.mark.skipif(not HAS_GIT, reason="requires git")
def test_first_tool_calls_leave_git_status_clean(project):
    subprocess.run(["git", "init", "-q", str(project)], check=True, env=GIT_ENV)
    subprocess.run(["git", "-C", str(project), "add", "-A"], check=True, env=GIT_ENV)
    guard = Headrace(str(project), language="javascript")
    CheckFileTool().execute(guard, {"file_path": "server.js"})
    ScanProjectTool().execute(guard, {})
    guard.post_call_sensing_and_sync()
    assert (project / ".headrace" / "cache" / "scan_cache.json").is_file()
    status = subprocess.run(["git", "-C", str(project), "status", "--porcelain", "--untracked-files=all"],
                            capture_output=True, text=True, check=True, env=GIT_ENV).stdout
    assert status.splitlines() == [line for line in status.splitlines() if not line.startswith("??")]
    assert ".headrace" not in status
