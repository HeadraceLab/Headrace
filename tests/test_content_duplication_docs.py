"""Design test B-12: the documents of the duplicate body check (design section 10)

CONFIG lists exactly the duplication.content keys and defaults the code reads; the message pieces the documents name
exist as literals in checkers/duplication.py; the GUIDE rows name the eleven public languages and no other; API.md
names every record element; the CHANGELOG line exists; every risk score sentence carries the zero-point exception;
the init header names the body check; TESTING.md names the timing tests.
"""
import re
from pathlib import Path

import _changelog
from headrace.checkers.duplication import CONTENT_SKIPS, CONTENT_SUGGESTION, DuplicationChecker, more_same_body
from headrace.cli_commands import CONTENT_KEYS, RULES_YAML_HEADER

ROOT = Path(__file__).resolve().parents[1]
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
TESTING = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
SOURCE = (ROOT / "src" / "headrace" / "checkers" / "duplication.py").read_text(encoding="utf-8")
PUBLIC = ["Python", "JS/TS", "Go", "Java", "Kotlin", "Rust", "PHP", "C#", "Swift", "C++", "R"]
OTHER = ["Ruby", "Scala", "Dart", "Elixir", "Lua", "Perl", "Haskell", "Objective-C", "Zig", "Clojure", " C,", " C "]
EXCEPTION = "except a `duplicate_content` finding, which carries 0 points at `info`"


def _section(text, heading):
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    nxt = text.find("\n### ", start + len(heading))
    ends = [position for position in (end, nxt) if position != -1]
    return text[start:min(ends)] if ends else text[start:]


def _table(block):
    rows = {}
    for line in block.splitlines():
        match = re.match(r"\| `(\w+)` \| ([^|]*) \| ([^|]*) \|", line)
        if match:
            rows[match.group(1)] = (match.group(2).strip(), match.group(3).strip())
    return rows


def test_config_lists_exactly_the_content_keys_and_defaults():
    rows = _table(_section(CONFIG, "### Duplicate bodies (`duplication.content`)"))
    assert list(rows) == list(CONTENT_KEYS)
    defaults = DuplicationChecker.CONTENT_DEFAULTS
    assert set(CONTENT_KEYS) == {"enabled", *defaults}
    for key, value in defaults.items():
        shown = rows[key][1]
        if key == "ignore":
            assert shown == "—"
        elif isinstance(value, bool):
            assert shown == f"`{str(value).lower()}`", key
        else:
            assert shown == f"`{value}`", key
    assert rows["enabled"][1] == "the value of `duplication.enabled`"
    assert "at least 4" in rows["min_lines"][0] and "at least 20" in rows["min_tokens"][0]


def test_the_message_pieces_exist_in_the_source():
    block = _section(CONFIG, "### Duplicate bodies (`duplication.content`)")
    for piece in ("has the same body as ", " and others (", " in all)"):
        assert piece in block and piece in SOURCE, piece
    # the tail beyond max_findings counts its functions through count_noun (guard 8, class K): its words are built,
    # so the document's piece is held against what the program writes for N = 2, not against a literal of the source
    assert " more functions of this file have the same body as others)" in block
    assert more_same_body(2) == " (2 more functions of this file have the same body as others)"
    assert more_same_body(1) == " (1 more function of this file has the same body as others)"
    assert "function 'load_user' (lines 10-27, 18 lines) has the same body as 'fetch_user' in src/b.py:12" in block
    assert "(lines {line}-{line + lines - 1}, {lines} lines) has the same body as {text}" in SOURCE
    assert "'{other}' in {path}:{other_line}" in SOURCE
    for note in CONTENT_SKIPS.values():
        assert note.replace("{label}", "<Language>") in block
    assert "extract the shared body into one function and call it from each place, or" in CONTENT_SUGGESTION
    assert "extract the shared body into one function and call it from each place, or to add the name to " \
           "`duplication.content.ignore` when the copies are intended" in block


def test_the_readme_rows_name_the_eleven_public_languages_and_no_other():
    checks = next(line for line in README.splitlines() if line.startswith("| **Duplicate bodies** |"))
    feature = next(line for line in README.splitlines() if line.startswith("| Duplicate bodies |"))
    for row in (checks, feature):
        for language in PUBLIC:
            assert language in row, (language, row[:60])
        for language in OTHER:
            assert language not in row, (language, row[:60])
    assert "zero points" in checks and "0 points" in feature


def test_the_name_check_rows_say_they_compare_names():
    assert "(compares names)" in README and "(compares function names)" in README
    assert "The name check compares names; the body check (`duplication.content`, below) compares normalised bodies." \
        in CONFIG


def test_api_names_every_record_element_and_the_scan_project_omission():
    for piece in ("`[name, line, lines, tokens, hash]`", "`\"test\"` as a sixth element", "`content_hashes_truncated`",
                  "The MCP tool `scan_project` returns the entries without these three fields",
                  "### Body hashes (`headrace.content_hash`)", "`violation_points(violation)`",
                  "`ZERO_POINT_INFO_TYPES` (`(\"duplicate_content\",)`)", "DuplicationChecker.check_content("):
        assert piece in API, piece
    assert re.search(r"type: str +# .*\bduplicate_content\b", API)


def test_the_changelog_names_the_feature():
    unreleased = _changelog.section("internal 0.1.2")
    line = next(item for item in unreleased.splitlines() if item.startswith("- Duplicate bodies: "))
    for language in PUBLIC[1:]:
        assert language in line
    assert "(`duplication.content`, CONFIG section 5)" in line and "zero points toward the risk score" in line


def test_every_score_sentence_carries_the_exception():
    # Queue row AZL-13 (ruling U4): the sentences also give the 100 points of a file or path violation
    assert (f"info 5 points ({EXCEPTION}, and a `file` or `path` violation, which counts 100 points: the file, or a "
            "path its check needs, cannot be used)") in CONFIG
    assert "| `duplicate_content` | A function has the same normalised body as another function (section 5) | Set by " \
           "`duplication.content.severity`; 0 points at `info` |" in CONFIG
    assert f"each info-level violation 5 points, {EXCEPTION}, and a `file` or `path` violation" in README
    assert "5 per info, a duplicate body finding at info 0," in README
    assert f"info 5 ({EXCEPTION}, and a `file` or `path` violation, which counts 100)" in API


def test_the_init_header_names_the_body_check():
    assert "and functions with the same normalised body\n#                  (content;" in RULES_YAML_HEADER


def test_testing_names_the_timing_tests():
    for name in ("tests/test_content_duplication_timing.py::test_a_large_group_in_one_file_is_checked_in_linear_time",
                 "test_time_grows_linearly_with_the_number_of_functions",
                 "test_time_grows_linearly_with_one_large_python_function",
                 "test_time_grows_linearly_with_one_multi_line_literal",
                 "test_time_stays_linear_for_deeply_nested_arrow_functions",
                 "test_time_stays_linear_for_deeply_nested_python_functions"):
        assert name in TESTING, name


# ---------- Addendum 5: the rules of rework R1 in the documents ----------

def test_the_documents_name_the_docs_directories_the_benchmark_file_names_and_the_short_strings():
    from headrace.content_hash import NO_PART_DIRECTORIES, NO_PART_FILE_NAMES, SHORT_STRING_CHARACTERS
    block = _section(CONFIG, "### Duplicate bodies (`duplication.content`)")
    directories = ", ".join(f"`{name}`" for name in NO_PART_DIRECTORIES[:-1]) + f", or `{NO_PART_DIRECTORIES[-1]}`"
    names = ", ".join(f"`{name}`" for name in NO_PART_FILE_NAMES[:-1]) + f", or `{NO_PART_FILE_NAMES[-1]}`"
    assert SHORT_STRING_CHARACTERS == 3
    for text in (block, API):
        assert directories in text and names in text
    assert "a one-line string of at most three characters (`'<='`, `'id'`) stays as written" in block
    row = next(line for line in README.splitlines() if line.startswith("| Duplicate bodies |"))
    assert "`docs`" in row and "`*_benchmark.*`" in row and "one-line literals of at most three characters" in row


def test_api_names_the_test_code_field():
    assert "`test_code`" in API and "The MCP tool `scan_project` returns the entries without these three fields" in API
    assert "masked=None" in API


def test_testing_names_the_blank_tail_timing_test():
    assert "test_time_grows_linearly_with_a_long_blank_tail" in TESTING


# ---------- Addendum 6: rework R2 in the documents ----------

def test_config_names_the_scan_thresholds_the_switch_off_and_the_framework_headers():
    block = _section(CONFIG, "### Duplicate bodies (`duplication.content`)")
    assert ("The scan records the bodies of the functions that meet `min_lines` and `min_tokens`, and a change of "
            "either reads the files again on the next scan" in block)
    assert ("With `enabled: false` the scan records no bodies and takes the time it takes without the body check"
            in block)
    assert "a test framework's own headers (gmock's, which include `gtest/gtest.h`) are test code" in block


def test_api_names_the_thresholds():
    for piece in ("min_lines=4, min_tokens=20) -> HashResult", "`ProjectScanning.content_thresholds`",
                  "`DuplicationChecker.scan_thresholds(section)`",
                  "A function takes part when it meets `duplication.content.min_lines` and `min_tokens`"):
        assert piece in API, piece


# ---------- Addendum 8: rework R3 in the documents ----------

def test_the_nesting_note_is_documented_for_the_functions_that_meet_min_lines():
    block = _section(CONFIG, "### Duplicate bodies (`duplication.content`)")
    assert "and when such a function meets `min_lines` the file lists `duplicate bodies for <Language> (functions " \
           "nested deeper than 4 levels take no part)`" in block
    assert '`"nesting"` (a function of at least `min_lines` lines nested deeper than `CONTENT_MAX_NESTING` levels ' \
           'took no part)' in API


def test_api_tells_a_library_caller_to_give_the_scanner_the_checkers_thresholds():
    import inspect
    from headrace.scanner import ProjectScanner
    assert ("gives its scanner the checker's thresholds (`ProjectScanner.content_thresholds = "
            "DuplicationChecker.scan_thresholds(rules['duplication'])`), so that the scan records every function the "
            "checker compares." in API)
    assert "self.content_thresholds: Optional[Tuple[int, int]] = " in inspect.getsource(ProjectScanner.__init__)
    assert DuplicationChecker.scan_thresholds({"content": {"min_lines": 5}}) == (5, 40)


def test_the_readme_says_the_pre_commit_check_scans_the_working_tree():
    assert "so the pre-commit check compares the staged content with a scan of the working tree taken when the check " \
           "runs." in README
    assert "with the last scan" not in README


def test_the_changelog_names_the_init_header():
    unreleased = _changelog.section("internal 0.1.2")
    line = next(item for item in unreleased.splitlines() if item.startswith("- Duplicate bodies: "))
    assert "the header that `headrace init` writes into `.headrace/rules.yaml` names the body check under " \
           "`duplication`" in line


def test_testing_gives_the_timing_sizes_above_the_floor():
    assert "each smaller input takes more than 100 milliseconds, so the ratio bounds any work that grows faster than " \
           "the input" in TESTING
    for piece in ("(9,000 medium functions with 36,000, in each language family)",
                  "(one string literal of 600,000 short lines with 2,400,000)",
                  "(a checked JavaScript file of 2,400 identical functions of distinct names with 9,600, the record bound lifted"):
        assert piece in TESTING, piece
