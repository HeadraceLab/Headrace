"""Review round 7, L-4: a path ending in /.. literally denotes a directory, and check_new_code and
safe_write both reject it.

'newdir/x.py/..' must be rejected by check_new_code, pre_flight_check and safe_write (including force and
the tool) alike, and 'x.py/a/..' must not write (or rewrite) x.py. These cases must fail if
checkers.base.directory_form does not recognize /..
"""
import pytest

from headrace.enforcement import EnforcementLayer
from headrace.guard import Headrace
from headrace.tools.check_tools import CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import SafeWriteTool

ORIGINAL = "def original():\n    return 0\n"
GOOD = "def ok_name():\n    return 1\n"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "pkg" / "ok.py").write_text(ORIGINAL, encoding="utf-8")
    return root


def files(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                  if ".headrace" not in p.relative_to(root).parts)


DOTDOT = ["newdir/x.py/..", "x.py/a/..", "src/pkg/ok.py/sub/..", "src/views/new.py/..", "newdir\\x.py\\..",
          "x.py\\a\\.."]


def gates(root, path):
    """The conclusions of each gate on the same path"""
    guard = Headrace(str(root), language="python")
    result = guard.check_new_code(path, GOOD)
    tool = CheckNewCodeTool().execute_tool(guard, {"file_path": path, "code": GOOD})
    flight = PreFlightCheckTool().execute_tool(guard, {"file_path": path, "code": GOOD})
    before = EnforcementLayer(str(root), guard=guard).check_before_write(path, GOOD)
    return guard, result, tool, flight, before


@pytest.mark.parametrize("path", DOTDOT)
def test_dotdot_paths_are_refused_everywhere(project, path):
    existing = files(project)
    guard, result, tool, flight, before = gates(project, path)
    path_errors = [v for v in result.violations if v.type == "path" and v.severity == "error"]
    assert result.go_ahead is False and path_errors, (result.summary, result.violations)
    assert any("directory" in v.message for v in path_errors), [v.message for v in path_errors]
    assert tool["go_ahead"] is False and flight["go_ahead"] is False, (tool, flight)
    assert before.action_taken == "blocked", before.message
    written = EnforcementLayer(str(project), guard=guard).safe_write(path, GOOD)
    forced = EnforcementLayer(str(project), guard=guard).safe_write(path, GOOD, force=True)
    via_tool = SafeWriteTool().execute_tool(guard, {"file_path": path, "content": GOOD})
    for outcome in (written, forced, via_tool):
        assert outcome["success"] is False and outcome["action"] == "rejected", outcome
        assert "/.." in outcome["message"], outcome
    assert files(project) == existing, "no file or directory may be created"
    assert (project / "src" / "pkg" / "ok.py").read_text(encoding="utf-8") == ORIGINAL


@pytest.mark.parametrize("path", ["x.py/a/..", "x.py\\a\\..", "x.py/a/b/../.."])
def test_dotdot_does_not_overwrite_an_existing_file(project, path):
    """When x.py already exists, it cannot be rewritten through 'x.py/a/..' either"""
    (project / "x.py").write_text(ORIGINAL, encoding="utf-8")
    guard = Headrace(str(project), language="python")
    assert guard.check_new_code(path, GOOD).go_ahead is False
    for force in (False, True):
        outcome = EnforcementLayer(str(project), guard=guard).safe_write(path, GOOD, force=force)
        assert outcome["action"] == "rejected", outcome
    assert (project / "x.py").read_text(encoding="utf-8") == ORIGINAL


def test_plain_file_paths_next_to_the_dotdot_cases_still_work(project):
    """Control: the ordinary file path without the trailing /.. passes the checks and is written as usual"""
    guard = Headrace(str(project), language="python")
    for path in ("newdir/x.py", "x.py", "src/views/new.py"):
        assert guard.check_new_code(path, GOOD).go_ahead is True
        assert EnforcementLayer(str(project), guard=guard).safe_write(path, GOOD)["action"] == "written"
        assert (project / path).read_text(encoding="utf-8") == GOOD
