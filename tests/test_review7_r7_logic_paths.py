"""Review round 7, L-3: the file that is checked and the file that is written are the same (backslash paths).

check_new_code treats a backslash as / ('views\\new.py' checks views/new.py), yet safe_write (including
force) used to write a file literally named 'views\\new.py' in the project root. Now safe_write replaces
backslashes with / before any decision, by the same rule as the check.
"""
import pytest

from headrace.enforcement import EnforcementLayer
from headrace.guard import Headrace
from headrace.tools.check_tools import PreFlightCheckTool
from headrace.tools.enforcement_tools import SafeWriteTool

ORIGINAL = "def original():\n    return 0\n"
GOOD = "def ok_name():\n    return 1\n"
BROKEN = "def broken(:\n"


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


def no_backslash_names(root):
    return [p for p in files(root) if "\\" in p] == []


# ---------- L-3: backslashes ----------

# (path given by the caller, project-relative path that both the check and the write should land on)
BACKSLASH = [
    ("src\\views\\new.py", "src/views/new.py"),
    ("views\\new.py", "views/new.py"),
    ("src\\views/mixed.py", "src/views/mixed.py"),
    (".\\src\\views\\dot.py", "src/views/dot.py"),
    ("src\\\\views\\\\double.py", "src/views/double.py"),
    ("src\\pkg\\ok.py", "src/pkg/ok.py"),
]


@pytest.mark.parametrize("path, expected", BACKSLASH)
def test_safe_write_writes_the_file_that_was_checked(project, path, expected):
    guard = Headrace(str(project), language="python")
    result = guard.check_new_code(path, GOOD)
    assert result.go_ahead is True and result.file == expected, (result.file, result.summary)
    written = EnforcementLayer(str(project), guard=guard).safe_write(path, GOOD)
    assert written["action"] == "written", written
    assert written["message"] == f"file written: {expected}"
    assert (project / expected).read_text(encoding="utf-8") == GOOD
    assert no_backslash_names(project), files(project)


@pytest.mark.parametrize("path, expected", BACKSLASH)
def test_forced_write_also_uses_the_checked_file(project, path, expected):
    written = EnforcementLayer(str(project)).safe_write(path, GOOD, force=True)
    assert written["action"] == "written", written
    assert (project / expected).read_text(encoding="utf-8") == GOOD
    assert no_backslash_names(project), files(project)


@pytest.mark.parametrize("path, expected", BACKSLASH)
def test_safe_write_tool_uses_the_checked_file(project, path, expected):
    guard = Headrace(str(project), language="python")
    flight = PreFlightCheckTool().execute_tool(guard, {"file_path": path, "code": GOOD})
    written = SafeWriteTool().execute_tool(guard, {"file_path": path, "content": GOOD})
    assert flight["go_ahead"] is True and written["action"] == "written", (flight, written)
    assert (project / expected).read_text(encoding="utf-8") == GOOD
    assert no_backslash_names(project), files(project)


def test_blocked_backslash_path_writes_nothing(project):
    """When the check does not pass (parse failure), neither writes; force writes the very file that was checked"""
    before = files(project)
    guard = Headrace(str(project), language="python")
    assert guard.check_new_code("src\\views\\bad.py", BROKEN).go_ahead is False
    layer = EnforcementLayer(str(project), guard=guard)
    assert layer.safe_write("src\\views\\bad.py", BROKEN)["action"] == "blocked"
    assert files(project) == before
    assert layer.safe_write("src\\views\\bad.py", BROKEN, force=True)["action"] == "written"
    assert (project / "src" / "views" / "bad.py").read_text(encoding="utf-8") == BROKEN
    assert no_backslash_names(project), files(project)


@pytest.mark.parametrize("path", ["src\\.hidden\\x.py", "src\\views\\.x.py", ".github\\x.py", "src\\pkg\\notes.md",
                                  "src\\views\\", "src\\pkg\\ok.py\\..", "..\\outside.py"])
def test_backslash_paths_get_the_same_verdict_as_slash_paths(tmp_path, path):
    """safe_write reaches the same conclusion for backslash and / spellings (hidden paths, non-code files, directory forms and paths outside the project are all rejected), and writes nothing"""
    verdicts = []
    for name, variant in (("slash", path.replace("\\", "/")), ("backslash", path)):
        root = tmp_path / name / "proj"
        (root / "src" / "views").mkdir(parents=True)
        (root / "src" / "pkg").mkdir(parents=True)
        (root / "pyproject.toml").write_text("", encoding="utf-8")
        (root / "src" / "pkg" / "ok.py").write_text(ORIGINAL, encoding="utf-8")
        before = files(root)
        layer = EnforcementLayer(str(root))
        written = layer.safe_write(variant, GOOD)
        forced = layer.safe_write(variant, GOOD, force=True)
        verdicts.append((written["action"], forced["action"]))
        assert written["action"] != "written" and forced["action"] != "written", (variant, written, forced)
        assert files(root) == before, (variant, files(root))
        assert (root / "src" / "pkg" / "ok.py").read_text(encoding="utf-8") == ORIGINAL
    assert verdicts[0] == verdicts[1], verdicts
