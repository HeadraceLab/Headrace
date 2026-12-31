"""Review round 6, F8: check_new_code, pre_flight_check and safe_write reach the same conclusion on three
kinds of paths (none passes, none writes).

(1) "newdir/.": a way of writing a directory that does not exist; it used to pass as the file newdir;
(2) "src/pkg/ok.py/x.py": the parent is an existing file, so the write must fail; check_new_code used to
    pass it and only safe_write failed;
(3) "src/pkg/ok.py/.": passed after lexical normalization to ok.py, and safe_write would even overwrite ok.py.
The related "x.py/" (trailing /) used to be blocked by check_new_code while safe_write wrote x.py anyway
(the pre-write check received the normalized path); this is fixed as well: when a path literally
denotes a directory, safe_write rejects it outright (with force too).
"""
import os

import pytest

from headrace.enforcement import EnforcementLayer
from headrace.guard import Headrace
from headrace.tools.check_tools import CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import SafeWriteTool

ORIGINAL = "def original():\n    return 0\n"
GOOD = "def ok_name():\n    return 1\n"

DIRECTORY_FORMS = ["newdir/.", "newdir.py/.", "src/pkg/ok.py/.", "x.py/", "newdir.py/..", "src/pkg/ok.py/./."]
FILE_PARENTS = ["src/pkg/ok.py/x.py", "src/pkg/ok.py/sub/x.py", "src/pkg/ok.py/./x.py"]
BACKSLASH = ["src\\pkg\\ok.py\\.", "newdir.py\\."]
ALLOWED = ["src/pkg/new.py", "src/./pkg/n2.py", "src/pkg/./n3.py", "./src/pkg/n4.py", "src//pkg/n5.py"]


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "pkg" / "ok.py").write_text(ORIGINAL, encoding="utf-8")
    return root


def _files(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                  if ".headrace" not in p.relative_to(root).parts)


def _gates(root, path):
    """The conclusions of the five gates on the same path"""
    guard = Headrace(str(root), language="python")
    result = guard.check_new_code(path, GOOD)
    tool = CheckNewCodeTool().execute_tool(guard, {"file_path": path, "code": GOOD})
    flight = PreFlightCheckTool().execute_tool(guard, {"file_path": path, "code": GOOD})
    layer = EnforcementLayer(str(root), guard=guard)
    before = layer.check_before_write(path, GOOD)
    return guard, result, tool, flight, before


@pytest.mark.parametrize("path", DIRECTORY_FORMS + FILE_PARENTS + BACKSLASH)
def test_all_gates_refuse(project, path):
    files = _files(project)
    guard, result, tool, flight, before = _gates(project, path)
    path_errors = [v for v in result.violations if v.type == "path" and v.severity == "error"]
    assert result.go_ahead is False and path_errors, (result.summary, result.violations)
    assert tool["go_ahead"] is False and flight["go_ahead"] is False, (tool, flight)
    assert before.action_taken == "blocked", before.message
    written = EnforcementLayer(str(project), guard=guard).safe_write(path, GOOD)
    assert written["success"] is False and written["action"] != "written", written
    forced = EnforcementLayer(str(project), guard=guard).safe_write(path, GOOD, force=True)
    assert forced["success"] is False and forced["action"] != "written", forced
    via_tool = SafeWriteTool().execute_tool(guard, {"file_path": path, "content": GOOD})
    assert via_tool["success"] is False and via_tool["action"] != "written", via_tool
    assert (project / "src" / "pkg" / "ok.py").read_text(encoding="utf-8") == ORIGINAL, "ok.py must not be overwritten"
    assert _files(project) == files, "no file may be created"


@pytest.mark.parametrize("path", ["newdir/.", "src/pkg/ok.py/.", "x.py/"])
def test_directory_forms_are_reported_as_directories(project, path):
    result = Headrace(str(project), language="python").check_new_code(path, GOOD)
    assert any(v.type == "path" and "directory" in v.message for v in result.violations), result.violations
    forced = EnforcementLayer(str(project)).safe_write(path, GOOD, force=True)
    assert forced["action"] == "rejected" and "directory" in forced["message"], forced


@pytest.mark.parametrize("path", FILE_PARENTS)
def test_file_parent_is_named(project, path):
    result = Headrace(str(project), language="python").check_new_code(path, GOOD)
    messages = [v.message for v in result.violations if v.type == "path"]
    assert any("src/pkg/ok.py" in m and "not a directory" in m for m in messages), messages


@pytest.mark.parametrize("path", ALLOWED)
def test_ordinary_paths_still_pass_every_gate(project, path):
    guard, result, tool, flight, before = _gates(project, path)
    assert result.go_ahead is True and tool["go_ahead"] is True and flight["go_ahead"] is True, result.summary
    assert before.action_taken in ("passed", "warned"), before.message
    written = EnforcementLayer(str(project), guard=guard).safe_write(path, GOOD)
    assert written["action"] == "written", written
    target = os.path.normpath(path.replace("//", "/"))
    assert (project / target).read_text(encoding="utf-8") == GOOD


def test_existing_file_through_a_middle_dot_is_still_writable(project):
    """A . in the middle changes nothing: src/pkg/./ok.py is ok.py and can be rewritten as usual"""
    guard, result, tool, flight, before = _gates(project, "src/pkg/./ok.py")
    assert result.go_ahead is True and before.action_taken in ("passed", "warned")
    assert EnforcementLayer(str(project), guard=guard).safe_write("src/pkg/./ok.py", GOOD)["action"] == "written"
    assert (project / "src" / "pkg" / "ok.py").read_text(encoding="utf-8") == GOOD
