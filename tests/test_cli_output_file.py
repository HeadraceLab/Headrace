"""headrace.cli_output_file: the file --output names (IT-2). Headrace's own writers do not write through a directory whose
contents cannot be told: at mode 0, through a symbolic link that leads nowhere and through a loop the write is refused
alike, the reason the state naming the directory, nothing written; a directory that is not there is made and
written, as before."""
import os
import sys

import pytest

from headrace.cli_output_file import write_output

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")


@pytest.mark.parametrize("way", ("mode 0", "a link that leads nowhere", "a link loop"))
def test_a_directory_that_cannot_be_told_is_named_and_nothing_is_written(tmp_path, monkeypatch, capsys, way):
    if way == "mode 0" and hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("a root user searches every directory")
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "out"
    if way == "mode 0":
        out.mkdir()
        out.chmod(0)
    else:
        os.symlink("out" if way == "a link loop" else "nowhere", out)
    try:
        assert write_output("text", "out/r.md", "report generated", project=tmp_path) is False
    finally:
        if way == "mode 0":
            out.chmod(0o755)
    err = capsys.readouterr().err
    words = "cannot be searched" if way == "mode 0" else "is a symbolic link that leads nowhere"
    assert err.startswith(f"error: cannot write the output file: out/r.md (the directory out {words} ("), err
    assert not (tmp_path / "nowhere").exists() and not (way == "mode 0" and (out / "r.md").exists())


def test_a_directory_that_is_not_there_is_made_and_written(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert write_output("text", "new/r.md", "report generated", project=tmp_path) is True
    assert (tmp_path / "new/r.md").read_text(encoding="utf-8") == "text"
    assert capsys.readouterr().out == "report generated: new/r.md\n"


@pytest.mark.parametrize("target", ("../victim.txt", "../new-victim.txt"))
def test_a_link_at_the_output_is_replaced_and_its_target_never_written(tmp_path, monkeypatch, capsys, target):
    """Finding 02-3 (line R-B, the lead's ruling 4): a repository that commits architecture_report.md or cycles.mmd (the
    README's own names) as a link to a file outside the project had report -o and visualize --output write through it.
    The link is replaced by the file, as every other writer of Headrace replaces one; the file it led to is untouched"""
    project = tmp_path / "project"
    project.mkdir()
    (tmp_path / "victim.txt").write_text("precious\n", encoding="utf-8")
    os.symlink(target, project / "architecture_report.md")
    monkeypatch.chdir(project)
    assert write_output("the report", "architecture_report.md", "report generated", project=project) is True
    written = project / "architecture_report.md"
    assert not written.is_symlink() and written.read_text(encoding="utf-8") == "the report"
    assert (tmp_path / "victim.txt").read_text(encoding="utf-8") == "precious\n"
    assert not (tmp_path / "new-victim.txt").exists()
    assert capsys.readouterr().out == "report generated: architecture_report.md\n"


def test_a_regular_file_at_the_output_is_written_in_place_with_its_mode(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "r.md").write_text("an older and longer report", encoding="utf-8")
    os.chmod(tmp_path / "r.md", 0o640)
    assert write_output("new", "r.md", "report generated", project=tmp_path) is True
    assert (tmp_path / "r.md").read_text(encoding="utf-8") == "new"
    assert (os.stat(tmp_path / "r.md").st_mode & 0o777) == 0o640


# --- After the independent look of 2026-12-12 (line R-B, part two): the lead's rule on --output through a link on
# the way. What the repository holds may not lead outside it; what a person names is followed (the designer's answer 3
# of 2026-12-12, by the same logic). An output path that lies inside the project as the person wrote it, each
# directory on its way taken in turn, is refused when a directory on that way really leads outside the project: one
# line that names the path and that directory. A path the person names outside the project (absolute, or ../) is
# written as before, links on its way included. The file itself: a link there is replaced, never written through.

OUTSIDE_WORDS = "leads outside the project"


def _write(text, given, label, project):
    """write_output with the project it holds the output to (before the look it took none: the tests then fail here,
    by this assertion)"""
    import inspect
    assert "project" in inspect.signature(write_output).parameters, "write_output holds --output to the project"
    return write_output(text, given, label, project=project)


def _layout(tmp_path):
    """tmp/project (the project, the current directory), tmp/outside (a directory outside it, with victim.txt) and
    tmp/far/a/b (a deeper directory outside)"""
    project, outside = tmp_path / "project", tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (outside / "victim.txt").write_text("precious\n", encoding="utf-8")
    (tmp_path / "far" / "a" / "b").mkdir(parents=True)
    return project, outside


def _nothing_new_outside(tmp_path):
    return (sorted(p.name for p in (tmp_path / "outside").iterdir()) == ["victim.txt"]
            and (tmp_path / "outside" / "victim.txt").read_text(encoding="utf-8") == "precious\n"
            and sorted(p.name for p in (tmp_path / "far").rglob("*")) == ["a", "b"])


@pytest.mark.parametrize("given, named", [
    ("docs/report.md", "docs"),          # the review's M1: a committed link docs -> ../outside
    ("docs/new/report.md", "docs"),      # a directory that is not there yet is not made outside either
    ("sub/docs/report.md", "sub/docs"),  # deeper in the project
    ("far/../report.md", "far"),         # the system walks into the link before it takes ..
    ("far/../../report.md", "far"),      # by its normalised text outside, but its way enters the project's link first
])
def test_a_link_inside_the_project_that_leads_outside_is_refused(tmp_path, monkeypatch, capsys, given, named):
    project, outside = _layout(tmp_path)
    os.symlink("../outside", project / "docs")
    (project / "sub").mkdir()
    os.symlink("../../outside", project / "sub" / "docs")
    os.symlink("../far/a/b", project / "far")
    monkeypatch.chdir(project)
    assert _write("the report", given, "report generated", project=project) is False
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"error: cannot write the output file: {given} (the directory {named} {OUTSIDE_WORDS})\n"
    assert _nothing_new_outside(tmp_path)


def test_a_path_the_person_names_outside_the_project_is_followed(tmp_path, monkeypatch, capsys):
    """An absolute path outside the project, through a link of the person's own, and ../ are written as before"""
    project, outside = _layout(tmp_path)
    os.symlink(str(outside), tmp_path / "mine")
    monkeypatch.chdir(project)
    assert _write("one", str(tmp_path / "mine" / "r.md"), "report generated", project=project) is True
    assert _write("two", "../outside/s.md", "report generated", project=project) is True
    assert (outside / "r.md").read_text(encoding="utf-8") == "one"
    assert (outside / "s.md").read_text(encoding="utf-8") == "two"


def test_a_link_inside_the_project_to_another_place_inside_it_is_followed(tmp_path, monkeypatch, capsys):
    project, _ = _layout(tmp_path)
    (project / "real").mkdir()
    os.symlink("real", project / "docs")
    monkeypatch.chdir(project)
    assert _write("text", "docs/r.md", "report generated", project=project) is True
    assert (project / "real" / "r.md").read_text(encoding="utf-8") == "text"


def test_a_path_through_the_person_s_own_link_into_the_project_is_held_to_the_project_s_links(tmp_path, monkeypatch,
                                                                                               capsys):
    """Once the way enters the project, the project's links may not lead it out: a link of the person's own that
    points at the project directory takes the path into the project"""
    project, outside = _layout(tmp_path)
    os.symlink("../outside", project / "docs")
    os.symlink(str(project), tmp_path / "alias")
    monkeypatch.chdir(tmp_path)
    given = str(tmp_path / "alias" / "docs" / "r.md")
    assert _write("text", given, "report generated", project=project) is False
    assert capsys.readouterr().err == (f"error: cannot write the output file: {given} (the directory "
                                       f"{tmp_path / 'alias' / 'docs'} {OUTSIDE_WORDS})\n")
    assert _nothing_new_outside(tmp_path)


def test_the_open_never_follows_a_link_that_appears_after_the_check(tmp_path, monkeypatch, capsys):
    """The review's L2 (its mutant r05): the check finds no link, a link stands there at the open (the race), and the
    open with O_NOFOLLOW refuses it, so its target is never written"""
    from headrace import cli_output_file
    project, outside = _layout(tmp_path)
    os.symlink("../outside/victim.txt", project / "r.md")
    monkeypatch.chdir(project)
    monkeypatch.setattr(cli_output_file, "path_is_symlink", lambda path: False)
    assert _write("text", "r.md", "report generated", project=project) is False
    assert capsys.readouterr().err.startswith("error: cannot write the output file: r.md (")
    assert (outside / "victim.txt").read_text(encoding="utf-8") == "precious\n"


def test_a_link_at_the_output_is_replaced_when_its_directory_is_reached_through_a_link(tmp_path, monkeypatch, capsys):
    """The review's L2 (its mutant r06): the link at the file is replaced also under a linked directory"""
    project, outside = _layout(tmp_path)
    (project / "real").mkdir()
    os.symlink("real", project / "docs")
    os.symlink("../../outside/victim.txt", project / "real" / "r.md")
    monkeypatch.chdir(project)
    assert _write("text", "docs/r.md", "report generated", project=project) is True
    written = project / "real" / "r.md"
    assert not written.is_symlink() and written.read_text(encoding="utf-8") == "text"
    assert (outside / "victim.txt").read_text(encoding="utf-8") == "precious\n"


@pytest.mark.parametrize("argv", [["report", ".", "-o", "docs/r.md"], ["visualize", ".", "-o", "docs/r.md"]])
def test_report_and_visualize_hold_their_output_to_the_project(tmp_path, monkeypatch, capsys, argv):
    from headrace import cli
    project, _ = _layout(tmp_path)
    (project / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    os.symlink("../outside", project / "docs")
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    err = capsys.readouterr().err
    assert code != 0
    assert f"error: cannot write the output file: docs/r.md (the directory docs {OUTSIDE_WORDS})\n" in err
    assert _nothing_new_outside(tmp_path)


# --- After the second look of 2026-12-17 (its M1, L1, L3 and L4; the lead's rulings of that day) ---
# Both bases hold --output: a path under the project's root (the one found from the markers, alike for report and
# visualize) may not pass a linked directory that leads outside the root; a RELATIVE --output may not pass a linked
# directory, from the current directory down, that leads outside the current directory. An absolute path the person
# names outside both is followed as given.

HERE_WORDS = "leads outside the current directory"


def _marked(project):
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (project / "src").mkdir()
    (project / "src" / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")


@pytest.mark.parametrize("command", ["report", "visualize"])
@pytest.mark.parametrize("where, argv_tail, named", [
    ("", ["src", "-o", "docs/c.mmd"], "docs"),        # the look's probe: visualize of a subdirectory
    ("src", [".", "-o", "../docs/c.mmd"], "../docs"),  # run from a subdirectory: the root, not ".", holds it
])
def test_report_and_visualize_hold_their_output_to_the_same_project_root(tmp_path, monkeypatch, capsys, command,
                                                                          where, argv_tail, named):
    """The look's M1 (a), the lead's ruling by the designer's rule 3 ("Where two tools or outputs differ and the kind
    does not explain it, make them one"): visualize holds its output to the root report holds it to"""
    from headrace import cli
    project, _ = _layout(tmp_path)
    _marked(project)
    os.symlink("../outside", project / "docs")
    monkeypatch.chdir(project / where)
    monkeypatch.setattr(sys, "argv", ["headrace", command, *argv_tail])
    code = cli.main()
    err = capsys.readouterr().err
    assert code != 0
    assert f"(the directory {named} {OUTSIDE_WORDS})\n" in err, err
    assert _nothing_new_outside(tmp_path)


def test_a_relative_output_may_not_leave_the_current_directory_through_a_link(tmp_path, monkeypatch, capsys):
    """The look's M1 (b), the lead's ruling: a repository with a committed docs -> ../outside at its top and a
    sub-project svc; report svc -o docs/r.md run at the top is refused, the link named, nothing written outside"""
    from headrace import cli
    top, _ = _layout(tmp_path)
    os.symlink("../outside", top / "docs")
    (top / "svc").mkdir()
    _marked(top / "svc")
    monkeypatch.chdir(top)
    monkeypatch.setattr(sys, "argv", ["headrace", "report", "svc", "-o", "docs/r.md"])
    code = cli.main()
    err = capsys.readouterr().err
    assert code != 0
    assert f"error: cannot write the output file: docs/r.md (the directory docs {HERE_WORDS})\n" in err, err
    assert _nothing_new_outside(tmp_path)


def test_an_absolute_output_outside_both_is_followed_as_given(tmp_path, monkeypatch):
    """"A person who names an absolute path has made the choice that the walk cannot make for them" (the designer,
    2026-12-12): an absolute path outside the project and the current directory, through the person's own link"""
    project, outside = _layout(tmp_path)
    os.symlink(str(outside), tmp_path / "mine")
    monkeypatch.chdir(project)
    assert write_output("one", str(tmp_path / "mine" / "r.md"), "report generated", project=project) is True
    assert (outside / "r.md").read_text(encoding="utf-8") == "one"


def test_a_project_that_cannot_be_examined_refuses_the_write(tmp_path, monkeypatch, capsys):
    """The look's L4 (its mutant L08): in_project's promise, the project directory itself cannot be examined"""
    monkeypatch.chdir(tmp_path)
    assert write_output("text", "r.md", "report generated", project=tmp_path / "gone") is False
    assert capsys.readouterr().err.startswith("error: cannot write the output file: r.md (")
    assert not (tmp_path / "r.md").exists()


def test_a_link_put_back_after_it_was_removed_is_never_followed_without_o_nofollow(tmp_path, monkeypatch, capsys):
    """The look's L3, the lead's ruling: Windows has no O_NOFOLLOW. Where the output is newly made (a link removed, or
    nothing there) it is made exclusively (O_EXCL), so a link put back between the removal and the open makes the
    write fail instead of being followed. Simulated here without O_NOFOLLOW"""
    from headrace import cli_output_file
    project, outside = _layout(tmp_path)
    os.symlink("../outside/victim.txt", project / "r.md")
    monkeypatch.chdir(project)
    monkeypatch.delattr(os, "O_NOFOLLOW", raising=False)
    real_unlink = os.unlink

    def unlink_and_put_back(path, *args, **kwargs):
        real_unlink(path, *args, **kwargs)
        os.symlink("../outside/victim.txt", path)
    monkeypatch.setattr(cli_output_file.os, "unlink", unlink_and_put_back)
    assert write_output("text", "r.md", "report generated", project=project) is False
    assert capsys.readouterr().err.startswith("error: cannot write the output file: r.md (")
    assert (outside / "victim.txt").read_text(encoding="utf-8") == "precious\n"


def test_the_way_of_the_output_is_examined_in_linear_work(tmp_path, monkeypatch):
    """The look's L1: each directory on the way is looked at once; the real path is asked only for a link. Counted,
    not timed: a way of 60 plain directories asks realpath a bounded number of times, not once a directory"""
    from headrace import cli_output_file
    deep = tmp_path
    for _ in range(60):
        deep = deep / "d"
    deep.mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    asked = []
    real = os.path.realpath
    monkeypatch.setattr(cli_output_file.os.path, "realpath", lambda p, *a, **k: asked.append(p) or real(p, *a, **k))
    given = os.path.join(*(["d"] * 60), "r.md")
    assert write_output("text", given, "report generated", project=tmp_path) is True
    assert len(asked) <= 4, len(asked)


def test_an_absolute_output_under_the_current_directory_is_held_to_it(tmp_path, monkeypatch):
    """The short look's F5 and the lead's one rule (2026-12-18; it replaces the 12-17 test of an absolute path held to
    the root alone): an absolute path under the current directory but outside the project's root gets the verdict of
    its relative spelling, a link there that leads outside the current directory refused"""
    work, outside = tmp_path / "work", tmp_path / "outside"
    (work / "project").mkdir(parents=True)
    outside.mkdir()
    os.symlink("../outside", work / "docs")
    monkeypatch.chdir(work)
    assert write_output("one", str(work / "docs" / "r.md"), "report generated", project=work / "project") is False
    assert write_output("two", "docs/s.md", "report generated", project=work / "project") is False
    assert sorted(p.name for p in outside.iterdir()) == []


# --- After the short second look of 2026-12-18 (its F1 to F5 and mutant 05; the lead's rulings of that day) ---
# ONE rule: where each directory on the way lies, read as text (made absolute against the current directory, . and ..
# folded, no link followed), whatever the path's spelling, says what holds it: under the project's root, the root;
# otherwise under the current directory, the current directory. A linked directory on the way whose real place lies
# outside what holds it refuses the write, whatever the path goes on to name; a way that stays outside both is
# followed as given.

def _rule_layout(tmp_path):
    """tmp/outside (victim.txt); tmp/top (not a project) with docs -> ../outside; tmp/top/svc the project (marked),
    with tools/lnk -> ../src (a sibling inside), up -> .. (to top: outside the root, inside top),
    out -> ../../outside and far -> ../../far/a/b"""
    outside, top = tmp_path / "outside", tmp_path / "top"
    outside.mkdir()
    (outside / "victim.txt").write_text("precious\n", encoding="utf-8")
    svc = top / "svc"
    svc.mkdir(parents=True)
    _marked(svc)
    (svc / "tools").mkdir()
    os.symlink("../outside", top / "docs")
    os.symlink("../src", svc / "tools" / "lnk")
    os.symlink("..", svc / "up")
    os.symlink("../../outside", svc / "out")
    (tmp_path / "far" / "a" / "b").mkdir(parents=True)
    os.symlink("../../far/a/b", svc / "far")
    return top, svc, outside


# (where the command runs, relative to top; the output as given; the directory refused, as given, or None: written;
# the words of the base)
RULE_CASES = [
    ("", "docs/r.md", "docs", HERE_WORDS),                  # the monorepo: under the current directory, link out
    ("svc/tools", "lnk/r.md", None, None),                   # the look's F4: under the root, the link stays inside it
    ("", "svc/up/r.md", "svc/up", OUTSIDE_WORDS),            # under the root, out of it, though under the cwd
    ("svc", "out/r.md", "out", OUTSIDE_WORDS),               # under the root, out of both
    ("svc", "tools/lnk/../../r.md", "tools/lnk/../..", OUTSIDE_WORDS),  # the look's F2: .. after a link, as walked
    ("", "../outside/r.md", None, None),                     # outside both: followed as given
    # by its text outside both (the root's parent), but the way passes the project's link first, which takes the write
    # elsewhere: a linked directory of the project may not lead out of it on the way (the lead's (ii), 2026-12-18)
    ("svc", "far/../../report.md", "far", OUTSIDE_WORDS),
    # the same under the current directory: its link may not take a way out of it, whatever the path then names
    ("", "docs/../../x.md", "docs", HERE_WORDS),
    ("", "docs/../svc/r.md", "docs", HERE_WORDS),
]


@pytest.mark.parametrize("absolute", [False, True], ids=["relative", "absolute"])
@pytest.mark.parametrize("where, given, refused, words", RULE_CASES)
def test_the_base_is_where_the_output_lies_whatever_its_spelling(tmp_path, monkeypatch, capsys, where, given, refused,
                                                                 words, absolute):
    """The lead's rulings on the short look's F4 and F5 (2026-12-18): one verdict for both spellings of one file"""
    top, svc, outside = _rule_layout(tmp_path)
    here = top / where
    monkeypatch.chdir(here)
    spelled = os.path.join(str(here), given) if absolute else given
    written = write_output("text", spelled, "report generated", project=svc)
    err = capsys.readouterr().err
    if refused is None:
        assert written is True, err
        assert os.path.realpath(os.path.join(str(here), given)).startswith(str(tmp_path.resolve()))
    else:
        named = os.path.join(str(here), refused) if absolute else refused
        assert written is False
        assert err == f"error: cannot write the output file: {spelled} (the directory {named} {words})\n"
        assert sorted(p.name for p in outside.iterdir()) == ["victim.txt"]
        assert not (top / "r.md").exists() and not (tmp_path / "r.md").exists()
        assert not (tmp_path / "far" / "report.md").exists() and not (tmp_path / "far" / "a" / "report.md").exists()
        assert not (tmp_path.parent / "x.md").exists() and not (tmp_path / "svc").exists()


def test_an_absolute_output_is_written_when_the_current_directory_is_gone(tmp_path, monkeypatch, capsys):
    """The short look's F1: the current directory is asked for only where the rule needs it; one that no longer exists
    does not refuse an absolute path (then only the project's root can be a base)"""
    project, outside = _layout(tmp_path)
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    assert write_output("text", str(outside / "g.md"), "report generated", project=project) is True, \
        capsys.readouterr().err
    assert (outside / "g.md").read_text(encoding="utf-8") == "text"


def test_a_directory_with_the_project_s_inode_on_another_device_is_not_the_project(tmp_path, monkeypatch):
    """The short look's F3: the identity of a directory is its device and its inode together; a directory on another
    volume whose inode number equals the project's is another directory (simulated: os.stat of it gives the
    project's inode and another device)"""
    from headrace import git_state
    project, outside = _layout(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    os.symlink("../outside", other / "docs")
    real_stat, mine = os.stat, os.stat(project)

    def stat(place, *args, **kwargs):
        found = real_stat(place, *args, **kwargs)
        if os.path.normpath(str(place)) == str(other):
            values = list(found)
            values[1], values[2] = mine.st_ino, mine.st_dev + 1  # st_ino, st_dev
            return os.stat_result(values)
        return found
    monkeypatch.setattr(git_state.os, "stat", stat)
    monkeypatch.chdir(tmp_path / "far")
    assert write_output("text", str(other / "docs" / "r.md"), "report generated", project=project) is True
    assert (outside / "r.md").read_text(encoding="utf-8") == "text"


@pytest.mark.skipif(sys.platform == "win32", reason="modes (POSIX)")
def test_a_new_output_file_has_the_mode_of_any_new_file(tmp_path, monkeypatch):
    """The short look's mutant 05: a file made anew gets 0o666 less the umask, as before the line"""
    monkeypatch.chdir(tmp_path)
    mask = os.umask(0o022)
    os.umask(mask)
    assert write_output("text", "new.md", "report generated", project=tmp_path) is True
    assert (os.stat(tmp_path / "new.md").st_mode & 0o777) == (0o666 & ~mask)
