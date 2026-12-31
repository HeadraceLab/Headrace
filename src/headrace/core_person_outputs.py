"""The outputs a person reads, once (the sixth table; the designer's Q13, step 7 of the design of the result of a
check): which field of the result each output shows, the mandatory set of (d) marked. It is a specification held by
tests (tests/test_core_person_outputs.py), not a generator: it holds no order of fields, no words of a label beyond
the cell's and no renderer; the layout of each output stays in its code, and a change of layout is a change of that
code and of its cells, in one commit.

A row: one output for a person and its scope, as the result table names it (core_result_fields: the entry points
whose answer is not structured, ten). A column: a field of the result (core_result_fields.FIELDS, nested keys
included), or a value an output prints that is no field of the result (OWN_VALUES). A cell: SHOWN, with the label or
the place the output gives the value; NOT_SHOWN; or FILTERED, shown only where its filter (FILTERS) holds, with the
document sentence that states the filter. Every column has a cell in every row.
"""
from typing import Dict, NamedTuple, Tuple

from headrace.core_result_fields import DIRECTORY, FIELDS, FILE, entry_points

SHOWN, NOT_SHOWN, FILTERED = "shown", "not shown", "shown, filtered"
GUIDE, API = "docs/GUIDE.md", "docs/API.md"


class Filter(NamedTuple):
    rule: str
    document: str = ""
    sentence: str = ""  # the words of the document that state the filter
    mandatory: str = ""  # the decision that allows the filter on a mandatory field ("": none does)


class Cell(NamedTuple):
    kind: str
    place: str = ""  # SHOWN and FILTERED: the label or the place; NOT_SHOWN: why, where it is worth saying
    filter: str = ""  # FILTERED: a key of FILTERS


FILTERS: Dict[str, Filter] = {
    "header line": Filter("a staged file that has a header line (errors or warnings, counted or known)", GUIDE,
                          "a file with only info findings, or none, gets no line",
                          "the designer's answer 5 A as the lead's ruling Q5 reads it"),
    "errors and warnings": Filter("the errors and the warnings", GUIDE, "the lines `pre-commit` prints per file, "
                                  "which hold the errors and warnings", "the designer's note on smaller choice 15"),
    "own reader": Filter("a file of a language whose row names a grammar answers `own`", API,
                         "when a file of a language with a tree-sitter grammar is read by the own reader alone"),
    "checked": Filter("a target some check ran for", GUIDE, "none of them prints a Risk score line",
                      "the lead's ruling G1 on step 5"),
    "not checked": Filter("a target no check ran for: its Verdict line is the summary of its result", GUIDE,
                          "is the summary of its result"),
    "skipped directory": Filter("a staged file under a directory the scan skips", GUIDE,
                                "name it before the closing line with the summary of `check <file>`"),
    "project limits": Filter("a file whose limits are the project's (no size override or family limit sets one)",
                             GUIDE, "`pre-commit` prints the line of `check <directory>` before its last line"),
    "project language": Filter("a staged file of a language the project checks (a file of another language has no "
                               "note: the closing line counts it among the files not checked when the check passes, "
                               "and names the files that do not pass when it does not)", GUIDE,
                               "gives no note of a staged file of a language the project does not check",
                               "the designer's answer 10 A (the notes as `check <dir>` merges them)"),
    "several languages": Filter("a project of several languages", GUIDE,
                                "`headrace check .` writes the same languages and the sub-projects per family in one "
                                "line"),
    "all pass": Filter("every checked file passes", GUIDE, "the text and Markdown outputs print \"1 checked file "
                       "passes\" (or \"all 3 checked files pass\")"),
    "does not pass": Filter("a file that does not pass", GUIDE, "they name the files that do not pass instead"),
    "findings": Filter("a file that has findings", GUIDE, "give each file that has findings"),
    "cycles": Filter("the suggestions of a circular dependency", GUIDE,
                     "The HTML report shows the number of circular dependencies and lists each cycle"),
}

ROWS: Tuple[Tuple[str, str], ...] = tuple((scope, entry) for scope in (FILE, DIRECTORY)
                                          for entry in entry_points(scope, structured=False))
# The values an output prints that are no field of the result: report's own keys (core_result_fields.OWN_KEYS) and the
# values no structured answer carries. A one-file report's Circular dependencies line is dropped (answer 9 B): no column
OWN_VALUES = ("total_files", "total_functions", "total_cycles", "total_violations", "suggestions", "project path",
              "project language", "sub-project roots", "sub-project manifests", "closing line")
COLUMNS = tuple(field.path for field in FIELDS) + OWN_VALUES

# Groups of rows, by entry point and scope
_ROWS_OF = {name: tuple(row for row in ROWS if row[1] == name) for name in {row[1] for row in ROWS}}
TEXT, MARKDOWN = _ROWS_OF["cli.check.text"], _ROWS_OF["cli.check.markdown"]
REPORT_MD, REPORT_HTML = _ROWS_OF["cli.report.markdown"], _ROWS_OF["cli.report.html"]
PRE_COMMIT = _ROWS_OF["cli.pre-commit"] + _ROWS_OF["cli.pre-commit.worktree"]
CHECK, REPORTS = TEXT + MARKDOWN, REPORT_MD + REPORT_HTML


def of(rows, scope: str):
    return tuple(row for row in rows if row[0] == scope)


ONE_FILE = of(CHECK + REPORTS, FILE)  # the outputs of one file's result
SEVERAL = of(ROWS, DIRECTORY) + PRE_COMMIT  # the outputs of several files (pre-commit: no directory result)
DIR_ROWS = of(ROWS, DIRECTORY)


def _rest(*given) -> Tuple[Tuple[str, str], ...]:
    """The rows none of the groups given holds"""
    taken = {row for rows in given for row in rows}
    return tuple(row for row in ROWS if row not in taken)


def _shown(place: str) -> Cell:
    return Cell(SHOWN, place)


def _filtered(place: str, key: str) -> Cell:
    return Cell(FILTERED, place, key)


def _not(why: str = "") -> Cell:
    return Cell(NOT_SHOWN, why)


_NONE = _not()
_DIRECTORY_FIELD = _not("a field of a directory's result")
_FILE_FIELD = _not("a field of one file's result")
_ANALYSIS = _filtered("the Analysis line after the Thresholds line (a directory and pre-commit: the files per mode)",
                      "own reader")
_THRESHOLD = ((CHECK + REPORTS, _shown("the Thresholds line")),
              (PRE_COMMIT, _filtered("the Thresholds line of `check <dir>`", "project limits")))
_MARK = ((CHECK + REPORTS, _shown("the tag before the message ([baseline], [worsened, was <n>]; a new finding has "
                                  "none)")),
         (PRE_COMMIT, _filtered("the tag before the message", "errors and warnings")))
_FAILING_FILES = "the list of the files that do not pass"
# The rule of each finding, in the one written form <id> (<source>) of ruling S4 (config_sources.rule_pair); a finding
# no rule makes shows nothing
_RULE = ((TEXT, _shown("the 'Rule: <id> (<source>)' line under the finding, after its 'Suggestion:' line")),
         (MARKDOWN + REPORT_HTML, _shown("the Rule column, '<id> (<source>)'")),
         (REPORT_MD, _shown("the end of the finding's line, '[rule: <id> (<source>)]'")),
         (PRE_COMMIT, _filtered("the end of the message's line, '[rule: <id> (<source>)]'", "errors and warnings")))


# The origin of a finding of a second opinion (the designer's answer 40), in the finding's tag; no other finding has one
_ORIGIN = ((CHECK + REPORT_HTML, _shown("the tag or the Type column, after the type: [second_opinion: <name>]")),
           (REPORT_MD, _shown("the tag before the message, [second_opinion: <name>]")),
           (PRE_COMMIT, _filtered("the tag before the message, [second_opinion: <name>]", "errors and warnings")))
# Whether the second opinion decides the verdict: the end of the reason, wherever an output gives the reason
# (block_reason: "; the second opinion of '<name>' decides: without its findings this file passes")
_DECIDES = ((of(TEXT, FILE), _shown("the end of the Reason line, when the opinion decides")),
            (PRE_COMMIT, _filtered("the end of the line under the file's messages, when the opinion decides",
                                   "header line")),
            (_rest(of(TEXT, FILE), PRE_COMMIT), _NONE))
_OPINION_NOTE = _not("an opinion that was not given is said by its note among the skipped checks")
# What ran: the one line of the result, once, after the Analysis line (core_second_opinion.ran_line; design K9)
_RAN_LINE = ((ROWS, _shown("the 'Second opinion: ran <command> (<program>) for <n> files, enabled by <what>' line, "
                           "once per result")),)


class Column(NamedTuple):
    """A column of the table: its path (a field of the result, or one of OWN_VALUES) and its cells, ((rows, cell),
    ...), every row once"""
    path: str
    cells: Tuple[Tuple[Tuple[Tuple[str, str], ...], Cell], ...]


_SPEC = (
    ("file", ((TEXT, _shown("the 'Check result:' heading")), (MARKDOWN, _shown("the 'Check result:' heading")),
              (of(REPORTS, FILE), _shown("the File line of the overview")),
              (of(REPORTS, DIRECTORY), _shown("the Project path line; a subdirectory: the Directory line after it")),
              (PRE_COMMIT, _filtered("the header lines and the line under the file's messages", "header line")))),
    ("risk_score", ((CHECK + REPORTS, _filtered("the Risk score line (a directory's: the highest)", "checked")),
                    (PRE_COMMIT, _filtered("the line under the file's messages, (<n>/100", "header line")))),
    ("go_ahead", ((CHECK + REPORTS, _shown("the Verdict line (a directory's: of every file)")),
                  (PRE_COMMIT, _filtered("the line under the file's messages: passes, does not pass",
                                         "header line")))),
    ("risk_level", ((ROWS, _NONE),)),
    ("summary", ((CHECK + REPORTS, _filtered("the Verdict line", "not checked")),
                 (PRE_COMMIT, _filtered("a line before the closing line", "skipped directory")))),
    ("violations", ((CHECK, _shown("the violations listed ('Found <n> violations:', the Violations table)")),
                    (REPORT_MD, _shown("File Details")), (REPORT_HTML, _shown("the Violations table")),
                    (PRE_COMMIT, _filtered("the header lines and the messages under them", "errors and warnings")))),
    ("violations[].type", ((CHECK + REPORT_HTML, _shown("[type], the Type column")), (_rest(CHECK, REPORT_HTML),
                                                                                       _NONE))),
    ("violations[].severity", ((CHECK + REPORTS, _shown("the icon before the message, the Severity column; the "
                                                        "Statistics table")),
                               (PRE_COMMIT, _filtered("the header line's icon and count of the errors and the "
                                                      "warnings, whose messages follow; the line under the messages "
                                                      "counts every severity, info included", "errors and warnings")))),
    ("violations[].message", ((CHECK + REPORTS, _shown("the message lines, the Description column")),
                              (PRE_COMMIT, _filtered("the lines under the header line", "errors and warnings")))),
    ("violations[].line", ((CHECK + REPORT_HTML, _shown("(line <n>), <file>:<n>, the Location or Line column; '-' "
                                                        "for a finding of the whole file")),
                           (_rest(CHECK, REPORT_HTML), _NONE))),
    ("violations[].file", ((of(CHECK, FILE), _not("the heading names the result's file")),
                           (of(CHECK, DIRECTORY), _shown("(<file>:<line>), the Location column")),
                           (REPORT_MD, _shown("the File Details heading")), (REPORT_HTML, _shown("the File column")),
                           (PRE_COMMIT, _filtered("the header line", "errors and warnings")))),
    ("violations[].suggestion", ((of(TEXT, FILE) + of(TEXT, DIRECTORY), _shown("the 'Suggestion:' line")),
                                 (_rest(TEXT), _not("check's Markdown, the reports and pre-commit show no "
                                                    "suggestion")))),
    ("violations[].baseline", _MARK),
    ("violations[].was", _MARK),
    ("violations[].rule_id", _RULE),
    ("violations[].rule_source", _RULE),
    ("violations[].source", _ORIGIN),
    # a size finding within the range above its limit (design A): its level, info, is shown; the key has no words
    ("violations[].within_range", ((ROWS, _not("the finding's level, info, shows it")),)),
    ("skipped_checks", ((CHECK + REPORTS, _shown("the 'Skipped:' lines, the Skipped checks section")),
                        (PRE_COMMIT, _filtered("the 'Skipped:' lines, merged as `check <dir>` merges them; the "
                                               "baseline note and a skipped directory's note on lines of their own",
                                               "project language")))),
    # the records of cuts (design K3): a person reads each as its note, its line among the skipped checks; no new line
    *((path, ((CHECK + REPORTS, _shown("its note: a line among the 'Skipped:' lines, the Skipped checks section")),
              (PRE_COMMIT, _filtered("its note: a line among the 'Skipped:' lines, merged as `check <dir>` merges "
                                     "them", "project language"))))
      for path in ("skips", "skips[].note")),
    *((f"skips[].{name}", ((ROWS, _not("its note says it")),))
      for name in ("cause", "rule", "words", "consequence", "checks", "file", "source", "covers", "at", "limit",
                   "measure")),
    ("thresholds", _THRESHOLD),
    ("thresholds.max_file_lines", _THRESHOLD), ("thresholds.max_function_lines", _THRESHOLD),
    ("thresholds.max_class_methods", _THRESHOLD), ("thresholds.max_nesting", _THRESHOLD),
    ("thresholds.warn_file_lines", _THRESHOLD),
    ("thresholds.warn_function_lines", _THRESHOLD),
    ("thresholds.range_percent", _THRESHOLD),  # "range 10 %" (design A)
    ("thresholds.source", ((CHECK + REPORTS + PRE_COMMIT, _shown("the Thresholds line: the rules' source, once per "
                                                                 "output")),)),
    ("thresholds.sources", ((ONE_FILE, _shown("the Thresholds line: the source of each limit")),
                            (PRE_COMMIT, _not("pre-commit gives the rules' source once, as `check <dir>`")),
                            (DIR_ROWS, _FILE_FIELD))),
    ("thresholds.overrides", ((DIR_ROWS + PRE_COMMIT, _shown("the Thresholds line: <n> size overrides")),
                              (ONE_FILE, _not("a one-file output names the matching entry, thresholds.override")))),
    ("thresholds.override", ((ONE_FILE, _shown("the Thresholds line: size.overrides '<pattern>'")),
                             (PRE_COMMIT, _not("pre-commit gives the rules' source once, as `check <dir>`")),
                             (DIR_ROWS, _FILE_FIELD))),
    ("thresholds.by_family", ((SEVERAL, _shown("a 'Thresholds of <family>' line per family")),
                              (ONE_FILE, _DIRECTORY_FIELD))),
    ("score_points", ((of(TEXT, FILE), _shown("the Points line")), (_rest(of(TEXT, FILE)), _NONE))),
    ("block_reason", ((of(TEXT, FILE), _shown("the Reason line")),
                      (PRE_COMMIT, _filtered("the line under the file's messages, after the risk", "header line")),
                      # a file no check ran for that a rule at threshold 0 refuses: why, as the text says it (G-1)
                      (of(MARKDOWN, FILE), _filtered("the Reason line under the Verdict line", "not checked")),
                      (_rest(of(TEXT + MARKDOWN, FILE), PRE_COMMIT), _NONE))),
    ("analysis_mode", ((ROWS, _ANALYSIS),)),
    ("second_opinion", _DECIDES), ("second_opinion.source", _DECIDES), ("second_opinion.decides", _DECIDES),
    ("second_opinion.state", ((ROWS, _OPINION_NOTE),)), ("second_opinion.reason", ((ROWS, _OPINION_NOTE),)),
    ("second_opinion.ended", ((ROWS, _OPINION_NOTE),)),
    ("second_opinion.findings", ((ROWS, _not("the findings themselves are listed, each with its origin")),)),
    *((f"second_opinion.{name}", ((ROWS, _not("a directory's numbers of files: the notes of the files whose opinion "
                                              "was not given are among the skipped checks")),))
      for name in ("answered", "not_checked", "not_asked")),
    *((f"second_opinion.{name}", _RAN_LINE) for name in ("command", "program", "enabled_by")),
    ("baseline", ((CHECK + REPORTS, _shown("the known findings from the baseline")),
                  (PRE_COMMIT, _filtered("the known findings line under the file's messages", "header line")))),
    ("baseline.file", ((ROWS, _NONE),)),
    ("baseline.known", ((CHECK + REPORTS, _shown("'<n> known findings from the baseline not counted'; the reports: "
                                                 "'Known findings from the baseline, not counted'")),
                        (PRE_COMMIT, _filtered("the known findings line under the file's messages", "header line")))),
    ("baseline.new", ((ROWS, _NONE),)), ("baseline.worsened", ((ROWS, _NONE),)), ("baseline.fixed", ((ROWS, _NONE),)),
    ("baseline.moved_from", ((CHECK + REPORTS, _shown("'baseline: <file> is judged as <path>'")),
                             (PRE_COMMIT, _filtered("'baseline: <file> is judged as <path>'", "header line")))),
    ("timestamp", ((ROWS, _NONE),)),
    ("files", ((of(CHECK, DIRECTORY), _filtered(_FAILING_FILES, "does not pass")),
               (of(REPORTS, DIRECTORY), _filtered("File Details, the File column", "findings")),
               (ONE_FILE + PRE_COMMIT, _DIRECTORY_FIELD))),
    ("files[].file", ((of(CHECK, DIRECTORY), _filtered(_FAILING_FILES, "does not pass")),
                      (of(REPORTS, DIRECTORY), _filtered("the File Details heading, the File column", "findings")),
                      (ONE_FILE + PRE_COMMIT, _DIRECTORY_FIELD))),
    ("files[].risk_score", ((of(MARKDOWN, DIRECTORY), _filtered(_FAILING_FILES + ", (<n>/100)", "does not pass")),
                            (of(REPORT_MD, DIRECTORY), _filtered("the File Details heading", "findings")),
                            (_rest(of(MARKDOWN + REPORT_MD, DIRECTORY)), _NONE))),
    ("files[].go_ahead", ((of(CHECK, DIRECTORY), _filtered(_FAILING_FILES, "does not pass")),
                          (of(REPORT_MD, DIRECTORY), _filtered("the Verdict line names the files that do not pass; "
                                                               "the File Details heading", "findings")),
                          (of(REPORT_HTML, DIRECTORY), _filtered("the Verdict line: the files that do not pass",
                                                                 "does not pass")),
                          (ONE_FILE + PRE_COMMIT, _DIRECTORY_FIELD))),
    *((path, ((ROWS, _NONE),)) for path in ("files[].risk_level", "files[].violations_count", "files[].score_points",
                                            "files[].block_reason")),
    ("files[].skipped_checks", ((ROWS, _not("merged into the notes of the directory, skipped_checks")),)),
    ("files[].skips", ((ROWS, _not("merged into the records of the directory, skips, each shown as its note")),)),
    ("files[].analysis_mode", ((ROWS, _ANALYSIS),)),
    # each entry's second opinion (the lead's answer of 2026-11-30): a person reads its note among the skipped checks
    # and, when it decides, the end of the file's reason
    *((f"files[].second_opinion{name}", ((ROWS, _not("the file's note among the skipped checks and the end of its "
                                                       "reason when the opinion decides")),))
      for name in ("", ".source", ".state", ".reason", ".findings", ".decides", ".ended")),
    # what ran for an entry: the directory's one line names it, with the number of its files (design K9)
    *((f"files[].second_opinion.{name}", ((ROWS, _not("the directory's one 'Second opinion: ran' line names it")),))
      for name in ("command", "program", "enabled_by")),
    *((path, ((of(CHECK, DIRECTORY), _shown("the 'Layer violations by pair:' line")), (_rest(of(CHECK, DIRECTORY)),
                                                                                       _NONE)))
      for path in ("layer_violations", "layer_violations.by_pair", "layer_violations.by_pair[].source",
                   "layer_violations.by_pair[].target", "layer_violations.by_pair[].count")),
    ("layer_violations.total", ((ROWS, _not("the line gives the count of each pair")),)),
    *((path, ((DIR_ROWS, _shown("the note of the Skipped lines: tree-sitter could not read <n> functions in <m> files")),
              (PRE_COMMIT, _shown("the merged note of the Skipped lines")), (ONE_FILE, _DIRECTORY_FIELD)))
      for path in ("unmeasured_functions", "unmeasured_functions.total", "unmeasured_functions.files",
                   "unmeasured_functions.by_language")),
    *((path, ((DIR_ROWS, _shown("the line 'Not checked: <n> source files no language of this project reads'")),
              (ONE_FILE, _DIRECTORY_FIELD),
              (PRE_COMMIT, _not("pre-commit counts such a file among the files not checked on its closing line"))))
      for path in ("unread_sources", "unread_sources.total", "unread_sources.by_extension")),
    ("unreadable_dirs", ((ROWS, _not("a warning on standard error")),)),
    # the symbolic links the scan did not enter (AZ14-2): the one line that names them, each with where it leads
    *((path, ((of(CHECK, DIRECTORY), _shown("the line 'the scan did not enter <n> directory symbolic links: <path> "
                                            "(<where it leads>)'")),
              (of(REPORTS, DIRECTORY), _shown("the Not entered line of the overview")),
              (ONE_FILE, _DIRECTORY_FIELD),
              (PRE_COMMIT, _not("pre-commit checks the staged files; the scan's warning names the links"))))
      for path in ("links_not_entered", "links_not_entered[].path", "links_not_entered[].target",
                   "links_not_entered[].state", "links_not_entered[].reason")),
    # the directories a file switched off (design K5, line L1): each by its line, the first five, then a count
    *((path, ((of(CHECK, DIRECTORY), _shown("a line each: '<file>: marks <directory> as <what>, a directory the scan "
                                            "does not enter; no file under it is checked'")),
              (of(REPORTS, DIRECTORY), _shown("a Not entered line each in the overview")),
              (ONE_FILE, _DIRECTORY_FIELD),
              (PRE_COMMIT, _not("pre-commit names a staged file's directory on the line of the file's summary"))))
      for path in ("directories_not_entered", "directories_not_entered[].path", "directories_not_entered[].by",
                   "directories_not_entered[].rule", "directories_not_entered[].note")),
    ("files_checked", ((DIR_ROWS, _filtered("'<n> checked files pass'", "all pass")),
                       (ONE_FILE + PRE_COMMIT, _DIRECTORY_FIELD))),
    *((path, ((DIR_ROWS, _shown("'<n> files not checked (<kind> <n>)'")), (ONE_FILE + PRE_COMMIT, _DIRECTORY_FIELD)))
      for path in ("files_not_checked", "files_not_checked.total", "files_not_checked.by_kind")),
    ("analysis_modes", ((SEVERAL, _ANALYSIS), (ONE_FILE, _DIRECTORY_FIELD))),
    ("languages", ((DIR_ROWS, _shown("the Languages line: the names, not the counts")),
                   (ONE_FILE + PRE_COMMIT, _DIRECTORY_FIELD))),
    ("subprojects", ((of(CHECK, DIRECTORY), _shown("the Languages line: 'sub-projects:' and the families")),
                     (of(REPORTS, DIRECTORY), _shown("the Sub-projects table: the Family column")),
                     (ONE_FILE + PRE_COMMIT, _DIRECTORY_FIELD))),
    ("language_marks", ((of(CHECK, DIRECTORY), _shown("the Languages line: '(detected)' after a detected language")),
                        (of(REPORTS, DIRECTORY), _shown("the Languages line: '(detected)' after a detected language")),
                        (ONE_FILE + PRE_COMMIT, _DIRECTORY_FIELD))),
    ("project_findings", ((of(CHECK, DIRECTORY), _shown("'Project findings (<n>)'")),
                          (of(REPORTS, DIRECTORY), _shown("the Verdict line: <n> project findings")),
                          (ONE_FILE + PRE_COMMIT, _DIRECTORY_FIELD))),
    *((path, ((CHECK, _shown("'Changed since <ref>: <n> files'")), (REPORTS + PRE_COMMIT, _not("an option of `check` "
                                                                                                 "alone"))))
      for path in ("base", "base.revision", "base.files")),
    ("total_files", ((of(REPORTS, DIRECTORY), _shown("the Files line")),
                     (of(REPORTS, FILE), _not("a one-file report covers that file (the design's (e))")),
                     (CHECK + PRE_COMMIT, _NONE))),
    ("total_functions", ((REPORT_MD, _shown("the Functions line")), (_rest(REPORT_MD), _NONE))),
    ("total_cycles", ((of(REPORTS, DIRECTORY), _shown("the Circular dependencies line")),
                      (of(REPORTS, FILE), _not("dropped from a one-file report (answer 9 B)")),
                      (CHECK + PRE_COMMIT, _NONE))),
    ("total_violations", ((REPORTS, _shown("the Total violations line")), (TEXT, _shown("'Found <n> violations:'")),
                          (MARKDOWN + PRE_COMMIT, _NONE))),
    ("suggestions", ((REPORT_MD, _shown("Refactoring Suggestions: the type and the words")),
                     (REPORT_HTML, _filtered("the list of cycles", "cycles")), (CHECK + PRE_COMMIT, _NONE))),
    ("project path", ((REPORTS, _shown("the Project path line")), (CHECK + PRE_COMMIT, _NONE))),
    ("project language", ((REPORTS, _shown("the Language line (Languages, with several)")),
                          (of(CHECK, DIRECTORY), _filtered("the Languages line", "several languages")),
                          (of(CHECK, FILE) + PRE_COMMIT, _NONE))),
    ("sub-project roots", ((of(CHECK, DIRECTORY), _shown("the Languages line: '<family> <root>'")),
                           (of(REPORTS, DIRECTORY), _shown("the Sub-projects table: the Root column")),
                           (ONE_FILE + PRE_COMMIT, _NONE))),
    ("sub-project manifests", ((of(REPORTS, DIRECTORY), _shown("the Sub-projects table: the Manifest column")),
                               (_rest(of(REPORTS, DIRECTORY)), _NONE))),
    ("closing line", ((PRE_COMMIT, _shown("the last line")), (CHECK + REPORTS, _NONE))),
)
SPEC: Tuple[Column, ...] = tuple(Column(path, assigned) for path, assigned in _SPEC)
CELLS: Dict[str, Dict[Tuple[str, str], Cell]] = {
    column.path: {row: cell for rows, cell in column.cells for row in rows} for column in SPEC}

# The mandatory set of (d), as fields: column -> the rows that must show it. The rules' source once per output (the
# designer's answer 2 A), and the source of each finding's rule with the rule (answer 2, scheduled; ruling S3: both,
# since a result without findings names its rules nowhere else); sources and override where present in the outputs of
# one file, by_family in those of several (pre-commit prints the Thresholds line of `check <dir>`)
MANDATORY: Dict[str, Tuple[Tuple[str, str], ...]] = {
    **{column: ROWS for column in ("file", "go_ahead", "risk_score", "violations[].message", "thresholds.source",
                                   "skipped_checks", "violations[].rule_id", "violations[].rule_source")},
    "thresholds.sources": ONE_FILE, "thresholds.override": ONE_FILE, "thresholds.by_family": SEVERAL,
    # with the verdict where the output gives a reason (the note on Q13): check's text of one file, pre-commit
    "block_reason": of(TEXT, FILE) + PRE_COMMIT,
}
# The cells where an output lacks a field of the mandatory set today, held for the maintainers (an output is not
# changed by a change of the table): (scope, entry, column) -> the fact. None today: the reports' File and Directory
# lines (the lead's rulings S1 and S2 on step 7) closed the four cells this table found
LACKING: Dict[Tuple[str, str, str], str] = {}
