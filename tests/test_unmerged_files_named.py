"""pre-commit --staged names the files that git's index lists as unmerged and ends with 1 (ledger row N-459; the designer's P3 of
2026-12-28, section 3: it "replaces the current "no files to check" and exit 0; git itself refuses a plain commit there"). The other
staged files are checked as ever."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

import headrace

from conflict_texts import JAVASCRIPT
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: a fixture)
from git_that_fails import CUT, FAILS, WORDS, git_that_fails, posix_only
from old_side_unread import STAGED, judged, project, put

pytestmark = pytest.mark.usefixtures("git_env")
A, js = "src/a.js", JAVASCRIPT.file
RESOLVE = "; resolve each conflict and stage the result with git add"
BASE_FILES = {A: js("a"), "README.md": "one\n", "src/d.js": js("d"), "sub/keep.js": js("keep")}


def _line(*paths):
    head = "1 file is" if len(paths) == 1 else f"{len(paths)} files are"
    return f"❌ {head} unmerged in git's index: {', '.join(paths)}{RESOLVE}"


def _named(outcome, *paths):
    """Exit code 1, the files named once on one line, and no word of a run that passed or had nothing to do"""
    code, out = outcome
    assert out.splitlines().count(_line(*paths)) == 1 and out.count("unmerged") == 1, out
    assert code == 1 and "check passed" not in out and "no files to check" not in out and "did not run" not in out, out
    return out


def _unmerged(tmp_path, ours, theirs, how=("merge", "other"), before=BASE_FILES, rules="", name="repo"):
    """A repository in which git left what it could not merge; ours and theirs: the files each branch writes, None to delete one"""
    root = project(tmp_path, before, language="javascript", rules=rules, name=name)
    for branch, files in (("other", theirs), ("ours", ours)):
        git(root, "checkout", "-q", "-b", branch, *(() if branch == "other" else ("other~1",)))
        put(root, files)
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", branch)
    done = subprocess.run(["git", "-C", str(root), *how], capture_output=True, text=True)
    assert done.returncode == 1 and git(root, "ls-files", "--unmerged"), done
    return root


def _in_a(tmp_path, **more):
    return _unmerged(tmp_path, {A: js("a", number=1)}, {A: js("a", number=2)}, **more)


def _staged(monkeypatch, capsys, repo):
    """pre-commit --staged over the index as it is (judged adds nothing)"""
    return run(monkeypatch, capsys, repo, "pre-commit", "--staged")


# ---------- named ----------

def test_a_merge_with_nothing_else_staged(tmp_path, monkeypatch, capsys):
    assert _named(_staged(monkeypatch, capsys, _in_a(tmp_path)), A).strip() == _line(A)


def test_another_staged_file_is_checked_all_the_same(tmp_path, monkeypatch, capsys):
    repo = _in_a(tmp_path)
    put(repo, {"src/d.js": js("d", number=1)})
    git(repo, "add", "src/d.js")
    out = _named(_staged(monkeypatch, capsys, repo), A)
    assert "Thresholds" in out and "check did not pass" not in out, out


def test_the_finding_of_another_staged_file_is_not_lost(tmp_path, monkeypatch, capsys):
    repo = _in_a(tmp_path, rules="forbidden_packages: [lodash]\n")
    put(repo, {"src/d.js": "import 'lodash';\n" + js("d")})
    git(repo, "add", "src/d.js")
    out = _named(_staged(monkeypatch, capsys, repo), A)
    assert "❌ src/d.js: 1 error" in out and "check did not pass: 1 file does not pass (src/d.js)" in out, out


def test_a_file_that_no_check_reads(tmp_path, monkeypatch, capsys):
    repo = _unmerged(tmp_path, {"README.md": "two\n"}, {"README.md": "three\n"})
    _named(_staged(monkeypatch, capsys, repo), "README.md")


@pytest.mark.parametrize("ours, theirs", [(js("a", number=1), None), (None, js("a", number=2))], ids=["by them", "by us"])
def test_a_file_changed_on_one_side_and_deleted_on_the_other(tmp_path, monkeypatch, capsys, ours, theirs):
    """It holds no marks"""
    _named(_staged(monkeypatch, capsys, _unmerged(tmp_path, {A: ours}, {A: theirs})), A)


def test_a_file_renamed_on_both_sides(tmp_path, monkeypatch, capsys):
    """Three paths, each at one stage of the index"""
    text = "".join(f"export const m{n} = {n};\n" for n in range(20))
    repo = _unmerged(tmp_path, {A: None, "src/x.js": text}, {A: None, "src/y.js": text}, before={**BASE_FILES, A: text})
    _named(_staged(monkeypatch, capsys, repo), A, "src/x.js", "src/y.js")


def test_a_cherry_pick(tmp_path, monkeypatch, capsys):
    _named(_staged(monkeypatch, capsys, _in_a(tmp_path, how=("cherry-pick", "other"))), A)


def test_a_stash_that_was_popped(tmp_path, monkeypatch, capsys):
    root = project(tmp_path, BASE_FILES, change={A: js("a", number=1)}, language="javascript")
    git(root, "stash")
    put(root, {A: js("a", number=2)})
    git(root, "commit", "-q", "-a", "-m", "another")
    assert subprocess.run(["git", "-C", str(root), "stash", "pop"], capture_output=True).returncode == 1
    _named(_staged(monkeypatch, capsys, root), A)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows allows no line break in a name")
def test_from_a_subdirectory_with_names_that_need_care(tmp_path, monkeypatch, capsys):
    """The paths from the root of the repository, on one line"""
    odd = "src/b lank \n \u00e9.js"
    repo = _unmerged(tmp_path, {A: js("a", number=1), odd: js("b", number=1)}, {A: js("a", number=2), odd: js("b", number=2)})
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    _named(_staged(monkeypatch, capsys, repo / "sub"), A, "src/b lank \\n \u00e9.js")


# ---------- what stays ----------

def test_after_git_add_the_resolution_is_checked_as_ever(tmp_path, monkeypatch, capsys):
    repo = _in_a(tmp_path)
    put(repo, {A: js("a", number=3)})
    code, out = judged(monkeypatch, capsys, repo, STAGED) if git(repo, "add", A) == "" else (1, "")
    assert "unmerged" not in out and "check passed" in out and code == 0, out


def test_marks_that_were_added_are_no_unmerged_file(tmp_path, monkeypatch, capsys):
    repo = _in_a(tmp_path)
    git(repo, "add", "-A")
    code, out = _staged(monkeypatch, capsys, repo)
    assert "unmerged" not in out and "a whole merge conflict stands in the file" in out and code == 1, out


@pytest.mark.parametrize("state", ["both changed", "beside a staged file", "no source file", "deleted"])
def test_without_staged_no_word_of_unmerged_files(tmp_path, monkeypatch, capsys, state):
    repo = {"no source file": lambda: _unmerged(tmp_path, {"README.md": "two\n"}, {"README.md": "three\n"}),
            "deleted": lambda: _unmerged(tmp_path, {A: None}, {A: js("a", number=2)})}.get(state, lambda: _in_a(tmp_path))()
    if state == "beside a staged file":
        put(repo, {"src/d.js": js("d", number=1)})
        git(repo, "add", "src/d.js")
    assert "unmerged" not in run(monkeypatch, capsys, repo, "pre-commit")[1]


def test_with_nothing_staged_and_nothing_unmerged_there_is_one_line(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, BASE_FILES, language="javascript")
    assert _staged(monkeypatch, capsys, repo) == (0, "no files to check\n")


def test_git_itself_refuses_the_commit_before_the_hook(tmp_path):
    """git commit -a stages the marks and reaches the hook, which refuses them for what they are"""
    from headrace.hooks import GitHooks
    repo = _in_a(tmp_path)
    assert GitHooks(str(repo)).install(["pre-commit"])["success"]
    env = dict(os.environ, PYTHONPATH=str(Path(headrace.__file__).resolve().parents[1]))  # the hook imports the checker
    plain, all_of_it = (subprocess.run(["git", "-C", str(repo), "commit", *how, "-m", "x"], env=env, capture_output=True, text=True,
                                       timeout=120) for how in ((), ("-a",)))
    assert plain.returncode != 0 and "headrace" not in (plain.stdout + plain.stderr).lower() and "unmerged" in plain.stderr, plain
    said = all_of_it.stdout + all_of_it.stderr
    assert all_of_it.returncode == 1 and "unmerged in git's index" not in said and "a whole merge conflict" in said, said


# ---------- a git that does not answer the question ----------

@posix_only
@pytest.mark.parametrize("text, says", [("import 'lodash';\n" + js("d"), "check did not pass: 1 file does not pass (src/d.js)"),
                                        (js("d"), "")], ids=["a finding", "a sound file"])
def test_the_staged_files_are_checked_where_git_does_not_name_the_unmerged_ones(tmp_path, monkeypatch, capsys, text, says):
    """The files to check are known: their findings are not lost with the other answer, and nothing says "check passed" """
    repo = _in_a(tmp_path, rules="forbidden_packages: [lodash]\n")
    put(repo, {"src/d.js": text})
    git(repo, "add", "src/d.js")
    git_that_fails(monkeypatch, tmp_path / "bin", {" ls-files --unmerged ": FAILS})
    monkeypatch.chdir(repo)
    from headrace.cli_commands import run_pre_commit
    code = run_pre_commit(staged=True)
    said = capsys.readouterr()
    assert code == 1 and says in said.out and "check passed" not in said.out and "unmerged in git's index" not in said.out, said
    assert f"error: cannot get the unmerged files: git failed: {WORDS}" in said.err.splitlines(), said


@posix_only
@pytest.mark.parametrize("action, reason", [(FAILS, f"git failed: {WORDS}"), (CUT, "git's list of the unmerged files is cut short")],
                         ids=["128", "a cut answer"])
def test_a_git_that_does_not_answer_is_one_line_and_exit_1(tmp_path, monkeypatch, capsys, action, reason):
    repo = _in_a(tmp_path)
    git_that_fails(monkeypatch, tmp_path / "bin", {" ls-files --unmerged ": action})
    monkeypatch.chdir(repo)
    from headrace.cli_commands import run_pre_commit
    code = run_pre_commit(staged=True)
    said = capsys.readouterr()
    lines = [line for line in said.err.splitlines() if "[headrace]" not in line]
    assert (code, said.out, lines) == (1, "", [f"error: cannot get the unmerged files: {reason}"])
