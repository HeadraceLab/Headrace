"""IT-2, the lows of the row: a tool's failure sentence names the file relative to the project, not to the server's
current directory; the set of files an MCP session tries again holds only files whose change is watched (the
enforcement section's file under --config is not: rules_files_note watches the rules file, the family files and
.headrace/enforcement.json)."""
import errno
import os
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="modes (POSIX)")


def test_a_tool_failure_names_the_file_relative_to_the_project(tmp_path, monkeypatch):
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("a root user searches every directory")
    from headrace.tools.base import tool_failure
    root, elsewhere = tmp_path / "p", tmp_path / "elsewhere"
    (root / "pkg").mkdir(parents=True)
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    (root / "pkg").chmod(0)
    try:
        said = tool_failure(PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(root / "pkg" / "x.py")),
                            str(root))
    finally:
        (root / "pkg").chmod(0o755)
    assert said.startswith("pkg/x.py cannot be read: the directory pkg cannot be searched ("), said


def test_the_server_passes_the_project_to_the_failure_sentence():
    import inspect
    from headrace import mcp_server
    assert "tool_failure(e, guard.project_path)" in inspect.getsource(mcp_server)


def test_the_enforcement_section_s_file_is_not_tried_again_where_no_change_of_it_is_watched(tmp_path):
    from headrace import Headrace
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace/rules.yaml").write_text("[1]\n", encoding="utf-8")  # not a mapping: cannot be loaded
    (tmp_path / "cfg").mkdir()
    (tmp_path / "cfg/rules.yaml").write_text("size:\n  max_file_lines: 400\n", encoding="utf-8")
    manager = Headrace(str(tmp_path), str(tmp_path / "cfg/rules.yaml"))._config_manager
    assert os.path.abspath(tmp_path / ".headrace/rules.yaml") not in manager.tried_again


def test_an_enforcement_file_that_cannot_be_loaded_is_tried_again(tmp_path):
    from headrace import Headrace
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace/enforcement.json").write_text("[1]", encoding="utf-8")
    manager = Headrace(str(tmp_path))._config_manager
    assert os.path.abspath(tmp_path / ".headrace/enforcement.json") in manager.tried_again


def test_the_server_refuses_a_project_that_cannot_be_told_alike_in_the_three_ways(tmp_path, monkeypatch):
    """HEADRACE_PROJECT naming a directory at mode 0, a symbolic link that leads nowhere or a loop: one refusal, the
    state named (IT-2; the grid's server cell compares exit codes, this holds the sentence)"""
    import re
    from headrace import mcp_server
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("a root user searches every directory")
    said = []
    for way in ("mode 0", "nowhere", "loop"):
        project = tmp_path / way.replace(" ", "_") / "p"
        project.mkdir(parents=True)
        if way == "mode 0":
            project.chmod(0)
        else:
            project.rmdir()
            os.symlink("p" if way == "loop" else "nowhere", project)
        monkeypatch.setenv("HEADRACE_PROJECT", str(project))
        try:
            with pytest.raises(mcp_server.ProjectPathError) as refused:
                mcp_server.create_guard_from_env()
        finally:
            if way == "mode 0":
                project.chmod(0o755)
        text = str(refused.value).replace(str(project), "<p>")
        said.append(re.sub(r"\((?:[^()]|\([^()]*\))*\)", "(...)", text))
    assert said[0].startswith("HEADRACE_PROJECT points to a path that cannot be used") and said == said[:1] * 3, said


@pytest.mark.parametrize("way", ("mode 0", "a link that leads nowhere", "a link loop"))
def test_the_hooks_name_the_project_s_git_directory_as_git_does(tmp_path, way):
    """The lead's ruling 2 on IT-2: one spelling for a .git whose contents cannot be told, at the hooks commands as at
    pre-commit and check --base: `.git cannot be read: <the state>`"""
    import subprocess
    from conformance.entry_calls import cli, recorded
    if way == "mode 0" and hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("a root user searches every directory")
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True, capture_output=True)
    held = tmp_path / ".git"
    if way == "mode 0":
        held.chmod(0)
    else:
        held.rename(tmp_path / "git-moved")
        os.symlink(".git" if way == "a link loop" else "nowhere", held)
    try:
        (code, _), side = recorded(cli, tmp_path, "hooks", "status")
    finally:
        if way == "mode 0":
            held.chmod(0o755)
    assert code == 2 and side["stderr"].startswith("error: .git cannot be read: "), side["stderr"]
