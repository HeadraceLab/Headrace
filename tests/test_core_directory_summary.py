"""The summary of check <dir> below both front ends (core_directory_summary, stream dir-move of 2026-11-29): it holds
data only, the JSON keys, the part of the combined summary and what the lines are written from; the command line
writes the lines each output format adds (cli_check_summary.summary_lines). cli_check_summary and
cli_report_languages re-export the names they moved, as the very same objects."""
from types import SimpleNamespace

from headrace.checkers.base import Violation
from headrace.cli_check_summary import summary_lines
from headrace.core_directory_summary import add_not_checked, check_summary


def _result(file, violations=(), level="low"):
    return SimpleNamespace(file=file, violations=list(violations), go_ahead=True, risk_score=0, skipped_checks=[],
                           risk_level=level, analysis_mode="ast")


def test_the_summary_holds_data_and_the_command_line_writes_its_lines(tmp_path):
    finding = Violation(type="artifact_placement", severity="warning", message="m", file="data/d.csv")
    results = [_result("src/a.py"), _result("data/d.csv", [finding]), _result("gen/b.py", level="not_checked")]
    summary = add_not_checked(check_summary(tmp_path, results, {"src/a.py", "gen/b.py"}), results[::2])
    assert "text" not in summary and "markdown" not in summary
    assert (summary["projects"], summary["project_findings"]) == (["data/d.csv (missing)"], 1)
    assert summary["sentence"] == "1 project finding (data/d.csv (missing))"
    assert summary["json"]["files_checked"] == 1
    assert summary["json"]["files_not_checked"] == {"total": 1, "by_kind": {"no checks for its type": 1}}
    lines = summary_lines(summary, go_ahead=True)
    assert lines["text"] == ["1 checked file passes", "1 file not checked (no checks for its type 1)",
                             "Project findings (1): data/d.csv (missing)"]
    assert lines["markdown"] == ["1 checked file passes\n", "1 file not checked (no checks for its type 1)\n",
                                 "## Project findings (1)\n", "- data/d.csv (missing)", ""]
    assert summary_lines(summary, go_ahead=False)["text"][0] == "1 file not checked (no checks for its type 1)"


def test_several_languages_give_the_data_of_the_languages_line(tmp_path):
    scan = {"project_languages": ["python", "go"], "languages": ["python", "go"],
            "files": [{"path": "a.py", "language": "python"}, {"path": "svc/main.go", "language": "go"}],
            "subprojects": {"roots": {"go": [{"root": "svc", "manifest": "svc/go.mod", "kind": "go.mod"}]}}}
    summary = check_summary(tmp_path, [_result("a.py"), _result("svc/main.go")], {"a.py", "svc/main.go"}, scan)
    assert summary["languages_line"]["names"] == ["python", "go"]
    assert summary["json"]["languages"] == {"go": 1, "python": 1}
    summary = add_not_checked(summary, [])
    assert summary_lines(summary, True)["text"] == ["Languages: python (primary), go; sub-projects: go svc"]


def test_the_command_line_re_exports_the_summary_as_the_same_objects():
    from headrace import cli_check_summary, cli_report, cli_report_languages, core_directory_summary
    for name in ("check_summary", "directory_skips", "no_layer_note", "directory_reason", "report_skips",
                 "add_not_checked", "source_results", "MISSING_FILE"):
        assert getattr(cli_check_summary, name) is getattr(core_directory_summary, name), name
    for name in ("_several_languages", "_subproject_roots", "_checked_languages", "PRIMARY_OWN_LANGUAGES"):
        assert getattr(cli_report_languages, name) is getattr(core_directory_summary, name), name
    assert cli_report._several_languages is core_directory_summary._several_languages


def test_the_lines_come_in_the_order_check_printed_them_before_the_move():
    """summary_lines writes every line the summary's data asks for in the order the summary functions appended them
    before the move: the not-checked counts first, then the project findings, the languages, the layer violations, the
    unread sources and the baseline's update hint (stream dir-move: the outputs are byte for byte main's)"""
    summary = {"projects": ["renv.lock"], "project_findings": 1, "unread": ["a.lua"], "update_hint": (1, 2),
               "languages_line": {"names": ["python", "go"], "primary": "python", "roots": {}, "marks": None},
               "json": {"files_checked": 2, "files_not_checked": {"total": 1, "by_kind": {"exempt": 1}},
                        "layer_violations": {"total": 1, "by_pair": [{"source": "a", "target": "b", "count": 1}]}}}
    text = summary_lines(summary, go_ahead=True)["text"]
    starts = ["all 2 checked files pass", "1 file not checked", "Project findings", "Languages:", "Layer violations",
              "Not checked:", "baseline:"]
    assert len(text) == len(starts) and all(line.startswith(start) for line, start in zip(text, starts)), text
    assert len(summary["markdown"]) == len(text) + 2  # the project findings: a heading, an item and a blank line
