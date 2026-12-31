"""
CLI report - the output of check and the reports of report: text, JSON, Markdown and HTML, with the wording they share

Split out of cli_commands.py, which re-exports every name.
"""

import html
import json
from typing import Dict, List, Optional

# The lines of several project languages, moved to cli_report_languages (final check L12) and re-exported here
from headrace.cli_report_languages import (_several_languages, _subproject_roots, languages_text,  # noqa: F401
                                         _checked_languages, _language_item, _language_paragraph, _subproject_rows,
                                         _subproject_lines, _subproject_table)
# The output of check, moved to cli_check_output and re-exported here
from headrace.cli_check_output import (SEVERITY_ORDER, by_severity, _severity_name, _listing, _skipped,  # noqa: F401
                                     _filter_violations, _output_result, NO_VIOLATIONS, _verdict_label, _level,
                                     _output_json, _thresholds, _thresholds_line, _blocked_files, _not_checked,
                                     _output_markdown, _md_cell, _output_text, markdown_skipped, labelled,
                                     thresholds_lines)
from headrace.core import (counted, counted_of, group_header, judged_lines, known_paragraph, moved_files,
                         severity_counts_text, tagged, total_counts)
from headrace.config_sources import rule_pair, rule_tail
from headrace.core_result_json import answer
from headrace.scanner import file_function_count, function_count
from headrace.utils import count_noun, json_output
from headrace.visible import visible


def _files_not_passing(count: int) -> str:
    """1 file does not pass, 2 files do not pass"""
    return f"{count_noun(count, 'file', 'does')} not pass"


# The words of a directory whose files all pass, moved with the directory result to core_directory (stream dir-move)
from headrace.core_directory import _all_files_pass  # noqa: E402,F401  (re-exported: moved)


def _print_file_violations(file_path: str, violations: list) -> bool:
    """Print a file's errors and warnings as pre-commit lists them, one group per severity in the order of by_severity
    (a marked one tagged); return whether there is any error"""
    from headrace.config_second_opinion import for_person  # a second opinion's text shown as text
    from headrace.core_second_opinion import origin_tag  # the tag of a finding of a second opinion
    icons = {"error": "❌", "warning": "⚠️ "}
    shown = [v for v in by_severity(violations) if v.severity in icons]
    for severity in dict.fromkeys(v.severity for v in shown):
        group = [v for v in shown if v.severity == severity]
        print("\n" + visible(group_header(icons[severity], file_path, group, severity)))
        for v in group:
            print(for_person(f"   - {origin_tag(v)}{tagged(v)}", v, "message", visible, rule_tail(v)))
    return any(v.severity == "error" for v in violations)


def print_pass_line(file_path: str, result) -> None:
    """pre-commit's verdict line of a file that has a header line (an error or a warning, counted or known from the
    baseline) and passes, in the form of the line of a file that does not pass (the lead's reading Q5 of the designer's
    answer 5 A): "   ✅ <file> passes (<risk>/100): <counts>"; nothing for a file with only info findings or none"""
    if result.go_ahead and any(v.severity in ("error", "warning") for v in result.violations):
        print(visible(f"   ✅ {file_path} passes ({result.risk_score}/100): {severity_counts_text(result.violations)}"))


def _report_verdict(file_results) -> dict:
    """The verdict of report's results: go_ahead over every result; failed_files and failed of the file results (a
    not-checked one fails only while the rules file cannot be loaded);
    project_findings and projects (the files with findings) of the results of files no check reads (marked
    "project": the r section's renv.lock, .gitignore and artifacts, decisions Addendum 11, D2)"""
    failed = [r["file"] for r in file_results if not r.get("go_ahead", True) and not r.get("project")]
    projects = [r for r in file_results if r.get("project") and r.get("violations")]
    return {
        "go_ahead": all(r.get("go_ahead", True) for r in file_results),
        "failed_files": len(failed),
        "max_risk_score": max((r.get("risk_score", 0) for r in file_results), default=0),
        "failed": failed,
        "project_findings": sum(len(r["violations"]) for r in projects),
        "projects": [r["file"] for r in projects],
    }


def report_limits(guard, checked, path: str, directory: bool) -> List[str]:
    """The Thresholds lines of report, in check's words for the same target (thresholds_lines): a directory's
    thresholds with the line of each family, or the reported file's own; then the analysis line check's text prints
    for the same target (core_analysis_mode.analysis_line, answer 7 A): the files per mode of a directory"""
    from headrace.core_analysis_mode import analysis_line
    analysis = analysis_line([(item.file, getattr(item, "analysis_mode", None)) for item in checked],
                             counted=directory)
    from headrace.core_second_opinion import ran_line  # the program a second opinion ran, once (design K9)
    ran = ran_line(checked)
    if directory:
        limits = thresholds_lines(guard.directory_thresholds(), path)
    else:
        limits = thresholds_lines(dict(checked[0].thresholds or {}), checked[0].file) if checked else []
    return limits + ([analysis] if analysis else []) + ([ran] if ran else [])


def _after_verdict(file_results, verdict: str, limits) -> list:
    """The overview's (label, words) after the Verdict line (design-target-result, the outputs for a person): the
    risk score (a directory's: the highest), left out as check leaves it out when no check ran (a "⏭️" verdict; ruling
    G1: a 0/100 there would read as a pass), then the Thresholds lines"""
    risk = [] if verdict.startswith("⏭️") else [("Risk score", f"{_report_verdict(file_results)['max_risk_score']}/100")]
    return risk + [labelled(line) for line in limits or ()]


def _links_entry(check) -> list:
    """The overview's (label, words) of the symbolic links the scan did not enter under the target, from check's
    answer (report_check), as check names them (AZ14-2); [] for none"""
    from headrace.source_links import from_json, links_line
    links = from_json(((check or {}).get("computed") or {}).get("links_not_entered") or ())
    from types import SimpleNamespace
    from headrace.source_links import switched_off_lines
    # and the directories a file switched off, by their lines as check names them (design K5, line L1)
    named = [SimpleNamespace(note=lambda text=item["note"]: text)
             for item in ((check or {}).get("computed") or {}).get("directories_not_entered") or ()]
    return ([("Not entered", links_line(links))] if links else []) + [
        ("Not entered", line) for line in switched_off_lines(named)]


def _generate_report(format_type, guard, scan_result, file_results, violations, suggestions, dep_report,
                     unreadable_dirs=None, unread=None, verdict=None, fixed_elsewhere=0, notes=None, limits=None,
                     check=None, single=None, directory=None, edges_cut=None):
    """Generate the report; unreadable_dirs are the subdirectories that could not be read (and were not checked)
    in directory mode, unread the source files under the directory no language of the project reads (None: a file
    was reported; follow-up ruling S1), verdict the report's verdict (_verdict_text of file_results when None), notes
    the skipped checks as check gives them (cli_check_summary.report_skips; AZL-20, U2), limits the Thresholds lines
    (report_limits), check the arguments of check --format json's answer for the same target (report_check), single
    the file of a one-file report (its own numbers: step 4 of the result design), directory the target of a report of a
    directory that is not the project's root (the lead's ruling S2 on step 7), edges_cut the whole of a cut of the
    dependency edges the cycles and suggestions were read from (resolution.edge_cut_value), which the JSON report gives"""
    from headrace.source_extensions import unread_line
    verdict = _verdict_text(file_results) if verdict is None else verdict
    notes = list(notes or [])
    after = _after_verdict(file_results, verdict, limits) + _links_entry(check)
    if format_type == "markdown":
        report = _generate_markdown_report(guard, scan_result, file_results, violations, suggestions, dep_report,
                                           unread=unread_line(unread or ()), verdict=verdict, single=single,
                                           after_verdict=after, directory=directory)
        if notes:  # the section of check --format markdown (AZL-20, U2)
            report += "\n" + "\n".join(markdown_skipped(notes)) + "\n"
        if unreadable_dirs:
            report += "\n## Unreadable directories (the files in them were not checked)\n\n" + "\n".join(f"- {visible(d)}" for d in unreadable_dirs) + "\n"
        return report
    elif format_type == "json":
        return _report_json(scan_result, file_results, violations, suggestions, dep_report, verdict=verdict,
                            fixed_elsewhere=fixed_elsewhere, unread=unread, notes=notes, unreadable_dirs=unreadable_dirs,
                            check=check, single=single, edges_cut=edges_cut)
    else:
        report = _generate_html_report(guard, scan_result, file_results, violations, suggestions, dep_report,
                                       verdict=verdict, single=single, after_verdict=after, directory=directory)
        if unread_line(unread or ()):
            # The line after the overview's Files paragraph (ruling S1b)
            report = report.replace("\n    <p><strong>Total violations</strong>",
                                    f"\n    <p>{html.escape(unread_line(unread))}</p>\n    <p><strong>Total violations</strong>", 1)
        if notes:  # the lines of check's skipped checks, escaped as the other sections (AZL-20, U2)
            items = "".join(f"<li>{html.escape(visible(note), quote=True)}</li>" for note in notes)
            report = report.replace("</body>", f"    <h2>Skipped checks</h2>\n    <ul>{items}</ul>\n</body>")
        if unreadable_dirs:
            items = "".join(f"<li>{html.escape(visible(d), quote=True)}</li>" for d in unreadable_dirs)
            report = report.replace("</body>", f"    <h2>Unreadable directories (the files in them were not checked)</h2>\n    <ul>{items}</ul>\n</body>")
        return report


def _judged(file_results) -> list:
    """The lines of the files judged as another path (baseline.judged_lines) of report's records"""
    moves = moved_files(file_results)
    return judged_lines("", {"moved_from": moves}) if moves else []


def _judged_html(file_results, esc) -> str:
    return "".join(f"\n    <p>{esc(line)}</p>" for line in _judged(file_results))


def _report_counts(file_results, fixed_elsewhere, unread) -> Dict:
    """The fields of report --format json that are computed apart: the files checked and not checked (ruling RV3), the
    baseline counts with the entries of the deleted files under the target (rework B3-7, with a usable baseline
    only), the unread source files (follow-up ruling S1, a directory), and for a directory the functions tree-sitter
    could not read (AZL-20)"""
    from types import SimpleNamespace
    from headrace.cli_check_counts import unmeasured_functions
    from headrace.cli_not_checked import not_checked_counts
    from headrace.source_extensions import unread_sources
    sources = [r for r in file_results if not r.get("project")]
    counts = not_checked_counts(sources)
    computed: Dict = {"files_checked": len(sources) - counts["total"], "files_not_checked": counts}
    total = total_counts((r.get("baseline") for r in file_results), moved_files(file_results))
    if total:
        computed["baseline"] = {**total, "fixed": total["fixed"] + fixed_elsewhere}
    if unread is not None:
        computed["unread_sources"] = unread_sources(unread)
        computed["unmeasured_functions"] = unmeasured_functions(
            SimpleNamespace(skipped_checks=r.get("skipped_checks") or []) for r in file_results)
    return computed


def _report_json(scan_result, file_results, violations, suggestions, dep_report, verdict=None, fixed_elsewhere=0,
                 unread=None, notes=None, unreadable_dirs=None, check=None, single=None, edges_cut=None) -> str:
    """report --format json by its layout (core_result_layouts): the summary object with the report's totals and the
    fields it holds (PLACED; deprecated), each file's entry, the violations in report's form, the suggestions, and,
    when the report's verdict is given, the skipped checks of check --format json at the same places (AZL-20); with
    check (report_check), the result's fields check --format json gives for the same target, spliced from its layout,
    each directory entry with check's entry of the file, and the report's own numbers (step 4 of the result design);
    edges_cut, last, when a cut leaves the dependency edges short"""
    own, computed = _report_totals(scan_result, file_results, violations, suggestions, dep_report)
    own.update({"edges_cut": edges_cut} if edges_cut else {})
    context = {"unreadable_dirs": unreadable_dirs}
    if verdict is not None:
        own["summary"]["verdict"] = verdict
        computed.update(_report_counts(file_results, fixed_elsewhere, unread))
        if check is not None and "files_not_checked" in check["computed"]:  # with the links check counts (AZ14-2)
            computed["files_not_checked"] = check["computed"]["files_not_checked"]
        context["notes"] = list(notes or [])
    if not computed.get("unmeasured_functions", True):
        del computed["unmeasured_functions"]
    if check is not None:
        context["check"] = check
        context["check_files"] = {result.file: result for result in check["context"].get("files") or ()}
        own.update(_own_numbers(scan_result, dep_report, single))
    layout = "cli.report.json:directory" if single is None else "cli.report.json:file"
    return json_output(answer(layout, file_results, shown=violations, own=own, computed=computed, context=context))


# The source files the scope leaves out, held beside the scan results report reads (with_outside_scope): its Files
# count takes them as it takes an exempt file (the lead's ruling on M1 of the review of scope-empty)
_OUTSIDE_SCOPE = "_report_outside_scope"


def with_outside_scope(scan_result: Dict, guard) -> Dict:
    """scan_result (a copy) with the number of source files the scan's scope left out, for files_total"""
    scanner = getattr(getattr(guard, "_scanner", None), "_scanner", None)  # the walk of the scan (ProjectScanner)
    return {**scan_result, _OUTSIDE_SCOPE: sum((getattr(scanner, "outside_by_family", None) or {}).values())}


def files_total(scan_result: Dict) -> int:
    """report's Files count: the files the scan read and those the scope left out"""
    return len(scan_result.get("files", [])) + scan_result.get(_OUTSIDE_SCOPE, 0)


def _own_numbers(scan_result, dep_report, single=None) -> Dict:
    """report's own numbers at its top level: a directory's files, functions and cycles (its summary's totals), a
    one-file report's functions of that file alone"""
    if single is not None:
        return {"total_functions": file_function_count(scan_result, single)}
    return {"total_files": files_total(scan_result), "total_functions": function_count(scan_result),
            "total_cycles": dep_report.get("total_cycles", 0)}


# The unread sources of a directory's summary, moved with the directory result to core_directory_counts (stream
# dir-move); the line of the text and the Markdown output is written by cli_check_summary.summary_lines
from headrace.core_directory_counts import add_unread_sources  # noqa: E402,F401  (re-exported: moved)


# The file --output names, moved to cli_output_file (IT-2: its directory in the three ways a directory cannot be told)
from headrace.cli_output_file import _output_report, write_output  # noqa: E402,F401  (re-exported: moved)



def _overview_head(guard, scan_result, single, directory) -> list:
    """The Markdown overview's first lines: the project's path, the target (a directory other than the root), the
    language, and the Files line of a directory or the File line of one file (the lead's rulings S1 and S2)"""
    target = [f"- **Directory**: {visible(directory)}"] if directory else []
    files = f"- **Files**: {files_total(scan_result)}" if single is None else f"- **File**: {visible(single)}"
    return [f"- **Project path**: {visible(guard.project_path)}", *target, _language_item(guard, scan_result), files]


def _generate_markdown_report(guard, scan_result, file_results, violations, suggestions, dep_report, unread="",
                              verdict=None, single=None, after_verdict=(), directory=None):
    """The Markdown report; unread: the overview's unread line ("" for none), verdict: _verdict_text when None; single:
    a one-file report's file (a File line where a directory's report has its Files line, no Circular dependencies
    line, the file's functions: step 4, answer 9 B, the lead's ruling S1 on step 7); after_verdict: the (label, words)
    of the lines after the Verdict line (_after_verdict); directory: the target named after the Project path line"""
    lines = ["# Project Architecture Check Report\n", "## Overview\n"] + _overview_head(guard, scan_result, single,
                                                                                         directory)
    lines.extend(f"- {line}" for line in [unread] if line)
    functions = function_count(scan_result) if single is None else file_function_count(scan_result, single)
    lines.append(f"- **Functions**: {functions}")
    lines.append(f"- **Total violations**: {len(violations)}")
    lines.extend([f"- **Circular dependencies**: {dep_report.get('total_cycles', 0)}"] if single is None else [])
    lines.append(f"- **Verdict**: {visible(_verdict_text(file_results) if verdict is None else verdict)}")
    lines.extend(visible(f"- **{label}**: {words}") for label, words in after_verdict)
    lines.append("")
    lines.extend(_subproject_lines(scan_result))
    # Risk score
    # The counted findings: a known one is not among them (rework B3-7)
    errors, warnings, infos = (counted_of(violations, severity) for severity in ("error", "warning", "info"))
    lines.append("## Statistics\n")
    lines.append("| Severity | Count |")
    lines.append("|----------|-------|")
    lines.append(f"| {_severity_name('error')} | {errors} |")
    lines.append(f"| {_severity_name('warning')} | {warnings} |")
    lines.append(f"| {_severity_name('info')} | {infos} |")
    known = sum(1 for v in violations if not counted(v))
    lines.extend(["", f"Known findings from the baseline, not counted: {known}"] if known else [])
    lines.extend(_judged(file_results))  # the files judged as another path (the identities design, ruling 2)
    lines.append("")
    # File details
    lines.append("## File Details\n")
    lines.extend(_details_lines(file_results, violations))
    # Refactoring suggestions
    if suggestions:
        lines.append("## Refactoring Suggestions\n")
        for s in suggestions:
            lines.append(visible(f"- **{s['type']}**: {s['suggestion']}"))
        # The notes the size suggestions carry (config_not_read), once each beneath them (the lead's Q5)
        carried = list(dict.fromkeys(note for s in suggestions for note in s.get("skipped_checks") or ()))
        lines.extend(visible(f"- Skipped: {note}") for note in carried)
        lines.append("")
    return "\n".join(lines)


def _report_totals(scan_result, file_results, violations, suggestions, dep_report):
    """report's own keys (its summary's totals, the suggestions) and the fields its summary holds from the start (the
    project findings, the languages and sub-projects), each as JSON gives it back (the report was written and read
    once before these keys were added)"""
    verdict = _report_verdict(file_results)
    totals = {
        "total_files": files_total(scan_result),
        "total_functions": function_count(scan_result),
        "total_violations": len(violations),
        "total_cycles": dep_report.get("total_cycles", 0),
        "go_ahead": verdict["go_ahead"],
        "failed_files": verdict["failed_files"],
        "max_risk_score": verdict["max_risk_score"],
    }
    computed: Dict = {}
    if verdict["projects"]:
        computed["project_findings"] = verdict["project_findings"]
    if _several_languages(scan_result):
        # With several project languages: the files per language and the sub-projects per family
        computed["languages"] = dict(scan_result.get("languages") or {})
        computed["subprojects"] = {family: len(entries) for family, entries in _subproject_roots(scan_result).items()}
    as_json = lambda value: json.loads(json_output(value))  # noqa: E731
    return ({"summary": as_json(totals), "suggestions": as_json(suggestions)},
            {key: as_json(value) for key, value in computed.items()})


def _generate_json_report(scan_result, file_results, violations, suggestions, dep_report):
    """The JSON report of the results without its verdict: the summary's totals, the files, the violations and the
    suggestions"""
    return _report_json(scan_result, file_results, violations, suggestions, dep_report)


def _details_lines(file_results, violations) -> list:
    """The lines of the Markdown report's File Details: each file with findings, by risk; the rules file's finding once,
    first, with the number of files (cli_rules_fold), the files then with their own findings only"""
    from headrace.cli_rules_fold import FAMILY_HEADING, HEADING, fold_of, own_violations
    from headrace.config_second_opinion import for_person  # a second opinion's text shown as text
    from headrace.core_second_opinion import origin_tag  # the tag of a finding of a second opinion
    folded = fold_of(file_results)
    lines = []
    for group in folded:
        lines += [f"### {visible(group.words(HEADING, FAMILY_HEADING))}\n",
                  visible(f"- ❌ {tagged(group.finding)}{group.finding.message}"), ""]
    for file_result in sorted(file_results, key=lambda x: -x["risk_score"]):
        shown = own_violations(file_result["violations"]) if folded else file_result["violations"]
        if shown:
            status = _verdict_label(file_result.get("go_ahead", True))
            lines.append(f"### {visible(file_result['file'])} (risk score {file_result['risk_score']}/100, {status})\n")
            for v in by_severity(shown):
                icon = "❌" if v.severity == "error" else "⚠️" if v.severity == "warning" else "ℹ️"
                lines.append(for_person(f"- {icon} {origin_tag(v)}{tagged(v)}", v, "message", visible, rule_tail(v)))
            lines.append("")
    return lines


def _verdict_text(file_results, path: Optional[str] = None, reason: str = "", single: bool = False, links=(),
                  directories=()) -> str:
    """The verdict of report: the files that do not pass and the project findings; the files no check ran for counted
    apart from the checked ones (ruling RV3); with path (the report's target as given), when no file was checked and
    nothing was found, cli_not_checked.nothing_checked with reason (or the reason the files share), or for a single
    file (single) its own not-checked summary; links: the symbolic links the scan did not enter under path, counted
    and named as check counts and names them (AZ14-2); directories: those a file switched off under path, counted
    apart in check's words (core_not_checked.not_checked_apart; design K5, line L1)"""
    from headrace.cli_not_checked import (checked_files_pass, common_reason, listed_name, no_file_checked,
                                        not_checked_counts, nothing_checked)
    from headrace.core_not_checked import among_failing, failing_not_checked, links_reason, not_checked_apart
    verdict = _report_verdict(file_results)
    sources = [r for r in file_results if not r.get("project")]
    counts = not_checked_counts(sources, links)
    checked, apart = len(sources) - counts["total"] + len(links), not_checked_apart(counts, len(list(directories)))
    if path is not None and verdict["go_ahead"] and not checked and not verdict["projects"]:
        if single and sources and sources[0].get("summary"):
            return sources[0]["summary"]
        return nothing_checked(path, links_reason(reason or common_reason(sources), links))
    if verdict["go_ahead"] and path is not None and not checked:
        # Only project findings, which pass (follow-up tail T2): the files' sentence is the not-checked one
        sentence = no_file_checked(path, links_reason(reason or common_reason(sources), links))
        return f"✅ {sentence}; {apart}" if apart else f"✅ {sentence}"
    if verdict["go_ahead"]:
        return f"✅ {checked_files_pass(checked)}; {apart}" if apart else "✅ all files pass"
    parts = []
    if verdict["failed"]:
        from headrace.cli_rules_fold import fold_of, failing_words as folded_listing
        marked = [(r["file"], listed_name(r)) for r in sources if not r.get("go_ahead", True)]  # not checked so (A5)
        folded = fold_of(file_results)
        listing = folded_listing(folded, marked) if folded else _listing(name for _, name in marked)  # (the fold)
        parts.append(f"{_files_not_passing(verdict['failed_files'])}: {listing}")
    if verdict["projects"]:
        parts.append(f"{count_noun(verdict['project_findings'], 'project finding', plural='project findings')} ({_listing(verdict['projects'])})")
    if apart and failing_not_checked(sources):  # among the files that do not pass (the lead's L1)
        apart = among_failing(counts, verdict["failed_files"])
    return "❌ " + "; ".join(parts + ([apart] if apart else []))


def _html_escaped(value) -> str:
    """A name from the project as the HTML report shows it: as the text output shows it, escaped"""
    return html.escape(visible(value), quote=True)


def _html_project_paragraphs(scan_result, dep_report, esc, single=None) -> tuple:
    """The HTML overview's Files and Circular dependencies paragraphs of a directory report, each after a line break; a
    one-file report's File paragraph and no other (the lead's ruling S1)"""
    if single is not None:
        return _paragraphs([("File", single)], esc), ""
    return (f"\n    <p><strong>Files</strong>: {files_total(scan_result)}</p>",
            f"\n    <p><strong>Circular dependencies</strong>: {esc(dep_report.get('total_cycles', 0))}</p>")


def _paragraphs(pairs, esc) -> str:
    """The HTML overview's paragraphs of (label, words), each on a line of its own"""
    return "".join(f"\n    <p><strong>{esc(label)}</strong>: {esc(words)}</p>" for label, words in pairs)


def _generate_html_report(guard, scan_result, file_results, violations, suggestions, dep_report, verdict=None,
                          single=None, after_verdict=(), directory=None):
    """Generate the HTML report; verdict: the report's verdict (_verdict_text of file_results when None); single: the
    file of a one-file report (a File paragraph for the Files one, no Circular dependencies one: step 4, answer 9 B,
    ruling S1); after_verdict: _after_verdict's pairs; directory: the target after the Project path (ruling S2)"""
    from headrace.core_report import html_cycle_list
    esc = _html_escaped  # a name from the project as the text output shows it
    files, cycles = _html_project_paragraphs(scan_result, dep_report, esc, single)
    page = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Architecture Check Report</title>
    <style>
        body {{ font-family: sans-serif; max-width: 800px; margin: 0 auto; padding: 20px; }}
        .error {{ color: #d32f2f; }}
        .warning {{ color: #f57c00; }}
        .info {{ color: #1976d2; }}
        table {{ border-collapse: collapse; width: 100%; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background-color: #f5f5f5; }}
    </style>
</head>
<body>
    <h1>Architecture Check Report</h1>
    <p><strong>Project path</strong>: {esc(guard.project_path)}</p>{_paragraphs([("Directory", directory)] if directory else [], esc)}
    {_language_paragraph(guard, scan_result, esc)}{files}
    <p><strong>Total violations</strong>: {len(violations)}</p>{known_paragraph(violations)}{_judged_html(file_results, esc)}{cycles}
    <p><strong>Verdict</strong>: {esc(_verdict_text(file_results) if verdict is None else verdict)}</p>{_paragraphs(after_verdict, esc)}
{_subproject_table(scan_result, esc)}    
    <h2>Violations</h2>
    <table>
        <tr>
            <th>Type</th>
            <th>Severity</th>
            <th>Description</th>
            <th>File</th>
            <th>Line</th>
            <th>Rule</th>
        </tr>
"""
    page += _html_violation_rows(file_results, violations, esc)
    return page + "    </table>\n" + html_cycle_list(suggestions, esc) + "</body>\n</html>"


def _html_violation_rows(file_results, violations, esc) -> str:
    """The rows of the HTML report's violations table: the rules file's finding once, first, its File cell the number
    of files (cli_rules_fold)"""
    from headrace.cli_rules_fold import entries, fold_of
    first, others = entries(violations, fold_of(file_results))
    return "".join(_html_violation_row(v, esc, tag) for v, tag in first) + "".join(
        _html_violation_row(v, esc) for v in by_severity(others))


def _html_violation_row(v, esc, tag=None) -> str:
    """A row of the HTML report's violations table, its last cell the finding's rule (the designer's answer 2); tag: the
    words in the place of its file (the folded finding of the rules file, cli_rules_fold)"""
    from headrace.config_second_opinion import for_person  # a second opinion's text shown as text
    from headrace.core_second_opinion import kind_shown  # a finding's type, with the origin of a second opinion's
    return f"""        <tr>
            <td>{esc(kind_shown(v))}</td>
            <td class="{esc(v.severity)}">{esc(_severity_name(v.severity))}</td>
            <td>{for_person(tagged(v), v, 'message', esc)}</td>
            <td>{esc(tag or v.file)}</td>
            <td>{esc(v.line or '-')}</td>
            <td>{esc(rule_pair(v))}</td>
        </tr>
"""
