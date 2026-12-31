"""analyze_architecture's rating becomes a number (the designer's answer of 2026-11-28, item 1: C).

suggestions_per_100_files is appended to the answer: the number of refactoring suggestions (issues_count) per 100
checked files, the files check <dir> counts in files_checked (the scanned files the checks do not leave out whole), as
the measurement of 2026-11-28 took it; rounded to two decimals, null when no file was checked. quality keeps today's
rule by count as a frozen deprecated copy for one tag: the tool's description, docs/API.md and the deprecation table
say so, with its replacement and "removed in the next release"; the server's instructions and the documents no longer
use the word as a rating. (Replaces tests/test_g4_g2_structural_rating.py, which held quality as a structural rating.)
"""
import json
import re
import sys
from pathlib import Path

import pytest

import _changelog
from _size_limits import limit
from headrace import Headrace
from headrace.core_result_fields import DEPRECATED, DIRECTORY, NEXT_RELEASE, deprecation_text
from headrace.tools.scan_tools import (QUALITY_GOOD_BELOW, QUALITY_NEEDS_IMPROVEMENT_BELOW, AnalyzeArchitectureTool)

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
KEY = "suggestions_per_100_files"
TODAY_KEYS = ["file_count", "function_count", "class_count", "issues_count", "issues", "quality", "warnings",
              "warnings_count", "left_out"]  # (warnings_count: line N of design K6)
RATING_WORDS = re.compile(r"\b(good|needs_improvement|poor|structural rating|rating)\b")


BIG = limit("python") + 100  # over Python's built-in file limit (design A: asked of the product)

def _write(root: Path, files: dict) -> Headrace:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return Headrace(str(root))


def _lines(count: int) -> str:
    return "x = 1\n" * count


def _answer(guard: Headrace) -> dict:
    return AnalyzeArchitectureTool().execute(guard, {})


# ---------- Item 1: the number ----------

def test_the_key_is_appended_after_today_s_keys(tmp_path):
    """Additive (the designer's rule 4): every key of today keeps its place; the number comes last"""
    answer = _answer(_write(tmp_path, {"a.py": _lines(1)}))
    assert list(answer) == TODAY_KEYS + [KEY]


def test_the_number_is_suggestions_per_100_checked_files_rounded_to_two_decimals(tmp_path):
    """3 suggestions (three files over 500 lines) in 7 checked files: 42.857... -> 42.86.
    Planted changes: the files of the scan as denominator, no rounding, a factor other than 100"""
    files = {f"m{i}.py": _lines(BIG if i < 3 else 1) for i in range(7)}
    answer = _answer(_write(tmp_path, files))
    assert answer["issues_count"] == 3 and answer["file_count"] == 7
    assert answer[KEY] == 42.86 and isinstance(answer[KEY], float)


def test_a_project_without_a_checked_file_gives_null(tmp_path):
    """No checked file: None (null), the ratio is undefined; a 0.0 would read as "nothing to suggest" for a project
    nothing looked at (the lead's ruling of 2026-11-28: a silence never reads as a pass), never an error"""
    assert _answer(Headrace(str(tmp_path)))[KEY] is None


def test_a_whole_number_stays_a_float(tmp_path):
    answer = _answer(_write(tmp_path, {"a.py": _lines(BIG), "b.py": _lines(1)}))
    assert answer[KEY] == 50.0 and isinstance(answer[KEY], float)


EXEMPT_RULES = "exemptions:\n  - pattern: 'gen/**'\n    reason: generated\n"


@pytest.fixture
def exempt_project(tmp_path):
    """4 scanned files: gen/ exempt from every check, legacy/ matched by ignore_patterns, big/ exempt from size only
    (checked, no size suggestion), src/app.py over the limit"""
    root = tmp_path / "proj"
    rules = EXEMPT_RULES + "  - pattern: 'big/**'\n    reason: vendored\n    checks: [size]\n"
    return root, _write(root, {
        "pyproject.toml": "", ".headrace/rules.yaml": rules,
        ".headrace/enforcement.json": json.dumps({"enforcement": {"ignore_patterns": ["legacy/**"]}}),
        "gen/a_pb.py": _lines(900), "legacy/lib.py": _lines(700), "big/vendored.py": _lines(800),
        "src/app.py": _lines(BIG)})


def test_the_checked_files_are_those_check_counts(exempt_project, monkeypatch, capsys):
    """The files left out whole (exempt from every check, ignore_patterns) are not checked files; a file exempt from
    size alone is checked (it gives no suggestion): 1 suggestion in 2 checked files. The denominator equals
    files_checked of check <dir> --format json. Planted change: file_count as denominator (25.0)"""
    root, guard = exempt_project
    answer = _answer(guard)
    assert answer["file_count"] == 4 and answer["issues_count"] == 1
    assert answer[KEY] == 50.0
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json", "--no-baseline"])
    main()
    assert json.loads(capsys.readouterr().out)["files_checked"] == 2


def test_a_file_of_a_language_the_project_does_not_read_is_no_checked_file(tmp_path, monkeypatch, capsys):
    """A Python project with a C++ file (checked as C++ only in a C++ project) and an R script (checked as R only in
    an R project): neither is a checked file (the scan leaves both out, file_count 2); 1 suggestion in 2 checked
    Python files, as check counts them"""
    root = tmp_path / "proj"
    guard = _write(root, {"pyproject.toml": "", "a.py": _lines(BIG), "b.py": _lines(1),
                          "native/x.cpp": "int f() { return 1; }\n", "tools/plot.R": "x <- 1\n"})
    answer = _answer(guard)
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json", "--no-baseline"])
    main()
    checked = json.loads(capsys.readouterr().out)["files_checked"]
    assert checked == 2 and answer["file_count"] == 2 and answer["issues_count"] == 1 and answer[KEY] == 50.0


def test_every_file_left_out_gives_null(tmp_path):
    guard = _write(tmp_path, {"pyproject.toml": "", ".headrace/rules.yaml": EXEMPT_RULES, "gen/a_pb.py": _lines(900)})
    answer = _answer(guard)
    assert answer["file_count"] == 1 and answer["issues_count"] == 0 and answer[KEY] is None


# ---------- Item 2: quality, the frozen deprecated copy ----------

def test_quality_keeps_today_s_rule_by_count():
    tool = AnalyzeArchitectureTool()
    assert (QUALITY_GOOD_BELOW, QUALITY_NEEDS_IMPROVEMENT_BELOW) == (5, 10)
    assert [tool._assess_quality(n) for n in (0, 4, 5, 9, 10, 400)] == [
        "good", "good", "needs_improvement", "needs_improvement", "poor", "poor"]


def test_quality_is_still_in_the_answer_with_today_s_value(tmp_path):
    files = {f"m{i}.py": _lines(BIG if i < 6 else 1) for i in range(7)}
    answer = _answer(_write(tmp_path, files))
    assert answer["issues_count"] == 6 and answer["quality"] == "needs_improvement"


def _row():
    return next(row for row in DEPRECATED if row.path == "quality")


def test_quality_is_a_deprecation_entry_replaced_by_the_number():
    row = _row()
    assert row.entries == ("mcp.analyze_architecture",) and row.replacement == KEY
    assert row.same == () and row.removed == NEXT_RELEASE and row.scopes == (DIRECTORY,)
    assert row.name == "analyze_architecture.quality"
    assert deprecation_text(row) == (f"deprecated: analyze_architecture.quality (replaced by {KEY}), removed in "
                                     f"{NEXT_RELEASE}")


def test_the_tool_s_description_marks_quality_deprecated_and_names_the_number():
    description = AnalyzeArchitectureTool().get_tool_schema()["description"]
    assert (f"quality is deprecated (today's rule by the number of suggestions, kept unchanged; removed in "
            f"{NEXT_RELEASE}; replaced by {KEY})") in description
    assert (f"{KEY}, the number of refactoring suggestions per 100 checked files (null when no file was "
            f"checked;") in description
    assert not RATING_WORDS.search(description)


def _api_line() -> str:
    lines = [line for line in API.splitlines() if line.startswith("- `analyze_architecture` returns")]
    assert len(lines) == 1
    return lines[0]


def test_docs_api_md_marks_quality_deprecated_with_its_replacement():
    line = _api_line()
    assert (f"`quality` is deprecated: replaced by `{KEY}`; it is removed in {NEXT_RELEASE}") in line
    # the frozen copy's rule, from the constants the code reads (planted change: a cut-off moved in the code only)
    assert (f"it keeps its values until then: `good` with fewer than {QUALITY_GOOD_BELOW} refactoring suggestions, "
            f"`needs_improvement` with fewer than {QUALITY_NEEDS_IMPROVEMENT_BELOW}, and `poor` with "
            f"{QUALITY_NEEDS_IMPROVEMENT_BELOW} or more") in line
    assert (f"`{KEY}`, the number of refactoring suggestions per 100 checked files (the files `check` counts in "
            f"`files_checked`), rounded to two decimals, null when no file was checked") in line


def test_the_changelog_adds_the_number_and_deprecates_quality():
    added = _changelog.subsection("internal 0.1.3", "Added").strip().splitlines()
    # one entry of Added (the entries of a later-merged branch follow it at the end of the list)
    entry = [line for line in added if line.startswith(f"- `analyze_architecture` returns `{KEY}`")]
    assert len(entry) == 1 and "null when no file was checked" in entry[0] and "0.0" not in entry[0]
    deprecated = _changelog.subsection("internal 0.1.3", "Deprecated").strip().splitlines()
    # one entry under the Deprecated heading of [Unreleased] (step 6 of the design moved it there from Changed)
    quality = [line for line in deprecated if line.startswith("- `analyze_architecture.quality`")]
    assert len(quality) == 1 and f"replaced by `{KEY}`" in quality[0] and NEXT_RELEASE in quality[0]


# ---------- Item 3: the word is no rating any more ----------

def _rows(tool: str):
    return [line for line in README.splitlines() if line.startswith("|") and f"`{tool}`" in line]


def test_the_readme_tool_row_gives_the_number_and_the_deprecated_key_without_a_rating():
    row = next(row for row in _rows("analyze_architecture") if row.startswith("| `analyze_architecture`"))
    assert f"`{KEY}` (the number of refactoring suggestions per 100 checked files:" in row
    assert f"`quality` (deprecated, removed in {NEXT_RELEASE}; replaced by `{KEY}`)" in row
    assert not RATING_WORDS.search(row)


def test_the_readme_overview_row_names_the_number_not_a_rating():
    rows = [row for row in _rows("analyze_architecture") if "`scan_project`" in row]
    assert len(rows) == 1 and "suggestions per 100 checked files" in rows[0]
    assert not RATING_WORDS.search(rows[0])


def test_no_document_line_on_the_tool_uses_a_rating_word_but_the_deprecated_key_s():
    """GUIDE, CONFIG.md and docs/API.md: a line naming analyze_architecture uses good / needs_improvement / poor or
    'rating' only in docs/API.md's sentence on the deprecated key"""
    for name, text in (("docs/GUIDE.md", README), ("CONFIG.md", CONFIG), ("docs/API.md", API)):
        for line in text.splitlines():
            if "analyze_architecture" in line and RATING_WORDS.search(line):
                assert name == "docs/API.md" and line == _api_line(), (name, line[:120])
    assert "rating" not in _api_line()


def test_the_server_s_instructions_use_no_rating_word(tmp_path):
    from headrace.mcp_server import server_instructions
    text = server_instructions(_write(tmp_path, {"a.py": _lines(1)}))
    assert not re.search(r"\b(quality|good|needs_improvement|poor|rating)\b", text)
