"""The documents describe the layer note for unmatched files and the warnings of the scan results the way the code
behaves.

- docs/API.md: the skipped_checks list names "layer dependencies (the file matches no layer)", the scan results
  structure has "warnings", and get_dependency_report lists warnings;
- GUIDE.md: the skipped checks row names the note; the mixed-language paragraph and the rows of scan_project,
  dependency_report and analyze_architecture name the warnings of the scan results;
- CONFIG.md: the layers section says an unmatched file lists the note, and the size section says the suggestions to
  split long functions are made file by file, for the files of the languages of the function length check (Python,
  JS/TS, Go, Java and Kotlin);
- docs/API.md, GUIDE.md and the CHANGELOG describe the long-function suggestions file by file (one entry per long
  function of a file, each definition of a name a file defines more than once listed), as CONFIG.md does, and the function
  count of analyze_architecture and report per language family;
- docs/CHANGELOG.md: the Unreleased section records both changes, and its cache format entry names every reason
  for the new version numbers.
"""
import re
from pathlib import Path

import _changelog

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")

NO_LAYER_MATCH_NOTE = "layer dependencies (the file matches no layer)"


def _section(text, heading):
    start = text.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    following = re.search(r"^#{1,%d} " % level, text[start + len(heading):], re.M)
    return text[start:start + len(heading) + (following.start() if following else len(text))]


def _tool_row(name):
    tools = _section(README, "### Tool list")
    return next(line for line in tools.splitlines() if line.startswith(f"| `{name}` |"))


def _unreleased():
    return _changelog.section("internal 0.1.1")


# ---------- The layer note ----------

def test_api_lists_the_unmatched_layer_note():
    block = _section(API, "### CheckResult")
    assert f'"{NO_LAYER_MATCH_NOTE}"' in block
    assert block.index('"layer dependencies (no layers configured)"') < block.index(f'"{NO_LAYER_MATCH_NOTE}"')


def test_readme_skipped_checks_row_names_the_unmatched_layer_note():
    row = next(line for line in README.splitlines() if line.startswith("| Skipped checks |"))
    assert f'"{NO_LAYER_MATCH_NOTE}"' in row


def test_config_layers_section_names_the_unmatched_layer_note():
    block = _section(CONFIG, "## 2. Layers (`layers`)")
    assert f'"{NO_LAYER_MATCH_NOTE}"' in block


def test_changelog_records_the_unmatched_layer_note():
    assert f'"{NO_LAYER_MATCH_NOTE}"' in _unreleased()


# ---------- Warnings in the scan results ----------

def test_api_scan_results_structure_has_warnings():
    block = _section(API, "## Headrace")
    structure = block[block.index("Structure of the scan results:"):]
    assert '"warnings": [' in structure
    assert '"languages": {' in structure


def test_api_dependency_report_lists_warnings():
    row = next(line for line in API.splitlines() if line.startswith("| `get_dependency_report(diagrams="))
    assert "`warnings`" in row


def test_readme_tool_rows_name_the_warnings():
    for name in ("scan_project", "dependency_report", "analyze_architecture"):
        assert "`warnings`" in _tool_row(name), name


def test_readme_mixed_language_paragraph_names_the_scan_results_warnings():
    paragraph = next(line for line in README.splitlines() if line.startswith("A project can hold Python and JavaScript/TypeScript side by side."))
    assert "`warnings` of the scan results" in paragraph
    assert "`dependency_report`" in paragraph and "`analyze_architecture`" in paragraph


def test_changelog_records_the_warnings_of_the_scan_results():
    unreleased = _unreleased()
    assert "`warnings`" in unreleased
    assert "`dependency_report`" in unreleased and "`analyze_architecture`" in unreleased


# ---------- Long-function suggestions file by file; function counts per language family ----------

FILE_BY_FILE = ("made file by file, as the function length check reports them: the functions of each file are judged on "
                "their own, so every long function of a name is listed with its file")


def test_config_size_section_makes_long_function_suggestions_file_by_file():
    block = _section(CONFIG, "## 4. ")
    paragraph = next(line for line in block.splitlines() if line.startswith("Refactoring suggestions (`suggest_refactoring`)"))
    assert FILE_BY_FILE in paragraph
    assert "they cover the Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files, the languages of the function length check" in paragraph
    assert "grouped by language family" not in paragraph and "sorts first" not in paragraph


def test_api_suggest_refactoring_row_makes_long_function_suggestions_file_by_file():
    row = next(line for line in API.splitlines() if line.startswith("| `suggest_refactoring() -> List[Dict]` |"))
    assert ("`large_function` entries are made file by file, as the function length check reports them: one entry "
            "for each long function name of each Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, or Swift file, with its file, whatever the "
            "length of the functions of the same name in other files; a name a file defines more than once gives one "
            "entry for each definition over the limit, in source order, as the function length check reports each "
            "one") in row
    assert "the functions that share a name are judged by the longest one" not in row
    assert "every long function of a Python or JS/TS file is listed" not in row
    assert "stands for it" not in row


def test_api_names_the_function_count_helper():
    paragraph = next(line for line in API.splitlines() if "`scanner.functions_by_family(project_map)`" in line)
    assert ("`scanner.function_count(project_map)` counts the (file, function) pairs within each family, as graph.json "
            "has function nodes, so a name declared in two files counts twice: the function count of "
            "`analyze_architecture` and of `report`, and the `functions` metric of the size trend, all three counted "
            "the same way") in paragraph
    assert "adds up the functions of these groups" not in paragraph


def test_readme_mixed_language_paragraph_describes_long_function_suggestions_file_by_file():
    paragraph = next(line for line in README.splitlines() if line.startswith("A project can hold Python and JavaScript/TypeScript side by side."))
    assert ("the suggestions to split long functions judge each Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ file on its own, "
            "as the function length check does, so each long function of a file is listed with its file, and a name "
            "a file defines more than once is listed once for each definition over the limit") in paragraph
    assert "so every long function is listed with its file" not in paragraph
    assert "whichever file sorts first" not in paragraph


def test_changelog_records_long_function_suggestions_file_by_file_and_the_report_count():
    unreleased = _unreleased()
    assert "Refactoring suggestions judge the function lengths of each file on their own" in unreleased
    assert ("each long Python or JS/TS function name of a file is listed once in `suggest_refactoring` with its file, "
            "whatever the length of the functions of the same name in other files, and within one file the functions "
            "that share a name are judged by the longest one") in unreleased
    assert "every long Python or JS/TS function is listed" not in unreleased
    assert "`total_functions`" in unreleased


def test_changelog_names_every_reason_for_the_new_cache_format_versions():
    entry = next(line for line in _unreleased().splitlines()
                 if line.startswith("- The cache formats of the incremental and parallel scans have new version numbers"))
    for reason in ("file entries now record their language",
                   "JS/TS function lengths cover arrow functions, function expressions and generators",
                   "line numbers in files with lone CR line breaks",
                   "`import type X = require('m')`"):
        assert reason in entry, reason
