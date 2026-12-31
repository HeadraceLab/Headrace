"""One judgement of "inside the project" for a place on disk (K2 line 1; the designer's answer 9 of 2026-12-19 and the
lead's ruling in section 7 of the design of 2026-12-19): project_place.contains decides, by the text of the real path
first, then, where the file system gives an identity of a file, by the identity of the directories above it; where it
gives none, the text alone decides (so outside), with a message that names the reason. The reader of the repository's
files, the output file's way and the other deciders on the disk side ask it, so they never disagree.

The file systems without inode numbers are simulated: os.stat, os.lstat and os.fstat answer with an inode of 0, as
tests/test_cli_output_file.py simulates another device."""
import os
import re
import sys
from pathlib import Path

import pytest

from headrace import enforcement as enforcement_module
from headrace import project_place
from headrace.cli_output_file import outside_on_the_way, write_output
from headrace.enforcement import EnforcementLayer
from headrace.repository_files import FILE_KINDS, LINK_OUTSIDE, read_repository_file

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and inode numbers of POSIX")

RULES = "enforcement:\n  ignore_patterns:\n    - 'gen/**'\n"
SRC = Path(__file__).resolve().parent.parent / "src" / "headrace"


def _zero(found: os.stat_result) -> os.stat_result:
    values = list(found)[:10]
    values[1] = 0  # st_ino
    extra = {name: getattr(found, name) for name in dir(found) if name.startswith("st_") and name not in
             ("st_mode", "st_ino", "st_dev", "st_nlink", "st_uid", "st_gid", "st_size")}
    return os.stat_result(tuple(values), extra)


def _no_identity(monkeypatch):
    """Every file of the machine has the inode 0, as on a file system that gives no identity of a file"""
    for name in ("stat", "lstat", "fstat"):
        real = getattr(os, name)
        monkeypatch.setattr(os, name, lambda *args, _real=real, **kwargs: _zero(_real(*args, **kwargs)))


def _project(tmp_path):
    """tmp/project with a plain directory sub, a link in_link -> sub (inside) and a link out_link -> ../outside, each
    holding rules.yaml; the outside directory beside the project, on the same device"""
    project, outside = tmp_path / "project", tmp_path / "outside"
    (project / "sub").mkdir(parents=True)
    outside.mkdir()
    for directory in (project / "sub", outside):
        (directory / "rules.yaml").write_text(RULES, encoding="utf-8")
    os.symlink("sub", project / "in_link")
    os.symlink("../outside", project / "out_link")
    return project, outside


def _read(root, rel):
    return read_repository_file(str(root), rel, FILE_KINDS["rules_file"])


# --- the reader (P1) ------------------------------------------------------------------------------------------------

def test_with_no_identity_a_link_to_a_directory_outside_is_refused_by_the_reader_with_the_reason(tmp_path,
                                                                                                  monkeypatch):
    """N-41, the designer's answer 9 (a): with no identity two directories of a device are not one; the reader refused
    nothing there (os.path.samestat compared the inode 0 with the inode 0). Now the text decides: outside, and the
    refusal names why"""
    project, _ = _project(tmp_path)
    _no_identity(monkeypatch)
    found = _read(project, "out_link/rules.yaml")
    assert found.refusal is not None and found.refusal.kind == LINK_OUTSIDE, found
    assert project_place.NO_IDENTITY in found.refusal.reason, found.refusal.reason


def test_with_no_identity_a_link_to_a_place_inside_is_read(tmp_path, monkeypatch):
    project, _ = _project(tmp_path)
    _no_identity(monkeypatch)
    for rel in ("sub/rules.yaml", "in_link/rules.yaml"):
        found = _read(project, rel)
        assert found.refusal is None and found.data == RULES.encode(), (rel, found)


# --- the output file's way (P2) -------------------------------------------------------------------------------------

def test_with_no_identity_report_output_through_a_committed_link_outside_is_refused(tmp_path, monkeypatch, capsys):
    """N-83: with no identity no directory was taken as the project, so --output through docs -> ../outside was
    written outside; now it is refused, and the line names the reason"""
    project, outside = _project(tmp_path)
    os.symlink("../outside", project / "docs")
    monkeypatch.chdir(project)
    _no_identity(monkeypatch)
    assert write_output("the report", "docs/r.md", "report generated", project=project) is False
    err = capsys.readouterr().err
    assert "the directory docs leads outside the project" in err and project_place.NO_IDENTITY in err, err
    assert not (outside / "r.md").exists()


def test_with_identity_the_refusal_of_the_way_does_not_name_a_missing_identity(tmp_path, monkeypatch):
    project, _ = _project(tmp_path)
    os.symlink("../outside", project / "docs")
    monkeypatch.chdir(project)
    assert outside_on_the_way(Path("docs/r.md"), project) == "the directory docs leads outside the project"


# --- a path argument (P3, utils.resolve_in_project) -----------------------------------------------------------------

@pytest.mark.parametrize("named", ["out_link/rules.yaml", "out_file.yaml"])
def test_with_no_identity_the_refusal_of_a_path_argument_names_the_reason(tmp_path, monkeypatch, named):
    """k2-7, the designer's condition on question 12 (a) of 2026-12-20 ("the message names the reason, ... so the
    refusal is not a silence"): a path argument judged outside for want of an identity says so, after main's sentence;
    a link at the last component keeps its own reason beside it"""
    from headrace.utils import PathOutsideProject, resolve_in_project
    project, _ = _project(tmp_path)
    os.symlink("../outside/rules.yaml", project / "out_file.yaml")
    _no_identity(monkeypatch)
    with pytest.raises(PathOutsideProject) as raised:
        resolve_in_project(project, named)
    message = str(raised.value)
    assert message.startswith(f"path is outside the project directory: {named}"), message
    assert message.endswith(f"; {project_place.NO_IDENTITY}"), message


def test_with_identity_the_refusal_of_a_path_argument_does_not_name_a_missing_identity(tmp_path):
    from headrace.utils import PathOutsideProject, resolve_in_project
    project, _ = _project(tmp_path)
    with pytest.raises(PathOutsideProject) as raised:
        resolve_in_project(project, "out_link/rules.yaml")
    assert str(raised.value) == "path is outside the project directory: out_link/rules.yaml", str(raised.value)


# --- one answer of the three judges ---------------------------------------------------------------------------------

@pytest.mark.parametrize("identity", [True, False], ids=["identity", "no-identity"])
@pytest.mark.parametrize("place, inside", [("sub", True), ("in_link", True), ("out_link", False)])
def test_the_reader_the_output_s_way_and_contains_give_one_answer(tmp_path, monkeypatch, identity, place, inside):
    """Rule 3 of 12-08 (two functions of one fact are one): the place judged by the reader, by outside_on_the_way and by
    contains, with and without an identity of a file"""
    project, _ = _project(tmp_path)
    monkeypatch.chdir(project)
    if not identity:
        _no_identity(monkeypatch)
    by_reader = _read(project, f"{place}/rules.yaml").refusal is None
    by_way = outside_on_the_way(Path(f"{place}/r.md"), project) is None
    judged = project_place.contains(os.path.realpath(project), os.path.realpath(project / place / "rules.yaml"))
    assert (by_reader, by_way, judged.inside) == (inside, inside, inside), judged


def test_contains_says_how_it_judged(tmp_path, monkeypatch):
    project, outside = _project(tmp_path)
    real = os.path.realpath(project)
    by_text = project_place.contains(real, os.path.join(real, "sub", "rules.yaml"))
    assert (by_text.answer, by_text.by, by_text.reason, by_text.rel) == (project_place.INSIDE, project_place.BY_TEXT,
                                                                         None, "sub/rules.yaml")
    out = project_place.contains(real, os.path.realpath(outside))
    assert (out.answer, out.by, out.reason, out.rel) == (project_place.OUTSIDE, project_place.BY_IDENTITY, None, None)
    sibling = tmp_path / "project2"  # a sibling whose name has the project's as a prefix is not the project
    sibling.mkdir()
    assert not project_place.contains(real, os.path.realpath(sibling)).inside
    _no_identity(monkeypatch)
    none = project_place.contains(real, os.path.realpath(outside / "rules.yaml"))
    assert (none.answer, none.by, none.reason) == (project_place.OUTSIDE, project_place.BY_TEXT_NO_IDENTITY,
                                                   project_place.NO_IDENTITY)


def test_a_project_that_cannot_be_examined_raises(tmp_path):
    with pytest.raises(OSError):
        project_place.contains(str(tmp_path / "gone"), str(tmp_path / "elsewhere" / "f"))


def _case_insensitive(directory: Path) -> bool:
    other = directory.parent / directory.name.swapcase()
    return other.exists() and os.stat(other).st_ino == os.stat(directory).st_ino


def test_another_letter_case_of_the_project_is_inside_by_identity(tmp_path, monkeypatch):
    """Today's behaviour kept: a project opened under another letter case on a case-insensitive file system, a link to
    the project's own spelling on disk is inside (by identity); with no identity it is refused with the reason (the
    designer's answer 9: the cost of the rare file system, stated in the limitations)"""
    project = tmp_path / "Proj"
    (project / "conf").mkdir(parents=True)
    (project / "conf" / "rules.yaml").write_text(RULES, encoding="utf-8")
    if not _case_insensitive(project):
        pytest.skip("the file system tells letter cases apart")
    (project / ".headrace").mkdir()
    os.symlink(str(project / "conf" / "rules.yaml"), project / ".headrace" / "rules.yaml")
    opened = tmp_path / "proj"
    judged = project_place.contains(os.path.realpath(opened), os.path.realpath(opened / ".headrace" / "rules.yaml"))
    assert (judged.answer, judged.by, judged.rel) == (project_place.INSIDE, project_place.BY_IDENTITY,
                                                      "conf/rules.yaml"), judged
    assert _read(opened, ".headrace/rules.yaml").refusal is None
    _no_identity(monkeypatch)
    refused = _read(opened, ".headrace/rules.yaml").refusal
    assert refused is not None and project_place.NO_IDENTITY in refused.reason, refused


# --- the same file (N-84) -------------------------------------------------------------------------------------------

def test_with_no_identity_two_directories_are_never_one(tmp_path, monkeypatch):
    """N-84: os.path.samefile answers True for any two directories of a device with the inode 0; same_file asks the
    identity, and with none the text of the real paths"""
    from headrace.utils import _CASE_INSENSITIVE, _is_case_insensitive
    one, other = tmp_path / "one", tmp_path / "other"
    one.mkdir()
    other.mkdir()
    lower = tmp_path / "lowercase"
    lower.mkdir()
    assert project_place.same_file(one, one / ".." / "one")
    assert not project_place.same_file(one, other)
    _no_identity(monkeypatch)
    _CASE_INSENSITIVE.clear()
    assert not project_place.same_file(one, other)
    assert project_place.same_file(one, one / ".." / "one")
    assert _is_case_insensitive(lower) is False  # no identity: nothing tells that LOWERCASE is lowercase
    _CASE_INSENSITIVE.clear()


# --- the roots of a client (C01-6) ----------------------------------------------------------------------------------

def test_a_root_that_holds_the_home_directory_is_too_wide(tmp_path, monkeypatch):
    """C01-6, the lead's ruling: a root that holds the home directory is as wide as home (a stated limitation, the
    designer's answers of 2026-12-20, section 4)"""
    from headrace.mcp_roots import _too_wide
    home = tmp_path / "people" / "me"
    home.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    for on_disk in (True, False):
        assert _too_wide(str(tmp_path / "people"), on_disk=on_disk) is not None, on_disk
        assert "home directory" in _too_wide(str(tmp_path / "people"), on_disk=on_disk)
        assert _too_wide(str(home / "project"), on_disk=on_disk) is None, on_disk
    sibling = tmp_path / "people" / "me2"  # a sibling of home is not home
    sibling.mkdir()
    assert _too_wide(str(sibling)) is None


def test_home_in_another_letter_case_is_too_wide(tmp_path, monkeypatch):
    from headrace.mcp_roots import _too_wide
    home = tmp_path / "Home"
    home.mkdir()
    if not _case_insensitive(home):
        pytest.skip("the file system tells letter cases apart")
    monkeypatch.setenv("HOME", str(home))
    assert _too_wide(str(tmp_path / "home")) is not None


# --- the protected areas above the project (12-6, N-85) -------------------------------------------------------------

@pytest.mark.parametrize("git", [True, False], ids=["git answers", "no git program"])
@pytest.mark.parametrize("gitdir", ["..", "/"])
def test_an_area_above_the_project_protects_nothing_inside_it(tmp_path, monkeypatch, gitdir, git):
    """12-6 (one instance of N-85): a .git file gitdir: .. (or /) made every safe_write refused as a write to a Git
    repository directory, as the walk of protected places climbed above the project. Without a git program the write goes
    through; where git is there it is refused for another reason: git cannot use that .git (measured: "not a git
    repository: (null)"), and a .git that stands and cannot be used refuses the write (the designer, 2026-12-26)"""
    monkeypatch.setattr(enforcement_module, "_global_enforcement", None)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    project = tmp_path / "proj"
    (project / "src").mkdir(parents=True)
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (project / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    if not git:
        monkeypatch.setenv("PATH", str(tmp_path / "none"))
    result = EnforcementLayer(str(project)).safe_write("src/a.py", "x = 1\n", force=True)
    if git:
        assert result["action"] == "rejected" and "which git cannot use, or move it away" in result["message"], result
        assert "write to a Git repository directory" not in result["message"]
        return
    assert result["success"] is True, result
    assert (project / "src" / "a.py").read_text(encoding="utf-8") == "x = 1\n"


# --- Headrace's own export (N-39) -----------------------------------------------------------------------------------

def test_the_export_s_state_is_not_read_through_a_link_outside(tmp_path):
    """N-39: with .headrace a link to a directory outside, the status told of the graph.json there and its time"""
    from headrace import Headrace
    project, outside = tmp_path / "proj", tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    (outside / "graph.json").write_text('{"nodes": [], "links": []}', encoding="utf-8")
    os.symlink(str(outside), project / ".headrace")
    status = Headrace(str(project)).get_sync_status()
    assert status["exported_graph_json_exists"] is False, status
    assert status["exported_graph_json_time"] == 0.0, status


EXPORT_NOT_FOLLOWED = "; it is not taken for a graph.json Headrace exported"


@pytest.mark.parametrize("linked", [".headrace", ".headrace/graph.json"])
def test_the_status_says_why_an_export_behind_a_link_is_not_there(tmp_path, monkeypatch, capsys, linked):
    """k2-10 (the look at K2 of 2026-12-21; the designer's principle 1, what was not read is said): the export behind
    a link is "not there" and a key of its own, exported_graph_json_error, says the link was not followed, in the
    reader's words, as graph_json_error says it of the external graph; the MCP tool and sync status say it too"""
    import json as json_module
    from headrace import Headrace, cli
    from headrace.tools import get_all_tools
    project, outside = tmp_path / "proj", tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    (outside / "graph.json").write_text('{"nodes": [], "links": []}', encoding="utf-8")
    if linked == ".headrace":
        os.symlink(str(outside), project / ".headrace")
    else:
        (project / ".headrace").mkdir()
        os.symlink(str(outside / "graph.json"), project / ".headrace" / "graph.json")
    status = Headrace(str(project)).get_sync_status()
    words = status.get("exported_graph_json_error", "")
    assert status["exported_graph_json_exists"] is False, status
    assert words.startswith("cannot read .headrace/graph.json: ") and words.endswith(EXPORT_NOT_FOLLOWED), status
    assert "symlink" in words and str(outside) not in words, words
    tool = {t.get_name(): t for t in get_all_tools()}["sync_status"]
    answer = tool.execute(Headrace(str(project)), {})
    assert words in json_module.dumps(answer), answer
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", "sync", "status"])
    cli.main()
    assert f"Exported graph.json: {words}" in capsys.readouterr().out


def test_the_status_of_an_export_there_or_absent_holds_no_error(tmp_path):
    from headrace import Headrace
    project = tmp_path / "proj"
    (project / ".headrace").mkdir(parents=True)
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    assert "exported_graph_json_error" not in Headrace(str(project)).get_sync_status()
    (project / ".headrace" / "graph.json").write_text('{"nodes": [], "links": []}', encoding="utf-8")
    assert "exported_graph_json_error" not in Headrace(str(project)).get_sync_status()


def test_the_export_s_state_is_told_when_it_is_there(tmp_path):
    from headrace import Headrace
    project = tmp_path / "proj"
    (project / ".headrace").mkdir(parents=True)
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    (project / ".headrace" / "graph.json").write_text('{"nodes": [], "links": []}', encoding="utf-8")
    status = Headrace(str(project)).get_sync_status()
    assert status["exported_graph_json_exists"] is True and status["exported_graph_json_time"] > 0, status


# --- one holder ----------------------------------------------------------------------------------------------------

# The forms that decide "inside" or "the same file" on their own: a comparison of identities outside the one judge, or
# a prefix of real paths. project_place is their only holder; a module below compares texts that are not real paths
# (lexical, as written), each with why.
_OWN_JUDGES = re.compile(r"samestat|samefile|commonpath|\.resolve\(\)\.relative_to\(|realpath\([^)]*\)\.startswith|"
                         r"\.startswith\(os\.path\.join\(")
_NOT_REAL_PATHS = {
    # the text of a path as written, no link followed: whether the path itself (not a link) leaves the project
    ("repository_files.py", "if not os.path.normpath(os.path.abspath(os.fspath(path))).startswith(os.path.join("),
    # the name as written (lexical) of a rules file; its second road, to_project_relpath, is line 2's (the Place)
    ("config_files.py", "if os.path.commonpath([root, path]) == root:"),
}


def test_no_module_but_project_place_judges_inside_or_the_same_file():
    found = set()
    for path in sorted(SRC.rglob("*.py")):
        if path.name == "project_place.py":
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            code = line.split("#", 1)[0].strip()
            if _OWN_JUDGES.search(code):
                found.add((path.relative_to(SRC).as_posix(), code))
    unexplained = {(name, code) for name, code in found
                   if not any(name == known and code.startswith(start) for known, start in _NOT_REAL_PATHS)}
    assert not unexplained, sorted(unexplained)
