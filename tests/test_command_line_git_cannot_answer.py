"""The command line's own reads of git while git cannot answer (ledger row N-230, the cells P1 to P4 of its line): the list of
changed files and the root of the repository for pre-commit, the staged content, and the calls that choose the files of
check --base. A failure is said with its reason and refuses; it is never "no file was checked", never a file's missing
`git add`, never "make sure this runs in a Git repository" of a repository that is there. Real repositories, real states
of git, and a git that fails in one call (git_that_fails). The renames of baseline --update are in
tests/test_baseline_moves_git_cannot_answer.py."""
import os
import sys

import pytest

from headrace import cli, cli_git

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)
from cycle_projects import write
from git_that_fails import (ALL_BUT_THE_LAST_LINE, CONTENTS, CUT, FAILS, KILLED, NOTHING, SIZES, WORDS, git_that_fails,
                            git_without_its_interpreter, hangs, harm, posix_only, still_running)

pytestmark = posix_only
CHANGED, STAGED = "error: cannot get the changed files", "error: cannot read the staged content"
NOT_A_REPOSITORY = CHANGED + "; make sure this runs in a Git repository"
TOP, LIST, ENTRIES = "--show-toplevel ", " --name-only ", " --cached --raw "
REVISION, OTHERS, GONE = "--end-of-options HEAD ", " --others ", " --diff-filter=D "
PEELED = "^{commit} "  # the second question on the revision, of the id that the first one gave
SINCE = " --diff-filter=ACMRT "
LIMIT = "git failed: it did not answer within 3 seconds"
BAD, GOOD = "import requests\n", "X = 1\n"
SAID = "no file may import the package 'requests'"
RULES = "language: python\nforbidden_packages: [requests]\ntest_presence:\n  enabled: false\n"
NO_TOP = "git's answer on the root of the repository is cut short"
FAILURES = pytest.mark.parametrize("action, reason", [(FAILS, f"git failed: {WORDS}"),
                                                      (KILLED, "git failed: it was ended by signal 9")],
                                   ids=["128", "a signal"])
forms = pytest.mark.parametrize("form", [("--staged",), ()], ids=["staged", "tree"])


@pytest.fixture
def repo(tmp_path, git_env):  # noqa: F811
    """a.py and b.py are staged with an import the rules refuse, and a.py differs on disk once more"""
    root = tmp_path / "repo"
    write(root, {".headrace/rules.yaml": RULES, "a.py": GOOD, "b.py": GOOD, "sub/c.py": GOOD})
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    write(root, {"a.py": BAD, "b.py": BAD})
    git(root, "add", "-A")
    write(root, {"a.py": BAD + "Y = 1\n"})
    return root


def _run(monkeypatch, capsys, where, *argv):
    """(exit code, standard output, standard error without the log's lines)"""
    monkeypatch.chdir(where)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    said = capsys.readouterr()
    return code, said.out, "\n".join(line for line in said.err.splitlines() if "[headrace]" not in line)


def _refused(monkeypatch, capsys, where, line, *argv, code=1):
    """The command is its one error line: nothing on standard output, no finding, no advice that is not true"""
    assert _run(monkeypatch, capsys, where, *argv) == (code, "", line)


def test_the_control(repo, monkeypatch, capsys):
    for form in (("--staged",), ()):
        code, out, err = _run(monkeypatch, capsys, repo, "pre-commit", *form)
        assert code == 1 and SAID in out and err == "", out
    code, out, err = _run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")
    assert code == 1 and SAID in out and err == "", out


# ---------- P1: the list of changed files ----------

@forms
@FAILURES
@pytest.mark.parametrize("call", [TOP, LIST], ids=["the root", "the list"])
def test_a_list_git_does_not_give_is_said_with_its_reason(repo, tmp_path, monkeypatch, capsys, form, action, reason, call):
    git_that_fails(monkeypatch, tmp_path / "bin", {call: action})
    _refused(monkeypatch, capsys, repo, f"{CHANGED}: {reason}", "pre-commit", *form)


@forms
def test_a_refused_owner_is_said_as_git_says_it(repo, monkeypatch, capsys, form):
    """git's diff says "unknown option `cached'" there: the root is asked first, and the list then not at all"""
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    code, out, err = _run(monkeypatch, capsys, repo, "pre-commit", *form)
    assert code == 1 and out == "", out
    assert err.startswith(f"{CHANGED}: git failed: fatal: detected dubious ownership in repository at "), err


@forms
@pytest.mark.parametrize("harmed, words", [
    ("a bad config", "fatal: bad config line "), ("packed-refs of no form", "fatal: "), ("a damaged index", "fatal: ")])
def test_a_repository_that_is_there_and_harmed_is_said_so(repo, monkeypatch, capsys, form, harmed, words):
    if harmed == "a bad config":
        (repo / ".git" / "config").write_text("[core\n", encoding="utf-8")
    elif harmed == "a damaged index":
        (repo / ".git" / "index").write_bytes(b"DIRC")
    else:
        git(repo, "pack-refs", "--all")
        (repo / ".git" / "packed-refs").write_bytes(b"garbage\n")
    code, out, err = _run(monkeypatch, capsys, repo, "pre-commit", *form)
    assert code == 1 and out == "" and err.startswith(f"{CHANGED}: git failed: {words}"), (out, err)
    assert "\n" not in err


@forms
def test_the_states_without_a_repository_keep_their_line(repo, tmp_path, monkeypatch, capsys, form):
    """No repository, and one git cannot use (row N-408), are told as before"""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    plain = tmp_path / "plain"
    plain.mkdir()
    _refused(monkeypatch, capsys, plain, NOT_A_REPOSITORY, "pre-commit", *form)
    (repo / ".git" / "HEAD").unlink()
    _refused(monkeypatch, capsys, repo, NOT_A_REPOSITORY, "pre-commit", *form)


@forms
@pytest.mark.parametrize("call, action, reason", [
    (TOP, NOTHING, NO_TOP), (TOP, "printf /no; exit 0", NO_TOP),
    (LIST, CUT, "git's list of the changed files is cut short")], ids=["no root", "a part of the root", "a cut name"])
def test_a_short_answer_is_said_and_no_part_of_a_name_is_read(repo, tmp_path, monkeypatch, capsys, form, call, action,
                                                              reason):
    git_that_fails(monkeypatch, tmp_path / "bin", {call: action})
    _refused(monkeypatch, capsys, repo, f"{CHANGED}: {reason}", "pre-commit", *form)


@pytest.mark.parametrize("call, line", [(TOP, CHANGED), (LIST, CHANGED), (ENTRIES, STAGED), (SIZES, STAGED),
                                        (CONTENTS, STAGED)],
                         ids=["the root", "the list", "the entries", "the sizes", "the contents"])
def test_the_limit_binds_each_read_of_pre_commit_and_no_child_is_left(repo, tmp_path, monkeypatch, capsys, call, line):
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "3")
    git_that_fails(monkeypatch, tmp_path / "bin", {call: hangs(tmp_path / "pids")})
    _refused(monkeypatch, capsys, repo, f"{line}: {LIMIT}", "pre-commit", "--staged")
    assert still_running(tmp_path / "pids") == []


# ---------- P2: the root of the repository, asked once more after the list ----------

def _once(tmp_path, then):
    """The first call is answered, and each later one does `then`"""
    seen = tmp_path / "seen"
    return f'if [ -e "{seen}" ]; then {then}; fi; : > "{seen}"; exec "$real" "$@"'


@forms
@pytest.mark.parametrize("then, reason", [(FAILS, f"git failed: {WORDS}"), (NOTHING, NO_TOP)], ids=["128", "nothing"])
def test_the_current_directory_is_never_taken_for_the_root(repo, tmp_path, monkeypatch, capsys, form, then, reason):
    """From a subdirectory the run ended "check passed", 0, with no source file found"""
    git_that_fails(monkeypatch, tmp_path / "bin", {TOP: _once(tmp_path, then)})
    _refused(monkeypatch, capsys, repo / "sub", f"{CHANGED}: {reason}", "pre-commit", *form)


# ---------- P3: the staged content ----------

@FAILURES
@pytest.mark.parametrize("call", [ENTRIES, SIZES, CONTENTS], ids=["the entries", "the sizes", "the contents"])
def test_a_staged_read_that_fails_is_one_line_and_no_finding(repo, tmp_path, monkeypatch, capsys, action, reason, call):
    """The designer's words on it: "One error line with git's words and exit 1", since a false reason (that the file is not
    added) is the other face of a silence"""
    git_that_fails(monkeypatch, tmp_path / "bin", {call: action})
    _refused(monkeypatch, capsys, repo, f"{STAGED}: {reason}", "pre-commit", "--staged")


@pytest.mark.parametrize("call, action, reason", [
    (ENTRIES, NOTHING, "git's list of the staged files does not hold a.py"),
    (ENTRIES, CUT, "git's list of the staged files is cut short"),
    (SIZES, NOTHING, "git did not give every content it was asked for"),
    (SIZES, ALL_BUT_THE_LAST_LINE, "git did not give every content it was asked for"),
    (CONTENTS, NOTHING, "git did not give every content it was asked for"),
    (CONTENTS, CUT, "git did not give every content it was asked for")],
    ids=["no entry", "a cut entry", "no size", "a size too few", "no content", "a cut content"])
def test_a_short_staged_read_is_the_same_line(repo, tmp_path, monkeypatch, capsys, call, action, reason):
    write(repo, {"b.py": BAD + "Z = 1\n"})  # two contents, so that one can be missing among them
    git(repo, "add", "b.py")
    git_that_fails(monkeypatch, tmp_path / "bin", {call: action})
    _refused(monkeypatch, capsys, repo, f"{STAGED}: {reason}", "pre-commit", "--staged")


@pytest.mark.parametrize("how", ["removed", "overwritten", "emptied"])
def test_one_lost_content_is_that_file_s_finding_and_the_others_are_checked(repo, monkeypatch, capsys, how):
    """git answered without it: the finding of main stays, and so does the check of every other staged file"""
    write(repo, {"b.py": BAD + "Z = 1\n"})
    git(repo, "add", "b.py")
    harm(repo, git(repo, "rev-parse", ":a.py").strip(), how)
    code, out, err = _run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == 1 and "cannot read the staged content: a.py" in out and "b.py: 1 error" in out, out
    assert SAID in out and "cannot read the staged content: b.py" not in out and STAGED not in err, out


def test_a_content_cut_in_half_has_git_s_words(repo, monkeypatch, capsys):
    write(repo, {"a.py": "".join(f"X{n} = {n}\n" for n in range(200))})
    git(repo, "add", "a.py")
    harm(repo, git(repo, "rev-parse", ":a.py").strip(), "cut in half")
    code, out, err = _run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == 1 and out == "" and err.startswith(f"{STAGED}: git failed: "), (out, err)


def test_a_partial_clone_whose_origin_is_gone_has_git_s_words(repo, tmp_path, monkeypatch, capsys):
    """No damage: the index names a content the clone never fetched (git restore of an older state, origin gone)"""
    write(repo, {"a.py": BAD + "OLD = 1\n"})
    git(repo, "commit", "-q", "-a", "-m", "an older state")
    write(repo, {"a.py": BAD + "Y = 1\n"})
    git(repo, "commit", "-q", "-a", "-m", "second")
    (tmp_path / "empty.gitconfig").write_text("[uploadpack]\n\tallowFilter = true\n\tallowAnySHA1InWant = true\n",
                                              encoding="utf-8")
    git(tmp_path, "clone", "-q", "--no-local", "--filter=blob:none", f"file://{repo}", str(tmp_path / "clone"))
    repo.rename(tmp_path / "moved")
    clone = tmp_path / "clone"
    old = git(clone, "rev-parse", "HEAD~1:a.py").strip()
    git(clone, "update-index", "--cacheinfo", f"100644,{old},a.py")
    code, out, err = _run(monkeypatch, capsys, clone, "pre-commit", "--staged")
    assert code == 1 and out == "" and err.startswith(f"{STAGED}: git failed: "), (out, err)


def test_the_reader_says_which_objects_are_missing_and_which_were_not_answered(repo, tmp_path, monkeypatch):
    """One reading of cat-file, whose callers decide: the staged read takes a missing one for that file's finding, the
    comparison of cycles takes either for a step that did not run"""
    names = [git(repo, "rev-parse", f":{name}").strip() for name in ("a.py", "sub/c.py")]
    harm(repo, names[0], "removed")
    assert cli_git.read_objects(repo, names, cap=1000) == {names[1]: GOOD.encode()}
    lost = cli_git.objects_of_step(repo, names, cap=1000)
    assert lost.held == {} and lost.missing == {names[0]} and lost.short == frozenset() and lost.not_given == {names[0]}


# ---------- P4: the calls that choose the files of check --base ----------

@FAILURES
@pytest.mark.parametrize("call", [TOP, REVISION, PEELED, SINCE, OTHERS, GONE],
                         ids=["the root", "the revision", "its commit", "the changed", "the untracked", "the deleted"])
def test_check_base_says_each_failure_and_ends_with_2(repo, tmp_path, monkeypatch, capsys, action, reason, call):
    git_that_fails(monkeypatch, tmp_path / "bin", {call: action})
    _refused(monkeypatch, capsys, repo, f"error: {reason}", "check", ".", "--base", "HEAD", code=2)


@pytest.mark.parametrize("call", [TOP, REVISION, PEELED, SINCE, OTHERS, GONE],
                         ids=["the root", "the revision", "its commit", "the changed", "the untracked", "the deleted"])
def test_check_base_names_the_limit(repo, tmp_path, monkeypatch, capsys, call):
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "3")
    git_that_fails(monkeypatch, tmp_path / "bin", {call: hangs(tmp_path / "pids")})
    _refused(monkeypatch, capsys, repo, f"error: {LIMIT}", "check", ".", "--base", "HEAD", code=2)
    assert still_running(tmp_path / "pids") == []


@pytest.mark.parametrize("call, action, reason", [
    (TOP, NOTHING, NO_TOP), (REVISION, NOTHING, "git's answer on the revision HEAD is cut short"),
    (PEELED, NOTHING, "git's answer on the revision HEAD is cut short"),
    (SINCE, CUT, "git's list of the changed files is cut short"),
    (OTHERS, "printf new.p; exit 0", "git's list of the untracked files is cut short"),
    (GONE, "printf gone.p; exit 0", "git's list of the deleted files is cut short")],
    ids=["no root", "no commit", "no commit of it", "a cut name", "a cut untracked name", "a cut deleted name"])
def test_check_base_reads_no_part_of_an_answer(repo, tmp_path, monkeypatch, capsys, call, action, reason):
    git_that_fails(monkeypatch, tmp_path / "bin", {call: action})
    _refused(monkeypatch, capsys, repo, f"error: {reason}", "check", ".", "--base", "HEAD", code=2)


# ---------- a git that is there and whose interpreter is gone ----------

@forms
def test_a_git_whose_interpreter_is_gone_is_not_a_git_that_is_not_there(repo, tmp_path, monkeypatch, capsys, form):
    """The system says "not found" of both; "the git command was not found" was the false reason. Without a git program the
    line stays: tests/test_pre_commit_without_git.py"""
    git_without_its_interpreter(monkeypatch, tmp_path / "bin")
    _refused(monkeypatch, capsys, repo, "error: cannot start git: No such file or directory", "pre-commit", *form)


def test_check_base_says_it_too(repo, tmp_path, monkeypatch, capsys):
    """Without a git program the line stays: tests/test_cli_base.py"""
    git_without_its_interpreter(monkeypatch, tmp_path / "bin")
    _refused(monkeypatch, capsys, repo, "error: cannot start git: No such file or directory", "check", ".", "--base", "HEAD",
             code=2)


# ---------- the root as git gives it ----------

@pytest.mark.parametrize("name", ["repo ", " repo ", "repo\t"])
def test_a_repository_whose_name_ends_with_a_blank_is_checked(repo, monkeypatch, capsys, name):
    """Its blanks were taken off, and git was asked at a place that is not there"""
    place = repo.parent / "in" / name
    place.parent.mkdir()
    repo.rename(place)
    for argv in (("pre-commit", "--staged"), ("pre-commit",), ("check", ".", "--base", "HEAD")):
        code, out, err = _run(monkeypatch, capsys, place, *argv)
        assert code == 1 and SAID in out and err == "", (argv, out, err)


def test_no_name_of_this_file_hides_a_call_that_was_never_made(repo, tmp_path, monkeypatch, capsys):
    """Each text above is of a call the commands make: git writes the arguments of every call to a file"""
    log = tmp_path / "calls"
    git_that_fails(monkeypatch, tmp_path / "bin", {" ": f'echo " $* " >> "{log}"; exec "$real" "$@"'})
    _run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    staged = log.read_text(encoding="utf-8")
    log.unlink()
    _run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")
    base = log.read_text(encoding="utf-8")
    assert [text for text in (TOP, LIST, ENTRIES, SIZES, CONTENTS) if text not in staged] == []
    assert [text for text in (TOP, REVISION, PEELED, SINCE, OTHERS, GONE) if text not in base] == []
    assert os.path.exists(log)
