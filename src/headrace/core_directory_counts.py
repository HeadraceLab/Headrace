"""
Core directory counts - the counted summaries of headrace check <dir> beside those of core_directory_summary

The layer-rule violations per pair of layers (wish W8, rulings B1-B3): the JSON key layer_violations, added to the
summary that core_directory_summary.check_summary builds from the results as check shows them (after --severity).
The functions tree-sitter could not read (wish W11, rulings B4-B5): the notes of the files merged per check and
language into one counted note of the directory, and the JSON key unmeasured_functions. The source files no language
of the project reads (follow-up ruling S1): the JSON key unread_sources.

Moved out of the command line (cli_check_counts and cli_report, which re-export every name) with the directory
result, so that the MCP tools may use it as well (stream dir-move of 2026-11-29). The summary holds data only: the
lines each output format adds are written from it by cli_check_summary.summary_lines.
"""
from typing import Dict, Iterable, List, Tuple

from headrace.baseline import counted
from headrace.checkers.layer_pair import layer_pair
from headrace.skip_notes import Unmeasured, UnreadNote
from headrace.utils import count_noun


def layer_violations(file_results: Iterable) -> Dict:
    """{"total": n, "by_pair": [{"source": "views", "target": "repos", "count": 3}, ...]} of the layer-rule findings
    of file_results that count (a finding the baseline knows does not), by count, then source, then target, each pair
    an object so that no layer name can make it ambiguous (rework RW5); empty when there is none"""
    counts: Dict[Tuple[str, str], int] = {}
    for result in file_results:
        for violation in result.violations:
            pair = layer_pair(violation)
            if pair is not None and counted(violation):
                counts[pair] = counts.get(pair, 0) + 1
    if not counts:
        return {}
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0][0], item[0][1]))
    return {"total": sum(counts.values()),
            "by_pair": [{"source": source, "target": target, "count": count} for (source, target), count in ordered]}


def add_counts(summary: Dict, **values) -> Dict:
    """The summary of a directory check with the values of fields computed apart (its JSON keys: the project findings,
    languages, sub-projects, layer violations, unmeasured functions, unread sources, files checked and not checked)
    added, held in the order of the layout cli.check.json:counts (core_result_layouts); a value of no field there is an
    error of the serialiser (UnnamedKey)"""
    from headrace.core_result_json import answer
    summary["json"] = answer("cli.check.json:counts", None, computed={**(summary.get("json") or {}), **values})
    return summary


def add_layer_violations(summary: Dict, file_results: Iterable) -> Dict:
    """The summary with the layer violations of file_results: the JSON key layer_violations, when there are any (the
    line of the text and the Markdown output is written from it, cli_check_summary.summary_lines)"""
    found = layer_violations(file_results)
    if found:
        add_counts(summary, layer_violations=found)
    return summary


# The directory's note of the functions tree-sitter could not read, per check and language label
UNREAD_FUNCTIONS_NOTE = "{check} for {label} (tree-sitter could not read {functions} in {files})"


def _unread_notes(result) -> List[UnreadNote]:
    return [note for note in (getattr(result, "skipped_checks", None) or []) if isinstance(note, UnreadNote)]


def counted_unread_notes(file_results: Iterable, notes: List[str]) -> List[str]:
    """notes (the directory's notes, each once) with the notes of unreadable functions merged per check and language
    label into one counted note at the place of the first, for example "function length for PHP (tree-sitter could
    not read 3 functions in 2 files)", the numbers summed over the notes of file_results"""
    totals: Dict[Tuple[str, str], List[int]] = {}
    for result in file_results:
        for note in _unread_notes(result):
            entry = totals.setdefault((note.check, note.label), [0, 0])
            entry[0] += note.count
            entry[1] += 1
    from headrace.core_language_notes import KindsUnreadNote
    from headrace.skip_notes import UnreadKindsNote
    # The checks and labels whose kinds a file does not name, said in its note of unread functions: the directory's
    # note of the kinds (core_language_notes.counted_language_notes) is folded at the place marked after the count
    joined = {(note.check, note.label) for result in file_results for note in _unread_notes(result)
              if isinstance(note, UnreadKindsNote)}
    merged = []
    for note in notes:
        if not isinstance(note, UnreadNote):
            merged.append(note)
        elif (note.check, note.label) in totals:
            functions, files = totals.pop((note.check, note.label))
            merged.append(Unmeasured(UNREAD_FUNCTIONS_NOTE.format(
                check=note.check, label=note.label, functions=count_noun(functions, "function"),
                files=count_noun(files, "file"))))
            if (note.check, note.label) in joined:
                merged.append(KindsUnreadNote(str(note), note.check, note.label))
    return merged


def unmeasured_functions(file_results: Iterable) -> Dict:
    """{"total": 3, "files": 2, "by_language": {"PHP": 3}} of the functions tree-sitter could not read in the files of
    file_results, each function counted once (the function length and the duplicate bodies notes of a file speak of
    the same functions), languages by count and then by label; empty when there is none"""
    by_language: Dict[str, int] = {}
    files = 0
    for result in file_results:
        counts: Dict[str, int] = {}
        for note in _unread_notes(result):
            counts[note.label] = max(counts.get(note.label, 0), note.count)
        files += 1 if counts else 0
        for label, count in counts.items():
            by_language[label] = by_language.get(label, 0) + count
    if not by_language:
        return {}
    ordered = dict(sorted(by_language.items(), key=lambda item: (-item[1], item[0])))
    return {"total": sum(ordered.values()), "files": files, "by_language": ordered}


def add_unmeasured_functions(summary: Dict, file_results: Iterable) -> Dict:
    """The summary with the JSON key unmeasured_functions, when tree-sitter could not read a function of the files"""
    found = unmeasured_functions(file_results)
    if found:
        add_counts(summary, unmeasured_functions=found)
    return summary


def add_unread_sources(summary: Dict, unread: List[str]) -> Dict:
    """The summary of a directory check (core_directory_summary.check_summary) with the source files under the
    directory no language of the project reads (follow-up ruling S1): unread, from which the line of the text and the
    Markdown output is written when there are any (S1b, cli_check_summary.summary_lines), and the unread_sources key
    of the JSON output always"""
    from headrace.source_extensions import unread_sources
    summary["unread"] = unread
    add_counts(summary, unread_sources=unread_sources(unread))
    return summary


def add_directories(summary: Dict, reasons: List) -> Dict:
    """The summary of a directory check with the directories under it that a file switched off (design K5, line L1;
    Headrace.directories_not_entered: result_notes.Cut of cause role, covers the directory, source the file):
    directories, from which the lines of the text and the Markdown output and the verdict's count are written (never
    a count of the files not checked), and the JSON key directories_not_entered when there are any, one object per
    directory: path, by (the file), rule and note (its line, as visible writes it)"""
    from headrace.visible import visible
    summary["directories"] = list(reasons)
    if reasons:
        add_counts(summary, directories_not_entered=[
            {"path": reason.covers, "by": reason.source, "rule": reason.rule, "note": visible(reason.note())}
            for reason in reasons])
    return summary


def add_links(summary: Dict, links: List) -> Dict:
    """The summary of a directory check with the symbolic links under the directory the scan did not enter (queue row
    AZ14-2, source_links.LinkNotEntered): links, from which the line of the text and the Markdown output is written
    and the counts of the files not checked take the kind symlink (add_not_checked), and the JSON key
    links_not_entered when there are any"""
    summary["links"] = list(links)
    if links:
        add_counts(summary, links_not_entered=[link.as_json() for link in links])
    return summary
