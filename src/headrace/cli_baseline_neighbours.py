"""
CLI baseline neighbours - rule 2.3 of the design of the identities: an entry is fixed only when everything its finding
depends on was read

The findings of the kinds of core_findings.ACROSS_FILES (duplicate names, duplicate bodies, R's implicit globals)
exist by what other files hold. headrace baseline --update and --force do not drop such an entry that no finding pairs
with while a file of the same language family was not fully checked in the run (baseline.fully_read, cli_baseline.fully_checked); the
entry stays as it was, and the command names the files. With a part of the project as the target (a subdirectory or
a file) the run checks only that part: when, and only when, such an entry is about to go, the family's other files
are checked too, for this question alone, until one not fully checked is found.
"""

from pathlib import Path
from typing import Dict, Iterable, List, Optional

from headrace.baseline import fully_read
from headrace.core_findings import ACROSS_FILES
from headrace.languages import language_family
from headrace.visible import count_noun, noun_for, verb_for

KEPT_NEIGHBOURS = ("kept {entries} of {files} as {were}: a file their findings are compared with was not fully "
                   "checked in this run ({broken}): {listed}")


def _listed(files: List[str]) -> str:
    return ", ".join(files[:3]) + (", ..." if len(files) > 3 else "")


def _entries(count: int) -> str:
    return count_noun(count, "entry")


class Neighbours:
    """The files of each language family this run did not fully check (results: the run's), asked for a family when
    an entry of a kind of ACROSS_FILES is about to go (broken); the entries kept so far (keep), and the line that
    names them (line)"""

    def __init__(self, guard, root: Path, target: Path, results: Iterable) -> None:
        self.guard, self.root, self.target = guard, root, target
        self._broken: Dict[str, List[str]] = {}
        self._asked = set()
        self.kept: Dict[str, int] = {}
        for result in results:
            family = self.family(result.file)
            if family is not None and not fully_read(result.violations, result.skipped_checks):
                self._broken.setdefault(family, []).append(result.file)

    def family(self, file: str) -> Optional[str]:
        language = self.guard._checker.language_of(file)
        return language_family(language) if language else None

    def broken(self, family: Optional[str]) -> List[str]:
        """The files of the family not fully checked: those of the run, and with a part of the project as the target,
        the first found among the family's other files (_check_others)"""
        if family is None:
            return []
        if family not in self._asked:
            self._asked.add(family)
            if family not in self._broken:
                self._check_others(family)
        return sorted(self._broken.get(family, ()))

    def _check_others(self, family: str) -> None:
        """With a subdirectory or a file as the target (review M1), check the family's other files outside it"""
        from headrace.core_directory_listing import directory_listing
        if self.target.resolve() == self.root.resolve():
            return
        under = self.target.relative_to(self.root).as_posix()
        guard = self.guard
        paths, _ = directory_listing(guard, self.root, self.root)
        for rel in paths:
            if rel == under or rel.startswith(under + "/") or self.family(rel) != family:
                continue
            checked = guard.check_file(rel)
            if not fully_read(checked.violations, checked.skipped_checks):
                self._broken.setdefault(family, []).append(rel)
                return

    def keep(self, file: str, unpaired: List[Dict]) -> List[Dict]:
        """Of the entries of file no finding pairs with, those that stay: of a kind of ACROSS_FILES, while a file of
        the family was not fully checked; counted for the line"""
        stay = [entry for entry in unpaired if entry["type"] in ACROSS_FILES]
        if not stay or not self.broken(self.family(file)):
            return []
        self.kept[file] = self.kept.get(file, 0) + len(stay)
        return stay

    def line(self) -> Optional[str]:
        """KEPT_NEIGHBOURS for the entries kept; None when none was"""
        if not self.kept:
            return None
        broken = sorted({path for file in self.kept for path in self.broken(self.family(file))})
        count = sum(self.kept.values())
        return KEPT_NEIGHBOURS.format(entries=_entries(count), were=f"{noun_for(count, 'it', 'they')} "
                                      f"{verb_for(count, 'was')}", files=count_noun(len(self.kept), "file"),
                                      broken=_listed(broken), listed=_listed(sorted(self.kept)))
