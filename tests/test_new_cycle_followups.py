"""The lead's answers on the dependency_cycle finding (2026-11-24): pre-commit compares a commit with the last commit
(design-cycle-followups.md, part 1; until then it made no such finding), so a staged version that closes a cycle is
reported by pre-commit --staged and not by pre-commit of a working tree that drops the import again;
dependency_cycles.layers in a project with no layer configured leaves the note the layer dependency check leaves
there."""
import subprocess
import sys

import pytest

from headrace import Headrace, cli

from cycle_projects import project, source


@pytest.fixture
def git_env(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)


def test_a_staged_version_that_closes_a_cycle_is_reported_by_pre_commit_staged_and_by_check_new_code(
        tmp_path, git_env, monkeypatch, capsys):
    repo = project(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]})
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    closing = source("python", "alpha", ["beta"])
    (repo / "app" / "alpha.py").write_text(closing, encoding="utf-8")
    _git(repo, "add", "app/alpha.py")
    (repo / "app" / "alpha.py").write_text(source("python", "alpha", []), encoding="utf-8")  # the tree drops it
    _git(repo, "commit", "-q", "-m", "base", "--", ".headrace", "app/__init__.py", "app/beta.py")
    monkeypatch.chdir(repo)
    for argv, code in ((["headrace", "pre-commit", "--staged"], 1), (["headrace", "pre-commit"], 0)):
        monkeypatch.setattr(sys, "argv", argv)
        assert cli.main() == code
        out = capsys.readouterr().out
        assert ("this commit closes a circular dependency" in out) == (code == 1), out
    found = Headrace(str(repo)).check_new_code("app/alpha.py", closing).violations
    assert [v.type for v in found if v.type == "dependency_cycle"] == ["dependency_cycle"]


def test_the_layer_option_without_layers_leaves_the_note_of_the_layer_check(tmp_path):
    root = project(tmp_path, "python", {"alpha": [], "beta": ["alpha"]},
                   "layers: []\ndependency_cycles:\n  layers: true\n")
    result = Headrace(str(root)).check_new_code("app/alpha.py", source("python", "alpha", ["beta"]))
    assert "dependency cycles between layers (no layers configured)" in result.skipped_checks
    assert "layer dependencies (no layers configured)" in result.skipped_checks
    root = project(tmp_path / "off", "python", {"alpha": [], "beta": ["alpha"]}, "layers: []\n")
    result = Headrace(str(root)).check_new_code("app/alpha.py", source("python", "alpha", ["beta"]))
    assert not [note for note in result.skipped_checks if note.startswith("dependency cycles")]


def test_the_layer_note_is_given_on_every_check_the_layer_check_gives_its_note_on(tmp_path):
    """The review's finding 5: a fact of the configuration, whatever the code: the file's own content, a comment edit,
    a check of the file on disk, as the layer dependency check's own note"""
    root = project(tmp_path, "python", {"alpha": [], "beta": ["alpha"]}, "layers: []\ndependency_cycles:\n  layers: true\n")
    guard = Headrace(str(root))
    own = (root / "app" / "alpha.py").read_text(encoding="utf-8")
    for result in (guard.check_new_code("app/alpha.py", own), guard.check_new_code("app/alpha.py", own + "# more\n"),
                   guard.check_file("app/alpha.py"), guard.check_bytes("app/alpha.py", own.encode())):
        notes = result.skipped_checks
        assert ("layer dependencies (no layers configured)" in notes) == (
            "dependency cycles between layers (no layers configured)" in notes) is True


def test_the_layer_note_follows_the_layer_check_s_note_on_a_parse_error_and_not_under_pre_commit(tmp_path):
    """The lead's ruling on the second look: a Python file that does not parse gets both notes; the checks of
    Git's index (tracked_paths, the pre-commit check), where the step does not run, give the layer check's note only"""
    root = project(tmp_path, "python", {"alpha": [], "beta": ["alpha"]}, "layers: []\ndependency_cycles:\n  layers: true\n")
    layer, cycle = "layer dependencies (no layers configured)", "dependency cycles between layers (no layers configured)"
    broken = Headrace(str(root)).check_new_code("app/alpha.py", "def broken(:\n    return 1\n").skipped_checks
    assert layer in broken and cycle in broken
    index = Headrace(str(root), tracked_paths=True).check_bytes("app/alpha.py", b"VALUE = 1\n").skipped_checks
    assert layer in index and cycle not in index
