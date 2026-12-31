"""The commit-time dependency_cycle step while git cannot answer (ledger rows N-93 and N-230): in the call for the commit of
HEAD, in the calls that name the files, in those that give their contents, and where git answers with exit status 0 and
less than it was asked for. The step is the only judge of new cycles at a commit, so each of these is the one finding of a
step that did not run, never "no commit to compare with", never "closes a circular dependency", and never a pass. Real
repositories, real lost objects, and a git that fails in one call (git_that_fails). What the step says of it, and where, is
in tests/test_commit_step_not_run.py."""
import os
import shutil
import subprocess
import sys

import pytest

from headrace import cli, cli_cycles, cli_git_revision

from cycle_commits import cycle_lines, committed, git, git_env, run  # noqa: F401  (git_env: a fixture)
from cycle_projects import path, project, source, write
from git_that_fails import (CHECKOUT, CONTENTS, CUT, DIFF, FAILS, FIRST_LINE, HEAD, KILLED, LINKS, NAME, NO_TOOLS,
                            NOTHING, ONE, PLACE, READ_TREE, SIZES, SYMBOLIC, TRACKED, UNTRACKED, WORDS, WORK,
                            git_that_fails, hangs, harm, posix_only, still_running)
from test_commit_step_not_run import (BASE_LINE, BASE_RETRY, COMMIT_LINE, COMMIT_RETRY, _break_git,
                                      _js_with_a_changed_build_file)

pytestmark = posix_only
NO_COMMIT = "dependency cycles (no commit to compare with)"
NO_HEAD = "git cannot give the commit HEAD names"
ALPHA, BETA, GAMMA = (path("python", name) for name in ("alpha", "beta", "gamma"))
LIMIT = "it did not answer within 3 seconds"


def _on(road, monkeypatch, capsys, repo):
    """(exit code, standard output) of one road over the repository as it stands"""
    argv = {"staged": ("pre-commit", "--staged"), "tree": ("pre-commit",), "base": ("check", ".", "--base", "HEAD")}
    return run(monkeypatch, capsys, repo, *argv[road])


def _did_not_run(outcome, road, reason, since="HEAD"):
    """The one finding with its reason and retry, its line under Skipped, no circle named, exit 1"""
    code, out = outcome
    line, retry = (BASE_LINE.replace("HEAD", since), BASE_RETRY) if road == "base" else (COMMIT_LINE, COMMIT_RETRY)
    said = [each.strip() for each in out.splitlines() if "did not run" in each]
    assert len([each for each in said if line + reason in each and retry in each]) == 1, out
    assert [each for each in said if retry not in each and each.startswith("Skipped: ")] != [], out
    assert NO_COMMIT not in out and cycle_lines(out) == [] and code == 1, out


def _closing(tmp_path):
    """alpha depends on beta now, and beta on alpha in HEAD: the commit closes a circle. The change is staged, with one more
    on disk, so that every road has a file to check"""
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"], "gamma": []})
    write(repo, {ALPHA: source("python", "alpha", ["beta"])})
    git(repo, "add", "-A")
    write(repo, {ALPHA: source("python", "alpha", ["beta"], extra="LATER = 1\n")})
    return repo


def _old_circle(tmp_path):
    """The circle of alpha and beta is in HEAD, and the change adds a line, staged and on disk alike: a valid commit"""
    repo = committed(tmp_path / "repo", "python", {"alpha": ["beta"], "beta": ["alpha"]})
    write(repo, {ALPHA: source("python", "alpha", ["beta"], extra="ADDED = 1\n")})
    git(repo, "add", "-A")
    return repo


# ---------- S4, S6: the commit of HEAD ----------

@pytest.mark.parametrize("road", ["staged", "tree"])
@pytest.mark.parametrize("action, reason", [
    (FAILS, f"git failed: {WORDS}"), (KILLED, "git failed: it was ended by signal 9"), (ONE, NO_HEAD), (NOTHING, NO_HEAD),
    ("printf abc; exit 0", NO_HEAD)], ids=["128", "a signal", "1", "nothing", "a part"])
def test_a_git_that_fails_for_the_commit_of_head_is_no_first_commit(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                    road, action, reason):
    repo = _closing(tmp_path)
    git_that_fails(monkeypatch, tmp_path / "bin", {HEAD: action})
    _did_not_run(_on(road, monkeypatch, capsys, repo), road, reason)


@pytest.mark.parametrize("cases, reason", [
    ({HEAD: NO_TOOLS, NAME: NO_TOOLS, SYMBOLIC: NO_TOOLS}, NO_HEAD),
    ({HEAD: ONE, NAME: KILLED}, "git failed: it was ended by signal 9"),
    ({HEAD: ONE, NAME: ONE, SYMBOLIC: NOTHING}, NO_HEAD),
    ({HEAD: ONE, NAME: ONE, SYMBOLIC: "printf refs/heads/ma; exit 0"}, NO_HEAD),
    ({HEAD: ONE, NAME: ONE, " reflog exists ": FAILS}, NO_HEAD),
], ids=["no developer tools", "the second question fails", "no name", "a part of a name", "the fourth question fails"])
def test_only_the_four_answers_of_a_first_commit_say_so(tmp_path, git_env, monkeypatch, capsys, cases, reason):  # noqa: F811
    repo = _closing(tmp_path)
    git_that_fails(monkeypatch, tmp_path / "bin", cases)
    _did_not_run(_on("staged", monkeypatch, capsys, repo), "staged", reason)


@pytest.mark.parametrize("road", ["staged", "tree"])
def test_a_git_that_cannot_be_started_for_head_alone_keeps_the_other_findings(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                              capsys, road):
    """It ended the command with exit status 2 and dropped them (the designer's answer 8, against reading (c))"""
    repo = _closing(tmp_path)
    write(repo, {ALPHA: source("python", "alpha", ["beta"], extra="def badName():\n    return 1\n")})
    if road == "staged":
        git(repo, "add", "-A")
    made = _break_git(monkeypatch, lambda args: "HEAD^{commit}" in args, PermissionError(13, "Permission denied"))
    code, out = _on(road, monkeypatch, capsys, repo)
    _did_not_run((code, out), road, "Permission denied")
    assert made and "badName" in out


def _branch(repo):
    return git(repo, "symbolic-ref", "HEAD").strip()


def _head_object(how):
    return lambda repo: harm(repo, git(repo, "rev-parse", "HEAD").strip(), how)


def _write_branch(content):
    return lambda repo: (repo / ".git" / _branch(repo)).write_bytes(content)


def _a_damaged_reftable(repo):
    try:
        git(repo, "refs", "migrate", "--ref-format=reftable")
    except subprocess.CalledProcessError:
        pytest.skip("this git has no reftable")
    for table in (repo / ".git" / "reftable").glob("*.ref"):
        table.chmod(0o644)
        table.write_bytes(b"not a table\n")


LOST_HEADS = {
    "its object removed": _head_object("removed"),
    "its object emptied": _head_object("emptied"),
    "an id of no object": lambda repo: (repo / ".git" / "HEAD").write_text("1" * 40 + "\n", encoding="utf-8"),
    "the branch names a tree": lambda repo: _write_branch(git(repo, "rev-parse", "HEAD^{tree}").encode())(repo),
    "the branch's file empty": _write_branch(b""),
    "the branch's file of no form": _write_branch(b"garbage\n"),
    "the branch's file of NUL bytes": _write_branch(b"\0" * 41),
    "a damaged reftable": _a_damaged_reftable,
}


@pytest.mark.parametrize("road", ["staged", "tree"])
@pytest.mark.parametrize("state", LOST_HEADS)
def test_a_lost_commit_or_branch_of_head_is_no_first_commit(tmp_path, git_env, monkeypatch, capsys, road, state):  # noqa: F811
    """Real states: git ends the question for the commit with 1, as before a first commit. A branch whose file is gone is in
    tests/test_commit_step_unborn_branch.py"""
    repo = _closing(tmp_path)
    LOST_HEADS[state](repo)
    _did_not_run(_on(road, monkeypatch, capsys, repo), road, NO_HEAD)


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="a mode that locks the owner out")
@pytest.mark.parametrize("road", ["staged", "tree"])
@pytest.mark.parametrize("place", ["the branch's file", "refs/heads"])
def test_a_branch_that_cannot_be_read_is_no_first_commit(tmp_path, git_env, monkeypatch, capsys, road, place):  # noqa: F811
    repo = _closing(tmp_path)
    locked = repo / ".git" / (_branch(repo) if place == "the branch's file" else "refs/heads")
    mode = locked.stat().st_mode
    locked.chmod(0)
    try:
        _did_not_run(_on(road, monkeypatch, capsys, repo), road, NO_HEAD)
    finally:
        locked.chmod(mode)


@pytest.mark.parametrize("road", ["staged", "tree"])
@pytest.mark.parametrize("state", ["of no form", "cut in its last line", "of mode 000"])
@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="a mode that locks the owner out")
def test_packed_refs_git_cannot_read_end_the_command_before_the_step(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                     state, road):
    """git ends every question there with 128, that for the list of changed files too: one error line and exit status 1"""
    repo = _closing(tmp_path)
    git(repo, "pack-refs", "--all")
    packed = repo / ".git" / "packed-refs"
    mode = packed.stat().st_mode
    if state == "of mode 000":
        packed.chmod(0)
    else:
        packed.write_bytes(b"garbage\n" if state == "of no form" else packed.read_bytes()[:-6])
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys, "argv", ["headrace", "pre-commit", *(["--staged"] if road == "staged" else [])])
    try:
        code, said = cli.main(), capsys.readouterr()
        assert (code, said.out) == (1, "") and said.err.startswith("error: cannot get the changed files: git failed: fatal: ")
    finally:
        packed.chmod(mode)


def test_an_overwritten_commit_of_head_gives_git_s_words(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """git ends with 128 there; pre-commit --staged ends before the step, since its list of files fails too"""
    repo = _closing(tmp_path)
    _head_object("overwritten")(repo)
    _did_not_run(_on("tree", monkeypatch, capsys, repo), "tree", "git failed: ")


def _first(repo):
    git(repo, "update-ref", "-d", "HEAD")


def _cloned_empty(repo):
    git(repo.parent, "init", "-q", "--bare", str(repo.parent / "empty.git"))
    git(repo.parent, "clone", "-q", str(repo.parent / "empty.git"), str(repo.parent / "clone"))
    shutil.rmtree(repo / ".git")
    shutil.move(str(repo.parent / "clone" / ".git"), str(repo / ".git"))
    git(repo, "add", "-A")


FIRST_COMMITS = {
    "a branch git deleted": _first,
    "checkout --orphan": lambda repo: git(repo, "checkout", "-q", "--orphan", "new"),
    "no commit at all": lambda repo: (shutil.rmtree(repo / ".git"), git(repo, "init", "-q"), git(repo, "add", "-A")),
    "a clone of an empty repository": _cloned_empty,
}


@pytest.mark.parametrize("road", ["staged", "tree"])
@pytest.mark.parametrize("state", FIRST_COMMITS)
def test_a_first_commit_keeps_its_note(tmp_path, git_env, monkeypatch, capsys, road, state):  # noqa: F811
    repo = _closing(tmp_path)
    FIRST_COMMITS[state](repo)
    write(repo, {ALPHA: source("python", "alpha", ["beta"], extra="AGAIN = 1\n")})
    code, out = _on(road, monkeypatch, capsys, repo)
    assert out.count(NO_COMMIT) == 1 and "did not run" not in out and code == 0, out


def test_a_first_commit_with_words_of_git_beside_its_answers_keeps_its_note(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                            capsys):
    repo = _closing(tmp_path)
    _first(repo)
    git_that_fails(monkeypatch, tmp_path / "bin", {HEAD: "echo 'warning: a harmless one' >&2; exit 1"})
    code, out = _on("staged", monkeypatch, capsys, repo)
    assert out.count(NO_COMMIT) == 1 and code == 0, out


def test_a_lost_branch_in_a_repository_without_reflogs_is_the_stated_limit(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                           capsys):
    """Nothing git answers tells it from a first commit (CONFIG.md, section 16, says so)"""
    repo = _closing(tmp_path)
    (repo / ".git" / _branch(repo)).unlink()
    shutil.rmtree(repo / ".git" / "logs")
    code, out = _on("staged", monkeypatch, capsys, repo)
    assert out.count(NO_COMMIT) == 1 and code == 0, out


# ---------- S7, S8: every call of the step ----------

PYTHON_CALLS = {"the commit of HEAD": HEAD, "the place": PLACE, "the untracked files": UNTRACKED,
                "the tracked files": TRACKED, "the diff": DIFF, "the index's diff": WORK}
OBJECT_CALLS = {"the sizes": SIZES, "the contents": CONTENTS}
EXTRACTION_CALLS = {"read-tree": READ_TREE, "checkout-index": CHECKOUT, "ls-tree": LINKS}


@pytest.mark.parametrize("name", [*PYTHON_CALLS, *OBJECT_CALLS, *EXTRACTION_CALLS])
def test_the_limit_is_the_finding_at_every_call_and_no_child_is_left(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                     name):
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "3")
    road = "staged" if name in PYTHON_CALLS else "base"
    repo = _js_with_a_changed_build_file(tmp_path) if name in EXTRACTION_CALLS else _closing(tmp_path)
    text = {**PYTHON_CALLS, **OBJECT_CALLS, **EXTRACTION_CALLS}[name]
    git_that_fails(monkeypatch, tmp_path / "bin", {text: hangs(tmp_path / "pids")})
    outcome = _on(road, monkeypatch, capsys, repo)
    assert (tmp_path / "pids").exists(), "the call of this case was never made"
    _did_not_run(outcome, road, f"git failed: {LIMIT}")
    assert still_running(tmp_path / "pids") == []


@pytest.mark.parametrize("name", ["the diff", "the sizes", "the contents"])
def test_a_signal_is_said_in_words(tmp_path, git_env, monkeypatch, capsys, name):  # noqa: F811
    repo = _closing(tmp_path)
    git_that_fails(monkeypatch, tmp_path / "bin", {{**PYTHON_CALLS, **OBJECT_CALLS}[name]: KILLED})
    _did_not_run(_on("base", monkeypatch, capsys, repo), "base", "git failed: it was ended by signal 9")


# ---------- S9, S10, S11: the contents of the files that differ ----------

@pytest.mark.parametrize("closing", [False, True], ids=["an old circle", "a new circle"])
@pytest.mark.parametrize("text, action, reason", [
    (SIZES, FAILS, f"git failed: {WORDS}"), (CONTENTS, FAILS, f"git failed: {WORDS}"),
    (SIZES, NOTHING, f"git cannot give the content of {ALPHA} in HEAD"),
    (SIZES, CUT, f"git cannot give the content of {ALPHA} in HEAD"),
    (CONTENTS, NOTHING, f"git cannot give the content of {ALPHA} in HEAD"),
    (CONTENTS, CUT, f"git cannot give the content of {ALPHA} in HEAD")],
    ids=["the sizes fail", "the contents fail", "no size", "a size cut short", "no content", "a content cut short"])
def test_a_git_that_does_not_give_the_contents_is_the_finding(tmp_path, git_env, monkeypatch, capsys, closing,  # noqa: F811
                                                              text, action, reason):
    repo = (_closing if closing else _old_circle)(tmp_path)
    git_that_fails(monkeypatch, tmp_path / "bin", {text: action})
    _did_not_run(_on("base", monkeypatch, capsys, repo), "base", reason)


@pytest.mark.parametrize("road", ["staged", "base"])
@pytest.mark.parametrize("how", ["removed", "overwritten", "emptied"])
def test_a_valid_commit_whose_old_content_is_lost_is_not_said_to_close_a_circle(tmp_path, git_env,  # noqa: F811
                                                                                monkeypatch, capsys, road, how):
    """N-93, the first measured input: the circle is old, and HEAD's content of a changed file of it is lost"""
    repo = _old_circle(tmp_path)
    assert _on(road, monkeypatch, capsys, repo)[0] == 0
    harm(repo, git(repo, "rev-parse", f"HEAD:{ALPHA}").strip(), how)
    _did_not_run(_on(road, monkeypatch, capsys, repo), road, f"git cannot give the content of {ALPHA} in HEAD")


@pytest.mark.parametrize("how", ["removed", "overwritten", "emptied"])
def test_where_git_s_own_diff_needs_the_lost_content_its_words_say_so(tmp_path, git_env, monkeypatch, capsys, how):  # noqa: F811
    """A file that differs on disk from the index too: git reads the old content itself, and the call for the diff fails"""
    repo = _old_circle(tmp_path)
    write(repo, {ALPHA: source("python", "alpha", ["beta"], extra="ADDED = 1\nLATER = 1\n")})
    harm(repo, git(repo, "rev-parse", f"HEAD:{ALPHA}").strip(), how)
    _did_not_run(_on("tree", monkeypatch, capsys, repo), "tree", "git failed: ")


def test_an_object_cut_in_half_gives_git_s_words(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """git gives its true size, and fails at its content"""
    repo = _old_circle(tmp_path)
    harm(repo, git(repo, "rev-parse", f"HEAD:{ALPHA}").strip(), "cut in half")
    _did_not_run(_on("base", monkeypatch, capsys, repo), "base", "git failed: ")


@pytest.mark.parametrize("how", ["removed", "overwritten"])
def test_a_new_circle_through_a_deleted_file_whose_content_is_lost_does_not_pass(tmp_path, git_env,  # noqa: F811
                                                                                 monkeypatch, capsys, how):
    """N-93, the fourth measured input: gamma is deleted on disk and not staged, so the index's content of it is asked of
    git; the commit of alpha closes a circle through it"""
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "gamma": ["alpha"]})
    write(repo, {ALPHA: source("python", "alpha", ["gamma"])})
    git(repo, "add", "-A")
    (repo / GAMMA).unlink()
    code, out = _on("staged", monkeypatch, capsys, repo)
    assert code == 1 and len(cycle_lines(out)) == 1, out
    harm(repo, git(repo, "rev-parse", f":{GAMMA}").strip(), how)
    _did_not_run(_on("staged", monkeypatch, capsys, repo), "staged",
                 f"git cannot give the content of {GAMMA} in the index")


def test_a_partial_clone_whose_origin_is_gone_says_so(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """N-93, no damage: a clone without the old contents and no connection, and a circle that was there before"""
    origin = committed(tmp_path / "origin", "python", {"alpha": ["beta"], "beta": ["alpha"]})
    write(origin, {ALPHA: source("python", "alpha", ["beta"], extra="ADDED = 1\n")})
    git(origin, "commit", "-q", "-a", "-m", "second")
    (tmp_path / "empty.gitconfig").write_text("[uploadpack]\n\tallowFilter = true\n\tallowAnySHA1InWant = true\n",
                                              encoding="utf-8")
    git(tmp_path, "clone", "-q", "--no-local", "--filter=blob:none", f"file://{origin}", str(tmp_path / "clone"))
    clone = tmp_path / "clone"
    shutil.move(str(origin), str(tmp_path / "moved"))
    code, out = run(monkeypatch, capsys, clone, "check", ".", "--base", "HEAD~1")
    _did_not_run((code, out), "base", "git failed: ", since="HEAD~1")


def test_the_revision_is_named_as_the_person_wrote_it(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _old_circle(tmp_path)
    git(repo, "tag", "before")
    harm(repo, git(repo, "rev-parse", f"HEAD:{ALPHA}").strip(), "removed")
    _did_not_run(run(monkeypatch, capsys, repo, "check", ".", "--base", "before"), "base",
                 f"git cannot give the content of {ALPHA} in before", since="before")


def test_a_large_honest_change_is_compared(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """Many small contents, an empty one and one that is not ASCII: the bound of the answer is its whole length, the line
    before each content and the newline after it included"""
    many = {f"app/n{number:03}.py": f"N = {number}\n" for number in range(300)}
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]},
                     files={**many, "app/nothing.py": "", "app/words.py": "W = '\u00e9\u4e2d'\n"})
    write(repo, {**{name: text + "M = 1\n" for name, text in many.items()}, "app/nothing.py": "X = 1\n",
                 "app/words.py": "W = ''\n", ALPHA: source("python", "alpha", ["beta"])})
    code, out = _on("base", monkeypatch, capsys, repo)
    assert "did not run" not in out and len(cycle_lines(out)) == 1 and code == 1, out


# ---------- S17: the place of the project; S13: the stated limit ----------

@pytest.mark.parametrize("action", [NOTHING, FIRST_LINE, "printf '/x'; exit 0"], ids=["nothing", "one line", "a part"])
def test_a_place_that_is_not_whole_is_the_finding_for_a_project_in_a_subdirectory(tmp_path, git_env,  # noqa: F811
                                                                                  monkeypatch, capsys, action):
    """Read as the root, the project had no path in common with git's lists, and every circle passed"""
    sub = project(tmp_path / "repo" / "sub", "python", {"alpha": [], "beta": ["alpha"]})
    for argv in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "base"]):
        git(tmp_path / "repo", *argv)
    write(sub, {ALPHA: source("python", "alpha", ["beta"])})
    code, out = _on("base", monkeypatch, capsys, sub)
    assert code == 1 and len(cycle_lines(out)) == 1, out
    git_that_fails(monkeypatch, tmp_path / "bin", {PLACE: action})
    _did_not_run(_on("base", monkeypatch, capsys, sub), "base",
                 "git's answer on where the project lies in its repository is cut short")


@pytest.mark.parametrize("name", [" sub", "\tsub", "sub", " two words "])
def test_a_project_whose_directory_begins_with_a_blank_is_compared(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                   name):
    """Ledger row N-438: git's prefix was stripped, so no path of git's lists lay under it, and every circle passed"""
    sub = project(tmp_path / "repo" / name, "python", {"alpha": [], "beta": ["alpha"]})
    for argv in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "base"]):
        git(tmp_path / "repo", *argv)
    write(sub, {ALPHA: source("python", "alpha", ["beta"])})
    code, out = _on("base", monkeypatch, capsys, sub)
    assert code == 1 and len(cycle_lines(out)) == 1, out


@pytest.mark.parametrize("top, prefix", [("repo ", ""), ("repo", " sub/"), ("repo ", "\tsub/")])
def test_git_s_answer_on_the_place_is_taken_as_git_gives_it(tmp_path, git_env, top, prefix):  # noqa: F811
    """The end of each line alone is removed: a blank is a part of a directory's name"""
    root = tmp_path / top / prefix
    root.mkdir(parents=True)
    git(tmp_path / top, "init", "-q")
    place = cli_cycles._repository(root)
    assert place.prefix == prefix and place.top.samefile(tmp_path / top)


def test_a_list_that_is_empty_with_exit_0_is_the_stated_limit(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """The designer's F2 (a) of 2026-12-26: git ended with 0 and its last record was whole, so it has answered (CONFIG.md
    says so; ledger row N-289 stays open)"""
    repo = _closing(tmp_path)
    git_that_fails(monkeypatch, tmp_path / "bin", {DIFF: NOTHING})
    code, out = _on("base", monkeypatch, capsys, repo)
    assert "did not run" not in out and cycle_lines(out) == [] and code == 0, out


# ---------- S16: an answer is never read as a failure ----------

def _intent_to_add(repo):
    write(repo, {"app/later.py": "X = 1\n"})
    git(repo, "add", "-N", "app/later.py")


def _unmerged(repo):
    git(repo, "commit", "-q", "-m", "ours")
    git(repo, "checkout", "-q", "-f", "-b", "other", "HEAD~1")
    write(repo, {ALPHA: "X = 1\n"})
    git(repo, "commit", "-q", "-a", "-m", "theirs")
    assert "CONFLICT" in _merge(repo)


def _merge(repo):
    import subprocess
    return subprocess.run(["git", "-C", str(repo), "merge", "-"], capture_output=True).stdout.decode()


ANSWERS = {
    "a file added by name alone": _intent_to_add,
    "an unmerged path": _unmerged,
    "a file deleted and staged": lambda repo: git(repo, "rm", "-q", GAMMA),
    "a file deleted on disk": lambda repo: (repo / GAMMA).unlink(),
    "a mode alone": lambda repo: (repo / GAMMA).chmod(0o755),
    "nothing": lambda repo: git(repo, "commit", "-q", "-a", "-m", "all of it"),
}


@pytest.mark.parametrize("road", ["staged", "tree", "base"])
@pytest.mark.parametrize("state", ANSWERS)
def test_an_answer_of_git_is_never_read_as_a_failure(tmp_path, git_env, monkeypatch, capsys, road, state):  # noqa: F811
    repo = _closing(tmp_path)
    ANSWERS[state](repo)
    out = _on(road, monkeypatch, capsys, repo)[1]
    assert NO_COMMIT not in out, out
    if state == "an unmerged path" and road != "staged":  # its marks are on disk: git answered, and the scan cannot read it
        assert "did not run: " not in out and out.count(f"did not run for {ALPHA}: the scan cannot read") >= 1, out
    else:
        assert "did not run" not in out, out


def test_a_lock_another_program_holds_is_no_failure(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _closing(tmp_path)
    (repo / ".git" / "index.lock").write_bytes(b"")
    code, out = _on("staged", monkeypatch, capsys, repo)
    assert "did not run" not in out and len(cycle_lines(out)) == 1 and code == 1, out


def test_the_commit_of_head_is_asked_by_name_only_where_the_first_answer_is_1(tmp_path, git_env, monkeypatch):  # noqa: F811
    repo = _closing(tmp_path)
    asked, real = [], cli_git_revision.run_git
    monkeypatch.setattr(cli_git_revision, "run_git", lambda args, *rest, **named: asked.append(args) or real(
        args, *rest, **named))
    assert cli_git_revision.head_commit(repo) == git(repo, "rev-parse", "HEAD").strip() and len(asked) == 1
