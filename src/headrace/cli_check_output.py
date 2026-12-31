"""
CLI check output - the output of check for one file or a directory: text, JSON and Markdown, with the helpers the
reports share

Split out of cli_report.py, which re-exports every name.
"""

from typing import List, Optional

from headrace.config_keys import LEVELS
from headrace.core import SEVERITY_NAMES, judged_lines, known_line, tagged
from headrace.core_result_json import answer
# The severity filter and the skipped notes of a result: the builder's (core_directory), re-exported so that the rule is
# written once (the review of the directory move, L1 and L2); SEVERITY_ORDER is its table of ranks
from headrace.core_directory import _RANKS as SEVERITY_ORDER  # noqa: F401  (re-exported)
from headrace.core_directory import _skipped_of as _skipped, at_least as _filter_violations
from headrace.cli_sarif import suggestion_line
from headrace.cli_not_checked import listed_name, not_checked_marked, refusal_reason
from headrace.config_sources import RULE_LINE, rule_pair
from headrace.utils import count_noun, json_output
from headrace.visible import visible
from headrace.cli_not_checked import OUTSIDE_SCOPE_KIND as OUTSIDE_KIND  # the one word of the kind


def _severity_name(severity: str) -> str:
    """Severity name shown in reports (error, warning, info), as in the statistics table and summaries"""
    return dict(SEVERITY_NAMES).get(severity, severity)


def _listing(items) -> str:
    """A list (file names etc.) inside a sentence, joined with a comma and a space"""
    return ", ".join(str(item) for item in items)


# The order of the severities in every listing of violations meant for a person (rulings A10 and A10a): the levels
# of the table of keys
LISTING_ORDER = LEVELS


def by_severity(violations) -> list:
    """The violations as every listing meant for a person shows them (the text and Markdown output of check, the lines
    pre-commit prints per file, the Markdown and HTML of report): errors first, then warnings, then info (any other
    severity last); inside one severity the order they come in (file by path, then the order the checks give). The
    JSON outputs, the MCP answers and the Python API keep the order of the checks (rulings A10, A10a, A10b)"""
    order = {severity: rank for rank, severity in enumerate(LISTING_ORDER)}
    return sorted(violations, key=lambda v: order.get(v.severity, len(order)))


def _output_result(result, format_type: str, min_severity: str, file_results=None, unreadable_dirs=None,
                   summary=None, exit_code: int = 0):
    """Output the check result (the displayed status and the exit code both come from result.go_ahead); summary is
    the directory check's cli_check_summary.check_summary, whose project files are listed apart; exit_code the
    command's, which the SARIF log states"""
    filtered = _filter_violations(result.violations, min_severity)
    if format_type == "json":
        _output_json(result, filtered, file_results, unreadable_dirs, summary)
    elif format_type == "sarif":
        _output_sarif(result, filtered, file_results, unreadable_dirs, summary, exit_code)
    elif format_type == "markdown":
        _output_markdown(result, filtered, file_results, summary)
    else:
        _output_text(result, filtered, file_results, summary)


NO_VIOLATIONS = "✅ no violations found"


def _verdict_label(go_ahead: bool) -> str:
    """Verdict of a single check result (comes from go_ahead, just like the exit code)"""
    return "✅ pass" if go_ahead else "❌ does not pass"


def _level(result):
    """The result's risk level when it is a str (kept for the modules that re-export it)"""
    level = getattr(result, "risk_level", None)
    return level if isinstance(level, str) else None


def json_parts(result, violations, file_results=None, unreadable_dirs=None, summary=None) -> dict:
    """The arguments of check --format json's answer: its layout, one file's or a directory's (core_result_layouts),
    the result, the violations --severity shows, the directory's counted keys (summary's json) placed by the table,
    and the files' results and the unreadable directories; report --format json splices the same (step 4 of the
    result design)"""
    layout = "cli.check.json:file" if file_results is None else "cli.check.json:directory"
    return {"layout": layout, "source": result, "shown": violations, "computed": (summary or {}).get("json") or {},
            "context": {"files": file_results, "unreadable_dirs": unreadable_dirs}}


def _json_answer(result, violations, file_results=None, unreadable_dirs=None, summary=None) -> dict:
    """check --format json's answer, by json_parts"""
    parts = json_parts(result, violations, file_results, unreadable_dirs, summary)
    return answer(parts["layout"], parts["source"], shown=parts["shown"], computed=parts["computed"],
                  context=parts["context"])


def _output_json(result, violations, file_results=None, unreadable_dirs=None, summary=None):
    """check --format json"""
    print(json_output(_json_answer(result, violations, file_results, unreadable_dirs, summary)))



def _output_sarif(result, violations, file_results, unreadable_dirs, summary, exit_code: int):
    """check --format sarif: the SARIF log of check --format json's answer (cli_sarif), with the summary of each file
    no check ran for but a file outside the scope, which the log lists nowhere (the designer's note on reading 2 of
    2026-11-30: a code host needs findings; files_not_checked counts them)"""
    from headrace.cli_not_checked import is_not_checked
    from headrace.core_not_checked import not_checked_kind
    from headrace.cli_sarif import sarif_log
    unchecked = [item for item in (file_results if file_results is not None else [result]) if is_not_checked(item)]
    # a file outside the scope that a file of the rules that cannot be loaded holds back keeps its entry: it fails, as
    # every output that counts the failing files says (the lead's ruling on _E1, class A)
    outside = {item.file for item in unchecked if not_checked_kind(item) == OUTSIDE_KIND and item.go_ahead is not False}
    not_checked = [(item.file, item.summary) for item in unchecked if item.file not in outside]
    print(json_output(sarif_log(_json_answer(result, violations, file_results, unreadable_dirs, summary),
                                not_checked, exit_code, left_out=outside)))


def _points(result) -> dict:
    """The points each violation type adds to the result's risk score (an empty mapping for result objects without
    the field)"""
    return dict(getattr(result, "score_points", None) or {})


def _reason_key(result) -> dict:
    """block_reason of a result that does not pass (ruling A7); empty for one that passes"""
    reason = getattr(result, "block_reason", None)
    return {"block_reason": reason} if reason and not result.go_ahead else {}


def points_line(points: dict) -> str:
    """The text output's Points line, for example "Points: size 60, test_presence 5" (ruling A3)"""
    return "Points: " + ", ".join(f"{kind} {n}" for kind, n in points.items())


def _thresholds(result) -> dict:
    return dict(getattr(result, "thresholds", None) or {})


def _limits(thresholds: dict) -> List[str]:
    """The limits of thresholds as the text output words them: "file 1000 lines (warn at 900)", "function 70 lines",
    "class 30 methods" and the range above them, "range 10 %" (none at 0)
    """
    def limit(label, key, noun, warn_key=None):
        text = f"{label} {count_noun(thresholds[key], noun)}"
        if warn_key and thresholds.get(warn_key) is not None:
            text += f" (warn at {thresholds[warn_key]})"
        return text
    # a family's entry of by_family holds only the limits with an effect for it (config_family.with_effect); the
    # nesting limit is there only where one is in effect: "nesting 4 levels" (answer 24)
    return [limit(label, key, noun, *warn) for label, key, noun, *warn in (
        ("file", "max_file_lines", "line", "warn_file_lines"), ("function", "max_function_lines", "line",
                                                                "warn_function_lines"),
        ("class", "max_class_methods", "method"), ("nesting", "max_nesting", "level"))
        if key in thresholds and (key != "max_class_methods" or thresholds[key] is not None)] + (  # null while off (O2)
        [f"range {thresholds['range_percent']} %"] if thresholds.get("range_percent") else [])  # design A, ruling 4


# The words of each value of thresholds when the text output names its source
_VALUE_WORDS = {"max_file_lines": "file", "max_function_lines": "function", "max_class_methods": "class",
                "max_nesting": "nesting", "warn_file_lines": "file warning", "warn_function_lines": "function warning",
                "range_percent": "range"}


def _by_source(sources: dict) -> str:
    """Values grouped by source, in the order of thresholds: "file, function: <source>; class: <source>"
    """
    grouped: dict = {}
    for key, source in sources.items():
        grouped.setdefault(source, []).append(_VALUE_WORDS[key])
    return "; ".join(f"{', '.join(words)}: {source}" for source, words in grouped.items())


def _thresholds_line(thresholds: dict, path: Optional[str] = None) -> Optional[str]:
    """The text output's closing line, e.g. "Thresholds: file 1000 lines (warn at 900), function 70 lines, class 30
    methods, range 10 % (built-in defaults)", naming a file's size override or counting the project's; with thresholds.sources
    (a file whose family's rules set a limit), each value's source, of the values with an effect for the family of
    the file at path (the second reply's E-f: no class part for a Go file); None without thresholds"""
    if not thresholds:
        return None
    parts = _limits(thresholds)
    if thresholds.get("sources"):
        from headrace.config_family import with_effect
        from headrace.languages import family_of_path
        sources = thresholds["sources"]
        family = family_of_path(path) if path else None
        named = {key: source for key, source in (with_effect(sources, family) if family else sources).items()
                 if thresholds.get(key) is not None}
        return f"Thresholds: {', '.join(parts)} ({_by_source(named)})"
    source = thresholds["source"]
    if thresholds.get("override"):
        from headrace.checkers.size import entry_source
        source += f", {entry_source(thresholds['override'])}"
    elif thresholds.get("overrides"):
        parts.append(count_noun(thresholds.get("overrides_count") or len(thresholds["overrides"]), "size override",
                                plural="size overrides"))
    return f"Thresholds: {', '.join(parts)} ({source})"


def family_lines(thresholds: dict) -> List[str]:
    """The text output's line for each family of a directory's thresholds.by_family (the one data set of the JSON
    key, design 0.3.3, decision 14): its limits in effect and the source of each (answer G2), soft thresholds only
    when set, as the line of one file names them"""
    from headrace.config_family import BY_FAMILY
    from headrace.languages import family_label
    return [f"Thresholds of {family_label(name)}: {', '.join(_limits(entry))} "
            f"({_by_source({key: source for key, source in entry['sources'].items() if entry.get(key) is not None})})"
            for name, entry in (thresholds.get(BY_FAMILY) or {}).items()]


def thresholds_lines(thresholds: dict, path: Optional[str] = None) -> List[str]:
    """The Thresholds line of check's text and the line of each family after it (family_lines), nothing without
    thresholds: the rules' source of the mandatory set, which check's Markdown, both reports and pre-commit give in
    the same words (design-target-result 5.5, the designer's answer 2 A)"""
    line = _thresholds_line(thresholds, path)
    return [line, *family_lines(thresholds)] if line else []


def labelled(line: str) -> tuple:
    """A line "Label: words" as (label, words), which the Markdown and HTML outputs write in their own form"""
    label, words = line.split(": ", 1)
    return label, words


def _folded(file_results, summary=None):
    """The groups of the findings of the files that cannot be loaded, folded (cli_rules_fold.Fold): empty for a single
    file's result and while the rules load"""
    from headrace.cli_rules_fold import fold_of
    return fold_of(file_results, (summary or {}).get("project_files") or ())


def _blocked_listing(blocked, folded) -> str:
    """The files that do not pass as the text names them: "every file (...)", or a family's files so beside the names
    of the others, when a finding of a file that cannot be loaded is folded"""
    from headrace.cli_rules_fold import failing_words
    named = [(r.file, listed_name(r)) for r in blocked]  # "(not checked)" after one (A5)
    return failing_words(folded, named) if folded else _listing(name for _, name in named)


def _blocked_items(blocked, folded) -> list:
    """The items of the Markdown list of the files that do not pass, folded as the text (_blocked_listing)"""
    from headrace.cli_rules_fold import items
    named = [(r.file, f"{not_checked_marked(_md_cell(r.file), r)} ({r.risk_score}/100)") for r in blocked]
    return items(folded, named) if folded else [item for _, item in named]


def _in_order(violations, folded):
    """(finding, the tag that stands for its file or "") in the order the outputs print them: the finding of each file
    that cannot be loaded once, first, tagged with the files it fails, when folded (cli_rules_fold)"""
    from headrace.cli_rules_fold import entries
    first, others = entries(violations, folded)
    return first + [(v, "") for v in by_severity(others)]


def _blocked_files(file_results, summary=None):
    """The source files that do not pass (summary's project files are listed apart)"""
    projects = (summary or {}).get("project_files") or ()
    return [r for r in (file_results or []) if not r.go_ahead and r.file not in projects]


def _not_checked(result, file_results) -> bool:
    """Whether a result is one for which no check ran: its summary is a "⏭️" summary (a single file with no language,
    gitignored, outside the scope, exempt, ignore_patterns, ruling V1 of 2026-11-13; a directory under which no file
    was checked, ruling RV2)"""
    return str(getattr(result, "summary", "") or "").startswith("⏭️")


def _output_markdown(result, violations, file_results=None, summary=None):
    from headrace.config_second_opinion import for_person  # a second opinion's text shown as text
    from headrace.core_second_opinion import kind_shown  # a finding's type, with the origin of a second opinion's
    print(f"# Check result: {visible(result.file)}\n")
    not_checked = _not_checked(result, file_results)
    if not_checked:
        # As the text output (ruling V1b of 2026-11-13): the summary is the verdict, no score; refused all the same (a
        # rule at threshold 0): why, with "the file was not checked" (G-1 of queue GS-1)
        reason = f"\n**Reason**: {visible(refusal_reason(result))}" if _reason_key(result) else ""
        print(f"**Verdict**: {visible(result.summary)}{reason}\n")
    else:
        print(f"**Risk score**: {result.risk_score}/100")
        known = known_line(getattr(result, "violations", ()))  # the known count (rework B3-7)
        judged = "".join(f"\n{line}" for line in judged_lines(result.file, result.__dict__.get("baseline")))
        print(f"**Verdict**: {_verdict_label(result.go_ahead)}" + (f"\n**Baseline**: {known}" if known else "")
              + judged + "\n")
    blocked, folded = _blocked_files(file_results, summary), _folded(file_results, summary)
    if blocked:
        print("## Files that do not pass\n")
        for line in _blocked_items(blocked, folded):
            print(f"- {line}")
        print("")
    for line in (summary or {}).get("markdown") or ():
        print(line)
    if violations:
        print("## Violations\n")
        print("| Type | Severity | Description | Location | Rule |")
        print("|------|----------|-------------|----------|------|")
        for v, tag in _in_order(violations, folded):
            location = tag or (f"{v.file}:{v.line}" if v.file and v.file != result.file and v.line else (v.file if v.file and v.file != result.file else (v.line or '-')))
            print(f"| {_md_cell(kind_shown(v))} | {_md_cell(_severity_name(v.severity))} | {for_person(tagged(v), v, 'message', _md_cell)} | {_md_cell(location)} | {_md_cell(rule_pair(v))} |")
    elif not not_checked:
        print(NO_VIOLATIONS)
    section = markdown_skipped(_skipped(result))
    if section:
        print("\n" + "\n".join(section))
    limits = thresholds_lines(_thresholds(result), getattr(result, "file", None))
    analysis = _analysis_line(result, file_results)  # after them, as the text prints it (answer 7 A)
    limits += ([analysis] if analysis else []) + _ran_lines(result, file_results)
    if limits:  # where the text has them, in its words (design-target-result, the outputs for a person)
        print("\n" + "\n".join(visible("**{}**: {}".format(*labelled(line))) for line in limits))


def markdown_skipped(notes) -> list:
    """The Skipped checks section of the Markdown output of check: its heading, an empty line and "- <note>" for each
    note; nothing without a note. report's Markdown carries the same section (queue row AZL-20, ruling U2)"""
    return ["## Skipped checks", ""] + [f"- {visible(note)}" for note in notes] if notes else []


def _md_cell(value) -> str:
    """Markdown table cell: a control character as a visible escape (visible), pipes escaped"""
    return visible(value).replace("|", "\\|")


def _output_text(result, violations, file_results=None, summary=None):
    from headrace.config_second_opinion import for_person  # a second opinion's text shown as text
    from headrace.core_second_opinion import kind_shown  # a finding's type, with the origin of a second opinion's
    print(f"\nCheck result: {visible(result.file)}")
    not_checked = _not_checked(result, file_results)
    if not_checked:
        # The verdict is the result's own summary; no risk score and no "no violations" line, as nothing was checked
        print(f"Verdict: {visible(result.summary)}")
        if _reason_key(result):  # refused all the same (a rule at threshold 0): why, with the word
            print(visible(f"Reason: {refusal_reason(result)}"))
    else:
        print(f"Risk score: {result.risk_score}/100")
        if _points(result):
            print(visible(points_line(_points(result))))
        print(f"Verdict: {_verdict_label(result.go_ahead)}")
        if _reason_key(result):
            print(visible(f"Reason: {result.block_reason}"))
        known = known_line(getattr(result, "violations", ()))  # the known count (rework B3-7)
        if known:
            print(known)
        for line in judged_lines(result.file, result.__dict__.get("baseline")):  # a moved file (ruling 2)
            print(visible(line))
    blocked, folded = _blocked_files(file_results, summary), _folded(file_results, summary)
    if blocked:
        print(visible(f"Files that do not pass ({len(blocked)}): {_blocked_listing(blocked, folded)}"))
    for line in (summary or {}).get("text") or ():
        print(visible(line))
    if violations:
        print(f"\nFound {count_noun(len(violations), 'violation')}:")
        for v, tag in _in_order(violations, folded):
            prefix = "❌" if v.severity == "error" else "⚠️" if v.severity == "warning" else "ℹ️"
            where = tag or (v.file if v.file and v.file != result.file else "")
            if v.line and not tag:
                where = f"{where}:{v.line}" if where else f"line {v.line}"
            line_info = f" ({where}) " if where else " "
            print(for_person(f"  {prefix} [{kind_shown(v)}]{(' ' + tagged(v)).rstrip()}{line_info}", v, "message",
                             visible))
            if v.suggestion:
                print(for_person(f"     {suggestion_line('')}", v, "suggestion", visible))
            if rule_pair(v):  # the rule and its source (the designer's answer 2, ruling S4)
                print(visible(f"     {RULE_LINE.format(rule_pair(v))}"))
    elif not not_checked:
        print("\n" + NO_VIOLATIONS)
    print_skipped(_skipped(result))
    limits = thresholds_lines(_thresholds(result), getattr(result, "file", None))
    analysis = _analysis_line(result, file_results)
    ran = _ran_lines(result, file_results)
    if (limits or analysis or ran) and not _skipped(result):
        print("")
    for text in limits + ([analysis] if analysis else []) + ran:
        print(visible(text))


def _analysis_line(result, file_results) -> Optional[str]:
    """The analysis line of the text output (core_analysis_mode.analysis_line, answer 7 A): of the file, or with the
    files per mode of a directory's files"""
    from headrace.core_analysis_mode import analysis_line
    results = [result] if file_results is None else file_results
    return analysis_line([(item.file, getattr(item, "analysis_mode", None)) for item in results],
                         counted=file_results is not None)


def _ran_lines(result, file_results) -> List[str]:
    """The line of the program a second opinion ran for this result, once (core_second_opinion.ran_line, made from the
    field second_opinion: design K9, the lead's ruling 8): of the file, or of a directory's files; [] when none ran"""
    from headrace.core_second_opinion import ran_line
    line = ran_line([result] if file_results is None else file_results)
    return [line] if line else []


def print_skipped(notes) -> None:
    """The skipped checks as the text output of check lists them: an empty line, then "Skipped: <note>" for each
    note; nothing without a note. pre-commit prints its notes of what could not be measured through it (AZL-16)"""
    if notes:
        print("")
        for note in notes:
            print(visible(f"Skipped: {note}"))
