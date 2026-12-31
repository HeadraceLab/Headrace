"""No advice and no count is made from the length of a generated file (the designer's answer 4.3 of 2026-11-29, ruled
for the outputs beside the check on 2026-11-30): file length is not checked for a generated file, so the refactoring
suggestions (report, MCP suggest_refactoring, Headrace.suggest_refactoring(), MCP analyze_architecture's issues) give
it no large_file entry, and the size trend counts it neither in files_over_limit nor as the largest file, which is
the largest file whose length is checked. A file written by hand keeps all of these.
"""
import pytest

from conformance.entry_calls import cli_json, tool
from headrace import Headrace
from headrace.languages import language_family
from test_generated_file_length import CASES, _project

from _size_limits import limit

CASE = pytest.mark.parametrize("case", CASES, ids=lambda case: case.language)


def _lines(case) -> int:
    return len(case.text(False).splitlines())


def _named(tmp_path, case):
    """The project with its language named, as the Python API's language= names it, so that the MCP tools and the
    command line read it as the same language (a C++ project of headers alone names it)"""
    return _project(tmp_path / "p", case, f"language: {case.language}\n")


def _large(suggestions) -> list:
    return sorted(item["file"] for item in suggestions if item.get("type") == "large_file")


@CASE
def test_the_suggestions_name_the_file_written_by_hand_only(tmp_path, case):
    root = _named(tmp_path, case)
    assert _large(Headrace(str(root), language=case.language).suggest_refactoring()) == [case.by_hand]
    answer = tool(root, "suggest_refactoring", {})
    assert _large(answer["suggestions"]) == [case.by_hand] and answer["by_type"].get("large_file") == 1, answer
    report = cli_json(root, "report", "--format", "json")
    assert _large(report["suggestions"]) == [case.by_hand]


@CASE
def test_analyze_architecture_s_issues_hold_no_advice_on_the_generated_file(tmp_path, case):
    root = _named(tmp_path, case)
    answer = tool(root, "analyze_architecture", {})
    assert [issue for issue in answer["issues"] if "file exceeds" in issue] == [
        f"file exceeds {limit(language_family(case.language))} lines ({_lines(case)} lines), look at whether the file "
        "holds more than one responsibility; "
        "if it is one unit, say so in overrides with a reason"], answer["issues"]
    assert answer["issues_count"] == len(Headrace(str(root), language=case.language).suggest_refactoring())


@CASE
def test_the_trend_counts_the_file_written_by_hand_only(tmp_path, case):
    root = _named(tmp_path, case)
    Headrace(str(root), language=case.language).scan_project()
    snapshot = tool(root, "scan_trend", {})["snapshots"][-1]
    assert snapshot["files_over_limit"] == 1, snapshot
    # the generated file holds one line more (its mark): the largest file whose length is checked is the other
    assert (snapshot["largest_file"], snapshot["largest_file_lines"]) == (case.by_hand, _lines(case)), snapshot


STEP = ("A history recorded while a generated file still counted shows one step at the first snapshot that leaves it "
        "out: `files_over_limit` lower and another `largest_file`, with no change of the code behind it.")


def test_the_trend_documents_say_why_an_existing_history_steps_once():
    """Where a person reads about the trend (GUIDE, the size trend and scan_trend), not only in the CHANGELOG
    (review of followups-1130, the lead's ruling 7)"""
    from pathlib import Path
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert readme.count(STEP) == 2


def test_config_md_names_the_advice_withheld_as_the_program_words_it():
    """CONFIG.md's paragraph on generated Go files says what the outputs beside the check withhold from such a file:
    advice on its length, which for a file written by hand is a question about its responsibilities (the designer's
    answer 3 of 2026-12-05), not advice to split it (the look at size-words, L1)"""
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    [paragraph] = [line for line in text.splitlines() if line.startswith("A Go file that carries the header line")]
    assert "does any of them give advice on the file's length or count it over the limit" in paragraph, paragraph
    assert "splitting the file" not in paragraph
