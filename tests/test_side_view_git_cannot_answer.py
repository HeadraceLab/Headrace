"""The view of a side of git (cli_side_view, over cli_side_objects) while git cannot answer: a git that does not answer
within the limit, fails, is ended, cannot be started, or ends with exit status 0 before its answer is whole. Each of these
is CannotRead, with the reason in the words of the one runner (git_runs): never "nothing there", "not set", "not
converted", or a list that lacks what git did not give.

What git does answer keeps its answer: tests/test_views_conform.py, and the pins here. A list that ends between two of its
records cannot be told from a whole one, as the runner says itself; nothing is claimed of it."""
import os
import subprocess

import pytest

from headrace import cli_side_objects, cli_side_view
from headrace.cli_git import CUT_SHORT, CannotRead
from headrace.cli_side_objects import INDEX_FILES, Objects, index_entries

from git_that_fails import (CONTENTS, CUT, FAILS, KILLED, NOTHING, SIZES, WORDS, git_that_fails,
                            git_without_its_interpreter, hangs, posix_only, still_running)
from rule_set_repos import git, repo_maker
from test_views_conform import side_views

pytestmark = posix_only
JUDGED = "cannot read the rule sets this change is judged by: "
LATE = "git failed: it did not answer within {seconds} seconds"
RULES, NEW = ".headrace/rules.yaml", "z-only-intended"
ATTRIBUTES = b"*.yaml filter=upper\n"


@pytest.fixture
def make_repo(tmp_path, monkeypatch):
    return repo_maker(tmp_path, monkeypatch)


@pytest.fixture
def repo(make_repo):
    """A repository with a filter for its rules file, and one file that the index holds only as an intent to add"""
    root = make_repo({RULES: "layers: []\n", "a.txt": "a\n", ".gitattributes": ATTRIBUTES.decode()})
    git(root, "config", "filter.upper.smudge", "tr a-z A-Z")
    (root / NEW).write_text("", encoding="utf-8")
    git(root, "add", "-N", NEW)
    return os.fspath(root)


@pytest.fixture
def view(repo):
    """The view of the index, made while git answers"""
    with Objects(repo) as objects:
        yield side_views(repo, git_out(repo, "rev-parse", "HEAD").decode().strip(), objects)["index"]


def git_out(repo, *args) -> bytes:
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, check=True).stdout


# The six questions the view asks through asked_of_git: the text by which the stand-in knows the call, how it is asked, and
# what git answers in the repository above
QUESTIONS = {
    "the top": ("rev-parse --show-toplevel ", lambda repo, view: cli_side_view.places(repo).top, lambda repo: repo),
    "the index": ("ls-files -s -z ", lambda repo, view: sorted(index_entries(repo)[""]),
                  lambda repo: sorted([".gitattributes", ".headrace", "a.txt", NEW])),
    "a record": ("config --type=bool --get ", lambda repo, view: view._record_of("core.bare"), lambda repo: False),
    "the intents": ("ls-files --debug ", lambda repo, view: view._intents_of_the_index(), lambda repo: [NEW]),
    "the attributes": (" check-attr ", lambda repo, view: view._conversions([RULES])[RULES],
                       lambda repo: "git stores it through the filter upper"),
    "a filter's command": ("config --get filter.", lambda repo, view: view._runs("upper"), lambda repo: True),
}
EACH = pytest.mark.parametrize("name", list(QUESTIONS))


def _stopped(name, repo, view) -> str:
    """The sentence CannotRead has for the question; an answer in its place fails the test"""
    with pytest.raises(CannotRead) as stopped:
        answer = QUESTIONS[name][1](repo, view)
        print("ANSWERED:", answer)
    return str(stopped.value)


@EACH
def test_each_question_has_its_answer_while_git_answers(repo, view, name):
    """The control: what is asked below is a question that has an answer"""
    _, ask, answer = QUESTIONS[name]
    assert ask(repo, view) == answer(repo)


# ---------- git gives no answer ----------

@EACH
def test_a_git_that_does_not_answer_within_the_limit_is_no_answer(repo, view, tmp_path, monkeypatch, name):
    """The one that must never read as "no answer was due": such an end has no exit status, and a question whose caller names
    none that is an answer has none to compare it with"""
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "1")
    git_that_fails(monkeypatch, tmp_path / "bin", {QUESTIONS[name][0]: hangs(tmp_path / "pids")})
    assert _stopped(name, repo, view) == JUDGED + LATE.format(seconds=1)
    assert still_running(tmp_path / "pids") == []


@EACH
@pytest.mark.parametrize("action, reason", [(FAILS, WORDS), (KILLED, "it was ended by signal 9"),
                                            ("exit 3", "exit status 3")], ids=["its words", "a signal", "no word"])
def test_a_git_that_fails_is_said_with_its_reason(repo, view, tmp_path, monkeypatch, name, action, reason):
    git_that_fails(monkeypatch, tmp_path / "bin", {QUESTIONS[name][0]: action})
    assert _stopped(name, repo, view) == f"{JUDGED}git failed: {reason}"


@EACH
def test_a_git_that_cannot_be_started_is_said_so(repo, view, tmp_path, monkeypatch, name):
    git_without_its_interpreter(monkeypatch, tmp_path / "bin")
    assert _stopped(name, repo, view) == JUDGED + "cannot start git: No such file or directory"


@EACH
def test_a_git_that_may_not_be_run_is_said_so(repo, view, tmp_path, monkeypatch, name):
    git_without_its_interpreter(monkeypatch, tmp_path / "bin")
    (tmp_path / "bin" / "git").chmod(0o644)
    assert _stopped(name, repo, view) == JUDGED + "cannot start git: Permission denied"


@EACH
def test_a_git_that_is_not_there_is_said_so(repo, view, monkeypatch, name):
    monkeypatch.setenv("PATH", "")
    assert _stopped(name, repo, view) == JUDGED + "cannot start git: No such file or directory"


def test_a_git_that_does_not_answer_while_the_other_side_is_asked_for_a_links_target_stops(make_repo, tmp_path, monkeypatch):
    """Who holds the target of a link (SideView.target_of): the other side holds the name in another letter case, so git's
    record of the volume is asked, and git does not answer: that is CannotRead, within the limit, never "nobody holds it" """
    root = make_repo({"a.txt": "a\n"})
    (root / ".headrace").mkdir()
    (root / RULES).symlink_to("../conf/local.yaml")
    git(root, "add", RULES)
    git(root, "commit", "-qm", "a link to nothing")
    (root / "conf").mkdir()
    (root / "conf" / "Local.yaml").write_text("staged\n", encoding="utf-8")
    git(root, "add", "conf/Local.yaml")
    repo = os.fspath(root)
    with Objects(repo) as objects:
        views = side_views(repo, git_out(repo, "rev-parse", "HEAD").decode().strip(), objects)
        met = views["revision"].look(os.path.join(repo, RULES), True).error
        assert met.place == "conf/local.yaml"
        monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "1")
        git_that_fails(monkeypatch, tmp_path / "bin", {QUESTIONS["a record"][0]: hangs(tmp_path / "pids")})
        with pytest.raises(CannotRead) as stopped:
            print("ANSWERED:", views["revision"].target_of(met, [views["index"]]))
    assert str(stopped.value) == JUDGED + LATE.format(seconds=1)
    assert still_running(tmp_path / "pids") == []


# ---------- git ends with 0 and its answer is not whole ----------

def _first(count: int) -> str:
    """What a stand-in does that gives the first count bytes of git's answer and ends with 0"""
    return f'"$real" "$@" | head -c {count}; exit 0'


def _within_the_last_name(repo, *args) -> str:
    """Whole entries, then a part of the last one's name"""
    return _first(git_out(repo, *args).rindex(b"\0") - 3)


def _fields(count: int):
    """The first count fields of the attributes, each with its NUL"""
    def cut(repo):
        fields = git_out(repo, "check-attr", "-z", "--cached", "filter", "working-tree-encoding", "--", RULES).split(b"\0")
        return _first(sum(len(field) + 1 for field in fields[:count]))
    return cut


ONE_LINE = '"$real" "$@" | tr -d "\\n"; exit 0'  # git's line without its end
INDEX_CUT = "git's list of the files of the index is cut short"
NOT_WHOLE = {
    "the top without its line end": ("the top", ONE_LINE, "git's answer on the root of the repository is cut short"),
    "no top": ("the top", NOTHING, "git's answer on the root of the repository is cut short"),
    "the index in one piece": ("the index", CUT, INDEX_CUT),
    "the index within a name": ("the index", lambda repo: _within_the_last_name(repo, "ls-files", "-s", "-z"), INDEX_CUT),
    "a record within its word": ("a record", "printf tru; exit 0", "git's answer on core.bare is cut short"),
    "a record without its line end": ("a record", "printf true; exit 0", "git's answer on core.bare is cut short"),
    "a record of another word": ("a record", "echo tru; exit 0", "git's answer on core.bare is cut short"),
    "no record": ("a record", NOTHING, "git's answer on core.bare is cut short"),
    "the intents in one piece": ("the intents", CUT, INDEX_CUT),
    "the intents within a name": ("the intents",
                                  lambda repo: _within_the_last_name(repo, "ls-files", "--debug", "-s", "-z"), INDEX_CUT),
    "the intents before their flags": (
        "the intents", lambda repo: _first(git_out(repo, "ls-files", "--debug", "-s", "-z").rindex(b"flags: ") + 7),
        "git ls-files --debug gave no flags"),
    "no attributes": ("the attributes", NOTHING, "git's answer on the attributes of a file is cut short"),
    "one attribute's name": ("the attributes", _fields(2), "git's answer on the attributes of a file is cut short"),
    "one attribute": ("the attributes", _fields(3), "git's answer on the attributes of a file is cut short"),
    "the attributes but a value": ("the attributes", _fields(5), "git's answer on the attributes of a file is cut short"),
    "the attributes in one piece": ("the attributes", CUT, "git's answer on the attributes of a file is cut short"),
    "a filter's command without its line end": (
        "a filter's command", ONE_LINE, "git's answer on filter.upper.smudge is cut short"),
    "no filter's command": ("a filter's command", NOTHING, "git's answer on filter.upper.smudge is cut short"),
}


@pytest.mark.parametrize("case", list(NOT_WHOLE))
def test_an_answer_that_is_not_whole_is_no_answer(repo, view, tmp_path, monkeypatch, case):
    name, action, reason = NOT_WHOLE[case]
    action = action if isinstance(action, str) else action(repo)
    git_that_fails(monkeypatch, tmp_path / "bin", {QUESTIONS[name][0]: action})
    assert _stopped(name, repo, view) == JUDGED + reason


# ---------- pins: what git does answer ----------

# ---------- the intents of the index are read in one pass (L6 of the look of 2026-12-28) ----------

class Counted(bytes):
    """An answer of git that counts the bytes cut out of it, or of a part of it, by a slice, partition or split"""
    handed = 0

    def _cut(self, part: bytes) -> "Counted":
        Counted.handed += len(part)
        return Counted(part)

    def __getitem__(self, key):
        found = super().__getitem__(key)
        return self._cut(found) if isinstance(key, slice) else found

    def partition(self, separator):
        return tuple(self._cut(part) for part in super().partition(separator))

    def split(self, *how):
        return [self._cut(part) for part in super().split(*how)]


def _listed(name: str, intent: bool) -> bytes:
    """An entry as `git ls-files --debug -s -z` lists it"""
    return (f"100644 e69de29bb2d1d6434b8b29ae775ad8c2e48c5391 0\t{name}\0  ctime: 1:1\n  mtime: 1:1\n  dev: 1\tino: 1\n"
            f"  uid: 1\tgid: 1\n  size: 0\tflags: {'20000000' if intent else '0'}\n").encode()


@pytest.mark.parametrize("every", [False, True], ids=["three intents", "every entry an intent"])
@pytest.mark.parametrize("count", [10, 100, 1000])
def test_the_intents_of_the_index_are_read_in_one_pass(count, every):
    """I1: what is cut out of git's answer is never more than the answer. Where the rest of the answer is copied for each
    entry, it is as many times the answer as there are entries"""
    names = [f"n{number:05d}" for number in range(count)]
    intended = names if every else [names[0], names[count // 2], names[-1]]
    out = b"".join(_listed(name, name in intended) for name in names)
    Counted.handed = 0
    assert cli_side_view._intents(Counted(out)) == intended
    assert Counted.handed <= len(out), f"{Counted.handed / len(out):.1f} times the length of the answer"


def test_the_intents_are_given_wherever_they_stand_and_a_name_is_never_read_for_flags():
    """I2, I3: first, in the middle and last; and a name that itself holds the flags of an intent and a line break"""
    trap = "a\n  size: 0\tflags: 20000000\nb"
    out = b"".join(_listed(name, intent) for name, intent in (
        ("first", True), ("x", False), (trap, False), ("the middle", True), ("y", False), ("last", True)))
    assert cli_side_view._intents(out) == ["first", "the middle", "last"]
    assert cli_side_view._intents(_listed(trap, True) + _listed("x", False)) == [trap]


@pytest.mark.parametrize("out, said", [
    (_listed("a", False) + b"100644 e69de29bb2d1d6434b8b29ae775ad8c2e48c5391 0\tcut", CUT_SHORT.format(what=INDEX_FILES)),
    (_listed("a", False) + b"100644 e69de29bb2d1d6434b8b29ae775ad8c2e48c5391 0\tb\0  ctime: 1:1\n",
     "git ls-files --debug gave no flags"),
    (_listed("a", True) + _listed("b", True)[:-1], "git ls-files --debug gave no flags")],
    ids=["cut in the last name", "no flags", "cut in the last flags"])
def test_a_list_of_the_intents_that_is_not_whole_is_an_error(out, said):
    """I4"""
    with pytest.raises(ValueError) as told:
        cli_side_view._intents(out)
    assert str(told.value) == said


def test_an_index_of_no_entry_has_no_intent():
    assert cli_side_view._intents(b"") == []


def test_a_key_that_is_not_set_is_not_set(repo, view):
    """git ends the question with exit status 1, which its caller names as an answer"""
    assert view._record_of("core.protectNTFS") is None
    assert view._runs("a driver without a command") is False


def test_a_git_that_does_not_know_the_option_of_the_attributes_is_remembered(repo, view, tmp_path, monkeypatch):
    git_that_fails(monkeypatch, tmp_path / "bin", {QUESTIONS["the attributes"][0]: "echo 'usage: git' >&2; exit 129"})
    assert view._conversions([RULES]) == {RULES: None} and view.attributes_not_asked is True


@pytest.mark.parametrize("command, runs", [("", False), ("  ", False), ("tr a-z A-Z\ncat", True), ("cat\n", True)],
                         ids=["nothing", "blanks", "a line break", "a line break at its end"])
@pytest.mark.parametrize("key", ["smudge", "process"])
def test_a_filters_command_is_what_its_value_says(repo, view, key, command, runs):
    """`filter.<driver>.smudge=` is the usual way to switch a filter off: git answers one line end, a whole answer. A value may
    hold a line break: it is a command as well"""
    git(repo, "config", f"filter.other.{key}", command)
    assert view._runs("other") is runs


def test_the_index_a_hook_is_handed_is_the_one_that_is_read(repo, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_INDEX_FILE", os.fspath(tmp_path / "index of the hook"))
    assert index_entries(repo) == {"": {}}
    git(repo, "add", "a.txt")
    assert sorted(index_entries(repo)[""]) == ["a.txt"]


def test_the_index_is_asked_with_the_limits_of_a_list(repo, monkeypatch):
    """Every question has the two limits of the command line's calls"""
    seen, real = [], cli_side_objects.run_git

    def noted(args, *more, **named):
        seen.append((named.get("seconds"), named.get("cap")))
        return real(args, *more, **named)
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "77")
    monkeypatch.setattr(cli_side_objects, "run_git", noted)
    assert index_entries(repo)
    assert seen == [(77.0, 1024 * 1024 * 1024)]


# ---------- the two processes of git that are asked one object after another ----------
# The stand-ins end by themselves. CUT is none of them: it prints once git has ended, and git ends with its input, which
# the reader keeps open between two questions

READS = {
    "the kind and size": (SIZES, lambda objects, name: objects.size(name, "HEAD", "a.txt"), 2),
    "the content": (CONTENTS, lambda objects, name: objects.read(name, 100, "HEAD", "a.txt"), ("blob", 2, b"a\n")),
}
EVERY = pytest.mark.parametrize("read", list(READS))
NO_CONTENT_GIVEN = "git did not give every content it was asked for"
NO_SIZE_GIVEN = "git did not give every kind and size it was asked for"


def _object(repo, path="a.txt") -> str:
    return git(repo, "rev-parse", f"HEAD:{path}").strip()


def _not_given(objects, read, name) -> str:
    with pytest.raises(CannotRead) as stopped:
        print("ANSWERED:", READS[read][1](objects, name))
    return str(stopped.value)


@EVERY
def test_each_read_has_its_answer_while_git_answers(repo, read):
    with Objects(repo) as objects:
        assert READS[read][1](objects, _object(repo)) == READS[read][2]


@EVERY
def test_a_process_that_does_not_answer_is_waited_for_no_longer_than_the_limit(repo, tmp_path, monkeypatch, read):
    name = _object(repo)
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "1")
    git_that_fails(monkeypatch, tmp_path / "bin", {READS[read][0]: hangs(tmp_path / "pids")})
    with Objects(repo) as objects:
        assert _not_given(objects, read, name) == JUDGED + LATE.format(seconds=1)
        assert still_running(tmp_path / "pids") == []


@EVERY
def test_after_a_failure_every_later_question_has_the_same_one_and_no_git_is_started(repo, tmp_path, monkeypatch, read):
    names = _object(repo), _object(repo, RULES)
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "1")
    git_that_fails(monkeypatch, tmp_path / "bin", {READS[read][0]: hangs(tmp_path / "pids")})
    with Objects(repo) as objects:
        with pytest.raises(CannotRead):
            READS[read][1](objects, names[0])
        assert _not_given(objects, read, names[1]) == JUDGED + LATE.format(seconds=1)
    assert len((tmp_path / "pids").read_text(encoding="utf-8").split()) == 1


@pytest.mark.parametrize("read, action, reason", [
    ("the content", 'read name; printf "%s blob 40\\nshort" "$name"; exit 0', NO_CONTENT_GIVEN),
    ("the content", 'read name; printf "%s blob 2\\na\\n" "$name"; exit 0', NO_CONTENT_GIVEN),
    ("the content", 'read name; printf "%s blo" "$name"; exit 0', NO_CONTENT_GIVEN),
    ("the content", NOTHING, NO_CONTENT_GIVEN),
    ("the kind and size", 'read name; printf "%s blo" "$name"; exit 0', NO_SIZE_GIVEN),
    ("the kind and size", 'read name; printf "%s blob 2" "$name"; exit 0', NO_SIZE_GIVEN),
    ("the kind and size", NOTHING, NO_SIZE_GIVEN),
], ids=["a content cut short", "a content without its line end", "a header cut short", "no content", "a kind cut short",
        "a size without its line end", "no size"])
def test_an_object_given_in_part_is_not_given(repo, tmp_path, monkeypatch, read, action, reason):
    """git ended with 0. A size without its line end may be the head of a longer one"""
    name = _object(repo)
    git_that_fails(monkeypatch, tmp_path / "bin", {READS[read][0]: action})
    with Objects(repo) as objects:
        assert _not_given(objects, read, name) == JUDGED + reason


@EVERY
@pytest.mark.parametrize("action, reason", [(FAILS, WORDS), (KILLED, "it was ended by signal 9")],
                         ids=["its words", "a signal"])
def test_a_process_that_fails_is_said_with_its_reason(repo, tmp_path, monkeypatch, read, action, reason):
    name = _object(repo)
    git_that_fails(monkeypatch, tmp_path / "bin", {READS[read][0]: action})
    with Objects(repo) as objects:
        assert _not_given(objects, read, name) == f"{JUDGED}git failed: {reason}"


@EVERY
def test_a_process_that_cannot_be_started_is_said_so(repo, tmp_path, monkeypatch, read):
    name = _object(repo)
    git_without_its_interpreter(monkeypatch, tmp_path / "bin")
    with Objects(repo) as objects:
        assert _not_given(objects, read, name) == JUDGED + "cannot start git: No such file or directory"


def test_an_object_git_does_not_hold_ends_no_process(repo):
    """git's answer "missing" is an answer: the sentence is that of every read of a side, and the next one is given"""
    with Objects(repo) as objects:
        for read in READS:
            assert _not_given(objects, read, "0" * 40) == "cannot read HEAD:a.txt"
            assert READS[read][1](objects, _object(repo)) == READS[read][2]


def test_an_object_larger_than_what_is_kept_gives_its_first_bytes_and_its_size(repo, tmp_path):
    """The rest is read and dropped, so that the next answer is read from its beginning"""
    (tmp_path / "large").write_bytes(b"0123456789" * 30000)
    large = git(repo, "hash-object", "-w", os.fspath(tmp_path / "large")).strip()
    with Objects(repo) as objects:
        assert objects.read(large, 7, "HEAD", "large") == ("blob", 300000, b"0123456")
        assert objects.read(_object(repo), 100, "HEAD", "a.txt") == ("blob", 2, b"a\n")
        assert objects.read(large, 300000, "HEAD", "large")[2] == b"0123456789" * 30000


def test_a_revision_whose_name_is_not_ascii_is_asked_for(repo):
    git(repo, "branch", "r\u00e9vision")
    with Objects(repo) as objects:
        assert objects.tree_of("r\u00e9vision", "r\u00e9vision") == git(repo, "rev-parse", "HEAD^{tree}").strip()
