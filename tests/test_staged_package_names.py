"""A check of staged content reads the names a Python package gives from the git index (follow-up round of
2026-11-13, ruling P3; lens 1 of the review of 2026-11-12, F5).

`headrace pre-commit --staged` and the installed pre-commit hook (the same run_pre_commit) read a package's
`__init__.py` and the project modules it star-imports from the index when the index holds that path, otherwise from
the working tree; within one check operation the index is listed at most once and each file's content is read once,
and the names hold as long as the index entry's blob id does. Outside a repository: the working tree, as before. When git
fails, the names are unknown and the commit is refused (tests/test_package_names_git_cannot_answer.py). Which files exist
is still decided by the scan.

Each docstring names the mutant the test catches.
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.checkers import package_names
from headrace.cli_commands import run_pre_commit

# app/lowpkg/__init__.py and the modules it star-imports are a layer of their own (with the importers), ahead of a
# catch-all: a name the package gives is judged by it (low, allowed), a name it does not give by the path
# app/lowpkg/<name>.py (rest, forbidden)
RULES = """layers:
  - name: low
    pattern: [app/lowpkg/__init__.py, app/lowpkg/names.py, app/lowpkg/m*.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""
ERROR = "dependency from the 'low' layer on the 'rest' layer is forbidden (from .lowpkg import f)"
BINDS_F = "def f():\n    return 1\n"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repository (git's global and system configuration isolated) with the rules, app/__init__.py, an empty
    app/lowpkg/__init__.py, app/lowpkg/names.py (binds g) and app/low_b.py (X = 1), committed once"""
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
                       "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)
    root = tmp_path / "repo"
    files = {".headrace/rules.yaml": RULES, ".gitignore": ".headrace/cache/\n", "app/__init__.py": "",
             "app/lowpkg/__init__.py": "", "app/lowpkg/names.py": "g = 1\n", "app/low_b.py": "X = 1\n"}
    for rel, text in files.items():
        _write(root / rel, text)
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "first")
    return root


def _git(root: Path, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True)


def _write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _staged_check(root: Path, monkeypatch, capsys):
    """headrace pre-commit --staged in the repository: the exit code and the output"""
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "pre-commit", "--staged"])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out + out.err


def _stage_importer(root: Path):
    _write(root / "app/low_b.py", "from .lowpkg import f\n")
    _git(root, "add", "app/low_b.py")


def test_the_staged_init_file_that_does_not_bind_the_name_fails_while_the_working_tree_binds_it(repo, monkeypatch,
                                                                                                 capsys):
    """P3, lens 1 F5: the commit holds an __init__.py that does not bind f (the index), the working tree's binds it
    (not staged): the staged content fails, as the commit checked out would. Mutant: the names read from the working
    tree"""
    _stage_importer(repo)
    _write(repo / "app/lowpkg/__init__.py", BINDS_F)
    code, out = _staged_check(repo, monkeypatch, capsys)
    assert code == 1 and ERROR in out, out


def test_the_staged_init_file_that_binds_the_name_passes_while_the_working_tree_does_not(repo, monkeypatch, capsys):
    """P3, lens 1 F5 the other way: the staged __init__.py binds f, the working tree's (changed after staging) does
    not: the staged content passes. Mutant: the names read from the working tree"""
    _stage_importer(repo)
    _write(repo / "app/lowpkg/__init__.py", BINDS_F)
    _git(repo, "add", "app/lowpkg/__init__.py")
    _write(repo / "app/lowpkg/__init__.py", "")
    code, out = _staged_check(repo, monkeypatch, capsys)
    assert code == 0 and ERROR not in out, out


@pytest.mark.parametrize("staged, worktree, passes", [
    ("f = 1\n", "g = 1\n", True), ("g = 1\n", "f = 1\n", False),
], ids=["staged-binds", "worktree-binds"])
def test_a_star_imported_module_is_read_from_the_index(repo, monkeypatch, capsys, staged, worktree, passes):
    """P3: the project modules the package star-imports are read from the index too: app/lowpkg/__init__.py
    star-imports names.py (committed), whose staged and working-tree contents differ. Mutant: only __init__.py read
    from the index"""
    _write(repo / "app/lowpkg/__init__.py", "from .names import *\n")
    _git(repo, "add", "app/lowpkg/__init__.py")
    _write(repo / "app/lowpkg/names.py", staged)
    _git(repo, "add", "app/lowpkg/names.py")
    _write(repo / "app/lowpkg/names.py", worktree)
    _stage_importer(repo)
    code, out = _staged_check(repo, monkeypatch, capsys)
    assert (code == 0 and ERROR not in out) if passes else (code == 1 and ERROR in out), out


def test_the_installed_hook_reads_the_names_from_the_index(repo, monkeypatch, capsys):
    """P3: the pre-commit hook runs run_pre_commit(staged=True) with nothing around it (no CLI command): the same
    answer. Mutant: the index read only inside the CLI command"""
    _stage_importer(repo)
    _write(repo / "app/lowpkg/__init__.py", BINDS_F)
    monkeypatch.chdir(repo)
    assert run_pre_commit(staged=True) == 1
    assert ERROR in capsys.readouterr().out


def test_a_path_the_index_does_not_hold_is_read_from_the_working_tree(repo, monkeypatch, capsys):
    """P3: app/lowpkg/__init__.py removed from the index (git rm --cached) and kept in the working tree, where it
    binds f: the working tree's names, as before. Mutant: a path missing from the index read as an empty file"""
    _stage_importer(repo)
    _write(repo / "app/lowpkg/__init__.py", BINDS_F)
    _git(repo, "rm", "-q", "--cached", "app/lowpkg/__init__.py")
    code, out = _staged_check(repo, monkeypatch, capsys)
    assert ERROR not in out, out


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_an_index_entry_that_is_a_symbolic_link_is_no_content(repo, monkeypatch, capsys):
    """P3, RP-3 (review 1, lens 1, F3): the index holds app/lowpkg/__init__.py as a symbolic link (mode 120000) whose
    link text, read as Python, binds nothing; the working tree's file binds f: the working tree decides, so the
    staged content passes. Mutant: an entry of mode 120000 read as content (its link text)"""
    init = repo / "app/lowpkg/__init__.py"
    init.unlink()
    init.symlink_to("names.py")
    _git(repo, "add", "app/lowpkg/__init__.py")
    init.unlink()
    _write(init, BINDS_F)
    _stage_importer(repo)
    code, out = _staged_check(repo, monkeypatch, capsys)
    assert code == 0 and ERROR not in out, out


def _count_git(monkeypatch):
    """Counters of the index listings, the blob reads, the git cat-file processes started that read content (with the
    processes, to see that each has ended) and those that ask the sizes of objects first (cat-file --batch-check: the
    cap on a source file, the designer's answer 4 of 2026-12-12)"""
    calls = {"list": 0, "read": 0, "cat-file": 0, "sizes": 0}
    started = []
    real_list, real_read, real_popen = package_names._list_index, package_names.IndexSource.read, subprocess.Popen

    def listing(root):
        calls["list"] += 1
        return real_list(root)

    def reading(self, blob):
        calls["read"] += 1
        return real_read(self, blob)

    def popen(args, *rest, **kwargs):
        process = real_popen(args, *rest, **kwargs)
        if "cat-file" in [str(arg) for arg in args]:
            calls["sizes" if "--batch-check" in [str(arg) for arg in args] else "cat-file"] += 1
            started.append(process)
        return process
    monkeypatch.setattr(package_names, "_list_index", listing)
    monkeypatch.setattr(package_names.IndexSource, "read", reading)
    monkeypatch.setattr(subprocess, "Popen", popen)
    return calls, started


def test_the_index_is_listed_once_and_each_file_read_once_per_operation(repo, monkeypatch, capsys):
    """P3, RP-1: ten staged importers of names of app.lowpkg, whose __init__.py star-imports three modules: one listing
    of the index, one content read per file whose names are needed (four), not one per lookup, and all four through
    one git process, which has ended when the check has (three git cat-file processes in all: the staged files' own
    content is read by one of its own, as on main, and the commit's dependency cycle check reads the base revision's
    versions of the changed files by one more, cli_cycles; each of those two asks the sizes of its objects first, by a
    process of its own). Mutants: the listing per lookup; the content read per lookup;
    one git process per content read"""
    _write(repo / "app/lowpkg/__init__.py", "from .m0 import *\nfrom .m1 import *\nfrom .m2 import *\n")
    for i in range(3):
        _write(repo / f"app/lowpkg/m{i}.py", f"n{i} = {i}\n")
    for k in range(10):
        _write(repo / f"app/low_{k}.py", f"from .lowpkg import n{k % 3}\nfrom .lowpkg import n{(k + 1) % 3}\n")
    _git(repo, "add", "-A")
    calls, started = _count_git(monkeypatch)
    code, out = _staged_check(repo, monkeypatch, capsys)
    assert code == 0, out
    assert calls == {"list": 1, "read": 4, "cat-file": 3, "sizes": 2}, calls
    assert all(process.poll() is not None for process in started)


def test_the_start_of_a_staged_check_reads_no_staged_content(repo, monkeypatch, capsys):
    """RP-1 (review 1, lens 1, F1): the scan at the start of the check (the size-trend record computes the layer edges
    of the whole project) reads the working tree; the index is read only for the names the staged files' own imports
    need. Here a committed importer needs the names of app.lowpkg, whose __init__.py star-imports three modules, and
    the staged file imports nothing: no content is read from the index for a package's names (the one git cat-file
    process reads the staged file itself, as on main, after one that asks its size). Mutant: the staged reader in effect from the start of the
    check"""
    _write(repo / "app/lowpkg/__init__.py", "from .m0 import *\nfrom .m1 import *\nfrom .m2 import *\n")
    for i in range(3):
        _write(repo / f"app/lowpkg/m{i}.py", f"n{i} = {i}\n")
    _write(repo / "app/low_b.py", "from .lowpkg import n0, n1, n2\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "importer")
    _write(repo / "app/other.py", "Y = 2\n")
    _git(repo, "add", "app/other.py")
    calls, started = _count_git(monkeypatch)
    code, out = _staged_check(repo, monkeypatch, capsys)
    assert code == 0, out
    assert (calls["read"], calls["cat-file"], calls["sizes"]) == (0, 1, 1), calls


def test_the_size_trend_record_holds_the_layer_cycles_of_the_working_tree(repo, monkeypatch, capsys):
    """RP-1 (review 1, lens 1, F1): the size-trend record that the scan at the start of a staged check writes counts
    the layer cycles of the working tree, as on main, not of the index's package names mixed with the working tree's
    imports. The index's app/lowpkg/__init__.py does not bind f (so app/low_b.py's import of it goes to the 'rest'
    layer, and app/rest_a.py's import of app.low_b closes a layer cycle); the working tree's binds f (no cycle). The
    staged content fails (P3), the record says 0 cycles. Mutant: the staged reader in effect from the start"""
    from headrace import trend
    _stage_importer(repo)
    _write(repo / "app/rest_a.py", "import app.low_b\n")
    _git(repo, "add", "app/rest_a.py")
    _write(repo / "app/lowpkg/__init__.py", BINDS_F)
    code, out = _staged_check(repo, monkeypatch, capsys)
    assert code == 1 and ERROR in out, out
    history = trend.read_history(repo)
    assert history and history[-1]["cycles"] == 0, history
    _git(repo, "add", "app/lowpkg/__init__.py")
    _write(repo / "app/lowpkg/__init__.py", "")
    shutil.rmtree(repo / ".headrace/cache")  # a full scan again, which writes a record
    code, out = _staged_check(repo, monkeypatch, capsys)
    assert code == 0, out
    assert trend.read_history(repo)[-1]["cycles"] == 1


def test_the_names_hold_as_long_as_the_blob_id(repo):
    """P3: within one operation the names read from the index are those of the entry's blob id at the listing; the
    next operation lists the index again and reads a changed entry again. Mutants: the listing kept across
    operations; the names kept while the blob id changes"""
    from headrace.checkers.package_names import IndexSource, check_operation, staged_names
    _stage_importer(repo)
    guard = Headrace(str(repo))
    source = IndexSource(repo)

    def errors():
        return [v.message for v in guard.check_file("app/low_b.py").violations if v.type == "dependency"]
    with staged_names(source):
        with check_operation():
            assert errors() == [ERROR]
            _write(repo / "app/lowpkg/__init__.py", BINDS_F)
            _git(repo, "add", "app/lowpkg/__init__.py")
            _write(repo / "app/lowpkg/__init__.py", "")
            assert errors() == [ERROR]
        assert errors() == []
        _git(repo, "add", "app/lowpkg/__init__.py")
        assert errors() == [ERROR]


def test_outside_a_repository_the_working_tree_decides(tmp_path, monkeypatch):
    """P3: an index source on a directory that is no repository reads the working tree, as a check without one does, and
    keeps no failure: git did answer"""
    from headrace.checkers.package_names import IndexSource, staged_names
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    plain = tmp_path / "plain"
    for rel, text in {".headrace/rules.yaml": RULES, "app/__init__.py": "", "app/lowpkg/__init__.py": BINDS_F,
                      "app/low_b.py": "from .lowpkg import f\n"}.items():
        _write(plain / rel, text)
    guard, source = Headrace(str(plain)), IndexSource(plain)

    def findings():
        with staged_names(source):
            return [v.message for v in guard.check_file("app/low_b.py").violations if v.type == "dependency"]
    assert findings() == [] and source.failure is None
    _write(plain / "app/lowpkg/__init__.py", "G = 1\n")
    assert findings() == [ERROR] and source.failure is None


def test_when_git_fails_the_names_are_unknown_and_the_source_keeps_the_failure(repo, monkeypatch):
    """The designer's answer of 2026-12-26 on Q1, (a): the working tree's file does not stand in for a content that git did
    not give, so no finding is made from it, whichever of the two would give one; the failure is kept for the caller, and
    never taken for the package's names once git answers again (the same checker, the next operation). Mutants: the
    working tree read in the index's place; a failure kept with the names"""
    from headrace.checkers.package_names import IndexSource, staged_names
    _stage_importer(repo)

    def asked(guard):
        source = IndexSource(repo)
        with staged_names(source):
            found = [v.message for v in guard.check_file("app/low_b.py").violations if v.type == "dependency"]
        return found, source.failure

    def broken(*args, **kwargs):
        raise OSError("no git")

    def no_contents(args, *rest, **kwargs):
        return broken() if "cat-file" in [str(arg) for arg in args] else real(args, *rest, **kwargs)
    real = subprocess.Popen
    for on_disk in (BINDS_F, "G = 1\n"):
        _write(repo / "app/lowpkg/__init__.py", on_disk)
        for stand_in in (broken, no_contents):
            guard = Headrace(str(repo))  # a new one: a content already read is known by its blob id, and not asked for
            with monkeypatch.context() as patched:
                patched.setattr(subprocess, "Popen", stand_in)
                found, failure = asked(guard)
            assert found == [] and isinstance(failure, OSError), (on_disk, found, failure)
            assert asked(guard) == ([ERROR], None), on_disk


def test_a_path_in_conflict_is_not_held_by_the_index(repo):
    """P3: during a merge conflict the index holds app/lowpkg/__init__.py at stages 1-3 only, not as the content about
    to be committed: the working tree decides. Mutant: an entry of any stage read as held"""
    from headrace.checkers.package_names import IndexSource, check_operation
    _git(repo, "checkout", "-q", "-b", "other")
    _write(repo / "app/lowpkg/__init__.py", "A = 1\n")
    _git(repo, "commit", "-q", "-am", "other")
    _git(repo, "checkout", "-q", "-")
    _write(repo / "app/lowpkg/__init__.py", "B = 1\n")
    _git(repo, "commit", "-q", "-am", "this")
    assert subprocess.run(["git", "-C", str(repo), "merge", "-q", "other"], capture_output=True).returncode != 0
    with check_operation():
        source = IndexSource(repo)
        assert source.blob("app/lowpkg/__init__.py") is None
        assert source.blob("app/lowpkg/names.py") is not None


def test_the_readme_says_the_package_names_come_from_the_index():
    """P3 (the lead's note on point 4): GUIDE's "pre-commit context" item says that the names a package gives are
    read from the index, as the content is"""
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    items = [line for line in readme.splitlines() if line.startswith("- **pre-commit context**")]
    assert len(items) == 1, items
    assert ("the names a Python package gives (its `__init__.py` and the project modules it star-imports) are read "
            "from the index as well when the index holds those files") in items[0]
