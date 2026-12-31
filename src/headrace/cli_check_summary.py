"""
CLI check summary - the lines the text and the Markdown output of headrace check <dir> add beside the results of the
files, written from the directory's summary, and pre-commit's lines before its closing line

The summary and the directory's result moved below both front ends to core_directory_summary and core_directory
(stream dir-move of 2026-11-29), where the MCP tools may use them as well; the summary holds data only, and
summary_lines writes from it the lines each output format adds: the counts of the files checked and not checked, the
project findings (end-to-end campaign 1, P-017), with several project languages the languages of the files the check
read (P-015, final check K2), the layer violations per pair, the source files no language reads and the baseline's
update hint. Every name moved is re-exported here.
"""
from typing import Dict, Optional

from headrace.visible import verb_for, visible
from headrace.cli_check_counts import layer_violations_line
from headrace.core_not_checked import checked_files_pass, directories_line, not_checked_line
from headrace.source_links import links_line, switched_off_lines
from headrace.core_directory_summary import (MISSING_FILE, NO_LAYER_NAMES, _shown, check_summary,  # noqa: F401  (moved)
                                           _languages, source_results, no_layer_note, directory_skips,
                                           counted_unclosed_notes, report_skips, directory_reason, add_not_checked)
from headrace.core_directory import (combine_results, shown_results, directory_result, shown_result,  # noqa: F401
                                   add_vanished_fixed, _gone, vanished_fixed, apply_neighbour_rule, add_update_hint)

PROJECT_FINDINGS_LINE = "Project findings ({count}): {files}"
LANGUAGES_LINE = "Languages: {languages}; sub-projects: {subprojects}"


def summary_lines(summary: Dict, go_ahead: bool) -> Dict:
    """The summary of a directory check (core_directory.directory_result) with the lines of the text output (text)
    and of the Markdown output (markdown) written from its data, in this order: when files were not checked, "1
    checked file passes" (when the check passes, go_ahead) and "2 files not checked (exempt 1, ...)", the second alone
    when nothing was checked (ruling RV2); the symbolic links the scan did not enter (AZ14-2); the project findings; the languages line; the layer violations per pair;
    the source files no language of the project reads (S1b); the baseline's update hint"""
    from headrace.baseline import UPDATE_HINT
    from headrace.source_extensions import unread_line
    from headrace.utils import count_noun
    text, markdown, counts = [], [], summary["json"]
    directories = summary.get("directories") or []  # those a file switched off, counted apart (design K5, line L1)
    if counts["files_not_checked"]["total"] or directories:
        lines = ([checked_files_pass(counts["files_checked"])] if counts["files_checked"] and go_ahead else []) + (
            [not_checked_line(counts["files_not_checked"])] if counts["files_not_checked"]["total"] else []) + (
            [directories_line(len(directories))] if directories else [])
        text, markdown = list(lines), [line + "\n" for line in lines]
    line = links_line(summary.get("links") or [])  # the links the scan did not enter, named (AZ14-2)
    if line:
        text.append(line)
        markdown.append(visible(line) + "\n")
    for line in switched_off_lines(summary.get("directories") or []):  # each directory a file switched off (K5, L1)
        text.append(visible(line))
        markdown.append(visible(line) + "\n")
    if summary["projects"]:
        listed, count = summary["projects"], summary["project_findings"]
        text.append(PROJECT_FINDINGS_LINE.format(count=count, files=", ".join(listed)))
        markdown += [f"## Project findings ({count})\n"] + [f"- {visible(item)}" for item in listed] + [""]
    line = _languages_line(summary.get("languages_line"))
    if line:
        text.append(line)
        markdown.append(visible(line.replace("Languages:", "**Languages**:", 1)) + "\n")
    line = layer_violations_line(counts.get("layer_violations"))
    if line:
        text.append(line)
        markdown.append(visible(line.replace("Layer violations by pair:", "**Layer violations by pair**:", 1)) + "\n")
    line = unread_line(summary.get("unread") or [])
    if line:
        text.append(line)
        markdown.append(line + "\n")
    if summary.get("update_hint"):
        gone, fresh = summary["update_hint"]
        line = UPDATE_HINT.format(gone=f"{count_noun(gone, 'file')} with entries", exist=verb_for(gone, "exists"),
                                  fresh=count_noun(fresh, "file"), have=verb_for(fresh, "has"))
        text.append(line)
        markdown.append(line)
    summary["text"], summary["markdown"] = text, markdown
    return summary


def _languages_line(found: Optional[Dict]) -> str:
    """The languages line of the summary's languages_line (core_directory_summary._languages): the languages, the
    primary and the detected ones marked, then the sub-projects that hold the checked files; "" without it"""
    from headrace.cli_report_languages import marked
    if not found:
        return ""
    named = ", ".join(f"{family} {entry.get('root', '')}" for family, entries in found["roots"].items()
                      for entry in entries)
    marks = {"language_marks": found["marks"]}
    line = LANGUAGES_LINE.format(languages=", ".join(marked(name, found["primary"], marks) for name in found["names"]),
                                 subprojects=named)
    return line if named else line.split("; sub-projects: ")[0]


def print_pre_commit_tail(guard, results, extra=()) -> None:
    """pre-commit's lines before its closing line (design-target-result, the outputs for a person; the designer's
    answer 10 A): every note of the results merged as check <dir> merges them, one "Skipped: <note>" line each, but
    the two it prints on lines of their own (ruling G2), with extra, the notes no result holds, once; then the
    Thresholds lines as check <dir> prints them, and the files per mode of check <dir>'s analysis line (answer 7 A)"""
    from headrace.cli_check_output import print_skipped, thresholds_lines
    from headrace.core_analysis_mode import analysis_line
    from headrace.core_scope import SKIPPED_DIRECTORY_NOTE
    from headrace.source_walk import not_entered  # a directory not entered: its file's summary says it
    # The notes pre-commit prints on a line of their own before step 5 stay there, once (the lead's ruling G2): the
    # baseline that cannot be used or does not exist, and a file under a directory the scan skips
    apart = ("baseline (", SKIPPED_DIRECTORY_NOTE.split("{")[0])
    # and the line of the directory a file switched off, which the summary's line of the file says (one fact, one
    # line: the lead's ruling (b) of 2026-12-20), known by its record, never by its words
    said = {visible(record.note()) for item in results for record in getattr(item, "skips", None) or ()
            if not_entered(record)}
    notes = [note for note in directory_skips(results, change=True) if not str(note).startswith(apart) and str(note) not in said]
    print_skipped(notes + [note for note in extra if note not in notes])
    limits = thresholds_lines(guard.directory_thresholds(), ".")
    analysis = analysis_line([(item.file, getattr(item, "analysis_mode", None)) for item in results], counted=True)
    from headrace.core_second_opinion import ran_line  # the program a second opinion ran, once (design K9)
    ran = ran_line(results)
    limits += ([analysis] if analysis else []) + ([ran] if ran else [])
    if limits:
        print("\n" * (not (notes or extra)) + "\n".join(visible(line) for line in limits))


def report_check(guard, root, target, name: str, shown, checked, scan, unread, unreadable_dirs, single: bool) -> Dict:
    """The arguments of check --format json's answer for report's target (cli_check_output.json_parts), made by check's
    own functions: a file's shown result, or a directory's result and summary (core_directory.directory_result)
    over the files' shown results (shown_results), every finding shown"""
    from headrace.cli_check_output import _filter_violations, json_parts
    if single:
        return json_parts(shown[0], _filter_violations(shown[0].violations, "info"), None, unreadable_dirs, None)
    result, summary = directory_result(guard, root, target, target.relative_to(root).as_posix(), name, shown, checked,
                                       scan, unread)
    return json_parts(result, _filter_violations(result.violations, "info"), shown, unreadable_dirs, summary)
