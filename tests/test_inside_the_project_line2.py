"""K2 line 2 (the design of 2026-12-19, sections 2.1, 2.5 and 7, with the lead's rulings of 2026-12-20): the place a
person names is judged once where it enters, and handed on; and the Git places above the project (N-85)."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from headrace import enforcement as enforcement_module
from headrace.enforcement import EnforcementLayer
from headrace.safe_io import _identity

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and Git hooks of POSIX")
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="requires git")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.setattr(enforcement_module, "_global_enforcement", None)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)


def _git(path, *args):
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)


@needs_git
def test_a_hooks_directory_above_the_project_protects_its_own_files_not_the_project(tmp_path):
    """N-85, the lead's ruling of 2026-12-20: what git can run is protected, the files directly in the hooks
    directory; a directory is never run as a hook, so a hooks directory that holds the project protects its direct
    entries and not the project's tree below them"""
    project = tmp_path / "proj"
    (project / "src").mkdir(parents=True)
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    _git(project, "init", "-q")
    _git(project, "config", "core.hooksPath", "..")
    hook = tmp_path / "pre-commit"
    hook.write_text("#!/bin/sh\n", encoding="utf-8")
    layer = EnforcementLayer(str(project))
    result = layer.safe_write("src/a.py", "x = 1\n", force=True)
    assert result["success"] is True, result
    root = project.resolve()
    protected = layer._protected(root, root)
    assert _identity(hook) in protected.identities
    assert _identity(project) not in protected.identities and _identity(tmp_path) not in protected.identities


@needs_git
def test_a_hooks_directory_inside_the_project_stays_protected(tmp_path):
    project = tmp_path / "proj"
    (project / "hooks").mkdir(parents=True)
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    _git(project, "init", "-q")
    _git(project, "config", "core.hooksPath", "hooks")
    result = EnforcementLayer(str(project)).safe_write("hooks/pre-commit", "#!/bin/sh\n", force=True)
    assert result["success"] is False, result


# --- N-99: a source file that is a link to a file outside the project -----------------------------------------------

RULES_ON = "forbidden_patterns:\n  dangerous_calls: true\ntest_presence:\n  enabled: false\n"
MARK = "OUTSIDE_TEXT_K2"
OUTSIDE_WORDS = "path is outside the project directory: src/a.py (a symbolic link whose target lies outside the project)"


def _linked_source(tmp_path):
    """A project whose rules turn the dangerous calls on; src/a.py a link to ../../outside/x.py, which calls os.system
    (the lead's run of 2026-12-20 09:04); the outside file holds a mark that no output may show"""
    project, outside = tmp_path / "work" / "proj", tmp_path / "outside"
    (project / ".headrace").mkdir(parents=True)
    (project / "src").mkdir()
    outside.mkdir()
    (project / ".headrace" / "rules.yaml").write_text(RULES_ON, encoding="utf-8")
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (outside / "x.py").write_text(f"import os\n\n\ndef {MARK}(c):\n    os.system(c)\n", encoding="utf-8")
    os.symlink("../../../outside/x.py", project / "src" / "a.py")
    return project


def _cli(argv, monkeypatch, capsys, cwd):
    from headrace import cli
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr()


@pytest.mark.parametrize("named", ["src/a.py", "src"])
def test_a_link_to_a_file_outside_named_on_the_command_line_is_refused_in_its_own_project(tmp_path, monkeypatch,
                                                                                          capsys, named):
    """N-99, the lead's ruling of 2026-12-21 (main's answer stays until the designer's): check src/a.py took the
    outside directory as the project root and passed, past the project's rules; the project is the one the link
    stands in, and the file gets main's path finding on both roads, the outside file's text in no output"""
    project = _linked_source(tmp_path)
    code, captured = _cli(["check", named, "--format", "json"], monkeypatch, capsys, project)
    assert "no project marker" not in captured.err and str(tmp_path / "outside") not in captured.err, captured.err
    assert OUTSIDE_WORDS in captured.out and code == 1, captured.out
    assert MARK not in captured.out + captured.err


def test_the_link_named_alone_and_through_its_directory_get_one_finding(tmp_path, monkeypatch, capsys):
    """The designer's answer of 2026-12-21, section 4 (his rule 3 of 2026-12-05: two roads, one answer): the finding
    of src/a.py named alone is the finding it gets through check src, with a real symbolic link; it names the link,
    and neither the target's text nor the target's path"""
    project = _linked_source(tmp_path)
    found = {}
    for named in ("src/a.py", "src"):
        _, captured = _cli(["check", named, "--format", "json"], monkeypatch, capsys, project)
        result = json.loads(captured.out)
        found[named] = [(v["file"], v["type"], v["severity"], v["message"])
                        for v in result["violations"] if v.get("file") == "src/a.py"]
    assert found["src/a.py"] == found["src"] == [("src/a.py", "path", "error", OUTSIDE_WORDS)], found
    assert "outside" not in json.dumps(found).replace("outside the project", "")


def test_the_api_and_the_mcp_refuse_a_link_to_a_file_outside(tmp_path):
    from headrace import Headrace
    from headrace.tools import get_all_tools
    project = _linked_source(tmp_path)
    result = Headrace(str(project)).check_file("src/a.py")
    assert result.go_ahead is False and any(v.type == "path" and OUTSIDE_WORDS in v.message for v in result.violations)
    tool = {t.get_name(): t for t in get_all_tools()}["check_file"]
    text = json.dumps(tool.execute(Headrace(str(project)), {"file_path": "src/a.py"}))
    assert OUTSIDE_WORDS in text and MARK not in text, text


def test_the_project_of_a_link_named_alone_is_the_one_it_stands_in(tmp_path):
    from headrace.project_roots import _find_project_root
    project = _linked_source(tmp_path)
    assert _find_project_root(project / "src" / "a.py") == project.resolve()


# --- 12-4: a write through a link inside to inside is judged under both names (the lead's ruling) ------------------

def _layered(tmp_path):
    """The built-in layers: views must not depend on repositories, models on nothing forbidden"""
    project = tmp_path / "proj"
    for layer in ("views", "models", "repositories"):
        (project / "src" / layer).mkdir(parents=True)
        (project / "src" / layer / "__init__.py").write_text("", encoding="utf-8")
    (project / "src" / "__init__.py").write_text("", encoding="utf-8")
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (project / "src" / "repositories" / "r.py").write_text("def get():\n    return 1\n", encoding="utf-8")
    (project / "src" / "models" / "b.py").write_text("x = 1\n", encoding="utf-8")
    (project / "src" / "views" / "v.py").write_text("y = 1\n", encoding="utf-8")
    return project


IMPORTS_REPOSITORIES = "from src.repositories import r\n\n\ndef show():\n    return r.get()\n"


@pytest.mark.parametrize("link, target", [("src/views/a.py", "../models/b.py"), ("src/models/c.py", "../views/v.py")])
def test_a_write_through_a_link_is_blocked_by_a_finding_under_either_name(tmp_path, link, target):
    """12-4: views code written into src/views/a.py -> ../models/b.py was checked as src/models/b.py alone and
    written; Python imports it as src.views.a. Both names are judged and a finding under either blocks"""
    project = _layered(tmp_path)
    os.symlink(target, project / link)
    before = (project / link).read_text(encoding="utf-8")
    result = EnforcementLayer(str(project)).safe_write(link, IMPORTS_REPOSITORIES)
    assert result["success"] is False and result["action"] == "blocked", result
    assert (project / link).read_text(encoding="utf-8") == before
    assert "src/views/" in json.dumps(result), result


def test_a_write_through_a_link_that_both_names_allow_is_written_to_the_place_it_reaches(tmp_path):
    project = _layered(tmp_path)
    os.symlink("../models/b.py", project / "src" / "views" / "a.py")
    result = EnforcementLayer(str(project)).safe_write("src/views/a.py", "z = 2\n")
    assert result["success"] is True, result
    assert (project / "src" / "models" / "b.py").read_text(encoding="utf-8") == "z = 2\n"
    assert os.path.islink(project / "src" / "views" / "a.py")


@pytest.mark.parametrize("exempt", ["src/views/**", "src/models/**"])
def test_the_mcp_safe_write_lists_the_checks_left_out_under_each_name_it_judged(tmp_path, exempt):
    """12-11: the MCP safe_write listed skipped_checks for one name while the check judged another; it lists those
    of every name the write was judged under"""
    from headrace import Headrace
    from headrace.tools import get_all_tools
    project = _layered(tmp_path)
    (project / ".headrace").mkdir()
    (project / ".headrace" / "rules.yaml").write_text(f"exemptions:\n  - pattern: \"{exempt}\"\n    reason: kept as is\n",
                                                      encoding="utf-8")
    os.symlink("../models/b.py", project / "src" / "views" / "a.py")
    tool = {t.get_name(): t for t in get_all_tools()}["safe_write"]
    answer = tool.execute(Headrace(str(project)), {"file_path": "src/views/a.py", "content": "z = 2\n"})
    assert answer.get("action") == "written", answer
    assert any("file exempt" in note for note in answer["skipped_checks"]), answer
    assert len(answer["skipped_checks"]) == len(set(answer["skipped_checks"])), answer  # each note once


# --- C07-6: a name the check judged is not normalized again by the dependency checker -------------------------------

def test_a_file_whose_name_holds_backslashes_is_judged_in_the_directory_it_is_listed_in(tmp_path):
    """C07-6: on macOS and Linux a file of src/views named x\\..\\..\\models\\evil.py was normalized again by the
    dependency checker alone into src/models/evil.py, so its forbidden import passed"""
    from headrace import Headrace
    project = _layered(tmp_path)
    name = "x\\..\\..\\models\\evil.py"
    (project / "src" / "views" / name).write_text(IMPORTS_REPOSITORIES, encoding="utf-8")
    result = Headrace(str(project)).check_file(f"src/views/{name}")
    assert result.file == f"src/views/{name}", result.file
    assert any(v.type == "layer_violation" or "repositories" in v.message for v in result.violations), \
        result.violations


# --- 12-16: the files left out under a path given as ./src or src//x -------------------------------------------------

@pytest.mark.parametrize("given", ["./src", "src/", "src//views", "./src/views/"])
def test_the_files_left_out_under_a_path_count_whatever_its_spelling(tmp_path, given):
    from headrace import Headrace
    project = _layered(tmp_path)
    (project / ".headrace").mkdir()
    (project / ".headrace" / "rules.yaml").write_text("exemptions:\n  - pattern: \"src/views/**\"\n    reason: kept\n",
                                                      encoding="utf-8")
    guard = Headrace(str(project))
    plain = guard.left_out_of_checks(given.strip("./").replace("//", "/").rstrip("/") or ".")
    assert plain["total"] > 0, plain
    assert guard.left_out_of_checks(given) == plain, given


# --- C06-2: the project is made absolute once, where the API takes it ----------------------------------------------

def test_a_relative_project_path_is_made_absolute_once_where_the_api_takes_it(tmp_path, monkeypatch):
    """C06-2: with a relative API project path, program_of looked for proj/tools/op.sh from the process's directory
    while the program ran with cwd=proj (proj/proj/tools/op.sh): the project is absolute from its entry on, so the
    program checked is the program run"""
    from headrace import Headrace
    from headrace.core_second_opinion_run import program_of
    project = tmp_path / "proj"
    (project / "tools").mkdir(parents=True)
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (project / "tools" / "op.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    guard = Headrace("proj")
    assert guard.project_path.is_absolute() and guard.project_path == project, guard.project_path
    assert EnforcementLayer("proj").project_path == project
    found = program_of(["tools/op.sh"], guard.project_path)
    assert found == str(project / "tools" / "op.sh"), found


# --- C08-9: a link that leads nowhere names no test file ------------------------------------------------------------

def test_a_test_file_that_is_a_link_leading_nowhere_does_not_make_its_file_tested(tmp_path):
    """C08-9: a dangling tests/test_widget.py made widget.py count as tested by the walk of test files, while the
    same-directory lookup asks for a regular file; both now ask for a file that is there"""
    from headrace import Headrace
    project = tmp_path / "proj"
    (project / "tests").mkdir(parents=True)
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (project / "widget.py").write_text("def make():\n    return 1\n", encoding="utf-8")
    os.symlink("nowhere/test_widget.py", project / "tests" / "test_widget.py")
    result = Headrace(str(project)).check_file("widget.py")
    assert any(v.type == "test_presence" for v in result.violations), result.violations
    (project / "tests" / "test_other.py").write_text("def test_x():\n    pass\n", encoding="utf-8")
    os.remove(project / "tests" / "test_widget.py")
    (project / "tests" / "test_widget.py").write_text("def test_make():\n    pass\n", encoding="utf-8")
    assert not any(v.type == "test_presence" for v in Headrace(str(project)).check_file("widget.py").violations)


# --- P3: the place a path names is judged by project_place --------------------------------------------------------

def test_an_absolute_path_in_another_letter_case_of_the_project_is_inside(tmp_path):
    """P3 (utils.resolve_in_project) compared the resolved texts alone: an absolute path spelt in another letter case
    than the project on a case-insensitive file system was outside; project_place judges it by identity"""
    from headrace.utils import to_project_relpath
    project = tmp_path / "Proj"
    (project / "src").mkdir(parents=True)
    (project / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    other = tmp_path / "proj"
    if not (other.exists() and os.stat(other).st_ino == os.stat(project).st_ino):
        pytest.skip("the file system tells letter cases apart")
    from headrace.utils import PathOutsideProject
    try:
        rel = to_project_relpath(project, str(other / "src" / "a.py"))
    except PathOutsideProject as error:
        rel = f"refused: {error}"
    assert rel == "src/a.py", rel


@pytest.mark.parametrize("state", ["loop", "nowhere"])
def test_the_mcp_safe_write_of_a_path_the_path_rules_refuse_says_the_refusal(tmp_path, state):
    """The join's finding of 2026-12-21 (the lead's ruling): the checks left out come back with the write's own
    answer, from its one judgement of the path; a refused path is answered with the refusal, never with a bare list
    that reads as "no check was left out" (no second public method asks the path again)"""
    from headrace import Headrace
    from headrace.tools import get_all_tools
    project = _layered(tmp_path)
    if state == "loop":
        os.symlink("loop.py", project / "src" / "views" / "loop.py")
        target = "src/views/loop.py"
    else:
        os.symlink("../../../elsewhere/gone.py", project / "src" / "views" / "gone.py")
        target = "src/views/gone.py"
    tool = {t.get_name(): t for t in get_all_tools()}["safe_write"]
    answer = tool.execute(Headrace(str(project)), {"file_path": target, "content": "z = 2\n"})
    assert answer.get("success") is False and answer.get("action") == "rejected" and answer.get("error"), answer
    assert answer.get("skipped_checks") == [], answer
    assert not hasattr(EnforcementLayer, "skipped_under_each_name")


def test_a_note_both_names_give_is_listed_once(tmp_path):
    """12-11 with the join's mend: a note both names of the write give (no layers configured) is listed once"""
    from headrace import Headrace
    from headrace.tools import get_all_tools
    project = _layered(tmp_path)
    (project / ".headrace").mkdir()
    (project / ".headrace" / "rules.yaml").write_text("layers: []\n", encoding="utf-8")
    os.symlink("../models/b.py", project / "src" / "views" / "a.py")
    tool = {t.get_name(): t for t in get_all_tools()}["safe_write"]
    answer = tool.execute(Headrace(str(project)), {"file_path": "src/views/a.py", "content": "z = 2\n"})
    assert answer.get("action") == "written", answer
    assert answer["skipped_checks"].count("layer dependencies (no layers configured)") == 1, answer
