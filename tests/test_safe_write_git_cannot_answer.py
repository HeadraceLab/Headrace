"""safe_write while git cannot answer (ledger row N-433, cells SW.1 to SW.28 of the line "a git that cannot answer"). The check
of the protected places is the only judge of whether a write lands where git runs or reads something, and it asks git where
that is. Every failure of git was read as "no repository", so a hook file behind core.hooksPath could be written. "A `.git`
that stands and that git cannot use should refuse the write, with a message naming the failure and the retry path" (the
designer, 2026-12-26); so does every other failure of a git that is there. Where git or a repository is absent, the
protection of the project's own .git stays as it was."""
import errno
import json
import os
import shutil
import subprocess

import pytest

from headrace import children
from headrace.enforcement import EnforcementLayer

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)
from cycle_projects import write
from git_that_fails import (CUT, FAILS, FIRST_LINE, KILLED, NO_TOOLS, NOTHING, WORDS, git_that_fails, hangs, posix_only,
                            search_gives, still_running, untold)

pytestmark = posix_only
no_root = pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root may read a directory of mode 0")
PLACES, CONFIG, OWN = " rev-parse --git-dir --git-common-dir ", " config --list --show-origin ", " --resolve-git-dir "
HOOK, INCLUDED, PLAIN = "tools/hooks/one.py", "tools/conf.py", "src/a.py"
CODE = "x = 1\n"
RULE = "git_cannot_answer"
BEGINS = ": git cannot say which files it runs or reads here, and this could be one of them: "
NO_REPOSITORY = "git failed: fatal: not a git repository"
# The ways out, one for each state (each stands before ", then write it again")
MEND = "mend {place}, which git cannot use, or move it away"
UNSET = "correct or unset {names} in the environment"
UNSET_OR_MEND = UNSET + "; if {place} itself cannot be used, mend it or move it away"
OPEN = "make {place} one that can be looked into"  # the designer's Y3 of 2026-12-27: that .git may be intact
LOOK_UP = "make the directories above the project ones that can be looked into"
TRUST = "if you trust the repository, add the repository's top to git's setting safe.directory"
MEND_PROGRAM = "mend the git program on PATH"
MEND_NAMED = "mend what git names"
NEWER_GIT = "use a git that knows this repository's format"
EXTENSION = NEWER_GIT + ", or correct the extension named in its configuration"
TOOLS = "make Apple's developer tools available (xcode-select, DEVELOPER_DIR)"
SEE_LINE = "see git's own line"
SEE_WHY = "see why git does not answer"
SEE_ANSWER = "see git's answer to the same question yourself"
RENAME = "a directory name that holds a line break can give such an answer; if so, rename that directory"
PLACES_CUT = "git's answer on where the repository lies is cut short"
CONFIG_CUT = "git's list of the configuration is cut short"
MORE_LINES = "git's answer on where the repository lies holds more lines than were asked for"


@pytest.fixture
def home(tmp_path, git_env, monkeypatch):  # noqa: F811
    """The user's configuration sets core.hooksPath to tools/hooks and includes the project's tools/conf.py"""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    (tmp_path / "empty.gitconfig").write_text(
        f"[core]\n\thooksPath = tools/hooks\n[include]\n\tpath = {tmp_path / 'proj' / INCLUDED}\n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def project(home):
    root = write(home / "proj", {"pyproject.toml": "", "src/__init__.py": ""})
    git(root, "init", "-q")
    return root


def _asked(root, rel, layer=None, **options):
    """(the answer, the rules of the on_block events) of a write"""
    layer = layer or EnforcementLayer(str(root))
    rules = []
    layer.register_callback("on_block", lambda event: rules.append(event["rule"]))
    return layer.safe_write(rel, CODE, **{"force": True, **options}), rules


def _refused(root, rel, *words, layer=None, way=None, **options):
    """The write is refused for git's failure, nothing is written, and the message says why and what to do; the message.
    way: the whole way out"""
    before = (root / rel).read_bytes() if (root / rel).exists() else None
    answer, rules = _asked(root, rel, layer, **options)
    assert (answer["success"], answer["action"], rules) == (False, "rejected", [RULE]), answer
    assert ((root / rel).read_bytes() if (root / rel).exists() else None) == before
    said = answer["message"]
    assert said == answer["error"] and said.startswith(f"refusing to write {rel}{BEGINS}"), said
    assert said.endswith(", then write it again") and said.count("then write it again") == 1 and "\n" not in said, said
    assert way is None or said.endswith(f"; {way}, then write it again"), said
    assert [word for word in words if word not in said] == [], said
    return said


def _written(root, rel, **options):
    answer, rules = _asked(root, rel, **options)
    assert (answer["success"], rules) == (True, []), answer
    assert (root / rel).read_text(encoding="utf-8") == CODE


def _protected(root, rel):
    answer, rules = _asked(root, rel)
    assert (answer["action"], rules) == ("rejected", ["protected_path"]) and "(Git reads or runs it)" in answer["message"]
    assert not (root / rel).exists()


# ---------- git answers, and git or a repository is absent ----------

def test_a_whole_repository_answers_as_before(project):
    _protected(project, HOOK)
    _protected(project, INCLUDED)
    _written(project, PLAIN)


def test_without_a_repository_an_ordinary_file_is_written(project):
    shutil.rmtree(project / ".git")
    _written(project, PLAIN)


@pytest.mark.parametrize("damaged", [False, True], ids=["whole", "damaged"])
def test_without_a_git_program_the_protection_is_that_of_the_project_s_own_git(project, tmp_path, monkeypatch, damaged):
    if damaged:
        (project / ".git" / "HEAD").unlink()
    (project / ".git" / "config").write_text("[core]\n\thooksPath = own\n", encoding="utf-8")
    (tmp_path / "none").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    _written(project, PLAIN)
    _protected(project, "own/one.py")


# ---------- a .git that stands and that git cannot use ----------

def _no_objects(place):
    shutil.rmtree(place / "objects")


def _file_to_nowhere(place):
    shutil.rmtree(place)
    place.write_text("gitdir: gone\n", encoding="utf-8")


def _link_to_nowhere(place):
    shutil.rmtree(place)
    place.symlink_to("nowhere")


DAMAGES = {"no HEAD": lambda place: (place / "HEAD").unlink(),
           "an empty HEAD": lambda place: (place / "HEAD").write_text("", encoding="utf-8"),
           "no objects": _no_objects, "a file to nowhere": _file_to_nowhere, "a link to nowhere": _link_to_nowhere}
damages = pytest.mark.parametrize("damage", list(DAMAGES.values()), ids=list(DAMAGES))


@damages
def test_a_damaged_git_refuses_the_write_and_says_to_mend_it_or_move_it_away(project, damage):
    damage(project / ".git")
    for rel in (HOOK, INCLUDED, PLAIN):
        said = _refused(project, rel, NO_REPOSITORY, way=MEND.format(place=".git"))
        own = said[:said.index("git failed: ")] + said[said.index("; mend .git"):]  # git's own line is quoted as it is
        assert str(project.parent) not in own, own


@pytest.fixture
def closed():
    """closed(directory, mode=0): the directory without the permission to look into it, until the test ends"""
    shut = []

    def close(directory, mode=0):
        shut.append(directory)
        directory.chmod(mode)

    yield close
    for directory in shut:
        directory.chmod(0o755)


@no_root
@pytest.mark.parametrize("mode", [0, 0o600], ids=["mode 0", "mode 0600"])
def test_a_git_that_may_not_be_looked_into_refuses_the_write_and_is_not_one_to_remove(project, closed, mode):
    """It may be intact, and "remove it" would advise to lose its history (the designer's Y3 of 2026-12-27)"""
    below = write(project / "below", {"pyproject.toml": ""})
    closed(project / ".git", mode)
    _refused(project, HOOK, NO_REPOSITORY, way=OPEN.format(place=".git"))
    _refused(below, PLAIN, NO_REPOSITORY, way=OPEN.format(place="../.git"))


@no_root
def test_a_link_to_a_directory_that_may_not_be_looked_into_has_the_same_words(project, closed):
    (project / ".git").rename(project / "store")
    (project / ".git").symlink_to("store")
    closed(project / "store")
    _refused(project, PLAIN, NO_REPOSITORY, way=OPEN.format(place=".git"))


def _kept_elsewhere(root, stores):
    """The .git of root lies in stores now, and a link stands in its place"""
    stores.mkdir()
    (root / ".git").rename(stores / "x.git")
    (root / ".git").symlink_to(stores / "x.git")


def _true_words(said, place):
    """What git makes of such a .git differs by its version (measured): 2.47.3 passes over it, or says that there is no
    repository; 2.54.0 stops at it and says so"""
    stops = "git failed: fatal: error reading '" in said and said.endswith("; see git's own line, then write it again")
    assert stops or said.endswith(f"; {OPEN.format(place=place)}, then write it again"), said


def _passes_over(monkeypatch, tmp_path, outer, **more):
    """git answers for outer, as a git that passes over a .git below it does (made by hand)"""
    places = "\\n".join([str(outer / ".git"), str(outer / ".git"), str(outer / ".git" / "hooks")])
    git_that_fails(monkeypatch, tmp_path / "bin", {PLACES: f"printf '{places}\\n'; exit 0", CONFIG: NOTHING, **more})


@no_root
@pytest.mark.parametrize("above", [True, False], ids=["a repository above answers", "none above"])
@pytest.mark.parametrize("where, place", [(".", ".git"), ("sub", "../.git")], ids=["the project's own", "above the project"])
def test_a_link_to_a_git_below_a_closed_directory_refuses_the_write_with_true_words(project, closed, where, place, above):
    """The link's target cannot be looked up at all (the look git3h-1). For the project's own .git a PermissionError left
    safe_write"""
    root = write(project / "below", {"pyproject.toml": "", "sub/pyproject.toml": ""})
    git(root, "init", "-q")
    _kept_elsewhere(root, project / "stores")
    if not above:
        shutil.rmtree(project / ".git")
    _written(root / where, PLAIN)
    closed(project / "stores")
    _true_words(_refused(root / where, "src/b.py"), place)


@no_root
@pytest.mark.parametrize("where, place", [(".", ".git"), ("sub", "../.git")], ids=["the project's own", "above the project"])
def test_where_git_passes_over_such_a_link_the_words_are_those_of_a_closed_git(project, tmp_path, monkeypatch, closed, where,
                                                                               place):
    """The message said "cannot start git" of a git that had just answered"""
    below = write(project / "below", {"pyproject.toml": "", "sub/pyproject.toml": ""})
    git(below, "init", "-q")
    _kept_elsewhere(below, project / "stores")
    _passes_over(monkeypatch, tmp_path, project)
    closed(project / "stores")
    _refused(below / where, PLAIN, "git failed: fatal: not a gitdir", way=OPEN.format(place=place))


@no_root
def test_a_git_that_cannot_be_looked_up_is_no_silent_pass_where_git_says_yes_to_it(project, tmp_path, monkeypatch, closed):
    """git takes the .git that Headrace cannot look up for a sound one, and did not use it: a state made by hand"""
    below = write(project / "below", {"sub/pyproject.toml": ""})
    git(below, "init", "-q")
    _kept_elsewhere(below, project / "stores")
    _passes_over(monkeypatch, tmp_path, project, **{OWN: NOTHING})
    closed(project / "stores")
    _refused(below / "sub", PLAIN, "../.git cannot be read (Permission denied)", way=OPEN.format(place="../.git"))


@no_root
def test_without_a_git_program_a_git_that_cannot_be_looked_up_is_no_silent_pass(project, tmp_path, monkeypatch, closed):
    """What it protects is not known, and that is never taken for "no Git directory here" (the lead, 2026-12-27)"""
    _kept_elsewhere(project, project / "stores")
    (tmp_path / "none").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    _written(project, PLAIN)
    closed(project / "stores")
    _refused(project, "src/b.py", ".git cannot be read (Permission denied)", way=OPEN.format(place=".git"))


@no_root
def test_a_git_that_may_not_be_looked_into_below_a_repository_that_answers_has_the_same_words(project, closed):
    below = write(project / "below", {"pyproject.toml": ""})
    git(below, "init", "-q")
    closed(below / ".git")
    _refused(below, PLAIN, "git failed: fatal: not a gitdir", way=OPEN.format(place=".git"))


@no_root
@pytest.mark.parametrize("named", ["GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"])
def test_a_variable_stands_before_a_git_that_may_not_be_looked_into(project, monkeypatch, closed, named):
    """The variable first, as before a damaged .git; that .git is not one to remove here either (the lead, 2026-12-27)"""
    monkeypatch.setenv(named, str(project / "gone"))
    closed(project / ".git")
    _refused(project, PLAIN, NO_REPOSITORY, way=f"{UNSET.format(names=named)}; {OPEN.format(place='.git')}")


@no_root
def test_with_git_dir_a_nearer_git_that_may_not_be_looked_into_has_the_same_words(project, monkeypatch, closed):
    """git answers for the repository GIT_DIR names; the line names no variable, as for a damaged .git"""
    below = write(project / "below", {"pyproject.toml": ""})
    git(below, "init", "-q")
    monkeypatch.setenv("GIT_DIR", str(project / ".git"))
    closed(below / ".git")
    _refused(below, PLAIN, "git failed: fatal: not a gitdir", way=OPEN.format(place=".git"))


@no_root
def test_a_part_of_a_git_that_may_not_be_looked_into_keeps_the_words_of_a_damaged_one(project, closed):
    """The .git itself can be looked into"""
    closed(project / ".git" / "objects")
    _refused(project, HOOK, NO_REPOSITORY, way=MEND.format(place=".git"))


@no_root
def test_without_a_git_program_a_git_file_that_cannot_be_read_is_no_silent_pass(project, tmp_path, monkeypatch, closed):
    """Where it leads is not known, and a write to its hooks passed without a word (the look git3i-4)"""
    (project / ".git").rename(project / "store")
    (project / ".git").write_text("gitdir: store\n", encoding="utf-8")
    (tmp_path / "none").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    _protected(project, "store/hooks/one.py")
    closed(project / ".git")
    _refused(project, "store/hooks/one.py", ".git cannot be read (Permission denied)", way=OPEN.format(place=".git"))


def test_a_git_that_cannot_be_looked_up_for_another_cause_is_not_called_damaged(project, tmp_path, monkeypatch):
    """Nobody could tell that git cannot use it (the look git3i-3). The failure of the disk is made by hand"""
    (tmp_path / "none").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    real = os.stat

    def stat(path, *args, **kwargs):
        if str(path) == str(project / ".git"):
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", stat)
    _refused(project, PLAIN, ".git cannot be read (Input/output error)", way=OPEN.format(place=".git"))


@no_root
def test_a_git_file_whose_target_may_not_be_looked_into_keeps_the_words_of_a_damaged_one(project, closed):
    """The file can be read, and its history lies at the target (the designer's Y3 leaves these words)"""
    (project / ".git").rename(project / "store")
    (project / ".git").write_text("gitdir: store\n", encoding="utf-8")
    closed(project / "store")
    _refused(project, PLAIN, NO_REPOSITORY, way=MEND.format(place=".git"))


@pytest.mark.parametrize("gitdir", ["..", "/"])
def test_a_git_file_that_leads_above_the_project_refuses_the_write(project, gitdir):
    """git says "not a git repository: (null)" of both (measured)"""
    shutil.rmtree(project / ".git")
    (project / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    _refused(project, PLAIN, NO_REPOSITORY, "mend .git, ")


@damages
def test_a_damaged_git_above_the_project_refuses_the_write(project, damage):
    below = write(project / "below", {"pyproject.toml": ""})
    _written(below, PLAIN)
    damage(project / ".git")
    _refused(below, "src/b.py", NO_REPOSITORY, way=MEND.format(place="../.git"))


def test_a_git_that_git_does_not_look_for_is_none(project, monkeypatch):
    """Above a ceiling (GIT_CEILING_DIRECTORIES) git looks for no repository, and neither does the write"""
    below = write(project / "below", {"pyproject.toml": ""})
    (project / ".git" / "HEAD").unlink()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(project))
    _written(below, PLAIN)


@pytest.mark.parametrize("depth", ["below", "below/deeper"])
@pytest.mark.parametrize("damage", [DAMAGES["no HEAD"], DAMAGES["no objects"], DAMAGES["a link to nowhere"]],
                         ids=["no HEAD", "no objects", "a link to nowhere"])
def test_a_damaged_git_below_a_repository_that_answers_refuses_the_write(project, damage, depth):
    """git passes over it and answers for the outer one, status 0: what the damaged one would protect is not known"""
    below = write(project / "below", {"pyproject.toml": ""})
    git(below, "init", "-q")
    where = write(project / depth, {"pyproject.toml": ""})
    _written(where, PLAIN)
    damage(below / ".git")
    _refused(where, "src/b.py", "git failed: fatal: not a gitdir",
             "mend .git, " if where == below else "mend ../.git, ")


def test_a_repository_that_lies_beside_or_above_a_damaged_git_does_not_hide_it(project, monkeypatch):
    """Where the repository git used lies says whether git passed over the .git: one in the project, named by GIT_DIR, is not
    on the way up from it, though the .git stands above its path"""
    git(project, "init", "-q", "--bare", "store.git")
    (project / ".git" / "HEAD").unlink()
    monkeypatch.setenv("GIT_DIR", str(project / "store.git"))
    _refused(project, PLAIN, "git failed: fatal: not a gitdir '.git'", way=MEND.format(place=".git"))


def test_a_project_in_a_bare_repository_answers_as_before(home):
    """Each file of it is a file of the repository, whatever stands above it or in it"""
    (home / "top/.git").mkdir(parents=True)
    git(home, "init", "-q", "--bare", "top/store.git")
    _protected(home / "top/store.git", PLAIN)
    below = write(home / "top/store.git/below", {"pyproject.toml": ""})
    _protected(below, PLAIN)
    (below / ".git").mkdir()
    _protected(below, PLAIN)


@pytest.mark.parametrize("call, reason", [("hangs", "it did not answer within 2 seconds"),
                                          (KILLED, "it was ended by signal 9")], ids=["the limit", "a signal"])
def test_the_question_for_a_nearer_git_that_fails_refuses_the_write(project, tmp_path, monkeypatch, call, reason):
    """git answers for the outer repository, and not whether it can use the .git it passed over"""
    below = write(project / "below", {"pyproject.toml": ""})
    git(below, "init", "-q")
    (below / ".git" / "HEAD").unlink()
    monkeypatch.setitem(children.LIMITS, "git state time", children.Limit("git", "seconds", "", 2.0))
    git_that_fails(monkeypatch, tmp_path / "bin", {OWN: hangs(tmp_path / "pids") if call == "hangs" else call})
    _refused(below, PLAIN, f"git failed: {reason}", way=SEE_WHY)
    assert call != "hangs" or still_running(tmp_path / "pids") == []


def test_a_worktree_answers_as_before(project):
    git(project, "commit", "-q", "--allow-empty", "-m", "first")
    git(project, "worktree", "add", "-q", "tree")
    _written(project / "tree", PLAIN)
    _protected(project / "tree", HOOK)


def test_where_it_cannot_be_told_whether_a_git_stands_the_write_is_refused(project, monkeypatch):
    """Never a write without a word: git says "not a git repository", and the search for one meets an error. The state is made
    by hand"""
    (project / ".git" / "HEAD").unlink()
    search_gives(monkeypatch, untold)
    _refused(project, HOOK, NO_REPOSITORY, way=LOOK_UP)


def test_where_git_answered_and_a_nearer_git_cannot_be_told_the_write_is_refused(project, monkeypatch):
    """git answers for the repository above, and whether it passed over a nearer .git is not known: never a write without a
    word, and never "cannot start git" of a git that has just answered. The project's own .git, for which git answered,
    decides it alone. The state is made by hand"""
    below = write(project / "below", {"pyproject.toml": ""})
    _written(below, PLAIN)
    search_gives(monkeypatch, untold)
    _refused(below, "src/b.py", "it cannot be told whether a nearer .git stands (Permission denied)", way=LOOK_UP)
    _written(project, PLAIN)


def test_with_git_dir_the_variable_is_the_way_out_whatever_the_search_meets(project, monkeypatch):
    """With GIT_DIR git makes no search of its own, so the directories above are not what is to be mended. Where git answered,
    the search that failed is Headrace's own, and its way out stays. The states are made by hand"""
    below = write(project / "below", {"pyproject.toml": ""})
    search_gives(monkeypatch, untold)
    monkeypatch.setenv("GIT_DIR", str(project / "gone"))
    _refused(project, PLAIN, NO_REPOSITORY, way=UNSET.format(names="GIT_DIR"))
    monkeypatch.setenv("GIT_DIR", str(project / ".git"))
    _refused(below, PLAIN, "it cannot be told whether a nearer .git stands (Permission denied)", way=LOOK_UP)


def test_a_git_past_the_bound_of_the_file_system_is_looked_for_where_git_looks(project, monkeypatch):
    """GIT_DISCOVERY_ACROSS_FILESYSTEM: the value is handed on to the search (a second file system would be needed for more)"""
    shutil.rmtree(project / ".git")
    search_gives(monkeypatch, lambda across: "../.git" if across else None)
    for value in (None, "0", "false", ""):
        if value is not None:
            monkeypatch.setenv("GIT_DISCOVERY_ACROSS_FILESYSTEM", value)
        _written(project, PLAIN)
    monkeypatch.setenv("GIT_DISCOVERY_ACROSS_FILESYSTEM", "1")
    _refused(project, PLAIN, NO_REPOSITORY, way=MEND.format(place="../.git"))


# ---------- a repository the environment names ----------

@pytest.mark.parametrize("named", ["gone", ""])
def test_a_git_dir_that_names_nothing_refuses_the_write(project, monkeypatch, named):
    monkeypatch.setenv("GIT_DIR", str(project / named) if named else "")
    _refused(project, HOOK, NO_REPOSITORY, way=UNSET.format(names="GIT_DIR"))


@pytest.mark.parametrize("named, value, damaged", [
    ("GIT_COMMON_DIR", "gone", False), ("GIT_COMMON_DIR", ".git", True), ("GIT_OBJECT_DIRECTORY", "gone", False),
    ("GIT_OBJECT_DIRECTORY", ".git/objects", True)])
def test_a_variable_that_names_a_part_of_a_repository_stands_before_the_git_itself(project, monkeypatch, named, value,
                                                                                  damaged):
    """git says "not a git repository" both where the variable is wrong and where the .git is damaged, and nothing tells the
    two apart: the message names both, the variable first, and never advises to remove a .git that may be sound"""
    if damaged:
        (project / ".git" / "HEAD").unlink()
    monkeypatch.setenv(named, str(project / value))
    _refused(project, PLAIN, NO_REPOSITORY, way=UNSET_OR_MEND.format(names=named, place=".git"))
    below = write(project / "below", {"pyproject.toml": ""})
    _refused(below, PLAIN, NO_REPOSITORY, way=UNSET_OR_MEND.format(names=named, place="../.git"))


def test_every_variable_that_is_set_is_named(project, monkeypatch):
    monkeypatch.setenv("GIT_COMMON_DIR", str(project / "gone"))
    monkeypatch.setenv("GIT_OBJECT_DIRECTORY", str(project / ".git" / "objects"))
    both = UNSET_OR_MEND.format(names="GIT_COMMON_DIR and GIT_OBJECT_DIRECTORY", place=".git")
    _refused(project, PLAIN, NO_REPOSITORY, way=both)
    monkeypatch.setenv("GIT_DIR", str(project / "gone"))  # with GIT_DIR git looks for no .git: the variables alone
    _refused(project, PLAIN, NO_REPOSITORY, way=UNSET.format(names="GIT_DIR and GIT_COMMON_DIR and GIT_OBJECT_DIRECTORY"))


def test_a_variable_where_no_git_stands_is_no_repository(project, monkeypatch):
    """GIT_COMMON_DIR and GIT_OBJECT_DIRECTORY name a part of a repository, not one"""
    shutil.rmtree(project / ".git")
    monkeypatch.setenv("GIT_COMMON_DIR", str(project / "gone"))
    _written(project, PLAIN)


def test_a_git_dir_that_names_a_repository_answers(project, tmp_path, monkeypatch):
    git(tmp_path, "init", "-q", "other")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "other" / ".git"))
    _written(project, PLAIN)


# ---------- git is there and fails ----------

def test_an_owner_git_refuses_names_the_setting(project, monkeypatch):
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    _refused(project, HOOK, "git failed: fatal: detected dubious ownership in repository at ", way=TRUST)


@pytest.mark.parametrize("text, words, way", [
    ("[core\n", "git failed: fatal: bad config line 1 in file ", MEND_NAMED),
    ("[core]\n\trepositoryformatversion = 99\n", "git failed: fatal: Expected git repo version <= 1, found 99", NEWER_GIT),
    ("[core]\n\trepositoryformatversion = 1\n[extensions]\n\tnoSuch = true\n",
     "git failed: fatal: unknown repository extension found: nosuch; ", EXTENSION),
    ("[core]\n\trepositoryformatversion = 1\n[extensions]\n\tnoSuch = true\n\tnorThis = true\n",
     "git failed: fatal: unknown repository extensions found: nosuch, northis; ", EXTENSION)],
    ids=["it does not parse", "a format too new", "an extension git does not know", "two of them"])
def test_a_configuration_git_cannot_use_refuses_the_write(project, text, words, way):
    (project / ".git" / "config").write_text(text, encoding="utf-8")
    for rel in (HOOK, PLAIN):
        _refused(project, rel, words, way=way)


def test_a_git_file_of_no_form_refuses_the_write(project):
    shutil.rmtree(project / ".git")
    (project / ".git").write_text("no form\n", encoding="utf-8")
    _refused(project, HOOK, "git failed: fatal: invalid gitfile format: ", way=MEND_NAMED)


@pytest.mark.parametrize("call", [PLACES, CONFIG], ids=["the places", "the configuration"])
@pytest.mark.parametrize("action, reason, way", [
    (FAILS, WORDS, SEE_LINE), (KILLED, "it was ended by signal 9", SEE_WHY),
    (f"echo '{WORDS}' >&2; {KILLED}", "it was ended by signal 9", SEE_WHY), ("exit 3", "exit status 3", SEE_WHY),
    (NO_TOOLS, "xcrun: error: missing DEVELOPER_DIR path: /no/such/place", TOOLS)],
    ids=["128", "a signal", "a signal after a line", "no word", "no developer tools"])
def test_a_question_that_fails_refuses_every_write(project, tmp_path, monkeypatch, call, action, reason, way):
    """The way out fits the failure that the message names: git's own line is pointed to only where it is shown, and "mend
    what git names" is said only of a line that names a file"""
    git_that_fails(monkeypatch, tmp_path / "bin", {call: action})
    for rel in (INCLUDED, PLAIN):
        _refused(project, rel, f"git failed: {reason}", way=way)


def test_a_hook_that_the_first_question_names_keeps_its_reason(project, tmp_path, monkeypatch):
    git_that_fails(monkeypatch, tmp_path / "bin", {CONFIG: FAILS})
    _protected(project, HOOK)


@pytest.mark.parametrize("call", [PLACES, CONFIG], ids=["the places", "the configuration"])
def test_the_limit_refuses_the_write_and_no_child_is_left(project, tmp_path, monkeypatch, call):
    monkeypatch.setitem(children.LIMITS, "git state time", children.Limit("git", "seconds", "", 2.0))
    git_that_fails(monkeypatch, tmp_path / "bin", {call: hangs(tmp_path / "pids")})
    _refused(project, PLAIN, "git failed: it did not answer within 2 seconds", way=SEE_WHY)
    assert still_running(tmp_path / "pids") == []


@pytest.mark.parametrize("content, mode, reason", [
    ("#!/bin/sh\nexit 0\n", 0o644, "Permission denied"), ("\x01\x02 no program\n", 0o755, "Exec format error"),
    ("#!/no/such/interpreter\n", 0o755, "No such file or directory")], ids=["no execute bit", "no form", "no interpreter"])
def test_a_git_that_cannot_be_started_is_not_no_git(project, tmp_path, monkeypatch, content, mode, reason):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "git").write_text(content, encoding="utf-8")
    (tmp_path / "bin" / "git").chmod(mode)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    for rel in (HOOK, PLAIN):
        _refused(project, rel, f"cannot start git: {reason}", way=MEND_PROGRAM)


# ---------- an answer that is not whole ----------

@pytest.mark.parametrize("action", [NOTHING, FIRST_LINE, CUT, 'printf ".git\\n.git\\n.git/hooks\\nmo"; exit 0'],
                         ids=["nothing", "one line", "a cut line", "a cut line after the three"])
def test_places_that_come_back_short_refuse_the_write(project, tmp_path, monkeypatch, action):
    """git did answer: "see why git does not answer" would be untrue"""
    git_that_fails(monkeypatch, tmp_path / "bin", {PLACES: action})
    for rel in (HOOK, PLAIN):
        _refused(project, rel, PLACES_CUT, way=SEE_ANSWER)


def test_a_line_break_in_the_repository_s_name_is_said_as_what_it_is(project, tmp_path):
    """A stated limit: below such a repository git gives its place whole, in more lines than were asked for, and which line is
    which cannot be told. At its root git gives relative names, and the write goes through"""
    place = tmp_path / "a\nb"
    project.rename(place)
    below = write(place / "below", {"pyproject.toml": ""})
    for rel in (PLAIN, HOOK):
        _refused(below, rel, MORE_LINES, way=RENAME)
    _written(place, PLAIN)


def test_an_answer_with_a_line_too_many_is_not_called_short(project, tmp_path, monkeypatch):
    git_that_fails(monkeypatch, tmp_path / "bin", {PLACES: 'printf ".git\\n.git\\n.git/hooks\\nmore\\n"; exit 0'})
    _refused(project, PLAIN, MORE_LINES, way=RENAME)


@pytest.mark.parametrize("action", ['"$real" "$@" | head -c 20; exit 0', 'printf "file:x\\0"; exit 0'],
                         ids=["inside a field", "between an origin and its setting"])
def test_a_configuration_list_cut_inside_a_record_refuses_the_write(project, tmp_path, monkeypatch, action):
    git_that_fails(monkeypatch, tmp_path / "bin", {CONFIG: action})
    _refused(project, INCLUDED, CONFIG_CUT, way=SEE_ANSWER)


@pytest.mark.parametrize("action", [NOTHING, 'printf "file:.git/config\\0core.bare\\nfalse\\0"; exit 0'],
                         ids=["empty", "between two records"])
def test_the_stated_limit_a_configuration_list_that_ends_between_its_records(project, tmp_path, monkeypatch, action):
    """With exit status 0 it cannot be told from a whole one: the included file is not known, as before"""
    git_that_fails(monkeypatch, tmp_path / "bin", {CONFIG: action})
    _written(project, INCLUDED)


# ---------- what stays, whatever git does ----------

def test_neither_force_nor_a_layer_switched_off_lets_the_write_through(project):
    write(project, {".headrace/enforcement.json": json.dumps({"enforcement": {"enabled": False}})})
    (project / ".git" / "HEAD").unlink()
    for force in (True, False):
        _refused(project, HOOK, force=force)


def test_a_path_refused_for_another_reason_keeps_it(project):
    write(project, {"run.py": CODE, "conf/rules.yaml": "language: python\n",
                    ".headrace/enforcement.json": json.dumps({"safe_write": {"allow_extensions": [".yaml"]}})})
    (project / "run.py").chmod(0o755)
    (project / ".git" / "HEAD").unlink()
    layer = EnforcementLayer(str(project), config_path=str(project / "conf" / "rules.yaml"))
    for rel, rule in (("../out.py", "path_confinement"), (".github/x.py", "hidden_path"), (".git/x.py", "hidden_path"),
                      ("notes.txt", "file_type"), ("run.py", "executable"), ("conf/rules.yaml", "protected_path")):
        answer, rules = _asked(project, rel, layer if rel.startswith("conf") else None)
        assert (answer["action"], rules) == ("rejected", [rule]), answer


def test_a_failure_is_never_kept(project, tmp_path, monkeypatch):
    """One layer, within the three seconds an answer is kept"""
    broken = tmp_path / "broken"
    broken.write_text("", encoding="utf-8")
    git_that_fails(monkeypatch, tmp_path / "bin", {PLACES: f'if [ -e "{broken}" ]; then {FAILS}; fi; exec "$real" "$@"'})
    layer = EnforcementLayer(str(project))
    _refused(project, PLAIN, WORDS, layer=layer)
    broken.unlink()
    assert layer.safe_write(PLAIN, CODE, force=True)["success"] is True


def test_the_checks_before_a_write_ask_no_git(project, tmp_path, monkeypatch):
    log = tmp_path / "calls"
    git_that_fails(monkeypatch, tmp_path / "bin", {" ": f'echo " $* " >> "{log}"; {FAILS}'})
    layer = EnforcementLayer(str(project))
    assert layer.check_before_write(HOOK, CODE).passed and layer.guard.check_new_code(HOOK, CODE).go_ahead
    assert not log.exists()


def test_the_mcp_tool_gives_the_refusal(project):
    from headrace import Headrace
    from headrace.tools.enforcement_tools import SafeWriteTool
    (project / ".git" / "HEAD").unlink()
    answer = SafeWriteTool().execute_tool(Headrace(str(project)), {"file_path": HOOK, "content": CODE})
    assert answer["action"] == "rejected" and NO_REPOSITORY in answer["error"], answer
    assert not (project / HOOK).exists()


def test_a_hooks_directory_whose_name_begins_with_a_blank_is_protected(project, monkeypatch):
    """The fault of rows N-438 and N-441: the blanks of git's answer were taken off with its line end. A blank at the end
    does no harm here, since the names are compared without it"""
    for key, value in {"COUNT": "1", "KEY_0": "core.hooksPath", "VALUE_0": " blank/hooks"}.items():
        monkeypatch.setenv(f"GIT_CONFIG_{key}", value)
    assert subprocess.run(["git", "-C", str(project), "rev-parse", "--git-path", "hooks"], capture_output=True,
                          check=True).stdout == b" blank/hooks\n"
    _protected(project, " blank/hooks/one.py")
    _written(project, "blank/hooks/one.py")
