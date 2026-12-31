"""
CLI cycles - the dependency_cycle finding of a commit (pre-commit, staged or not, and the pre-commit hook: base HEAD)
and of the changes since a revision (check --base <ref>) (design-cycle-followups.md, part 1)

Before is the scan result of the base revision and after that of the tree (the index for pre-commit --staged and the
hook, the working tree for pre-commit and check --base), both under the rules in force (core_cycles.commit_cycles
compares them). The scan result of a side is had from the held per-file results of the working tree's scan with each
file that differs parsed from git's object (the content path); when a build file the scan reads or a .gitignore
differs between that side and the working tree, the side is built over an extraction into a temporary directory
outside the project (cli_git_revision), so that its build files and directories are the side's own. A commit whose
changed files give no graph record of their own but for its measures, with no file added, deleted or renamed, costs no
search, unless a file of the base holds a merge conflict (below). The findings are joined to the results of the files
(joined, own_result).

A step that did not run (git gave no answer to a call of it, the one for the commit of HEAD included, or not the whole of
one, or did not give an object it was asked for) is a finding too, an error in every family (the designer's answer 8 (b)
of 2026-12-20 and his letter 5 (b) of 2026-12-24: core_cycles.NOT_RUN_LEVEL). CONFIG.md, section 16, says when, and what
is not yet said so. The failure is decided in _findings alone, which gives the sentence and its record; each road then
asks place_not_run, which places the finding on a file (core_cycles.step_not_run).

A changed file whose new content the scan cannot read is one the step did not run for (the designer's F1 (a) of
2026-12-26). It is asked once, of the entries of the tree side (_Sides.compared), before the two graphs are found equal; the
other files are compared as ever. Each road then asks place_unread, which places the findings, and CycleFindings.noted,
which gives the records of a result.

A file of the BASE side that the scan cannot read can leave it open whether a cycle is new (core_cycles.OldSide): such a group
is an error too, in every family (the designer's letter of 2026-12-27). place_unread places its finding, or, where no
changed file under the path can take it, gives its record to the results (CycleFindings.cuts). A group of layers that the base
side has only through an include of an unread C++ header (Undetermined.counted_old) is such an error for check --base alone: a
commit counts it as old and gives its record to the results (the designer's answer of 2026-12-28, section 5).

So it is with a group of files that hangs on a file of the base side that holds a whole merge conflict and that the scan reads
all the same (his letter of 2026-12-28, section 3; ledger row N-459): _Sides.compared hands on the base side a second time, with
each such file as one that cannot be read, and core_cycles asks both. That holds where the change touches a file that the scan
reads, or a build file: a change of a README.md alone, or none, has no word of the marks (his restraint of 2026-12-26).
"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import Future
from pathlib import Path
from typing import Callable, Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Tuple

from headrace.baseline import NEW
from headrace.checkers.base import Violation
from headrace.cli_base import no_regular_files
from headrace.cli_git import REGULAR_FILE_MODES, _failure, full_id, git_seconds, list_cap, objects_of_step, run_git
from headrace.cli_git_revision import (HEAD_WAY_ON, Diff, HeadUntold, ListedFiles, extract_index, extract_revision,
                                     head_commit, index_diff, index_paths, link_paths, revision_diff, untracked_paths)
from headrace.config_exemptions import exempt_notes
from headrace.core_not_checked import NAMED_PATH_SUMMARY
from headrace.core_cycles import (BASE_NOT_RUN, BASE_STEP_WORDS, COMMIT_STEP_WORDS, NO_FILE_TAKES_IT, THE_FILE_TAKES_NONE,
                                 CommitChange, StepWords, Undetermined, UnreadFile, not_run_record,
                                 undetermined_finding, undetermined_record, unread_finding, commits_judge_layers)
from headrace.core_second_opinion import carried
from headrace.core_stated_cycles import cuts_of_commit
from headrace.file_info import InConflict
from headrace.git_runs import NO_CONTENT, SideBySide, too_old
from headrace.repository_files import FILE_KINDS, OverCap
from headrace.resolution import edge_cut
from headrace.result_notes import COMMIT_STEP, OLD_SIDE, STATED_RULES, Cut, not_yet_named
from headrace.safe_io import path_is_symlink, without_machine_paths
from headrace.scan_cache import infos_at, old_side_infos, unread_old
from headrace.skip_notes import NOT_CHECKED_LEVEL
from headrace.unsearchable import ABSENT, CANNOT_TELL, CannotTell, access_words, cannot_tell_error, presence
from headrace.utils import error_reason, write_log
from headrace.visible import visible

# The note of a commit with no commit to compare with (the first commit of a repository): the step does not run
NO_COMMIT_NOTE = "dependency cycles (no commit to compare with)"
# The summary of a result that stands for the line it carries (_named_alone)
NAMED_ALONE_SUMMARY = "⏭️ not checked: {rel}"
# The sides a tree can be: the scan as it is (check --base), the working tree as git sees it (pre-commit), the index
TREE, WORKTREE, INDEX = "tree", "worktree", "index"
# The JS/TS configuration files whose names the alias reader may follow besides tsconfig.json and jsconfig.json
JS_CONFIGURATIONS = ("tsconfig*.json", "jsconfig*.json")
# The name of the temporary directory a side is extracted into begins so
TEMPORARY = "headrace-cycles-"
# What stops the comparison without stopping the command (_findings): git fails, or cannot be started, or a file of an
# extraction cannot be read; an answer of git that cannot be read, is short, or lacks an object it was asked for
_FAILURES = (subprocess.CalledProcessError, OSError, ValueError)
# An answer of git that is not whole: where the project lies (_repository); NO_CONTENT, the content of a file of a side
NO_PLACE = "git's answer on where the project lies in its repository is cut short"
# What must change before a retry can help, where git is too old (git_runs.too_old); the retry of the road follows it
NEWER_GIT = "install a newer git, then "
# The base of a commit, and the index, as those sentences name them
HEAD, THE_INDEX = "HEAD", "the index"


class CycleFindings(dict):
    """{file: findings} of the changes from a revision, with cuts: the record of a cut of the edges the comparison read
    on either side (resolution.edge_cut), which every result whose cycle step ran carries (note_cut_edges). Of a step
    that did not run: no finding yet, its record among cuts, and not_run, the message of its finding, which
    place_not_run places on a file (None: the step ran, or was not to run); lasts: to run it again changes nothing. Of a
    step that ran: unread, the changed files whose new content the scan cannot read, and changed, every changed file,
    among which place_unread chooses the files that take their findings; own then holds the records of single results,
    {file: records}; undetermined, the groups of which it cannot be determined whether they are new, those among them that a
    commit counts as old (layers behind an unread C++ header, files behind one in conflict). said, revision: the sentences of the
    road, which also say whether it does (StepWords.counted_old), and the base as they name it"""

    def __init__(self, found=(), cuts=(), not_run: Optional[str] = None, unread=(), changed=(),
                 said: StepWords = COMMIT_STEP_WORDS, revision: str = "HEAD", lasts: bool = False, undetermined=()):
        super().__init__(found)
        self.cuts: List = list(cuts)
        self.not_run, self.lasts = not_run, lasts
        self.unread: List[UnreadFile] = list(unread)
        self.undetermined: List[Undetermined] = list(undetermined)
        self.lone: Dict[Cut, Optional[str]] = {}  # the file of the new side for a result made for a record of these alone
        self.changed: FrozenSet[str] = frozenset(changed)
        self.said, self.revision = said, revision
        self.own: Dict[str, List] = {}

    def noted(self, *files: str) -> List:
        """The records the result of files (one file under its names) carries: those of every result, then its own"""
        return self.cuts + [record for file in dict.fromkeys(files) for record in self.own.get(file, ())]

    def record(self, files: List[UnreadFile]):
        """The one record of these unread files"""
        return not_run_record(self.said.line(self.revision, files), [each.file for each in files])


class _Repository(NamedTuple):
    top: Path  # the repository's root, where git runs (its paths are relative to it)
    prefix: str  # the project root relative to it, with a trailing slash ("" at the root)

    def rel(self, paths) -> FrozenSet[str]:
        """The project-relative paths of those of the repository under the project root"""
        return frozenset(path[len(self.prefix):] for path in paths if path.startswith(self.prefix))

    def diff(self, diff: Diff) -> Diff:
        """diff with its paths project-relative (records of paths outside the project left out)"""
        def own(path):
            return path[len(self.prefix):] if path is not None and path.startswith(self.prefix) else None
        kept = [change._replace(old_path=own(change.old_path), path=own(change.path)) for change in diff.changes]
        return Diff([change for change in kept if change.old_path or change.path])


def base_findings(guard, root: Path, revision: str, commit: str) -> CycleFindings:
    """{file: findings} of the changes since revision (check --base): the working tree against commit, the full id of the
    commit it names (cli_git.commit_named). Every sentence names the revision as typed. A missing id raises a ValueError here:
    to _findings None says that there is no commit to compare with, which passes"""
    base = full_id(commit)
    found = _findings(guard, root, lambda: base, revision, TREE, BASE_STEP_WORDS)
    return found if found is not None else CycleFindings()  # None is a commit's alone: a revision was given


def commit_findings(guard, root: Path, staged: bool) -> Optional[CycleFindings]:
    """{file: findings} of a commit (pre-commit and the hook): the index (staged) or the working tree against HEAD;
    None when the step runs for a language of the project but there is no commit to compare with"""
    if not _step_runs(guard):
        return CycleFindings()
    with SideBySide(2) as asked:  # two reads of git, side by side
        head, repository = asked.submit(head_commit, root), asked.submit(_repository, root)
    return _findings(guard, root, head.result, HEAD, INDEX if staged else WORKTREE, COMMIT_STEP_WORDS, repository)


def leave_out_files_of_no_side(guard, root: Path) -> None:
    """Have the layer check of a commit read the project without the files that git neither tracks nor lists
    (cli_git_revision.ListedFiles.missing), as check <directory> does: pre-commit scans without the .gitignore files. git's
    two lists are those that the comparison asked for (_Sides), where it ran; else they are asked for at the first question.
    Where git gives none, nothing is left out"""
    held: List[Optional[ListedFiles]] = []

    def missing(paths: Iterable[str]) -> FrozenSet[str]:
        if not held:
            try:
                held.append(ListedFiles.of(root))
            except _FAILURES as e:
                write_log("the files that git does not hold are not left out of the layer check: " + _reason(e, [root]), "warning")
                held.append(None)
        return held[0].missing(paths) if held[0] is not None else frozenset()
    guard._checker.on_no_side = missing


def _step_runs(guard) -> bool:
    """Whether the commit-time check (the section, and its commits) is on for a language of the project or of a
    scanned file"""
    return guard._checker.cycle_step_runs(tuple(guard.languages) + tuple(guard.project_map.get("languages") or ()))


def _findings(guard, root: Path, base: Callable[[], Optional[str]], named: str, side: str, said: StepWords,
              repository: Optional[Future] = None) -> Optional[CycleFindings]:
    """{file: findings} of the changes from the revision base gives to side, with the record of a cut of the edges either
    side's graph was read from (CycleFindings.cuts) and the changed files the scan cannot read (CycleFindings.unread);
    None where base gives none (no commit to compare with); where the step could not run, the question for base included,
    its record and the message of its finding (CycleFindings.not_run). base gives the full id of the commit. said: the
    sentences of the road; named: the base as a sentence names it (the line of the log of a commit's step names the id where
    it is known: _written); repository: the pending answer of _repository, when the caller asked for it already"""
    if not _step_runs(guard):
        return CycleFindings()
    places: List = [root, guard.project_path]
    shown = named
    try:
        revision = base()
        if revision is None:
            return None
        shown = _written(revision, named, side)
        found, undetermined, records, unread, changed = _comparison(
            guard, root, (revision, named), side, said.closes.format(revision=named), repository, places)
    except CannotTell:
        raise  # a state that cannot be told stops the command with its sentence (exit 2), never a step not run (IT-3)
    except _FAILURES as e:  # the one place that decides that the step did not run
        reason = _reason(e, places)
        write_log(BASE_NOT_RUN.format(revision=shown, reason=reason), "warning")
        line, message = (sentence.format(revision=shown, reason=reason) for sentence in (
            said.not_run, said.not_run_message))
        untold, old = isinstance(e, HeadUntold), bool(too_old(e))
        if untold:  # its way on stands in place of the retry
            message = f"{line}; {HEAD_WAY_ON}"
        elif old:  # what must change stands before the retry
            message = f"{line}; {NEWER_GIT}{said.again.lstrip('; ')}"
        return CycleFindings(cuts=[not_run_record(line)], not_run=message, lasts=untold or old)
    by_file: Dict[str, List[Violation]] = {}
    for violation in found:
        by_file.setdefault(violation.file, []).append(violation)
    if unread:
        write_log(said.line(named, unread), "warning")
    return CycleFindings(by_file, records, unread=unread, changed=changed, said=said,
                         revision=named, undetermined=undetermined)


def _written(commit: str, named: str, side: str) -> str:
    """The base where a line writes the revision itself: as typed for check --base, the full id for a commit"""
    return named if side == TREE else commit


def _comparison(guard, root: Path, revision: Tuple[str, str], side: str, words: str, repository, places: List) -> tuple:
    """(the findings, the groups that cannot be determined, the records of a cut and of the stated entries that took an import
    of a cycle the change would close (core_stated_cycles), the changed files the scan cannot read,
    the changed files) of the two sides compared; raises what stopped the comparison. An
    error of the removal of the temporary directory afterwards takes the place of neither: it is written to the log.
    revision: the base, and how a sentence names it.
    places receives the places of this machine that the words of an error can name (_reason)"""
    repository = repository.result() if repository is not None else _repository(root)
    places.append(repository.top)
    answer = failure = None
    try:
        with tempfile.TemporaryDirectory(prefix=TEMPORARY) as temp:
            places.append(temp)
            try:
                both = _Sides(guard, repository, revision, side, Path(temp))
                sides = both.compared(words)
                found, undetermined = guard._checker.commit_cycles(*sides) if sides is not None else ([], [])
                # Of two graphs that are equal as they were read no edge was compared (_Sides.compared: equal)
                record = edge_cut(sides[1], guard.project_path, also=sides[0],
                                  renames=sides[2].renames) if sides is not None and not sides[5] else None
                stated = cuts_of_commit(guard._checker, sides[:4] if sides is not None and not sides[5] else None, both.infos,
                                        commits_judge_layers(guard._checker))
                answer = (found, undetermined, ([record] if record is not None else []) + stated, both.unread, both.changed)
            except _FAILURES as e:
                failure = e
    except OSError as e:
        if answer is None and failure is None:  # the directory could not be made
            raise
        write_log("cannot remove the temporary directory of the dependency cycle check: " + _reason(e, places),
                  "warning")
    if failure is not None:
        raise failure
    return answer


def _reason(error: BaseException, places: Iterable) -> str:
    """Why the step did not run, on one line and with no path of this machine: the line of git that says it ("git
    failed: ...", in the words of check --base, cli_git._failure), or the words of another error; a path under one of
    places (the repository, the project, the temporary directory) is named from there, any other absolute path by its
    last name (safe_io.without_machine_paths)"""
    if isinstance(error, subprocess.CalledProcessError):
        said = _failure(error).replace("error: ", "", 1)
    else:
        said = error_reason(error)
    said = without_machine_paths(said, places)
    for name in {Path(place).name for place in places if Path(place).name.startswith(TEMPORARY)}:
        said = said.replace(name, "the temporary directory")
    return said


def place_not_run(guard, found: Optional[CycleFindings], root: Path, own: Iterable[str], under: str = ".",
                  index: Optional[Dict] = None) -> None:
    """Add to found the finding of a step that did not run (CycleFindings.not_run), where there is one, on the file
    core_cycles.step_not_run chooses: own, the files of the run (relative to root), then the files scanned under the
    project-relative path checked (under). The roads that judge a commit all ask it.

    A changed path that is no regular file (a link, a submodule: cli_base.no_regular_files, which index is handed to) is
    none of the run's own files. A link that the scan reads as a source file counts among the scanned files like any
    other: had the step run, it would have judged the file at that path"""
    if found is None or found.not_run is None:
        return
    own = set(own)
    scanned = [info.get("path") for info in guard.project_map.get("files") or ()]
    violation = guard._checker.step_not_run(found.not_run, own - no_regular_files(root, own, index), [
        rel for rel in scanned if isinstance(rel, str) and _lies_under(rel, under)], lasts=found.lasts)
    if violation is not None:
        found.setdefault(violation.file, []).append(violation)


def place_unread(guard, found: Optional[CycleFindings], under: Iterable[str] = (".",),
                 directory: bool = True) -> Dict[str, List[Violation]]:
    """Add to found the findings of the changed files whose new content the scan cannot read (CycleFindings.unread), each
    where core_cycles.placed_unread says among the changed files under the paths checked (under), and give them apart;
    beside each finding its record, and each unread file's own record for its own result (CycleFindings.own). Before them,
    those of the groups that cannot be determined (_place_undetermined). directory: whether the first of under is one. The
    roads that judge a commit all ask it"""
    placed: Dict[str, List[Violation]] = {}
    if found is None:
        return placed
    asked = [rel for rel in found.changed if any(_lies_under(rel, each) for each in under)]
    _place_undetermined(guard, found, tuple(under), directory, asked, placed)
    if not found.unread:
        return placed
    found.own = {each.file: [found.record([each])] for each in found.unread}
    for file, unread in guard._checker.placed_unread(found.unread, asked):
        finding = unread_finding(file, found.said.message(found.revision, unread), unread)
        placed.setdefault(file, []).append(finding)
        found.setdefault(file, []).append(finding)
        found.own.setdefault(file, []).append(found.record(unread))
    return placed


def _place_undetermined(guard, found: CycleFindings, under: Tuple[str, ...], directory: bool, asked: List[str],
                        placed: Dict[str, List[Violation]]) -> None:
    """Add to found, and to placed, the finding of each group of which it cannot be determined whether it is new: on the file
    of a cycle that is found, where that lies under a path checked (under), else on the changed file under it (asked) that
    core_cycles.placed_undetermined gives; where there is none, its record goes to every result (CycleFindings.cuts) and,
    where none carries it, to one of its own (note_the_rest). So does, and no file is asked, that of a group which the road
    counts as old: one that is marked (Undetermined.counted_old: layers behind an unread C++ header, files behind one in
    conflict), on a road that has words for it (StepWords.counted_old). This is the one place where the roads of a commit part on
    such a group"""
    checker = guard._checker
    where = "" if under[0] == "." else f" under {under[0]}"
    none_takes_it = NO_FILE_TAKES_IT.format(under=where) if directory else THE_FILE_TAKES_NONE.format(file=under[0])
    for group in found.undetermined:
        passed = found.said.counted_old if group.counted_old else ""
        if passed:
            rel = None
        elif group.place is not None and any(_lies_under(group.place, each) for each in under):
            rel = group.place
        else:
            rel = checker.placed_undetermined(group, asked)
        if rel is None:
            record = undetermined_record(OLD_SIDE, found.said.undetermined(found.revision, group), passed or none_takes_it,
                                         [group])
            found.cuts.append(record)
            found.lone[record] = group.lone
            continue
        finding = undetermined_finding(rel, found.said.undetermined_message(found.revision, group), group)
        placed.setdefault(rel, []).append(finding)
        found.setdefault(rel, []).append(finding)


def note_the_rest(guard, found: Optional[CycleFindings], results: List, under: str = ".",
                  changed: Iterable[str] = (), directory: bool = True) -> List:
    """Add to the results what none of them says yet of the step, and return in a list the one result made where there is
    none to carry it ([] otherwise). Where the step did not run at all, that (_note_not_run). Where it ran, the unread
    changed files (CycleFindings.unread) that no result names, in one record for the run: on every result
    (note_cut_edges), and, where none carries it, on one result of the first of these files. Such a file has no result of
    its own and no changed file under the path took its finding: it lies outside the path of check --base, or pre-commit
    does not check it (it is staged and another is not). Without this it would pass with no word in the output. So do the
    records of the groups that cannot be determined (OLD_SIDE) and of the stated entries (STATED_RULES) that no result carries, all on the one result: of the first of
    the files such a record names that the new side holds, else of the first changed file under the path, else of the path
    itself. changed: the changed files of the run that are there, in their order (for check --base without the symbolic
    links; for pre-commit git's list, whatever it holds); directory: whether under is a directory"""
    if found is not None and found.not_run is not None:
        return _note_not_run(guard, found, results, under, changed, directory)
    if found is None:
        return []
    alone = [record for record in found.cuts if (record.rule == OLD_SIDE or record.rule in STATED_RULES)
             and not any(record in result.skips for result in results)]
    named = {file for result in results for record in result.skips if record.rule == COMMIT_STEP for file in record.files}
    rest = [each for each in found.unread if each.file not in named]
    if rest:
        record = found.record(rest)
        for result in results:
            note_cut_edges(guard, result, [record])
        if not any(record in result.skips for result in results):
            alone.insert(0, record)
    if not alone:
        return []
    # Of a file that the new side holds: a record can name one that the change renamed or deleted
    place = rest[0].file if rest and alone[0].rule == COMMIT_STEP else found.lone.get(alone[0]) or next(
        (each for each in changed if _lies_under(each, under)), None)
    made = _named_alone(guard, place or under, alone[0],
                        NAMED_PATH_SUMMARY if place is None and directory else NAMED_ALONE_SUMMARY)
    _carry(made, alone[1:])
    return [made]


def _note_not_run(guard, found: CycleFindings, results: List, under: str, changed: Iterable[str],
                  directory: bool) -> List:
    """The record of a step that did not run, where no result of the run carries it: every file checked is of a family whose
    commits are not checked, or there is no result. The switch of a family speaks of the cycles judged for it, not of a
    step that runs for the project and fails, so every result there is takes the record; where there is none, one result
    carries it, and is returned in a list ([] otherwise): of the first file scanned under the path (else of the project),
    and, where the scan holds no source file (a repository of documents), of the first changed file under the path
    (changed: note_the_rest), else of the path itself. So the line is never on standard error alone (the designer, 2026-12-24)"""
    if any(record in result.skips for result in results for record in found.cuts):
        return []
    for result in results:
        _carry(result, found.cuts)
    if results:
        return []
    scanned = sorted(info["path"] for info in guard.project_map.get("files") or () if isinstance(info.get("path"), str))
    named = [each for each in scanned if _lies_under(each, under)] or scanned or [
        each for each in changed if _lies_under(each, under)]
    summary = NAMED_PATH_SUMMARY if directory and not named else NAMED_ALONE_SUMMARY
    return [_named_alone(guard, named[0] if named else under, record, summary) for record in found.cuts]


def _named_alone(guard, rel: str, record, summary: str = NAMED_ALONE_SUMMARY):
    """A result of a file the run did not check (or of the path asked, which summary then says), for the line and the
    record it carries: one no check ran for, which no rule acts on, unless it carries the finding of a rules file that
    cannot be loaded"""
    result = guard.make_result(rel, [], skipped_checks=[record.line()], match_baseline=False)
    result.skips = [*result.skips, record]
    if not result.violations:
        result.summary, result.risk_level = summary.format(rel=rel, path=rel), NOT_CHECKED_LEVEL
        result.go_ahead, result.block_reason = True, None
    return result


def _lies_under(rel: str, under: str) -> bool:
    """Whether a project-relative path is the path checked (under, "." for the root) or lies under it"""
    return under == "." or rel == under or rel.startswith(under.rstrip("/") + "/")


def _repository(root: Path) -> _Repository:
    """Where the project lies: git's answer is two lines, the second empty at the repository's root; any other number of
    them raises (a ValueError), since a project read as the root would match no path of its files"""
    out = run_git(["rev-parse", "--show-toplevel", "--show-prefix"], root, seconds=git_seconds(), cap=list_cap())
    lines = os.fsdecode(out).split("\n")  # a path as every other reader of git's paths reads it
    if len(lines) != 3 or not lines[0] or lines[2]:
        raise ValueError(NO_PLACE)
    return _Repository(Path(lines[0]), lines[1])  # as git gives them: a blank may begin or end a directory's name


def _named_in(revision: str, prefix: str) -> str:
    """The project's place in a revision ("" the index) as a person writes it: `<revision>:<path>`, or `<path> in the
    index` (the project's root named `.`; git's own `:<path>` reads as nothing to a person, IT-3 round 3, L-e)"""
    path = prefix.rstrip("/")
    return f"{revision}:{path}" if revision else f"{path or '.'} in the index"


class _Sides:
    """The scan results of the base side and of the tree side of one check"""

    def __init__(self, guard, repository: _Repository, revision: Tuple[str, str], side: str, temp: Path):
        self.guard, self.repository, self.side, self.temp = guard, repository, side, temp
        self.revision, self.base = revision  # the full id of the base side's commit, and how a sentence names it
        self.scanning = guard._scanner
        self.scan = guard.project_map
        self.now = self.scanning.held_infos()
        self.build_files = _build_file_test(self.scanning, self.scan)
        self.changed: FrozenSet[str] = frozenset()  # of the tree side, and those of them the scan cannot read (compared)
        self.unread: List[UnreadFile] = []
        self.infos: Dict = {}  # the scan entries of the tree side (compared)
        top = repository.top
        with SideBySide(4) as asked:  # the git calls read and do not depend on each other
            calls = {"untracked": asked.submit(untracked_paths, top), "tracked": asked.submit(index_paths, top),
                     "diff": asked.submit(revision_diff, top, self.revision, side == INDEX),
                     "work": asked.submit(index_diff, top) if side == INDEX else None}
            self.untracked = repository.rel(calls["untracked"].result())
            self.tracked = repository.rel(calls["tracked"].result())
            self.diff = repository.diff(calls["diff"].result())
            self.work = repository.diff(calls["work"].result()) if calls["work"] is not None else Diff([])
        if side != TREE:  # the layer check of a commit asks the same two lists (leave_out_files_of_no_side)
            guard._checker.on_no_side = ListedFiles(self.tracked, self.untracked).missing

    def compared(self, words: str):
        """(before, after, the change, the files of before that the scan cannot read, the base side for a group that hangs on a
        file in conflict or None: file_info.InConflict, its files under their new names, whether the two graphs are equal as they
        were read) for core_cycles.commit_cycles; None when they are and no file of the base is in conflict. The changed files
        the scan cannot read (unread) are asked for first: two contents it cannot read alike have equal records"""
        tree, after = self._tree()
        self.infos = tree
        diff = self.diff
        changed = diff.new_paths | (self.untracked if self.side != INDEX else frozenset())
        self.changed = frozenset(changed) & frozenset(tree)
        self.unread = self.guard._checker.unread_changed(self.changed, tree)
        change = CommitChange(self.changed, diff.renames, words)
        if any(self.build_files(path) for path in diff.paths | self.untracked | self.work.paths):
            before, infos, scanner = self._extracted(tree, diff)
        else:
            before, infos, scanner = None, self._base_infos(tree, diff), None
        equal = before is None and self._same_graph(infos, tree, diff)
        old = old_side_infos(infos) if self._changes_what_is_read(tree) else infos
        if equal and old is infos:
            return None
        before = before if before is not None else self.scanning.map_of_infos(infos)
        in_conflict = None if old is infos else InConflict(
            frozenset(diff.renames.get(rel, rel) for rel in infos if old[rel] is not infos[rel]),
            self.scanning.map_of_infos(old, scanner), unread_old(old))
        after = after if after is not None else self.scanning.map_of_infos(tree)
        return before, after, change, unread_old(infos), in_conflict, equal

    def _changes_what_is_read(self, tree: Dict) -> bool:
        """Whether a file that the scan reads on one of the two sides, or a build file, differs between them. A build file that
        differs on the disk alone is no change of the index; nor is a file in a hidden directory one that the scan reads"""
        differs = self.diff.paths | (self.untracked if self.side != INDEX else frozenset())
        return any(rel in tree or self.build_files(rel) or self._would_scan(rel, hidden=True) for rel in differs)

    def _tree(self):
        """(the tree side's per-file results, its scan results or None to build them)"""
        if self.side in (TREE, WORKTREE):  # a scanned file git neither tracks nor lists is on neither side
            keep = self.tracked | self.untracked
            tree = {rel: info for rel, info in self.now.items() if rel in keep}
            return tree, (self.scan if len(tree) == len(self.now) else None)
        work, tracked = self.work, self.tracked
        if any(self.build_files(path) for path in work.paths | self.untracked):
            into = self.temp / "index"
            extract_index(self.repository.top, into)
            scanner = self.scanning.scanner_at(self._project_at(into, ""))
            reuse = {rel: info for rel, info in self.now.items() if rel in tracked and rel not in work.paths}
            tree = infos_at(scanner, reuse)
            tree.update(self._links_kept(None, reuse, tree))
            return tree, self.scanning.map_of_infos(tree, scanner)
        tree = {rel: info for rel, info in self.now.items() if rel in tracked and rel not in work.paths}
        wanted = {change.old_path: change.old_object for change in work.changes
                  if change.old_path in tracked and change.old_mode in REGULAR_FILE_MODES
                  and (change.old_path in self.now or self._would_scan(change.old_path))}
        if not wanted and len(tree) == len(self.now):  # the index holds the scanned files as they are
            return tree, self.scan
        tree.update(self._parsed(wanted, THE_INDEX))
        return tree, None

    def _base_infos(self, tree: Dict, diff: Diff) -> Dict:
        """The base side's per-file results by the content path: the tree's for the tracked files the diff leaves
        alone (an untracked file is not in the base), each file of the base that differs parsed from git's object"""
        infos = {rel: info for rel, info in tree.items() if rel in self.tracked and rel not in diff.paths}
        wanted = {change.old_path: change.old_object for change in diff.changes
                  if change.old_path and change.old_mode in REGULAR_FILE_MODES
                  and (change.old_path in tree or self._would_scan(change.old_path))}
        infos.update(self._parsed(wanted, self.base))
        return infos

    def _extracted(self, tree: Dict, diff: Diff) -> Tuple[Dict, Dict, object]:
        """The base side's scan results over an extraction of the revision (a build file or a .gitignore differs), its
        per-file results, and the scanner of the extraction"""
        into = self.temp / "base"
        extract_revision(self.repository.top, self.revision, into)
        scanner = self.scanning.scanner_at(self._project_at(into, _written(self.revision, self.base, self.side)))
        old_side = {change.old_path for change in diff.changes if change.old_path}
        reuse = {rel: info for rel, info in tree.items() if rel not in old_side and rel not in diff.new_paths}
        infos = infos_at(scanner, reuse)
        infos.update(self._links_kept(self.revision, reuse, infos))
        return self.scanning.map_of_infos(infos, scanner), infos, scanner

    def _project_at(self, into: Path, revision: str) -> Path:
        """The project's place in an extraction of revision ("" for the index), for its scan: a symbolic link that
        leads nowhere or in a loop on its way is not there (removed from the extraction, so the side holds no project
        there, the answer of a side without it: the rule of 2026-12-05, review H2); a place that cannot be told stops
        the command with "cannot access path: <revision>:<path>" as a person writes it, never the temporary directory.
        The link removed is the first on the way from the extraction's root down, so no link was followed to reach it
        and it lies in the extraction; nothing behind it, which can be outside, is removed"""
        place = into.joinpath(*self.repository.prefix.split("/"))
        told = presence(place, into, follow=True)
        if told.answer == CANNOT_TELL:
            raise cannot_tell_error(access_words(_named_in(revision, self.repository.prefix), told.reason), told)
        link = into
        for part in place.relative_to(into).parts if told.answer == ABSENT else ():
            link = link / part
            if path_is_symlink(link):
                link.unlink()
                break
        return place

    def _links_kept(self, revision: Optional[str], reuse: Dict, listed: Dict) -> Dict:
        """The working tree's results of the unchanged tracked files that are symbolic links in the revision (or in
        the index, without one) and that the extraction does not list: a link whose target lies outside the extracted
        tree (outside the repository, or in a submodule) dangles there, while its target is read from the working
        tree as on the content path"""
        links = self.repository.rel(link_paths(self.repository.top, revision))
        return {rel: reuse[rel] for rel in links if rel in reuse and rel not in listed}

    def _would_scan(self, rel: str, hidden: bool = False) -> bool:
        """Whether a scan of the project would list a file at rel that is not there now: a name it reads in scope,
        under no directory the scan skips, and not ignored by the .gitignore files the scan reads. A directory whose name begins
        with a dot, which the scan skips as well, counts as skipped only with hidden (core_scope.skipped_directory):
        the sides of the comparison are built without that rule, as they always were"""
        from headrace.core_scope import skipped_directory
        gitignore = self.scanning._scanner.gitignore
        return (self.scanning._would_list(rel) and skipped_directory(self.scanning.project_path, rel, hidden) is None
                and not (gitignore is not None and gitignore.ignores_path(rel)))

    def _parsed(self, wanted: Dict[str, str], side: str) -> Dict:
        """The per-file results of git's objects, by path, of a side ("HEAD", a revision, "the index"); an object over the
        cap on a source file is never fetched, and its result is the scan's of a file over the cap. One that git does not
        give whole raises (a ValueError): a side without it would be judged as if the file were not there"""
        cap = FILE_KINDS["source"].cap
        objects = objects_of_step(self.repository.top, sorted(set(wanted.values())), cap)
        lost = next((rel for rel in sorted(wanted) if wanted[rel] in objects.not_given), None)
        if lost is not None:
            raise ValueError(NO_CONTENT.format(file=lost, side=side))
        held = objects.held
        return {rel: self.scanning.over_cap(rel, held[name].size, cap) if isinstance(held[name], OverCap)
                else self.scanning.parsed(rel, held[name]) for rel, name in wanted.items()}

    @staticmethod
    def _same_graph(infos: Dict, tree: Dict, diff: Diff) -> bool:
        """Whether the two sides hold the same files, and each that differs gives the same graph record but for its
        measures (scan_cache._graph_record): the two file graphs are then equal"""
        from headrace.scan_cache import _graph_record
        if set(infos) != set(tree) or diff.renames:
            return False
        return all(_graph_record(infos[rel]) == _graph_record(tree[rel]) for rel in diff.paths if rel in infos)


def _build_file_test(scanning, scan: Dict):
    """A test of whether a project-relative path is a build file the scan reads: the manifests of the resolution
    indexes of the families the scan covers, a .gitignore when the scan reads them, and for JS/TS every
    tsconfig*.json and jsconfig*.json and each file the alias configurations extend or reference (as the scan's model
    and the alias reader's last build name them)"""
    from headrace.js_aliases import named_configuration_files
    from headrace.languages import family_suffixes
    from headrace.resolution import RESOLUTION_INDEXES
    from headrace.build_file_patterns import matches_build_file
    suffixes = set(scanning._scanner.supported_extensions)
    patterns = tuple(pattern for family, index in RESOLUTION_INDEXES.items()
                     if family_suffixes(family) & suffixes for pattern in index.manifests)
    patterns += JS_CONFIGURATIONS if family_suffixes("js") & suffixes else ()
    named = set((scan.get("js_aliases") or {}).get("files") or ()) | set(
        named_configuration_files(scanning.project_path))
    reads_gitignore = scanning._scanner.gitignore is not None

    def test(rel: str) -> bool:
        name = rel.rsplit("/", 1)[-1]
        return (reads_gitignore and name == ".gitignore") or rel in named or matches_build_file(name, patterns)
    return test


def joined(guard, result, found: List[Violation], name: Optional[str] = None):
    """result with the findings joined: they count as every other finding, new against a baseline in use (the base
    revision plays the baseline's part for this kind), the other findings' marks and counts kept. name: the file the
    joined result is of, where it is not result's (with_base_cycles; _notes_under)"""
    if not found:
        return result
    counts = getattr(result, "baseline", None)
    _mark_new(guard, found)  # a result no check ran for has no counts, and its finding is new all the same
    if counts is not None:
        counts = dict(counts, new=counts.get("new", 0) + len(found))
    made = guard.make_result(name or result.file, list(result.violations) + list(found),
                             _notes_under(guard, result, name), match_baseline=False)
    made = carried(guard, made, result)  # the second opinion of the file's check, where the rules name one
    for key, value in result.__dict__.items():
        made.__dict__.setdefault(key, value)
    made.thresholds = getattr(result, "thresholds", made.thresholds)
    made.analysis_mode = getattr(result, "analysis_mode", None)  # how the check read the file (step 5b)
    if counts is not None:
        made.baseline = counts
    return made


def _notes_under(guard, result, name: Optional[str]) -> List[str]:
    """The skipped_checks of result for a result under name (None: its own file's), true of the file name: a note of
    what result's file is exempt from or left out for begins with that file's path, a check name is exempt from has
    the note of its exemption, and a cut name is exempt from leaves with its record (_exempt_cuts_dropped)"""
    notes = list(result.skipped_checks)
    if name is None:
        return notes
    checker = guard._checker
    kept = checker._exempt_cuts_dropped(name, result.skips)
    gone = {record.line() for record in result.skips if record not in kept}
    own = {*exempt_notes(checker.partly_exempt(result.file), []), *(checker.left_out_mark(result.file) or ())[:1]}
    notes = [f"{visible(result.file)}: {note}" if note in own else note for note in notes if note not in gone]
    return exempt_notes(checker.partly_exempt(name), notes)


def _mark_new(guard, found: List[Violation]) -> None:
    """Mark the findings new where a baseline is in use, whatever result they come to stand in"""
    state = guard._checker.baseline_state()
    if state is not None and state[1] is not None:
        for violation in found:
            violation.baseline = NEW


def can_hold_cycles(guard, result) -> bool:
    """Whether a finding of the step can be joined to a result: whether the file it is the result of can take one. The
    result of a changed link is that of the file it leads to (N-99), whose exemption would drop a finding placed on the
    link; such a finding stands in a result of the link's own (own_result; for a named link, with_base_cycles)"""
    return guard._checker._takes_cycle_finding(result.file)


def own_result(guard, rel: str, found: List[Violation]):
    """The result of a file the run has no result for, with its findings alone (as the r section's project findings
    get one), each new against a baseline in use"""
    _mark_new(guard, found)
    return guard.make_result(rel, list(found), match_baseline=False)


def with_base_cycles(guard, root: Path, under: str, results: List, base) -> tuple:
    """(results with the findings of the changes since base's revision joined, each finding's file whose result
    had none added, the files with a finding, or named alone: note_the_rest): check --base shows a finding whose file lies under the path checked
    (under: its project-relative path, "." for the root), whether or not that file changed. Where the step did not run,
    or not for a changed file, and a named link's file can take no finding, the one result is under the link's name,
    base.target"""
    if base is None:
        return results, frozenset()
    every = base_findings(guard, root, base.revision, base.commit)
    held = {result.file for result in results}
    place_not_run(guard, every, root, held, under=under)
    link = base.target if results and not base.is_dir and base.target != under else None  # results[0] is of its file
    paths = (under,) if link is None else (under, link)
    on_link = place_unread(guard, every, paths, base.is_dir).get(link, [])
    if link is not None and not can_hold_cycles(guard, results[0]):
        # A named link to a file that can take no finding of a cycle: that exemption speaks of cycles that are found, so
        # the finding of a step that did not run stands on the link, in an answer of the link's own beside what the
        # check of the file found (the designer's answer (b) of 2026-12-24). It is an error: the answer never passes
        if every.not_run is not None:
            place_not_run(guard, every, root, (), under=link)
            on_link = every.get(link, [])
        if on_link:
            own = joined(guard, results[0], on_link, link)
            note_cut_edges(guard, own, every.noted(*paths))
            return [own], frozenset({link})
    found = {rel: own for rel, own in every.items() if _lies_under(rel, under)}
    if on_link:  # the link's file can take it: the one result holds it, on the link's own path
        found[results[0].file] = found.get(results[0].file, []) + on_link
    shown = [joined(guard, result, found.get(result.file, [])) for result in results]
    shown += [own_result(guard, rel, own) for rel, own in sorted(found.items()) if rel not in held]
    for result in shown:  # a cut of the edges compared, or the step that did not run, or not for a file
        note_cut_edges(guard, result, every.noted(result.file, *paths[1:]))
    alone = note_the_rest(guard, every, shown, under, sorted(base.changed), base.is_dir)
    if alone and shown and not base.is_dir:  # the answer about one file is its one result, whatever its family checks
        _carry(shown[0], alone[0].skips)
        alone = []
    return shown + alone, frozenset(found) | {result.file for result in alone}


def note_cut_edges(guard, result, cuts: List) -> None:
    """Add the records of cuts (CycleFindings.cuts: a cut of the edges the commit-time cycle step compared, or the step
    that did not run) to the skips of a result whose family's commits are checked (the section and its commits on; a
    file of no language by the shared rules), and their notes to its
    skipped_checks, each once, as visible writes them (result_notes.not_yet_named, which the cycle step of a check
    asks too); through the one gate of cuts (CoreChecker._exempt_cuts_dropped), so a file exempt
    from every check a cut leaves short names neither its record nor its line, as in every other result of the file
    (finding k3prod-3); the record of the step that did not run passes that gate"""
    checker = guard._checker
    if cuts and checker.cycle_step_runs([checker.language_of(result.file) or ""]):
        _carry(result, checker._exempt_cuts_dropped(result.file, cuts))


def _carry(result, cuts: List) -> None:
    """Add these records to a result, with their lines, each once"""
    records, lines = not_yet_named(cuts, result.skips, result.skipped_checks)
    result.skipped_checks = [*result.skipped_checks, *lines]
    result.skips = [*result.skips, *records]


def warn_cut_edges(notes) -> None:
    """The note of a cut of the edges an output read (guard_analysis.edge_note, an export's notes), one warning line for each
    on stderr, as the command line says its other warnings: a diagram's comment is not seen once it is drawn"""
    for note in notes or ():
        print(visible(f"warning: {note}"), file=sys.stderr)


def note_no_commit(guard, result) -> None:
    """Add NO_COMMIT_NOTE to the skipped_checks of a checked file's result when the commit-time check (the section,
    and its commits) is on for its family (the step did not run for want of a commit to compare with)"""
    checker = guard._checker
    if checker.cycle_step_runs([checker.language_of(result.file) or ""]):
        result.skipped_checks = list(result.skipped_checks) + [NO_COMMIT_NOTE]
