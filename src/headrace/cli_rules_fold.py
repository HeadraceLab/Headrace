"""
CLI rules fold - the outputs for a person of a directory result while a file of the rules cannot be loaded (the lead's
ruling on milestone 9 of stream rules-unloadable, 2026-11-30; stream three-files): the finding the file results carry
then is printed once per file that cannot be loaded, first, with the number of files it fails: "every file" for the
rules file and the enforcement file, whose finding every result carries, "every file of the family go" for a family's
rules file, whose finding only that family's files carry; a file whose only shown findings are these is not named; a
file with findings of its own is named with those; the lists that name the files that do not pass say "every file" in
place of the names, or name the family's files so beside the others. The machine-readable outputs keep one finding per
file result.
"""
import contextlib
import io
from typing import Callable, Iterable, List, NamedTuple, Optional, Sequence, Tuple

from headrace.core_findings import KIND

# The words of the folded entry and lines, one family: "every file" with the number. what: "the rules file", "the
# enforcement file", or "the rules file and the enforcement file"; label: a family as the outputs name it
TAG = "every file: {count}"  # in the place of a finding's file (check's text and Markdown, report's HTML table)
EVERY_FILE = "every file ({what} cannot be loaded)"  # in the place of the list of the files that do not pass
ITEM = "every file ({count}): {what} cannot be loaded"  # check's Markdown list of the files that do not pass
HEADING = "Every file ({count}): {what} cannot be loaded"  # report's File Details
BLOCK = "❌ every file ({count}): {what} cannot be loaded"  # pre-commit's group
# The same words for the files of one family (a family's rules file that cannot be loaded, the designer's answer Q1)
FAMILY_TAG = "every file of the family {label}: {count}"
FAMILY_FILES = "every file of the family {label} (its rules file cannot be loaded)"
FAMILY_ITEM = "every file of the family {label} ({count}): its rules file cannot be loaded"
FAMILY_HEADING = "Every file of the family {label} ({count}): its rules file cannot be loaded"
FAMILY_BLOCK = "❌ every file of the family {label} ({count}): its rules file cannot be loaded"


class Group(NamedTuple):
    """The findings of one file that cannot be loaded, folded: the first of them, the number of file results that
    carry it and their files, the family's label (None: every file) and the kind of file"""
    finding: object
    count: int
    files: frozenset
    label: Optional[str]
    kind: str

    def tag(self) -> str:
        return TAG.format(count=self.count) if self.label is None else FAMILY_TAG.format(label=self.label,
                                                                                         count=self.count)

    def words(self, every: str, family: str) -> str:
        return every.format(count=self.count, what=f"the {self.kind}") if self.label is None else \
            family.format(count=self.count, label=self.label)


class Fold(list):
    """The groups of a directory's file results (empty: nothing folded, and the outputs are as before)"""

    def covers(self, file_path: str) -> bool:
        """Whether a file result is named by a group in place of its name"""
        return any(file_path in group.files for group in self)

    def every(self) -> List[Group]:
        return [group for group in self if group.label is None]


def _violations(result) -> list:
    return list(result.get("violations") or []) if isinstance(result, dict) else list(result.violations or [])


def _file(result) -> str:
    return result["file"] if isinstance(result, dict) else result.file


def is_rules_file(violation) -> bool:
    """Whether a finding is the finding of a file that cannot be loaded, made by core_rules_file.finding (the file it
    was made for travels with it: anything else, as a report's test stand-in, is not)"""
    from headrace.core_rules_file import unloaded_of_finding
    return getattr(violation, "type", None) == KIND.rules_file and unloaded_of_finding(violation) is not None


def fold_of(results, projects: Sequence[str] = ()) -> Fold:
    """The groups of the file results (a result of projects, a file no check reads, aside) that carry the finding of a
    file that cannot be loaded on themselves, one per file in the order first met"""
    found: dict = {}
    for r in results or ():
        if _file(r) in projects or (isinstance(r, dict) and r.get("project")):
            continue
        for v in _violations(r):
            if is_rules_file(v) and v.file == _file(r):
                found.setdefault(v.message, (v, []))[1].append(_file(r))
    from headrace.core_rules_file import unloaded_of_finding
    from headrace.languages import family_label
    fold = Fold()
    for message, (first, files) in found.items():
        unloaded = unloaded_of_finding(first)  # the kind and the family as the finding was made (M1: one source)
        label = family_label(unloaded.family) if unloaded.family is not None else None
        fold.append(Group(first, len(files), frozenset(files), label, unloaded.kind))
    return fold


def folded_count(results, projects: Sequence[str] = ()) -> int:
    """The number of file results that carry a folded finding; 0 when none does"""
    return sum(1 for r in results or () if fold_of([r], projects))


def entries(violations, fold: Fold) -> Tuple[List[Tuple[object, str]], List]:
    """([(the first finding of each group, the words in the place of its file)], every other finding)"""
    if not fold:
        return [], list(violations)
    return [(group.finding, group.tag()) for group in fold], [v for v in violations if not is_rules_file(v)]


def failing_words(fold: Fold, failing: Iterable[Tuple[str, str]]) -> str:
    """The files that do not pass as a sentence names them: "every file (the ... cannot be loaded)" when a group
    covers every file; otherwise the family groups' words, then the names of the others; failing: (file, name)"""
    every = fold.every()
    if every:
        return EVERY_FILE.format(what=" and ".join(dict.fromkeys(f"the {group.kind}" for group in every)))
    words = [FAMILY_FILES.format(label=group.label) for group in fold]
    return ", ".join(words + [name for file_path, name in failing if not fold.covers(file_path)])


def items(fold: Fold, failing: Iterable[Tuple[str, str]]) -> List[str]:
    """The items of the Markdown list of the files that do not pass: one per group, then the files no group covers
    (failing: (file, item)); none of those when a group covers every file"""
    head = [group.words(ITEM, FAMILY_ITEM) for group in fold]
    return head if fold.every() else head + [item for file_path, item in failing if not fold.covers(file_path)]


def own_violations(violations) -> list:
    """A file's findings but those of the files that cannot be loaded"""
    return [v for v in violations if not is_rules_file(v)]


def group_first(call: Callable, results: list, projects: Sequence[str] = ()):
    """call()'s return value, what it printed coming after pre-commit's groups of the findings of the files that cannot
    be loaded when the results it appends to results carry them (BLOCK with the number of them, then the message once,
    per group); a result of projects (a file's own result, which pre-commit prints as check prints a project finding)
    is not folded"""
    printed = io.StringIO()
    try:
        with contextlib.redirect_stdout(printed):
            value = call()
    except BaseException:
        print(printed.getvalue(), end="")  # what was printed before the run ended is not lost (the review's N2)
        raise
    from headrace.visible import visible
    for group in fold_of(results, projects):
        print("\n" + visible(group.words(BLOCK, FAMILY_BLOCK)) + "\n" + visible(f"   - {group.finding.message}"))
    print(printed.getvalue(), end="")
    return value
