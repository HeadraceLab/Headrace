"""
Detected languages - every language of a repository: today's primary, and the languages confirmed below the root

detect_languages first runs detect_language's root steps outside any budget (detection.root_language: the root markers
of DETECTION_ORDER with their refinements, then the fallbacks). One budgeted phase then finds the other languages: a
breadth-first walk over directory levels 0-5 counts the source files of each family and records the candidate
directories of each language (the directories holding one of its build files); a candidate D confirms its language
when the language's root predicate holds at D (at=D) and a budgeted search below D, at any depth, finds a source file
of the family. Python and JS/TS have no candidates: their files are scanned whatever the project language is. A weak
C++ step of the root steps (a generic Make or Bazel file, a C++ source in the root, a C++ build file one or two levels
below) makes C++ the primary only when the walk counts at least as many C++ files as Python files; otherwise C++ is
confirmed at the weak step's directory and the primary is the strong root step's, or step 4's (follow-up ruling X1).
"""
import os
from functools import partial
from itertools import islice
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .build_file_patterns import named_as_build_file
from .detection import (_DEFAULT_LANGUAGE, _R_FALLBACK_LEVELS, _XCODE_DIRECTORY_SUFFIXES, _cpp_strong_markers,
                        _csharp_markers, _kotlin_markers, _r_markers, _root_holds, _source_file_within,
                        _swift_markers, one_detection_run, root_language)
from .jvm_detection import _java_sources_only
from .languages import (EXTENSION_MAP, SWIFT_MANIFEST, family_marker_suffixes, is_family_manifest, is_minified_js,
                        is_swift_manifest, language_family)
from .source_walk import (CPP_STRONG_BUILD_FILES, CSHARP_PROJECT_FILE, CSHARP_SOLUTION_FILES, R_MARKER_FILES,
                          begin_gitignore_listing, enter_directory, ignores_file, should_skip_dir)
from .detected_by_files import Evidence, by_files, language_marks_of


# The directory entries the second phase may list in all (the walk, the predicates, the searches below candidates and
# the JVM-name check), the deepest directory level the walk lists (the root is level 0), and the candidates evaluated
# per language, shallowest first
DETECTION_BUDGET = 50_000
DETECTION_LEVELS = 5
CANDIDATE_LIMIT = 32
DETECTION_STOPPED_EARLY = (
    "language detection stopped early (50000 directory entries, or 32 candidate directories for one language); "
    "name the project languages with language, --language or HEADRACE_LANGUAGE to scan the others")

# The candidates of each language, in DETECTION_ORDER order: the build files that make a directory a candidate, the
# directory names (or suffixes) that do, and the root predicate tried at the candidate. The generic C++ markers (Make,
# Bazel) and the Python and JS/TS markers are never candidates
_CANDIDATES = (
    ("csharp", (CSHARP_PROJECT_FILE,) + CSHARP_SOLUTION_FILES, (), _csharp_markers),
    ("swift", (SWIFT_MANIFEST,), _XCODE_DIRECTORY_SUFFIXES, _swift_markers),
    ("cpp", CPP_STRONG_BUILD_FILES, (), _cpp_strong_markers),
    ("php", ("composer.json",), (), _root_holds("composer.json")),
    ("r", R_MARKER_FILES, (), _r_markers),
    ("go", ("go.mod", "go.work"), (), _root_holds("go.mod", "go.work")),
    ("kotlin", ("build.gradle.kts", "settings.gradle.kts"), ("src",), _kotlin_markers),
    ("java", ("pom.xml", "build.gradle", "settings.gradle"), (), _root_holds("pom.xml", "build.gradle",
                                                                             "settings.gradle")),
    ("rust", ("Cargo.toml",), (), _root_holds("Cargo.toml")),
)
# The family of each source suffix that counts for detection, as written (the scan compares suffixes as written;
# languages.family_marker_suffixes: an R document counts no file, M8)
_SUFFIX_FAMILY = {suffix: family for family in {language_family(language) for language in EXTENSION_MAP}
                  for suffix in family_marker_suffixes(family)}


class BudgetSpent(Exception):
    """A walk listed more directory entries than its WalkBudget allows"""


class WalkBudget:
    """The directory entries the walks sharing it may list (the predicates, _source_file_within and
    source_walk.walk_source_files take one as budget): spend(n) counts n more and raises BudgetSpent past size;
    take(entries) reads a listing through it and stops reading when it runs out"""

    def __init__(self, size: int):
        self.size, self.spent = size, 0

    def spend(self, entries: int) -> None:
        self.spent += entries
        if self.spent > self.size:
            raise BudgetSpent(self.size)

    def take(self, entries) -> list:
        """The entries of the iterator entries, counted by spend: at most the entries left plus one are read, so
        BudgetSpent is raised exactly when the listing holds more than were left (nothing is read when none are)"""
        taken = list(islice(entries, max(self.size - self.spent + 1, 0)))
        self.spend(len(taken))
        return taken


@dataclass(frozen=True)
class DetectedLanguages:
    """The languages of a repository: primary (always a supported language); languages (the primary first, then the
    confirmed ones in DETECTION_ORDER order, one name per family); markers (language -> the project-relative directory
    that confirmed it, "." for the root); file_counts (family -> the source files the walk over levels 0-5 counted);
    truncated (the budget ran out, or a family with sources ran out of candidates); fallback (no root step hit, so the
    primary was taken from the files: the detection's last-line fallback, the designer's answer of 2026-11-28, item 7)"""
    primary: str
    languages: Tuple[str, ...]
    markers: Dict[str, str]
    file_counts: Dict[str, int]
    truncated: bool
    fallback: bool = False
    # scan.detect_by_files true (the designer's answer 31): marks, language -> "named" or "detected" (F1); evidence,
    # family -> its evidence files (detected_by_files.Evidence); by_files, the languages the key added; primary_by_files,
    # whether the primary was taken from the files (F5). None, {} and False with the key off
    marks: Optional[Dict[str, str]] = None
    evidence: Optional[Dict[str, int]] = None
    by_files: Tuple[str, ...] = ()
    primary_by_files: bool = False
    # the notes of the files the detection's reads refused (result_notes; kept with the detection, its owner the scan's
    # ProjectScanning, and named in every result of the guard that uses it: the lead's ruling A of 2026-12-18), and
    # the records of those that are cuts (result_notes.Cut: each note of a cut is among notes)
    notes: Tuple[str, ...] = ()
    cuts: Tuple = ()

    def warnings(self) -> List[str]:
        """The scan warning of a detection that stopped early (DETECTION_STOPPED_EARLY), or none"""
        return [DETECTION_STOPPED_EARLY] if self.truncated else []


def detect_languages(project_path: Path, *, gitignore, budget: int = DETECTION_BUDGET, by_files: bool = False,
                     in_scope=None) -> DetectedLanguages:
    """The languages of the repository at project_path (see the module docstring): the primary is detect_language's
    (the root steps outside the budget, the walk's counts for a weak C++ step); budget (default 50,000 directory
    entries) bounds the phase that finds the others. gitignore is the project's .gitignore index or None, as for
    detect_language. by_files (scan.detect_by_files true) adds the families found by their own files and marks every
    language (detected_by_files); in_scope (project-relative path -> whether it is in the rules file's scope; None:
    every path) bounds their evidence"""
    with one_detection_run():  # each file read once in the run (a solution: by the C# and the C++ markers, twice)
        strong, weak = root_language(Path(project_path), gitignore=gitignore)
        return _detect(Path(project_path), gitignore, budget, strong, weak, Evidence(in_scope) if by_files else None)


def default_language(project_path: Path, strong: Optional[str], weak: Optional[str], *, gitignore) -> str:
    """detect_language after its root steps (root_language's strong and weak) when no strong step alone decides: a
    weak C++ step weighed against the walk's counts, then step 4 of the design, the confirmed language whose family has
    the most counted source files, if more than Python's (ties by DETECTION_ORDER), else r when the .R and .r files
    within two directory levels of the root are at least as many as the Python files there (the marker-less fallback
    of the R milestone), else python. The primary of detect_languages, with one walk"""
    return _detect(Path(project_path), gitignore, DETECTION_BUDGET, strong, weak).primary


class _Walk:
    """What the walk over levels 0-5 found: the source files per family, those within _R_FALLBACK_LEVELS of the root
    (near, for the step-4 fallback) and the candidate directories per language (shallowest first, each directory
    once)"""

    def __init__(self, evidence: Optional[Evidence] = None):
        self.evidence = evidence  # the files that are evidence for scan.detect_by_files (None: the key off)
        self.counts: Dict[str, int] = {}
        self.near: Dict[str, int] = {}
        self.candidates: Dict[str, List[str]] = {language: [] for language, *_ in _CANDIDATES}

    def note_directory(self, rel_dir: str, entries) -> None:
        """Record the candidates a listed directory makes"""
        here = rel_dir or "."
        for language, names, directories, _ in _CANDIDATES:
            if any(self._marks(entry, names, directories) for entry in entries):
                self.candidates[language].append(here)

    @staticmethod
    def _marks(entry, names, directories) -> bool:
        """Whether an entry marks a candidate: a build file by its name whatever the entry is
        (build_file_patterns.named_as_build_file, the one function of every level: brief w73, ruling 2), or a directory of one of
        directories (an Xcode project)"""
        if named_as_build_file(entry, names):
            return True
        try:
            return entry.is_dir(follow_symlinks=False) and any(
                entry.name.endswith(name) and entry.name != name if name.startswith(".") else entry.name == name
                for name in directories)
        except OSError:
            return False

    def note_file(self, rel_dir: str, entry, gitignore, depth: int = 0) -> None:
        """Count a listed file that is a source file of a family (depth: its directory's level)"""
        name = entry.name
        family = _SUFFIX_FAMILY.get(os.path.splitext(name)[1])
        if family is None or is_minified_js(name) or is_swift_manifest(name) or ignores_file(gitignore, rel_dir, name):
            return
        try:
            if entry.is_file():
                self.counts[family] = self.counts.get(family, 0) + 1
                if depth <= _R_FALLBACK_LEVELS:
                    self.near[family] = self.near.get(family, 0) + 1
                if self.evidence is not None:
                    self.evidence.note(family, rel_dir, name)
        except OSError:
            pass


def _walk(project_path: Path, gitignore, budget: WalkBudget, evidence: Optional[Evidence] = None) -> _Walk:
    """The breadth-first walk over levels 0-5, entering only the directories the scan enters (should_skip_dir with
    the .gitignore index); raises BudgetSpent when the budget runs out"""
    found = _Walk(evidence)
    level = [(str(project_path), "")]
    listing = begin_gitignore_listing(gitignore)
    for depth in range(DETECTION_LEVELS + 1):
        below = []
        for directory, rel_dir in level:
            try:
                with os.scandir(directory) as it:
                    entries = sorted(budget.take(it), key=lambda entry: entry.name)
            except OSError:
                continue
            enter_directory(gitignore, listing, rel_dir, entries)
            found.note_directory(rel_dir, entries)
            for entry in entries:
                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                if not is_dir:
                    found.note_file(rel_dir, entry, gitignore, depth)
                elif depth < DETECTION_LEVELS and not should_skip_dir(directory, entry.name, project_path,
                                                                      gitignore=gitignore):
                    below.append((entry.path, f"{rel_dir}/{entry.name}" if rel_dir else entry.name))
        level = below
    return found


def _detect(project_path: Path, gitignore, budget: Optional[int], primary: Optional[str],
            weak: Optional[str] = None, evidence: Optional[Evidence] = None) -> DetectedLanguages:
    """The second phase, after the root steps: primary is the strong root step's language (None where none hit: step 4
    then picks it), weak the directory of a weak C++ step that hit before it (root_language). The weak step makes C++
    the primary when the walk counts at least as many C++ files as Python files (a walk the budget stopped counts
    none, so C++ stays, as before the ruling); otherwise C++ is confirmed at weak"""
    fallback = primary is None and weak is None
    taken = set()  # the languages the scan took from the files (F1): a weak C++ step, the step-4 fallbacks
    spent = WalkBudget(DETECTION_BUDGET if budget is None else budget)
    confirmed: Dict[str, str] = {}
    truncated = False
    walked = None
    if weak is not None:
        taken.add("cpp")
    try:
        walked = _walk(project_path, gitignore, spent, evidence)
        if weak is not None and walked.counts.get("cpp", 0) >= walked.counts.get("python", 0):
            primary, weak = "cpp", None
        truncated = _confirm(project_path, gitignore, spent, walked, primary, confirmed, weak)
    except BudgetSpent:
        truncated = True
        if weak is not None and walked is None:
            primary, weak = "cpp", None
        elif weak is not None:
            confirmed.setdefault("cpp", weak)
    walked = walked or _Walk()
    last_line = False
    if primary is None:
        primary = _most_files(confirmed, walked.counts)
        if primary == "python":
            # The last fallback (design 0.2, Addendum 6 ruling 3): no confirmed language beats Python's count, so a
            # repository of R scripts without a marker (numbered analysis scripts one level down) is R when its .R and
            # .r files within two levels of the root are at least as many as its Python files there; a family
            # confirmed below the root is never overridden
            if walked.near.get("r", 0) >= max(1, walked.near.get("python", 0)):
                primary = "r"
        if primary not in confirmed:
            taken.add(primary)  # the last-line Python, or R by its scripts near the root: taken from the files (F1)
        last_line = primary == "python"
    if evidence is not None and not truncated:  # scan.detect_by_files: the files supply a last-line Python without one
        supply = last_line and not walked.counts.get("python", 0)
        return _by_files(primary, confirmed, walked, fallback, taken, evidence, supply)
    markers = {primary: confirmed.get(primary, "."), **confirmed}
    languages = (primary,) + tuple(language for language in confirmed if language != primary)
    counts = {family: walked.counts[family] for family in sorted(walked.counts)}
    if evidence is None:
        return DetectedLanguages(primary, languages, markers, counts, truncated, fallback)
    return DetectedLanguages(primary, languages, markers, counts, truncated, fallback, language_marks_of(languages, taken), {})


def _by_files(primary: str, confirmed: Dict[str, str], walked: _Walk, fallback: bool, taken: set, evidence: Evidence,
              supply: bool) -> DetectedLanguages:
    """_detect's end with scan.detect_by_files true and a whole walk (detected_by_files.by_files): the primary as
    without the key, or, where that is the last-line Python and the walk counts no Python file (supply), the family
    with the most evidence files (the lead's ruling H1); then the families found by their own files after the
    confirmed ones"""
    primary, languages, added, from_files = by_files(primary, confirmed, evidence, supply)
    markers = {primary: confirmed.get(primary, "."), **confirmed}
    counts = {family: walked.counts[family] for family in sorted(walked.counts)}
    taken = taken | set(added) | ({primary} if from_files and primary not in confirmed else set())
    return DetectedLanguages(primary, languages, markers, counts, False, fallback, language_marks_of(languages, taken),
                             evidence.counts(), added, from_files)


def _confirm(project_path: Path, gitignore, budget: WalkBudget, walked: _Walk, primary: Optional[str],
             confirmed: Dict[str, str], weak: Optional[str] = None) -> bool:
    """Try the candidates of each language whose family is not the primary's, at most CANDIDATE_LIMIT each,
    shallowest first; fill confirmed (language -> directory, in DETECTION_ORDER order; C++ at weak, the directory of
    a weak C++ step that did not win, when one is given) and return whether a family with sources ran out of
    candidates"""
    families = {language_family(primary)} if primary else set()
    left_over = []
    for language, _, _, predicate in _CANDIDATES:
        family = language_family(language)
        if language == "cpp" and weak is not None and family not in families:
            confirmed[language] = weak
            families.add(family)
        if family in families:
            continue
        candidates = walked.candidates[language]
        for directory in candidates[:CANDIDATE_LIMIT]:
            if predicate(project_path, gitignore=gitignore, at=directory, budget=budget) \
                    and _family_source_below(project_path, family, directory, gitignore, budget):
                confirmed[_jvm_name(project_path, gitignore, budget, directory) if family == "jvm" else language] = \
                    directory
                families.add(family)
                break
        else:
            if len(candidates) > CANDIDATE_LIMIT:
                left_over.append(family)
    return any(family not in families and walked.counts.get(family, 0) > 0 for family in left_over)


def _family_source_below(project_path: Path, family: str, directory: str, gitignore, budget: WalkBudget) -> bool:
    """Whether a source file of the family (languages.family_marker_suffixes: an R document is none) lies below the
    candidate directory, at any depth (the scan's skip rules and .gitignore; a manifest of the family named like a
    source, languages.is_family_manifest, is none: Swift's Package.swift); stops at the first one"""
    exclude = partial(is_family_manifest, family)
    return _source_file_within(project_path, sorted(family_marker_suffixes(family)), None, exclude=exclude,
                               gitignore=gitignore, at=directory, budget=budget)


def _jvm_name(project_path: Path, gitignore, budget: WalkBudget, directory: str) -> str:
    """The one name of a JVM family confirmed below the root: java when the build at directory holds Java application
    code only (_java_sources_only, budgeted), otherwise kotlin"""
    return "java" if _java_sources_only(project_path, gitignore=gitignore, at=directory, budget=budget) else "kotlin"


def _most_files(confirmed: Dict[str, str], counts: Dict[str, int]) -> str:
    """Step 4: the confirmed language whose family has the most counted source files, if more than Python's; ties go
    by DETECTION_ORDER (confirmed is in that order); python otherwise"""
    best, most = "python", counts.get("python", 0)
    for language in confirmed:
        count = counts.get(language_family(language), 0)
        if count > most:
            best, most = language, count
    return best


_DEFAULT_LANGUAGE.append(default_language)
