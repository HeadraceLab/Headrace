"""
Detected by files - scan.detect_by_files, the detection of a language by its own files (the designer's answer 31 of
2026-11-27; design-nesting-and-detection-20261128.md section 2, with the lead's rulings F1 to F7 of 2026-11-28)

With the key true and no language named, detection runs as without it and then reads its walk (detected_languages):
- the evidence (Evidence) is a source file the walk over levels 0-5 counts, less a .h (a C or Objective-C header as
  well), a C++ file in a vendored directory and a file outside the rules file's scope; one file is evidence, there is
  no minimum (F4);
- the primary is the one detection gives without the key; only where that is the last-line Python and the walk counts
  no Python file is it the family with the most evidence files among all ten, Python at a tie (the lead's ruling H1 of
  2026-11-29, which replaces the design's F5); JS/TS is typescript when its TypeScript files are the more, JVM kotlin
  when a .kt file is counted. The reach of the shared rules is likewise the one without the key, unless its family has
  no file (config_reach.scanning_reach);
- each of the eight families whose files only a project of the family scans (Python and JS/TS are scanned in every
  project, F3) with evidence and not yet a project language is added after the confirmed ones, in the detection order;
- every language is marked (F1): named (the project names it, or a marker of it at the root or below) or detected
  (the scan took it from the files: by this key, a weak C++ step, the R scripts near the root, the last-line Python).
A walk the budget stopped detects nothing by files (the counts are not whole).
"""
import os
from typing import Dict, Iterable, Tuple

from .detection import DETECTION_ORDER
from .language_suffixes import JAVASCRIPT_SUFFIXES, TYPESCRIPT_SUFFIXES
from .language_table import family_row
from .languages import family_suffixes, language_family, scan_extensions
from .source_walk import is_cpp_vendored_path

NAMED, DETECTED = "named", "detected"
# The families in the detection order (the order of ties, and of the families added)
FAMILY_ORDER = tuple(dict.fromkeys(language_family(language) for language, _ in DETECTION_ORDER))
# The families whose files are scanned in every project: never added, only a primary (F3)
ALWAYS_SCANNED = frozenset(family for family in FAMILY_ORDER if family_suffixes(family) <= scan_extensions(()))
# The language of the suffixes that name the JS/TS and JVM families (a .java file names no language: java is the JVM
# family's name without a .kt file)
_SUFFIX_LANGUAGE = {**dict.fromkeys(JAVASCRIPT_SUFFIXES, "javascript"), **dict.fromkeys(TYPESCRIPT_SUFFIXES, "typescript"),
                    ".kt": "kotlin"}


class Evidence:
    """The evidence files of the walk per family (note), and per language within JS/TS and JVM (the family's name)"""

    def __init__(self, in_scope=None):
        self.in_scope = in_scope  # project-relative path -> whether it is in scope (None: every path)
        self._families: Dict[str, int] = {}
        self._languages: Dict[str, int] = {}

    def note(self, family: str, rel_dir: str, name: str) -> None:
        """Count a source file the walk counted, unless it is a .h, a vendored file of a family with vendored paths (the
        family row's vendored_paths: C++) or outside scope"""
        rel = f"{rel_dir}/{name}" if rel_dir else name
        row = family_row(family)
        if name.endswith(".h") or (row is not None and row.vendored_paths and is_cpp_vendored_path(rel)) or \
                (self.in_scope is not None and not self.in_scope(rel)):
            return
        self._families[family] = self._families.get(family, 0) + 1
        language = _SUFFIX_LANGUAGE.get(os.path.splitext(name)[1])
        if language:
            self._languages[language] = self._languages.get(language, 0) + 1

    def counts(self) -> Dict[str, int]:
        """family -> its evidence files, in the detection order"""
        return {family: self._families[family] for family in FAMILY_ORDER if family in self._families}

    def language(self, family: str) -> str:
        """The language that names a family found by its files: typescript when the TypeScript files are the more,
        kotlin when a .kt file is counted, the family's own name otherwise"""
        if family == "js":
            more = self._languages.get("typescript", 0) > self._languages.get("javascript", 0)
            return "typescript" if more else "javascript"
        if family == "jvm":
            return "kotlin" if self._languages.get("kotlin", 0) else "java"
        return family

    def most(self) -> str:
        """The family with the most evidence files among all ten (FAMILY_ORDER breaks a tie, Python first), python
        with no file at all"""
        best, most = "python", self._families.get("python", 0)
        for family in FAMILY_ORDER:
            if self._families.get(family, 0) > most:
                best, most = family, self._families[family]
        return best


def by_files(primary: str, confirmed: Dict[str, str], evidence: Evidence, supply: bool = False
             ) -> Tuple[str, Tuple[str, ...], Tuple[str, ...], bool]:
    """(primary, languages, the languages added, whether the primary was taken from the files): primary is the
    detection's without the key; confirmed the languages confirmed below the root (language -> directory, in the
    detection order); supply: primary is the last-line Python and has no file, so the family with the most evidence
    files takes its place when it has one (the lead's ruling H1, which replaces the design's F5)"""
    family = evidence.most() if supply else "python"
    from_files = family != "python"
    if from_files:
        primary = next((name for name in confirmed if language_family(name) == family), evidence.language(family))
    languages = (primary,) + tuple(language for language in confirmed if language != primary)
    have = {language_family(language) for language in languages}
    counts = evidence.counts()
    added = tuple(evidence.language(family) for family in FAMILY_ORDER
                  if family not in ALWAYS_SCANNED and family not in have and counts.get(family))
    return primary, languages + added, added, from_files


def language_marks_of(languages: Iterable[str], taken) -> Dict[str, str]:
    """language -> its mark: detected for the languages the scan took from the files (taken), named otherwise"""
    return {language: DETECTED if language in taken else NAMED for language in languages}
