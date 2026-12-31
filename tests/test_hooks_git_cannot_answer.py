"""`headrace hooks install`, `status` and `uninstall` while git cannot answer (ledger row N-432, cells H1.1 to H1.15 of the
line "a git that cannot answer"). They ask git for its directory and for its hooks directory. A failure was read as "no
answer": `install` wrote the hooks where git does not look and said "installed hooks", `status` said that none are
installed, `uninstall` that there are none, all with exit status 0. Now one line says why, the exit status is 1, and nothing
is written, moved or removed ("one error line and exit 1", the designer, 2026-12-26)."""
import os
import shutil
import sys

import pytest

from headrace import cli
from headrace.hooks import GitHooks

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)
from cycle_projects import write
from git_that_fails import (FAILS, KILLED, NO_TOOLS, NOTHING, WORDS, git_that_fails, hangs, posix_only, says,
                            search_gives, still_running, untold)

pytestmark = posix_only
PLACE, HOOKS = " rev-parse --absolute-git-dir ", " rev-parse --git-path hooks "
OWN = " --resolve-git-dir "
LINE = "\u274c cannot manage hooks: "
OTHERS = "#!/bin/sh\necho another tool's\n"
NOT_A_REPO = "\u274c not in a Git repository, cannot manage hooks\n"
NO_REPOSITORY = "git failed: fatal: not a git repository"
AGAIN = ", then run the command again"
UNSET = "; correct or unset {names} in the environment"
MEND = "; mend {place}, which git cannot use, or move it away"
OPEN = "; make {place} one that can be looked into"
COMMANDS = ("install", "status", "uninstall")
commands = pytest.mark.parametrize("command", COMMANDS)
calls = pytest.mark.parametrize("call", [PLACE, HOOKS], ids=["git's directory", "the hooks directory"])


@pytest.fixture
def repo(tmp_path, git_env, monkeypatch):  # noqa: F811
    """The user's configuration sets core.hooksPath to tools/hooks; another tool's pre-commit stands there"""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    (tmp_path / "empty.gitconfig").write_text("[core]\n\thooksPath = tools/hooks\n", encoding="utf-8")
    root = write(tmp_path / "repo", {"tools/hooks/pre-commit": OTHERS})
    git(root, "init", "-q")
    return root


def _run(monkeypatch, capsys, repo, command, *more):
    """(exit code, standard output, standard error)"""
    monkeypatch.setattr(sys, "argv", ["headrace", *more, "hooks", command, "--path", str(repo)])
    code = cli.main()
    said = capsys.readouterr()
    return code, said.out, said.err


def _files(repo):
    return {str(path.relative_to(repo)): path.read_bytes() for path in sorted(repo.rglob("*")) if path.is_file()}


def _ready(repo, command):
    """uninstall and status find both hooks installed, with the other tool's backed up"""
    if command != "install":
        assert GitHooks(str(repo)).install()["backed_up"] == ["pre-commit"]


def _refused(monkeypatch, capsys, repo, command, reason):
    before = _files(repo)
    assert _run(monkeypatch, capsys, repo, command) == (1, f"{LINE}{reason}\n", "")
    assert _files(repo) == before


def test_the_control(repo, monkeypatch, capsys):
    assert _run(monkeypatch, capsys, repo, "install")[0] == 0
    assert (repo / "tools/hooks/post-commit").is_file() and not (repo / ".git/hooks/pre-commit").exists()
    code, out, err = _run(monkeypatch, capsys, repo, "status")
    assert code == 0 and out.startswith("installed hooks: pre-commit, post-commit\n") and err == "", (out, err)
    assert _run(monkeypatch, capsys, repo, "uninstall")[0] == 0
    assert (repo / "tools/hooks/pre-commit").read_text(encoding="utf-8") == OTHERS


@commands
@calls
@pytest.mark.parametrize("action, reason", [(FAILS, WORDS), (KILLED, "it was ended by signal 9"),
                                            ("exit 1", "exit status 1"),
                                            (NO_TOOLS, "xcrun: error: missing DEVELOPER_DIR path: /no/such/place")],
                         ids=["128", "a signal", "no word", "no developer tools"])
def test_a_question_that_fails_is_one_line_and_nothing_is_done(repo, tmp_path, monkeypatch, capsys, command, call, action,
                                                               reason):
    _ready(repo, command)
    git_that_fails(monkeypatch, tmp_path / "bin", {call: action})
    _refused(monkeypatch, capsys, repo, command, f"git failed: {reason}")


@commands
@pytest.mark.parametrize("state, words", [
    ("owner", "fatal: detected dubious ownership in repository at "), ("config", "fatal: bad config line 1 in file "),
    ("format", "fatal: "), ("file", "fatal: invalid gitfile format: ")])
def test_the_real_states_have_git_s_line(repo, monkeypatch, capsys, command, state, words):
    _ready(repo, command)
    if state == "owner":
        monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    elif state == "file":
        (repo / ".git").rename(repo / "moved")
        (repo / ".git").write_text("no form\n", encoding="utf-8")
    else:
        (repo / ".git/config").write_text("[core\n" if state == "config" else "[core]\n\trepositoryformatversion = 99\n",
                                          encoding="utf-8")
    before = _files(repo)
    code, out, err = _run(monkeypatch, capsys, repo, command)
    assert code == 1 and out.startswith(f"{LINE}git failed: {words}") and out.count("\n") == 1 and err == "", (out, err)
    assert _files(repo) == before


@commands
@calls
def test_the_limit_is_the_same_line_and_no_child_is_left(repo, tmp_path, monkeypatch, capsys, command, call):
    _ready(repo, command)
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "2")
    git_that_fails(monkeypatch, tmp_path / "bin", {call: hangs(tmp_path / "pids")})
    _refused(monkeypatch, capsys, repo, command, "git failed: it did not answer within 2 seconds")
    assert still_running(tmp_path / "pids") == []


@commands
@pytest.mark.parametrize("content, mode, reason", [
    ("#!/bin/sh\nexit 0\n", 0o644, "Permission denied"), ("#!/no/such/interpreter\n", 0o755, "No such file or directory")],
    ids=["no execute bit", "no interpreter"])
def test_a_git_that_cannot_be_started_is_said(repo, tmp_path, monkeypatch, capsys, command, content, mode, reason):
    _ready(repo, command)
    write(tmp_path, {"bin/git": content})
    (tmp_path / "bin/git").chmod(mode)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    _refused(monkeypatch, capsys, repo, command, f"cannot start git: {reason}")


@commands
@pytest.mark.parametrize("call, what", [(PLACE, "the git directory"), (HOOKS, "the hooks directory")],
                         ids=["git's directory", "the hooks directory"])
@pytest.mark.parametrize("action", [NOTHING, "printf tools/ho; exit 0"], ids=["nothing", "a part of a line"])
def test_a_short_answer_is_said(repo, tmp_path, monkeypatch, capsys, command, call, what, action):
    """The number of answers is known: one line for each question"""
    _ready(repo, command)
    git_that_fails(monkeypatch, tmp_path / "bin", {call: action})
    _refused(monkeypatch, capsys, repo, command, f"git's answer on {what} is cut short")


def test_the_plain_mode_has_the_word_for_the_mark(repo, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HEADRACE_PLAIN", "1")
    git_that_fails(monkeypatch, tmp_path / "bin", {HOOKS: FAILS})
    code, out, _ = _run(monkeypatch, capsys, repo, "install")
    assert code == 1 and "\u274c" not in out and out.endswith(f"cannot manage hooks: git failed: {WORDS}\n"), out


# ---------- a repository the environment names, and a search that meets an error ----------

@commands
def test_a_git_dir_that_names_nothing_refuses(repo, tmp_path, monkeypatch, capsys, command):
    """The repository is sound and core.hooksPath is set. The commands took the .git they found and its own hooks directory,
    where git does not look once the variable is gone: "installed hooks", and no check ran"""
    _ready(repo, command)
    gone = tmp_path / "gone"
    monkeypatch.setenv("GIT_DIR", str(gone))
    _refused(monkeypatch, capsys, repo, command, f"{NO_REPOSITORY}: '{gone}'{UNSET.format(names='GIT_DIR')}{AGAIN}")
    assert not (repo / ".git/hooks/pre-commit").exists() and not (repo / ".git/hooks/post-commit").exists()


@commands
def test_a_git_dir_that_names_the_project_s_own_damaged_git_refuses(repo, monkeypatch, capsys, command):
    """The variable is what git followed: it is the way out, whatever stands there"""
    _ready(repo, command)
    (repo / ".git/HEAD").unlink()
    monkeypatch.setenv("GIT_DIR", str(repo / ".git"))
    _refused(monkeypatch, capsys, repo, command,
             f"{NO_REPOSITORY}: '{repo / '.git'}'{UNSET.format(names='GIT_DIR')}{AGAIN}")


@commands
@pytest.mark.parametrize("named, below", [("gone", "."), (".git", "sub")], ids=["stale", "relative, from below"])
def test_the_announced_loss_without_a_hooks_path_of_the_user(repo, tmp_path, monkeypatch, capsys, command, named, below):
    """The .git is sound, and the three commands were right there before. In such an environment every command of git fails"""
    (tmp_path / "empty.gitconfig").write_text("", encoding="utf-8")
    (repo / "sub").mkdir()
    if command != "install":
        assert GitHooks(str(repo)).install()["success"] and (repo / ".git/hooks/pre-commit").is_file()
    before = _files(repo)
    monkeypatch.setenv("GIT_DIR", named)
    code, out, err = _run(monkeypatch, capsys, repo / below, command)
    assert (code, out, err) == (1, f"{LINE}{NO_REPOSITORY}: '{named}'{UNSET.format(names='GIT_DIR')}{AGAIN}\n", "")
    assert _files(repo) == before


@commands
@pytest.mark.parametrize("named", ["gone", ""], ids=["a name", "an empty value"])
def test_a_git_dir_and_no_git_anywhere_is_said_with_the_variable(tmp_path, repo, monkeypatch, capsys, command, named):
    (tmp_path / "plain").mkdir()
    monkeypatch.setenv("GIT_DIR", named)
    _refused(monkeypatch, capsys, tmp_path / "plain", command,
             f"{NO_REPOSITORY}: '{named}'{UNSET.format(names='GIT_DIR')}{AGAIN}")


@commands
def test_with_git_dir_the_variable_is_the_way_out_whatever_the_search_meets(repo, tmp_path, monkeypatch, capsys, command):
    """With GIT_DIR git makes no search of its own. The state is made by hand"""
    _ready(repo, command)
    search_gives(monkeypatch, untold)
    gone = tmp_path / "gone"
    monkeypatch.setenv("GIT_DIR", str(gone))
    _refused(monkeypatch, capsys, repo, command, f"{NO_REPOSITORY}: '{gone}'{UNSET.format(names='GIT_DIR')}{AGAIN}")


@commands
@pytest.mark.parametrize("stands", [True, False], ids=["a damaged one stands", "none stands"])
def test_where_it_cannot_be_told_whether_a_git_stands_nothing_is_done(repo, monkeypatch, capsys, command, stands):
    """git says "not a git repository", and the search for a .git meets an error: never taken for "none". The state is made
    by hand"""
    _ready(repo, command)
    if stands:
        (repo / ".git/HEAD").unlink()
    else:
        (repo / ".git").rename(repo / "moved")
    search_gives(monkeypatch, untold)
    _refused(monkeypatch, capsys, repo, command, f"{NO_REPOSITORY} (or any of the parent directories): .git; make the "
                                                 f"directories above the project ones that can be looked into{AGAIN}")


# ---------- a .git that stands and that git cannot use (H1.4), without GIT_DIR ----------

def _file_to_nowhere(place):
    shutil.rmtree(place)
    place.write_text("gitdir: gone\n", encoding="utf-8")


DAMAGES = {"no HEAD": lambda place: (place / "HEAD").unlink(),
           "an empty HEAD": lambda place: (place / "HEAD").write_text("", encoding="utf-8"),
           "no objects": lambda place: shutil.rmtree(place / "objects"), "a file to nowhere": _file_to_nowhere}


def _refused_for(monkeypatch, capsys, repo, below, command, words, place):
    """One line with git's own words, which differ by the state and by the system, and the way out; nothing is done"""
    before = _files(repo)
    code, out, err = _run(monkeypatch, capsys, repo / below, command)
    assert code == 1 and err == "" and out.count("\n") == 1, (out, err)
    assert out.startswith(LINE + words) and out.endswith(f"{MEND.format(place=place)}{AGAIN}\n"), out
    assert _files(repo) == before


@commands
@pytest.mark.parametrize("below", [".", "sub"], ids=["the project's own", "above it"])
@pytest.mark.parametrize("damage", list(DAMAGES.values()), ids=list(DAMAGES))
def test_a_damaged_git_refuses_and_the_line_says_to_mend_it_or_move_it_away(repo, monkeypatch, capsys, command, below, damage):
    """git says "not a git repository" of it, as where there is none. It is not absent: the commands said "installed hooks",
    and with core.hooksPath set the hooks stood where git does not look once the .git is mended. --path is absolute here, and
    so is the place"""
    (repo / "sub").mkdir()
    _ready(repo, command)
    damage(repo / ".git")
    _refused_for(monkeypatch, capsys, repo, below, command, NO_REPOSITORY, repo / ".git")


@pytest.mark.parametrize("command", ["status", "uninstall"])
def test_the_announced_loss_of_the_hooks_that_lie_in_a_damaged_git(repo, tmp_path, monkeypatch, capsys, command):
    """Without core.hooksPath they were listed, and removed, before; now they stay until the .git is mended"""
    (tmp_path / "empty.gitconfig").write_text("", encoding="utf-8")
    assert GitHooks(str(repo)).install()["success"]
    (repo / ".git/HEAD").unlink()
    _refused_for(monkeypatch, capsys, repo, ".", command, NO_REPOSITORY, repo / ".git")
    assert (repo / ".git/hooks/pre-commit").is_file() and (repo / ".git/hooks/post-commit").is_file()


@commands
@pytest.mark.parametrize("named, value, damaged", [
    ("GIT_COMMON_DIR", "gone", False), ("GIT_COMMON_DIR", ".git", True), ("GIT_OBJECT_DIRECTORY", "gone", False),
    ("GIT_OBJECT_DIRECTORY", ".git/objects", True)])
def test_a_variable_that_names_a_part_of_a_repository_stands_first(repo, monkeypatch, capsys, command, named, value, damaged):
    """Nothing tells a wrong variable from a damaged .git, and no message advises to remove a .git that may be sound. The
    two with a sound .git are announced losses too: the commands were right there where core.hooksPath is not set"""
    _ready(repo, command)
    if damaged:
        (repo / ".git/HEAD").unlink()
    monkeypatch.setenv(named, str(repo / value))
    _refused(monkeypatch, capsys, repo, command, f"{NO_REPOSITORY} (or any of the parent directories): .git"
             f"{UNSET.format(names=named)}; if {repo / '.git'} itself cannot be used, mend it or move it away{AGAIN}")


@commands
@pytest.mark.parametrize("below", ["below", "below/deeper"], ids=["its own", "between"])
def test_a_damaged_git_below_a_repository_that_answers_refuses(repo, monkeypatch, capsys, command, below):
    """git passes over it and answers for the outer repository, whose hooks were then managed"""
    write(repo, {"below/a.py": "", "below/deeper/b.py": ""})
    git(repo / "below", "init", "-q")
    _ready(repo, command)
    (repo / "below/.git/HEAD").unlink()
    _refused_for(monkeypatch, capsys, repo, below, command, "git failed: fatal: not a gitdir", repo / "below/.git")


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root may read a directory of mode 0")
@commands
@pytest.mark.parametrize("variable", [False, True], ids=["none", "GIT_COMMON_DIR"])
@pytest.mark.parametrize("path, place", [("below", "below/.git"), ("below/deeper", "below/.git")], ids=["its own", "between"])
def test_a_git_that_may_not_be_looked_into_below_a_repository_that_answers_is_not_one_to_remove(
        repo, monkeypatch, capsys, command, path, place, variable):
    """It may be intact (the designer's Y3 of 2026-12-27): other words than for a damaged one, and nothing else"""
    write(repo, {"below/a.py": "", "below/deeper/b.py": ""})
    git(repo / "below", "init", "-q")
    _ready(repo, command)
    if variable:
        monkeypatch.setenv("GIT_COMMON_DIR", str(repo / ".git"))
    monkeypatch.chdir(repo)
    (repo / "below/.git").chmod(0)
    before = {name: data for name, data in _files(repo).items() if not name.startswith("below/.git")}
    try:
        code, out, err = _run(monkeypatch, capsys, path, command)
    finally:
        (repo / "below/.git").chmod(0o755)
    assert code == 1 and err == "" and out.count("\n") == 1, (out, err)
    assert out.startswith(LINE + "git failed: fatal: not a gitdir") and out.endswith(f"{OPEN.format(place=place)}{AGAIN}\n"), out
    assert {name: data for name, data in _files(repo).items() if not name.startswith("below/.git")} == before


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root may read a directory of mode 0")
@commands
def test_a_link_to_a_git_below_a_closed_directory_has_the_same_words(repo, tmp_path, monkeypatch, capsys, command):
    """The link's target cannot be looked up at all (the look git3h-1), and git passes over it, as git 2.47.3 does (made by
    hand: 2.54.0 stops there): the line said "cannot start git" of a git that had just answered"""
    write(repo, {"below/a.py": "", "stores/note": ""})
    git(repo / "below", "init", "-q")
    (repo / "below/.git").rename(repo / "stores/x.git")
    (repo / "below/.git").symlink_to(repo / "stores/x.git")
    _ready(repo, command)
    monkeypatch.chdir(repo)
    before = _files(repo)
    git_that_fails(monkeypatch, tmp_path / "bin", {PLACE: f"echo '{repo / '.git'}'; exit 0",
                                                   HOOKS: f"echo '{repo / 'tools/hooks'}'; exit 0"})
    (repo / "stores").chmod(0)
    try:
        code, out, err = _run(monkeypatch, capsys, "below", command)
    finally:
        (repo / "stores").chmod(0o755)
    assert code == 1 and err == "" and out.count("\n") == 1, (out, err)
    assert out.startswith(LINE + "git failed: fatal: not a gitdir") and out.endswith(
        f"{OPEN.format(place='below/.git')}{AGAIN}\n"), out
    assert _files(repo) == before


def _linked_into_a_closed_directory(root, stores):
    """The .git of root lies in stores now, and a link stands in its place; the caller closes stores"""
    stores.mkdir()
    (root / ".git").rename(stores / "x.git")
    (root / ".git").symlink_to(stores / "x.git")


def _run_while_closed(monkeypatch, capsys, stores, path, command):
    stores.chmod(0)
    try:
        return _run(monkeypatch, capsys, path, command)
    finally:
        stores.chmod(0o755)


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root may read a directory of mode 0")
@commands
@pytest.mark.parametrize("above", [True, False], ids=["a repository above answers", "none above"])
@pytest.mark.parametrize("where", ["below", "below/sub"], ids=["its own", "below it"])
def test_a_link_to_a_git_below_a_closed_directory_is_refused_with_true_words(repo, monkeypatch, capsys, command, where, above):
    """What the real git makes of it differs by its version (measured): 2.47.3 passes over it, or says that there is no
    repository; 2.54.0 stops at it. The commands said "internal error" below it (the look git3i-1)"""
    write(repo, {"below/a.py": "", "below/sub/b.py": ""})
    git(repo / "below", "init", "-q")
    _ready(repo, command)
    _linked_into_a_closed_directory(repo / "below", repo / "stores")
    if not above:
        (repo / ".git").rename(repo / "moved")
    before = _files(repo)
    code, out, err = _run_while_closed(monkeypatch, capsys, repo / "stores", repo / where, command)
    assert "internal error" not in err and _files(repo) == before, err
    if code == 1:
        stops = f"{LINE}git failed: fatal: error reading '{repo / 'below/.git'}'\n"
        passes = f"{OPEN.format(place=repo / 'below/.git')}{AGAIN}\n"
        assert err == "" and (out == stops or out.startswith(f"{LINE}git failed: fatal: not a gitdir") and out.endswith(passes)), out
    else:
        named = ".git" if where == "below" else str(repo / "below/.git")
        assert code == 2 and out == "" and err.startswith(f"error: {named} cannot be read: "), (code, out, err)


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root may read a directory of mode 0")
@commands
@pytest.mark.parametrize("answer", ["error reading", "not a git repository", "no git program"])
def test_below_a_git_that_cannot_be_looked_up_the_commands_name_it(repo, tmp_path, monkeypatch, capsys, command, answer):
    """git's own line where git gave one; else the sentence of git's readers, exit 2, as for the project's own .git"""
    write(repo, {"sub/a.py": ""})
    _ready(repo, command)
    _linked_into_a_closed_directory(repo, repo / "stores")
    before, line = _files(repo), f"fatal: error reading '{repo / '.git'}'"
    if answer == "no git program":
        (tmp_path / "none").mkdir()
        monkeypatch.setenv("PATH", str(tmp_path / "none"))
    else:
        said = line if answer == "error reading" else "fatal: not a git repository (or any of the parent directories): .git"
        git_that_fails(monkeypatch, tmp_path / "bin", {PLACE: says(said)})
    code, out, err = _run_while_closed(monkeypatch, capsys, repo / "stores", repo / "sub", command)
    if answer == "error reading":
        assert (code, out, err) == (1, f"{LINE}git failed: {line}\n", "")
    else:
        assert code == 2 and out == "" and err.startswith(f"error: {repo / '.git'} cannot be read: "), (out, err)
        assert "Permission denied" in err and err.count("\n") == 1, err
    assert _files(repo) == before


@commands
@pytest.mark.parametrize("typed_in, path, place", [
    (".", "below", "below/.git"), ("below", ".", ".git"), ("below/deeper", ".", "../.git"), (".", "below/deeper", "below/.git"),
    ("sub", "../below", "../below/.git"), (".", "sub/link", "below/.git")],
    ids=["from the outer directory", "in it", "below it", "between", "beside it", "a link"])
def test_the_place_is_true_where_the_command_was_typed(repo, monkeypatch, capsys, command, typed_in, path, place):
    """`.git` read in the outer directory is the sound repository there, and the line says to mend it or to move it away. A link is
    followed first: its own place says nothing of what stands above the directory it leads to"""
    write(repo, {"below/a.py": "", "below/deeper/b.py": "", "sub/c.py": ""})
    (repo / "sub/link").symlink_to("../below/deeper")
    git(repo / "below", "init", "-q")
    _ready(repo, command)
    (repo / "below/.git/HEAD").unlink()
    before = _files(repo)
    monkeypatch.chdir(repo / typed_in)
    code, out, err = _run(monkeypatch, capsys, path, command)
    assert code == 1 and err == "" and out.endswith(f"{MEND.format(place=place)}{AGAIN}\n"), out
    assert _files(repo) == before


def test_a_line_break_in_the_place_adds_no_line(repo, monkeypatch, capsys):
    """The place is a name of the disk, escaped where the sentence is made: the command's own lines are Headrace's"""
    write(repo, {"a\nb/c.py": ""})
    git(repo / "a\nb", "init", "-q")
    (repo / "a\nb/.git/HEAD").unlink()
    monkeypatch.chdir(repo)
    code, out, _ = _run(monkeypatch, capsys, "a\nb", "status")
    assert code == 1 and out.count("\n") == 1 and out.endswith(f"{MEND.format(place='a' + chr(92) + 'nb/.git')}{AGAIN}\n"), out


@pytest.mark.parametrize("variable", [False, True], ids=["none", "GIT_COMMON_DIR"])
def test_a_path_typed_at_the_top_names_the_git_there(repo, monkeypatch, capsys, variable):
    """From there `../.git` is a place outside the repository"""
    (repo / "sub").mkdir()
    (repo / ".git/HEAD").unlink()
    if variable:
        monkeypatch.setenv("GIT_COMMON_DIR", str(repo / "gone"))
    monkeypatch.chdir(repo)
    code, out, _ = _run(monkeypatch, capsys, "sub", "status")
    ends = "; if .git itself cannot be used, mend it or move it away" if variable else MEND.format(place=".git")
    assert code == 1 and out.endswith(f"{ends}{AGAIN}\n"), out


@commands
@pytest.mark.parametrize("call, reason", [("hangs", "it did not answer within 2 seconds"),
                                          (KILLED, "it was ended by signal 9")], ids=["the limit", "a signal"])
def test_the_question_for_a_nearer_git_that_fails_is_the_same_line(repo, tmp_path, monkeypatch, capsys, command, call,
                                                                   reason):
    write(repo, {"below/a.py": ""})
    git(repo / "below", "init", "-q")
    _ready(repo, command)
    (repo / "below/.git/HEAD").unlink()
    before = _files(repo)
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "2")
    git_that_fails(monkeypatch, tmp_path / "bin", {OWN: hangs(tmp_path / "pids") if call == "hangs" else call})
    assert _run(monkeypatch, capsys, repo / "below", command) == (1, f"{LINE}git failed: {reason}\n", "")
    assert _files(repo) == before and (call != "hangs" or still_running(tmp_path / "pids") == [])


@commands
def test_a_damaged_git_in_a_directory_of_a_bare_repository_refuses(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                   command):
    """git passed over it and took the bare repository above"""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    git(tmp_path, "init", "-q", "--bare", "bare.git")
    (tmp_path / "bare.git/below/.git").mkdir(parents=True)
    _refused_for(monkeypatch, capsys, tmp_path / "bare.git", "below", command, "git failed: fatal: not a gitdir",
                 tmp_path / "bare.git/below/.git")


@commands
def test_a_nearer_git_that_cannot_be_told_refuses(repo, monkeypatch, capsys, command):
    """git answers for the repository above, and whether it passed over a nearer .git is not known. git did not fail, and the
    line does not say so. The project's own .git, where one stands, is the one asked about. The state is made by hand"""
    (repo / "sub").mkdir()
    _ready(repo, command)
    before = _files(repo)
    search_gives(monkeypatch, untold)
    assert _run(monkeypatch, capsys, repo / "sub", command) == (
        1, f"{LINE}it cannot be told whether a nearer .git stands (Permission denied); make the directories above the "
           f"project ones that can be looked into{AGAIN}\n", "")
    assert _files(repo) == before
    assert _run(monkeypatch, capsys, repo, "status")[0] == 0


# ---------- a directory whose name holds a line break ----------

@pytest.mark.parametrize("below, where", [(".", "tools/hooks"), (".", ".git/hooks"), ("sub", ".git/hooks")],
                         ids=["the user's hooks path", "git's own", "git's own, from below"])
def test_a_line_break_in_the_repository_s_name_is_no_cut(repo, tmp_path, monkeypatch, capsys, below, where):
    """git's answer is one place, whole, whatever it holds: its last line end alone is taken off"""
    if where == ".git/hooks":
        (tmp_path / "empty.gitconfig").write_text("", encoding="utf-8")
    (repo / "sub").mkdir()
    place = tmp_path / "a\nb"
    repo.rename(place)
    assert _run(monkeypatch, capsys, place / below, "install")[0] == 0
    held = [path.relative_to(place).as_posix() for path in place.rglob("post-commit")]
    assert held == [f"{where}/post-commit"] and (place / where / "pre-commit").is_file(), held
    code, out, _ = _run(monkeypatch, capsys, place / below, "status")
    assert code == 0 and out.startswith("installed hooks: pre-commit, post-commit\n"), out
    assert _run(monkeypatch, capsys, place / below, "uninstall")[0] == 0
    assert not (place / where / "post-commit").exists()


# ---------- what stays ----------

def test_a_git_that_cannot_be_told_speaks_before_the_variable(repo, tmp_path, monkeypatch, capsys):
    (repo / ".git").rename(repo / "moved")
    (repo / ".git").symlink_to("nowhere")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "gone"))
    code, out, err = _run(monkeypatch, capsys, repo, "status")
    assert code == 2 and out == "" and "error: .git cannot be read: " in err, (out, err)


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root may read a directory of mode 0")
@commands
def test_a_git_above_the_path_that_may_not_be_looked_into_keeps_its_answer(repo, tmp_path, monkeypatch, capsys, command):
    """Which hooks lie there cannot be told: exit 2, as for the project's own .git, and never a word on mending it"""
    (tmp_path / "empty.gitconfig").write_text("", encoding="utf-8")
    (repo / "sub").mkdir()
    (repo / ".git").chmod(0)
    try:
        code, out, err = _run(monkeypatch, capsys, repo / "sub", command)
    finally:
        (repo / ".git").chmod(0o755)
    assert code == 2 and out == "" and ".git/hooks/pre-commit cannot be read: " in err, (out, err)


def test_a_repository_that_git_dir_names_is_managed_whatever_stands_in_the_project(repo, tmp_path, monkeypatch, capsys):
    """git was told where to look and passed over nothing: the hooks go where it looks, as before. safe_write refuses there,
    on purpose: it protects against a .git that may come into use"""
    (tmp_path / "empty.gitconfig").write_text("", encoding="utf-8")
    git(tmp_path, "init", "-q", "other")
    (repo / ".git/HEAD").unlink()
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "other/.git"))
    held = tmp_path / "other/.git/hooks/pre-commit"
    assert _run(monkeypatch, capsys, repo, "install")[0] == 0 and held.is_file()
    code, out, _ = _run(monkeypatch, capsys, repo, "status")
    assert code == 0 and out.startswith("installed hooks: pre-commit, post-commit\n"), out
    assert _run(monkeypatch, capsys, repo, "uninstall")[0] == 0 and not held.exists()


def test_a_bare_repository_below_a_damaged_git_is_managed(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """git takes the directory it is asked in for a repository before it goes up, so it never looked at the .git above and
    passed over nothing"""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    (tmp_path / "top/.git").mkdir(parents=True)
    git(tmp_path, "init", "-q", "--bare", "top/store.git")
    store = tmp_path / "top/store.git"
    for place in (store, store / "refs"):  # the repository itself, and a directory in it
        assert _run(monkeypatch, capsys, place, "install")[0] == 0 and (store / "hooks/pre-commit").is_file()
        code, out, _ = _run(monkeypatch, capsys, place, "status")
        assert code == 0 and out.startswith("installed hooks: pre-commit, post-commit\n"), out
        assert _run(monkeypatch, capsys, place, "uninstall")[0] == 0 and not (store / "hooks/pre-commit").exists()


@commands
def test_without_a_repository_the_line_stays(tmp_path, repo, monkeypatch, capsys, command):
    (tmp_path / "plain").mkdir()
    assert _run(monkeypatch, capsys, tmp_path / "plain", command) == (1, NOT_A_REPO, "")


def test_a_missing_git_answers_as_before(repo, tmp_path, monkeypatch, capsys):
    """No git program: the .git above and its own hooks directory"""
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    code, out, _ = _run(monkeypatch, capsys, repo, "status")
    assert code == 0 and out.startswith("no hooks of this tool are installed"), out
    code, out, _ = _run(monkeypatch, capsys, repo, "install")
    assert code == 0 and "installed hooks: pre-commit, post-commit" in out, out
    assert (repo / ".git/hooks/pre-commit").is_file()
    assert _run(monkeypatch, capsys, repo, "uninstall")[0] == 0
    assert not (repo / ".git/hooks/pre-commit").exists() and not (repo / ".git/hooks/post-commit").exists()


@pytest.mark.skipif(sys.platform == "darwin", reason="the file system of macOS refuses a name that is not UTF-8")
def test_a_hooks_directory_whose_name_is_not_utf_8_is_used(repo, tmp_path, monkeypatch, capsys):
    name = os.fsdecode(b"h\xe9")
    (tmp_path / "empty.gitconfig").write_bytes(b"[core]\n\thooksPath = h\xe9\n")
    code, out, err = _run(monkeypatch, capsys, repo, "install")
    assert code == 0 and "Traceback" not in err, err
    assert (repo / name / "pre-commit").is_file()


def test_a_name_that_is_not_utf_8_gives_no_traceback(repo, tmp_path, monkeypatch, capsys):
    (tmp_path / "empty.gitconfig").write_bytes(b"[core]\n\thooksPath = h\xe9\n")
    code, out, err = _run(monkeypatch, capsys, repo, "status")
    assert code == 0 and "internal error" not in err and "Traceback" not in err, (out, err)


@pytest.mark.parametrize("name", ["tools/hooks ", " tools/hooks"], ids=["at the end", "at the beginning"])
def test_a_blank_that_begins_or_ends_the_directory_s_name_is_kept(repo, monkeypatch, capsys, name):
    """The fault of rows N-438 and N-441: the hooks went to a directory git does not look in"""
    git(repo, "config", "core.hooksPath", name)
    assert _run(monkeypatch, capsys, repo, "install")[0] == 0
    assert (repo / name / "pre-commit").is_file()
    assert (repo / "tools/hooks/pre-commit").read_text(encoding="utf-8") == OTHERS
