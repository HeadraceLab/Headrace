"""headrace with a git older than the one it was written with, and with a revision that git could read as an option (ledger
rows N-502 and 02-11).

One place gives git a revision as a person typed it (cli_git.commit_named), and git gets the full id of the commit from there
on: an id cannot be read as an option, so no question needs a switch that git 2.20.1 does not know. The stand-ins for an older
git are in git_that_fails; what a git 2.20.1 itself answers is measured outside this suite."""
import json
import os
import re
import shlex
import subprocess
import sys

import pytest

from headrace import Headrace, cli, cli_cycles, cli_git
from headrace.cli_commands import run_pre_commit
from headrace.enforcement import EnforcementLayer

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)
from cycle_projects import write
from git_that_fails import (DIFF, FAILS, NOTHING, UNKNOWN_OPTION, WORDS, answers, git_as_2_20_1, git_that_fails, git_that_is_old,
                            git_written_down, posix_only, usage)
from test_baseline_moves_git_cannot_answer import _project as _with_a_baseline, _renamed

pytestmark = [posix_only, pytest.mark.usefixtures("git_env")]
FILES = {"a.py": "def a():\n    return 1\n", "b.py": "import a\n", "README.md": "one\n", ".gitignore": ".headrace/cache/\n"}
CLOSES = {"a.py": "import b\n\n\ndef a():\n    return 1\n"}  # a.py -> b.py -> a.py
ORDINARY = {"a.py": "def a():\n    return 2\n"}
IGNORES = {".gitignore": ".headrace/cache/\n*.log\n"}  # the base side is then read from an extraction of the revision
RULE = " [rule: dependency_cycles.enabled (built-in defaults)]"
NOT_RUN, NO_COMMIT = "did not run", "no commit to compare with"
LEAK = "--output=LEAK.txt"
FULL_ID = re.compile(r"[0-9a-f]{40}")


def _repo(tmp_path, *init, change=None):
    """Two commits, `first` and `second`; change is staged and not committed"""
    root = write(tmp_path / "repo", FILES)
    git(root, "init", "-q", *init)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    write(root, {"README.md": "two\n"})
    git(root, "commit", "-q", "-a", "-m", "second")
    write(root, change or {})
    git(root, "add", "-A")
    return root


def _run(monkeypatch, capsys, repo, *argv):
    """(exit code, standard output, standard error) of `headrace <argv>` in repo"""
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    capsys.readouterr()
    code = cli.main()
    return (code, *capsys.readouterr())


def _by_name(answer, words="this commit closes"):
    """The new cycle is refused by its name, and the step ran"""
    code, out, err = answer
    assert code == 1 and f"{words} a circular dependency: a.py -> b.py -> a.py" in out, (code, out, err)
    assert NOT_RUN not in out + err and NO_COMMIT not in out + err, (out, err)


def _since(revision):
    return f"the changes since {revision} close"


def _no_leak(repo):
    assert not [name for where in (repo, os.getcwd()) for name in os.listdir(where) if "LEAK" in name]


# ---------- what the option guards, and the words of a revision: green before the mend and after it ----------

@pytest.mark.parametrize("name", ["-x", LEAK])
def test_a_branch_named_like_an_option_is_compared(tmp_path, monkeypatch, capsys, name):
    repo = _repo(tmp_path, change=CLOSES)
    git(repo, "update-ref", f"refs/heads/{name}", "HEAD")
    answer = _run(monkeypatch, capsys, repo, "check", ".", f"--base={name}")
    _by_name(answer, _since(name))
    assert f"Changed since {name}: 1 file\n" in answer[1]
    _no_leak(repo)


def _forms(repo):
    """{a way to write a revision: the full id of its commit}"""
    first, second = (git(repo, "rev-parse", name).strip() for name in ("HEAD~1", "HEAD"))
    git(repo, "tag", "-a", "-m", "a tag", "v1", first)
    return {"v1": first, first[:9]: first, "HEAD~1": first, "@": second, "HEAD^{/first}": first}


def test_every_way_to_write_a_revision_gives_the_answer_of_its_full_id(tmp_path, monkeypatch, capsys):
    repo = _repo(tmp_path, change=CLOSES)
    for revision, commit in _forms(repo).items():
        answers = []
        for each in (revision, commit):
            code, out, err = _run(monkeypatch, capsys, repo, "check", ".", "--base", each)
            assert f"since {each}" in out
            answers.append((code, out.replace(f"since {each}", "since IT"), err))
        assert answers[0] == answers[1], revision
        _by_name(answers[0], _since("IT"))


def test_a_step_that_did_not_run_names_the_revision_as_typed(tmp_path, monkeypatch, capsys):
    """The finding, the line of its record and the line of the log"""
    repo = _repo(tmp_path, change=ORDINARY)
    git_that_fails(monkeypatch, tmp_path / "bin", {DIFF: FAILS})
    code, out, err = _run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD~1")
    line = f"the dependency cycle check of the changes since HEAD~1 did not run: git failed: {WORDS}"
    assert code == 1 and f"{line}; run the check again\n" in out and f"Skipped: {line}\n" in out, out
    assert f"WARNING: {line}\n" in err, err
    assert not FULL_ID.search(out + err), (out, err)


def test_a_commit_s_step_that_did_not_run_keeps_its_words(tmp_path, monkeypatch, capsys):
    repo = _repo(tmp_path, change=ORDINARY)
    head = git(repo, "rev-parse", "HEAD").strip()
    git_that_fails(monkeypatch, tmp_path / "bin", {DIFF: FAILS})
    code, out, err = _run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    line = f"the dependency cycle check of this commit did not run: git failed: {WORDS}"
    assert code == 1 and f"- {line}; run the commit again{RULE}\n" in out and f"Skipped: {line}\n" in out, out
    assert f"WARNING: the dependency cycle check of the changes since {head} did not run: git failed: {WORDS}\n" in err, err


@pytest.mark.parametrize("change", [CLOSES, {**CLOSES, **IGNORES}], ids=["compared", "extracted"])
def test_a_repository_whose_ids_have_64_digits(tmp_path, monkeypatch, capsys, change):
    try:
        repo = _repo(tmp_path, "--object-format=sha256", change=change)
    except subprocess.CalledProcessError as error:
        pytest.skip(f"this git makes no repository with sha256: {error.stderr.decode().splitlines()[:1]}")
    assert len(git(repo, "rev-parse", "HEAD").strip()) == 64
    _by_name(_run(monkeypatch, capsys, repo, "pre-commit", "--staged"))
    _by_name(_run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD"), _since("HEAD"))


# ---------- a git that is too old is named ----------

OLD_LINE = f"git failed: {UNKNOWN_OPTION} (this is git 2.11.0; Headrace is tested with git 2.20.1 and newer)"
NAMES = " --name-only "
VERSION = " version "


def _asked(file, words="git version 2.11.0"):
    """The version is answered, and that it was asked is written to file"""
    return f"echo asked >> {shlex.quote(str(file))}; {answers(words)}"


def test_a_commit_with_a_git_that_is_too_old_names_it_and_the_way_on(tmp_path, monkeypatch, capsys):
    """The way on keeps a retry, and says first what must change"""
    repo = _repo(tmp_path, change=ORDINARY)
    git_that_is_old(monkeypatch, tmp_path / "bin")
    code, out, err = _run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    line = f"the dependency cycle check of this commit did not run: {OLD_LINE}"
    assert code == 1 and f"- {line}; install a newer git, then run the commit again{RULE}\n" in out, (out, err)
    assert f"Skipped: {line}\n" in out, out


def test_the_changes_since_a_revision_with_a_git_that_is_too_old(tmp_path, monkeypatch, capsys):
    repo = _repo(tmp_path, change=ORDINARY)
    git_that_is_old(monkeypatch, tmp_path / "bin")
    code, out, err = _run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")
    line = f"the dependency cycle check of the changes since HEAD did not run: {OLD_LINE}"
    assert code == 1 and f"(a.py) {line}; install a newer git, then run the check again\n" in out, (out, err)
    assert f"Skipped: {line}\n" in out and "Suggestion: do what the message says, or " in out, out


def test_the_list_of_changed_files_with_a_git_that_is_too_old_is_one_line(tmp_path, monkeypatch, capsys):
    repo = _repo(tmp_path, change=ORDINARY)
    git_that_fails(monkeypatch, tmp_path / "bin", {VERSION: answers("git version 2.11.0"), NAMES: usage(UNKNOWN_OPTION)})
    assert _run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD") == (2, "", f"error: {OLD_LINE}\n")


def test_the_hooks_commands_and_safe_write_name_it_too(tmp_path, monkeypatch, capsys):
    repo = _repo(tmp_path)
    git_that_fails(monkeypatch, tmp_path / "bin", {VERSION: answers("git version 2.11.0"), " rev-parse ": usage(UNKNOWN_OPTION)})
    code, out, err = _run(monkeypatch, capsys, repo, "hooks", "status")
    assert code == 1 and OLD_LINE in out + err, (code, out, err)
    refused = EnforcementLayer(str(repo)).safe_write("a.py", "x = 1\n")
    assert not refused["success"] and OLD_LINE in json.dumps(refused), refused


@pytest.mark.parametrize("version", ["2.20.1", "2.54.0 (Apple Git-157)", "2.100.0", "2.20.1.windows.1", "3.0"])
def test_a_git_that_is_not_too_old_is_not_named(tmp_path, monkeypatch, capsys, version):
    """The numbers are compared, not the text: 2.100 is newer than 2.20"""
    _words_of_today(tmp_path, monkeypatch, capsys, answers(f"git version {version}"))


@pytest.mark.parametrize("action", [FAILS, NOTHING, answers("git version unknown"), answers("version 2.11.0")],
                         ids=["fails", "says nothing", "no number", "another form"])
def test_a_version_that_is_not_told_is_not_named(tmp_path, monkeypatch, capsys, action):
    _words_of_today(tmp_path, monkeypatch, capsys, action)


def _words_of_today(tmp_path, monkeypatch, capsys, version, failure=usage(UNKNOWN_OPTION), words=UNKNOWN_OPTION):
    """Both roads give git's line alone and the retry; then the one line where the list of files fails"""
    repo = _repo(tmp_path, change=ORDINARY)
    path = os.environ["PATH"]
    git_that_fails(monkeypatch, tmp_path / "bin", {VERSION: version, DIFF: failure})
    code, out, _ = _run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    line = f"the dependency cycle check of this commit did not run: git failed: {words}"
    assert code == 1 and f"- {line}; run the commit again{RULE}\n" in out, out
    code, out, _ = _run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")
    line = f"the dependency cycle check of the changes since HEAD did not run: git failed: {words}"
    assert code == 1 and f"(a.py) {line}; run the check again\n" in out, out
    monkeypatch.setenv("PATH", path)
    git_that_fails(monkeypatch, tmp_path / "bin", {VERSION: version, NAMES: failure})
    assert _run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD") == (2, "", f"error: git failed: {words}\n")


@pytest.mark.parametrize("status", [128, 1])
def test_another_status_does_not_ask_for_the_version(tmp_path, monkeypatch, capsys, status):
    asked = tmp_path / "asked"
    _words_of_today(tmp_path, monkeypatch, capsys, _asked(asked), f"echo '{WORDS}' >&2; exit {status}", WORDS)
    assert not asked.exists()


def test_the_version_is_not_asked_without_a_failure(tmp_path, monkeypatch, capsys):
    repo, calls = _repo(tmp_path, change=ORDINARY), tmp_path / "calls"
    git_written_down(monkeypatch, tmp_path / "bin", calls)
    for argv in (["pre-commit", "--staged"], ["check", ".", "--base", "HEAD"]):
        assert _run(monkeypatch, capsys, repo, *argv)[0] == 0
    made = calls.read_text(encoding="utf-8").splitlines()
    assert any(DIFF in line for line in made) and not [line for line in made if VERSION in f"{line} "], made


def test_the_version_is_asked_once_for_a_failure(tmp_path, monkeypatch, capsys):
    repo, asked = _repo(tmp_path, change=ORDINARY), tmp_path / "asked"
    git_that_fails(monkeypatch, tmp_path / "bin", {VERSION: _asked(asked), DIFF: usage(UNKNOWN_OPTION)})
    assert _run(monkeypatch, capsys, repo, "pre-commit", "--staged")[0] == 1
    assert asked.exists() and asked.read_text(encoding="utf-8") == "asked\n"


# ---------- one place, and the id of the commit on every road ----------

def _calls(file):
    """[(exit status, the arguments without the directory of the call)] of the calls that were handed to the real git"""
    made = [line.split(" ") for line in file.read_text(encoding="utf-8").splitlines()]
    return [(int(status), words[2:] if words[:1] == ["-C"] else words) for status, *words in made]


def _compared(file):
    """The comparison was made, and git answered it"""
    made = [words for status, words in _calls(file) if status == 0 and "--raw" in words and DIFF.strip() in words]
    assert made, file.read_text(encoding="utf-8")


def _passes(answer, calls):
    """The command passes, and not because nothing was compared"""
    code, out, err = answer
    assert code == 0 and NOT_RUN not in out + err and NO_COMMIT not in out + err, (code, out, err)
    _compared(calls)


@pytest.mark.parametrize("name", ["plain", "-x", LEAK])
def test_a_branch_named_like_an_option_is_read_from_an_extraction_too(tmp_path, monkeypatch, capsys, name):
    repo = _repo(tmp_path, change={**CLOSES, **IGNORES})
    git(repo, "update-ref", f"refs/heads/{name}", "HEAD")
    _by_name(_run(monkeypatch, capsys, repo, "check", ".", f"--base={name}"), _since(name))
    _no_leak(repo)


@pytest.mark.parametrize("more", [{}, IGNORES], ids=["compared", "extracted"])
@pytest.mark.parametrize("change", [CLOSES, ORDINARY], ids=["a new cycle", "none"])
def test_a_revision_that_excludes_a_commit_is_compared_as_that_commit(tmp_path, monkeypatch, capsys, change, more):
    """git answers ^<id> for ^HEAD, and compares with that commit"""
    repo, calls = _repo(tmp_path, change={**change, **more}), tmp_path / "calls"
    code, out, err = _run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")
    git_written_down(monkeypatch, tmp_path / "bin", calls)
    answer = _run(monkeypatch, capsys, repo, "check", ".", "--base=^HEAD")
    assert answer == (code, out.replace("since HEAD", "since ^HEAD"), err), answer
    if change is CLOSES:
        _by_name(answer, _since("^HEAD"))
    else:
        _passes(answer, calls)


@pytest.fixture
def broken_once(tmp_path, monkeypatch):
    """Commit `old` holds the cycle, `fix` breaks it (its tag: fixed), and the working tree closes it again"""
    root = write(tmp_path / "repo", {**FILES, **CLOSES})
    git(root, "init", "-q")
    for number, (message, change) in enumerate((("old", {}), ("fix", {"a.py": FILES["a.py"]}))):
        for who in ("AUTHOR", "COMMITTER"):
            monkeypatch.setenv(f"GIT_{who}_DATE", f"2026-01-0{number + 1}T12:00:00 +0000")
        write(root, change)
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", message)
    git(root, "tag", "-a", "-m", "a tag", "fixed")
    return write(root, CLOSES)


@pytest.mark.parametrize("revision", [":/old|fix", "^:/old|fix", "HEAD^{/fix}", "HEAD^{/old|fix}", "fixed", "^fixed"])
def test_nothing_is_appended_to_the_revision_as_typed(broken_once, monkeypatch, capsys, revision):
    """`:/text` takes everything to its end for the text to look for: with a ^{commit} after it, `:/old|fix` named `old`"""
    _by_name(_run(monkeypatch, capsys, broken_once, "check", ".", f"--base={revision}"), _since(revision))


def test_a_text_to_look_for_names_its_commit(tmp_path, monkeypatch, capsys):
    """git knows `:/first`; it was called unknown for the ^{commit} appended to it"""
    repo = _repo(tmp_path, change=CLOSES)
    _by_name(_run(monkeypatch, capsys, repo, "check", ".", "--base=:/first"), _since(":/first"))


@pytest.mark.parametrize("revision", [":/no such text", "HEAD^{tree}", "HEAD:a.py", "HEAD~1..HEAD", "HEAD^!", "", " HEAD", "a" * 40])
def test_what_names_no_commit_is_unknown(tmp_path, monkeypatch, capsys, revision):
    repo = _repo(tmp_path, change=CLOSES)
    assert _run(monkeypatch, capsys, repo, "check", ".", f"--base={revision}") == (
        2, "", f"error: git does not know the revision {revision}, or does not hold the commit it names\n")


@pytest.mark.parametrize("value", ["HEAD", "-x", "^" + "a" * 40, "a" * 39, "a" * 41, "a" * 63, "a" * 65, "a" * 40 + "\n",
                                   "\n" + "a" * 40, "A" * 40, "g" * 40, "\u0661" * 40, "", None])
def test_what_is_no_full_id_is_refused(value):
    with pytest.raises(ValueError):
        cli_git.full_id(value)


@pytest.mark.parametrize("value", ["0123456789abcdef" * 2 + "0" * 8, "0123456789abcdef" * 4], ids=["40", "64"])
def test_a_full_id_comes_back(value):
    assert cli_git.full_id(value) == value


@pytest.mark.parametrize("more", [{}, IGNORES], ids=["compared", "extracted"])
def test_the_revision_as_typed_goes_to_git_once(tmp_path, monkeypatch, capsys, more):
    repo, calls = _repo(tmp_path, change={**CLOSES, **more}), tmp_path / "calls"
    git(repo, "branch", "topic")
    git_written_down(monkeypatch, tmp_path / "bin", calls)
    _by_name(_run(monkeypatch, capsys, repo, "check", ".", "--base", "topic"), _since("topic"))
    named = [words for _, words in _calls(calls) if "topic" in " ".join(words)]
    assert named == [["rev-parse", "--verify", "--quiet", "--end-of-options", "topic"]]  # alone: nothing is appended


@pytest.mark.parametrize("answer, said", [("printf abc; exit 0", "git's answer on the revision HEAD is cut short"),
                                          (answers("abc"), "git's answer on the revision HEAD is no full id: abc"),
                                          (answers("^^" + "a" * 40), "git's answer on the revision HEAD is no full id: ^^" + "a" * 40)],
                         ids=["cut", "no id", "two signs"])
@pytest.mark.parametrize("question", ["--end-of-options HEAD ", "^{commit} "], ids=["the revision", "its commit"])
def test_an_answer_that_is_no_id_is_one_line(tmp_path, monkeypatch, capsys, question, answer, said):
    repo = _repo(tmp_path, change=ORDINARY)
    git_that_fails(monkeypatch, tmp_path / "bin", {question: answer})
    assert _run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD") == (2, "", f"error: {said}\n")


def test_the_changes_since_a_revision_without_its_id_are_an_error_and_no_empty_answer(tmp_path):
    repo = _repo(tmp_path, change=CLOSES)
    for missing in (None, "HEAD", ""):
        with pytest.raises(ValueError):
            cli_cycles.base_findings(Headrace(str(repo)), repo, "HEAD", missing)


# ---------- git 2.20.1: the comparison runs ----------

gits = pytest.mark.parametrize("stand_in", [git_as_2_20_1, git_written_down], ids=["as 2.20.1", "as it is"])


@pytest.fixture
def judged(tmp_path, monkeypatch, capsys):
    """judged(stand_in, change, *argv, staged=True, road=None): (the answer over change with that git, the file of its calls)"""
    def judge(stand_in, change, *argv, staged=True, hook=False):
        repo, calls = _repo(tmp_path, change=change), tmp_path / "calls"
        if not staged:
            git(repo, "reset", "-q")
        stand_in(monkeypatch, tmp_path / "bin", calls)
        if hook:  # what the hook calls; a hook that `git commit` starts finds git's own program first, not the stand-in
            monkeypatch.chdir(repo)
            return (run_pre_commit(staged=True), *capsys.readouterr()), calls
        return _run(monkeypatch, capsys, repo, *argv), calls
    return judge


@gits
@pytest.mark.parametrize("more", [{}, IGNORES], ids=["compared", "extracted"])
def test_a_commit_that_closes_a_new_cycle_is_refused_by_name(judged, stand_in, more):
    answer, calls = judged(stand_in, {**CLOSES, **more}, "pre-commit", "--staged")
    _by_name(answer)
    _compared(calls)


@gits
@pytest.mark.parametrize("more", [{}, IGNORES], ids=["compared", "extracted"])
def test_the_changes_since_a_revision_that_close_a_new_cycle_are_refused_by_name(judged, stand_in, more):
    answer, calls = judged(stand_in, {**CLOSES, **more}, "check", ".", "--base", "HEAD")
    _by_name(answer, _since("HEAD"))
    _compared(calls)


@gits
@pytest.mark.parametrize("road", ["staged", "hook", "tree"])
def test_an_ordinary_commit_passes(judged, stand_in, road):
    if road == "hook":
        _passes(*judged(stand_in, ORDINARY, hook=True))
    elif road == "staged":
        _passes(*judged(stand_in, ORDINARY, "pre-commit", "--staged"))
    else:
        _passes(*judged(stand_in, ORDINARY, "pre-commit", staged=False))


@gits
def test_ordinary_changes_since_a_revision_pass(judged, stand_in):
    _passes(*judged(stand_in, ORDINARY, "check", ".", "--base", "HEAD"))


@gits
def test_ordinary_changes_since_a_revision_have_no_word_of_the_step_among_skipped_checks(judged, stand_in):
    (code, out, err), calls = judged(stand_in, ORDINARY, "check", ".", "--base", "HEAD", "--format", "json")
    _passes((code, out, err), calls)
    assert not [note for note in json.loads(out)["skipped_checks"] if "cycle" in note], out


@gits
def test_a_commit_of_a_document_alone_passes(judged, stand_in):
    _passes(*judged(stand_in, {"README.md": "three\n"}, "pre-commit", "--staged"))


@gits
def test_the_entries_of_a_renamed_file_move(tmp_path, monkeypatch, capsys, stand_in):
    repo = _with_a_baseline(tmp_path / "repo", monkeypatch, capsys)
    _renamed(repo)
    stand_in(monkeypatch, tmp_path / "bin", tmp_path / "calls")
    code, out, err = _run(monkeypatch, capsys, repo, "baseline", "--update")
    assert code == 0 and "moved the entries of 1 file: net.py -> web.py (git)" in out, (out, err)
    assert "warning" not in out + err, (out, err)
