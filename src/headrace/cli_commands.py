"""
CLI Commands - the command-line command implementations

Split out of cli.py: check (check a project or a file), pre-commit (pre-commit check), report (generate a report),
init (create the rules file and the enforcement layer configuration) and rules check (lint them).
"""

import os
import sys
from functools import partial
from pathlib import Path
from typing import Iterable, List, Optional

from headrace.safe_io import path_exists, path_is_dir
from headrace.unsearchable import access_line, gone_sentence, untold_line
from headrace.guard import Headrace
from headrace.guard_checks import judge_files_of_a_change
from headrace.core import (CheckResult, Violation, block_reason, risk_level_of,  # noqa: F401
                         severity_counts_text)
from headrace.core import SEVERITY_NAMES  # noqa: F401  (still offered by cli_commands)
from headrace.checkers.base import is_code_file
from headrace.checkers.package_names import IndexSource, staged_names
from headrace.checkers.base import glob_match, ignore_pattern_matches, path_in_scope, split_patterns  # noqa: F401  (still offered by cli_commands)
from headrace.scanner import function_count  # noqa: F401  (still offered by cli_commands)
from headrace.source_walk import walk_source_files  # noqa: F401  (still offered by cli_commands)
# The listing of directory mode, moved with the directory result below both front ends (stream dir-move) and
# re-exported here
from headrace.core_directory_listing import (_code_files_under, _listing_index, _is_checked_file,  # noqa: F401
                                           directory_listing, unreadable_names)
from headrace.core_directory import directory_results, joined_results
from headrace.core_second_opinion import by_option
from headrace.core_rules_file import unloaded_of_guard
from headrace.cli_rules_fold import fold_of, group_first, failing_words as folded_listing, own_violations
from headrace.utils import count_noun, error_reason
from headrace.visible import verb_for, visible
from headrace.baseline import counted, judged_lines, moved_files
from headrace.project_place import named_place
from headrace.config_files import shared_file_path
from headrace.project_roots import (ROOT_MARKERS, PROJECT_MARKERS,  # noqa: F401  (re-exported: moved to project_roots)
                            FAMILY_ROOT_MARKERS, _EXACT_FAMILY_MARKERS, _GLOB_FAMILY_SUFFIXES, _marked, _is_dir,
                            _has_glob_marker, _has_strong_marker, _has_family_marker, _marked_root, _unmarked_root,
                            _find_project_root, _project_root_noted, _note_unmarked_root,
                            BY_GIT_TOP, BY_MARKER)
from headrace.cli_report import (SEVERITY_ORDER, _severity_name, _listing,  # noqa: F401  (re-exported: moved to cli_report)
                         _files_not_passing, _all_files_pass, _skipped, _filter_violations, _report_verdict,
                         _generate_report, write_output, _output_report, _output_result, NO_VIOLATIONS, _verdict_label,
                         _level, _output_json, _thresholds, _thresholds_line, _blocked_files, _output_markdown,
                         _md_cell, _output_text, _generate_markdown_report, _generate_json_report, _verdict_text,
                         _generate_html_report, _print_file_violations)
from headrace.cli_report import print_pass_line, report_limits
from headrace.core_report import names_file
from headrace.core_result_json import answer
from headrace.cli_rules import (RULES_YAML, ENFORCEMENT_JSON,  # noqa: F401  (re-exported: moved to cli_rules)
                        RULES_YAML_HEADER, INIT_NEXT_STEPS, _init_rules_text, _init_enforcement_text, init_project,
                        RULES_TOP_LEVEL_KEYS, _rules_section_keys, CONTENT_KEYS, LAYER_ENTRY_KEYS, CUSTOM_PATTERN_KEYS,
                        ENFORCEMENT_TOP_LEVEL_KEYS, _captured_warnings, _shown_path, _read_mapping, _parse_yaml,
                        _lint_top_level, _lint_section_keys, _lint_layers, COMMA_IN_LIST_ITEM, GITIGNORE_EXEMPTION_HINT,
                        GITIGNORE_OFF_INFO, _lint_scope, _lint_ignore_patterns, _lint_naming_styles, _lint_ignore,
                        lint_rules, show_trend, rules_check)
from headrace.cli_not_checked import (SKIPPED_DIRECTORY_KIND, is_not_checked, not_checked_marked, not_checked_kind,
                                    pre_commit_passed, refusal_reason)
from headrace.cli_check_summary import (add_not_checked, check_summary, directory_reason, directory_skips,  # noqa: F401
                                      add_update_hint, add_vanished_fixed, apply_neighbour_rule, source_results,
                                      vanished_fixed, shown_result as _shown_result,
                                      combine_results as _combine_results, report_skips,  # moved (RV2), AZL-20
                                      print_pre_commit_tail, directory_result, report_check, shown_results,
                                      summary_lines)
# The git calls of pre-commit and check --base, moved to cli_git and re-exported here
from headrace.cli_git import (CHANGED_FILES, GIT_CANNOT_START, GIT_CHANGED_FILES_ARGS, GIT_NOT_FOUND,  # noqa: F401
                            UNMERGED_FILES,
                            REGULAR_FILE_MODES, STAGED_CONTENT, _get_git_changed_files, _git_toplevel,
                            _read_staged_blobs, _staged_entries, asked_or_refused, git_seconds, list_cap, only_deleted,
                            say_names_not_given, unmerged_files)
from headrace.cli_base import (_gone_from_worktree, add_base, base_selection, file_summary, no_changed_file,
                               unchanged_file)
from headrace.cli_r_findings import (REQUIREMENT_FILES, _with_project_findings,  # noqa: F401  (re-exported: moved)
                                   check_other_staged_paths)
from headrace.cli_cycles import (NO_COMMIT_NOTE, can_hold_cycles, commit_findings, joined, leave_out_files_of_no_side, note_cut_edges,
                                 note_no_commit, note_the_rest, own_result, place_not_run, place_unread, warn_cut_edges, with_base_cycles)


def _exit_code(result) -> int:
    """The exit code matches go_ahead (contract C4): 0 on go-ahead, otherwise 1"""
    return 0 if result.go_ahead else 1


def missing_path_line(path_arg: str) -> Optional[str]:
    """The command line's error line, as a person reads it (visible), for a path a person names that is not there or
    whose contents cannot be told (unsearchable.untold_line); None when it is there. The one writer of "path does not
    exist" (TX-1). A name the file system refuses raises OSError or ValueError (the caller answers with access_line)"""
    untold = untold_line(path_arg)
    if untold or not path_exists(Path(path_arg)):
        return visible(untold or f"error: path does not exist: {path_arg}")
    return None


def _resolve_target(path_arg: str, config_path: Optional[str] = None):
    """CLI path argument -> (project root, absolute target path). If the path does not exist or cannot be accessed
    (file name too long, no permission, etc.), print an error and return None. A directory must be listable
    (otherwise directory mode would silently check 0 files). config_path: the rules file named by --config, so that
    the note of the root asks which rules file is in use (project_roots._project_root_noted)."""
    path = Path(path_arg)
    try:
        missing = missing_path_line(path_arg)
        if missing:
            print(missing, file=sys.stderr)
            return None
        target = named_place(path)  # a link at the file stands under its own name (N-99)
        if path_is_dir(target):
            with os.scandir(target):
                pass
        else:
            target.stat()
    except (OSError, ValueError) as e:
        print(visible(access_line(path_arg, error_reason(e))), file=sys.stderr)
        return None
    return _project_root_noted(target, partial(shared_file_path, config_path)), target


def _project_dir(path_arg: str) -> Optional[Path]:
    """Project directory argument: if it does not exist, whether it is there cannot be told (unsearchable.untold_line),
    it is not a directory or cannot be listed, print an error and return None (the caller then exits with code 2).
    Moved here from cli.py (TX-1, round 2), beside _resolve_target: both answer a path a person names"""
    path = Path(path_arg)
    try:
        missing = missing_path_line(path_arg)
        if missing:
            print(missing, file=sys.stderr)
            return None
        if not path_is_dir(path):
            print(visible(f"error: not a directory: {path_arg}"), file=sys.stderr)
            return None
        with os.scandir(path):
            pass
    except (OSError, ValueError) as e:
        print(visible(access_line(path_arg, error_reason(e) if isinstance(e, OSError) else str(e))), file=sys.stderr)
        return None
    return path


def _warn_unreadable(unreadable) -> List[str]:
    """Unreadable subdirectories: print one warning line per directory to stderr (the files in it were not
    checked) and return the list of directories"""
    for directory, reason in unreadable:
        print(visible(f"warning: cannot read directory {directory} ({reason}), the files in it were not checked"),
              file=sys.stderr)
    return unreadable_names(unreadable)


def _warn_no_code_files(path_arg: str, paths: List[str], guard=None) -> None:
    """Directory mode found no code file under the directory, or (with guard) only files the scope of the rules file
    leaves out: say so on stderr, so that a run that checked nothing is not mistaken for a clean result"""
    if not paths:
        print(visible(f"warning: no code files found under {path_arg}, nothing was checked"), file=sys.stderr)
    elif guard is not None and not any(guard.in_scope(path) for path in paths):
        print(visible(f"warning: every code file under {path_arg} is outside the scope of the rules file, nothing was "
                      "checked (headrace rules check tells more)"), file=sys.stderr)


def cmd_check(args):
    """Execute check command"""
    resolved = _resolve_target(args.path, args.config)
    if resolved is None:
        return 2
    root, target = resolved
    # Rules are always read from the project root, and the cache is only written there too
    guard = Headrace(str(root), config_path=args.config, language=args.language, root_taken_from=BY_MARKER,
                   baseline=not getattr(args, "no_baseline", False))
    by_option(guard, args, str(args.path))  # --external-commands: the host's consent (answer 40)
    severity = getattr(args, "severity", "info")
    unreadable_dirs, summary, base = [], None, None
    if isinstance(getattr(args, "base", None), str):  # the files that differ from a git revision (cli_base)
        base = base_selection(args.base, root, target, str(args.path), _is_dir(target))
        if base is None:
            return 2
        judge_files_of_a_change(guard)  # both forms below check files of the selection alone
    if not _is_dir(target) and (base is None or base.keeps(base.target)):
        # Regular files are checked as usual. Paths that are neither a directory nor a regular file (named
        # pipes, devices, etc.) also take the single-file path, where check_file reports "not a file" and
        # withholds the go-ahead (they must not be listed as a directory and then pass with 0 files)
        raw = guard.check_file(target.relative_to(root).as_posix())
        if base:
            from headrace.checkers.stated_imports import name_each
            raw = with_base_cycles(guard, root, raw.file, [raw], base)[0][0]  # a changed file's cycles
            name_each(raw)  # and each import of the change that an entry of the rules file took (row C07-5)
        result, file_results = _shown_result(guard, raw, _filter_violations(raw.violations, severity)), None
        summary = file_summary(base) if base else None  # a changed file: check <file>'s words and the stated fact
    else:
        result, file_results, unreadable_dirs, summary = _check_directory(guard, args, root, target, severity, base)
        # a file path that is no changed file: its verdict in a file's words, unless a cycle finding was placed on it
        if base is not None and not base.is_dir and not any(item.violations for item in file_results):
            result.summary = f"⏭️ not checked: {unchanged_file(base, str(args.path))}"
    
    # Output the result
    code = _exit_code(result)
    _output_result(result, args.format, severity, file_results, unreadable_dirs, summary, code)
    return code


def _check_directory(guard, args, root: Path, target: Path, severity: str, base=None):
    """check <dir>: (result, file results, unreadable directories, summary); with base (check --base, cli_base), over
    the files of the listing that differ from the revision, of a file target its own. The result is built below the
    command line (core_directory); here the warnings are printed and the lines of the summary written"""
    directory = target if _is_dir(target) else target.parent
    rel = target.relative_to(root).as_posix()
    # Check every code file under the directory whose language is recognized; --severity filters first, then each
    # file is judged
    paths, unreadable = directory_listing(guard, root, directory, outside_scope=True)
    paths = base.select(paths) if base else paths
    unreadable_dirs = _warn_unreadable(unreadable)
    # One scan snapshot for every file and for the directory's result (the links its walk did not enter): each read
    # of project_map would otherwise walk the whole tree again
    with guard.scan_snapshot() as scan:
        unread, checked, file_results = directory_results(  # the new cycles of check --base (cli_cycles)
            guard, root, directory, rel, paths, severity, base,
            cycles=lambda found: with_base_cycles(guard, root, rel, found, base))
        # Nothing was checked only when neither a file nor a project finding was shown
        # (a result of a file outside paths that no check ran for stands for a line it carries: cli_cycles.note_the_rest)
        if base is not None and all(is_not_checked(item) and item.file not in paths for item in file_results):
            no_changed_file(base, str(args.path))
        elif base is None:
            _warn_no_code_files(args.path, paths or [result.file for result in file_results], guard)
        # The project findings apart from the source files, and the languages and sub-projects (P-017, P-015), the
        # directory's result and the counts of its summary, with the lines each output adds
        result, summary = directory_result(guard, root, directory, rel, str(args.path), file_results, checked, scan,
                                           unread, base)
    summary_lines(summary, result.go_ahead)
    if base is not None:
        add_base(summary, base, len(paths))
    return result, file_results, unreadable_dirs, summary


def cmd_pre_commit(args):
    """Execute pre-commit command: block the commit when a file's go_ahead is False (contract C4)"""
    from headrace.cli_plain import plain_requested
    return run_pre_commit(staged=bool(getattr(args, "staged", False)), plain=plain_requested(args), consent=args)


def run_pre_commit(staged: bool = True, plain: Optional[bool] = None, consent=None) -> int:
    """Pre-commit check (shared by the CLI pre-commit command and the installed pre-commit hook).

    With staged True, check the content about to be committed from the staging area (the version in the git
    index), regardless of whether the working tree copy has since changed or been deleted; with staged False,
    check the working tree files that differ from the staging area. Where files are only deleted (only_deleted), the
    dependency cycles that this closes are looked for all the same. Returns the exit code: 0 on go-ahead, 1 if
    any file is denied the go-ahead, or, with staged, if git's index lists an unmerged file (which is named); 1 too where git
    does not answer. plain is the command line's choice of the plain mode (cli_plain); the installed
    pre-commit hook calls it without one, so it then reads HEADRACE_PLAIN itself. consent: the command line's arguments,
    whose --external-commands lets a second opinion's command run (by_option); the hook gives none, so there the
    variable of the committer's environment alone enables.
    """
    from headrace.cli_plain import plain_output, plain_requested
    with plain_output(plain_requested() if plain is None else plain):
        return _pre_commit(staged, consent)


def _pre_commit(staged: bool, consent=None) -> int:
    gone = gone_sentence()  # where am I: Git is asked about the current directory (IT-1, the grid's G-4)
    if gone is not None:
        print(visible(f"error: {gone}"), file=sys.stderr)
        return 2
    files = _get_git_changed_files(staged)
    if files is None:
        return 1

    # Paths from git are relative to the repository root, regardless of the current subdirectory
    root = asked_or_refused(CHANGED_FILES, _git_toplevel)
    if root is None:  # never the current directory in its place: from a subdirectory no path of git would be there
        return 1
    # git itself refuses a plain commit while a file is unmerged; the other staged files are checked all the same, also where
    # git does not name the unmerged ones (None: its reason was said): the command ends with 1 then, never with "check passed"
    unmerged = asked_or_refused(UNMERGED_FILES, unmerged_files, root) if staged else []
    if not files:
        if unmerged:
            print(_unmerged_line(unmerged))
        deleted = asked_or_refused(CHANGED_FILES, only_deleted, root, staged) if unmerged == [] else None
        if deleted is None:
            return 1
        if not deleted:
            print("no files to check")
            return 0
        # a commit that only deletes files: no file of it to check, but the cycles it closes (a file that is gone can lead an
        # import to another one), by the road of every commit; what that road gives without a finding, a note or a record of
        # the cycle step is the answer of a commit with nothing to check
    # .gitignore does not apply: every file Git lists here is in its index, and Git applies no pattern to a tracked
    # file, so a staged file in an ignored path is checked as any other (the artifact rule's own reading too)
    # git's top chose the root (a submodule below a rules file is said: row N-224)
    guard = Headrace(str(root), gitignore=False, tracked_paths=True, root_taken_from=BY_GIT_TOP)
    by_option(guard, consent)
    leave_out_files_of_no_side(guard, root)
    code_files = [f for f in files if _is_checked_file(f, guard.languages, guard.cpp_roots)]
    blobs = asked_or_refused(STAGED_CONTENT, _read_staged_blobs, root, code_files) if staged and code_files else {}
    if blobs is None:  # one line for the whole read: a finding for each file would give it a reason that is not true
        return 1
    # The check of each file, under one scan snapshot; with R, the artifact rule on the other paths (Addendum 17). One
    # check operation, in which a staged check of the files reads a Python package's names from the index (P3)
    checked: List[str] = []  # the files a check ran for (ruling RV4)
    left_out: List[str] = []  # the summaries of the files under a directory the scan skips (D1-q)
    results: List[CheckResult] = []  # the results of the source files, for the notes of what was not measured
    unloaded = unloaded_of_guard(guard)  # the rules file's own result is not folded (the second look's N-c)
    own = (unloaded.path,) if unloaded is not None else ()
    names = IndexSource(root, git_seconds(), list_cap()) if staged else None  # keeps what git did not give of it
    with guard.operation():
        blocked = group_first(lambda: _check_committed_files(guard, root, code_files, blobs, staged, checked, left_out,
                                                             results, names, files), results, own)  # the rules file's finding first
        blocked += check_other_staged_paths(guard, files, code_files, checked)
    if left_out:  # named in the words of check <file>, and counted among the files not checked (D1-q)
        print("\n" + "\n".join(visible(summary) for summary in left_out))
    unread = names.failure if names is not None else None
    if not files and not results and unread is None:
        print("no files to check")
        return 0
    # Every note, merged, worded and printed as check <dir> does, then the Thresholds lines (the answer 10 A)
    print_pre_commit_tail(guard, results, _no_commit_note(results))
    if blocked:
        counts = (f", {count_noun(len(checked), 'file')} checked, {count_noun(len(files) - len(checked), 'file')} not "
                  "checked") if left_out else ""
        folded = fold_of(results, own)  # the findings of the files that cannot be loaded, folded
        named = [(r.file, not_checked_marked(r.file, r)) for r in results if not r.go_ahead]
        named += [(name, name) for name in blocked if name not in {each for _, each in named}]
        listing = f": {folded_listing(folded, named)}" if folded else f" ({_listing(blocked)})"
        print("\n" + visible(f"❌ check did not pass: {_files_not_passing(len(blocked))}{listing}{counts}; "
                             "fix them and try again"))
    if unread is not None:  # a package's names could not be read: never "check passed" (the designer's answer (a))
        say_names_not_given(unread)
    elif not blocked and unmerged == []:
        print("\n" + (visible(pre_commit_passed(len(checked), len(files), "staged" if staged else "changed")) if files
                      else "no files to check"))
    if unmerged:
        print("\n" + _unmerged_line(unmerged))
    return 1 if blocked or unmerged != [] or unread is not None else 0


def _unmerged_line(files: List[str]) -> str:
    """The line of the unmerged files of the index (at least one), for which a staged check ends with 1"""
    return visible(f"❌ {count_noun(len(files), 'file')} {verb_for(len(files), 'is')} unmerged in git's index: {_listing(files)}; "
                   "resolve each conflict and stage the result with git add")


def _no_commit_note(results: List[CheckResult]) -> List[str]:
    """[NO_COMMIT_NOTE] when a checked file's dependency cycle step did not run for want of a commit to compare with
    (cli_cycles), which pre-commit prints with the notes of what could not be measured"""
    return [NO_COMMIT_NOTE] if any(NO_COMMIT_NOTE in result.skipped_checks for result in results) else []


def _check_committed_files(guard, root: Path, code_files: list, blobs: dict, staged: bool, checked: list,
                           left_out: Optional[list] = None, results: Optional[list] = None,
                           names: Optional[IndexSource] = None, files: Iterable[str] = ()) -> list:
    """run_pre_commit's check: each code file (its staged content, or the working tree file), its violations printed,
    with the dependency cycles the commit closes joined to the file each is placed on (cli_cycles; a file that is no
    code file of the commit, or a link whose target can take none, gets a result of its own); returns the files denied
    the go-ahead; appends to checked the files a check ran for, to left_out the summary of each file under a directory
    the scan skips, and to results the result of each file. names: the index a package's names are read from (staged).
    files: every file of the commit, in git's order (none where it only deletes files)"""
    blocked, notes = [], {}
    # One scan snapshot for every file (see cmd_check), taken from the working tree with its size-trend record as on
    # main; only the check of the files then reads a package's names from the index (P3, RP-1)
    with guard.scan_snapshot(), staged_names(names):
        cycles = commit_findings(guard, root, staged)
        # the step that did not run (the designer's answer 8)
        place_not_run(guard, cycles, root, code_files, index=blobs if staged else None)
        place_unread(guard, cycles)  # nor for a changed file the scan cannot read (the designer's F1 (a))
        for file_path in code_files:
            result = _committed_result(guard, root, file_path, blobs, staged)
            if result is None:
                continue
            if can_hold_cycles(guard, result):
                result = joined(guard, result, (cycles or {}).pop(file_path, []))
            if cycles is None and not is_not_checked(result):  # the first commit (cli_cycles)
                note_no_commit(guard, result)
            if cycles is not None:
                note_cut_edges(guard, result, cycles.noted(file_path))  # a cut of the edges, or the step not run
            _report_committed(file_path, result, checked, left_out, results, blocked, notes)
        for file_path, found in sorted((cycles or {}).items()):  # on a file it left alone, or on a link
            own = own_result(guard, file_path, found)
            note_cut_edges(guard, own, cycles.noted(file_path))
            _report_committed(file_path, own, None, None, results, blocked, notes)
        if results is not None:
            results += note_the_rest(guard, cycles, results, changed=files)  # a step that did not run, or for a file, unsaid yet
        unloaded = unloaded_of_guard(guard)  # no file result failed: the rules file's own result (answer 1.3, Q3)
        if unloaded is not None and not blocked and files:  # a commit that only deletes files has none it could refuse
            _report_committed(unloaded.path, guard.make_result(unloaded.path, []), None, None, results, blocked, notes,
                              fold=False)
    for note in notes:  # why the baseline is not used (rework B3-5)
        print("\n" + visible(f"ℹ️ {note}"))
    return blocked


def _committed_result(guard, root: Path, file_path: str, blobs: dict, staged: bool) -> Optional[CheckResult]:
    """The result of one file of the commit: its staged content (an error when it cannot be read), or the working
    tree file; None for a staged symlink or submodule and a file gone from the working tree"""
    if not staged:
        return None if _gone_from_worktree(root / file_path) else guard.check_file(file_path)
    if file_path not in blobs:
        return guard.make_result(file_path, [Violation(
            type="file", severity="error", file=file_path, message=f"cannot read the staged content: {file_path}",
            suggestion="make sure this runs in a Git repository and the file is staged with git add")])
    if blobs[file_path] is None:
        return None  # the staged entry is a symlink or submodule, not source code content
    return check_staged_content(guard, file_path, blobs[file_path])


def _report_committed(file_path: str, result: CheckResult, checked: Optional[list], left_out: Optional[list],
                      results: Optional[list], blocked: list, notes: dict, fold: bool = True) -> None:
    """Print one file's findings and denial, and note what _check_committed_files gathers of it (checked None: a
    file that is not one of the commit's code files, which counts among none of them)"""
    if results is not None:
        results.append(result)
    if checked is not None and not is_not_checked(result):
        checked.append(file_path)
    elif left_out is not None and not_checked_kind(result) == SKIPPED_DIRECTORY_KIND:
        left_out.append(result.summary)
    shown = own_violations(result.violations) if fold else result.violations  # the rules file's printed once
    if shown:
        _print_file_violations(file_path, shown)
    notes.update(dict.fromkeys(n for n in result.skipped_checks if n.startswith("baseline (")))
    known = sum(1 for v in result.violations if not counted(v))
    if known:  # design ruling 7
        print(visible(f"   ℹ️ {file_path}: {count_noun(known, 'known finding', plural='known findings')} from the baseline not counted"))
    for line in judged_lines(file_path, result.__dict__.get("baseline")):  # a moved file (ruling 2)
        print(visible(f"   ℹ️ {line}"))
    if not result.go_ahead:
        blocked.append(not_checked_marked(file_path, result))  # the closing line names one not checked so (A5)
        if len(shown) < len(result.violations) and not any(v.severity in ("error", "warning") for v in shown):
            return  # its only error is the rules file's, printed once before the files (a file refused without a
            # finding, by a rule at threshold 0, keeps its line)
        # The summary already says "high risk (..., does not pass)", so state the denial only once here, followed by
        # the reason and the count per severity
        print(visible(f"   ⛔ {file_path} does not pass ({result.risk_score}/100, {refusal_reason(result)}): "
                      f"{severity_counts_text(result.violations)}"))
    else:
        print_pass_line(file_path, result)  # the reading Q5


def check_staged_content(guard, file_path: str, data: bytes) -> CheckResult:
    """Check the content (bytes) of one file in the staging area; the verdict matches what check_file of the same
    guard gives for the same bytes, a whole merge conflict in its code refused in both (both use guard.check_bytes: Python is decoded per PEP 263, another language by its byte-order
    mark (source_decoding), and a decoding failure is a parse_error without go-ahead).

    file_path is the repository-relative path from git and is used literally: if the same path in the working
    tree was later replaced by a symlink or a directory link, this path is still what gets checked (working tree
    links are not resolved; otherwise a bad staged file could dodge the check by being renamed through a working
    tree link). data may be OverCap: content over the cap on a source file, never fetched, whose verdict is the cap's
    parse_error with the size git gave."""
    return guard.check_bytes(file_path, data)



def _is_code_file(file_path: str, language: str = "python") -> bool:
    """Whether this is a source code file: the same extension-based language rule as check_file
    (checkers.base.is_code_file)"""
    return is_code_file(file_path, language)


def cmd_report(args):
    """Execute report command"""
    resolved = _resolve_target(args.path)
    if resolved is None:
        return 2
    root, target = resolved
    language = getattr(args, "language", None)
    guard = Headrace(str(root), language=language if isinstance(language, str) else None, root_taken_from=BY_MARKER,
                   baseline=not getattr(args, "no_baseline", False))
    by_option(guard, args, str(args.path))
    from headrace.cli_report import with_outside_scope
    scan_result = with_outside_scope(guard.scan_project(), guard)  # the Files count takes them (M1)
    single, rel, unreadable_dirs = not _is_dir(target), target.relative_to(root).as_posix(), []
    if single:
        # Same as check: a path that is not a directory (named pipes included) is checked as a single file
        paths = [rel]
    else:
        # The package manifests too, counted as not checked as check counts them (follow-up tail T3)
        paths, unreadable = directory_listing(guard, root, target, outside_scope=True)
        unreadable_dirs = _warn_unreadable(unreadable)
        _warn_no_code_files(args.path, paths, guard)
    with guard.scan_snapshot():  # the result's and the verdict's links are those of the snapshot's walk (one walk)
        found = _report_results(guard, root, target, paths, single)
        file_results, all_violations, checked = found["records"], found["violations"], found["checked"]
        check = report_check(guard, root, target, str(args.path), found["shown"], checked, found["scan"],
                             found["unread"], unreadable_dirs, single)
        # The verdict names the target as given; the reason a directory is not checked (ruling RV3)
        verdict = _verdict_text(file_results, str(args.path), "" if single else directory_reason(guard, root, target),
                                single=single, links=() if single else guard.links_not_entered(rel),
                                directories=() if single else guard.directories_not_entered(rel))
    # A one-file report lists the suggestions that name its file (step 4 of the result design)
    suggestions = [item for item in found["suggestions"] if not single or names_file(item, rel)]
    warn_cut_edges(found["edge_notes"])  # the cycles and suggestions read cut edges (H2 of 2026-12-12)
    report = _generate_report(args.format, guard, scan_result, file_results, all_violations, suggestions,
                              found["dependencies"], unreadable_dirs, found["unread"], verdict,
                              0 if single else vanished_fixed(guard, rel, taken=set(moved_files(checked).values())),
                              report_skips(file_results, single=single, notes=guard.not_read_notes, results=checked),  # AZL-20, U2, F1
                              report_limits(guard, checked, str(args.path), not single), check=check,
                              single=rel if single else None,
                              directory=None if single or target == root else str(args.path),
                              edges_cut=found["edges_cut"])
    return 0 if _output_report(report, args.output, plain=args.format != "html", project=root) else 2  # HTML: as it is (cli_plain)


def _report_results(guard, root: Path, target: Path, paths: List[str], single: bool) -> dict:
    """What report reads in one scan snapshot (see cmd_check): checked (the files' raw results), records (report's
    record of each result, by its layout, a file no check reads counted apart as a project file's), violations,
    shown (check's results of the same files, cli_check_summary.shown_results), scan, unread (the source files under a
    directory no language of the project reads, from the snapshot's walk, S1), suggestions, dependencies, and
    edge_notes (the note of a cut of the edges they read, read here so that it takes the snapshot's walk too) with
    edges_cut, the whole of that cut (resolution.edge_cut_value)"""
    from headrace.guard_analysis import edge_note
    from headrace.resolution import edge_cut_value
    with guard.scan_snapshot() as scan:
        unread = None if single else guard.unread_files(target.relative_to(root).as_posix())
        if single:
            checked = results = [guard.check_file(file_path) for file_path in paths]
        else:  # the step of check <dir>: the neighbour rule of the identities and the project findings joined
            checked, results, _ = joined_results(guard, root, target, paths)
        listed = {result.file for result in checked}
        records = [answer("cli.report:entry", result, own={"project": result.file not in listed})
                   for result in results]
        return {"checked": checked, "records": records, "scan": scan, "unread": unread,
                "violations": [item for result in results for item in result.violations],
                "shown": shown_results(guard, results, listed), "suggestions": guard.suggest_refactoring(),
                "dependencies": guard.get_dependency_report(diagrams=()), "edge_notes": edge_note(guard),
                "edges_cut": edge_cut_value(guard.project_map, guard.project_path)}
