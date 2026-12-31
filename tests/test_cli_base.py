"""`headrace check [<path>] --base <ref>`: only the files that differ from the git revision (git diff --name-only
--diff-filter=ACMR <ref>: the working tree against the revision, staged and unstaged changes alike) and the untracked
files git does not ignore, within the path, of those check <dir> would check; the result is check's over that list in
every format, with the revision and the number of files stated (a text line, the key `base`). Real repositories under
tmp_path."""
import sys
import json
import subprocess

import pytest

from conformance.entry_calls import cli
from headrace.cli import EXIT_ERROR

BAD = "def BadName():\n    return 1\n"
GOOD = "def good_value():\n    return 1\n"


def _git(root, *argv):
    return subprocess.run(["git", "-C", str(root), *argv], check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
                       "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)
    root = tmp_path / "repo"
    for rel, text in {"pyproject.toml": "", ".gitignore": "ignored.py\nbuild/\n", "src/old.py": GOOD,
                      "src/kept.py": BAD, "src/gone.py": GOOD, "src/moved.py": GOOD, "src/both.py": GOOD,
                      "lib/other.py": GOOD}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    _git(tmp_path, "init", "-q", str(root))
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "first")
    _git(root, "tag", "v1")
    return root


def _change(root):
    """A rename, a file with a space, a staged and an unstaged change of one file, an untracked file, an ignored
    file, a deleted file"""
    _git(root, "mv", "src/moved.py", "src/renamed.py")
    (root / "src" / "with space.py").write_text(BAD, encoding="utf-8")
    _git(root, "add", "src/with space.py")
    (root / "src" / "both.py").write_text(BAD, encoding="utf-8")
    _git(root, "add", "src/both.py")
    (root / "src" / "both.py").write_text(BAD + "\nVALUE = 1\n", encoding="utf-8")
    (root / "src" / "new.py").write_text(BAD, encoding="utf-8")
    (root / "ignored.py").write_text(BAD, encoding="utf-8")
    (root / "build").mkdir()
    (root / "build" / "out.py").write_text(BAD, encoding="utf-8")
    (root / "src" / "gone.py").unlink()
    (root / "lib" / "other.py").write_text(BAD, encoding="utf-8")


def _checked(root, *argv):
    code, out = cli(root, "check", *argv, "--format", "json")
    data = json.loads(out)
    return code, data, [entry["file"] for entry in data["files"]]


EXPECTED = ["lib/other.py", "src/both.py", "src/new.py", "src/renamed.py", "src/with space.py"]


def test_the_changed_files_are_checked_and_no_other(repo):
    _change(repo)
    code, data, files = _checked(repo, ".", "--base", "HEAD")
    assert sorted(files) == EXPECTED
    assert data["base"] == {"revision": "HEAD", "files": len(EXPECTED)}
    assert code == (0 if data["go_ahead"] else 1)


def test_the_result_is_that_of_check_over_the_list(repo):
    """The same verdicts, violations and counts as check <dir> gives for these files (the others removed)"""
    _change(repo)
    _, based, _ = _checked(repo, ".", "--base", "HEAD")
    _, whole, _ = _checked(repo, ".")
    assert based["files"] == [entry for entry in whole["files"] if entry["file"] in EXPECTED]
    assert based["violations"] == [v for v in whole["violations"] if v["file"] in EXPECTED]


def test_a_sub_directory_as_path(repo):
    _change(repo)
    assert sorted(_checked(repo, "lib", "--base", "HEAD")[2]) == ["lib/other.py"]


def test_a_changed_file_as_path_answers_as_check_file_with_the_stated_fact(repo):
    """check <file> --base: check <file>'s words, plus the line and the key of the stated fact (review finding 7)"""
    _change(repo)
    for fmt in ("text", "markdown", "json"):
        plain = cli(repo, "check", "src/both.py", "--format", fmt)[1]
        based = cli(repo, "check", "src/both.py", "--base", "HEAD", "--format", fmt)[1]
        if fmt == "json":
            assert json.loads(based) == {**json.loads(plain), "base": {"revision": "HEAD", "files": 1}}
        else:
            line = "Changed since HEAD: 1 file" if fmt == "text" else "**Changed since**: HEAD, 1 file"
            assert line in based and based.replace(line + ("\n" if fmt == "text" else "\n\n"), "", 1) == plain


def test_an_unchanged_file_as_path_says_so_in_a_file_s_words_and_passes(repo):
    """The note and the verdict speak of the file, not of a directory (second review)"""
    _change(repo)
    code, out, err = _error(repo, "src/kept.py", "--base", "HEAD")
    words = "src/kept.py did not change since HEAD, or check does not select it"
    assert code == 0 and err == f"note: {words}; nothing was checked\n"
    assert f"Verdict: \u23ed\ufe0f not checked: {words}" in out and "no file under" not in out
    assert "Changed since HEAD: 0 files" in out
    assert json.loads(cli(repo, "check", "src/kept.py", "--base", "HEAD", "--format", "json")[1])["summary"] == (
        f"\u23ed\ufe0f not checked: {words}")


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_a_changed_symlink_is_neither_checked_nor_counted(repo):
    """A changed path that is a symlink is not checked, as pre-commit checks no staged symlink: what changed is the
    link (second review)"""
    (repo / "src" / "old.py").unlink()
    (repo / "src" / "old.py").symlink_to("kept.py")
    (repo / "src" / "both.py").write_text(BAD, encoding="utf-8")
    _, data, files = _checked(repo, ".", "--base", "HEAD")
    assert files == ["src/both.py"] and data["base"]["files"] == 1


def test_git_runs_in_the_c_locale_for_the_messages_it_reads(repo, monkeypatch):
    """"not a git repository" is read from git's message: git runs with LC_ALL=C for these calls (second review)"""
    from headrace import children, cli_git
    seen = []
    real = children.run_once

    def spy(cmd, *args, **kwargs):
        seen.append((cmd[3:5] if cmd[1] == "-C" else cmd[1:3], (kwargs.get("env") or {}).get("LC_ALL")))
        return real(cmd, *args, **kwargs)

    monkeypatch.setattr(children, "run_once", spy)
    cli_git.changed_since(repo, "HEAD", ".")
    assert seen and all(locale == "C" for _, locale in seen), seen


def test_base_files_counts_the_changed_files_checked_and_not_checked(repo):
    """docs/API.md: the changed files handed to the check, the checked and the not checked together (finding 5)"""
    (repo / ".headrace").mkdir()
    (repo / ".headrace" / "rules.yaml").write_text("exemptions:\n- pattern: src/new.py\n  reason: generated\n",
                                                 encoding="utf-8")
    _change(repo)
    _, data, files = _checked(repo, ".", "--base", "HEAD")
    assert data["base"]["files"] == len(files) == data["files_checked"] + data["files_not_checked"]["total"]
    assert data["files_not_checked"]["total"] == 1


def test_the_baseline_entries_of_files_deleted_since_the_revision_count_as_fixed(repo):
    """The deletion is part of the change (finding 6): fixed counts the deleted file's entries in every format that
    carries the counts, as check <dir> counts a file that no longer exists"""
    cli(repo, "baseline", ".")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "baseline")
    entries = json.loads((repo / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["findings"]
    known = sum(1 for entry in entries if entry["file"] == "src/kept.py")
    assert known
    (repo / "src" / "kept.py").unlink()
    (repo / "src" / "old.py").write_text(BAD, encoding="utf-8")
    _, data, _ = _checked(repo, ".", "--base", "HEAD")
    whole = _checked(repo, ".")[1]["baseline"]
    assert data["baseline"]["fixed"] == whole["fixed"] and data["baseline"]["fixed"] >= known
    sarif = json.loads(cli(repo, "check", ".", "--base", "HEAD", "--format", "sarif")[1])
    assert sarif["runs"][0]["invocations"][0]["properties"]["baseline"] == data["baseline"]


def _baseline_entries(repo, rel):
    entries = json.loads((repo / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["findings"]
    return sum(1 for entry in entries if entry["file"] == rel)


def _with_baseline(repo):
    cli(repo, "baseline", ".")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "baseline")


def test_a_file_moved_away_since_the_revision_counts_as_deleted(repo):
    """git lists a move as a rename; its old path's entries are fixed, as check <dir> counts them (second review,
    R1). Mutant: rename detection on the call that lists the deletions"""
    _with_baseline(repo)
    (repo / "other").mkdir()
    _git(repo, "mv", "src/kept.py", "other/kept.py")
    (repo / "src" / "old.py").write_text(BAD, encoding="utf-8")  # a changed file under src, so that src has a result
    based = _checked(repo, "src", "--base", "HEAD")[1]
    assert based["baseline"]["fixed"] == _checked(repo, "src")[1]["baseline"]["fixed"] >= _baseline_entries(
        repo, "src/kept.py") > 0
    assert _checked(repo, ".", "--base", "HEAD")[2] == ["other/kept.py", "src/old.py"]  # the moved file: its new path


def test_a_pure_rename_keeps_the_findings_known_at_the_new_path(repo):
    """A file moved and not changed is judged against its old path's entries by its content digest, at every gate
    (baseline identities v4, design section 9; the lead lifted the earlier known limit): check --base marks its
    findings known, the counts carry moved_from, nothing is new and nothing is fixed. Mutant: no content pairing for
    a file without entries of its own (new and fixed both the old path's entry count)"""
    _with_baseline(repo)
    known = _baseline_entries(repo, "src/kept.py")
    _git(repo, "mv", "src/kept.py", "src/kept_renamed.py")
    data = _checked(repo, ".", "--base", "HEAD")[1]
    marks = [v.get("baseline") for v in data["violations"] if v["file"] == "src/kept_renamed.py"]
    assert len(marks) == known > 0 and set(marks) == {"known"}
    assert data["baseline"]["new"] == data["baseline"]["fixed"] == 0
    assert data["baseline"]["moved_from"] == {"src/kept_renamed.py": "src/kept.py"}
    assert _checked(repo, ".", "--base", "HEAD")[2] == ["src/kept_renamed.py"]


def test_only_the_files_deleted_since_the_revision_count_as_fixed(repo):
    """A file deleted before the revision is no change of this run: check <dir> counts its entries, --base does not
    (second review, R2). Mutant: every vanished file's entries"""
    _with_baseline(repo)
    known = _baseline_entries(repo, "src/kept.py")
    _git(repo, "rm", "-q", "src/kept.py")
    _git(repo, "commit", "-qm", "kept.py deleted")
    (repo / "src" / "old.py").write_text(BAD, encoding="utf-8")
    based = _checked(repo, ".", "--base", "HEAD")[1]["baseline"]["fixed"]
    assert _checked(repo, ".")[1]["baseline"]["fixed"] - based == known > 0


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_a_type_change_is_a_change(repo):
    """--diff-filter=ACMRT: a symlink replaced by a file is checked (finding 8)"""
    (repo / "src" / "link.py").symlink_to("old.py")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "link")
    (repo / "src" / "link.py").unlink()
    (repo / "src" / "link.py").write_text(BAD, encoding="utf-8")
    assert _checked(repo, ".", "--base", "HEAD")[2] == ["src/link.py"]


@pytest.mark.skipif(sys.platform == "win32", reason="relies on shebang execution")
def test_another_git_failure_is_reported_with_git_s_own_line(repo, tmp_path, monkeypatch):
    """Neither "not a repository" nor "unknown revision": the line of git that says the failure (finding 8), not a
    warning written before it (the look's k3r1b-7)"""
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "git").write_text("#!/bin/sh\necho 'warning: a file' >&2\necho 'fatal: something else broke' >&2\necho second >&2\nexit 128\n",
                              encoding="utf-8")
    (fake / "git").chmod(0o755)
    monkeypatch.setenv("PATH", str(fake))
    code, out, err = _error(repo, ".", "--base", "HEAD")
    assert code == 2 and out == "" and err == "error: git failed: fatal: something else broke\n"


@pytest.mark.parametrize("revision", ["v1", "HEAD~1"], ids=["tag", "parent"])
def test_a_tag_and_a_parent_as_revision(repo, revision):
    (repo / "src" / "later.py").write_text(BAD, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "second")
    assert _checked(repo, ".", "--base", revision)[2] == ["src/later.py"]


def test_a_detached_head(repo):
    (repo / "src" / "later.py").write_text(BAD, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "second")
    _git(repo, "checkout", "-q", "--detach", "HEAD")
    (repo / "src" / "kept.py").write_text(BAD + "\nVALUE = 2\n", encoding="utf-8")
    assert _checked(repo, ".", "--base", "HEAD~1")[2] == ["src/kept.py", "src/later.py"]


def test_the_rules_select_as_for_check_dir(repo):
    """A changed file outside the scope and an exempt one are listed as not checked, as check <dir> does them"""
    (repo / ".headrace").mkdir()
    (repo / ".headrace" / "rules.yaml").write_text("scope: [\"src/**\"]\nexemptions:\n- pattern: src/new.py\n"
                                                 "  reason: generated\n", encoding="utf-8")
    _change(repo)
    code, data, files = _checked(repo, ".", "--base", "HEAD")
    assert "lib/other.py" in files and "src/new.py" in files
    assert data["files_not_checked"]["by_kind"] == {"exempt": 1, "outside the scope": 1}


def test_no_file_changed_says_so_and_passes(repo):
    code, out = cli(repo, "check", ".", "--base", "HEAD")
    assert code == 0
    assert "Changed since HEAD: 0 files" in out
    code, data, files = _checked(repo, ".", "--base", "HEAD")
    assert code == 0 and files == [] and data["base"] == {"revision": "HEAD", "files": 0}


def test_the_text_and_markdown_outputs_state_the_revision(repo):
    _change(repo)
    assert "Changed since HEAD: 5 files" in cli(repo, "check", ".", "--base", "HEAD")[1]
    assert "**Changed since**: HEAD, 5 files" in cli(repo, "check", ".", "--base", "HEAD", "--format", "markdown")[1]
    sarif = json.loads(cli(repo, "check", ".", "--base", "HEAD", "--format", "sarif")[1])
    assert sarif["runs"][0]["invocations"][0]["properties"]["base"] == {"revision": "HEAD", "files": 5}


def test_without_base_the_key_and_the_line_are_absent(repo):
    _change(repo)
    assert "base" not in _checked(repo, ".")[1]
    assert "Changed since" not in cli(repo, "check", ".")[1]


def _error(root, *argv):
    import contextlib
    import io
    from headrace import cli as cli_module
    import os
    import sys
    err, saved, cwd = io.StringIO(), sys.argv, os.getcwd()
    sys.argv = ["headrace", "check", *argv]
    try:
        os.chdir(root)
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()) as out:
            code = cli_module.main()
    finally:
        sys.argv = saved
        os.chdir(cwd)
    return code, out.getvalue(), err.getvalue()


def test_a_revision_git_does_not_know(repo):
    code, out, err = _error(repo, ".", "--base", "no-such-ref")
    assert code == EXIT_ERROR == 2 and out == ""
    assert err == "error: git does not know the revision no-such-ref, or does not hold the commit it names\n"


def test_outside_a_git_repository(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    root = tmp_path / "plain"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    code, out, err = _error(root, ".", "--base", "HEAD")
    assert code == 2 and out == ""
    assert err == "error: check --base needs a git repository, and . is not in one\n"


def test_when_git_cannot_be_run(repo, monkeypatch):
    monkeypatch.setenv("PATH", str(repo / "no-bin"))
    code, out, err = _error(repo, ".", "--base", "HEAD")
    assert code == 2 and out == ""
    assert err == "error: the git command was not found; check --base needs git on PATH\n"


def test_pre_commit_does_not_change(repo):
    """The git calls are shared with pre-commit, whose list and output stay as they were"""
    _change(repo)
    code, out = cli(repo, "pre-commit", "--staged")
    assert "src/with space.py" in out and "src/both.py" in out and "src/new.py" not in out
