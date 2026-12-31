"""A git that cannot say whether it ignores the baseline is never read as "not ignored" (the designer's answer 11 of
2026-12-22 on a limit of git: "a note where the call only adds information"; the lead's ruling of 2026-12-26 on
n101a-1 and n101a-2). Two states are no failure and say nothing: there is no git program on the search path, and the
project lies in no repository. Every other outcome that is no clean answer gives one note that says why, in git's own
words or by the limit: in `headrace rules check` (text and JSON), in `headrace baseline` and in the rules_problems of
the MCP tool enforcement_status. Where git has said that it ignores the baseline and only the question after it
failed, the warning is given with what is known.

Real failures where git can be brought to them in a repository of the test's own; a stand-in of children.run_once for
the ones that need a stalled or a broken git."""
import json
import os
import sys

import pytest

from _ignored_baseline import BASELINE, git, git_env, make_project, of_git, printed, says_no_repository  # noqa: F401
from headrace import Headrace, children
from headrace.config_lint import lint_rules
from headrace.tools.enforcement_tools import EnforcementStatusTool

from git_that_fails import search_gives, untold

NOTE = "git could not be asked whether it ignores .headrace/baseline.json, so that is not known: {why}"


@pytest.fixture
def root(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    project = make_project(tmp_path / "p", monkeypatch, capsys)
    yield project
    if (project / ".git").is_dir():
        os.chmod(project / ".git", 0o755)  # closed by a test: it can be removed again


def _said(root):
    return [finding["message"] for finding in lint_rules(root) if of_git([finding["message"]])]


def _damaged_index(root, monkeypatch):
    git(root, "add", "src")
    (root / ".git" / "index").write_bytes(b"not an index\n")
    return "index file smaller than expected"


def _refused_owner(root, monkeypatch):
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")  # git's own switch for its tests of this refusal
    return "detected dubious ownership in repository at "


def _broken_configuration(root, monkeypatch):
    with open(root / ".git" / "config", "a", encoding="utf-8") as config:
        config.write("[core\n")
    return "bad config line "


def _directory_of_git_gone(root, monkeypatch):
    """A .git file that names a directory that is not there: a repository there was, unlike "no repository" """
    os.rename(root / ".git", root.parent / "moved")
    (root / ".git").write_text(f"gitdir: {(root.parent / 'gone').as_posix()}\n", encoding="utf-8")
    return "not a git repository: "


UNUSED = "not a git repository (or any of the parent directories): .git (git cannot use a .git at {place})"


def _no_head(root, monkeypatch):
    """git passes over such a directory and says that there is no repository (n101b-1)"""
    (root / ".git" / "HEAD").unlink()
    assert says_no_repository(root)
    return UNUSED.format(place=".git")


def _git_directory_closed(root, monkeypatch):
    if sys.platform == "win32" or os.geteuid() == 0:
        pytest.skip("a mode that closes a directory (POSIX, not root)")
    os.chmod(root / ".git", 0)
    assert says_no_repository(root)
    return UNUSED.format(place=".git")


FAILURES = [_damaged_index, _refused_owner, _broken_configuration, _directory_of_git_gone, _no_head,
            _git_directory_closed]


@pytest.mark.parametrize("fail", FAILURES, ids=lambda fail: fail.__name__.strip("_"))
def test_a_failure_of_git_is_said_in_git_s_words_in_every_output(root, monkeypatch, capsys, fail):
    words = fail(root, monkeypatch)
    said = _said(root)
    assert len(said) == 1 and said[0].startswith(NOTE.format(why="")) and words in said[0], said
    assert "\n" not in said[0] and "fatal:" not in said[0]
    assert of_git(printed(monkeypatch, capsys, root, "rules", "check", ".")[1]) == [f"warning: {said[0]}"]
    found = json.loads("\n".join(printed(monkeypatch, capsys, root, "rules", "check", ".", "--format", "json")[1]))
    finding = {"level": "warning", "message": said[0], "file": BASELINE}
    assert [f for f in found if of_git([f["message"]])] == [finding]
    status, lines = printed(monkeypatch, capsys, root, "baseline", ".", "--force")
    assert status == 0 and of_git(lines) == [f"warning: {said[0]}"]
    assert finding in EnforcementStatusTool().execute_tool(Headrace(str(root)), {})["rules_problems"]


def _answers(monkeypatch, *outcomes):
    """The children that are git give these outcomes in turn, then the last again; None: the real child. The list of
    what was asked, each question as (its arguments, its options), is given back"""
    real, asked = children.run_once, []

    def run_once(argv, **options):
        if os.path.basename(argv[0]) not in ("git", "git.exe"):
            return real(argv, **options)
        outcome = outcomes[min(len(asked), len(outcomes) - 1)]
        asked.append((list(argv), options))
        return real(argv, **options) if outcome is None else outcome
    monkeypatch.setattr(children, "run_once", run_once)
    return asked


RECORD = b".gitignore\x001\x00*.json\x00./.headrace/baseline.json\x00"


@pytest.mark.parametrize("outcome, why", [
    (children.TimedOut("tree"), "it did not answer within 10 seconds"),
    (children.OverOutput("tree"), "its answer is longer than 1048576 bytes"),
    (children.NotStarted(children.CANNOT_START, "Exec format error"), "it cannot be started (Exec format error)"),
    (children.NotStarted(children.MISSING, "No such file or directory"),
     "it cannot be started (No such file or directory)"),
    (children.Finished(-9), "it was ended by signal 9"),
    (children.Finished(3), "it ended with exit status 3 and gave no reason"),
    (children.Finished(1), "it ended with exit status 1 and gave no reason"),
    (children.Finished(1, b"", b"xcrun: error: invalid active developer path\n"),
     "xcrun: error: invalid active developer path"),
    (children.Finished(128, b"", b"warning: a warning first\nfatal: the reason\nand more\n"), "the reason"),
    (children.Finished(128, b"", b"fatal: bad config line 1 in file caf\xe9/config\n"),
     "bad config line 1 in file caf\udce9/config"),
    (children.Finished(128, b"", b"fatal: unknown repository extensions found:\n\tnosuch\n\tnorthis\n"),
     "unknown repository extensions found: nosuch, northis"),
    (children.Finished(128, b"", b"fatal: the reason:\nhint: a line of its own\n"), "the reason:"),
    (children.Finished(0, b""), "its answer is not in the form expected"),
    (children.Finished(0, RECORD + RECORD), "its answer is not in the form expected")],
    ids=["limit", "output", "start", "gone", "signal", "status", "one-without-a-reason", "one-with-a-reason",
         "words", "words-not-utf-8", "names-after-a-colon", "a-colon-alone", "empty", "two-records"])
def test_an_outcome_that_is_no_clean_answer_is_said_with_its_reason(root, monkeypatch, outcome, why):
    _answers(monkeypatch, outcome)
    assert _said(root) == [NOTE.format(why=why)]


def test_bytes_that_are_not_utf_8_raise_nothing_where_the_system_decodes_strictly(root, monkeypatch):
    """n101b-x3: on Windows os.fsdecode raises for such bytes; a rule file saved in an old code page gives them"""
    real = os.fsdecode
    monkeypatch.setattr(os, "fsdecode", lambda name: name.decode("utf-8", "surrogatepass") if isinstance(name, bytes)
                        else real(name))
    _answers(monkeypatch, children.Finished(0, b".gitignore\x001\x00caf\xe9*\x00./.headrace/baseline.json\x00"),
             children.Finished(0, b"\n"))
    said = _said(root)
    assert len(said) == 1 and "(.gitignore:1: caf\udce9*)" in said[0], said


def test_a_git_directory_the_caller_names_and_that_is_not_there_is_said(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                         capsys):
    """GIT_DIR: git has other words for it than for "no repository", also where no .git stands on the way"""
    root = make_project(tmp_path / "p", monkeypatch, capsys, repository=False)
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "nothing"))
    assert _said(root) == [NOTE.format(why=f"not a git repository: '{tmp_path / 'nothing'}'")]


def test_a_damaged_repository_above_the_project_is_said_too(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    top = tmp_path / "top"
    top.mkdir()
    git(top, "init", "-q")
    root = make_project(top / "sub", monkeypatch, capsys, repository=False)
    (top / ".git" / "HEAD").unlink()
    assert says_no_repository(root) and _said(root) == [NOTE.format(why=UNUSED.format(place="../.git"))]


def test_where_it_cannot_be_told_whether_a_git_stands_that_is_said(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """git says that it finds no repository, and the search for a .git it cannot use meets an error: never taken for "none",
    which says nothing. The state is made by hand"""
    root = make_project(tmp_path / "p", monkeypatch, capsys, repository=False)
    search_gives(monkeypatch, untold)
    assert says_no_repository(root)
    assert _said(root) == [NOTE.format(why="it cannot be told whether a .git stands at or above the project "
                                           "(Permission denied)")]


def test_a_git_past_the_bound_of_the_file_system_is_looked_for_where_git_looks(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                                capsys):
    """GIT_DISCOVERY_ACROSS_FILESYSTEM: the value is handed on to the search (a second file system would be needed for more)"""
    root = make_project(tmp_path / "p", monkeypatch, capsys, repository=False)
    search_gives(monkeypatch, lambda across: "../.git" if across else None)
    assert _said(root) == []
    monkeypatch.setenv("GIT_DISCOVERY_ACROSS_FILESYSTEM", "1")
    said = _said(root)
    assert len(said) == 1 and said[0].endswith("(git cannot use a .git at ../.git)"), said


def test_the_limit_is_the_row_of_the_table_of_limits(root, monkeypatch):
    asked = _answers(monkeypatch, children.TimedOut("tree"))
    monkeypatch.setitem(children.LIMITS, "git ignore time", children.LIMITS["git ignore time"]._replace(default=2.5))
    assert _said(root) == [NOTE.format(why="it did not answer within 2.5 seconds")]
    assert [options["seconds"] for _, options in asked] == [2.5]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no permission to run a file")
def test_a_git_that_may_not_be_run_is_said(root, tmp_path, monkeypatch):
    place = tmp_path / "bin"
    place.mkdir()
    (place / "git").write_text("no program\n", encoding="utf-8")
    monkeypatch.setenv("PATH", str(place))
    assert _said(root) == [NOTE.format(why="it cannot be started (Permission denied)")]


def test_where_git_said_ignored_and_the_next_question_fails_the_warning_is_given(root, monkeypatch, capsys):
    """What is known is said: the rule and the command that works; where the project lies in its repository is not, so
    the rule's file is given as git gave it, and the sentence says from where"""
    expected = (".headrace/baseline.json is ignored by git (.headrace/.gitignore:4: *.json), so it is not committed "
                "beside the rules file: commit it once with `git add -f -- .headrace/baseline.json`, or change that rule "
                "(the path of the command from the project directory, the file of the rule from the top of the "
                "repository: git could not say where the project lies in it: it did not answer within 10 seconds)")
    asked = _answers(monkeypatch, None, children.TimedOut("tree"))
    assert _said(root) == [expected] and len(asked) == 2
    del asked[:]
    assert of_git(printed(monkeypatch, capsys, root, "baseline", ".", "--force")[1]) == [f"warning: {expected}"]


@pytest.mark.skipif(sys.platform == "win32", reason="no such name on Windows")
def test_whether_a_name_with_a_sign_of_a_pattern_is_tracked_is_a_question_that_can_fail_too(tmp_path, git_env,  # noqa: F811
                                                                                            monkeypatch, capsys):
    """The rule applies, and whether git tracks the file by that very name is not known: the note, never silence"""
    rel = ".headrace/known[1].json"
    root = make_project(tmp_path / "q", monkeypatch, capsys, file=rel)
    asked = _answers(monkeypatch, None, children.TimedOut("tree"))
    assert _said(root) == [NOTE.replace(BASELINE, rel).format(why="it did not answer within 10 seconds")]
    assert len(asked) == 2


# ---------- the two states that are no failure ----------

def test_without_a_git_program_nothing_is_said(root, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    assert _said(root) == []


def test_without_a_repository_nothing_is_said_whatever_the_language(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """No repository is known by git's own words, asked for in English (LC_ALL=C for that child)"""
    root = make_project(tmp_path / "p", monkeypatch, capsys, repository=False)
    monkeypatch.setenv("LC_ALL", "sv_SE.UTF-8")
    asked = _answers(monkeypatch, None)
    assert _said(root) == []
    assert [(options.get("env") or {}).get("LC_ALL") for _, options in asked] == ["C"]


def test_a_baseline_git_does_not_ignore_costs_one_question(root, monkeypatch):
    git(root, "add", "-f", BASELINE)
    asked = _answers(monkeypatch, None)
    assert _said(root) == [] and len(asked) == 1
