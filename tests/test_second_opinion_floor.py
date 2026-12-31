"""What safe_write protects of the second opinion's own program (the designer's answer Q5 of 2026-11-30, B with a
floor): it refuses what the argument list names as a path inside the project (a file, a directory closed whole, a
name not yet there, links resolved), and the guessing of what an interpreter loads goes (the module forms, the
directory of a named file, the root-file readings). The security review's third look, table T1, row by row: each
row's list, the write, and its answer under B; a row that is open now has its protect test in
test_second_opinion_protect.py and its rules check line in test_config_lint_second_opinion_program.py.

No provider runs here: safe_write judges the location before any check, and the rules name a program that is never
started (nothing enables external commands)."""
import sys

import pytest
import yaml

from conformance.entry_calls import tool
from headrace import EnforcementLayer, safe_write_file
from test_second_opinion_protect import _link

PY = sys.executable
GOOD = "def good_value():\n    return 2\n"
SCRIPT = "VALUE = 1\n"


def _project(tmp_path, command, files=(), links=(), **opinion):
    root = tmp_path / "p"
    for rel in files:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(SCRIPT, encoding="utf-8")
    for rel, target in links:
        _link(root / rel, target)
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": command, "name": "reviewer", **opinion}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    return root


def _actions(root, *writes):
    return {rel: safe_write_file(rel, GOOD, str(root))["action"] for rel in writes}


HELD, OPEN = "rejected", "written"


# ---------- T1: the rows the floor holds ----------

@pytest.mark.parametrize("named", ["tools/review.py", "src/../tools/review.py", "ABSOLUTE", "tools//review.py"])
def test_t1_a_named_script_is_held_in_every_spelling(tmp_path, named):
    root = tmp_path / "p"
    command = [PY, str(root / "tools" / "review.py") if named == "ABSOLUTE" else named]
    root = _project(tmp_path, command, ["tools/review.py"])
    writes = ("tools/review.py", "./tools/review.py", "TOOLS/REVIEW.PY", "Tools/Review.py", "src/../tools/review.py")
    assert set(_actions(root, *writes).values()) == {HELD}
    assert (root / "tools" / "review.py").read_text(encoding="utf-8") == SCRIPT


def test_t1_a_dotted_script_name_is_held(tmp_path):
    root = _project(tmp_path, [PY, "tools/review.v2.py"], ["tools/review.v2.py"])
    assert _actions(root, "tools/review.v2.py", "tools/REVIEW.V2.py") == {"tools/review.v2.py": HELD,
                                                                          "tools/REVIEW.V2.py": HELD}


@pytest.mark.parametrize("command", [[PY, "-I", "tools"], [PY, "tools"], [PY, "-m", "tools"]])
def test_t1_a_named_directory_is_closed_whole(tmp_path, command):
    """[python, -I, tools] and [python, -m, tools]: the element tools names the directory, which is closed whole"""
    root = _project(tmp_path, command, ["tools/__main__.py"])
    writes = ("tools/__main__.py", "tools/json.py", "tools/deep/new.py", "TOOLS/x.py")
    assert set(_actions(root, *writes).values()) == {HELD}
    assert _actions(root, "src/new.py") == {"src/new.py": OPEN}


def test_t1_a_name_not_yet_there_is_held_with_everything_below_it(tmp_path):
    root = _project(tmp_path, [PY, "-I", "newtools", "tools/later.py", "later.py"], ["tools/review.py"])
    writes = ("newtools/__main__.py", "NEWTOOLS/deep/x.py", "tools/later.py", "TOOLS/later.py", "tools/LATER.py",
              "later.py", "LATER.py")
    assert set(_actions(root, *writes).values()) == {HELD}
    assert not (root / "newtools").exists()


def test_t1_a_script_at_the_root_is_held(tmp_path):
    root = _project(tmp_path, [PY, "review.py"], ["review.py"])
    assert _actions(root, "review.py", "REVIEW.PY") == {"review.py": HELD, "REVIEW.PY": HELD}


def test_t1_a_link_is_held_under_both_names(tmp_path):
    root = _project(tmp_path, [PY, "bin/review.py"], ["impl/review.py"], [("bin/review.py", "../impl/review.py")])
    assert _actions(root, "bin/review.py", "impl/review.py") == {"bin/review.py": HELD, "impl/review.py": HELD}


def test_t1_a_script_through_a_linked_directory_is_held(tmp_path):
    root = _project(tmp_path, [PY, "t2/review.py"], ["tools/review.py"], [("t2", "tools")])
    assert _actions(root, "t2/review.py", "tools/review.py") == {"t2/review.py": HELD, "tools/review.py": HELD}


def test_t1_a_named_script_that_is_a_link_out_of_the_project_is_refused_as_outside(tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "review.py").write_text(SCRIPT, encoding="utf-8")
    root = _project(tmp_path, [PY, "tools/review.py"], links=[("tools/review.py", str(outside / "review.py"))])
    answer = safe_write_file("tools/review.py", GOOD, str(root))
    assert answer["action"] == HELD and (outside / "review.py").read_text(encoding="utf-8") == SCRIPT


def test_t1_the_forced_write_and_the_mcp_tool_are_refused_too(tmp_path):
    root = _project(tmp_path, [PY, "-I", "tools"], ["tools/__main__.py"])
    assert EnforcementLayer(str(root)).safe_write("tools/json.py", GOOD, force=True)["action"] == HELD
    assert tool(root, "safe_write", {"file_path": "tools/json.py", "content": GOOD})["action"] == HELD


# ---------- T1: the rows that are open under B (held on main by a guess) ----------

@pytest.mark.parametrize("command, files, links, write", [
    ([PY, "tools/review.py"], ["tools/review.py"], [], "tools/json.py"),  # the directory of a named file
    ([PY, "src/../tools/review.py"], ["tools/review.py"], [], "tools/json.py"),
    ([PY, "tools/review.v2.py"], ["tools/review.v2.py"], [], "tools/json.py"),
    ([PY, "bin/review.py"], ["impl/review.py"], [("bin/review.py", "../impl/review.py")], "impl/json.py"),
    ([PY, "t2/review.py"], ["tools/review.py"], [("t2", "tools")], "t2/json.py"),
    ([PY, "t2/review.py"], ["tools/review.py"], [("t2", "tools")], "tools/json.py"),
    ([PY, "-m", "tools.review"], ["tools/review.py"], [], "tools/review.py"),  # the module forms
    ([PY, "-mtools.review"], ["tools/review.py"], [], "tools/review.py"),
    ([PY, "-m", "pkg.sub.review"], ["pkg/__init__.py", "pkg/sub/__init__.py", "pkg/sub/review.py"], [],
     "pkg/__init__.py"),
    ([PY, "-m", "review"], ["review.py"], [], "review.py"),
    ([PY, "x.y.z"], [], [], "x/new.py"),  # a dotted name
    ([PY, "review.py"], ["review.py"], [], "json.py"),  # the root's module path (open on main too)
    ([PY, "-m", "tools.review"], ["tools/review.py"], [], "json.py"),
    (["env", "PYTHONPATH=lib", PY, "tools/review.py"], ["tools/review.py"], [], "lib/json.py"),
    ([PY, "-I", "-c", "exec(open('tools/review.py').read())"], ["tools/review.py"], [], "tools/review.py"),
])
def test_t1_open_under_b_the_floor_does_not_refuse_it(tmp_path, command, files, links, write):
    root = _project(tmp_path, command, files, links)
    assert _actions(root, write) == {write: OPEN}


# ---------- what is read as a path ----------

def test_an_option_and_a_bare_program_name_are_no_paths(tmp_path):
    """D1; the project directory itself closes the whole project now (the lead's ruling on the review's M4): that case
    is in test_core_second_opinion_closed.py"""
    root = _project(tmp_path, ["python3", "--strict", "-I", "tools/run.py"], ["tools/run.py"])
    assert tool(root, "enforcement_status", {})["second_opinion"]["protected"] == ["tools/run.py"]
    assert _actions(root, "src/new.py", "other.py") == {"src/new.py": OPEN, "other.py": OPEN}


def test_an_option_named_like_a_file_there_closes_nothing(tmp_path):
    root = _project(tmp_path, [PY, "--opt.py", "tools/run.py"], ["tools/run.py", "--opt.py"])
    assert _actions(root, "--opt.py") == {"--opt.py": OPEN}


def test_enforcement_status_lists_the_floor(tmp_path):
    """A name that is no path (absent, without a separator) is closed and not listed (the lead's ruling, L4)"""
    root = _project(tmp_path, [PY, "-I", "tools", "bin/run.py", "later", "-m", "pkg.sub.review"],
                    ["tools/__main__.py", "bin/run.py"])
    protected = tool(root, "enforcement_status", {})["second_opinion"]["protected"]
    assert protected == ["bin/run.py", "tools/"], protected  # the interpreter is outside
    assert _actions(root, "later/x.py") == {"later/x.py": HELD}
