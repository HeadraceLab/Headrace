"""k2-1 (the look of 2026-12-21 at K2, rated HIGH; the lead's ruling of 2026-12-22): a place a person names keeps
its own name only when its last component is a symbolic link to something that is no directory (N-99: a FILE link
belongs to the project where it stands). A directory that a person names is resolved, as on main, so its project
root, its rules and check --base are the place reached. And check <name> --base <ref> selects a named file when its
own name or the place it reaches changed since the ref."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from headrace.project_place import named_place

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links of POSIX")
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="requires git")

RULES_ON = "forbidden_patterns:\n  dangerous_calls: true\n  severity: error\ntest_presence:\n  enabled: false\n"
CLEAN = "def f(x):\n    return x\n"
DANGEROUS = "import os\n\n\ndef f(c):\n    os.system(c)\n"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_AUTHOR_NAME", "t")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "t@example.invalid")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "t")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "t@example.invalid")


def _git(path, *args):
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)


def _project(path, files):
    """A project with the rules file that turns the dangerous calls on, and the files given"""
    (path / ".headrace").mkdir(parents=True)
    (path / ".headrace" / "rules.yaml").write_text(RULES_ON, encoding="utf-8")
    (path / "pyproject.toml").write_text("", encoding="utf-8")
    for name, text in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(text, encoding="utf-8")
    return path


def _committed(path):
    _git(path, "init", "-q")
    _git(path, "add", "-A")
    _git(path, "commit", "-q", "-m", "base")
    return path


def _cli(argv, monkeypatch, capsys, cwd):
    from headrace import cli
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr()


def _dangerous_findings(out):
    result = json.loads(out)
    return [(v.get("file"), v.get("type")) for v in result.get("violations", [])
            if "os.system" in v.get("message", "")]


def test_a_directory_link_a_person_names_is_resolved_and_a_file_link_keeps_its_name(tmp_path):
    """The one place that decides it: a directory link resolves (main), a file link and a link that leads nowhere
    stand under their own name (N-99)"""
    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "x.py").write_text(CLEAN, encoding="utf-8")
    os.symlink("real", tmp_path / "dlink")
    os.symlink("real/x.py", tmp_path / "flink.py")
    os.symlink("nowhere.py", tmp_path / "dead.py")
    base = tmp_path.resolve()
    assert named_place(tmp_path / "dlink") == base / "real"
    assert named_place(tmp_path / "flink.py") == base / "flink.py"
    assert named_place(tmp_path / "dead.py") == base / "dead.py"


@needs_git
def test_check_a_link_to_the_project_directory_with_base_checks_the_changes(tmp_path, monkeypatch, capsys):
    """Layout (i): /w/plink -> real/proj (a deployment's current, the shell's $PWD); check plink --base HEAD after a
    change that breaks a rule: exit 1 with the finding, as main (the head checked nothing and passed)"""
    project = _committed(_project(tmp_path / "real" / "proj", {"src/a.py": CLEAN}))
    (project / "src" / "a.py").write_text(DANGEROUS, encoding="utf-8")
    os.symlink("real/proj", tmp_path / "plink")
    code, captured = _cli(["check", "plink", "--base", "HEAD", "--format", "json"], monkeypatch, capsys, tmp_path)
    assert "nothing was checked" not in captured.err, captured.err
    assert _dangerous_findings(captured.out) and code == 1, (code, captured.out, captured.err)


@needs_git
def test_check_a_link_to_a_directory_inside_the_project_with_base_checks_the_changes(tmp_path, monkeypatch, capsys):
    """Layout (ii): inside the repository cur -> v2 (a link the repository can hold); v2/x.py changed; check cur
    --base HEAD checks it, exit 1, as main"""
    project = _project(tmp_path / "proj", {"v2/x.py": CLEAN})
    os.symlink("v2", project / "cur")
    _committed(project)
    (project / "v2" / "x.py").write_text(DANGEROUS, encoding="utf-8")
    code, captured = _cli(["check", "cur", "--base", "HEAD", "--format", "json"], monkeypatch, capsys, project)
    assert "nothing was checked" not in captured.err, captured.err
    assert _dangerous_findings(captured.out) and code == 1, (code, captured.out, captured.err)


def test_a_directory_link_outside_the_project_is_judged_by_the_project_it_reaches(tmp_path, monkeypatch, capsys):
    """Layout (iii): /w/links/api -> /w/repo/services/api (no marker in services/api); cd /w/links; check api: the
    root is the repository and its rules judge the file, as main (the head took the link as an unmarked root and the
    built-in rules judged it)"""
    repo = _project(tmp_path / "repo", {"services/api/app.py": DANGEROUS})
    (tmp_path / "links").mkdir()
    os.symlink(repo / "services" / "api", tmp_path / "links" / "api")
    code, captured = _cli(["check", "api", "--format", "json"], monkeypatch, capsys, tmp_path / "links")
    assert "no project marker" not in captured.err, captured.err
    # the built-in rules leave the dangerous calls off: the finding is there only when the repository's rules judge
    assert _dangerous_findings(captured.out) and code == 1, (code, captured.out)
    assert not (repo / "services" / "api" / ".headrace").exists()


def test_a_directory_link_leading_outside_is_checked_under_its_own_root(tmp_path, monkeypatch, capsys):
    """Project P holds shared -> ../shared (a directory outside P); check shared: the directory reached is checked
    under its own root, as main; no file of it is refused with a path finding"""
    project = _project(tmp_path / "proj", {"src/a.py": CLEAN})
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared" / "x.py").write_text(CLEAN, encoding="utf-8")
    os.symlink("../shared", project / "shared")
    code, captured = _cli(["check", "shared", "--format", "json"], monkeypatch, capsys, project)
    result = json.loads(captured.out)
    assert not [v for v in result.get("violations", []) if v.get("type") == "path"], captured.out
    assert code == 0, (code, captured.out, captured.err)


@needs_git
def test_check_a_file_link_with_base_whose_target_changed_checks_it(tmp_path, monkeypatch, capsys):
    """src/views/a.py -> ../models/b.py, b.py changed since the ref: check src/views/a.py --base HEAD selects the
    named file (the place it reaches changed), as main selected the place reached"""
    project = _project(tmp_path / "proj", {"src/models/b.py": CLEAN})
    (project / "src" / "views").mkdir()
    os.symlink("../models/b.py", project / "src" / "views" / "a.py")
    _committed(project)
    (project / "src" / "models" / "b.py").write_text(DANGEROUS, encoding="utf-8")
    code, captured = _cli(["check", "src/views/a.py", "--base", "HEAD", "--format", "json"], monkeypatch, capsys,
                          project)
    assert "did not change" not in captured.out + captured.err, (captured.out, captured.err)
    assert _dangerous_findings(captured.out) and code == 1, (code, captured.out, captured.err)


@needs_git
def test_check_a_file_link_with_base_whose_own_name_changed_checks_it(tmp_path, monkeypatch, capsys):
    """src/views/a.py was a link to ../models/b.py at the ref and now leads to ../models/c.py (the link itself
    changed, neither target did): check src/views/a.py --base HEAD selects the named file (its own name changed)"""
    project = _project(tmp_path / "proj", {"src/models/b.py": CLEAN, "src/models/c.py": DANGEROUS})
    (project / "src" / "views").mkdir()
    os.symlink("../models/b.py", project / "src" / "views" / "a.py")
    _committed(project)
    os.remove(project / "src" / "views" / "a.py")
    os.symlink("../models/c.py", project / "src" / "views" / "a.py")
    code, captured = _cli(["check", "src/views/a.py", "--base", "HEAD", "--format", "json"], monkeypatch, capsys,
                          project)
    assert "did not change" not in captured.out + captured.err, (captured.out, captured.err)
    assert _dangerous_findings(captured.out) and code == 1, (code, captured.out, captured.err)


@needs_git
def test_check_a_file_link_with_base_when_nothing_of_it_changed_checks_nothing(tmp_path, monkeypatch, capsys):
    """The other side: neither the link nor its target changed: not selected, as main"""
    project = _project(tmp_path / "proj", {"src/models/b.py": DANGEROUS, "src/other.py": CLEAN})
    (project / "src" / "views").mkdir()
    os.symlink("../models/b.py", project / "src" / "views" / "a.py")
    _committed(project)
    (project / "src" / "other.py").write_text(CLEAN + "\n", encoding="utf-8")
    code, captured = _cli(["check", "src/views/a.py", "--base", "HEAD", "--format", "json"], monkeypatch, capsys,
                          project)
    assert "did not change" in captured.out + captured.err and code == 0, (code, captured.out, captured.err)


@needs_git
def test_check_base_of_the_project_typed_in_another_letter_case_selects_the_changes(tmp_path, monkeypatch, capsys):
    """The lead's ruling of 2026-12-22 (widening k2-1; seen by the builder of part D): which of git's changed files lie
    under the root is asked of the one judge of inside (project_place.contains), not decided by Path.relative_to of
    git's spelling of the disk against the spelling a person typed. check <project in another case> --base HEAD after a
    change that breaks a rule: the changed file is selected, exit 1 (main and the head: 0 files, not checked)"""
    project = _committed(_project(tmp_path / "proj", {"src/a.py": CLEAN}))
    (project / "src" / "a.py").write_text(DANGEROUS, encoding="utf-8")
    other = tmp_path / "PROJ"
    if not other.exists() or not os.path.samefile(other, project):
        pytest.skip("the file system tells letter case apart: no other spelling of the project")
    code, captured = _cli(["check", str(other), "--base", "HEAD", "--format", "json"], monkeypatch, capsys, tmp_path)
    assert "nothing was checked" not in captured.err, captured.err
    assert json.loads(captured.out)["base"]["files"] == 1, captured.out
    assert _dangerous_findings(captured.out) and code == 1, (code, captured.out, captured.err)
