"""The layout of each structured answer that carries a check result (stage S1 of the structure plan): its keys in
their order, each a slot of the serialiser (core_result_json). A slot is a key of the answer, written "key" or
"key@how" when the value is computed in one of several ways (VARIANTS); a key that is no field of the result
(core_result_fields.BY_PATH) is the entry point's own (core_result_fields.OWN_KEYS), its value given by the entry
point. A slot that has no value for an answer (a conditional field whose condition does not hold, an own key not
given) is left out, so the order of the keys that are present is today's.

A layout is named by its entry point, or by the entry point and a part of its answer (":files[]", ":summary"). A
slot "...<layout>" splices the slots of another layout (spliced): report --format json gives check's fields so.
"""
from typing import Dict, Tuple

# The records of cuts as an MCP answer gives them (the designer's answer 10 (c)): the first of them, their count, and
# the bound in words when it cuts the list; the command line's JSON, SARIF and the API give every one (skips)
MCP_SKIPS = ("skips@bounded", "skips_count@all", "skips_omitted@bounded")
# The same for an answer about content handed in, not read from disk: its bound names no command (k3road-15)
MCP_SKIPS_HANDED = ("skips@bounded", "skips_count@all", "skips_omitted@handed")
# An entry of the MCP tool check_project's files, after its records: the number of the records of its result that are
# not its file's own (result_notes.of_the_file), which the top of the answer gives once (the designer's answer 9 (c)
# of 2026-12-22: a record of the scan's map is one fact, said once; the count travels beside the list)
MCP_AT_TOP = ("skips_at_top_count@others", "skips_own_count@of_the_file")
# Its notes and records: those of its file's own only, bounded, the bound stated; their count beside, as on main, the
# number of every record of its file's result (the designer's condition on his answer 10 (c): "the count tag is added
# first and kept"), and after MCP_AT_TOP's count of those at the top the count of its own (skips_own_count): a record
# that is not its file's own, and its line, stand once at the top; the command line's JSON and SARIF give every one in
# every entry, "leave the CLI JSON complete"
MCP_OWN_SKIPS = ("skips@bounded_own", "skips_count@all", "skips_omitted@bounded_own")
# Then the number of the notes about the rules files of its result, which the top of the answer gives once (the
# designer's answer 20 (c) of 2026-12-22: "the MCP answers carry the advice once at the top", the count key added
# first; core_result_json.notes_at_top decides which notes): a key of its own beside skips_at_top_count (LR-W K6 2)
MCP_NOTES_AT_TOP = ("notes_at_top_count@rules",)


# The notes of a result as an MCP answer gives them (the designer's answer 21 (a) of 2026-12-22): the list, then the
# number of every line it could list (the count key added first and kept)
MCP_NOTES = ("skipped_checks@bounded", "skipped_checks_count@all", "skipped_checks_omitted@bounded")
# The same for an answer about content handed in, not read from disk: no command gives the notes of the content
MCP_NOTES_HANDED = ("skipped_checks@bounded", "skipped_checks_count@all", "skipped_checks_omitted@handed")


def _mcp_verdict(skips: Tuple[str, ...], notes: Tuple[str, ...] = MCP_NOTES) -> Tuple[str, ...]:
    """The verdict of one file as the MCP check tools give it (check_file on disk, check_new_code handed in)"""
    return ("file", "risk_score", "go_ahead", "risk_level@derived", "summary", "violations@counted",
            *notes) + skips + ("thresholds", "score_points", "block_reason", "baseline")
# The analysis mode of a file (core_analysis_mode), appended to every layout of a file's result (step 5b)
_MODE = ("analysis_mode",)
# The second opinion of a project whose rules name one (core_second_opinion), after it in every layout of one file's
# result, last among a directory's fields and last in an entry of a directory's files (the lead's answer of
# 2026-11-30: an entry carries its own verdict, so it says whether the opinion decides it): a slot without a value in
# every other project
OPINION_SLOT = "second_opinion"
_OPINION = (OPINION_SLOT,)
# The summary keys of check <dir> (cli_check_summary, cli_check_counts, cli_report.add_unread_sources), in the order
# cli_commands.cmd_check adds them
_DIRECTORY_SUMMARY = ("project_findings@computed", "languages@computed", "subprojects@computed", "language_marks@computed",
                      "layer_violations@computed", "unmeasured_functions@computed", "unread_sources@computed",
                      "files_checked@computed", "files_not_checked@computed", "links_not_entered@computed",
                      "directories_not_entered@computed", "analysis_modes@computed")
# The same, as the MCP tool check_project gives them: the directories a file switched off bounded and counted (the
# designer's answer 10 (c), as the records of cuts)
_MCP_DIRECTORY_SUMMARY = tuple(item for name in _DIRECTORY_SUMMARY for item in (
    ("directories_not_entered@bounded", "directories_not_entered_count@computed_all",
     "directories_not_entered_omitted@bounded")
    if name == "directories_not_entered@computed" else (name,)))
_CHECK_JSON = ("file", "risk_score", "go_ahead", "summary", "violations@shown", "skipped_checks", "skips",
               "thresholds", "risk_level@if_set", "baseline@if_attribute")
# check --format json's top-level slots with the counted findings and the records of cuts bounded, as the MCP tools
# list them (check_project)
_CHECK_JSON_COUNTED = tuple(item for name in _CHECK_JSON for item in (
    ("violations@counted",) if name == "violations@shown" else MCP_SKIPS if name == "skips" else MCP_NOTES
    if name == "skipped_checks" else (name,)))
# The result of one file as the check tools give it (check_new_code's answer): the enforcement results are built from
# its slots (expanded), so that a slot added to it reaches them without a second change (step 2 of the result design)
RESULT = "mcp.check_new_code"
# A slot that stands for the slots of RESULT whose keys the layout's other slots do not name, in RESULT's order, each
# read as an enforcement result holds it (ENFORCEMENT_READS: its list of findings is a list of mappings)
FROM_RESULT = "+result"
# The API's enforcement results (and a write's check) hold every record of cuts, as the API's check result does, with
# their count, and a bound only where an MCP answer cut the list (skips_omitted@carried: none in the API), and so
# every note (skipped_checks_omitted@carried); an MCP answer that takes the result's slots names its bounded ones itself
# (a slot read as None is left out)
ENFORCEMENT_READS = {"violations@counted": "violations@carried", "skips@bounded": "skips",
                     "skips_omitted@bounded": "skips_omitted@carried", "skips_omitted@handed": "skips_omitted@carried",
                     "skipped_checks@bounded": "skipped_checks",
                     "skipped_checks_omitted@handed": "skipped_checks_omitted@carried"}
# The attributes of the API's EnforcementResult taken from the check result, the same for the pre-write check and the
# recheck: those of before step 2, then the rest of the result (file and thresholds)
_API_ENFORCEMENT = ("risk_score", "violations@attributes", "skipped_checks", "go_ahead", "summary", "risk_level",
                    "score_points", "block_reason@or_none", "baseline@if_attribute", FROM_RESULT)

# What a write's answer gives after its own keys (step 3 of the result design): the enforcement result of the check
# the write made, when it made one, then the notes as the MCP tool safe_write gives them
_CHECK = ("check@enforcement", "skipped_checks@write", "skips@write")

# A slot "...<layout>" splices the slots of another layout into this one (spliced()); their values are computed from
# the answer's context "check": the arguments of that layout's own answer (core_result_json)
SPLICE = "..."
# (report's own slot summary@report names the key summary, so a splice of check's layout never gives check's sentence
# there: summary stays the deprecated object until the next release makes it the result's sentence, the designer's
# answer 1)
_REPORT_HEAD = ("summary@report", "files@report", "violations@report", "suggestions", "skipped_checks@notes",
                "unmeasured_functions@computed", "unreadable_dirs")

LAYOUTS: Dict[str, Tuple[str, ...]] = {
    "mcp.check_file": _mcp_verdict(MCP_SKIPS) + ("known_violations",) + _MODE + _OPINION,
    "mcp.check_new_code": _mcp_verdict(MCP_SKIPS_HANDED, MCP_NOTES_HANDED) + _MODE + _OPINION,
    "mcp.pre_flight_check": ("go_ahead", "risk_score", "risk_level@derived", "summary", "file",
                             "violations_count@counted", "violations@counted", "recommendations", *MCP_NOTES_HANDED,
                             *MCP_SKIPS_HANDED, "thresholds", "score_points", "block_reason", "baseline") + _MODE + _OPINION,
    "mcp.check_naming": ("violations_count@all", "violations@all", *MCP_NOTES_HANDED, *MCP_SKIPS_HANDED,
                         "summary@if_given",
                         "risk_level@if_given"),
    "mcp.check_dependency": ("source", "target", "source_layer", "target_layer", "is_forbidden", "recommendation",
                             "summary@if_given", "skipped_checks@bounded_if_given", "skipped_checks_count@if_given",
                             "skipped_checks_omitted@if_given",
                             "skips@bounded_if_given",
                             "skips_count@if_given", "skips_omitted@if_given", "risk_level@if_given"),
    # its keys of before step 2, then the rest of the result (file and thresholds); the counted findings
    "mcp.enforcement_check": ("passed", "message", "risk_score", "violations@counted_items", "action_taken",
                              "skipped_checks@bounded_carried", "skipped_checks_count@carried",
                              "skipped_checks_omitted@handed_carried", *MCP_SKIPS_HANDED,
                              "go_ahead", "summary", "risk_level",
                              "score_points@carried",
                              "block_reason@carried", "baseline", FROM_RESULT),
    # The answer of EnforcementLayer.safe_write, by what happened to the write
    "api.safe_write:blocked": ("success", "message", "risk_score", "violations@carried", "action",
                               "score_points@carried", "block_reason@carried", "baseline") + _CHECK,
    # written: the recheck's findings, and the pre-write check's findings of the kinds no check of the file on disk
    # alone makes, as a rule (core_findings.WRITE_TIME), which no recheck can then make again
    "api.safe_write:written": ("success", "message", "risk_score@written", "violations@written", "action",
                               "score_points@written", "block_reason@written", "post_check@written", "baseline@pre",
                               "pre_check") + _CHECK,
    "api.safe_write:failed": ("success", "error", "message", "risk_score@or_zero", "violations@none", "action")
    + _CHECK,
    # A write the path and write-safety policy refuses before any check (enforcement_policy), and the MCP tool's
    # answer to an argument that is not a string
    "api.safe_write:rejected": ("success", "error", "message", "risk_score@refused", "violations@none", "action",
                                "skipped_checks@write", "skips@write"),
    # A write's check: the enforcement result of the check the write made (the recheck of a written file, the
    # pre-write check of a blocked one or of one that failed after it): its three verdict keys, then the result
    "api.safe_write:check": ("passed", "message", "action_taken", FROM_RESULT),
    "mcp.safe_write:invalid": ("success", "error", "action"),
    # What the MCP tool safe_write adds to the answer of EnforcementLayer.safe_write: each list's count and bound right
    # after the list (core_result_json.merged)
    "mcp.safe_write": ("skipped_checks@bounded", "skipped_checks_count@all", "skipped_checks_omitted@write",
                       "skips@bounded", "skips_count@all",
                       "skips_omitted@write"),
    "api.check_before_write": _API_ENFORCEMENT,
    "api.check_after_write": _API_ENFORCEMENT,
    # The values of a directory's fields computed apart (cli_check_summary, cli_check_counts, cli_report), as the
    # summary of check <dir> holds them until check --format json places them
    "cli.check.json:counts": tuple(name for name in _DIRECTORY_SUMMARY) + ("base@computed",),
    # report's record of each file's result (cli_commands.cmd_report), which its outputs read
    "cli.report:entry": ("file", "violations@objects", "risk_score", "go_ahead", "risk_level", "project", "summary",
                         "skipped_checks", "skips", "baseline@or_none"),
    # check --format json: one file, and a directory with its files and its summary's keys
    "cli.check.json:file": _CHECK_JSON + ("score_points", "block_reason") + _DIRECTORY_SUMMARY + (
        "unreadable_dirs", "base@computed") + _MODE + _OPINION,
    "cli.check.json:directory": _CHECK_JSON + ("files@check",) + _DIRECTORY_SUMMARY + ("unreadable_dirs",
                                                                                      "base@computed") + _OPINION,
    "cli.check.json:files[]": ("file", "risk_score", "go_ahead", "risk_level", "violations_count@all",
                               "skipped_checks", "skips", "score_points@if_any", "block_reason") + _MODE + _OPINION,
    # The MCP tool check_project (the designer's answer 14): check <dir> --format json's answer less base, its
    # findings the counted ones (the MCP tools' stated filter), and each entry counting those; the summary (the
    # default) the same less violations, its files the failing ones of highest risk, then its own two keys; each form
    # says which it is (detail: the designer's entry 9 (A) of 2026-12-03), the full form as its last key
    "mcp.check_project": _CHECK_JSON_COUNTED + ("files@counted",) + _MCP_DIRECTORY_SUMMARY + ("unreadable_dirs",)
    + _OPINION + ("detail",),
    "mcp.check_project.summary": tuple("baseline@without_moves" if name == "baseline@if_attribute" else name
                                       for name in _CHECK_JSON_COUNTED if not name.startswith("violations"))
    + ("files@counted",) + _MCP_DIRECTORY_SUMMARY + ("unreadable_dirs",) + _OPINION + ("detail", "omitted"),
    "mcp.check_project:files[]": ("file", "risk_score", "go_ahead", "risk_level", "violations_count@counted",
                                  "skipped_checks@bounded_own", "skipped_checks_count@of_the_file",
                                  "skipped_checks_omitted@bounded_own", *MCP_OWN_SKIPS,
                                  *MCP_AT_TOP, *MCP_NOTES_AT_TOP,
                                  "score_points@if_any",
                                  "block_reason") + _MODE + _OPINION,
    # report --format json (step 4 of the result design): its keys of before, the summary object (deprecated, the
    # fields it holds: PLACED) first; then the result's fields as check --format json gives them for the same target,
    # spliced from check's layout; then the report's own numbers (a one-file report: the file's functions)
    # and last the whole of a cut of the dependency edges its cycles and suggestions were read from
    "cli.report.json:file": _REPORT_HEAD + (SPLICE + "cli.check.json:file", "total_functions", "edges_cut"),
    "cli.report.json:directory": _REPORT_HEAD + (SPLICE + "cli.check.json:directory", "total_files",
                                                 "total_functions", "total_cycles", "edges_cut"),
    "cli.report.json:summary": ("total_files", "total_functions", "total_violations", "total_cycles", "go_ahead@own",
                                "failed_files", "max_risk_score", "project_findings@computed", "languages@computed",
                                "subprojects@computed", "verdict", "files_checked@computed",
                                "files_not_checked@computed", "baseline@computed", "unread_sources@computed"),
    # an entry of report's files: its keys of before, then those of check's entry of the same file (a directory
    # report; a one-file report's entry is frozen, deprecated, so it is given no check entry to splice)
    "cli.report.json:files[]": ("file@item", "risk_score@get", "go_ahead@get", "risk_level@get",
                                "violations_count@get", "skipped_checks@entry", SPLICE + "cli.check.json:files[]"),
}

# The layouts of the parts of an answer: a slot that builds a nested answer (core_result_json), and the layout it
# builds it by
PARTS = {"summary@report": "cli.report.json:summary", "files@report": "cli.report.json:files[]",
         "files@check": "cli.check.json:files[]", "files@counted": "mcp.check_project:files[]",
         "check@enforcement": "api.safe_write:check"}
# The layouts whose slots an answer adds after those of the entry point's other layouts, with what they add to
ADDED = {"mcp.safe_write": "the answer of EnforcementLayer.safe_write (api.safe_write:<action>)"}
# The slots that may be without a value in an answer whose layout holds them, though their row is present always (a
# field row whose condition is ALWAYS and that is not on_some) or which are own keys, each with why (the design of the
# tools' result schemas, lack 4): a schema requires every other slot that follows its row, and every own key
MAY_BE_ABSENT: Dict[str, str] = {
    "edges_cut": "given only when a cut leaves the dependency edges of the project short (report --format json)",
    "known_violations": "given only when the call asks for the known findings (check_file's argument known)",
    "pre_check": "given only when the pre-write check warned (a write that took place)",
    "summary@if_given": "given only for a file no check runs for, so that it reads as not checked",
    "risk_level@if_given": "given only for a file no check runs for, so that it reads as not checked",
    "skipped_checks@bounded_if_given": ("given for a file no check runs for, so that it reads as not checked, and "
                                        "whenever the rules have settings not read (config_not_read)"),
    "skipped_checks_omitted@bounded": "given only when the result names more notes than an MCP answer shows",
    "skipped_checks_omitted@handed": "given only when the result names more notes than an MCP answer shows",
    "skipped_checks_omitted@handed_carried": "given only when the result names more notes than an MCP answer shows",
    "skipped_checks_omitted@if_given": ("given beside skipped_checks only, when they are more than an MCP answer "
                                        "shows"),
    "skipped_checks_omitted@bounded_own": ("given only when an entry's file owns more notes than an MCP answer "
                                           "shows"),
    "skipped_checks_omitted@carried": "given only where an MCP answer cut the list of the notes",
    "skipped_checks_omitted@write": "given only when the result names more notes than an MCP answer shows",
    "skipped_checks_count@if_given": "given beside skipped_checks only (as skipped_checks@if_given)",
    "violations@written": "given only when the pre-write check found findings of the kinds only it makes",
    "skips_omitted@bounded": "given only when the result names more records of cuts than an MCP answer shows",
    "skips_omitted@handed": "given only when the result names more records of cuts than an MCP answer shows",
    "skips_omitted@bounded_own": ("given only when an entry's file owns more records of cuts than an MCP answer "
                                  "shows"),
    "skips_omitted@write": "given only when the result names more records of cuts than an MCP answer shows",
    "skips_omitted@carried": "given only where an MCP answer cut the list of the records of cuts",
    "directories_not_entered_count@computed_all": "given only when a file switched off a directory under the target",
    "directories_not_entered_omitted@bounded": ("given only when a file switched off more directories under the target "
                                                "than an MCP answer shows"),
    "skips@bounded_if_given": "given beside skipped_checks only (a source no check runs for)",
    "skips_count@if_given": "given beside skipped_checks only (a source no check runs for)",
    "skips_omitted@if_given": "given beside skipped_checks only, when they are more than an MCP answer shows",
}


def splice_slots(layout: str, splice: str) -> Tuple[str, ...]:
    """The slots a splice ("...<layout>") of layout gives: those of the layout it names whose key the splicing
    layout's own slots do not name, in that layout's order"""
    own = {name.partition("@")[0] for name in LAYOUTS[layout] if not name.startswith(SPLICE)}
    return tuple(inner for inner in LAYOUTS[splice[len(SPLICE):]] if inner.partition("@")[0] not in own)


def spliced(layout: str) -> Tuple[str, ...]:
    """The slots of a layout (FROM_RESULT expanded first, expanded) with each splice replaced by the slots it gives
    (splice_slots): a slot added to the spliced layout appears in the splicing one without a second change"""
    return tuple(inner for name in expanded(layout)
                 for inner in (splice_slots(layout, name) if name.startswith(SPLICE) else (name,)))

# The keys of a violation in each form an answer gives it
VIOLATION_FORMS = {
    "standard": ("type", "severity", "message", "line", "file", "suggestion"),  # then the marks
    "check": ("type", "severity", "message", "line", "file", "suggestion"),  # as standard; file read as it is
    "report": ("type", "severity", "message", "file", "line"),  # then the marks, then its tail
}
# The keys a form gives after the marks: report's suggestion, added by step 4 of the result design after its keys of
# before
VIOLATION_TAILS = {"report": ("suggestion",)}
# The keys every form gives last, after the keys it gave before (the designer's rule 4): the rule a finding breaks and
# where that rule is set, present on a finding a rule makes (the designer's answer 2; config_sources)
VIOLATION_RULES = ("rule_id", "rule_source")
# The key every form gives after those, on a finding of a second opinion: its origin, the name of the opinion
# (the designer's answer 40; core_second_opinion). No finding of the built-in engine carries it
VIOLATION_ORIGIN = ("source",)
# The key every form gives after those, on a size finding over its limit and within the range above it (ruling 4 of
# design A; checkers.size.WITHIN_RANGE): true. No other finding carries it
VIOLATION_RANGE = ("within_range",)

# Where two builders computed one value in two ways before S1, and the ways do not give the same value for every
# input a builder can be given: both are kept, each a variant of the slot. key -> {how: what it computes}; "" is
# the plain slot
VARIANTS: Dict[str, Dict[str, str]] = {
    "risk_score": {
        "or_zero": "the pre-write check's score, 0 without one (a write that failed)",
        "refused": "100, the answer of a write the policy refuses, whatever the content (enforcement_policy)",
        "written": ("the recheck's score, or with findings of the pre-write check of kinds only it makes, the score of "
                    "the recheck's and those findings together (core_result_written.verdict; a write that took place)"),
    },
    "risk_level": {
        "": "the result's attribute as it is (the enforcement layer's answers, check --format json's files)",
        "derived": ("the attribute when it is a non-empty str, otherwise derived from go_ahead and the score at 60 "
                    "(the MCP check tools)"),
        "if_set": "present only when the attribute is a non-empty str (check --format json)",
        "get": "the entry's value (report --format json's files); a result without it raises, never reads as low",
    },
    "baseline": {
        "": "present when the result carries baseline counts that are not None (baseline.baseline_keys)",
        "if_attribute": ("present when the result has the attribute, even when it is None (check --format json, "
                         "check_before_write's EnforcementResult)"),
        "or_none": "the attribute, None when the result has none (report's record of a file)",
        "without_moves": ("as if_attribute, without moved_from (check_project's summary: its entries grow with the "
                          "project, the lead's ruling P2 (3); omitted names it)"),
    },
    "skipped_checks": {
        "": "a list of the result's notes, empty when it has none or None",
        "bounded": ("the first SKIPS_SHOWN notes of the result (an MCP answer: the designer's answer 21 (a) of "
                    "2026-12-22, one bound for the notes and the records)"),
        "bounded_carried": "as bounded, of the enforcement result's notes (enforcement_check)",
        "bounded_if_given": "as bounded, given for a source no check runs for or with notes (check_dependency)",
        "bounded_own": ("the first SKIPS_SHOWN notes of an entry's result that are its file's own "
                        "(result_notes.of_the_file: less the lines of its records that are not its own and less the "
                        "notes about the rules files, which the top of the answer gives once; an entry of "
                        "check_project's files, the designer's answers 9 (c) and 20 (c) of 2026-12-22)"),
        "write": ("the notes of the check a write made, for a file it blocked or wrote, a written file's after the lines "
                  "of the cuts only the check before the write named, with the notes of the other name of a write "
                  "through a link beside them, the name written first (core_result_json.lines_of_a_write); an empty list "
                  "for a write that was not checked"),
    },
    "skips": {
        "": "every record of a cut the result names, each an object (core_result_json.skip), [] when none",
        "bounded": ("the first SKIPS_SHOWN records, each without files (an MCP answer: the designer's answer 10 (c) and "
                    "his letter 22 (c); core_result_json.skips_shown)"),
        "bounded_if_given": "as bounded, given beside skipped_checks only (check_dependency)",
        "write": ("the records of the check a write made, for a file it blocked or wrote, a written file's after those "
                  "only the check before the write named, with those of the other name of a write through a link beside "
                  "them (as skipped_checks@write); an empty list for a write that was not checked"),
        "bounded_own": ("the first SKIPS_SHOWN of the records of an entry's result that are its file's own "
                        "(result_notes.of_the_file; an entry of check_project's files)"),
    },
    "directories_not_entered": {
        "bounded": "the first SKIPS_SHOWN of the directories a file switched off (check_project; answer 10 (c))",
    },
    "directories_not_entered_count": {
        "computed_all": "the number of every directory a file switched off under the target (check_project)",
    },
    "directories_not_entered_omitted": {
        "bounded": ("the bound of directories_not_entered stated in words when it shows fewer than there are, with "
                    "the commands that give every one (core_result_json.bound_words; check_project)"),
    },
    "skipped_checks_count": {
        "all": ("the number of every note of the result, of which an MCP answer's skipped_checks lists the first (the "
                "designer's answer 21 (a) of 2026-12-22)"),
        "carried": "as all, of the enforcement result's notes (enforcement_check)",
        "if_given": "as all, given beside skipped_checks only (check_dependency)",
        "of_the_file": ("the number of the notes of an entry's result that are its file's own, which its skipped_checks "
                        "lists the first of (check_project; result_notes.of_the_file)"),
    },
    "skipped_checks_omitted": {
        "bounded": ("the bound of skipped_checks stated in words when the result names more notes than an MCP answer "
                    "shows: for each kind of note left out where every one can be had, headrace rules check for the "
                    "notes about the rules files, check --format json and --format sarif for the others "
                    "(core_result_json.notes_omitted)"),
        "handed": ("as bounded, for content handed in: the notes about the rules by headrace rules check, the others "
                   "said to be of content handed in that no command gives (check_new_code, pre_flight_check, "
                   "check_naming)"),
        "handed_carried": "as handed, of the enforcement result's notes (enforcement_check)",
        "carried": ("the bound the source carries, where an MCP answer cut the list (a write's check in the MCP tool "
                    "safe_write); none in the API's answers, which list every note"),
        "if_given": "as bounded, given beside skipped_checks only (check_dependency)",
        "bounded_own": "as bounded, for the notes of an entry's result that are its file's own (check_project)",
        "write": "as bounded for a written file, as handed for a write that did not take place (the MCP safe_write)",
    },
    "skips_count": {
        "all": "the number of every record of a cut the result names (an MCP answer)",
        "if_given": "as all, given beside skipped_checks only (check_dependency)",
    },
    "skips_own_count": {
        "of_the_file": ("the number of the records of an entry's result that are its file's own, which its skips "
                        "lists the first of (check_project; the designer's answer 9 (c) of 2026-12-22)"),
    },
    "skips_at_top_count": {
        "others": ("the number of the records of a cut an entry's result names that are not its file's own (a record of "
                   "the scan's map, of another file or of no file: result_notes.of_the_file), which the top of the "
                   "answer counts once, with their lines, and lists among its first records (an entry of check_project's files; the designer's answer 9 (c) of 2026-12-22)"),
    },
    "notes_at_top_count": {
        "rules": ("the number of the notes about the rules files an entry's result names (core_result_json.notes_at_top: "
                  "the loader's notes of the settings not read), which the top of the answer gives once (an entry of "
                  "check_project's files; the designer's answer 20 (c) of 2026-12-22)"),
    },
    "skips_omitted": {
        "bounded": ("the bound stated in words when the result names more records than an MCP answer shows, with the "
                    "commands that give every one (core_result_json.bound_words)"),
        "handed": ("as bounded, for content handed in rather than read from disk: no command is named, since none "
                   "reads that content (check_new_code, pre_flight_check, enforcement_check, check_naming)"),
        "write": "as bounded for a written file, as handed for a write that did not take place (the MCP safe_write)",
        "carried": ("the bound the source carries, where an MCP answer cut the list (a write's check in the MCP tool "
                    "safe_write); none in the API's answers, which give every record"),
        "if_given": "as bounded, given beside skipped_checks only (check_dependency)",
        "bounded_own": "as bounded, for the records of an entry's result that are its file's own (check_project)",
    },
    "post_check": {
        "written": ("the post-write recheck's sentence on the file on disk, and when the pre-write check found findings "
                    "of the kinds only it makes, a clause that names them with the answer's risk score (a write that "
                    "took place)"),
    },
    "score_points": {
        "": "a mapping of the result's points, empty when it has none or None",
        "carried": "a mapping of the enforcement result's points as they are (enforcement_check, safe_write)",
        "if_any": "present only when the result has points (check --format json's files)",
        "written": ("the recheck's points, or with findings of the pre-write check of kinds only it makes, the points "
                    "of the recheck's and those findings together (core_result_written.verdict)"),
    },
    "block_reason": {
        "": "present when the result has a reason and does not pass (the check results)",
        "carried": "present when the enforcement result has a reason, whatever its go_ahead (the enforcement layer)",
        "or_none": "None when the check result passes, otherwise its reason (the API's EnforcementResult)",
        "written": ("with write-time findings, the reason of the recheck's and those findings together when they do not "
                    "pass (core_result_written.verdict); otherwise as carried (a write that took place)"),
    },
    "violations": {
        "counted": "the counted findings, each in the standard form (the MCP check tools)",
        "all": "every finding, in the standard form (check_naming, and the count of check --format json's files)",
        "shown": "the findings --severity shows, in the standard form (check --format json)",
        "carried": "the enforcement result's list as it is (enforcement_check, safe_write)",
        "attributes": ("the attribute mapping of every finding itself, a known one included, with its mark (the API's "
                       "EnforcementResult, the designer's answer 4 A): the standard form's keys and order for a "
                       "Violation with no attribute of its own added"),
        "counted_items": ("the enforcement result's list less its known findings (the MCP tool enforcement_check, "
                          "which lists the counted findings)"),
        "report": "every finding, in report's form, its suggestion last (report --format json)",
        "objects": "the result's findings themselves (report's record of a file, which its outputs read)",
        "written": ("present only when the pre-write check found findings of the kinds only it makes: the recheck's "
                    "list, then those findings as the pre-write check gave them (a write that took place)"),
    },
    "files": {
        "counted": ("the entries of the files the MCP tool check_project hands over, each counting its counted findings "
                    "(every file with detail full; the failing files of highest risk in its summary)"),
    },
    "violations_count": {
        "counted": "the count of the counted findings (pre_flight_check)",
        "all": "the count of every finding (check_naming, check --format json's files)",
        "get": "the count of the entry's findings, 0 when it has none (report --format json's files)",
    },
}

# The layouts each structured entry point's answer is built by: (scope, entry point) -> layouts (an answer of
# safe_write is one of three; report's answer holds its files[] entries). The API entry
# points that return the CheckResult itself have none: their answer is the object
_SAFE_WRITE = ("api.safe_write:blocked", "api.safe_write:written", "api.safe_write:failed", "api.safe_write:rejected")
ANSWERS: Dict[Tuple[str, str], Tuple[str, ...]] = {
    ("file", "mcp.check_file"): ("mcp.check_file",),
    ("file", "mcp.check_new_code"): ("mcp.check_new_code",),
    ("file", "mcp.pre_flight_check"): ("mcp.pre_flight_check",),
    ("file", "mcp.check_naming"): ("mcp.check_naming",),
    ("file", "mcp.check_dependency"): ("mcp.check_dependency",),
    ("file", "mcp.enforcement_check"): ("mcp.enforcement_check",),
    ("file", "mcp.safe_write"): _SAFE_WRITE + ("mcp.safe_write", "mcp.safe_write:invalid"),
    **{("file", entry): _SAFE_WRITE for entry in ("api.safe_write", "api.safe_write_file", "api.safe_write.force")},
    ("file", "api.check_before_write"): ("api.check_before_write",),
    ("file", "api.check_after_write"): ("api.check_after_write",),
    ("file", "cli.check.json"): ("cli.check.json:file",),
    ("directory", "cli.check.json"): ("cli.check.json:directory",),
    # check --format sarif renders the answer of check --format json (cli_sarif)
    ("file", "cli.check.sarif"): ("cli.check.json:file",),
    ("directory", "cli.check.sarif"): ("cli.check.json:directory",),
    ("directory", "mcp.check_project"): ("mcp.check_project", "mcp.check_project:files[]"),
    ("directory", "mcp.check_project.summary"): ("mcp.check_project.summary", "mcp.check_project:files[]"),
    ("file", "cli.report.json"): ("cli.report.json:file", "cli.report.json:files[]"),
    ("directory", "cli.report.json"): ("cli.report.json:directory", "cli.report.json:files[]"),
}


def expanded(layout: str) -> Tuple[str, ...]:
    """The slots of a layout with FROM_RESULT replaced by the slots of RESULT whose keys its other slots do not name,
    read as ENFORCEMENT_READS says (a slot it reads as None left out); computed when an answer is built, so a slot
    added to RESULT appears at once"""
    slots = LAYOUTS[layout]
    if FROM_RESULT not in slots:
        return slots
    named = {name.partition("@")[0] for name in slots if name != FROM_RESULT}
    rest = tuple(ENFORCEMENT_READS.get(name, name) for name in LAYOUTS[RESULT] if name.partition("@")[0] not in named
                 and ENFORCEMENT_READS.get(name, name) is not None)
    at = slots.index(FROM_RESULT)
    return slots[:at] + rest + slots[at + 1:]
