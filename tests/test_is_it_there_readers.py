"""IT-1's readers that answer a person whether a file is there, reviewed under its guard (the lead's ruling 4 of
2026-12-01): each asks headrace.unsearchable.presence, so that a file under a directory that cannot be searched is never
said to be missing, gone or nonexistent. The baseline's lint (a named baseline file; the files it names), the
directory check's count of files that left the baseline, the summary's "(missing)", the scope's entry whose start
does not exist, and HEADRACE_PROJECT."""
import contextlib
import io
import json
import os
import stat
import sys

import pytest

from conformance.entry_calls import cli, inside

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")

CODE = "def run():\n    return 1\n"


@contextlib.contextmanager
def locked(directory):
    os.chmod(directory, 0)
    try:
        try:
            os.stat(directory / "x")
        except PermissionError:
            pass
        except OSError:
            pytest.skip("the mode does not stop a search here")
        yield
    finally:
        os.chmod(directory, stat.S_IRWXU)


def _project(root, rules=""):
    (root / ".headrace").mkdir(parents=True)
    (root / "src" / "locked").mkdir(parents=True)
    (root / "src" / "app.py").write_text(CODE, encoding="utf-8")
    (root / "src" / "locked" / "a.py").write_text("def BadName():\n    return 1\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(rules or "size:\n  max_file_lines: 400\n", encoding="utf-8")
    return root


def _run(root, *argv):
    from headrace import cli as cli_module
    out, err = io.StringIO(), io.StringIO()
    saved = sys.argv
    sys.argv = ["headrace", *argv]
    try:
        with inside(root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_module.main()
    finally:
        sys.argv = saved
    return code, out.getvalue() + err.getvalue()


def test_the_baseline_lint_never_says_a_file_it_cannot_see_no_longer_exists(tmp_path):
    root = _project(tmp_path / "p")
    assert _run(root, "baseline")[0] == 0
    with locked(root / "src" / "locked"):
        code, said = _run(root, "rules", "check")
    assert "no longer exist" not in said, said


def test_the_baseline_lint_never_says_a_named_baseline_it_cannot_see_does_not_exist(tmp_path):
    root = _project(tmp_path / "p", "baseline:\n  file: src/locked/base.json\n")
    with locked(root / "src" / "locked"):
        code, said = _run(root, "rules", "check")
    assert "does not exist" not in said, said


def test_a_directory_check_never_counts_a_file_it_cannot_see_as_fixed_or_missing(tmp_path):
    root = _project(tmp_path / "p")
    assert _run(root, "baseline")[0] == 0
    with locked(root / "src" / "locked"):
        code, out = cli(root, "check", ".", "--format", "json")
        _, report = cli(root, "report", "--format", "markdown")
    assert json.loads(out)["baseline"]["fixed"] == 0, out
    assert "(missing)" not in report, report


def test_a_scope_entry_under_a_directory_that_cannot_be_searched_is_not_said_to_name_nothing(tmp_path):
    root = _project(tmp_path / "p", "scope:\n  - \"src/locked/inner/**\"\n")
    with locked(root / "src" / "locked"):
        code, said = _run(root, "rules", "check")
    assert "matches no source file" in said and "nothing named src/locked" not in said, said


def test_headrace_project_under_a_directory_that_cannot_be_searched_is_not_said_not_to_exist(tmp_path):
    from headrace.mcp_roots import ProjectPathError, _checked_project_path
    (tmp_path / "locked" / "p").mkdir(parents=True)
    with locked(tmp_path / "locked"):
        with pytest.raises(ProjectPathError) as refused:
            _checked_project_path(str(tmp_path / "locked" / "p"))
    assert "does not exist" not in str(refused.value) and "cannot be searched" in str(refused.value), refused.value


def _asked(monkeypatch, answers=None):
    """The paths presence is asked of; with answers, the Presence each call returns in turn (a state that changes
    between two reads), else the real answer"""
    from headrace import unsearchable
    asked, real = [], unsearchable.presence

    def counting(path, *args, **kwargs):
        asked.append(path)
        return answers[len(asked) - 1] if answers and len(asked) <= len(answers) else real(path, *args, **kwargs)
    monkeypatch.setattr(unsearchable, "presence", counting)
    return asked


def test_headrace_project_is_asked_whether_it_is_there_once(tmp_path, monkeypatch):
    """The look's L-3 at tests-small (invariant 45; one fact computed in one place): the server's check of
    HEADRACE_PROJECT takes one answer of presence for the path and words that answer, whatever its state. A path longer
    than the system takes (each name fits) cannot be told and is not a state of untold (is-it-there-3: the caller's
    refused name): it is said as on main, "cannot be examined (<the reason>)", never "does not exist" """
    from headrace.mcp_roots import ProjectPathError, _checked_project_path
    (tmp_path / "dir").mkdir()
    (tmp_path / "file").write_text("", encoding="utf-8")
    (tmp_path / "locked" / "p").mkdir(parents=True)
    too_long = os.path.join(*["a" * 200] * 25)  # 5,025 characters: over the path limit of macOS and of Linux
    with locked(tmp_path / "locked"):
        for name, said in (("dir", None), ("file", "is not a directory"), ("none", "does not exist"),
                           ("locked/p", "cannot be used"), (too_long, "cannot be examined (")):
            asked = _asked(monkeypatch)
            if said is None:
                assert _checked_project_path(str(tmp_path / name)) == str(tmp_path / name)
            else:
                with pytest.raises(ProjectPathError) as refused:
                    _checked_project_path(str(tmp_path / name))
                assert f"a path that {said}" in str(refused.value), (name, refused.value)
            assert len(asked) == 1, (name, asked)


def test_headrace_project_whose_one_answer_is_cannot_tell_is_never_said_not_to_exist(tmp_path, monkeypatch):
    """The look's L-3 at tests-small: when the path's state changes between a first and a second read (cannot tell,
    then absent), the check words its one answer, "cannot be used (<the state>)", never "does not exist" """
    from headrace.mcp_roots import ProjectPathError, _checked_project_path
    from headrace.unsearchable import ABSENT, CANNOT_TELL, Presence
    _asked(monkeypatch, [Presence(CANNOT_TELL, "the directory locked cannot be searched (Permission denied)")]
           + [Presence(ABSENT)] * 3)
    with pytest.raises(ProjectPathError) as refused:
        _checked_project_path(str(tmp_path / "locked" / "p"))
    assert "a path that cannot be used (the directory locked cannot be searched" in str(refused.value), refused.value
    assert "does not exist" not in str(refused.value), refused.value


def test_baseline_update_never_counts_a_file_it_cannot_see_as_fixed(tmp_path):
    """L4 of the second look (class J): the sibling of gone_from; a file under a directory that cannot be searched is
    not deleted, so its entries stay and nothing is said fixed"""
    root = _project(tmp_path / "p")
    assert _run(root, "baseline")[0] == 0
    before = (root / ".headrace" / "baseline.json").read_text(encoding="utf-8")
    assert "src/locked/a.py" in before
    with locked(root / "src" / "locked"):
        code, said = _run(root, "baseline", "--update")
    assert "removed 0 fixed" in said, said
    assert "src/locked/a.py" in (root / ".headrace" / "baseline.json").read_text(encoding="utf-8"), said
