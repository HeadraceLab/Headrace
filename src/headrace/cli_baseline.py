"""
CLI baseline - headrace baseline: write the project's known findings to .headrace/baseline.json (design ruling 9)

The command runs the directory check of check (every severity, the rules in effect, no baseline, every duplicate
body listed) and writes one entry per finding, with the digest of each file's text (format 4, baseline_file). An
existing baseline is left unchanged unless --force replaces it or --update ratchets it: --update drops the entries
that no longer occur and lowers measures and severities, and never adds an entry nor raises one. Before either pairs
anything, the entries of a path that no longer exists are moved to the path the file has now (cli_baseline_moves:
--moved OLD NEW, identical content, git), and an entry that exists by what other files hold stays while a file of its
family was not fully checked (cli_baseline_neighbours). --only limits --force or --update to the entries of the files
under the paths given (decisions "Batch 3, A10" point 5).
"""

import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from headrace.core_rules_file import unloadable_refusal
from headrace.unsearchable import PRESENT, refused_write, told_or_refused
from headrace.baseline import (DEFAULT_BASELINE_FILE, KNOWN, NEW, OTHER_LIMITS, PARSE_ERROR, WORSENED,  # noqa: F401
                             BASELINE_VERSION, NEVER_KNOWN, Baseline, BaselineError, body_subject, entry_key,
                             baseline_setting, finding_entry, fully_read, judge, pairs, read_baseline,
                             render, snapshot_thresholds)
from headrace.baseline import ignored_warning
from headrace.baseline_file import force_advice, may_replace
from headrace.cli_baseline_moves import (MOVED_NEEDS_A_MODE, MOVED_OUTSIDE, Waiting, move_entries, moved_line,
                                       waiting_lines)
from headrace.cli_baseline_neighbours import KEPT_NEIGHBOURS, Neighbours  # noqa: F401  (KEPT_NEIGHBOURS: the documents)
from headrace.core_findings import FULL_TYPES, SAME_BODY, identity_of
from headrace.language_table import read_by_ast
from headrace.utils import count_noun, error_reason
from headrace.visible import noun_for, verb_for, visible
from headrace.core_not_checked import OUTSIDE_SCOPE_KIND as OUTSIDE_SCOPE  # the one word of the kind

LEFT_UNCHANGED = "{file} already exists, left unchanged (use --update or --force)"
CREATED = "created {file}: {summary}"
REPLACED = "replaced {file}: {summary}"  # --force on the whole project over an existing baseline (ruling 3 on R)
UPDATED = ("updated {file}: removed {removed} fixed, lowered {lowered}; {new} new and {worsened} worsened findings "
           "were not added (use --force to include them)")
# --only on an existing baseline (follow-up tail T4): the part replaced, or the ratchet's sentence for that part;
# --force on a subdirectory replaces its part as --only does (ruling R2 i)
REPLACED_UNDER = "updated {file}: replaced the entries of {files} under {paths}; {summary}"
UPDATED_UNDER = ("updated {file}, the entries under {paths}: removed {removed} fixed, lowered {lowered}; {new} new and "
                 "{worsened} worsened findings were not added (use --force to include them)")
ONLY_NEEDS_A_MODE = "error: --only needs --force or --update"
# the rules key switched off: the command writes nothing (the designer's confirmation of 2026-12-12, line R-B)
SWITCHED_OFF = "error: the rules key baseline is switched off (baseline.enabled is false): headrace baseline writes nothing"
# headrace baseline records no parse error (rework B3-2); the files whose parse errors it left out
UNTOUCHED = ("left the entries of {count} as they were: {verb} not fully checked in this run (a parse error, a file "
             "or path error, or a skipped check): {files}")
PARSE_ERRORS_LEFT_OUT = "left out {count} ({files}): a file that does not parse is always judged as without a baseline"
# Nor does it record a file or path error (queue row AZL-13, ruling U2): the files whose such errors it left out
UNCHECKED_LEFT_OUT = ("left out {count} ({files}): a file that could not be read, or whose check needs a path that "
                      "cannot be used, is always judged as without a baseline")
# The entries of files this run does not check for a reason of configuration (ruling R2 iv; review M3 of wave 1):
# an exempt file's go, as on main, but not as fixed; those of a file out of the scope or ignored by .gitignore stay
EXEMPT = "exempt"
EXEMPT_REMOVED = "removed {entries} of {files} exempt from checks (exemptions or enforcement.ignore_patterns): {listed}"
# The entries of a file exempt from some checks go for those checks only (W19, ruling D8), not as fixed
EXEMPT_CHECKS_REMOVED = "removed {entries} of {files} for the checks their exemptions name: {listed}"
KEPT_NOT_CHECKED = "kept {entries} of {files} as they were: not checked by this run ({reason}): {listed}"
GITIGNORED = "ignored by .gitignore"


# The kinds of an unread file or unusable path; the rules file's is among the full-point kinds but never met here,
# since baseline refuses while the rules file cannot be loaded (core_rules_file.unloadable_refusal)
FILE_OR_PATH = FULL_TYPES


def fully_checked(result) -> bool:
    """Whether the checks read the whole file in this run (rework B3-1, B3-9): no parse error, no file or path error
    (queue row AZL-13, ruling U2) and no note that something about this file could not be measured
    (skip_notes.Unmeasured, decided by the note's producer); a note that a check is off, not configured or does not
    exist for the language does not count (baseline.fully_read, the rule the gates apply to the fixed count)"""
    return fully_read(result.violations, result.skipped_checks)


def _findings(guard, root: Path, target: Path) -> Tuple[Dict[str, List], set, List[str], Dict[str, str], List]:
    """The findings of the directory check of check under target (or of the file target), by result file, each
    file's findings in line order, every duplicate body listed (ruling 7 of the identities); the files that were
    fully checked (fully_checked); the notes of what could not be measured in the files, as pre-commit prints them
    (directory_skips with unmeasured; queue row AZL-20, U4); the digest of each checked file's text (format 4); and
    the results themselves"""
    from headrace.cli_check_summary import directory_skips
    from headrace.cli_commands import _is_dir, _warn_unreadable, _with_project_findings
    from headrace.core_directory_listing import directory_listing
    if not _is_dir(target):
        paths = [target.relative_to(root).as_posix()]
    else:
        paths, unreadable = directory_listing(guard, root, target)
        _warn_unreadable(unreadable)
    guard._checker.text_digests = {}
    guard._checker.list_every_duplicate_body()
    with guard.scan_snapshot():
        checked = [guard.check_file(rel) for rel in paths]
        results = _with_project_findings(guard, root, target, checked) if _is_dir(target) else checked
    findings = {result.file: sorted(result.violations, key=lambda v: v.line or 0) for result in results
                if result.violations}
    _OWNERS.clear()
    for file, found in findings.items():
        _OWNERS[file] = _owners(guard, root, file, found)
    return (findings, {result.file for result in results if fully_checked(result)},
            directory_skips(results, unmeasured=True), dict(guard._checker.text_digests), results)


# file -> python_owners of the file as this run read it (rework B3-3: the same records the gates match with)
_OWNERS: Dict[str, Optional[Dict]] = {}


def _owners(guard, root: Path, file: str, found: List) -> Optional[Dict]:
    """python_owners of a Python file whose function size findings need them, read as check_file reads it; for another
    language core_baseline.method_owners (ruling R2 iii)"""
    from headrace.baseline import needs_owners, owners_for
    from headrace.checkers.base import decode_python_source, parse_python
    from headrace.repository_files import FILE_KINDS, read_repository_file
    language = guard._checker.language_of(file)
    if language is None or not needs_owners(found):
        return None
    try:
        data = read_repository_file(root, file, FILE_KINDS["source"]).raise_for_refusal()
        if not read_by_ast(language):
            from headrace.checkers.base import strip_bom
            from headrace.core_baseline import method_owners
            from headrace.source_decoding import read_source
            source = read_source(data, language, file)  # as check_file
            return None if source.problem is not None else method_owners(strip_bom(source.text), language, file)
        code, error = decode_python_source(data, file)
    except (OSError, ValueError):  # ValueError: a file the one reader refuses (no regular file)
        return None
    tree, error = (None, error) if error is not None else parse_python(code, file)
    return owners_for(tree, found)


def _entry(v, file: str) -> Dict:
    return finding_entry(v, file, _OWNERS.get(file))


def _relative(root: Path, text: str) -> Optional[str]:
    """A path of an option (--only, --moved) as a project-relative path (cli_baseline_moves.option_path)"""
    from .cli_baseline_moves import option_path
    return option_path(root, text)


def _scope(root: Path, target: Path, only: List[str]) -> Optional[List[str]]:
    """The project-relative paths whose entries the command may touch (None: every entry): those of --only, else the
    target when it is not the project root; raises ValueError for a path outside the project"""
    paths = []
    for text in only:
        rel = _relative(root, text)
        if rel is None:
            raise ValueError(f"error: --only names a path outside the project: {text}")
        paths.append(rel)
    if not paths:
        rel = target.relative_to(root).as_posix()
        paths = [] if rel == "." else [rel]
    return None if not paths or "." in paths else paths


def _in_scope(file: str, scope: Optional[List[str]]) -> bool:
    return scope is None or any(file == path or file.startswith(path + "/") for path in scope)


def _touchable(root: Path, file: str, complete: set, scope) -> bool:
    """Whether the command may change the entries of file: in scope, and fully checked in this run or deleted (a
    deleted file's entries are fixed); a file only partly checked keeps them (rework B3-1), and so does one that
    cannot be told to be gone (the second look's L4: core_directory.gone_from, the one answer)"""
    from headrace.core_directory import gone_from
    return _in_scope(file, scope) and (file in complete or gone_from(root, file))


def _left_out_by_rules(guard, root: Path, old: List[Dict], scope) -> Dict[str, str]:
    """file -> why this run does not check it, for the existing files with entries under the paths that the
    configuration leaves out, in the order check_file asks: OUTSIDE_SCOPE, GITIGNORED (their entries stay), or EXEMPT
    (exempt from every check, or enforcement.ignore_patterns, which main treats alike: their entries go); ruling R2 iv,
    review M3"""
    from headrace.config_exemptions import full_exemption_reason
    from headrace.core_directory import gone_from
    checker = guard._checker
    reasons = {}
    for file in sorted({entry["file"] for entry in old}):
        if not _in_scope(file, scope) or gone_from(root, file):
            continue
        if not checker.in_scope(file):
            reasons[file] = OUTSIDE_SCOPE
        elif checker.is_gitignored(file):
            reasons[file] = GITIGNORED
        elif full_exemption_reason(checker.exemptions, file) is not None or checker._should_ignore(file):
            reasons[file] = EXEMPT
    return reasons


def _drop_exempt_checks(guard, root: Path, old, scope, reasons: Dict[str, str]) -> List[str]:
    """Take out of old (the baseline read) the entries of the existing files under the paths that are exempt from
    the checks of those entries but not from every check (CoreChecker.partly_exempt; ruling D8 of W19), and return the
    line that says so (EXEMPT_CHECKS_REMOVED), or none"""
    from headrace.core_directory import gone_from
    dropped: Dict[str, int] = {}
    kept = []
    for entry in old.entries:
        file = entry["file"]
        if (file not in reasons and _in_scope(file, scope) and not gone_from(root, file)
                and entry["type"] in guard._checker.partly_exempt(file)):
            dropped[file] = dropped.get(file, 0) + 1
        else:
            kept.append(entry)
    if not dropped:
        return []
    old.entries = kept
    count, files = sum(dropped.values()), sorted(dropped)
    return [EXEMPT_CHECKS_REMOVED.format(entries=count_noun(count, "entry"),
                                         files=count_noun(len(files), "file"),
                                         listed=", ".join(files[:3]) + (", ..." if len(files) > 3 else ""))]


def _exempt_entries(guard, root: Path, old, scope, reasons: Dict[str, str]) -> Tuple[set, List[str]]:
    """The files whose entries go because they are exempt (EXEMPT of reasons), and the line of the entries taken out
    of old for the checks a file is exempt from (_drop_exempt_checks; none without old)"""
    left_out = {file for file, why in reasons.items() if why == EXEMPT}
    return left_out, _drop_exempt_checks(guard, root, old, scope, reasons) if old is not None else []


def _ratchet(root: Path, old: List[Dict], findings: Dict[str, List], complete: set, scope, left_out: set,
             version: int = BASELINE_VERSION, neighbours: Optional[Neighbours] = None,
             waiting: Optional[Waiting] = None) -> Tuple[List[Dict], Dict[str, int]]:
    """--update: the entries kept (every one the command may not touch as it is, none of a file left_out, and those
    an unread neighbour keeps, rule 2.3), with the counts of the message; version: the baseline's format (format 2
    pairs a method's bare name); waiting: the gone files whose entries stay, since they may belong to a renamed file"""
    stay_as_they_are = frozenset(waiting.files) if waiting is not None else frozenset()

    def touchable(file: str) -> bool:
        return file not in stay_as_they_are and _touchable(root, file, complete, scope)
    counts = {"removed": 0, "lowered": 0, NEW: 0, WORSENED: 0}
    by_file: Dict[str, Dict] = {}
    for entry in old:
        by_file.setdefault(entry["file"], {}).setdefault(entry_key(entry), []).append(entry)
    kept = [entry for entry in old if not touchable(entry["file"]) and entry["file"] not in left_out]
    for file, entries in by_file.items():
        if file in left_out or not touchable(file):
            continue
        paired, unpaired = pairs(entries, findings.get(file, ()), _OWNERS.get(file), version == 2)
        stay = neighbours.keep(file, unpaired) if neighbours is not None else []
        kept.extend(stay)
        counts["removed"] += len(unpaired) - len(stay)
        for violation, measure, entry in paired:
            mark = judge(violation, measure, entry)[0]
            if mark != KNOWN:
                counts[mark] += 1
                kept.extend([entry] if entry is not None else [])
                continue
            # A known finding's measure and severity are at most the entry's (judge): today's values lower them
            lower = {**entry, **_entry(violation, file), "subject": entry["subject"]}  # a bare subject kept (R2 iii)
            counts["lowered"] += lower != entry
            kept.append(lower if lower != entry else entry)
    counts[NEW] += sum(1 for file, found in findings.items() if _in_scope(file, scope) and file not in by_file
                       and file in complete for _ in found)
    return kept, counts


def _target_file(args):
    """(root, target, baseline path, scope, guard) of the command's options and rules; an int exit code (2) when
    they do not fit together, a path cannot be used or the rules key switches the baseline off"""
    from headrace.cli_commands import _resolve_target
    from headrace.guard import Headrace
    from headrace.project_roots import BY_MARKER
    if args.force and args.update:
        print("error: --force and --update cannot be used together", file=sys.stderr)
        return 2
    if args.only and not (args.force or args.update):
        print(ONLY_NEEDS_A_MODE, file=sys.stderr)
        return 2
    if getattr(args, "moved", None) and not (args.force or args.update):
        print(MOVED_NEEDS_A_MODE, file=sys.stderr)
        return 2
    resolved = _resolve_target(args.path)
    if resolved is None:
        return 2
    root, target = resolved
    guard = Headrace(str(root), baseline=False, root_taken_from=BY_MARKER)  # the root of a path (_resolve_target)
    guard._checker.second_opinion = None  # no check: a baseline starts no program and holds no finding of an opinion
    refused = unloadable_refusal(guard)  # a baseline made under rules that are not the project's (the lead's M2)
    if refused:
        for line in refused.splitlines():  # one line per file that cannot be loaded (the review's L2)
            print(visible(line), file=sys.stderr)
        return 1
    raw = guard.config.get("baseline")
    rel, problem = baseline_setting(raw)
    if problem is not None:
        print(f"error: the rules key baseline cannot be used: {problem}", file=sys.stderr)
        return 2
    if rel is None:
        print(SWITCHED_OFF, file=sys.stderr)
        return 2
    try:
        scope = _scope(root, target, list(args.only or []))
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    return root, target, rel, scope, guard


def _old_baseline(root: Path, rel: str, args, scope, exists: bool):
    """The baseline --update ratchets or --force keeps the entries of the files it may not touch from (None when there
    is none to keep: no --update and no usable file), or an exit code: 1 for --update without a usable baseline, 2 for
    --force over a file a rule names that it does not replace (baseline_file.may_replace, row N-4)"""
    if not args.update:
        try:
            return read_baseline(root, rel) if exists else None
        except BaselineError as e:
            refused = may_replace(root, rel, e)
            if refused is not None:
                print(visible(f"error: {refused}"), file=sys.stderr)
                return 2
            return None  # --force takes a new one
    if not exists:
        print(visible(f"error: no baseline to update: {rel} (headrace baseline creates one)"), file=sys.stderr)
        return 1
    try:
        return read_baseline(root, rel)
    except BaselineError as e:
        print(visible(f"error: {rel} cannot be used: {e}; {force_advice(root, rel, e)}"), file=sys.stderr)
        return 1


def _snapshot(root: Path, old, findings: Dict[str, List], complete: set, scope,
              left_out: set = frozenset(), neighbours: Optional[Neighbours] = None) -> List[Dict]:
    """--force (or a first baseline): today's findings of the files the command may touch, no parse error (rework
    B3-2) nor file or path error (ruling U2), the old entries of every other file but those left_out, and of the
    entries replaced those an unread neighbour keeps (rule 2.3, _kept_across)"""
    if old is None:
        return [_entry(v, file) for file, found in findings.items() for v in found
                if _in_scope(file, scope) and v.type not in NEVER_KNOWN]
    replaced = [entry for entry in old.entries if _touchable(root, entry["file"], complete, scope)
                and entry["file"] not in left_out]
    return ([entry for entry in old.entries if not _touchable(root, entry["file"], complete, scope)
             and entry["file"] not in left_out]
            + _kept_across(replaced, findings, old.version, neighbours)
            + [_entry(v, file) for file, found in findings.items() for v in found
               if _touchable(root, file, complete, scope) and v.type not in NEVER_KNOWN])


def _kept_across(replaced: List[Dict], findings: Dict[str, List], version: int,
                 neighbours: Optional[Neighbours]) -> List[Dict]:
    """Of the entries --force replaces, those that stay by rule 2.3 (Neighbours.keep): of a kind that exists by
    what other files hold, with no finding to pair with, while a file of the family was not fully checked"""
    if neighbours is None:
        return []
    by_file: Dict[str, Dict] = {}
    for entry in replaced:
        by_file.setdefault(entry["file"], {}).setdefault(entry_key(entry), []).append(entry)
    return [entry for file, entries in by_file.items()
            for entry in neighbours.keep(file, pairs(entries, findings.get(file, ()), _OWNERS.get(file), version == 2)[1])]


def _digests_written(root: Path, old, digests: Dict[str, str], complete: set, scope) -> Dict[str, str]:
    """The `files` of format 4: the digest of each file whose entries this run writes from its own check (every
    checked file of a first baseline, else the files the command may touch), over the lines of the files whose
    entries are kept as they were (render keeps the files with entries)"""
    kept = dict(old.digests) if old is not None else {}
    kept.update({file: digest for file, digest in digests.items()
                 if old is None or _touchable(root, file, complete, scope)})
    return kept


def _subjects(entries: List[Dict], version: int) -> List[Dict]:
    """The entries as the format written holds them: from format 4 a duplicate body's subject is the function that
    has it (body_subject); a format 2 file keeps its subjects"""
    if version < BASELINE_VERSION:
        return entries
    return [{**entry, "subject": body_subject(entry["subject"])} if identity_of(entry["type"]) == SAME_BODY else entry
            for entry in entries]


def _notes(root: Path, old, findings: Dict[str, List], complete: set, scope, update: bool,
           reasons: Optional[Dict[str, str]] = None) -> List[str]:
    """The lines after the message: the files the configuration leaves out, by reason (ruling R2 iv, review M3), the
    files whose entries were left as they were because they were not fully checked (rework B3-1), and the parse
    errors (rework B3-2) and the file or path errors (ruling U2) a snapshot leaves out"""
    def listed(files):
        return ", ".join(files[:3]) + (", ..." if len(files) > 3 else "")
    lines, reasons = [], reasons or {}
    for reason, text in ((EXEMPT, EXEMPT_REMOVED), (OUTSIDE_SCOPE, KEPT_NOT_CHECKED), (GITIGNORED, KEPT_NOT_CHECKED)):
        files = [file for file, why in sorted(reasons.items()) if why == reason]
        count = sum(1 for entry in old.entries if entry["file"] in files) if files else 0
        if files:
            lines.append(text.format(entries=count_noun(count, "entry"), reason=reason,
                                     files=count_noun(len(files), "file"), listed=listed(files)))
    kept = sorted({entry["file"] for entry in (old.entries if old else ()) if entry["file"] not in reasons
                   and _in_scope(entry["file"], scope) and not _touchable(root, entry["file"], complete, scope)})
    if kept:
        verb = f"{noun_for(len(kept), 'it', 'they')} {verb_for(len(kept), 'was')}"
        lines.append(UNTOUCHED.format(count=count_noun(len(kept), "file"), verb=verb, files=listed(kept)))
    for kinds, text, (noun, plural) in (((PARSE_ERROR,), PARSE_ERRORS_LEFT_OUT, ("parse error", "parse errors")),
                                        (FILE_OR_PATH, UNCHECKED_LEFT_OUT, ("file or path error", "file or path errors"))):
        broken = sorted(file for file, found in findings.items() if _in_scope(file, scope)
                        and any(v.type in kinds for v in found))
        if broken and not update:
            lines.append(text.format(count=count_noun(len(broken), noun, plural=plural), files=listed(broken)))
    return lines


def _paths_text(paths: List[str]) -> str:
    """The paths as the message names them: a.py; a.py and b.py; a.py, b.py and c.py"""
    return paths[0] if len(paths) == 1 else ", ".join(paths[:-1]) + " and " + paths[-1]


def _replaced_files(root: Path, old, findings: Dict[str, List], complete: set, scope) -> int:
    """--force --only: the files under the paths whose entries the command replaced, those that had entries and those
    that have findings now"""
    files = {entry["file"] for entry in old.entries if _touchable(root, entry["file"], complete, scope)}
    files |= {file for file, found in findings.items() if _touchable(root, file, complete, scope)
              and any(v.type not in NEVER_KNOWN for v in found)}
    return len(files)


def _limits_now(guard) -> dict:
    """The size limits the baseline records: the project's, and those of each family whose rules set one or whose
    limits differ from the project's"""
    from headrace.config_family import families_limits, project_families
    return snapshot_thresholds(guard.thresholds, guard.size_checker.override_settings(),
                               families_limits(guard.config, project_families(guard),
                                               guard.reach_language, guard._config_manager))


def baseline_command(args) -> int:
    """headrace baseline: exit 0 when written or left unchanged, 1 when the file cannot be written (or --update has no
    usable baseline) or the rules file cannot be loaded (nothing written), 2 for a bad path or bad options, or for
    --force over a file a rule names that it does not replace (_old_baseline)"""
    found = _target_file(args)
    if isinstance(found, int):
        return found
    root, target, rel, scope, guard = found
    exists = told_or_refused(root / rel, root).answer == PRESENT  # cannot tell: the state, exit 2 (IT-2, H4)
    if exists and not (args.force or args.update):
        print(visible(LEFT_UNCHANGED.format(file=rel)))
        return 0
    old = _old_baseline(root, rel, args, scope, exists)
    if isinstance(old, int):
        return old
    findings, complete, unmeasured, digests, results = _findings(guard, root, target)
    moves = _moves(args, root, old, digests, rel)
    if isinstance(moves, int):
        return moves
    old, moved, waiting = moves
    neighbours = Neighbours(guard, root, target, results)
    created = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    thresholds = _limits_now(guard)
    reasons = _left_out_by_rules(guard, root, old.entries, scope) if old is not None else {}
    left_out, dropped = _exempt_entries(guard, root, old, scope, reasons)
    complete -= set(reasons) - left_out  # out of the scope or ignored: their entries stay as they were (review M3)
    if args.update:
        entries, counts = _ratchet(root, old.entries, findings, complete, scope, left_out, old.version, neighbours,
                                   waiting)
        message = (UPDATED_UNDER.format(file=rel, paths=_paths_text(scope), **counts) if args.only and scope
                   else UPDATED.format(file=rel, **counts))
        created, thresholds = old.created or created, old.thresholds or thresholds
    else:
        entries = _snapshot(root, old, findings, complete, scope, left_out, neighbours)
        files = len({entry["file"] for entry in entries})
        summary = f"{count_noun(len(entries), 'finding')} in {count_noun(files, 'file')}"
        if scope and old is not None:  # --only, or a subdirectory as the target (ruling R2 i)
            replaced = _replaced_files(root, old, findings, complete, scope)
            message = REPLACED_UNDER.format(file=rel, files=count_noun(replaced, "file"), paths=_paths_text(scope),
                                            summary=summary)
        else:
            message = (REPLACED if exists else CREATED).format(file=rel, summary=summary)
    written = _write(root, rel, args, old, entries, thresholds, created, digests, complete, scope, left_out)
    if written:
        return written
    kept = neighbours.line()
    ignored = ignored_warning(root, rel)
    _print_closing(([moved_line(moved)] if moved else []) + [message]
                   + _notes(root, old, findings, complete, scope, args.update, reasons) + dropped
                   + ([kept] if kept else []) + (waiting_lines(waiting, entries) if waiting is not None else [])
                   + ([f"warning: {ignored}"] if ignored else []),
                   [] if args.update else unmeasured)
    return 0


def _moves(args, root: Path, old, digests: Dict[str, str], rel: str):
    """The entries of paths that no longer exist moved before anything is paired (cli_baseline_moves): (the baseline
    with its paths rewritten, or None without one; the moves made; the gone paths git did not say a new path of, or
    None), or the exit code (2) of a misused --moved"""
    stated = []
    for pair in getattr(args, "moved", None) or []:  # OLD and NEW as --only reads its paths (review L1)
        resolved = [_relative(root, text) for text in pair]
        if None in resolved:
            print(visible(MOVED_OUTSIDE.format(text=pair[resolved.index(None)])), file=sys.stderr)
            return 2
        stated.append(tuple(resolved))
    if old is None and not stated:
        return None, [], None
    held, moved, problem, waiting = move_entries(root, old if old is not None else Baseline([]), digests, stated, rel)
    if problem is not None:
        print(visible(problem), file=sys.stderr)
        return 2
    return (held if old is not None else None), moved, waiting


def _write(root: Path, rel: str, args, old, entries: List[Dict], thresholds: Dict, created: str,
           digests: Dict[str, str], complete: set, scope, left_out: set) -> int:
    """Write the baseline file; 0, or the exit code (1) when it cannot be written. Format 2 stays format 2 under
    --update and while --force carries any of its entries (a part, or a file not fully checked): those bare names
    pair only in format 2; format 3 becomes format 4 (the identities design)"""
    from headrace.utils import safe_write_text
    carried = old is not None and any(not _touchable(root, entry["file"], complete, scope)
                                      and entry["file"] not in left_out for entry in old.entries)
    version = 2 if old is not None and old.version == 2 and (args.update or carried) else BASELINE_VERSION
    try:
        safe_write_text(root, rel, render(_subjects(entries, version), thresholds, created,
                                          old.tree_sitter if args.update else None, version,
                                          _digests_written(root, old, digests, complete, scope)))
    except (OSError, ValueError) as e:
        untold = refused_write(root / rel, root)  # .headrace that cannot be told: the state, exit 2 (round 2, L9)
        print(visible(f"error: cannot write {rel} ({untold or (error_reason(e) if isinstance(e, OSError) else e)})"),
              file=sys.stderr)
        return 2 if untold else 1
    return 0


def _print_closing(lines: List[str], unmeasured: List[str]) -> None:
    """The closing lines of the command (the message and the lines after it), after the notes of what could not be
    measured, printed as pre-commit prints them (queue row AZL-20, ruling U4; --update passes none)"""
    from headrace.cli_check_output import print_skipped
    if unmeasured:
        print_skipped(unmeasured)
        print("")
    print("\n".join(visible(line) for line in lines))
