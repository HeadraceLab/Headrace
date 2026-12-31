"""
Core cycles - the dependency_cycle step of the check of a source (a mixin of CoreChecker): a cycle between files that
writing the code would newly close

"Before" is the file graph of the last scan, "after" the file graph of the scan as it would be once the file holds the
code (ProjectScanning.map_with, handed in by Headrace as scan_with); both are searched by the cycle search
visualize_cycles uses (_cycle_edges: a Rust edge to an ancestor module's file and an edge only test code makes count
for no cycle; a cycle holding a C++ pair that includes each other under exclusive conditions is not one). A group is a
strongly connected component of the graph that holds a cycle the search reports. The write gets one finding for each
group of after that is not contained in one group of before; with dependency_cycles.layers, the same rule holds for the
layer graph (DependencyChecker.layer_edges). Code equal to the file's content in the scan makes no finding and costs
no search (map_with gives None), so a check of a file on disk makes none: it hands the scan the file's own bytes, which
the scan holds (code about to be written is handed as the UTF-8 bytes safe_write would write).

The same rule judges a commit and the changes since a revision (commit_cycles, for cli_cycles): before is the scan of
the base revision, after the scan of what is committed or checked, a file git reports as renamed is one file under its
new path, and each new group's finding is placed on one file of the group (_placed), at the level of that file's
family; a file whose family has dependency_cycles.commits: false takes none, as one with the section off, while the
check of code about to be written still runs for it. A commit-time step that did not run is a finding as well
(step_not_run; the designer's answer 8 (b) of 2026-12-20): the step is the only judge of new cycles at a commit. So is a
changed file whose new content the scan cannot read (UnreadFile, unread_finding; the designer's F1 (a) of 2026-12-26): the
step ran without its imports, so it did not run for that file.

A file of the OLD side that the scan cannot read has no import in the graph before, so a group that is old can look new
(ledger row N-439). OldSide answers that for a group: old, where a group of the certain graph holds it; it cannot be determined,
where one does once every import is added that the old side could have had, whatever its unread files held that agrees with
what is known of them; else certainly new. The imports added are those of the unread files themselves, and those of other
files whose import an unread one may have moved (_CoreCycles._may_import). Three graphs stand behind that: the graph before as
it was read; the possible one, with every import added; and the certain one, without the imports whose being there depends on
what an unread file holds (_CoreCycles._includes_in_doubt). What the old side held lies between the last two.

The first and the last hold the same groups of files. Of layers they can differ: a group can hang on an include of a C++ header
that could not be read, and had that header been test code, the include would have passed it over. Such a group cannot be
determined either, and the answer is marked (Judged.counted_old). What a road does with it is the road's (the designer's answer
of 2026-12-28, section 5): a commit and a write count it as old, with a line and a record (COUNTED_AS_OLD), since every commit
that is compared would be refused otherwise for as long as HEAD holds the header unread; check --base refuses it as every group
that cannot be determined, so that its exit status is no pass. The roads of a commit part in one place,
cli_cycles._place_undetermined, by StepWords.counted_old.

A file that holds a whole merge conflict cannot tell what it held, also where the scan reads it, with the imports of both sides
(the designer's letter of 2026-12-28, section 3; ledger row N-459). So a cycle of files that hangs on one is asked of a second old
side, in which that file cannot be read (file_info.InConflict). Before a write its answer stands (_new_file_cycles). A commit asks
both (_judged_behind_marks): what the old side as it was read refuses stays refused, as undetermined where the second cannot tell,
and what it holds for old is counted as old there, with a line, and refused by check --base.
"""
import posixpath
from typing import Callable, Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Set, Tuple

from .budgets import heavy_words
from .checkers.base import Violation, ruled
from .core_findings import BY_NAME, KIND
from .core_report import group_sentence
from .cycle_search import shortest_cycle, shortest_path, strong_groups
from .cpp_files import is_cpp_test_path
from .cpp_index import is_cpp_path, parse_include
from .file_info import InConflict, UnreadOld, names_word
from .language_table import language_family_row, read_by_ast
from .languages import language_family
from .resolution import edge_cut
from .result_notes import COMMIT_STEP, OLD_SCAN, Cut, cut, cuts_in_hand, not_yet_named
from .visible import SHOWN_LINE_CHARS, bounded_names, cut_text
from .visible import noun_for, verb_for

SECTION = BY_NAME[KIND.dependency_cycle].section
# The default severity of a file's family (the row's cells: one per family)
FAMILY_SEVERITY = {family: severity for family, severity, _ in BY_NAME[KIND.dependency_cycle].severity_by_family}
# The row's default, for a language of no family (a language a test or a caller names that the table does not hold)
DEFAULT_SEVERITY = BY_NAME[KIND.dependency_cycle].severity
# The defaults of the section's switch, layer option and switch of the commit-time check (the table of keys states
# them)
DEFAULT_ENABLED, DEFAULT_LAYERS, DEFAULT_COMMITS = True, False, True
MESSAGE = "this change closes a circular dependency: {cycle}{group}"
LAYER_MESSAGE = "this change closes a circular dependency between layers: {cycle}{group}"
# The words that begin the message of a write, of a commit (pre-commit and the hook) and of the changes since a
# revision (check --base)
WRITE_WORDS = "this change closes a circular dependency"
COMMIT_WORDS = "this commit closes a circular dependency"
BASE_WORDS = "the changes since {revision} close a circular dependency"
# The note of the layer option in a project with no layer configured (as "layer dependencies (no layers configured)")
NO_LAYERS_NOTE = "dependency cycles between layers (no layers configured)"
SUGGESTION = ("move what the files share to a file of its own, or turn one of the dependencies round "
              "(explain_violation dependency_cycle)")
# The commit-time step that did not run, for a commit and for the changes since a revision: the line of its record
# (not_run_record), and the message of its finding (step_not_run), which adds how to retry; each quoted whole
COMMIT_NOT_RUN = "the dependency cycle check of this commit did not run: {reason}"
BASE_NOT_RUN = "the dependency cycle check of the changes since {revision} did not run: {reason}"
COMMIT_NOT_RUN_MESSAGE = "the dependency cycle check of this commit did not run: {reason}; run the commit again"
BASE_NOT_RUN_MESSAGE = ("the dependency cycle check of the changes since {revision} did not run: {reason}; "
                        "run the check again")
# The same step for a changed file, or for several, whose new content the scan cannot read: the line of the record
# (not_run_record); the message of the finding adds the way out (StepWords)
COMMIT_UNREAD = ("the dependency cycle check of this commit did not run for {files}: the scan cannot read this content "
                 "({reason})")
COMMIT_UNREAD_SEVERAL = ("the dependency cycle check of this commit did not run for {files}: the scan cannot read their "
                         "content (the first: {reason})")
BASE_UNREAD = ("the dependency cycle check of the changes since {revision} did not run for {files}: the scan cannot read "
               "this content ({reason})")
BASE_UNREAD_SEVERAL = ("the dependency cycle check of the changes since {revision} did not run for {files}: the scan "
                       "cannot read their content (the first: {reason})")
NOT_RUN_SUGGESTION = ("run it again, since a call of git can fail once and work the next time; where it keeps failing, "
                      "mend what the message names, or switch the check of commits off with "
                      "dependency_cycles.commits: false (explain_violation dependency_cycle)")
# The same where git answered, and what it answered lasts (cli_git_revision.HeadUntold)
NOT_RUN_LASTS_SUGGESTION = ("do what the message says, or switch the check of commits off with "
                            "dependency_cycles.commits: false (explain_violation dependency_cycle)")
# An unread file: git answered, and a state that lasts is not mended by running it again; a reading that passed its limit
# (file_info.FileInfo.transient) can be
UNREAD_SUGGESTION = ("mend what keeps the scan from reading the content (the message says what), or switch the check of "
                     "commits off with dependency_cycles.commits: false (explain_violation dependency_cycle)")
UNREAD_ONCE_SUGGESTION = ("run it again, since the reading can pass its limits once and stay within them the next time; "
                          "where it keeps failing, split the file, or switch the check of commits off with "
                          "dependency_cycles.commits: false (explain_violation dependency_cycle)")
# The level of that finding, decided here alone (the designer's letter 5 (b) of 2026-12-24, which reads the "Block" half
# of his answer 8 as governing): the level a project or a family has speaks of a cycle that was found, and a step that
# did not run found nothing. The only judge of new cycles is missing for a reason of the machine, so the commit is
# refused; the person runs it again, or switches the check off for commits. It is the level too of a group of which the step
# cannot tell whether it is new (the designer's letter of 2026-12-27, section 1): the judge cannot answer for that group
# because one old file could not be read, the same absence, narrower in scope
NOT_RUN_LEVEL = "error"
# A group of which it cannot be determined whether it is new (OldSide): what (the files, or the layers), when, and why: which
# files of the old side the scan cannot read, and where it tried; and the files in conflict that it reads, whose text cannot tell
# what they held (undetermined_words; the designer's words of 2026-12-28)
CANNOT_TELL = ("it cannot be determined whether {what} already depended on each other in a circular dependency{between} before "
               "{change}: {why}")
NOT_READ = "{files} could not be read as {was} {where} ({reason})"
NOT_TOLD = "what {files} held before this change cannot be determined ({reason})"
# The same at a commit and since a revision, which are looked for in a revision
NOT_TOLD_THERE = "what {files} held before {change} cannot be determined {where} ({reason})"
NO_FINDING = "no finding is made of it"
# The same where the graph before as it was read holds the group and the certain one does not, or not the one in which a file in
# conflict cannot be read (Judged.counted_old), on a road that passes it
COUNTED_AS_OLD = ("the circular dependency was counted as old and no finding is made of it; this is a stated limit and not a "
                  "pass")
NO_FILE_TAKES_IT = NO_FINDING + ", since no changed file{under} can take one"
# Where one file is checked, under which no file lies: it did not change, or it is one that takes no finding of a cycle
THE_FILE_TAKES_NONE = NO_FINDING + ", since {file} is no changed file that can take one"
UNDETERMINED_SUGGESTION = (
    "a circular dependency that the revision compared with already has is no finding once its files can be read there; switch "
    "the check of commits off with dependency_cycles.commits: false for as long as the message says, or break the circular "
    "dependency (explain_violation dependency_cycle)")
# The same where a file in conflict is among them
CONFLICT_SUGGESTION = UNDETERMINED_SUGGESTION.replace("can be read there", "can be read there and hold no merge conflict")
# The step of code about to be written on content the scan cannot read (its entry's parse_error): it compared a graph
# with no edge of the file (_hand_unread_entry; ledger row N-17)
UNREAD_WORDS = "the scan cannot read this content ({reason})"
UNREAD_CONSEQUENCE = "a dependency cycle that writing it would close is not found"
Groups = List[FrozenSet[str]]
# The answers of OldSide for a group of the new side
OLD, UNDETERMINED, CERTAINLY_NEW = "old", "cannot be determined", "certainly new"
PACKAGE_INIT = "__init__.py"


class UnreadFile(NamedTuple):
    """A changed file whose content the scan cannot read: its path, the parse_error of its scan entry, and whether that
    can pass the next time (file_info.FileInfo.transient). Of the old side also a file in conflict that the scan reads
    (in_conflict), which counts as one that it cannot read (scan_cache.old_side_infos), with the reason for that"""
    file: str
    reason: str
    transient: bool
    in_conflict: bool = False


class StepWords(NamedTuple):
    """The sentences of the commit-time step on one road, a commit or the changes since a revision ({revision})"""
    closes: str  # the words that begin the message of a cycle that was found
    not_run: str  # the line of a step that did not run, and the message of its finding
    not_run_message: str
    unread: str  # the line of an unread changed file, and of several
    unread_several: str
    mend: str  # what the message of its finding adds: the way out of a state that lasts, for one file and for several,
    mend_several: str
    again: str  # and of one that can pass
    change: str  # what is compared, and its old side, as the sentence of a group that cannot be determined names them
    where: str
    # What the message of its finding adds: the way out where the cycle is old ({state}: what is true of the files that leave it open
    # in a revision that tells; {them}: these files)
    old: str
    # What the line of a group adds that the graph before as it was read holds, while what a file of it held cannot be told
    # (Undetermined.counted_old), on a road that passes it; empty on one that refuses it
    counted_old: str = ""
    # What the message of its finding adds where a file in conflict is among the files that leave it open: the ways out of a sound
    # file that is taken for one, which no setting that leaves files out of the checks ends (the designer's letter of 2026-12-29)
    sound: str = ""

    def line(self, revision: str, files: List[UnreadFile]) -> str:
        """The line of these unread files, in one sentence: one is named whole, of several the first ones
        (visible.bounded_names), with the reason of the first"""
        one = len(files) == 1
        named = files[0].file if one else bounded_names(each.file for each in files)
        return (self.unread if one else self.unread_several).format(
            revision=revision, files=named, reason=cut_text(files[0].reason, SHOWN_LINE_CHARS))

    def message(self, revision: str, files: List[UnreadFile]) -> str:
        """The message of their finding: the line and the way out"""
        if all(each.transient for each in files):
            return self.line(revision, files) + self.again
        return self.line(revision, files) + (self.mend if len(files) == 1 else self.mend_several)

    def undetermined(self, revision: str, group: "Undetermined") -> str:
        """The sentence of a group of which it cannot be determined whether it is new"""
        return undetermined_words([group], self.change.format(revision=revision), self.where.format(revision=revision), NOT_TOLD_THERE)

    def undetermined_message(self, revision: str, group: "Undetermined") -> str:
        """The message of its finding: the sentence, that another run can tell where every unread file was stopped by a limit,
        and the way out, which stands here since pre-commit prints no suggestion"""
        marked, count = [each.in_conflict for each in group.unread], len(group.unread)
        state = " and ".join((["can be read"] if not all(marked) else [])
                             + ([f"{verb_for(count, 'holds', 'hold')} no merge conflict"] if any(marked) else []))
        return (self.undetermined(revision, group) + (self.again if all(each.transient for each in group.unread) else "")
                + self.old.format(revision=revision, state=f"the {noun_for(count, 'file')} {state}", them=noun_for(count, "it", "them"))
                + (self.sound if any(marked) else ""))


COMMIT_STEP_WORDS = StepWords(COMMIT_WORDS, COMMIT_NOT_RUN, COMMIT_NOT_RUN_MESSAGE, COMMIT_UNREAD, COMMIT_UNREAD_SEVERAL,
                              "; mend the file and run the commit again", "; mend the files and run the commit again",
                              "; run the commit again", "this commit", "in HEAD",
                              "; if the circular dependency is old, commit once with dependency_cycles.commits: false, else break "
                              "the circular dependency", counted_old=COUNTED_AS_OLD)
BASE_STEP_WORDS = StepWords(BASE_WORDS, BASE_NOT_RUN, BASE_NOT_RUN_MESSAGE, BASE_UNREAD, BASE_UNREAD_SEVERAL,
                            "; mend the file and run the check again", "; mend the files and run the check again",
                            "; run the check again", "the changes since {revision}", "in {revision}",
                            "; if the circular dependency is old, compare with a revision in which {state}, or set "
                            "dependency_cycles.commits: false for as long as {revision} holds {them}, else break the circular "
                            "dependency",
                            sound="; for a sound file that shows the lines of a merge conflict in its comments, change the comment "
                            "(which helps once the revision compared with has the change), leave the file out with scope, or set "
                            "dependency_cycles.commits: false")


class Undetermined(NamedTuple):
    """A group of the new side of which it cannot be determined whether it is new (OldSide)"""
    members: FrozenSet[str]  # its files, or its layers
    layers: bool
    unread: Tuple[UnreadFile, ...]  # the files of the old side that could not be read, or are in conflict, by their old names
    # Of a commit (commit_cycles): the file on which a finding of the group stands by the rule of a cycle that is found, or
    # None, and the line of an import there that the old side AS IT WAS READ lacks. It may still be an old import, one that the
    # unread file kept from being read: nobody should take it for the new one. 0 where the finding stands elsewhere, and of
    # layers. Then the changed files asked where place gives none under the path checked (placed_undetermined): the unread
    # files under their new names, and those of the group; and the file on which a result made for the record alone stands: the
    # first of files() that the new side holds, or None
    place: Optional[str] = None
    line: int = 0
    unread_now: Tuple[str, ...] = ()
    own: Tuple[str, ...] = ()
    lone: Optional[str] = None
    counted_old: bool = False  # Judged.counted_old

    def files(self) -> Tuple[str, ...]:
        """Every file that its sentence names or only counts, the files of its record: those of the group (of a group of layers
        none) and the unread ones, these under the names the sentence gives them, which are those of the old side. The two are
        one list here; the sentence tells them apart"""
        return tuple(sorted({each.file for each in self.unread}.union(() if self.layers else self.members)))


class CommitChange(NamedTuple):
    """What a commit or the changes since a revision change (cli_cycles): the paths of the tree side that differ from
    the base side, added ones included; {base path: tree path} of the files git reports as renamed; the words that
    begin the message (COMMIT_WORDS, BASE_WORDS)"""
    changed: FrozenSet[str]
    renames: Dict[str, str]
    words: str


class _Graph(NamedTuple):
    """A file graph searched as visualize_cycles searches it: its adjacency, groups, each group's reported cycle by
    its smallest file, and the C++ exclusive pairs"""
    graph: Dict[str, List[str]]
    groups: Groups
    reported: Dict[str, List[str]]
    pairs: set


class Added(NamedTuple):
    """Imports of each of sources to each of targets (but to itself) that the old side may have had or not, since the scan
    cannot read file: those the graph before lacks (OldSide.may_import), or those it holds (in_doubt). In the graph of the
    layers sources and targets are layers"""
    sources: FrozenSet[str]
    targets: FrozenSet[str]
    file: str


class Judged(NamedTuple):
    """The answer of OldSide for a group, and the unread files on which it hangs (UNDETERMINED), as the old side names them;
    counted_old: whether it is one that the graph before as it was read holds and the certain graph does not, which a commit and
    a write count as old; of a commit also one behind a file in conflict that the graph before as it was read holds
    (_judged_behind_marks). That is a mark and no outcome of its own, so that a road which does not ask it passes
    nothing in silence"""
    outcome: str
    unread: Tuple[str, ...] = ()
    counted_old: bool = False

    @property
    def is_old(self) -> bool:
        return self.outcome == OLD


class _PossibleEdges:
    """The edges of the possible old side, under the names of the new one: asked with `in`, as a set of pairs"""

    def __init__(self, known: Set[Tuple[str, str]], added: Iterable[Tuple[FrozenSet[str], FrozenSet[str]]]):
        self._known, self._targets = known, {}
        for sources, targets in added:
            for source in sources:
                self._targets.setdefault(source, []).append(targets)

    def __contains__(self, edge: Tuple[str, str]) -> bool:
        source, target = edge
        return edge in self._known or any(target in targets for targets in self._targets.get(source, ()))


class OldSide:
    """The old side of a comparison, for one graph (the files or the layers): edges and groups, those of the graph before as it
    was read; may_import gives the imports that an unread file may have had or moved (Added), asked at most once, and not
    before a group is not old; in_doubt gives the imports that the graph before holds and whose being there depends on what an
    unread file holds, asked at most once, for the certain graph; renamed, {old name: new name} of the files the change
    renames. Asked with the new names.

    edges and groups are those of the possible old side, every added import in it: a certainly new cycle is one that holds
    an edge it does not have (new_cycle, _CoreCycles._placed). A group of it holds a group of the graph before, or an added
    import that lies on a cycle: a C++ pair that includes each other under exclusive conditions alone stays none"""

    def __init__(self, edges: Iterable[Tuple[str, str]], groups: Groups, may_import: Callable[[], Iterable[Added]],
                 renamed: Dict[str, str], in_doubt: Callable[[], Iterable[Added]] = tuple):
        self._known, self._known_groups, self._may_import, self._renamed = set(edges), list(groups), may_import, renamed
        self._imports_in_doubt = in_doubt
        self._old = [self._under_new_names(group) for group in self._known_groups]
        # The graph before as it was read, under the new names (the place of an undetermined group's finding goes by it)
        self.read_edges = {(renamed.get(a, a), renamed.get(b, b)) for a, b in self._known}
        self.read_groups = self._old
        self._sure: Optional[Tuple[List[Added], Set[Tuple[str, str]], Groups]] = None
        self._held: Optional[Tuple[_PossibleEdges, List[Tuple[FrozenSet[str], Tuple[str, ...]]]]] = None

    def judged(self, group: FrozenSet[str]) -> Judged:
        read = not _new_groups(self._old, [group])
        if read and not self.in_doubt(group):
            return Judged(OLD)
        unread = next((unread for held, unread in self._possible()[1] if group <= held), None)
        return Judged(CERTAINLY_NEW) if unread is None else Judged(UNDETERMINED, unread, read)

    def in_doubt(self, group: FrozenSet[str]) -> bool:
        """Whether the graph before holds the group and the certain graph does not"""
        return not _new_groups(self._old, [group]) and bool(_new_groups(
            [self._under_new_names(held) for held in self._certain()[2]], [group]))

    @property
    def certain_edges(self) -> Set[Tuple[str, str]]:
        """The edges that the old side had whatever its unread files held"""
        return {(self._renamed.get(a, a), self._renamed.get(b, b)) for a, b in self._certain()[1]}

    def _certain(self) -> Tuple[List[Added], Set[Tuple[str, str]], Groups]:
        """(the imports in doubt, the edges of the certain graph, its groups), under the old names. A group of it lies in one of
        the graph before: a C++ pair that includes each other under exclusive conditions alone is none here either"""
        if self._sure is None:
            doubt = list(self._imports_in_doubt())
            edges = self._known - {(source, target) for each in doubt for source in each.sources for target in each.targets}
            groups = self._known_groups if edges == self._known else [
                component for component in strong_groups(edges)[1] if not _new_groups(self._known_groups, [component])]
            self._sure = (doubt, edges, groups)
        return self._sure

    @property
    def edges(self) -> _PossibleEdges:
        return self._possible()[0]

    @property
    def groups(self) -> Groups:
        return [group for group, _ in self._possible()[1]]

    def _under_new_names(self, names: Iterable[str]) -> FrozenSet[str]:
        return frozenset(self._renamed.get(name, name) for name in names)

    def _possible(self) -> Tuple[_PossibleEdges, List[Tuple[FrozenSet[str], Tuple[str, ...]]]]:
        """(the edges, [(a group, the unread files of the imports inside it that the certain graph lacks)]). The search runs over
        one node for each set of targets, from the importers to it and from it to the targets, not over each pair"""
        if self._held is None:
            added = list(self._may_import())
            nodes: Dict[FrozenSet[str], str] = {}
            edges = list(self._known)
            for each in added:
                if each.targets not in nodes:
                    nodes[each.targets] = f"\0{len(nodes)}"  # no path holds a NUL
                    edges += [(nodes[each.targets], target) for target in each.targets]
                edges += [(source, nodes[each.targets]) for source in each.sources]
            own = frozenset(nodes.values())
            groups = []
            for component in strong_groups(edges)[1]:
                members = component - own
                unread = {each.file for each in (*added, *self._certain()[0]) if self._adds_within(each, members)}
                if unread or any(group <= members for group in self._known_groups):
                    groups.append((self._under_new_names(members), tuple(sorted(unread))))
            self._held = (_PossibleEdges(self.read_edges, [(self._under_new_names(each.sources),
                                                            self._under_new_names(each.targets)) for each in added]), groups)
        return self._held

    def _adds_within(self, each: Added, members: FrozenSet[str]) -> bool:
        """Whether one of these imports lies inside members, and the certain graph lacks it"""
        targets, certain = each.targets & members, self._certain()[1]
        return any(source != target and (source, target) not in certain
                   for source in each.sources & members for target in targets)


class _CoreCycles:
    """The dependency_cycle step of CoreChecker"""

    # Set by Headrace: (rel, bytes, scan results) -> (the scan results, the scan results with the file holding the bytes, the
    # files of the first that the scan cannot read, scan_cache.unread_old, and the old side for a cycle through a file in
    # conflict or None, file_info.InConflict),
    # or None when the bytes are the file's scanned content or the scan would not read the file (map_with)
    scan_with = None
    held_infos = staticmethod(dict)  # Set by Headrace: the scan entries of the files, path by path (scan_cache.held_infos)

    def _check_cycles(self, rel: str, data: bytes, language: str, project_map: Dict,
                      skipped: Optional[List[str]] = None) -> List[Violation]:
        """The dependency_cycle findings of rel, a file of language, holding data, the bytes that are or would be on
        disk (none when the section's switch is off, or without scan_with: pre-commit hands none in); with the layer
        option and no layer configured, the layer part does not run (its note: _cycle_layer_notes). When the step
        runs, the check in hand receives the record of a cut of the edges it compares, before and after the write
        (resolution.edge_cut), and skipped its line, at the step's place, unless the check holds that record already
        (the scan's map handed it: its line has its place); where the scan cannot read the data, the check in hand
        gets the record of that (_hand_unread_entry), and so it does where it cannot be determined whether a group is new, of
        which no finding is made (_hand_undetermined)"""
        maps = self._cycle_maps(rel, data, language, project_map)
        if maps is None:
            return []
        settings = self.rules_for_language(language).get(SECTION) or {}
        layers = settings.get("layers", DEFAULT_LAYERS) is True
        before, after, unread, in_conflict = maps
        self._hand_unread_entry(rel, data, language)
        if skipped is not None:
            record = edge_cut(after, self.project_path, also=before)
            if record is not None:
                lines = not_yet_named([record], cuts_in_hand(), skipped)[1]  # asked before the record is handed
                cut(record)  # the record, with its note, named in the result of the check in hand
                skipped.extend(lines)
        severity = settings.get("severity") or FAMILY_SEVERITY.get(language_family(language), DEFAULT_SEVERITY)
        found, undetermined = self._new_file_cycles(rel, before, after, unread, severity, in_conflict)
        if layers and self.dep_checker.layers:
            more = self._new_layer_cycles(rel, before, after, unread, severity)
            found, undetermined = found + more[0], undetermined + more[1]
        self._hand_undetermined(undetermined)
        from .core_stated_cycles import cuts_of_write
        for record in cuts_of_write(self, rel, maps, layers):
            cut(record)
        return found

    def _cycle_maps(self, rel: str, data: bytes, language: str, project_map: Dict) -> Optional[Tuple]:
        """(the scan results before, after, the files of before that the scan cannot read, the old side for a cycle through a
        file in conflict: map_with) that the dependency cycle
        step of data written to rel compares; None when the
        step does not run: _judges_writes, or the data's graph record equal to the scan's (scan_with's answer)"""
        if not self._judges_writes(language):
            return None
        return self.scan_with(rel, data, project_map)

    def _judges_writes(self, language: str) -> bool:
        """Whether code about to be written in language is judged for new cycles: the section's switch on, and a scan to
        compare with (scan_with; none under pre-commit)"""
        settings = self.rules_for_language(language).get(SECTION) or {}
        return settings.get("enabled", DEFAULT_ENABLED) is not False and bool(self.scan_with)

    def _unread_entry(self, rel: str, data: bytes, language: str) -> Optional[str]:
        """The parse_error of the scan entry of rel holding data (scan_entry: one parse, kept for the next question, and
        no scan), where the dependency cycle step judges the data all the same: None where the scan reads it, where
        the step is off (_judges_writes), and for a file whose names are too heavy to walk, at which its check stops
        (core._heavy_name)"""
        if not self._judges_writes(language) or self.scan_entry is None:
            return None
        entry = self.scan_entry(rel, data)
        error = entry.parse_error if entry is not None else None
        return None if heavy_words(error) is not None and not read_by_ast(language) else error

    def _hand_unread_entry(self, rel: str, data: bytes, language: str) -> None:
        """Hand the check in hand the record of a comparison made without the file's own edges: the scan could not read
        the data (_unread_entry). Asked by the step once _cycle_maps gives it a comparison; the record's line is added
        where every result adds the notes in hand"""
        error = self._unread_entry(rel, data, language)
        if error is not None:
            cut(Cut(cause="error", rule="scan entry", checks=(KIND.dependency_cycle,), file=rel,
                    words=UNREAD_WORDS.format(reason=cut_text(error, SHOWN_LINE_CHARS)),
                    consequence=UNREAD_CONSEQUENCE))

    @staticmethod
    def _hand_undetermined(groups: List[Undetermined]) -> None:
        """Hand the check in hand the one record of the groups, of files and of layers, of which it cannot be determined
        whether the write closes them: the file is written, since the broken content cannot be repaired otherwise, and a commit
        is judged by itself (the designer's letter of 2026-12-27, section 2). Each group that is counted as old
        (Undetermined.counted_old) has a record of its own, as at a commit, whose line says so (his answer of 2026-12-28, section
        5)"""
        together = [group for group in groups if not group.counted_old]
        for some in ([together] if together else []) + [[group] for group in groups if group.counted_old]:
            cut(undetermined_record(OLD_SCAN, undetermined_words(some, "this change", "before this change"),
                                    COUNTED_AS_OLD if some[0].counted_old else NO_FINDING, some))

    def _cycle_layer_notes(self, language: str) -> List[str]:
        """[NO_LAYERS_NOTE] where the layer dependency check notes "layer dependencies (no layers configured)" (the
        caller, core_skips) and the layer option of the section is on for language with the step running (not under
        pre-commit, where scan_with is None); [] otherwise"""
        if not self._judges_writes(language):
            return []
        settings = self.rules_for_language(language).get(SECTION) or {}
        return [NO_LAYERS_NOTE] if settings.get("layers", DEFAULT_LAYERS) is True else []

    def _cycle_graph(self, project_map: Dict) -> Tuple[Dict, Groups, Dict[str, List[str]], set]:
        """(the adjacency, the groups, the reported cycle of each group by its smallest file, the C++ exclusive pairs)
        of the file graph of scan results; the before graph is kept per scan results"""
        held = getattr(self, "_cycle_before", None)
        if held is not None and held[0] is project_map:
            return held[1]
        from .cpp_projects import cycles_without_exclusive_pairs
        edges, pairs = self._cycle_edges(project_map)
        graph, components = strong_groups(edges)
        reported = {cycle[0]: cycle for cycle in cycles_without_exclusive_pairs(edges, pairs)}
        groups = [group for group in components if any(node in reported for node in group)]
        return graph, groups, reported, pairs

    def _before_graph(self, project_map: Dict):
        found = self._cycle_graph(project_map)
        self._cycle_before = (project_map, found)
        return found

    def old_files(self, before: Dict, unread: Dict[str, UnreadOld], renamed: Dict[str, str]) -> OldSide:
        """The old side of a comparison in the graph of the files: before, its scan results; unread, its files that the scan
        cannot read (scan_cache.unread_old); renamed, {old path: new path} of the change"""
        graph, groups = self._cycle_graph(before)[:2]
        return OldSide(_edges(graph), groups, lambda: self._may_import(before, unread), renamed, lambda: [
            Added(frozenset((source,)), frozenset((file,)), file)
            for (source, _), file in self._includes_in_doubt(before, unread, False).items()])

    def old_layers(self, before: Dict, unread: Dict[str, UnreadOld]) -> OldSide:
        """The same in the graph of the layers, which no rename changes"""
        graph, groups = strong_groups(self.dep_checker.layer_edges(before))
        return OldSide(_edges(graph), groups, lambda: self._layers_may_import(before, unread), {},
                       lambda: self._layers_in_doubt(before, unread, _edges(graph)))

    def _include_index(self, project_map: Dict, layers: bool):
        """The index that resolves the C++ includes of scan results (cpp_index.CppProjectIndex) in the graph in hand: that of the
        files, or that of the layers, which with a scope knows every C++ file of the project (DependencyChecker.include_index)"""
        if layers:
            return self.dep_checker.include_index(project_map)
        return self._import_resolver(project_map).context.cpp_projects

    def _package_index(self, project_map: Dict, layers: bool):
        """The index that resolves the R references of scan results (r_packages.RPackageIndex) in the graph in hand, as
        _include_index: that of the layers knows every R file of the project where a scope is set"""
        if layers:
            return self.dep_checker.package_index(project_map)
        return self._import_resolver(project_map).context.r_packages

    def _may_import(self, before: Dict, unread: Dict[str, UnreadOld]) -> List[Added]:
        """Every import that the old side could have had and before lacks, whatever its unread files held that agrees with
        what is known of them: the unread files' own (_own_imports), and those of other files whose target depends on what an
        unread file holds, which two families have: the includes of C++ (_moved_includes), and the pkg::name references of
        R that led into the unread file, where it defined the name (_led_by_name)"""
        headers = _unread_headers(unread)
        return self._own_imports(before, unread) + (
            _moved_includes(before, headers, self._include_index(before, False)) if headers else []) + (
            _led_by_name(before, unread, self._package_index(before, False)))

    @staticmethod
    def _own_imports(before: Dict, unread: Dict[str, UnreadOld]) -> List[Added]:
        """The imports that the unread files of before may have had: of each file that a text of their family can reach (the
        column unread_may_import of the table of languages; nothing where that is not settled, in the five families of ledger
        row N-476)"""
        rows = {entry["path"]: language_family_row(entry.get("language")) for entry in before.get("files") or ()}
        python = [rel for rel in rows if rel.endswith(".py")]
        everything, families = frozenset(rows), {}
        added = []
        for rel in sorted(unread):
            row = rows.get(rel)
            reach = row.unread_may_import if row is not None else ""
            if reach == "named":
                targets = frozenset(target for target in python if _may_name(rel, target, unread[rel].names))
            elif reach == "family":
                if row.name not in families:
                    families[row.name] = frozenset(each for each, its in rows.items() if its is row)
                targets = families[row.name]
            elif reach == "project":
                targets = everything
            else:
                continue
            added.append(Added(frozenset((rel,)), targets, rel))
        return added

    def _layers_may_import(self, before: Dict, unread: Dict[str, UnreadOld]) -> List[Added]:
        """_may_import in the graph of the layers: an unread file may have given its layer a dependency on every layer (one can
        be given to an import that reaches no file), and an import of another file that it may have moved is one between
        their layers, also where the unread file lies in none"""
        everyone = frozenset(layer["name"] for layer in self.dep_checker.layers if layer.get("name"))

        def layers(files: Iterable[str]) -> FrozenSet[str]:
            return frozenset(map(self.dep_checker.layer_of, files)) & everyone
        headers = _unread_headers(unread)
        added = [Added(layers(each.sources), everyone, each.file) for each in self._own_imports(before, unread)]
        moved = _moved_includes(before, headers, self._include_index(before, True)) if headers else []
        added += [Added(layers(each.sources), layers(each.targets), each.file)
                  for each in moved + _led_by_name(before, unread, self._package_index(before, True))]
        return [each for each in added if each.sources and each.targets]

    def _includes_in_doubt(self, project_map: Dict, unread: Dict[str, UnreadOld],
                           layers: bool) -> Dict[Tuple[str, str], str]:
        """{(the including file, the include): the unread header} of the C++ includes that the graph in hand resolves to an
        unread header itself, which is no test code by its path, from a file that is no test code: had the header been test
        code by what it holds, such an include would have passed it over. One that reaches another file of that name is in no
        doubt: to pass the unread header over would not change it"""
        headers = set(_unread_headers(unread))
        if not headers:
            return {}
        index, names = self._include_index(project_map, layers), {posixpath.basename(rel) for rel in headers}
        found = {}
        for source, includes in (project_map.get("imports") or {}).items():
            if not is_cpp_path(source) or index.is_test(source):
                continue
            for include in includes:
                if _included_name(include) in names:
                    found.update({(source, include): target for target in index.targets(include, source) if target in headers})
        return found

    def _layers_in_doubt(self, before: Dict, unread: Dict[str, UnreadOld], edges: Set[Tuple[str, str]]) -> List[Added]:
        """The dependencies among edges, those of the layers of before, that no import gives but includes in doubt: import by
        import, by the reader of the layers itself, asked without those includes"""
        includes = self._includes_in_doubt(before, unread, True)
        if not includes:
            return []
        lost = edges - set(self.dep_checker.layer_edges(_without_includes(before, includes)))
        layer_of = self.dep_checker.layer_of
        return [Added(frozenset((layer_of(source),)), frozenset((layer_of(file),)), file)
                for (source, _), file in includes.items() if (layer_of(source), layer_of(file)) in lost]

    def _new_file_cycles(self, rel: str, before: Dict, after: Dict, unread: Dict[str, UnreadOld], severity: str,
                         in_conflict: Optional[InConflict] = None) -> Tuple[List[Violation], List[Undetermined]]:
        """(the findings of the groups that the write newly closes, the groups of which that cannot be determined): OldSide,
        over the graph of before, kept for the next write; for a group that holds a file in conflict, over the old side in
        which each such file cannot be read. Where that leaves such a group undetermined, the groups that its files without
        marks form alone are judged by the graph of before as well, and one that is certainly new is found beside it (the
        designer's letter of 2026-12-28, section 3: "only cycles through a file in conflict; a cycle with no file in conflict
        judged as today")"""
        self._before_graph(before)
        as_read, new = (self.old_files(before, unread, {}), unread), _Graph(*self._cycle_graph(after))
        marked = in_conflict and (self.old_files(in_conflict.before, in_conflict.unread, {}), in_conflict.unread)
        found, undetermined = [], []
        for group in new.groups:
            side, unread = marked if in_conflict and group & in_conflict.files else as_read
            judged = side.judged(group)
            if judged.outcome == CERTAINLY_NEW:
                found.append(self._file_finding(rel, group, new, side.edges, side.groups, after, severity, WRITE_WORDS))
            elif judged.outcome == UNDETERMINED:
                undetermined.append(self._undetermined(group, False, judged, unread, after,
                                                       in_conflict=in_conflict.files if in_conflict else ()))
                if in_conflict and group & in_conflict.files:
                    main = as_read[0]
                    for each in _groups_within(new, group - in_conflict.files):
                        if main.judged(each.groups[0]).outcome == CERTAINLY_NEW:  # named as main names it: of the whole group
                            found.append(self._file_finding(rel, group if rel in each.graph else each.groups[0], each, main.edges,
                                                            main.groups, after, severity, WRITE_WORDS))
        return found, undetermined

    def _file_finding(self, rel: str, group: FrozenSet[str], new: "_Graph", old_edges: set, old: Groups,
                      after: Dict, severity: str, words: str) -> Violation:
        """The finding of a new group placed on rel: the message names the shortest cycle through rel that uses an
        edge the graph before lacked (new_cycle), else the shortest through rel, else the group's reported cycle"""
        graph, reported, pairs = new.graph, new.reported, new.pairs
        cycle = new_cycle(rel, group, graph, old_edges, _group_of(rel, old), pairs)
        if cycle is None:
            cycle = shortest_cycle(rel, group, graph) if rel in group else None
        if cycle is None or (len(cycle) == 2 and (cycle[0], cycle[1]) in pairs):
            cycle = next(reported[node] for node in sorted(group) if node in reported)
        text = _message(words).format(cycle=" -> ".join(cycle + cycle[:1]),
                                      group=group_sentence("file", len(group), len(cycle)))
        line = self._import_line(after, rel, cycle[1]) if cycle[0] == rel else 0
        return ruled(Violation(type="dependency_cycle", severity=severity, message=text, line=line, file=rel,
                               suggestion=SUGGESTION), "dependency_cycles.enabled")

    def _new_layer_cycles(self, rel: str, before: Dict, after: Dict, unread: Dict[str, UnreadOld],
                          severity: str) -> Tuple[List[Violation], List[Undetermined]]:
        side = self.old_layers(before, unread)
        graph, groups = strong_groups(self.dep_checker.layer_edges(after))
        found, undetermined = [], []
        for group in groups:
            judged = side.judged(group)
            if judged.outcome == CERTAINLY_NEW:
                found.append(_layer_finding(rel, self.dep_checker.layer_of(rel), group, graph, side.edges, side.groups, severity,
                                            WRITE_WORDS))
            elif judged.outcome == UNDETERMINED:
                undetermined.append(self._undetermined(group, True, judged, unread, after))
        return found, undetermined

    def commit_cycles(self, before: Dict, after: Dict, change: CommitChange, unread: Dict[str, UnreadOld],
                      in_conflict: Optional[InConflict] = None, equal: bool = False) -> Tuple[List[Violation], List[Undetermined]]:
        """(the dependency_cycle findings of a commit or of the changes since a revision (cli_cycles), the groups of which it
        cannot be determined whether they are new): asked of each group of after that no group of before contains once the
        renamed files carry their new paths (OldSide; unread: the files of before that the scan cannot read), and of a group of
        layers that before holds only by what an unread file held (Undetermined.counted_old). A finding
        stands on one file of its group (_placed) at the level of that file's family; by the edges that the old side cannot
        have had, so that it stands on, and names a cycle through, an import that is new. in_conflict: the old side for a group
        that hangs on a file in conflict (_marked_of), of which both answers are asked (_judged_behind_marks). Where such a group
        cannot be determined, the groups that its files without marks form alone are judged as every group, as before a write
        (_new_file_cycles). equal: whether the two graphs are equal as they were read; then only the groups that hang on a file in
        conflict are asked, and no layers, since nothing else can be new. With the layer option of the shared rules and layers
        configured, the same for the layer graph, on the first changed file whose layer is in the group; of the layers no file in
        conflict is asked"""
        side = self.old_files(before, unread, change.renames)
        marked = in_conflict and self.old_files(in_conflict.before, in_conflict.unread, change.renames)
        new = _Graph(*self._cycle_graph(after))
        found, undetermined = [], []

        def placed(files: FrozenSet[str], graph: _Graph, edges, groups: Groups) -> Tuple[Optional[str], Optional[Violation]]:
            """The place of a finding of files, and the finding, which names a cycle of the group in hand"""
            rel = self._placed(files, change.changed, graph.graph, edges)
            return rel, None if rel is None else self._file_finding(rel, group, graph, edges, groups, after, self._cycle_level(rel),
                                                                    change.words)
        for group in new.groups:
            behind = _marked_of(group, side, in_conflict)
            if equal and not behind:
                continue
            judged, its = side.judged(group), unread
            if behind:
                judged, its = _judged_behind_marks(group, judged, unread, marked, in_conflict, [
                    rel for rel in sorted(in_conflict.unread) if change.renames.get(rel, rel) in behind])
            certain = judged.outcome == CERTAINLY_NEW
            if judged.outcome == OLD or not (certain or self._any_checks_commits(group)):
                continue
            rel, finding = placed(group, new, *((side.edges, side.groups) if certain else (side.read_edges, side.read_groups)))
            if not certain:
                undetermined.append(self._undetermined(
                    group, False, judged, its, after, change, change.changed & group, its.keys() - unread.keys())._replace(
                        place=rel, line=finding.line if finding is not None else 0))
                inner = _groups_within(new, group - behind) if behind else ()
                found += [each for each in (placed(files.groups[0], files, side.edges, side.groups)[1] for files in inner
                                            if side.judged(files.groups[0]).outcome == CERTAINLY_NEW) if each is not None]
            elif finding is not None:
                found.append(finding)
        if not equal and commits_judge_layers(self) and self.dep_checker.layers:
            more = self._commit_layer_cycles(before, after, change, unread)
            found, undetermined = found + more[0], undetermined + more[1]
        return found, undetermined

    def _commit_layer_cycles(self, before: Dict, after: Dict, change: CommitChange,
                             unread: Dict[str, UnreadOld]) -> Tuple[List[Violation], List[Undetermined]]:
        side = self.old_layers(before, unread)
        graph, groups = strong_groups(self.dep_checker.layer_edges(after))
        files = [info.get("path") for info in after.get("files") or () if isinstance(info.get("path"), str)]
        found, undetermined = [], []
        for group in groups:
            judged = side.judged(group)
            if judged.outcome == OLD:
                continue
            own = [rel for rel in sorted(change.changed) if self.dep_checker.layer_of(rel) in group]
            every = [rel for rel in sorted(files) if self.dep_checker.layer_of(rel) in group]
            rel = next((rel for rel in own + every if self._takes_cycle_finding(rel)), None)
            if judged.outcome == UNDETERMINED:
                if self._any_checks_commits(every):
                    undetermined.append(self._undetermined(group, True, judged, unread, after, change, own)._replace(place=rel))
            elif rel is not None:
                found.append(_layer_finding(rel, self.dep_checker.layer_of(rel), group, graph, side.edges, side.groups,
                                            self._cycle_level(rel), change.words))
        return found, undetermined

    def _undetermined(self, group: FrozenSet[str], layers: bool, judged: Judged, unread: Dict[str, UnreadOld], after: Dict,
                      change: Optional[CommitChange] = None, own: Iterable[str] = (),
                      in_conflict: Iterable[str] = ()) -> Undetermined:
        """The group as OldSide judged it; after: the scan results of the new side; own: the changed files of it (of a commit);
        in_conflict: the files in conflict that the scan reads, as the old side names them"""
        renamed = change.renames if change is not None else {}
        made = Undetermined(group, layers, tuple(UnreadFile(rel, unread[rel].reason, unread[rel].transient, rel in in_conflict)
                                                 for rel in judged.unread),
                            unread_now=tuple(sorted(renamed.get(rel, rel) for rel in judged.unread)), own=tuple(sorted(own)),
                            counted_old=judged.counted_old)
        there = {entry["path"] for entry in after.get("files") or ()}
        return made._replace(lone=next((rel for rel in made.files() if rel in there), None))

    def _any_checks_commits(self, files: Iterable[str]) -> bool:
        """Whether commits are checked for the family of any of the files (_checks_commits): where they are for none, the
        project switched the comparison off, which is the way out itself, and nothing is said of the group"""
        return any(self._checks_commits(self.language_of(rel) or "") for rel in files)

    def placed_undetermined(self, group: Undetermined, changed: Iterable[str]) -> Optional[str]:
        """The file on which the finding of an undetermined group stands where the rule of a cycle that is found gives none under
        the path checked (changed: the changed files under it): the first that can take it (_takes_cycle_finding) of the unread
        files that its sentence names, then of the changed files of the group, then of the others, each in path order (the
        designer's F1 (a) of 2026-12-26 for a judge that is absent: the unread file first, then another changed file). None
        where no changed file can take it"""
        takes = [rel for rel in sorted(changed) if self._takes_cycle_finding(rel)]
        return next((rel for among in (group.unread_now, group.own, takes) for rel in among if rel in takes), None)

    def _placed(self, group: FrozenSet[str], changed: FrozenSet[str], graph: Dict[str, List[str]],
                old_edges: set) -> Optional[str]:
        """The file a new group's finding is placed on: the first in path order of its changed files that have an
        edge inside the group the graph before lacked, else its first changed file, else its first file; a file that
        cannot take the finding (_takes_cycle_finding) is no candidate, and a group whose changed files all cannot
        take it gets none (None)"""
        own = sorted(changed & group)
        new_edge = [rel for rel in own if any(target in group and (rel, target) not in old_edges
                                              for target in graph.get(rel, ()))]
        for candidates in (new_edge, own):
            taken = next((rel for rel in candidates if self._takes_cycle_finding(rel)), None)
            if taken is not None:
                return taken
        if own:
            return None
        return next((rel for rel in sorted(group) if self._takes_cycle_finding(rel)), None)

    def step_not_run(self, message: str, own: Iterable[str], scanned: Iterable[str],
                     lasts: bool = False) -> Optional[Violation]:
        """The one finding of a commit-time step that did not run (cli_cycles), and its place: the first in path order
        of the files of the run (own) that can take it (_takes_cycle_finding), else the first of the files scanned under
        the path checked (scanned). None when no file can take it: the step judges none. It is an error in every
        family, whatever dependency_cycles.severity says (NOT_RUN_LEVEL). lasts: to run it again changes nothing"""
        rel = next((rel for rel in (*sorted(set(own)), *sorted(set(scanned))) if self._takes_cycle_finding(rel)), None)
        return None if rel is None else _not_run_finding(
            rel, message, NOT_RUN_LASTS_SUGGESTION if lasts else NOT_RUN_SUGGESTION)

    def unread_changed(self, changed: Iterable[str], infos: Dict) -> List[UnreadFile]:
        """The changed files whose scan entry (infos: path -> file_info.FileInfo) has a parse_error, in any language and
        for any reason, in path order: the scan holds no import of them. A file of a family whose commits are not
        checked is none (_checks_commits): no judge of it is missing. An entry without a parse_error is read, that of a
        link that leaves the project included"""
        return [UnreadFile(rel, infos[rel].parse_error, bool(infos[rel].transient)) for rel in sorted(changed)
                if rel in infos and infos[rel].parse_error is not None
                and self._checks_commits(self.language_of(rel) or "")]

    def placed_unread(self, unread: List[UnreadFile], changed: Iterable[str]) -> List[Tuple[str, List[UnreadFile]]]:
        """Where the findings of unread changed files stand, [(file, the unread files its finding names)]: each on itself
        where it is one of changed (the changed files under the path checked) and can take it (_takes_cycle_finding);
        the others together on the first in path order of changed that can. That one is always a CHANGED file (the
        designer's F1 (a)), so where none can take it, they are in no pair"""
        takes = [rel for rel in sorted(changed) if self._takes_cycle_finding(rel)]
        taking = frozenset(takes)
        own = [each for each in unread if each.file in taking]
        others = [each for each in unread if each.file not in taking]
        return [(each.file, [each]) for each in own] + ([(takes[0], others)] if takes and others else [])

    def _takes_cycle_finding(self, rel: str) -> bool:
        """Whether a file can take the finding of a commit: checked (not left out of the checks: scope, .gitignore,
        exemptions from every check, ignore_patterns), not exempt from dependency_cycle, and the section and its
        commit-time check on for its family (_checks_commits)"""
        language = self.language_of(rel)
        if language is None or self._not_checked(rel) is not None or self._should_ignore(rel):
            return False
        if self.exemptions and self.exempt_from(rel, KIND.dependency_cycle):
            return False
        return self._checks_commits(language)

    def _checks_commits(self, language: str) -> bool:
        """Whether the files of a language's family are checked for new cycles at commit time: dependency_cycles.enabled
        and dependency_cycles.commits both not false in its rules (commits: false keeps the check of code about to be
        written, the designer's answer 22)"""
        settings = self.rules_for_language(language).get(SECTION) or {}
        return (settings.get("enabled", DEFAULT_ENABLED) is not False
                and settings.get("commits", DEFAULT_COMMITS) is not False)

    def _cycle_level(self, rel: str) -> str:
        """dependency_cycles.severity of the family of a file (its family's default when unset)"""
        language = self.language_of(rel) or self.language
        settings = self.rules_for_language(language).get(SECTION) or {}
        return settings.get("severity") or FAMILY_SEVERITY.get(language_family(language), DEFAULT_SEVERITY)

    def cycle_step_runs(self, languages: Iterable[str]) -> bool:
        """Whether the commit-time check is on for any of these languages (_checks_commits; the step costs nothing
        otherwise)"""
        return any(self._checks_commits(language) for language in languages)

    def _import_line(self, project_map: Dict, rel: str, target: str) -> int:
        """The line of the first import of rel that reaches target, from the scan's import_lines (every reader keeps
        the line of each import statement); 0 when no import of rel reaches it (a C# or Swift reference within one
        module, which no import makes) or the scan holds no line"""
        lines = (project_map.get("import_lines") or {}).get(rel) or ()
        resolver = self._import_resolver(project_map)
        for number, record in enumerate((project_map.get("imports") or {}).get(rel) or ()):
            line = lines[number] if number < len(lines) else 0
            if isinstance(line, int) and line > 0 and target in resolver.resolve_targets(rel, record):
                return line
        return 0


def commits_judge_layers(checker) -> bool:
    """Whether a commit is judged for the cycles of the layers: the option of the shared rules' section alone"""
    settings = checker.rules_for_language(checker.language).get(SECTION) or {}
    return settings.get("layers", DEFAULT_LAYERS) is True


def not_run_record(words: str, files: Iterable[str] = ()) -> Cut:
    """The record of a commit-time step that did not run, whose line is words (COMMIT_NOT_RUN, BASE_NOT_RUN), or that did
    not run for the files (StepWords.line, which names some of them; the record holds them all)"""
    return Cut(cause="step_not_run", rule=COMMIT_STEP, words=words, checks=(KIND.dependency_cycle,), files=tuple(files))


def unread_finding(rel: str, message: str, files: List[UnreadFile]) -> Violation:
    """The finding on rel of the changed files the scan cannot read, its suggestion true of them"""
    return _not_run_finding(rel, message, UNREAD_ONCE_SUGGESTION if all(each.transient for each in files)
                            else UNREAD_SUGGESTION)


def undetermined_words(groups: List[Undetermined], change: str, where: str, not_told: str = NOT_TOLD) -> str:
    """The one sentence (CANNOT_TELL) of these groups, the files first and the layers after them: change is what is judged, where
    the old side as the sentence names it, not_told the words of the road for a file in conflict. The unread files of all of them
    are named once, those that could not be read first and then the files in conflict that the scan reads, each kind with the
    reason of its first"""
    unread = sorted({each for group in groups for each in group.unread})
    files, layers = ([group for group in groups if group.layers is kind] for kind in (False, True))
    what = [bounded_names(sorted(group.members)) for group in files] + [
        "the layers " + bounded_names(sorted(group.members)) for group in layers]
    why = []
    for words, kind in ((NOT_READ, False), (not_told, True)):
        its = [each for each in unread if each.in_conflict is kind]
        if its:
            reason = cut_text(its[0].reason, SHOWN_LINE_CHARS)
            why.append(words.format(files=bounded_names(each.file for each in its), change=change, where=where,
                                    was=f"{noun_for(len(its), 'it', 'they')} {verb_for(len(its), 'was')}",
                                    reason=reason if len(its) == 1 else f"the first: {reason}"))
    return CANNOT_TELL.format(what=", or ".join(what), between="" if files else " between layers", change=change,
                              why=", and ".join(why))


def undetermined_record(rule: str, sentence: str, consequence: str, groups: List[Undetermined]) -> Cut:
    """The record of these groups (rule: result_notes.OLD_SIDE of a commit, OLD_SCAN of a write), with every file they name"""
    return Cut(cause="error", rule=rule, words=sentence, consequence=consequence, checks=(KIND.dependency_cycle,),
               files=tuple(sorted({file for group in groups for file in group.files()})))


def undetermined_finding(rel: str, message: str, group: Undetermined) -> Violation:
    """The finding on rel of a group of which it cannot be determined whether it is new"""
    return _not_run_finding(rel, message, CONFLICT_SUGGESTION if any(each.in_conflict for each in group.unread)
                            else UNDETERMINED_SUGGESTION, group.line if rel == group.place else 0,
                            "dependency_cycles.layers" if group.layers else "dependency_cycles.enabled")


def _not_run_finding(rel: str, message: str, suggestion: str, line: int = 0,
                     rule: str = "dependency_cycles.enabled") -> Violation:
    return ruled(Violation(type="dependency_cycle", severity=NOT_RUN_LEVEL, message=message, line=line, file=rel,
                           suggestion=suggestion), rule)


def _message(words: str, layers: bool = False) -> str:
    """The message of a finding that begins with words (WRITE_WORDS, COMMIT_WORDS, BASE_WORDS)"""
    escaped = words.replace("{", "{{").replace("}", "}}")  # a revision such as HEAD@{1} is no placeholder
    return (LAYER_MESSAGE if layers else MESSAGE).replace(WRITE_WORDS, escaped, 1)


def _layer_finding(rel: str, layer: Optional[str], group: FrozenSet[str], graph: Dict[str, List[str]],
                   old_edges: set, old: Groups, severity: str, words: str) -> Violation:
    cycle = (new_cycle(layer, group, graph, old_edges, _group_of(layer, old), set())
             or shortest_cycle(layer if layer in group else min(group), group, graph))
    text = _message(words, layers=True).format(cycle=" -> ".join(cycle + cycle[:1]),
                                               group=group_sentence("layer", len(group), len(cycle)))
    return ruled(Violation(type="dependency_cycle", severity=severity, message=text, file=rel, suggestion=SUGGESTION),
                 "dependency_cycles.layers")


def _may_name(rel: str, target: str, names: Optional[FrozenSet[int]]) -> bool:
    """Whether an unread Python file rel, whose text has the words names (file_info.unread_names), may have imported the file
    target: a statement that reaches it holds its module name (of an __init__.py, that of its directory), but for the
    __init__.py of the file's own directory and of those above it (from . import x, from .. import x). A name that is not
    ASCII always counts: only the numbers of ASCII words are kept. names is None where the text is not known, one that does
    not decode as Python reads it among them (a letter that does not decode can be part of an ASCII name, in full width)"""
    directory, name = posixpath.split(target)
    if name == PACKAGE_INIT:
        if not directory or rel.startswith(directory + "/"):
            return True
        name = posixpath.basename(directory)
    else:
        name = posixpath.splitext(name)[0]
    return not name.isascii() or names_word(names, name)


def _included_name(include: str) -> str:
    """The base name of the file that a C++ include names, its path read as cpp_index reads it: a backslash as a slash, . and ..
    followed"""
    return posixpath.basename(posixpath.normpath(parse_include(include)[1].replace("\\", "/")))


def _unread_headers(unread: Iterable[str]) -> List[str]:
    """The C++ files among unread that may be test code by what they hold (cpp_index.CppProjectIndex.is_test): by their path they
    are none. Code that is no test passes over a file that is, so where its includes lead is not known"""
    return [rel for rel in sorted(unread) if is_cpp_path(rel) and not is_cpp_test_path(rel)]


def _moved_includes(before: Dict, headers: List[str], index) -> List[Added]:
    """The includes of other files that these unread C++ headers (_unread_headers) may have moved: an include of the name of one
    may have led to it or to any other file of that name. Every file that an include can name has the base name of the include,
    so that no other include depends on it. The files are those that index knows, which resolves the includes of before in
    the graph in hand: beside the scanned ones the headers that the .h rule left out, and, for the layers with a scope, the
    files outside it"""
    importers: Dict[str, Set[str]] = {}
    for source, includes in (before.get("imports") or {}).items():
        for include in includes if is_cpp_path(source) else ():
            importers.setdefault(_included_name(include), set()).add(source)
    files: Dict[str, Set[str]] = {}
    for rel in (*index.files, *(index.model.get("unchecked_headers") or ()), *headers):
        files.setdefault(posixpath.basename(rel), set()).add(rel)
    names = {rel: posixpath.basename(rel) for rel in headers}
    return [Added(frozenset(importers[name]), frozenset(files[name]), rel) for rel, name in names.items() if name in importers]


def _led_by_name(before: Dict, unread: Iterable[str], index) -> List[Added]:
    """The pkg::name references of other files that may have led into an unread R file, which defined the name: the index that
    resolves the references of before in the graph in hand says which (r_packages.RPackageIndex.may_have_led_into)"""
    led = index.may_have_led_into(unread, before.get("imports") or {})
    return [Added(frozenset(importers), frozenset((rel,)), rel) for rel, importers in sorted(led.items())]


def _without_includes(project_map: Dict, includes: Iterable[Tuple[str, str]]) -> Dict:
    """The scan results without these includes, {(the including file, the include)}. Its files are the same object, by which the
    layer checker knows its index again: where the other includes lead does not move"""
    out: Dict[str, Set[str]] = {}
    for source, include in includes:
        out.setdefault(source, set()).add(include)
    return dict(project_map, imports={source: [each for each in imports if each not in out[source]] if source in out else imports
                                      for source, imports in (project_map.get("imports") or {}).items()})


def _marked_of(group: FrozenSet[str], side: OldSide, in_conflict: Optional[InConflict]) -> FrozenSet[str]:
    """The files in conflict on which a group of the new side hangs, under the new names; none where the marks leave nothing open.
    Those that it holds. And of a group that holds none, those of the group in which the old side as it was read holds it: the
    imports of both sides together can have made that one"""
    if in_conflict is None:
        return frozenset()
    own = group & in_conflict.files
    if own:
        return own
    return frozenset(rel for held in side.read_groups if group <= held for rel in held & in_conflict.files)


def _judged_behind_marks(group: FrozenSet[str], as_read: Judged, unread: Dict[str, UnreadOld], marked: OldSide,
                         in_conflict: InConflict, behind: List[str]) -> Tuple[Judged, Dict[str, UnreadOld]]:
    """(the answer for a group that hangs on files in conflict (behind, by their old names), the unread files that it names). Two
    answers stand behind it: as_read, that of the old side as it was read, with the imports of both sides of a conflict, and that
    of marked, in which each such file cannot be read. Where the second cannot tell, neither can the step, and the first says
    whether a commit counts the group as old (Judged.counted_old): never the second, by which a commit would pass a cycle that the
    first finds new. Where the first itself cannot tell, or finds the group new and the second does not, the first stands (the
    designer's letter of 2026-12-28, section 3)"""
    if as_read.outcome == UNDETERMINED:
        return as_read, unread
    rule = marked.judged(group)
    if as_read.outcome == CERTAINLY_NEW:
        return (rule._replace(counted_old=False), in_conflict.unread) if rule.outcome == UNDETERMINED else (as_read, unread)
    if rule.outcome == OLD:
        return as_read, unread
    return Judged(UNDETERMINED, rule.unread or tuple(behind), True), in_conflict.unread


def _new_groups(old: Groups, new: Groups) -> Groups:
    """The groups of new that no group of old contains, in the order of new"""
    return [group for group in new if not any(group <= held for held in old)]


def _edges(graph: Dict[str, List[str]]) -> set:
    return {(source, target) for source, targets in graph.items() for target in targets}


def _within(edges: Iterable[Tuple[str, str]], members: FrozenSet[str]) -> Dict[str, List[str]]:
    """The graph of the edges among members"""
    return strong_groups(edge for edge in edges if members.issuperset(edge))[0]


def _groups_within(new: "_Graph", files: FrozenSet[str]) -> List["_Graph"]:
    """The groups that these files of new form alone, each with the graph of its own files"""
    from .cpp_projects import cycles_without_exclusive_pairs
    edges = _edges(_within(_edges(new.graph), files))
    reported = cycles_without_exclusive_pairs(sorted(edges), new.pairs)
    groups = {group: {cycle[0]: cycle for cycle in reported if cycle[0] in group} for group in strong_groups(edges)[1]}
    return [_Graph(_within(edges, group), [group], its, new.pairs) for group, its in groups.items() if its]


def _group_of(node: str, groups: Groups) -> FrozenSet[str]:
    """The group of groups that holds node, else node alone"""
    return next((group for group in groups if node in group), frozenset((node,)))


def new_cycle(start: str, group: FrozenSet[str], graph: Dict[str, List[str]], old_edges: set,
              old_group: FrozenSet[str], pairs: set):
    """A cycle of group that the graph before did not have, for the message: of the cycles that close an edge the
    graph before lacked (the edge, then the shortest way back), the shortest through start that also passes a node
    outside start's group before, else the shortest through start, else the shortest; started at start when it holds
    it, else at its smallest node; a C++ exclusive pair is no cycle. None when the group has no new edge"""
    found = []
    for source in sorted(group):
        for target in graph.get(source, ()):
            if target in group and (source, target) not in old_edges:
                back = shortest_path(target, source, group, graph)
                cycle = [source] + back[:-1] if back else None
                if cycle and not (len(cycle) == 2 and (cycle[0], cycle[1]) in pairs):
                    found.append(cycle)
    if not found:
        return None
    cycle = min(found, key=lambda c: (start not in c, all(node in old_group for node in c), len(c), c))
    at = cycle.index(start) if start in cycle else cycle.index(min(cycle))
    return cycle[at:] + cycle[:at]
