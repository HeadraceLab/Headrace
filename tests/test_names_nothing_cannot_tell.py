"""A glob of the rules file whose fixed leading part lies under a directory that cannot be listed (IT-1, invariant C
of stream three-files, class C: a third state): whether it names something cannot be told, so rules check does not
say it "is not in the project". checkers.path_globs.names_nothing asks unsearchable.listing at each step of its walk:
cannot tell is not judged; a file on the way is still not in the project; with the directory readable again, a glob
that names nothing gets its line. Walked over every glob key of the key table (scope, second_opinion.protect and the
layers patterns among them), and through `headrace rules check` for those three."""
import os
import stat
import sys

import pytest
import yaml

from headrace.checkers.path_globs import names_nothing
from headrace.config_lint import lint_rules
from test_config_lint_globs import _glob_keys, _planted
from test_scope_empty import run

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")

GLOB = "locked/nowhere/**"
NOT_THERE = "locked/nowhere is not in the project"


def _project(tmp_path, rules):
    root = tmp_path / "p"
    (root / "src" / "app").mkdir(parents=True)
    (root / "src" / "app" / "a.py").write_text("def good():\n    return 1\n", encoding="utf-8")
    (root / "locked" / "inner").mkdir(parents=True)
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return root


def _lines(root):
    return [item["message"] for item in lint_rules(root) if "is not in the project" in item["message"]]


def _locked(root, mode=0):
    (root / "locked").chmod(mode)
    if os.access(root / "locked", os.R_OK) and mode == 0:
        (root / "locked").chmod(stat.S_IRWXU)
        pytest.skip("a root user lists every directory")


@pytest.mark.parametrize("row", _glob_keys(), ids=lambda row: row.path)
def test_a_glob_under_a_directory_that_cannot_be_listed_is_not_said_to_be_missing(tmp_path, row):
    root = _project(tmp_path, _planted(row.path, row.kind, GLOB))
    _locked(root)
    try:
        silent = _lines(root)
    finally:
        (root / "locked").chmod(stat.S_IRWXU)
    assert not [line for line in silent if "locked" in line], silent
    assert [line for line in _lines(root) if f"'{GLOB}'" in line] == \
        [f"{row.path} '{GLOB}' names nothing in the project: {NOT_THERE}"]


@pytest.mark.parametrize("mode", [0, 0o111, 0o644])
@pytest.mark.parametrize("glob, reason", [
    ("locked/nowhere/**", None), ("locked/inner/x/**", None),  # at 0o644 its names can be listed: see the fix below
    ("src/app/a.py/x/**", "src/app/a.py/x is not in the project"),  # a file on the way: nothing there
    ("lokced/**", "lokced is not in the project (did you mean 'locked/**'?)")])
def test_names_nothing_asks_the_one_listing_at_each_step(tmp_path, mode, glob, reason):
    root = _project(tmp_path, {})
    _locked(root, mode)
    try:
        told = names_nothing(glob, root)
    finally:
        (root / "locked").chmod(stat.S_IRWXU)
    if mode == 0o644 and glob == "locked/nowhere/**":
        reason = NOT_THERE  # its names can be listed, and nowhere is not among them
    assert told == reason, told


def test_a_link_to_nowhere_on_the_way_cannot_be_told(tmp_path):
    """the lead's ruling of 2026-12-02 06:10: what a directory that is a link to nowhere may hold cannot be told"""
    root = _project(tmp_path, {})
    os.symlink("nowhere", root / "dead")
    assert names_nothing("dead/x/**", root) is None


def test_rules_check_says_nothing_of_scope_protect_and_layers_under_a_locked_directory(tmp_path):
    rules = {"scope": [GLOB, "src/**"], "second_opinion": {"command": ["true"], "protect": [GLOB]},
             "layers": [{"name": "planted", "pattern": GLOB}]}
    root = _project(tmp_path, rules)
    _locked(root)
    try:
        code, out, err = run(root, "rules", "check", str(root))
    finally:
        (root / "locked").chmod(stat.S_IRWXU)
    assert NOT_THERE not in out + err, out + err
    code, out, err = run(root, "rules", "check", str(root))
    assert {key for key in ("scope", "second_opinion.protect", "layers[].pattern")
            if f"{key} '{GLOB}' names nothing in the project: {NOT_THERE}" in out + err} == \
        {"scope", "second_opinion.protect", "layers[].pattern"}, out + err
