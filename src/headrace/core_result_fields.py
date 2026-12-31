"""The result of a check, once (stage S1 of the structure plan): a row per field of the result and a row per entry
point that returns one, with what each entry point leaves out, places elsewhere or gives with another value today,
each with its fact. The serialiser (core_result_json) builds every structured answer from this table and the layouts
of core_result_layouts; the conformance suite (tests/conformance/results.py) reads it and derives its named
exceptions from the facts.

A field row: its path (violations[].x: a key of each violation; files[].x: of each entry of a directory's files), its
type, when it is present (ALWAYS or the condition), its scope (FILE: the result of one file; DIRECTORY: of `check
<dir>` and `report <dir>`; BOTH), whether it is a mapping whose keys are data, how two entry points' values are
compared ("value", or "presence" for a timestamp), and whether it is a key of only some of the violations or files.
What an output for a person shows of a field is the sixth table's (core_person_outputs).

An entry point row: its name, scope, whether its answer is structured (False: a text for a person), how it is called,
its kind (VERDICT: a check result; PARTIAL: one question's answer, a part of a result by its purpose) and which
findings it shows. Where an entry point gives a field at another place than the top level of
its answer, PLACED says where. The facts of today's gaps are in core_result_facts.
"""
from typing import Dict, NamedTuple, Optional, Tuple

from headrace.core_result_layouts import LAYOUTS

FILE, DIRECTORY, BOTH = "file", "directory", "both"
ALWAYS = "always"


class Field(NamedTuple):
    path: str
    type: str
    when: str
    scope: str
    keyed_by_data: bool = False
    compare: str = "value"
    on_some: bool = False


_WITH_BASELINE = "the project has a usable baseline"
# The analysis mode (core_analysis_mode): of a file a check ran for, not of a file or path error
_CHECK_RAN = "a check ran for the file"
_RULED = "a rule of the rules makes the finding"
_WITH_OPINION = "the rules name a second opinion"
_UNMEASURED = "tree-sitter could not measure a function of the files"
# how Headrace ended an opinion's program at a limit: tree (with the processes it started) or child (core_second_opinion)
_ENDED = "Headrace ended the program of the opinion at a limit"
# the command, the program and what consented, where an outcome is the program's (design K9, line A): of a file when it
# was started or its answer is remembered; of a directory once, when it ran for one of its files
_RAN = "the program of the opinion ran (or its answer is remembered)"
_LINKS = "the scan did not enter a symbolic link under the target"
_CUT = "the result names a cut (a check ran on less than the file holds)"
# The keys of the record of a cut in every answer (result_notes.Cut.as_object), each with its kind
_RECORD_KINDS = (("cause", "str"), ("rule", "str"), ("words", "str"), ("consequence", "str"), ("checks", "list of str"),
                 ("file", "str"), ("source", "str"), ("covers", "str"), ("at", "int or None"), ("limit", "int or None"),
                 ("measure", "int or None"), ("note", "str"))
_SWITCHED_OFF = "a file switched off a directory under the target (a directory the scan does not enter)"
THRESHOLD_VALUES = ("max_file_lines", "max_function_lines", "max_class_methods", "warn_file_lines",
                    "warn_function_lines")
BASELINE_COUNTS = ("file", "known", "new", "worsened", "fixed")
# The keys of the baseline counts: the counts, and the path a file without entries was judged as (the design of the
# identities, ruling 2): a file's result names it, a directory's maps each such file to it
BASELINE_KEYS = BASELINE_COUNTS + ("moved_from",)
FIELDS: Tuple[Field, ...] = (
    Field("file", "str", ALWAYS, BOTH),
    Field("risk_score", "int", ALWAYS, BOTH),
    Field("go_ahead", "bool", ALWAYS, BOTH),
    Field("risk_level", "str", ALWAYS, BOTH),
    Field("summary", "str", ALWAYS, BOTH),
    Field("violations", "list", ALWAYS, BOTH),
    Field("violations[].type", "str", ALWAYS, BOTH),
    Field("violations[].severity", "str", ALWAYS, BOTH),
    Field("violations[].message", "str", ALWAYS, BOTH),
    Field("violations[].line", "int", ALWAYS, BOTH),
    Field("violations[].file", "str", ALWAYS, BOTH),
    Field("violations[].suggestion", "str", ALWAYS, BOTH),
    Field("violations[].baseline", "str", _WITH_BASELINE, BOTH),
    Field("violations[].was", "int or str", "the finding is worsened", BOTH, on_some=True),
    # the rule a finding breaks and where it is set, on a finding a rule of the rules makes (the designer's answer 2;
    # config_sources): a parse error, an unusable file or path and R's manifest findings carry neither (ruling S2)
    *(Field(f"violations[].{name}", "str", _RULED, BOTH, on_some=True) for name in ("rule_id", "rule_source")),
    # the origin of a finding of a second opinion, the opinion's name (the designer's answer 40; no finding of the
    # built-in engine carries it)
    Field("violations[].source", "str", "the finding is a second opinion's", BOTH, on_some=True),
    # a size finding over its limit and within the range above it (size.range_percent; design A, ruling 4): true
    Field("violations[].within_range", "bool", "a size finding lies within the range above its limit", BOTH,
          on_some=True),
    Field("skipped_checks", "list of str", ALWAYS, BOTH),
    # the records of the cuts the result names (design K3; CheckResult.skips, each a result_notes.Cut): one object per
    # record, its fields and note, its line among skipped_checks (SKIP_KEYS); every one in the command line's JSON and
    # SARIF, the first of them in the MCP answers, which count them (skips_count; the designer's answer 10 (c))
    Field("skips", "list", ALWAYS, BOTH),
    *(Field(f"skips[].{name}", kind, _CUT, BOTH) for name, kind in _RECORD_KINDS),
    Field("thresholds", "dict", ALWAYS, BOTH),
    *(Field(f"thresholds.{name}", "int or None", ALWAYS, BOTH) for name in THRESHOLD_VALUES),
    Field("thresholds.max_nesting", "int", "a nesting limit is in effect (size.max_nesting)", BOTH),  # answer 24
    Field("thresholds.range_percent", "int", ALWAYS, BOTH),  # the range above the limits (design A, ruling 4)
    Field("thresholds.source", "str", ALWAYS, BOTH),
    Field("thresholds.sources", "map of str", "the rules of the file's family set one of the five values", FILE,
          keyed_by_data=True),
    Field("thresholds.overrides", "list of str", "the rules have size.overrides", BOTH),
    Field("thresholds.override", "str", "an entry of size.overrides matches the file", FILE),
    Field("thresholds.by_family", "map of limits", "the rules of a family set a limit", DIRECTORY, keyed_by_data=True),
    Field("score_points", "map of int", ALWAYS, FILE, keyed_by_data=True),
    Field("block_reason", "str", "the result does not pass", FILE),
    Field("analysis_mode", "str", _CHECK_RAN, FILE),
    Field("baseline", "dict", _WITH_BASELINE, BOTH),
    *(Field(f"baseline.{name}", "str" if name == "file" else "int", _WITH_BASELINE, BOTH) for name in BASELINE_COUNTS),
    # a file: the path whose entries it is judged against; a directory: each such file to that path
    Field("baseline.moved_from", "str for a file, map of str for a directory", "a checked file without entries has the "
          "text recorded for a path with entries that no longer exists", BOTH, keyed_by_data=True),
    # the second opinion of a project whose rules name one (core_second_opinion): of a file the state of its opinion
    # and decides, whether the verdict is not the one the other findings give alone; of a directory numbers of files
    Field("second_opinion", "dict", _WITH_OPINION, BOTH),
    Field("second_opinion.source", "str", _WITH_OPINION, BOTH),
    Field("second_opinion.state", "str", _WITH_OPINION, FILE),
    Field("second_opinion.reason", "str", "the opinion was not given (state not_checked)", FILE),
    Field("second_opinion.ended", "str", _ENDED, FILE),
    Field("second_opinion.findings", "int", _WITH_OPINION, FILE),
    # a file: whether it decides the verdict; a directory: the number of its files it decides
    Field("second_opinion.decides", "bool for a file, int for a directory", _WITH_OPINION, BOTH),
    *(Field(f"second_opinion.{name}", "int", _WITH_OPINION, DIRECTORY)
      for name in ("answered", "not_checked", "not_asked")),
    *(Field(f"second_opinion.{name}", kind, _RAN, BOTH)
      for name, kind in (("command", "list of str"), ("program", "str"), ("enabled_by", "str"))),
    Field("timestamp", "float", ALWAYS, FILE, compare="presence"),
    Field("files", "list", ALWAYS, DIRECTORY),
    *(Field(f"files[].{name}", kind, ALWAYS, DIRECTORY) for name, kind in (
        ("file", "str"), ("risk_score", "int"), ("go_ahead", "bool"), ("risk_level", "str"),
        ("violations_count", "int"), ("skipped_checks", "list of str"), ("skips", "list"))),
    Field("files[].score_points", "map of int", "the file has points", DIRECTORY, keyed_by_data=True, on_some=True),
    Field("files[].block_reason", "str", "the file does not pass", DIRECTORY, on_some=True),
    Field("files[].analysis_mode", "str", _CHECK_RAN, DIRECTORY, on_some=True),
    # the file's own second opinion, as its result gives it (the lead's answer of 2026-11-30: an entry carries its own
    # verdict, so it says whether the opinion decides it)
    *(Field(f"files[].second_opinion{name}", kind, _WITH_OPINION, DIRECTORY, on_some=True) for name, kind in (
        ("", "dict"), (".source", "str"), (".state", "str"), (".findings", "int"), (".decides", "bool"))),
    Field("files[].second_opinion.reason", "str", "the opinion was not given (state not_checked)", DIRECTORY,
          on_some=True),
    Field("files[].second_opinion.ended", "str", _ENDED, DIRECTORY, on_some=True),
    *(Field(f"files[].second_opinion.{name}", kind, _RAN, DIRECTORY, on_some=True)
      for name, kind in (("command", "list of str"), ("program", "str"), ("enabled_by", "str"))),
    Field("layer_violations", "dict", "a layer rule is broken", DIRECTORY),
    Field("layer_violations.total", "int", "a layer rule is broken", DIRECTORY),
    Field("layer_violations.by_pair", "list", "a layer rule is broken", DIRECTORY),
    *(Field(f"layer_violations.by_pair[].{name}", kind, "a layer rule is broken", DIRECTORY)
      for name, kind in (("source", "str"), ("target", "str"), ("count", "int"))),
    Field("unmeasured_functions", "dict", _UNMEASURED, DIRECTORY),
    *(Field(f"unmeasured_functions.{name}", kind, _UNMEASURED, DIRECTORY, keyed_by_data=kind == "map of int")
      for name, kind in (("total", "int"), ("files", "int"), ("by_language", "map of int"))),
    Field("unread_sources", "dict", ALWAYS, DIRECTORY),
    Field("unread_sources.total", "int", ALWAYS, DIRECTORY),
    Field("unread_sources.by_extension", "map of int", ALWAYS, DIRECTORY, keyed_by_data=True),
    Field("unreadable_dirs", "list of str", "a directory under the target cannot be read", DIRECTORY),
    # the symbolic links under the target the scan did not enter (queue row AZ14-2, source_links), counted under the
    # kind symlink of files_not_checked
    Field("links_not_entered", "list", _LINKS, DIRECTORY),
    *(Field(f"links_not_entered[].{name}", "str", _LINKS, DIRECTORY) for name in ("path", "target", "state")),
    Field("links_not_entered[].reason", "str", "a link under the target leads nowhere", DIRECTORY, on_some=True),
    # the directories under the target a file switched off (design K5, line L1; Headrace.directories_not_entered),
    # counted on their own, never under files_not_checked
    Field("directories_not_entered", "list", _SWITCHED_OFF, DIRECTORY),
    *(Field(f"directories_not_entered[].{name}", "str", _SWITCHED_OFF, DIRECTORY)
      for name in ("path", "by", "rule", "note")),
    Field("files_checked", "int", ALWAYS, DIRECTORY),
    Field("files_not_checked", "dict", ALWAYS, DIRECTORY),
    Field("files_not_checked.total", "int", ALWAYS, DIRECTORY),
    Field("files_not_checked.by_kind", "map of int", ALWAYS, DIRECTORY, keyed_by_data=True),
    Field("analysis_modes", "map of int", ALWAYS, DIRECTORY, keyed_by_data=True),
    Field("languages", "map of int", "the project has several languages", DIRECTORY, keyed_by_data=True),
    Field("subprojects", "map of int", "the project has several languages", DIRECTORY, keyed_by_data=True),
    Field("language_marks", "map of str", "the project has several languages and scan.detect_by_files is true", DIRECTORY,
          keyed_by_data=True),
    Field("project_findings", "int", "a project finding is made", DIRECTORY),
    # check --base: the revision and the number of changed files handed to the check (cli_base)
    Field("base", "dict", "check --base names a revision", BOTH),
    Field("base.revision", "str", "check --base names a revision", BOTH),
    Field("base.files", "int", "check --base names a revision", BOTH),
)
BY_PATH = {field.path: field for field in FIELDS}
# The rows of the records of cuts (skips and the keys of each)
SKIP_PATHS = tuple(path for path in BY_PATH if path == "skips" or path.startswith("skips[]."))
# The keys of a violation, in the order of the dataclass (checkers.base.Violation) followed by the keys of its rule, and
# the marks the baseline adds
VIOLATION_KEYS = tuple(path.split(".", 1)[1] for path in BY_PATH if path.startswith("violations[].")
                       and path not in ("violations[].baseline", "violations[].was"))
VIOLATION_MARKS = ("baseline", "was")


class EntryPoint(NamedTuple):
    name: str
    scope: str
    structured: bool
    how: str
    kind: str = "verdict"
    shows: str = "all findings"


VERDICT, PARTIAL = "verdict", "partial"
ALL, COUNTED, ERRORS_AND_WARNINGS, NAMING, NONE = (
    "all findings", "counted findings only", "errors and warnings", "naming findings only", "no findings")
_MCP_SHOWS = {"check_naming": NAMING, "check_dependency": NONE}
# The formats of check; sarif renders the answer of json as a SARIF 2.1.0 log (cli_sarif)
CHECK_FORMATS, STRUCTURED_FORMATS = ("json", "text", "markdown", "sarif"), ("json", "sarif")
ENTRY_POINTS: Tuple[EntryPoint, ...] = (
    *(EntryPoint(f"api.{name}", FILE, True, f"Headrace.{name}") for name in (
        "check_file", "check_new_code", "check_bytes", "check_file_incremental", "auto_check")),
    # the enforcement results of the API list every finding with its baseline mark (the designer's answer 4 A)
    EntryPoint("api.check_before_write", FILE, True, "EnforcementLayer.check_before_write"),
    EntryPoint("api.check_after_write", FILE, True, "EnforcementLayer.check_after_write"),
    # a write's result is its check (RESULT_PLACE), whose list in the API is every finding with its mark (step 3)
    EntryPoint("api.safe_write", FILE, True, "EnforcementLayer.safe_write"),
    EntryPoint("api.safe_write_file", FILE, True, "headrace.safe_write_file"),
    EntryPoint("api.safe_write.force", FILE, True, "EnforcementLayer.safe_write(..., force=True)"),
    EntryPoint("api.check_naming", FILE, True, "Headrace.check_naming (a list of violations, read as violations)",
               PARTIAL, NAMING),
    *(EntryPoint(f"cli.check.{fmt}", FILE, fmt in STRUCTURED_FORMATS, f"headrace check <file> --format {fmt}")
      for fmt in CHECK_FORMATS),
    *(EntryPoint(f"cli.report.{fmt}", FILE, fmt == "json", f"headrace report <file> --format {fmt}")
      for fmt in ("json", "markdown", "html")),
    EntryPoint("cli.pre-commit", FILE, False, "headrace pre-commit --staged", shows=ERRORS_AND_WARNINGS),
    EntryPoint("cli.pre-commit.worktree", FILE, False, "headrace pre-commit (the working tree's changed files)",
               shows=ERRORS_AND_WARNINGS),
    *(EntryPoint(f"mcp.{name}", FILE, True, f"the MCP tool {name}",
                 PARTIAL if name in _MCP_SHOWS else VERDICT, _MCP_SHOWS.get(name, COUNTED)) for name in (
        "check_file", "check_new_code", "pre_flight_check", "enforcement_check", "safe_write", "check_naming",
        "check_dependency")),
    *(EntryPoint(f"cli.check.{fmt}", DIRECTORY, fmt in STRUCTURED_FORMATS, f"headrace check <dir> --format {fmt}")
      for fmt in CHECK_FORMATS),
    *(EntryPoint(f"cli.report.{fmt}", DIRECTORY, fmt == "json", f"headrace report <dir> --format {fmt}")
      for fmt in ("json", "markdown", "html")),
    # the MCP tool check_project (the designer's answer 14): detail full, and the summary, a call form as a row
    EntryPoint("mcp.check_project", DIRECTORY, True, "the MCP tool check_project with detail full", VERDICT, COUNTED),
    EntryPoint("mcp.check_project.summary", DIRECTORY, True, "the MCP tool check_project (detail summary, the default)",
               VERDICT, NONE),
)
BY_NAME = {(entry.scope, entry.name): entry for entry in ENTRY_POINTS}

# Where the filter of each "shows" other than ALL is stated. A filter stated nowhere is not applied by the value
# comparison, so the difference it makes stays a named exception
SHOWN_STATED = {
    "mcp.check_file": ("CONFIG.md section 15: the MCP check results list the new and worsened findings (design "
                       "ruling 6)"),
    "mcp.check_new_code": "CONFIG.md section 15 (design ruling 6)", "mcp.pre_flight_check": "CONFIG.md section 15",
    "mcp.enforcement_check": "CONFIG.md section 15", "mcp.safe_write": "CONFIG.md section 15",
    "cli.pre-commit": "docs/GUIDE.md, \"Order\": the lines pre-commit prints per file hold the errors and warnings",
    "cli.pre-commit.worktree": "docs/GUIDE.md, \"Order\" (as cli.pre-commit)",
    "api.check_naming": "docs/API.md, Headrace: check_naming(code, file_path) checks naming",
    "mcp.check_naming": "the tool's description: whether the names follow the naming conventions",
    "mcp.check_dependency": "the tool's description: whether the layer rules forbid one dependency",
    "mcp.check_project": "CONFIG.md section 15 (design ruling 6)",
    "mcp.check_project.summary": ("docs/API.md, check_project: the summary leaves out violations, which omitted says "
                                  "and detail full gives"),
}
# Where a filter of the files of a directory's answer is stated (the lead's ruling P3: the failing files of highest
# risk, ties in path order, at most 50; tools.project_tools.failing_files)
FILES_STATED = {"mcp.check_project.summary": ("docs/API.md, check_project: the summary lists the files that do not pass, "
                                              "the 50 of highest risk")}
# What a partial entry point returns of the fields (the rest of its answer is its own keys)
PARTIAL_RETURNS = {
    "mcp.check_naming": ("violations", "violations[].type", "violations[].severity", "violations[].message",
                         "violations[].line", "violations[].file", "violations[].suggestion", "violations[].rule_id",
                         "violations[].rule_source", "skipped_checks", *SKIP_PATHS),
    # (check_dependency gives skips beside its skipped_checks only, for a source no check runs for: PARTIAL_NOT_CHECKED;
    # the keys of a record are its rows)
    "mcp.check_dependency": tuple(path for path in SKIP_PATHS if path != "skips"),
    "api.check_naming": ("violations", "violations[].type", "violations[].severity", "violations[].message",
                         "violations[].line", "violations[].file", "violations[].suggestion", "violations[].rule_id",
                         "violations[].rule_source"),
}
# What a partial entry point returns besides, for a file no check runs for, so that it reads as not checked (Q6,
# S0 B-7): check_naming's conditional summary and risk_level (core_result_layouts, @if_given) beside its note, and
# check_dependency's for its source (BR-10.5)
PARTIAL_NOT_CHECKED = {entry: ("risk_level", "summary", "skipped_checks", "skips")
                       for entry in ("mcp.check_naming", "mcp.check_dependency")}
# What a partial entry point states of its own keys beside that mark: a not-checked answer states no verdict
# (AZL-60), so check_dependency's source is not forbidden there, whatever the layer rules say of the pair (a source
# exempt from the dependency check alone too, AZL-66; the conformance project has no such source)
NOT_CHECKED_OWN = {"mcp.check_dependency": {"is_forbidden": False}}

# The keys of one entry point's own answer (not fields of the result): path -> the entry points that give it
# report's own summary keys: written once, in the layout of its summary object (core_result_layouts)
_REPORT_SUMMARY = tuple(name.partition("@")[0] for name in LAYOUTS["cli.report.json:summary"]
                        if name.endswith("@own") or name.partition("@")[0] not in BY_PATH)

class OwnKey(NamedTuple):
    """An own key: the kind of its value (core_result_kinds.KINDS), the entry points that give it, and for a list or
    an object what it holds (the path of the rows of its items, or a layout)"""
    kind: str
    entries: Tuple[str, ...]
    holds: Optional[str] = None


# report's own summary keys and the kind of each (a key the layout adds without a kind here fails at import)
_SUMMARY_KINDS = {"total_files": "int", "total_functions": "int", "total_violations": "int", "total_cycles": "int",
                  "go_ahead": "bool", "failed_files": "int", "max_risk_score": "int", "verdict": "str"}
_SUGGESTION_KINDS = {"type": "str", "file": "str", "line": "int", "lines": "int", "function": "str",
                     "function_kind": "str", "kind": "str", "length": "int", "own_lines": "int",
                     "nested_functions": "int", "size_override": "str", "cycle": "list of str", "group_size": "int",
                     "suggestion": "str"}
_REPORT, _WRITE, _DEPENDENCY = ("cli.report.json",), ("mcp.safe_write",), ("mcp.check_dependency",)
# The MCP answers that bound the list of the records of cuts (core_result_layouts: a slot skips@bounded...), and the
# API's enforcement results and writes, which give every record with its count
_MCP_SKIPS = ("mcp.check_file", "mcp.check_new_code", "mcp.pre_flight_check", "mcp.enforcement_check",
              "mcp.safe_write", "mcp.check_naming", "mcp.check_dependency", "mcp.check_project",
              "mcp.check_project.summary")
_API_WRITES = ("api.safe_write", "api.safe_write_file", "api.safe_write.force")
_COUNTED_SKIPS = _MCP_SKIPS + ("api.check_before_write", "api.check_after_write")
OWN_KEYS: Dict[str, OwnKey] = {
    "violations_count": OwnKey("int", ("mcp.pre_flight_check", "mcp.check_naming", "cli.report.json")),
    # check_project's form, in both (summary or full: the designer's entry 9 (A)), and what its summary leaves out (the
    # names scan_project's summary uses)
    "detail": OwnKey("str", ("mcp.check_project", "mcp.check_project.summary")),
    "omitted": OwnKey("str", ("mcp.check_project.summary",)),
    "recommendations": OwnKey("list of str", ("mcp.pre_flight_check",)),
    "known_violations": OwnKey("list", ("mcp.check_file",), "violations"),
    "passed": OwnKey("bool", ("mcp.enforcement_check", "api.check_before_write")),
    "message": OwnKey("str", ("mcp.enforcement_check", "api.check_before_write", "mcp.safe_write")),
    "action_taken": OwnKey("str", ("mcp.enforcement_check", "api.check_before_write")),
    "success": OwnKey("bool", _WRITE), "action": OwnKey("str", _WRITE), "post_check": OwnKey("str", _WRITE),
    "pre_check": OwnKey("str", _WRITE), "error": OwnKey("str", _WRITE),
    # a write's check (step 3 of the result design): the key, and the three verdict keys inside it
    "check": OwnKey("dict", _WRITE, "api.safe_write:check"),
    **{f"check.{key}": OwnKey(kind, _WRITE) for key, kind in (("passed", "bool"), ("message", "str"),
                                                               ("action_taken", "str"))},
    # and the count of its records of cuts (the API's write gives every record, with it; the MCP tool the first of
    # them, and the bound in words when it leaves some out)
    "check.skips_count": OwnKey("int", _WRITE + _API_WRITES), "check.skips_omitted": OwnKey("str", _WRITE),
    **{key: OwnKey("bool" if key == "is_forbidden" else "str", _DEPENDENCY) for key in (
        "source", "target", "source_layer", "target_layer", "is_forbidden", "recommendation")},
    "suggestions": OwnKey("list", _REPORT),
    # report's own numbers at the top level (step 4 of the result design; a one-file report: total_functions only)
    **{key: OwnKey("int", _REPORT) for key in ("total_files", "total_functions", "total_cycles")},
    # and the whole of a cut of the dependency edges the report's cycles and suggestions were read from, when there is
    # one: its record, files (every file cut) and records (one per cut the scan recorded: file, line, rule, limit)
    # (resolution.edge_cut_value)
    "edges_cut": OwnKey("dict", _REPORT),
    **{f"edges_cut.{key}": OwnKey(kind, _REPORT) for key, kind in _RECORD_KINDS},
    "edges_cut.files": OwnKey("list of str", _REPORT), "edges_cut.records": OwnKey("list", _REPORT),
    **{f"edges_cut.records[].{key}": OwnKey(kind, _REPORT) for key, kind in (
        ("file", "str"), ("line", "int or None"), ("rule", "str"), ("limit", "int or None"))},
    # every file of a record that counts cuts of the dependency edges, in one file or in several (the designer's letters
    # 22 (c) of 2026-12-22 and 7 (a) of 2026-12-24): a key of the command line's JSON and SARIF and of the API's, not a
    # row every answer owes
    "skips[].files": OwnKey("list of str", ("cli.check.json", "cli.check.sarif", "cli.report.json",
                                            "api.check_before_write", "api.check_after_write") + _API_WRITES),
    # report's record of a file (cli_commands.cmd_report): whether it is a project file's, no output
    "project": OwnKey("bool", ()),
    # the number of the records of cuts an MCP answer's skips holds the first of (the designer's answer 10 (c): "the
    # count tag is added first and kept"), and, when it holds fewer than there are, the bound stated in words
    "skips_count": OwnKey("int", _COUNTED_SKIPS), "skips_omitted": OwnKey("str", _MCP_SKIPS),
    # the number of the notes of skipped_checks an MCP answer could list, of which it lists the first (the designer's
    # answer 21 (a) of 2026-12-22: "a count key added first and kept"); the API's enforcement results give it beside
    # skips_count with every note listed (no bound)
    "skipped_checks_count": OwnKey("int", _COUNTED_SKIPS),
    # and, when it lists fewer than there are, the bound stated in words, with where every note left out can be had
    "skipped_checks_omitted": OwnKey("str", _MCP_SKIPS),
    "files[].skipped_checks_omitted": OwnKey("str", ("mcp.check_project", "mcp.check_project.summary")),
    "check.skipped_checks_omitted": OwnKey("str", _WRITE),
    # and in each entry of check_project's files, of its file's own notes; and in a write's check (the MCP safe_write)
    "files[].skipped_checks_count": OwnKey("int", ("mcp.check_project", "mcp.check_project.summary")),
    "check.skipped_checks_count": OwnKey("int", _WRITE + _API_WRITES),
    # check_project's number of the directories a file switched off, of which it lists the first (answer 10 (c))
    "directories_not_entered_count": OwnKey("int", ("mcp.check_project", "mcp.check_project.summary")),
    # and, when it lists fewer than there are, the bound stated in words (k3road-1)
    "directories_not_entered_omitted": OwnKey("str", ("mcp.check_project", "mcp.check_project.summary")),
    # and in each entry of check_project's files, as its answer gives the entry's records
    **{f"files[].{key}": OwnKey(kind, ("mcp.check_project", "mcp.check_project.summary"))
       for key, kind in (("skips_count", "int"), ("skips_omitted", "str"))},
    # and the number of the records of its result that are not its file's own, which the top gives once (the
    # designer's answer 9 (c) of 2026-12-22)
    "files[].skips_at_top_count": OwnKey("int", ("mcp.check_project", "mcp.check_project.summary")),
    # and the number of its file's own records, which its skips lists the first of (skips_count stays the number of
    # every record of its file's result: the count tag kept, the designer's condition on his answer 10 (c))
    "files[].skips_own_count": OwnKey("int", ("mcp.check_project", "mcp.check_project.summary")),
    # and the number of the notes about the rules files of its result, which the top gives once (the designer's answer
    # 20 (c) of 2026-12-22; a key of its own, not a wider skips_at_top_count: the lead's ruling LR-W K6 2)
    "files[].notes_at_top_count": OwnKey("int", ("mcp.check_project", "mcp.check_project.summary")),
    **{f"suggestions[].{key}": OwnKey(kind, _REPORT) for key, kind in _SUGGESTION_KINDS.items()},  # core_report's
    **{f"summary.{key}": OwnKey(_SUMMARY_KINDS[key], _REPORT) for key in _REPORT_SUMMARY},
}
# Where an entry point places a field that is not at the top level of its answer: (scope, entry, field) -> the
# object that holds it. report --format json gives these inside its summary object (S0 fact A-5)
# The key of a write's answer that holds the result of the check the write made (step 3 of the result design): the
# write's own keys at the top level are its verdict, the result is there
RESULT_PLACE = "check"
_WRITERS = ("api.safe_write", "api.safe_write_file", "api.safe_write.force", "mcp.safe_write")
PLACED: Dict[Tuple[str, str, str], str] = {
    **{(FILE, entry, field.path): RESULT_PLACE for entry in _WRITERS for field in FIELDS
       if field.scope in (FILE, BOTH) and field.path not in ("timestamp", "base", "base.revision", "base.files")},
    **{(FILE, "cli.report.json", path): "summary" for path in (
        "files_checked", "files_not_checked", "files_not_checked.total", "files_not_checked.by_kind", "baseline",
        *(f"baseline.{name}" for name in BASELINE_KEYS))},
    **{(DIRECTORY, "cli.report.json", path): "summary" for path in (
        "files_checked", "files_not_checked", "files_not_checked.total", "files_not_checked.by_kind", "baseline",
        *(f"baseline.{name}" for name in BASELINE_KEYS), "unread_sources", "unread_sources.total",
        "unread_sources.by_extension", "project_findings", "languages", "subprojects", "language_marks")},
}


def entry_points(scope: str, structured: Optional[bool] = None, kind: Optional[str] = None) -> Tuple[str, ...]:
    return tuple(entry.name for entry in ENTRY_POINTS if entry.scope == scope
                 and (structured is None or entry.structured == structured) and (kind is None or entry.kind == kind))


def fields(scope: str) -> Tuple[Field, ...]:
    return tuple(field for field in FIELDS if field.scope in (scope, BOTH))


# The deprecation entries (the design of the target result, section 4.5; the designer's rule 4): a key that stays at
# its place with its value and meaning during this release and is removed in the next (two consecutive tags, the
# designer's answer 6). A row: the key's path in the answers that carry it, the name the documents give it, the entry
# points that carry it, the path that replaces it in the same answer (None: no replacement), the scopes in which the
# copy means the same as its replacement (the conformance suite holds it equal there) and the release that removes it.
# The cells a row holds in the conformance suite are in core_result_facts.DEPRECATED_CELLS
NEXT_RELEASE = "the next release"


class Deprecated(NamedTuple):
    path: str
    name: str
    entries: Tuple[str, ...]
    replacement: Optional[str] = None
    same: Tuple[str, ...] = ()
    removed: str = NEXT_RELEASE
    scopes: Tuple[str, ...] = (FILE, DIRECTORY)


_CHECK_RESULT = tuple(entry.name for entry in ENTRY_POINTS
                      if entry.how.startswith("Headrace.") and entry.kind == VERDICT and entry.scope == FILE)
_REPORT = ("cli.report.json",)
# report --format json's summary object (step 4): each key, the top-level key that replaces it (the design's section
# 5.1; None: none at a path, a reader counts violations, reads files' go_ahead, or, for verdict, the result's sentence
# summary becomes) and the scopes in which the copy means the same (a one-file report's copies keep the project's
# numbers, the designer's note on smaller choice 10)
_BOTH, _DIR = (FILE, DIRECTORY), (DIRECTORY,)
_SUMMARY_COPIES = {"total_files": ("total_files", _DIR), "total_functions": ("total_functions", _DIR),
                   "total_violations": (None, ()), "total_cycles": ("total_cycles", _DIR),
                   "go_ahead": ("go_ahead", _BOTH), "failed_files": (None, ()),
                   "max_risk_score": ("risk_score", _BOTH), "project_findings": ("project_findings", _DIR),
                   "languages": ("languages", _DIR), "subprojects": ("subprojects", _DIR), "verdict": (None, ()),
                   "files_checked": ("files_checked", _DIR), "files_not_checked": ("files_not_checked", _DIR),
                   "baseline": ("baseline", _DIR), "unread_sources": ("unread_sources", _DIR)}
# (a one-file report's summary.baseline gives moved_from in a directory's form, a mapping of the file to the path it
# was judged against, where the file's baseline gives that path: the copy does not mean quite the same there)
DEPRECATED: Tuple[Deprecated, ...] = (
    Deprecated("timestamp", "CheckResult.timestamp", _CHECK_RESULT),
    # the object itself: summary becomes the result's sentence in the next release (the designer's answer 1)
    Deprecated("summary", "summary", _REPORT),
    *(Deprecated(f"summary.{key}", f"summary.{key}", _REPORT, replacement, same)
      for key, (replacement, same) in _SUMMARY_COPIES.items()),
    # a one-file report's files list: the fields of its one entry are at the top level
    Deprecated("files", "files", _REPORT, scopes=(FILE,)),
    # the MCP tool analyze_architecture's word, a frozen copy of today's rule by count (the designer's answer of
    # 2026-11-28, item 1: C); the number replaces it and does not mean the same; the tool answers for the project
    Deprecated("quality", "analyze_architecture.quality", ("mcp.analyze_architecture",), "suggestions_per_100_files",
               scopes=(DIRECTORY,)),
)


def deprecation_text(row: Deprecated) -> str:
    """The words of a deprecation entry, which the conformance cells it holds give as their reason"""
    replacement = f"replaced by {row.replacement}" if row.replacement else "no replacement"
    return f"deprecated: {row.name} ({replacement}), removed in {row.removed}"


# The subcommands of the command line that return no check result, with why
NOT_A_CHECK_RESULT = {
    "sync": "exports or imports graph data", "benchmark": "measures the speed of the checks",
    "visualize": "draws diagrams", "hooks": "installs or removes the Git hook", "init": "writes the rules files",
    "rules": "lints the rules files", "trend": "shows the size trend snapshots",
    "baseline": "writes the baseline file and says how many findings it holds",
    "graph": "says whether a graph.json file is of format 1",
}
# The public methods that return a result and are no entry point of a check, with why
NOT_AN_ENTRY_POINT = {"api.make_result": "Headrace.make_result builds the result of findings its caller gives",
                      "api.layer_of": "DependencyChecker.layer_of names the layer of a path, no finding",
                      "api.naming_skips": "Headrace.naming_skips gives the skipped_checks notes of check_naming, no "
                                          "finding (AZL-27)"}
