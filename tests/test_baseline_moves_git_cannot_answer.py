"""headrace baseline --update while git cannot say which files were renamed (ledger row N-428, cell P5 of the line "a git that
cannot answer"). The entries of a renamed file were taken out as "fixed", with no word, and the next check did not pass. They
stay as they were now, and the command says so, why, and that it is to be run again before the baseline is committed (the
ruling P5, reading (iii)). Where git is not there, or the project is in no repository, or no commit holds the baseline,
nothing was asked that could fail: as before, with no word."""
import json
import shutil
import sys

import pytest

from headrace import cli

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)
from cycle_projects import write
from git_that_fails import (CUT, FAILS, KILLED, NO_TOOLS, NOTHING, WORDS, git_that_fails, git_without_its_interpreter,
                            hangs, harm, posix_only, still_running)

pytestmark = posix_only
BASELINE = ".headrace/baseline.json"
RULES = "language: python\nforbidden_packages: [requests, httpx]\ntest_presence:\n  enabled: false\n"
BODY = "".join(f"\n\ndef f{n}():\n    return {n}\n" for n in range(12))
NET = "import requests\nimport httpx\n" + BODY
TOP, LAST, RENAMES = "--show-toplevel ", " rev-list -1 ", " --name-status "
CALLS = {"the root": TOP, "the commit of the baseline": LAST, "the renames": RENAMES}
GONE = "git could not be asked for renames ("
WAY_ON = "run headrace baseline --update again before you commit the baseline, or name the move with --moved"


def _run(monkeypatch, capsys, root, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def _project(root, monkeypatch, capsys, **files):
    """A project whose baseline is committed: net.py has two entries"""
    write(root, {".headrace/rules.yaml": RULES, ".gitignore": ".headrace/cache/\n", "net.py": NET, "a.py": "A = 1\n", **files})
    git(root, "init", "-q")
    assert _run(monkeypatch, capsys, root, "baseline")[0] == 0
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    return root


def _renamed(root, new="web.py", text=NET + "\nLAST = 1\n"):
    """net.py is new now, with one line more, as git mv puts it"""
    (root / "net.py").rename(root / new)
    write(root, {new: text})
    git(root, "add", "-A")


@pytest.fixture
def repo(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    root = _project(tmp_path / "repo", monkeypatch, capsys)
    _renamed(root)
    return root


def _files(root):
    """{file: the number of its entries} of the baseline"""
    held = {}
    for entry in json.loads((root / BASELINE).read_text(encoding="utf-8"))["findings"]:
        held[entry["file"]] = held.get(entry["file"], 0) + 1
    return held


def _kept(outcome, root, reason=GONE):
    code, out = outcome
    said = [line for line in out.splitlines() if line.startswith("warning: kept ")]
    assert code == 0 and len(said) == 1, out
    assert said[0].startswith(f"warning: kept 2 entries of 1 file as they were: {reason}"), said
    assert said[0].endswith(f"): net.py; {WAY_ON}"), said
    assert "removed 0 fixed" in out and _files(root)["net.py"] == 2, out


def test_the_control_moves_the_entries(repo, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, repo, "baseline", "--update")
    assert code == 0 and "moved the entries of 1 file: net.py -> web.py (git)" in out and "warning" not in out, out
    assert _files(repo) == {"web.py": 2} and _run(monkeypatch, capsys, repo, "check", ".")[0] == 0


def test_a_clone_without_trees_whose_origin_is_gone_keeps_the_entries(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """N-428 as it was measured: nothing is damaged, and git cannot fetch what the question for the last commit needs"""
    origin = _project(tmp_path / "origin", monkeypatch, capsys)
    (tmp_path / "empty.gitconfig").write_text("[uploadpack]\n\tallowFilter = true\n\tallowAnySHA1InWant = true\n",
                                              encoding="utf-8")
    write(origin, {"a.py": "A = 2\n"})
    git(origin, "commit", "-q", "-a", "-m", "second")
    git(tmp_path, "clone", "-q", "--no-local", "--filter=tree:0", f"file://{origin}", str(tmp_path / "clone"))
    shutil.move(str(origin), str(tmp_path / "moved"))
    clone = tmp_path / "clone"
    _renamed(clone)
    _kept(_run(monkeypatch, capsys, clone, "baseline", "--update"), clone, GONE + "git failed: fatal: ")
    code, out = _run(monkeypatch, capsys, clone, "baseline", "--update", "--moved", "net.py", "web.py")
    assert code == 0 and "moved the entries of 1 file: net.py -> web.py (--moved)" in out, out
    assert _files(clone) == {"web.py": 2} and _run(monkeypatch, capsys, clone, "check", ".")[0] == 0


@pytest.mark.parametrize("action, reason", [(FAILS, f"git failed: {WORDS}"), (NO_TOOLS, "git failed: xcrun: error: "),
                                            (KILLED, "git failed: it was ended by signal 9")],
                         ids=["128", "1", "a signal"])
@pytest.mark.parametrize("call", CALLS)
def test_each_call_that_fails_keeps_the_entries_and_the_next_run_moves_them(repo, tmp_path, monkeypatch, capsys, call,
                                                                            action, reason):
    git_that_fails(monkeypatch, tmp_path / "bin", {CALLS[call]: action})
    _kept(_run(monkeypatch, capsys, repo, "baseline", "--update"), repo, GONE + reason)
    shutil.rmtree(tmp_path / "bin")  # git is well again
    code, out = _run(monkeypatch, capsys, repo, "baseline", "--update")
    assert code == 0 and "moved the entries of 1 file: net.py -> web.py (git)" in out and "warning" not in out, out
    assert _files(repo) == {"web.py": 2} and _run(monkeypatch, capsys, repo, "check", ".")[0] == 0


@pytest.mark.parametrize("call, action, reason", [
    (TOP, NOTHING, "git's answer on the root of the repository is cut short"),
    (LAST, "printf abc; exit 0", "git's answer on the last change of the baseline is cut short"),
    (RENAMES, CUT, "git's list of the renames is cut short"),
    (RENAMES, "printf 'R100\\0net.py\\0'; exit 0", "git's list of the renames is cut short")],
    ids=["no root", "a part of a commit", "a cut name", "a record without its end"])
def test_a_short_answer_is_a_failure(repo, tmp_path, monkeypatch, capsys, call, action, reason):
    git_that_fails(monkeypatch, tmp_path / "bin", {call: action})
    _kept(_run(monkeypatch, capsys, repo, "baseline", "--update"), repo, GONE + reason)


def test_a_lost_commit_of_head_is_a_failure(repo, monkeypatch, capsys):
    """git ends with 128 there too, as before a first commit"""
    harm(repo, git(repo, "rev-parse", "HEAD").strip(), "removed")
    _kept(_run(monkeypatch, capsys, repo, "baseline", "--update"), repo, GONE + "git failed: fatal: ")


@pytest.mark.parametrize("call", CALLS)
def test_the_limit_binds_each_call_and_no_child_is_left(repo, tmp_path, monkeypatch, capsys, call):
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "3")
    git_that_fails(monkeypatch, tmp_path / "bin", {CALLS[call]: hangs(tmp_path / "pids")})
    _kept(_run(monkeypatch, capsys, repo, "baseline", "--update"), repo,
          GONE + "git failed: it did not answer within 3 seconds")
    assert still_running(tmp_path / "pids") == []


def test_a_git_that_cannot_be_started_is_a_failure(repo, tmp_path, monkeypatch, capsys):
    place = tmp_path / "bin"
    place.mkdir()
    (place / "git").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (place / "git").chmod(0o644)
    monkeypatch.setenv("PATH", str(place))
    _kept(_run(monkeypatch, capsys, repo, "baseline", "--update"), repo, GONE + "cannot start git: Permission denied")


def test_a_git_whose_interpreter_is_gone_is_a_failure_and_not_no_git(repo, tmp_path, monkeypatch, capsys):
    """The system says "not found" of its start too: the entries were taken out as fixed, with no word"""
    git_without_its_interpreter(monkeypatch, tmp_path / "bin")
    _kept(_run(monkeypatch, capsys, repo, "baseline", "--update"), repo,
          GONE + "cannot start git: No such file or directory")


# ---------- what is no failure ----------

def _as_before(outcome, root):
    code, out = outcome
    assert code == 0 and "removed 2 fixed" in out and "warning" not in out and "net.py" not in _files(root), out


def test_without_a_git_program_there_is_no_word(repo, tmp_path, monkeypatch, capsys):
    (tmp_path / "none").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    _as_before(_run(monkeypatch, capsys, repo, "baseline", "--update"), repo)


def test_in_no_repository_there_is_no_word(repo, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    shutil.rmtree(repo / ".git")
    _as_before(_run(monkeypatch, capsys, repo, "baseline", "--update"), repo)


def test_a_baseline_no_commit_holds_has_no_word(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    root = _project(tmp_path / "repo", monkeypatch, capsys)
    git(root, "rm", "-q", "--cached", BASELINE)
    git(root, "commit", "-q", "--amend", "-m", "without the baseline")
    (root / "net.py").unlink()
    _as_before(_run(monkeypatch, capsys, root, "baseline", "--update"), root)


def test_before_the_first_commit_there_is_no_word(repo, monkeypatch, capsys):
    """git ends with 128 there: whether HEAD has a commit is decided in one place, not by those words"""
    git(repo, "update-ref", "-d", "HEAD")
    _as_before(_run(monkeypatch, capsys, repo, "baseline", "--update"), repo)


@pytest.mark.parametrize("how", ["--moved", "the same content"])
def test_what_is_moved_without_git_asks_nothing_of_it(tmp_path, git_env, monkeypatch, capsys, how):  # noqa: F811
    root = _project(tmp_path / "repo", monkeypatch, capsys)
    _renamed(root, text=NET + ("\nLAST = 1\n" if how == "--moved" else ""))
    git_that_fails(monkeypatch, tmp_path / "bin", {text: FAILS for text in CALLS.values()})
    code, out = _run(monkeypatch, capsys, root, "baseline", "--update",
                     *(("--moved", "net.py", "web.py") if how == "--moved" else ()))
    assert code == 0 and "moved the entries of 1 file: net.py -> web.py" in out and "warning" not in out, out
    assert _files(root) == {"web.py": 2}


def test_only_what_git_was_asked_about_is_kept_and_the_rest_is_updated(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """b.py moved with its content, c.py was mended, and old.py was deleted for good, which cannot be told from a rename"""
    root = _project(tmp_path / "repo", monkeypatch, capsys, **{"b.py": "import requests\n", "c.py": "import httpx\n",
                                                                "old.py": "import httpx\nB = 1\n"})
    _renamed(root)
    (root / "b.py").rename(root / "d.py")
    (root / "old.py").unlink()
    write(root, {"c.py": "C = 1\n"})
    git_that_fails(monkeypatch, tmp_path / "bin", {LAST: FAILS})
    code, out = _run(monkeypatch, capsys, root, "baseline", "--update")
    assert code == 0 and "b.py -> d.py (same content)" in out and "removed 1 fixed" in out, out
    assert f"kept 3 entries of 2 files as they were: {GONE}git failed: {WORDS}): net.py, old.py; {WAY_ON}" in out, out
    assert _files(root) == {"d.py": 1, "net.py": 2, "old.py": 1}
    shutil.rmtree(tmp_path / "bin")
    code, out = _run(monkeypatch, capsys, root, "baseline", "--update")
    assert code == 0 and "removed 1 fixed" in out and _files(root) == {"d.py": 1, "web.py": 2}, out


# ---------- --force, and the rest that stays ----------

def test_force_takes_today_s_findings_and_says_that_no_move_was_looked_for(repo, tmp_path, monkeypatch, capsys):
    git_that_fails(monkeypatch, tmp_path / "bin", {LAST: FAILS})
    code, out = _run(monkeypatch, capsys, repo, "baseline", "--force")
    said = [line for line in out.splitlines() if line.startswith("warning: ")]
    assert said == [f"warning: the new path of 1 file that no longer exists was not looked for: {GONE}git failed: {WORDS}): "
                    "net.py"] and code == 0, out
    assert _files(repo) == {"web.py": 2} and _run(monkeypatch, capsys, repo, "check", ".")[0] == 0


def test_force_of_another_file_keeps_the_entries_and_says_so(repo, tmp_path, monkeypatch, capsys):
    git_that_fails(monkeypatch, tmp_path / "bin", {LAST: FAILS})
    code, out = _run(monkeypatch, capsys, repo, "baseline", "--force", "--only", "a.py")
    assert f"warning: kept 2 entries of 1 file as they were: {GONE}git failed: {WORDS}): net.py; {WAY_ON}" in out, out
    assert _files(repo) == {"net.py": 2} and code == 0


def _changed_twice(tmp_path, monkeypatch, capsys):
    """net.py became web.py, and an entry of another file is gone too, so that the update writes other content; run while
    git fails"""
    root = _project(tmp_path / "repo", monkeypatch, capsys, **{"c.py": "import httpx\n"})
    _renamed(root)
    write(root, {"c.py": "C = 1\n"})
    git(root, "add", "-A")
    git_that_fails(monkeypatch, tmp_path / "bin", {LAST: FAILS})
    code, out = _run(monkeypatch, capsys, root, "baseline", "--update")
    assert code == 0 and "kept 2 entries of 1 file" in out and _files(root) == {"net.py": 2}, out
    shutil.rmtree(tmp_path / "bin")
    return root


def test_run_again_before_the_commit_the_entries_are_moved(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    root = _changed_twice(tmp_path, monkeypatch, capsys)
    code, out = _run(monkeypatch, capsys, root, "baseline", "--update")
    assert code == 0 and "net.py -> web.py (git)" in out and _files(root) == {"web.py": 2}, out


@pytest.mark.parametrize("named", [False, True], ids=["git alone", "--moved"])
def test_committed_first_git_names_no_rename_any_more_and_the_option_does(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                          capsys, named):
    """The rest that stays (CONFIG.md, section 15, says it): git is asked for the renames since the commit that last changed
    the baseline, and that commit holds the rename now. The entries then go as fixed, unless the move is named"""
    root = _changed_twice(tmp_path, monkeypatch, capsys)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "the rename and the baseline")
    code, out = _run(monkeypatch, capsys, root, "baseline", "--update", *(("--moved", "net.py", "web.py") if named else ()))
    assert code == 0 and ("net.py -> web.py (--moved)" if named else "removed 2 fixed") in out, out
    assert _files(root) == ({"web.py": 2} if named else {})


def test_a_repository_whose_name_ends_with_a_blank_has_its_renames(repo, monkeypatch, capsys):
    place = repo.parent / "in" / "repo "
    place.parent.mkdir()
    repo.rename(place)
    code, out = _run(monkeypatch, capsys, place, "baseline", "--update")
    assert code == 0 and "net.py -> web.py (git)" in out and _files(place) == {"web.py": 2}, out


def test_lines_a_setting_of_the_user_adds_to_git_log_reach_no_answer(repo, tmp_path, monkeypatch, capsys):
    """A stand-in: git log answers with a line more here, as it is known (not measured) to do for a signed commit under
    log.showSignature. The last commit of the baseline is asked by a plumbing command, which no such setting changes"""
    git_that_fails(monkeypatch, tmp_path / "bin", {" log ": 'echo "a line of a setting"; exec "$real" "$@"'})
    code, out = _run(monkeypatch, capsys, repo, "baseline", "--update")
    assert code == 0 and "net.py -> web.py (git)" in out and "warning" not in out, out


def test_force_of_a_part_names_the_gone_files_it_replaced_too(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    root = _project(tmp_path / "repo", monkeypatch, capsys, **{"a/one.py": "import httpx\nONE = 1\n"})
    _renamed(root)
    (root / "a" / "one.py").rename(root / "a" / "uno.py")
    write(root, {"a/uno.py": "import httpx\nONE = 1\nLAST = 1\n"})
    git_that_fails(monkeypatch, tmp_path / "bin", {LAST: FAILS})
    code, out = _run(monkeypatch, capsys, root, "baseline", "--force", "--only", "a")
    assert code == 0 and f"kept 2 entries of 1 file as they were: {GONE}git failed: {WORDS}): net.py; {WAY_ON}" in out, out
    assert ("warning: the new path of 1 file that no longer exists was not looked for: "
            f"{GONE}git failed: {WORDS}): a/one.py") in out.splitlines(), out
    assert _files(root) == {"a/uno.py": 1, "net.py": 2}


# ---------- neighbours, pinned ----------

def test_a_rename_across_directories_is_moved(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    root = _project(tmp_path / "repo", monkeypatch, capsys)
    (root / "pkg" / "deep").mkdir(parents=True)
    _renamed(root, new="pkg/deep/web.py")
    code, out = _run(monkeypatch, capsys, root, "baseline", "--update")
    assert code == 0 and "net.py -> pkg/deep/web.py (git)" in out and _files(root) == {"pkg/deep/web.py": 2}, out


def test_two_files_that_change_places_ask_nothing_of_git(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """Neither path is gone: each file is judged under its own name"""
    root = _project(tmp_path / "repo", monkeypatch, capsys, **{"b.py": "import httpx\n"})
    write(root, {"net.py": "import httpx\n", "b.py": NET})
    git_that_fails(monkeypatch, tmp_path / "bin", {text: FAILS for text in CALLS.values()})
    code, out = _run(monkeypatch, capsys, root, "baseline", "--update")
    assert code == 0 and "removed 1 fixed" in out and "warning" not in out, out
    assert _files(root) == {"b.py": 1, "net.py": 1}


def test_without_a_work_tree_the_entries_wait_and_force_takes_them_out(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """git's failure lasts there, so a file deleted for good keeps its entries until --force of its path"""
    root = _project(tmp_path / "repo", monkeypatch, capsys)
    git(root, "config", "core.bare", "true")
    (root / "net.py").unlink()
    for _ in range(2):
        _kept(_run(monkeypatch, capsys, root, "baseline", "--update"), root,
              GONE + "git failed: fatal: this operation must be run in a work tree")
    code, out = _run(monkeypatch, capsys, root, "baseline", "--force", "--only", "net.py")
    assert code == 0 and _files(root) == {}, out
