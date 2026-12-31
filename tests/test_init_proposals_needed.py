"""init's path proposals, test 4 of the refresh's "Tests to write first" (design-init-proposals-refresh-20261129.md,
section 5; ruling 1 of the design and the lead's ruling L3): a mark without a finding writes nothing (needed), and one
finding writes the entries for the whole marked set (stable): the globs depend on the marks alone, so they are the same
whichever marked file holds the finding, and the same in both environments where each measures a finding (the
expected globs below are asserted in the environment the suite runs in; both environments run it). Each test names
the mutant it kills."""
import pytest

from headrace import Headrace
from proposal_projects import make_project
from test_init_proposals_trial import make_t_go


def _proposals(root) -> dict:
    return {item["proposal"]: item for item in Headrace(str(root)).generate_rules().get("proposals", [])}


@pytest.mark.parametrize("parts", [("own_big", "test_dir_small", "test_beside_small"), ("own_big", "vendored_small")],
                         ids=["small test files", "a small vendored file"])
def test_a_mark_without_a_finding_writes_nothing(parts, tmp_path):
    """Mutant: a proposal written for marked files without a finding"""
    root = make_project(tmp_path / "p", "python", parts)
    answer = Headrace(str(root)).generate_rules()
    if "vendored_small" in parts:
        # a small vendored Python file has no test file: a test_presence finding, so the mark has a finding
        assert [item["proposal"] for item in answer.get("proposals", [])] == ["vendored_code"]
        root = make_project(tmp_path / "c", "cpp", parts)
        answer = Headrace(str(root)).generate_rules()
    assert "proposals" not in answer and "exemptions" not in answer and "overrides" not in answer


@pytest.mark.parametrize("family, globs", [("go", ["test/**", "**/*_test.go"]), ("python", ["tests/**", "**/*_test.py"]),
                                           ("swift", ["Tests/**", "**/*Tests.swift"])])
def test_one_finding_writes_the_entries_for_the_whole_marked_set(family, globs, tmp_path):
    """Mutant: the cover names only the marked files that have a finding"""
    in_directory = make_project(tmp_path / "a", family, ("test_dir_big", "test_beside_small"))
    beside = make_project(tmp_path / "b", family, ("test_dir_small", "test_beside_big"))
    first, second = _proposals(in_directory)["test_files_size"], _proposals(beside)["test_files_size"]
    assert [entry["pattern"] for entry in first["entries"]] == globs
    assert [entry["pattern"] for entry in second["entries"]] == globs
    assert (first["files"], second["files"]) == (1, 1)


def test_the_trial_has_the_same_globs_whatever_the_environment_measures(tmp_path):
    """The trial t_go: ten size findings in its test files with tree-sitter, two without (function length is not
    measured for Go), and the same two globs (ruling L3); both test files have a finding in both environments, so the
    mutant of the cover is killed by the test above, not by this one"""
    found = _proposals(make_t_go(tmp_path / "t_go"))
    assert [entry["pattern"] for entry in found["test_files_size"]["entries"]] == ["test/**", "**/*_test.go"]
    assert [entry["pattern"] for entry in found["vendored_code"]["entries"]] == ["third_party/**"]
