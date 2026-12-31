"""The deprecation entries of the result table (the design of the target result, section 4.5, rule 4 applied once):
each deprecated key stays at its place with its value during this release; the table names it, where it is carried,
its replacement (or none) and the release that removes it (the next one, the designer's answer 6); the conformance
cells it holds are derived from it; the documents and the CHANGELOG name it. Step 1 of the build: CheckResult.timestamp."""
import re
import time
from pathlib import Path

import pytest

from headrace.core_result_facts import DEPRECATED_CELLS, LEAVES_OUT
from headrace.core_result_fields import BY_NAME, DEPRECATED, NEXT_RELEASE, deprecation_text

import _changelog

ROOT = Path(__file__).resolve().parent.parent
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
# The CheckResult of the API entry points that return the object itself
_CHECK_RESULT = ("api.check_file", "api.check_new_code", "api.check_bytes", "api.check_file_incremental",
                 "api.auto_check")
# The structured entry points of one file whose answer is no CheckResult (step 1: they do not carry timestamp)
_NOT_CARRYING = ("cli.check.json", "cli.check.sarif", "cli.report.json", "mcp.check_file", "mcp.check_new_code",
                 "mcp.pre_flight_check", "mcp.enforcement_check", "mcp.safe_write", "api.check_before_write",
                 "api.check_after_write", "api.safe_write", "api.safe_write_file", "api.safe_write.force")


def _row(path: str):
    return next(row for row in DEPRECATED if row.path == path)


def test_timestamp_is_a_deprecation_entry_with_no_replacement_removed_in_the_next_release():
    row = _row("timestamp")
    assert (row.entries, row.replacement, row.removed) == (_CHECK_RESULT, None, NEXT_RELEASE)
    assert NEXT_RELEASE == "the next release"


def test_timestamp_s_cells_are_the_deprecation_s_and_no_fact_of_today_s_gaps():
    """The 13 cells of the fact "only the Python API's CheckResult carries timestamp" left LEAVES_OUT: the entry
    holds them, each a strict expected failure with the deprecation's words until the next release removes the key"""
    assert [entry for (scope, entry), paths in LEAVES_OUT.items() if "timestamp" in paths] == []
    cells = sorted(entry for (scope, entry), paths in DEPRECATED_CELLS.items() if "timestamp" in paths)
    assert cells == sorted(_NOT_CARRYING)
    assert {DEPRECATED_CELLS[("file", entry)]["timestamp"] for entry in cells} == {deprecation_text(_row("timestamp"))}


def _names_its_entries(row, guard) -> bool:
    """Each entry of the row is an entry point of the result table, or an MCP tool of the tools' table whose answer
    (no check result) carries the deprecated key in a project (analyze_architecture's quality, the designer's answer
    of 2026-11-28, item 1)"""
    from headrace.tools import get_all_tools
    from headrace.tools.argument_rows import TOOL_BY_NAME
    tools = {tool.get_tool_name(): tool for tool in get_all_tools()}

    def carries(entry: str) -> bool:
        name = entry[len("mcp."):] if entry.startswith("mcp.") else None
        if name not in TOOL_BY_NAME:
            return False
        answer = tools[name].execute(guard, {})
        return isinstance(answer, dict) and row.path in answer
    return bool(row.entries) and all(any((scope, entry) in BY_NAME for scope in ("file", "directory"))
                                     or carries(entry) for entry in row.entries)


@pytest.fixture
def project_guard(tmp_path):
    from headrace import Headrace
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    return Headrace(str(tmp_path))


def test_every_deprecation_entry_names_entry_points_of_the_table(project_guard):
    for row in DEPRECATED:
        assert _names_its_entries(row, project_guard), row


def test_a_row_naming_a_tool_that_does_not_answer_the_key_fails_the_guard(project_guard):
    """Planted rows: a tool whose answer has no quality, and a key analyze_architecture does not answer"""
    from headrace.core_result_fields import DIRECTORY, Deprecated
    for wrong in (Deprecated("quality", "scan_project.quality", ("mcp.scan_project",), scopes=(DIRECTORY,)),
                  Deprecated("rating", "analyze_architecture.rating", ("mcp.analyze_architecture",),
                             scopes=(DIRECTORY,))):
        assert not _names_its_entries(wrong, project_guard), wrong


def test_check_result_still_sets_timestamp_during_this_release():
    """Smaller choice 11: a deprecation changes no value; the attribute is the time the result was made"""
    from headrace.core import CheckResult
    before = time.time()
    stamp = CheckResult(file="x.py").timestamp
    assert isinstance(stamp, float) and before <= stamp <= time.time()


def test_docs_api_md_says_timestamp_is_deprecated_and_removed_in_the_next_release():
    block = re.search(r"class CheckResult:\n(.*?)```", API, re.S).group(1)
    line = next(line for line in block.splitlines() if line.strip().startswith("timestamp:"))
    assert "deprecated" in line and NEXT_RELEASE in line
    assert f"`timestamp` is deprecated: no replacement; it is removed in {NEXT_RELEASE}" in API


def _unreleased() -> str:
    return _changelog.section("internal 0.1.3")


def _unreleased_deprecated() -> str:
    """The entries under the heading "### Deprecated" of the CHANGELOG's [Unreleased] section (step 6 of the design:
    one heading of its own, which GUIDE's link to the current version's Deprecated note, #deprecated-1, passes over)"""
    parts = _unreleased().split("\n### Deprecated\n")
    assert len(parts) == 2, "one Deprecated heading in [Unreleased]"
    section = parts[1].split("\n### ", 1)[0].strip()
    assert section and all(line.startswith("- ") for line in section.splitlines())
    return section


def _entry(name: str) -> str:
    """The one entry of the Deprecated heading that begins with the name (after "In `report --format json`, the
    object" for summary)"""
    entries = [line for line in _unreleased_deprecated().splitlines()
               if re.match(rf"- (In `report --format json`, the object )?`{re.escape(name)}`", line)]
    assert len(entries) == 1, (name, entries)
    return entries[0]


def test_the_changelog_announces_every_deprecation_with_its_replacement_and_the_release_that_removes_it():
    """Entry by entry: the entry of each row begins with its name and states its replacement (or "no replacement")
    and the release that removes it; the keys of summary and a one-file report's files are named in summary's entry"""
    for row in DEPRECATED:
        if row.path.startswith("summary.") or row.path == "files":
            assert f"`{row.name}`" in _entry("summary"), row.name
            continue
        entry = _entry(row.name)
        assert (f"replaced by `{row.replacement}`" if row.replacement else "no replacement") in entry, row.name
        assert f"removed in {NEXT_RELEASE}" in entry, row.name
    assert "no replacement" in _entry("summary") and f"removed in {NEXT_RELEASE}" in _entry("summary")


def test_the_changelog_announces_the_deprecated_keys_of_the_rules_file_under_the_same_heading():
    """config_deprecated.DEPRECATED_KEYS, entry by entry: size.overrides and the test_coverage section each begin an
    entry that names the replacement and the release that removes it (one wording for every deprecation)"""
    from headrace.config_deprecated import DEPRECATED_KEYS
    for entry in DEPRECATED_KEYS:
        if entry.old in ("size.overrides", "test_coverage"):
            line = _entry(entry.old)
            assert f"`{entry.new}`" in line and f"removed in {NEXT_RELEASE}" in line, entry.old
    assert "replaced by the top-level `overrides`" in _entry("size.overrides")
    assert "next tag" not in _unreleased_deprecated().replace("until the next tag", "")


def test_no_deprecation_is_left_in_the_other_lists_of_unreleased():
    lists = _changelog.section("internal 0.1.3").replace(_changelog.subsection("internal 0.1.3", "Deprecated"), "")
    assert [line[:60] for line in lists.splitlines() if line.startswith("- Deprecated")] == []


# ---------- Step 4: report --format json's summary object and a one-file report's files ----------

README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
# The design's section 5.1, "What a script that reads today's report --format json must change": each key of the
# summary object, the key that replaces it at the top level (None: none at a path) and the scopes in which the copy
# means the same as it (a one-file report's copies keep the project's numbers, smaller choice 10; its summary.baseline
# gives moved_from in a directory's form, a mapping, where the file's baseline gives the path)
_BOTH, _DIR = ("file", "directory"), ("directory",)
SUMMARY_KEYS = {"total_files": ("total_files", _DIR), "total_functions": ("total_functions", _DIR),
                "total_violations": (None, ()), "total_cycles": ("total_cycles", _DIR),
                "go_ahead": ("go_ahead", _BOTH), "failed_files": (None, ()), "max_risk_score": ("risk_score", _BOTH),
                "project_findings": ("project_findings", _DIR), "languages": ("languages", _DIR),
                "subprojects": ("subprojects", _DIR), "verdict": (None, ()), "files_checked": ("files_checked", _DIR),
                "files_not_checked": ("files_not_checked", _DIR), "baseline": ("baseline", _DIR),
                "unread_sources": ("unread_sources", _DIR)}


def test_every_key_of_report_s_summary_object_is_a_deprecation_entry_with_the_design_s_replacement():
    from headrace.core_result_layouts import LAYOUTS
    keys = [name.partition("@")[0] for name in LAYOUTS["cli.report.json:summary"]]
    assert sorted(keys) == sorted(SUMMARY_KEYS)
    for key, (replacement, same) in SUMMARY_KEYS.items():
        row = _row(f"summary.{key}")
        assert (row.name, row.entries, row.replacement, row.same, row.removed) == (
            f"summary.{key}", ("cli.report.json",), replacement, same, NEXT_RELEASE), key


def test_the_summary_object_and_a_one_file_report_s_files_are_deprecation_entries():
    summary, files = _row("summary"), _row("files")
    assert (summary.entries, summary.replacement, summary.scopes) == (("cli.report.json",), None, _BOTH)
    assert (files.entries, files.replacement, files.scopes) == (("cli.report.json",), None, ("file",))
    texts = {(scope, DEPRECATED_CELLS[(scope, "cli.report.json")]["summary"]) for scope in _BOTH}
    assert texts == {(scope, deprecation_text(summary)) for scope in _BOTH}


def test_the_directory_copies_held_equal_include_those_of_the_files_not_checked():
    """Review F9 of S1, kept: report's JSON losing the count of the files not checked fails a cell"""
    held = {row.path for row in DEPRECATED if "directory" in row.same}
    assert {"summary.files_not_checked", "summary.files_checked", "summary.unread_sources"} <= held


def test_readme_names_each_deprecated_key_of_report_s_json_with_its_replacement():
    paragraph = next(p for p in README.split("\n\n") if p.startswith("**`report --format json`**"))
    for key, (replacement, _) in SUMMARY_KEYS.items():
        assert f"`summary.{key}`" in paragraph, key
        assert replacement is None or f"`summary.{key}` (`{replacement}`" in paragraph or (
            f"`summary.{key}`, " in paragraph and f"`{replacement}`" in paragraph), key
    assert NEXT_RELEASE in paragraph and "check --format json" in paragraph


# The one difference of form between a copy and its replacement (the review's M1): a one-file report's moved_from
MOVED_FROM = ("`summary.baseline` gives it as a mapping of the file to the path whose entries it was judged against, "
              "the top-level `baseline` gives that path, as `check <file> --format json` does")


def test_readme_and_the_changelog_say_that_moved_from_changes_form_in_a_one_file_report():
    paragraph = next(p for p in README.split("\n\n") if p.startswith("**`report --format json`**"))
    assert "`moved_from` changes form" in paragraph and MOVED_FROM in paragraph
    section = _unreleased_deprecated()
    assert "`moved_from` changes form" in section and MOVED_FROM in section
