"""headrace.cli_baseline_moves: the entries of a path that no longer exists moved to the path the file has now, before
the command pairs anything (design "what the baseline takes a finding to be", section 2.2; ruling 3): from `--moved
OLD NEW`, from identical content (the digests of format 4), and from the renames git reports since the commit that
last changed the baseline file; each taken only when OLD is gone and has entries and NEW exists and has none."""
import subprocess

import pytest

from headrace import cli_baseline_moves as moves, git_runs
from headrace.baseline import Baseline

ENTRY = {"type": "naming", "subject": "x", "severity": "warning"}


def _baseline(files, digests=None):
    return Baseline([{"file": file, **ENTRY} for file in files], version=4, digests=digests or {})


def _project(tmp_path, *existing):
    for rel in existing:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x = 1\n", encoding="utf-8")
    return tmp_path


def test_content_moves_pair_a_gone_path_with_the_checked_file_of_its_digest(tmp_path):
    """The same file name is preferred, else the first in path order; a new file is taken once; a checked file with
    entries of its own, or whose digest no gone path has, is never a target"""
    held = _baseline(["src/a.py", "src/b.py", "src/c.py"], {"src/a.py": "1" * 16, "src/b.py": "2" * 16, "src/c.py": "1" * 16})
    root = _project(tmp_path, "lib/a.py", "lib/zz.py", "src/b.py", "new/b.py", "src/other.py")
    checked = {"lib/a.py": "1" * 16, "lib/zz.py": "1" * 16, "src/b.py": "2" * 16, "new/b.py": "2" * 16,
               "src/other.py": "3" * 16}
    found = moves.content_moves(root, held, checked)
    assert found == {"src/a.py": "lib/a.py", "src/c.py": "lib/zz.py"}  # b.py still exists: its entries stay


def test_content_moves_prefer_the_same_file_name_over_path_order(tmp_path):
    """Review M2: of two identical candidates the one of the old file name is taken, not the first in path order"""
    held = _baseline(["a/x.py"], {"a/x.py": "7" * 16})
    root = _project(tmp_path, "b/a_copy.py", "b/x.py")
    assert moves.content_moves(root, held, {"b/a_copy.py": "7" * 16, "b/x.py": "7" * 16}) == {"a/x.py": "b/x.py"}


def test_a_directory_move_leaves_a_file_that_no_longer_exists_under_the_new_path_alone(tmp_path):
    """Review L7: `--moved DIR1 DIR2` moves the entries of the files that exist under DIR2; the entries of one that
    does not stay under the old path (the ratchet removes them as fixed) and the moved line does not name it"""
    held = _baseline(["src/a.py", "src/gone.py"])
    root = _project(tmp_path, "pkg/a.py")
    assert moves.option_moves(root, held, [("src", "pkg")], ".headrace/baseline.json") == {"src/a.py": "pkg/a.py"}


def test_option_moves_take_a_file_or_a_directory_by_prefix(tmp_path):
    held = _baseline(["src/a.py", "src/sub/b.py", "src/sub/deep/c.py", "lib/d.py"])
    root = _project(tmp_path, "pkg/a.py", "pkg/sub/b.py", "pkg/sub/deep/c.py", "lib/d.py")
    assert moves.option_moves(root, held, [("src", "pkg")], ".headrace/baseline.json") == {
        "src/a.py": "pkg/a.py", "src/sub/b.py": "pkg/sub/b.py", "src/sub/deep/c.py": "pkg/sub/deep/c.py"}
    assert moves.option_moves(root, held, [("src/sub", "pkg/sub")], ".headrace/baseline.json") == {
        "src/sub/b.py": "pkg/sub/b.py", "src/sub/deep/c.py": "pkg/sub/deep/c.py"}
    assert moves.option_moves(root, held, [("src/a.py", "pkg/a.py")], ".headrace/baseline.json") == {"src/a.py": "pkg/a.py"}


@pytest.mark.parametrize("pair, message", [
    (("src/none.py", "pkg/a.py"), "error: --moved src/none.py pkg/a.py: src/none.py has no entries in .headrace/baseline.json"),
    (("src/a.py", "pkg/none.py"), "error: --moved src/a.py pkg/none.py: pkg/none.py does not exist"),
    (("src/a.py", "lib/d.py"), "error: --moved src/a.py lib/d.py: lib/d.py has entries of its own in .headrace/baseline.json"),
    (("lib/d.py", "pkg/a.py"), "error: --moved lib/d.py pkg/a.py: lib/d.py still exists (a copied file is new debt)"),
    (("src", "none"), "error: --moved src none: none does not exist"),
])
def test_a_misused_option_gives_its_reason(tmp_path, pair, message):
    held = _baseline(["src/a.py", "lib/d.py"])
    root = _project(tmp_path, "pkg/a.py", "lib/d.py")
    assert moves.option_moves(root, held, [pair], ".headrace/baseline.json") == message


def test_git_moves_read_the_renames_since_the_commit_that_last_changed_the_baseline_file(tmp_path, monkeypatch):
    held = _baseline(["src/a.py", "src/b.py", "src/c.py", "src/keep.py"])
    root = _project(tmp_path, "src/moved_a.py", "src/moved_b.py", "src/keep.py", "src/c.py")
    calls = []

    def fake_git(args, where=None, **limits):
        calls.append(args)
        if args[:2] == ["rev-parse", "--show-toplevel"]:
            return str(root).encode() + b"\n"
        if args[:2] == ["rev-list", "-1"]:
            return b"abc123" * 6 + b"abcd\n"
        assert args[:4] == ["diff", "-M", "--name-status", "-z"] and "abc123" * 6 + "abcd" in args
        return (b"R100\0src/a.py\0src/moved_a.py\0R075\0src/b.py\0src/moved_b.py\0R100\0src/keep.py\0src/moved_keep.py\0"
                b"M\0src/c.py\0A\0src/new.py\0D\0src/gone.py\0")
    monkeypatch.setattr(git_runs, "git_answer", fake_git)
    assert moves.git_moves(root, held, ".headrace/baseline.json") == {"src/a.py": "src/moved_a.py",
                                                                      "src/b.py": "src/moved_b.py"}
    assert [args for args in calls if args[:2] == ["rev-list", "-1"]][0][-1] == ".headrace/baseline.json"


def test_git_moves_are_silent_without_git_outside_a_work_tree_or_with_the_baseline_file_untracked(tmp_path, monkeypatch):
    held = _baseline(["src/a.py"])
    root = _project(tmp_path, "src/moved_a.py")

    def absent(args, where=None, **limits):
        raise FileNotFoundError("git")
    monkeypatch.setattr(git_runs, "git_answer", absent)
    with monkeypatch.context() as without:  # no program named git: a git that is there and is "not found" is a failure
        without.setenv("PATH", "")
        assert moves.git_moves(root, held, ".headrace/baseline.json") == {}

    def no_repository(args, where=None, **limits):
        raise subprocess.CalledProcessError(128, args, stderr=b"fatal: not a git repository")
    monkeypatch.setattr(git_runs, "git_answer", no_repository)
    assert moves.git_moves(root, held, ".headrace/baseline.json") == {}

    def untracked(args, where=None, **limits):
        if args[:2] == ["rev-parse", "--show-toplevel"]:
            return str(root).encode() + b"\n"
        if args[:2] == ["rev-list", "-1"]:
            return b""
        raise AssertionError("no diff is asked for an untracked baseline file")
    monkeypatch.setattr(git_runs, "git_answer", untracked)
    assert moves.git_moves(root, held, ".headrace/baseline.json") == {}


def test_git_paths_are_relative_to_the_repository_and_the_project_may_lie_below_it(tmp_path, monkeypatch):
    held = _baseline(["src/a.py"])
    root = _project(tmp_path / "project", "src/moved_a.py")

    def fake_git(args, where=None, **limits):
        if args[:2] == ["rev-parse", "--show-toplevel"]:
            return str(tmp_path).encode() + b"\n"
        if args[:2] == ["rev-list", "-1"]:
            assert args[-1] == "project/.headrace/baseline.json"
            return b"abc123" * 6 + b"abcd\n"
        return b"R100\0project/src/a.py\0project/src/moved_a.py\0R100\0other/x.py\0other/y.py\0"
    monkeypatch.setattr(git_runs, "git_answer", fake_git)
    assert moves.git_moves(root, held, ".headrace/baseline.json") == {"src/a.py": "src/moved_a.py"}


def test_move_entries_applies_the_rules_in_order_and_rewrites_the_entries_and_digests(tmp_path, monkeypatch):
    held = Baseline([{"file": "src/a.py", **ENTRY}, {"file": "src/b.py", **ENTRY}, {"file": "src/c.py", **ENTRY},
                     {"file": "src/stay.py", **ENTRY}], thresholds={"max_file_lines": 500}, created="c", tree_sitter=True,
                    version=4, digests={"src/a.py": "1" * 16, "src/b.py": "2" * 16, "src/c.py": "3" * 16})
    root = _project(tmp_path, "pkg/a.py", "src/b_same.py", "src/c_git.py", "src/stay.py")
    monkeypatch.setattr(moves, "git_moves", lambda root, held, rel: {"src/c.py": "src/c_git.py", "src/a.py": "wrong.py"})
    moved, found, error, waiting = moves.move_entries(root, held, {"src/b_same.py": "2" * 16}, [("src/a.py", "pkg/a.py")],
                                                      ".headrace/baseline.json")
    assert error is None and waiting is None
    assert found == [("src/a.py", "pkg/a.py", "--moved"), ("src/b.py", "src/b_same.py", "same content"),
                     ("src/c.py", "src/c_git.py", "git")]
    assert sorted(moved.by_file) == ["pkg/a.py", "src/b_same.py", "src/c_git.py", "src/stay.py"]
    assert moved.digests == {"pkg/a.py": "1" * 16, "src/b_same.py": "2" * 16, "src/c_git.py": "3" * 16}
    assert (moved.thresholds, moved.created, moved.tree_sitter, moved.version) == ({"max_file_lines": 500}, "c", True, 4)
    assert moves.moved_line(found) == ("moved the entries of 3 files: src/a.py -> pkg/a.py (--moved), "
                                       "src/b.py -> src/b_same.py (same content), src/c.py -> src/c_git.py (git)")
    assert moves.moved_line(found[:1]) == "moved the entries of 1 file: src/a.py -> pkg/a.py (--moved)"


def test_move_entries_without_a_move_leaves_the_baseline_and_says_nothing(tmp_path, monkeypatch):
    held = _baseline(["src/stay.py"], {"src/stay.py": "1" * 16})
    root = _project(tmp_path, "src/stay.py")
    monkeypatch.setattr(moves, "git_moves", lambda root, held, rel: {})
    moved, found, error, waiting = moves.move_entries(root, held, {"src/stay.py": "1" * 16}, [], ".headrace/baseline.json")
    assert (moved, found, error, waiting) == (held, [], None, None)
    moved, found, error, waiting = moves.move_entries(root, held, {}, [("src/none.py", "src/stay.py")],
                                                      ".headrace/baseline.json")
    assert moved is held and found == [] and waiting is None and error.startswith("error: --moved src/none.py src/stay.py: ")
