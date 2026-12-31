"""
Core directory - the directory result of headrace check <dir>, built below both front ends

The call that checks the files of the listing (core_directory_listing) in one scan snapshot, with the r section's
project findings and the baseline's rule for unread neighbours (directory_results), and the directory's result with
its summary (directory_result, combine_results): go-ahead only if every file gets it, the highest risk, the
baseline's counts with the entries of deleted files, the files no check ran for counted apart.

Moved out of the command line (cli_commands, cli_check_summary, cli_r_findings and cli_report, which re-export every
name) so that the MCP tools may use it as well (stream dir-move of 2026-11-29). Nothing here prints, and nothing
writes a line of an output format: the command line warns and writes those lines from the result and its summary.
A guard is a Headrace (or, where a function says so, a CoreChecker); check --base's selection is duck-typed (select,
keeps, deleted), and its new cycles come in through directory_results' cycles.
"""
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from headrace.visible import verb_for
from headrace.config_keys import LEVELS
from headrace.core_directory_counts import add_directories, add_links, add_unread_sources
from headrace.core_directory_summary import add_not_checked, check_summary, directory_reason, directory_skips, \
    source_results
from headrace.core_not_checked import (among_failing, checked_files_pass, common_reason, directories_line,
                                     failing_not_checked,
                                     is_not_checked, links_reason, no_file_checked, not_checked_counts,
                                     not_checked_line, not_checked_refused, nothing_checked, outside_the_rules)
from headrace.result_notes import check_in_hand
from headrace.utils import count_noun

# The files of the r section's project requirements (r.require): their findings hold for the project, whatever the
# scope and the exemptions say of the file
REQUIREMENT_FILES = ("renv.lock", ".gitignore")
# The rank of each level, highest first (config_keys.LEVELS): error 3, warning 2, info 1
_RANKS = {level: len(LEVELS) - index for index, level in enumerate(LEVELS)}


def at_least(violations, severity: str) -> list:
    """The violations of severity or above, as check's --severity shows them (an unknown severity of a violation is
    below every level; an unknown or empty severity asked for is info); the command line's output filters with it too
    (cli_check_output._filter_violations is this function)"""
    floor = _RANKS.get(severity or "info", 1)
    return [v for v in violations if _RANKS.get(v.severity, 0) >= floor]


def _skipped_of(result) -> list:
    """The checks that did not run for a result (an empty list for result objects without the field)"""
    return list(getattr(result, "skipped_checks", None) or [])


def _all_files_pass(count: int) -> str:
    """no files to check, 1 file passes, all 3 files pass"""
    if count == 0:
        return "no files to check"
    return "1 file passes" if count == 1 else f"all {count} files pass"


def directory_results(guard, root: Path, directory: Path, rel: str, paths: List[str], severity: str = "info",
                      base=None, cycles=None, progress=None):
    """The call of check <dir>, inside guard.scan_snapshot(): (unread, the source files under rel no language of the
    project reads, S1; checked, the raw results of paths; the results as check shows them, shown_results, with the
    r section's project findings below directory, _with_project_findings). With base (check --base) only what it
    selects; cycles: a function of the checked results that gives them with the new cycles joined and the files
    those cycles name (cli_cycles.with_base_cycles), None for none; progress: called with (files checked, files to
    check) after each file (the MCP server's progress notifications), None for none"""
    unread = guard.unread_files(rel)  # read by no language (ruling S1)
    unread = base.select(unread) if base else unread
    # The result of a file no check reads is left out when --severity leaves it no finding (decisions Addendum 11, D4)
    checked, joined, found = joined_results(guard, root, directory, paths, cycles, progress)
    results = shown_results(guard, joined, {raw.file for raw in checked}, severity, base, found)
    return unread, checked, results


def joined_results(guard, root: Path, directory: Path, paths: List[str], cycles=None, progress=None):
    """The step of check <dir> and report <dir> that checks the files (checked, the raw results of paths, with the
    baseline's rule for unread neighbours and, with cycles, the new cycles of check --base joined: see
    directory_results), then joins the r section's project and artifact findings below directory, which no file check
    gives (joined); (checked, joined, the files the new cycles name); progress as directory_results takes it"""
    checked, seen = [], set()
    for done, path in enumerate(paths, 1):
        result = outside_the_rules(guard.check_file(path))  # a file outside the scope fails no gate (H1)
        if result.file not in seen:  # a link is checked as the file it leads to: one file, one entry (tail-5 item 2)
            seen.add(result.file)
            checked.append(result)
        if progress is not None:
            progress(done, len(paths))
    apply_neighbour_rule(guard, checked)  # ruling 6 (ii) of the identities: an unread neighbour's entries
    checked, found = cycles(checked) if cycles is not None else (checked, frozenset())
    from headrace.core_rules_file import unloaded_of_guard
    joined = _with_project_findings(guard, root, directory, checked)
    unloaded = unloaded_of_guard(guard)  # a directory with no file result fails by a result of the rules file's own
    joined = joined or ([guard.make_result(unloaded.path, [])] if unloaded is not None else [])
    return checked, joined, found


def combine_results(guard, name: str, file_results: List, check: Optional[Dict] = None, reason: str = "",
                    change: bool = False):
    """The directory result (_combined), with the numbers of its files by their second opinion where the rules name
    one (core_second_opinion.directory_field; the designer's answer 40); change: the files are those of a change (check
    --base), whose imports the line of a stated entry names (directory_skips)"""
    from headrace.core_second_opinion import directory_field
    result, field = _combined(guard, name, file_results, check, reason, change), directory_field(guard, file_results)
    if field is not None:
        result.second_opinion = field
    return result


def _combined(guard, name: str, file_results: List, check: Optional[Dict] = None, reason: str = "", change: bool = False):
    """Directory result (cli_commands re-exports combine_results as _combine_results): go-ahead only if every file gets the
    go-ahead; the risk score is the maximum over the files; the violations are those of all files. The summary counts
    the source files that were checked and, apart, those no check ran for with their kinds (ruling RV2), and names the
    project findings of check (check_summary) apart from them. When no file under name was checked and nothing was
    found, the result is not checked: its summary nothing_checked with reason (or the reason the files share), its
    risk level "not_checked", its go-ahead true. guard: a Headrace or a CoreChecker"""
    from headrace.baseline import known_tail, moved_files, total_counts
    from headrace.core import CheckResult, risk_level_of, severity_counts_text
    from headrace.skip_notes import NOT_CHECKED_LEVEL
    violations = [v for r in file_results for v in r.violations]
    go_ahead, risk = all(r.go_ahead for r in file_results), max((r.risk_score for r in file_results), default=0)
    sources = source_results(file_results, check)
    checked = [r for r in sources if not is_not_checked(r)]
    # Skipped checks of all files, each listed once in order of first appearance (per file in the JSON output); the
    # files that match no layer counted and named in one note (P-014)
    # The shared values, and the limits of each family whose rules set one (core_languages.directory_thresholds);
    # a stand-in guard may carry no rules
    shown = directory_thresholds(guard)
    result = CheckResult(file=name, risk_score=risk, go_ahead=go_ahead, skipped_checks=directory_skips(file_results, change=change),
                         thresholds=shown)
    from headrace.config_not_read import add_not_read_notes  # the directory's own, with no file too (config_not_read)
    from headrace.checkers.stated_imports import is_stated
    single = {record.line() for each in file_results for record in getattr(each, "skips", None) or () if is_stated(record)}
    add_not_read_notes(result.skipped_checks, (note for note in getattr(guard, "not_read_notes", ()) if note not in single))
    result.skips = directory_cuts(guard, file_results, change)
    links = (check or {}).get("links") or ()  # the links the scan did not enter under name (AZ14-2)
    if not checked and not violations and go_ahead:  # refused (a rule at threshold 0): the sentence below says why
        reason = links_reason(reason or common_reason(sources), links)
        result.summary, result.risk_level = nothing_checked(name, reason), NOT_CHECKED_LEVEL
        return result
    result.violations, result.risk_level = violations, risk_level_of(go_ahead, risk, guard.go_ahead_threshold)
    directories = (check or {}).get("directories") or ()  # the directories a file switched off (K5, line L1)
    verdict = _files_verdict(name, reason, sources, checked, result, guard.go_ahead_threshold, links, directories)
    projects = f"; {check['sentence']}" if check and check.get("sentence") else ""
    result.summary = f"{verdict}{projects}; {severity_counts_text(violations)}{known_tail(violations)}"
    counts = total_counts((r.__dict__.get("baseline") for r in file_results), moved_files(file_results))
    if counts is not None:
        result.baseline = counts  # with a usable baseline only (design ruling 6)
    return result


def directory_cuts(guard, file_results: Iterable, change: bool = False) -> List:
    """The records of the cuts a directory's result names: the union of its files' (each once, in the order they
    first appear), then those the guard names (the directory's own, as its not_read_notes add their notes; design K3,
    the lead's ruling of section 7 (3): each entry of files[] carries its own, the whole the union); but the records of the
    entries of import_roots and installed_names, which are one for each entry over all the files
    (checkers.stated_imports.joined_records; change: directory_skips)"""
    from headrace.checkers.stated_imports import is_stated, joined_records
    core = getattr(guard, "_checker", guard)
    found = dict.fromkeys(record for result in file_results for record in getattr(result, "skips", None) or ())
    found.update(dict.fromkeys(getattr(core, "named_cuts", None) or ()))
    return [record for record in found if not is_stated(record)] + joined_records(found, change)


def directory_thresholds(guard) -> Dict:
    """The thresholds of a directory's result: the shared values and the limits of each family whose rules set one
    (core_languages.directory_thresholds); a stand-in guard may carry no rules"""
    return guard.directory_thresholds() if hasattr(guard, "directory_thresholds") else dict(guard.thresholds)


def in_directory_form(guard, result, listed: List):
    """A copy of a file's result that stands for a directory's answer (check_project on a path it does not check as a
    directory; the lead's ruling L2), its fields typed by scope in a directory's form, their numbers over the files the
    answer lists (listed): the directory's thresholds, the moves of the baseline's counts, the second opinion's
    numbers"""
    import copy
    from headrace.baseline import moved_files
    from headrace.core_second_opinion import directory_field
    found = copy.copy(result)
    found.thresholds = directory_thresholds(guard)
    counts = found.__dict__.get("baseline")
    if isinstance(counts, dict) and "moved_from" in counts:
        moves = moved_files(listed)
        found.baseline = {**{key: value for key, value in counts.items() if key != "moved_from"},
                          **({"moved_from": dict(sorted(moves.items()))} if moves else {})}
    if "second_opinion" in found.__dict__:
        field = directory_field(guard, listed)
        if field is None:
            del found.second_opinion
        else:
            found.second_opinion = field
    return found


def _files_verdict(name: str, reason: str, sources: List, checked: List, result, threshold, links=(),
                   directories=()) -> str:
    """The verdict of combine_results' files (its summary before the project findings and the counts): result holds
    the go-ahead, the risk score and the risk level; links the symbolic links the scan did not enter (AZ14-2);
    directories those a file switched off, counted on their own ("1 directory not checked"; the lead's ruling on
    design K5, line L1), never among the files not checked"""
    go_ahead, risk = result.go_ahead, result.risk_score
    # The files that do not pass. While the rules file cannot be loaded every file carries its finding, those no check
    # ran for among them (rules-unloadable, the lead's L1): counted among the files. Otherwise the checked ones that do
    # not pass of the checked files, and those no check ran for apart with the ones a rule at threshold 0 refuses (A5)
    unloadable = failing_not_checked(sources)
    failed = sum(1 for r in (sources if unloadable else checked) if not r.go_ahead)
    unchecked = not_checked_line(not_checked_counts(sources, links))
    apart = f"; {unchecked}{not_checked_refused(sources, threshold)}" if unchecked else ""
    if directories:
        apart += f"; {directories_line(len(directories))}"
        unchecked = unchecked or apart
    if unloadable:  # the not-checked files among those that do not pass (the lead's L1; also when no file was
        # checked: the second look's L7 of rules-unloadable)
        verdict = f"❌ high risk (max {risk}/100): {count_noun(failed, 'file', 'does')} not " \
                  f"pass; {among_failing(not_checked_counts(sources), failed)}"
    elif not checked:  # only project findings: the files' sentence is the not-checked one (follow-up tail T2)
        sentence = no_file_checked(name, links_reason(reason or common_reason(sources), links)) + apart
        label = ("❌ high risk" if not go_ahead
                 else "⚠️ medium risk" if result.risk_level == "medium" else "✅ low risk")
        verdict = f"{label} (max {risk}/100): {sentence}"
    elif not go_ahead:
        files = (count_noun(len(checked), "checked file", plural="checked files") if unchecked
                 else count_noun(len(sources), "file"))
        verdict = f"❌ high risk (max {risk}/100): {failed} of {files} {verb_for(failed, 'does')} not pass{apart}"
    else:
        label = "⚠️ medium risk" if result.risk_level == "medium" else "✅ low risk"
        passing = checked_files_pass(len(checked)) + apart if unchecked else _all_files_pass(len(sources))
        verdict = f"{label} (max {risk}/100): {passing}"
    return verdict


def shown_results(guard, results, listed, severity: str = "info", base=None, cycles=()) -> List:
    """The results of check <dir>'s files as check shows them (shown_result): of each of results (the checked files'
    and the project findings' raw results) whose --severity leaves it a finding or which is a checked file (listed),
    with base (check --base) only a changed file's or one a new cycle runs through; report gives every finding"""
    found = []
    for raw in results:
        shown = at_least(raw.violations, severity)
        if (shown or raw.file in listed) and (base is None or base.keeps(raw.file) or raw.file in cycles):
            found.append(shown_result(guard, raw, shown))
    return found


def directory_result(guard, root, directory, rel: str, name: str, file_results: List, checked: List, scan, unread,
                     base=None):
    """(result, summary) of check <dir> (cli_commands._check_directory, and report <dir> for its result's fields):
    the summary of the files' results (check_summary with the unread sources), the directory's result
    (combine_results) with the entries of the deleted files, the update hint and the count of the files no check ran
    for; rel: the target as a project-relative path (whose deleted files' entries count); checked: the checked files'
    raw results (a moved file's taken path); base (check --base) for the files deleted since its revision"""
    from headrace.baseline import moved_files
    summary = add_unread_sources(check_summary(root, file_results, {raw.file for raw in checked}, scan), unread)
    add_links(summary, guard.links_not_entered(rel) if hasattr(guard, "links_not_entered") else [])
    # the directories a file switched off (design K5, line L1): named and counted apart, never among the files
    add_directories(summary, guard.directories_not_entered(rel) if hasattr(guard, "directories_not_entered") else [])
    result = combine_results(guard, name, file_results, summary, directory_reason(guard, root, directory), base is not None)
    # The entries of deleted files (with --base, of the files deleted since the revision: the deletion is a change),
    # but those of a path a moved file took (the identities design, rule 2.2)
    taken = set(moved_files(checked).values())
    add_vanished_fixed(guard, result, rel, only=base.deleted if base else None, taken=taken)
    add_update_hint(guard, summary, file_results, rel, taken)
    # The checked files and those no check ran for, counted apart (ruling RV2)
    add_not_checked(summary, source_results(file_results, summary))
    return result, summary


def shown_result(guard, raw, shown: List):
    """The result of a file as check shows it (cli_commands re-exports it as _shown_result): rebuilt for the
    violations --severity shows (shown); when it shows them all, with the result's own summary ("⏭️ not checked, ..."
    when no check ran) and risk level ("not_checked" then, ruling RV5), and its thresholds (a file's own under
    size.overrides); the findings keep the baseline marks make_result gave them (design ruling 4)"""
    from headrace.baseline import recount
    with check_in_hand():  # made again outside the file's check: its own notes are in raw, no other file's (ruling A)
        result = guard.make_result(raw.file, shown, skipped_checks=_skipped_of(raw), match_baseline=False)
    if "baseline" in raw.__dict__:
        result.baseline = {"file": raw.baseline["file"],
                           **recount(shown, raw.baseline["fixed"], raw.baseline.get("moved_from"))}
    if raw.thresholds:
        result.thresholds = dict(raw.thresholds)
    if len(shown) == len(raw.violations):
        result.summary, result.risk_level = raw.summary, raw.risk_level
        if not shown:  # an entry outside the scope keeps the pass outside_the_rules gave it
            result.go_ahead, result.block_reason = raw.go_ahead, raw.block_reason
    result.analysis_mode = getattr(raw, "analysis_mode", None)  # how the check read the file (step 5b)
    result.skips = list(getattr(raw, "skips", None) or ())  # the records of its notes' cuts, as raw names them
    if "second_opinion" in raw.__dict__:  # the second opinion of the check, whatever --severity shows of it
        result.second_opinion = dict(raw.second_opinion)
    return result


def add_vanished_fixed(guard, result, target: str, only=None, taken=()) -> None:
    """A directory check's baseline counts with the entries of the files under target (project-relative, "." for the
    root) that no longer exist: none of their findings occurs, so they are fixed (design ruling 3); only: of these
    files alone (check --base: the files deleted since the revision); taken: the paths a moved file was judged as,
    whose entries are not fixed (the identities design, rule 2.2)"""
    counts = result.__dict__.get("baseline")
    if counts is not None:
        counts["fixed"] += vanished_fixed(guard, target, only, taken)


def _gone(guard, target: str, only=None, taken=()) -> List[str]:
    """The files with entries under target (project-relative, "." for the root) that no longer exist, of only when it
    is given, but those a moved file took; [] without a usable baseline"""
    import os
    state = getattr(guard, "_checker", guard).baseline_state()
    if state is None or state[1] is None:
        return []
    root = os.fspath(getattr(guard, "project_path"))
    return [file for file in state[1].files
            if (target == "." or file == target or file.startswith(target + "/")) and file not in taken
            and (only is None or file in only) and gone_from(root, file)]


def gone_from(root, rel: str) -> bool:
    """Whether a file a baseline names is gone (unsearchable.presence: a file that cannot be told is not gone)"""
    import os
    from .unsearchable import ABSENT, presence
    return presence(os.path.join(root, *rel.split("/")), root).answer == ABSENT


def vanished_fixed(guard, target: str, only=None, taken=()) -> int:
    """The baseline entries of the files under target (project-relative, "." for the root) that no longer exist (0
    without a usable baseline), of the files in only when it is given, none of a path in taken; report counts them
    as check does (rework B3-7)"""
    state = getattr(guard, "_checker", guard).baseline_state()
    return sum(len(entries) for file in _gone(guard, target, only, taken)
               for entries in state[1].by_file[file].values())


def apply_neighbour_rule(guard, results: Iterable) -> None:
    """Ruling 6 (ii) of the identities design, rule 2.3 in the directory check: a fully checked result counts none
    of its fixed entries of the kinds that exist by what other files hold (duplicate names and bodies, R's implicit
    globals) while a result of the same language family was not fully checked; a single-file check cannot know its
    neighbours and counts them. The counts of the results are lowered in place"""
    from headrace.baseline import fixed_across_files, fully_read
    from headrace.languages import language_family
    checker = getattr(guard, "_checker", guard)
    state = checker.baseline_state()
    if state is None or state[1] is None:
        return
    results = list(results)

    def family(result):
        language = checker.language_of(result.file)
        return language_family(language) if language else None
    broken = {family(r) for r in results if not fully_read(r.violations, r.skipped_checks)} - {None}
    for result in results:
        counts = result.__dict__.get("baseline")
        if counts and counts.get("fixed") and family(result) in broken \
                and fully_read(result.violations, result.skipped_checks):
            held = fixed_across_files(state[1], counts.get("moved_from", result.file), result.violations,
                                      checker.partly_exempt(result.file))
            counts["fixed"] = max(0, counts["fixed"] - held)


def add_update_hint(guard, summary: Optional[Dict], file_results: Iterable, target: str, taken=()) -> None:
    """Where entries of files that no longer exist (not taken by a moved file) stand beside new findings of files
    without entries, the summary's update_hint: (the number of those files with entries, the number of the files
    with new findings), from which the line of baseline.UPDATE_HINT is written (cli_check_summary.summary_lines)"""
    state = getattr(guard, "_checker", guard).baseline_state()
    if summary is None or state is None or state[1] is None:
        return
    gone = _gone(guard, target, None, taken)
    fresh = [r.file for r in file_results if r.file not in state[1].by_file
             and (r.__dict__.get("baseline") or {}).get("new")]
    if gone and fresh:
        summary["update_hint"] = (len(gone), len(fresh))


def _with_project_findings(guard, root: Path, target: Path, results: List) -> List:
    """results (one per file) with the r section's findings that no file check gives (design 9): the project findings
    and the misplaced artifacts below target, each joined to its file's result or added as a result of its own; a
    finding on a file the checks leave out (Headrace.left_out: scope, .gitignore, exemptions, ignore_patterns) is
    dropped, the project requirements on REQUIREMENT_FILES aside (decisions Addendum 11, D1)"""
    if "r" not in guard.languages:
        return results
    from headrace.checkers.r_structure import artifact_findings, project_findings
    index, under = guard.gitignore_index, target.relative_to(root).as_posix()
    by_file: dict = {}
    rules = guard.rules_for_language("r")  # the R family's effective rules (languages.r over the shared r section)
    for v in project_findings(guard.project_map, rules, root, index) + artifact_findings(root, rules, index):
        if v.file not in REQUIREMENT_FILES and guard.left_out(v.file):
            continue
        if under == "." or v.file == under or v.file.startswith(under + "/"):
            by_file.setdefault(v.file, []).append(v)
    from headrace.core_second_opinion import carried  # the opinion of the file's check stays with its result
    with check_in_hand():  # made again outside each file's check: no other file's notes (ruling A, condition 1)
        joined = [carried(guard, guard.make_result(r.file, r.violations + by_file.pop(r.file),
                                                   skipped_checks=_skipped_of(r)), r)
                  if r.file in by_file else r for r in results]
        return joined + [guard.make_result(file, found) for file, found in by_file.items()]
