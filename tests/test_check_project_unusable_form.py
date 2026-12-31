"""check_project on a path it does not check as a directory answers in the directory's form (the lead's ruling L2 on
the design of the tools' result schemas, step 3b; finding 2): one form per entry point. The answer is check_file's
verdict for the path (its one finding, or the file no check ran for), and its fields typed by scope are a
directory's, their numbers over the files the answer lists: second_opinion, baseline.moved_from, and thresholds (the
directory's, never a file's sources or override). Each field typed by scope has a cell for such a path."""
import pytest

from conformance.entry_calls import tool
from conformance.result_projects import build
from headrace.core_result_schema import result_schema
from headrace.json_schema_subset import errors

# A path outside the project, one that names nothing, a file of a language the project does not check, a minified
# file: check_project answers each through check_file's result
PATHS = ("../outside", "src/missing.py", "src/tool.rs", "src/bundle.min.js")
VARIANTS = ("plain", "limits", "baseline", "opinion")


@pytest.fixture(scope="module")
def projects(tmp_path_factory):
    base = tmp_path_factory.mktemp("unusable")
    return {variant: build(base, variant) for variant in VARIANTS}


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("path", PATHS)
def test_the_answer_validates_against_check_project_s_schema(projects, variant, path):
    """Mutant: _unusable gives check_file's second_opinion as it is"""
    answer = tool(projects[variant], "check_project", {"path": path})
    assert errors(answer, result_schema("check_project")) == []


@pytest.mark.parametrize("path, listed", [("../outside", 0), ("src/missing.py", 0), ("src/tool.rs", 1)])
def test_second_opinion_counts_the_files_the_answer_lists(projects, path, listed):
    """The design's example: for ../outside, which lists no file, every number is 0"""
    answer = tool(projects["opinion"], "check_project", {"path": path})
    assert len(answer["files"]) == listed
    assert answer["second_opinion"] == {"source": "reviewer", "answered": 0, "not_checked": 0, "not_asked": listed,
                                        "decides": 0}


@pytest.mark.parametrize("path", PATHS)
def test_thresholds_are_the_directory_s(projects, path):
    """The limits variant: the directory's thresholds (by_family), never a file's"""
    root = projects["limits"]
    assert tool(root, "check_project", {"path": path})["thresholds"] == tool(root, "check_project", {})["thresholds"]


def _with_file_fields(monkeypatch, moved_from: str):
    """check_file's result for any path carries the fields typed by scope in a file's form"""
    from headrace.guard import Headrace
    real = Headrace.check_file

    def check_file(self, file_path, incremental=False):
        result = real(self, file_path, incremental)
        result.thresholds = {**result.thresholds, "sources": {"max_file_lines": "built-in defaults"},
                             "override": "src/tool.rs"}
        result.baseline = {"file": ".headrace/baseline.json", "known": 0, "new": 0, "worsened": 0, "fixed": 0,
                           "moved_from": moved_from}
        return result
    monkeypatch.setattr(Headrace, "check_file", check_file)


@pytest.mark.parametrize("path, moves", [("../outside", None), ("src/tool.rs", {"src/tool.rs": "src/old.rs"})])
def test_each_field_typed_by_scope_takes_the_directory_s_form(projects, monkeypatch, path, moves):
    """A cell per field typed by scope (thresholds.sources, thresholds.override, baseline.moved_from;
    second_opinion above): the moves are those of the files the answer lists. Mutants: the file's thresholds kept,
    the file's moved_from kept"""
    root = projects["plain"]
    directory = tool(root, "check_project", {})["thresholds"]
    _with_file_fields(monkeypatch, "src/old.rs")
    answer = tool(root, "check_project", {"path": path})
    assert "sources" not in answer["thresholds"] and "override" not in answer["thresholds"]
    assert answer["thresholds"] == directory
    assert answer["baseline"].get("moved_from") == moves
    assert all(entry["file"] == path for entry in answer["files"])
    assert errors(answer, result_schema("check_project")) == []
