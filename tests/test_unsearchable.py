"""A `.headrace` directory that cannot be searched (item 1 of stream tail-5; invariant C of stream three-files). Asking
whether a file under it is there answers "cannot tell", which is the state "cannot be loaded" of the files it may
hold (announced; the designer's Q3 and reading 12): the commands that judge give the rules file's finding, which names
the directory, and nothing passes; the MCP server starts and says the state. Where a command needs another file under
it (sync status: .headrace/graph.json) it ends with a sentence that names the file and the directory and the system's
reason, and exit 2, instead of "internal error (PermissionError)". Run in a directory of pytest's own, restored
afterwards; skipped where the mode does not stop a search (as root)."""
import contextlib
import io
import json
import os
import stat
import sys

import pytest

from conformance.entry_calls import inside

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")


@pytest.fixture(params=[0, 0o644], ids=["mode-0", "mode-644"])
def project(request, tmp_path):
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("size:\n  max_file_lines: 400\n", encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text('{"enforcement": {"block_threshold": 10}}', encoding="utf-8")
    (root / ".headrace").chmod(request.param)
    try:
        try:
            os.stat(root / ".headrace" / "rules.yaml")
            pytest.skip("the mode does not stop a search here")
        except PermissionError:
            pass
        yield root
    finally:
        (root / ".headrace").chmod(stat.S_IRWXU)


def run(root, *argv):
    from headrace import cli as cli_module
    out, err = io.StringIO(), io.StringIO()
    saved = sys.argv
    sys.argv = ["headrace", *argv]
    try:
        with inside(root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_module.main()
    finally:
        sys.argv = saved
    return code, out.getvalue(), err.getvalue()


# The commands that judge (announced; invariant C of stream three-files, the designer's Q3 and reading 12): the files
# the directory may hold are in the state "cannot be loaded", so the rules file's finding names the directory and
# nothing passes; before, each stopped with the sentence and exit 2
JUDGES = [("check", "."), ("check", "src/a.py"), ("report",), ("rules", "check")]
# The commands that do not judge read the rules as for any other cause (a warning that names the directory); sync
# status, which needs .headrace/graph.json itself, still ends with the sentence
OTHERS = [("sync", "auto"), ("sync", "export"), ("visualize",)]
FINDING = ("the rules file .headrace/rules.yaml cannot be loaded (the directory .headrace cannot be searched (Permission "
           "denied))")
REASON = "the directory .headrace cannot be searched (Permission denied)"


@pytest.mark.parametrize("argv", JUDGES, ids=" ".join)
def test_a_command_that_judges_gives_the_finding(project, argv):
    code, out, err = run(project, *argv)
    # report exits 0 whatever it reports, as for every other cause of the finding
    assert code == (0 if argv == ("report",) else 1) and "internal error" not in err, out + err
    assert (FINDING if argv[0] != "rules" else REASON) in out + err, out + err


@pytest.mark.parametrize("argv", OTHERS, ids=" ".join)
def test_a_command_that_does_not_judge_reads_the_rules_as_for_another_cause(project, argv):
    code, out, err = run(project, *argv)
    # the exports refuse to write through .headrace: Headrace's own writers stop with exit 2 (the lead's ruling, round 2
    # of IT-2, L9); the rules are read as for another cause all the same
    assert (code == 2) == (argv[0] == "sync") and "internal error" not in err, out + err
    # sync auto reads the external graph first and stops at its place, as every reader of it does (IT-3 round 2)
    first = (f"error: cannot access path: .headrace/external-graph.json ({REASON})" if argv[:2] == ("sync", "auto")
             else "export failed: .headrace/graph.json (")
    assert first in out + err or argv[0] != "sync", out + err
    assert REASON in err, out + err


def test_sync_status_ends_with_a_sentence(project):
    code, out, err = run(project, "sync", "status")
    assert code == 2 and "internal error" not in err, out + err
    # the status's own places first, as on main, in both doors (IT-3's last look, M-1: round 2 had the command line
    # ask the external graph's place first)
    assert err.strip().splitlines()[-1] == f"error: .headrace/graph.json cannot be read: {REASON}", err


def test_the_mcp_server_starts_and_says_the_state(project):
    from conformance.entry_calls import instructions, tool
    said = instructions(project)
    assert "cannot be loaded" in said and "built-in default rules (no rules file was found)" not in said, said
    answer = tool(project, "check_file", {"file_path": "src/a.py"})
    assert answer["go_ahead"] is False and FINDING in json.dumps(answer), answer


# ---------- the sentence itself (the reviewer's mutants r-11, r-3, r-4) ----------

def test_the_outermost_directory_that_cannot_be_searched_is_named(tmp_path):
    from headrace.unsearchable import unsearchable_sentence
    (tmp_path / ".headrace" / "sub").mkdir(parents=True)
    (tmp_path / ".headrace").chmod(0)
    try:
        try:
            os.stat(tmp_path / ".headrace" / "sub")
            pytest.skip("the mode does not stop a search here")
        except PermissionError:
            pass
        error = PermissionError(13, "Permission denied", ".headrace/sub/x.json")
        assert unsearchable_sentence(error, tmp_path) == (
            ".headrace/sub/x.json cannot be read: the directory .headrace cannot be searched (Permission denied)")
    finally:
        (tmp_path / ".headrace").chmod(stat.S_IRWXU)


def test_a_file_refused_in_a_directory_that_can_be_searched_stays_an_internal_error(tmp_path):
    from headrace.unsearchable import built_or_refused, error_words, unsearchable_sentence
    (tmp_path / "x.json").write_text("{}", encoding="utf-8")
    (tmp_path / "x.json").chmod(0)
    try:
        try:
            (tmp_path / "x.json").read_text(encoding="utf-8")
            pytest.skip("the mode does not stop a read here")
        except PermissionError as refused:
            error = refused
        assert unsearchable_sentence(error, tmp_path) is None
        assert error_words(error, tmp_path) == "internal error (PermissionError): Permission denied"

        def build(_):
            raise error
        with pytest.raises(PermissionError):  # not the server's project error: no sentence names it
            built_or_refused(build, str(tmp_path), ValueError)
    finally:
        (tmp_path / "x.json").chmod(stat.S_IRUSR | stat.S_IWUSR)


def test_a_file_refused_below_a_directory_that_cannot_be_searched_is_the_refusal_with_the_sentence(tmp_path):
    """MU-2 (a): the positive twin of the test above. built_or_refused (the MCP server's start) turns a PermissionError
    that unsearchable_sentence names, a file below a directory that cannot be searched, into the refusal holding that
    sentence (the server then ends with it and exit 2), never the error re-raised (tail-5's mutant 08)"""
    from headrace.unsearchable import built_or_refused, unsearchable_sentence
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "x.json").write_text("{}", encoding="utf-8")
    (tmp_path / ".headrace").chmod(0)
    try:
        try:
            (tmp_path / ".headrace" / "x.json").read_text(encoding="utf-8")
            pytest.skip("the mode does not stop a read here")
        except PermissionError as refused:
            error = refused

        def build(_):
            raise error
        with pytest.raises(ValueError) as raised:
            built_or_refused(build, str(tmp_path), ValueError)
        assert str(raised.value) == unsearchable_sentence(error, str(tmp_path)) == (
            ".headrace/x.json cannot be read: the directory .headrace cannot be searched (Permission denied)")
        assert raised.value.__cause__ is error
    finally:
        (tmp_path / ".headrace").chmod(stat.S_IRWXU)


# ---------- the last handler cannot raise (the lead's ruling on H1 of the review) ----------

def run_from_a_removed_directory(tmp_path, monkeypatch, *argv):
    """(exit code, standard error) of headrace argv run from a current directory that has been removed"""
    from headrace import cli as cli_module
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    err = io.StringIO()
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        code = cli_module.main()
    return code, err.getvalue()


def test_a_headrace_that_cannot_be_searched_from_a_removed_directory_ends_with_one_line(project, monkeypatch, tmp_path):
    """From a removed directory an absolute path is checked as from anywhere (IT-1: where am I is asked of
    unsearchable.here, which a project named absolutely does not need): the files of .headrace cannot be loaded, so the
    check does not pass (invariant C), and no line is an internal error or a traceback"""
    code, err = run_from_a_removed_directory(tmp_path, monkeypatch, "check", str(project))
    assert code == 1 and "internal error" not in err and "Traceback" not in err, err


def test_an_internal_error_from_a_removed_directory_ends_with_one_line(monkeypatch, tmp_path):
    from headrace import cli as cli_module

    def broken(args):
        raise RuntimeError("injected")
    monkeypatch.setattr(cli_module, "cmd_check", broken)
    code, err = run_from_a_removed_directory(tmp_path, monkeypatch, "check", ".")
    assert (code, err) == (2, "error: internal error (RuntimeError): injected\n"), err


def test_the_server_started_from_a_removed_directory_ends_with_one_line(monkeypatch, tmp_path, caplog):
    """Found by the search of H1's ruling (main the same): the start's own os.getcwd()"""
    from headrace import mcp_server
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    monkeypatch.delenv("HEADRACE_PROJECT", raising=False)
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(mcp_server, "real_stdout", None)
    with pytest.raises(SystemExit) as stopped:
        mcp_server.main()
    assert stopped.value.code == 2
    assert "the current directory cannot be found" in [record.getMessage() for record in caplog.records][-1]


def test_the_instructions_name_a_relative_project_after_its_directory_was_removed(monkeypatch, tmp_path):
    """Found by the same search: the handler of the instructions names the project with os.path.abspath"""
    from headrace.mcp_sections import project_named
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    assert project_named(".") == "this project ('.')"


def test_a_refused_file_from_a_removed_directory_gets_the_internal_error_line(monkeypatch, tmp_path):
    """The sentence reads the current directory only for a refused file: from a removed one it answers None"""
    from headrace.unsearchable import error_words, unsearchable_sentence
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    error = PermissionError(13, "Permission denied", ".headrace/enforcement.json")
    assert unsearchable_sentence(error) is None
    assert error_words(error) == "internal error (PermissionError): Permission denied"


# ---------- "is it there": one function, three answers, for every reader (IT-1 of the queue; invariant C) ----------

def test_is_it_there_answers_yes_no_and_cannot_tell(tmp_path):
    from headrace.unsearchable import ABSENT, CANNOT_TELL, PRESENT, presence
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "f.txt").write_text("x", encoding="utf-8")
    os.symlink("nowhere", tmp_path / "d" / "dangling")
    assert presence(tmp_path / "d" / "f.txt").answer == PRESENT
    assert presence(tmp_path / "d" / "dangling").answer == PRESENT  # a link that leads nowhere is there
    assert presence(tmp_path / "d" / "none").answer == ABSENT
    assert presence(tmp_path / "d" / "f.txt" / "below").answer == ABSENT  # under a file: nothing there
    (tmp_path / "d").chmod(0)
    try:
        try:
            os.stat(tmp_path / "d" / "f.txt")
            pytest.skip("the mode does not stop a search here")
        except PermissionError:
            pass
        told = presence(tmp_path / "d" / "f.txt", tmp_path)
        assert told == (CANNOT_TELL, "the directory d cannot be searched (Permission denied)", True), told  # its cause
    finally:
        (tmp_path / "d").chmod(stat.S_IRWXU)


def test_a_relative_path_from_a_removed_current_directory_cannot_be_told(tmp_path, monkeypatch):
    from headrace.unsearchable import CANNOT_TELL, presence
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    told = presence(".headrace/rules.yaml")
    assert told.answer == CANNOT_TELL and told.reason.startswith("the current directory cannot be found"), told


# ---------- "can this directory be listed": one function, three answers (L1 of the second look, class A) ----------

LISTING_SHAPES = {"loop": "cannot tell", "dangling": "cannot tell", "file": "absent", "mode-0": "cannot tell",
                  "mode-111": "cannot tell", "mode-644": "there", "directory": "there"}


def _shape(root, shape):
    target = root / ".headrace"
    if shape == "loop":
        os.symlink(".headrace", target)
    elif shape == "dangling":
        os.symlink("nowhere", target)
    elif shape == "file":
        target.write_text("x", encoding="utf-8")
    else:
        target.mkdir()
        (target / "rules.go.yaml").write_text("size: {}\n", encoding="utf-8")
        if shape.startswith("mode-"):
            target.chmod(int(shape[5:], 8))
    return target


@pytest.mark.parametrize("shape", list(LISTING_SHAPES))
def test_the_readers_of_a_listing_agree(tmp_path, shape):
    from headrace.checkers.path_globs import names_nothing
    from headrace.config_files import rules_files
    from headrace.config_loaded_files import ABSENT as GONE, LOADS, UNLOADABLE
    from headrace.mcp_retry import LISTING, _state
    from headrace.unsearchable import listing
    root = tmp_path / "p"
    root.mkdir()
    target = _shape(root, shape)
    try:
        if shape in ("mode-0", "mode-111") and os.access(target, os.R_OK):
            pytest.skip("a root user lists every directory")
        told = listing(target, root)
        unlisted = rules_files(None, str(root)).unlisted
        state = _state(str(target), LISTING, str(root)).state
        named = names_nothing(".headrace/elsewhere/**", root)  # a glob of the rules file whose walk lists .headrace
    finally:
        if target.is_dir() and not target.is_symlink():
            target.chmod(stat.S_IRWXU)
    assert told.answer == LISTING_SHAPES[shape], told
    assert (unlisted is not None) == (told.answer == "cannot tell"), unlisted
    assert state == {"there": LOADS, "absent": GONE, "cannot tell": UNLOADABLE}[told.answer], state
    # rules check's "names nothing" (checkers.path_globs.names_nothing): not judged when it cannot be told
    assert (named is None) == (told.answer == "cannot tell"), named
    if told.answer == "cannot tell":
        # a directory that cannot be listed names it; a link in its place that leads nowhere or loops says so (the
        # lead's ruling of 2026-12-02 06:10: whether its files are there cannot be told)
        assert told.reason == unlisted and told.reason.startswith("the directory .headrace "), told
