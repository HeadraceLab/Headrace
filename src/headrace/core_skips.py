"""The skipped-check part of the core checker (a mixin of CoreChecker): the notes of the checks that did not run on a
file and why, and the measuring, content and size steps of the pipeline that record them."""
import os
import posixpath
from typing import Dict, List, Optional, Tuple
from .checkers.duplication import declared_functions, measured_function_report
from .checker import NamingChecker, DependencyChecker, DuplicationChecker, TestCoverageChecker
from .checkers.patterns import ForbiddenPatternChecker
from .checkers.base import Violation, file_extension, over_cap_violation, windows_file_name
from .languages import (CPP_PART_SUFFIXES, EXTENSION_MAP, R_DOCUMENT_SUFFIXES, is_minified_js, is_swift_manifest,
                        language_family, note_suffixes)
from . import tree_sitter_parser
from .core_rules_file import failing_summary
from .repository_files import over_cap_message
from .utils import refused_name
from .language_checks import AST, OWN, families_with_engine
from .language_table import read_by_ast
from .core_scope import IGNORE_PATTERNS_NOTE, IGNORE_PATTERNS_SUMMARY, MAX_NAME_CHARS, OUTSIDE_SCOPE_NOTE
from .result_notes import Cut, cut
from .source_walk import switched_off_by_a_file
from .skip_notes import (content_tree_sitter_skip, CPP_FILE_OUTSIDE_CPP_PROJECT, CSHARP_FILE_OUTSIDE_CSHARP_PROJECT,
                         DROPPED_HEADER_NOTE,
                         FUNCTION_LENGTH_LABELS, function_length_skip, GENERATED_FILE_SKIPS, GO_FILE_OUTSIDE_GO_PROJECT,
                         JVM_FILE_OUTSIDE_JVM_PROJECT, MINIFIED_FILE_SKIP, NO_DEFAULT_LAYER_NOTE, NO_LAYER_NOTE,
                         NOT_CHECKED_LEVEL,
                         nesting_depth_note, outside_project_note,
                         PHP_FILE_OUTSIDE_PHP_PROJECT, R_FILE_OUTSIDE_R_PROJECT, RUST_FILE_OUTSIDE_RUST_PROJECT,
                         SWIFT_FILE_OUTSIDE_SWIFT_PROJECT, SWIFT_MANIFEST_NOTE)


_WINDOWS = os.name == "nt"


def _windows_spelling(rel: str) -> str:
    """rel as Windows reads it, where a path is judged against the scope by its spelling (part of _left_out_result):
    the trailing dots and spaces of every name and the suffix ::$DATA dropped (checkers.base.windows_file_name), so
    that src/app./n.py, which is src/app/n.py there, is not outside a scope that holds src/app; rel elsewhere"""
    if not _WINDOWS:
        return rel
    parts = rel.split("/")
    return "/".join([part.rstrip(". ") or part for part in parts[:-1]] + [windows_file_name(parts[-1]) or parts[-1]])


# The families whose function lengths come from Python's ast or Headrace's own reader, never from tree-sitter (python, r)
_OWN_LENGTH_FAMILIES = families_with_engine("function length", (AST, OWN))
# The extensions each note covers are those of the family's languages (languages.note_suffixes)
FILE_OUTSIDE_PROJECT_NOTES = {"go": GO_FILE_OUTSIDE_GO_PROJECT, "jvm": JVM_FILE_OUTSIDE_JVM_PROJECT,
                              "rust": RUST_FILE_OUTSIDE_RUST_PROJECT, "php": PHP_FILE_OUTSIDE_PHP_PROJECT,
                              "csharp": CSHARP_FILE_OUTSIDE_CSHARP_PROJECT, "swift": SWIFT_FILE_OUTSIDE_SWIFT_PROJECT,
                              "cpp": CPP_FILE_OUTSIDE_CPP_PROJECT, "r": R_FILE_OUTSIDE_R_PROJECT}
# The notes of a file no language of Headrace reads (decision D8 of 2026-11-12): an extension no language has (spelled
# as in the file name, rework RN7), no extension, and a .h in a project without C++
NO_CHECKS_FOR_EXTENSION = "all checks (Headrace has no checks for {extension} files)"
NO_CHECKS_WITHOUT_EXTENSION = "all checks (Headrace has no checks for a file without an extension)"
H_OUTSIDE_CPP_PROJECT_NOTE = "all checks (a .h file is checked as C++ only in a C++ project)"
# The notes of an extension a language of Headrace reads only in a project of its own family (D8.6): a C++ part outside a
# C++ project and an R Markdown or Quarto document outside an R project, the extension as the file name spells it
CPP_PART_OUTSIDE_NOTE = "all checks (a {extension} file is checked as C++ only in a C++ project)"
R_DOCUMENT_OUTSIDE_NOTE = "all checks (a {extension} file is checked as R only in an R project)"
_OWN_PROJECT_ONLY = {**{suffix: ("cpp", CPP_PART_OUTSIDE_NOTE) for suffix in CPP_PART_SUFFIXES},
                     **{suffix.lower(): ("r", R_DOCUMENT_OUTSIDE_NOTE) for suffix in R_DOCUMENT_SUFFIXES}}
# Every extension a language of Headrace reads, in lower case (as file_extension gives it)
_LANGUAGE_EXTENSIONS = frozenset(suffix.lower() for suffixes in EXTENSION_MAP.values() for suffix in suffixes)
_ALL_CHECKS = "all checks ("
# A source file over the cap on a source file (the designer's answer 4 of 2026-12-12): the parse_error's message, its
# suggestion, the note of each check that did not run, and the note beside ignore_patterns' of a file it exempts
OVER_CAP_SUGGESTION = ("the file is not read, so no check runs on it: exempt it with enforcement.ignore_patterns (a "
                       "generated file, for example), or split it")
OVER_CAP_SKIP = "{check} (not read: {size} bytes, over the cap of {cap} bytes on a source file)"
OVER_CAP_EXEMPTED = ("the cap of {cap} bytes on a source file: {size} bytes, not read, exempted from the cap by "
                     "ignore_patterns")


def not_checked_summary(note: str, rel: str) -> str:
    """The summary of a result for which no check ran: "⏭️ not checked, <reason>: <path>", the reason being the text in
    the parentheses of its note "all checks (<reason>)"""
    reason = note[len(_ALL_CHECKS):-1] if note.startswith(_ALL_CHECKS) and note.endswith(")") else note
    return f"⏭️ not checked, {reason}: {rel}"


class _CoreSkips:
    """The skip methods of CoreChecker: measuring, the content and size steps, and the skipped-check notes"""

    # True when every path checked is in Git's index (the pre-commit check), where no .gitignore pattern applies: the
    # artifact rule then does not read the .gitignore files either (decisions wave 1, cluster D1)
    tracked_paths = False
    # True when every file checked is a file of a change: a whole merge conflict in the code of one is then a finding
    # (core.CoreChecker._conflicts_of_a_change). Set by Headrace for a commit (tracked_paths), and by check --base, which reads
    # the .gitignore files (cli_commands.cmd_check, by guard_checks.judge_files_of_a_change)
    files_of_a_change = False

    def _r_structure(self):
        """The checker of the r section (checkers.r_structure.RStructureChecker) for R files: from the R family's
        effective rules (core_languages.checker_of), created on first use"""
        return self.checker_of("r", "r")

    def _r_artifact(self, rel: str) -> List[Violation]:
        """The artifact rule of the r section for a path that is no source file (design 9d), when r is a project
        language: the finding of a misplaced artifact the repository's .gitignore files do not ignore (any misplaced
        artifact with tracked_paths)"""
        if "r" not in self.languages:
            return []
        from .checkers.r_structure import misplaced_artifact
        settings = self._r_structure().settings
        found = misplaced_artifact(rel, (settings or {}).get("artifacts"))
        if found is None:
            return []
        if self.tracked_paths:
            return [found]
        if self.gitignore is None and getattr(self, "_r_gitignore", None) is None:
            from .gitignore import GitignoreIndex
            self._r_gitignore = GitignoreIndex(self.project_path)
        return [] if (self.gitignore or self._r_gitignore).ignores_path(rel) else [found]

    def _unchecked_note(self, rel: str) -> List[str]:
        """The skipped_checks of a file that is not a source file of this project (language_for_path names no
        language for it): the note of its family (FILE_OUTSIDE_PROJECT_NOTES) that no check runs for a .go file when
        the project language is not go, for a .java or .kt file when the project language is neither java nor
        kotlin, for a .rs file when it is not rust, for a .php file when it is not php, for a .cs file when it is
        not csharp, for a .swift file when it is not swift, for a .R or .r file when it is not r, or for a C++ file
        when it is not cpp, except a .h file
        and a C++ part (.ipp, .inl, .tpp, .tcc), which get no family note (languages.note_suffixes; in a project of the
        family itself these files are source files); DROPPED_HEADER_NOTE for a .h file when C++ is a project language
        (the .h rule left it out); SWIFT_MANIFEST_NOTE for a Swift package manifest (Package.swift,
        Package@swift-*.swift) whatever the project language; for any other file the note that no language of Headrace
        reads it (NO_CHECKS_FOR_EXTENSION, NO_CHECKS_WITHOUT_EXTENSION, H_OUTSIDE_CPP_PROJECT_NOTE); a C++ part or an
        R document outside a project of its family gets the note that it is checked only in such a project
        (CPP_PART_OUTSIDE_NOTE, R_DOCUMENT_OUTSIDE_NOTE)"""
        if is_swift_manifest(rel):
            return [SWIFT_MANIFEST_NOTE]
        ext = file_extension(rel)
        if ext == ".h" and "cpp" in self.languages:
            return [DROPPED_HEADER_NOTE]
        for family, note in FILE_OUTSIDE_PROJECT_NOTES.items():
            # The family's marker suffixes without the shared C++ ones (R: the scripts only, Quarto and R Markdown
            # documents are written for other languages too)
            if ext in note_suffixes(family):
                return [outside_project_note(note, self.languages)]
        if ext == ".h":
            return [H_OUTSIDE_CPP_PROJECT_NOTE]
        # The sentence names the extension as the file name spells it (rework RN7: .Rmd, not .rmd)
        spelled = posixpath.splitext(windows_file_name(rel))[1]
        family, note = _OWN_PROJECT_ONLY.get(ext, (None, None))
        if family is not None and family not in self.languages:
            return [note.format(extension=spelled)]
        if not ext:
            return [NO_CHECKS_WITHOUT_EXTENSION]
        if ext in _LANGUAGE_EXTENSIONS:
            return []
        return [NO_CHECKS_FOR_EXTENSION.format(extension=spelled)]

    def _unchecked_mark(self, rel: str) -> Optional[Tuple[str, str]]:
        """(note, summary) of a file no language of the project reads: the note of _unchecked_note and its
        not-checked summary; None when it gives no note"""
        notes = self._unchecked_note(rel)
        return (notes[0], not_checked_summary(notes[0], rel)) if notes else None

    def _left_out(self, rel: str, listed: bool = False) -> Optional[Tuple[str, str]]:
        """(note, summary) of a file the checks leave out whole, the one statement of their order: outside scope,
        ignored by .gitignore, under a directory the scan skips, exempt from every check (_not_checked; listed: the scan
        listed the file), matched by ignore_patterns (IGNORE_PATTERNS_NOTE), minified JavaScript (MINIFIED_FILE_SKIP);
        None otherwise. check_new_code (_left_out_result) and check_naming read it, through _said_left_out"""
        return self._left_out_and_reason(rel, listed)[0]

    def _left_out_and_reason(self, rel: str, listed: bool = False) -> Tuple[Optional[Tuple[str, str]], Optional[Cut]]:
        """(_left_out's mark, the reason of the directory the scan skips that leaves the file out, None for any other
        kind; core_scope._not_checked_and_reason)"""
        not_checked, reason = self._not_checked_and_reason(rel, listed=listed)
        if not_checked is not None:
            return not_checked, reason
        if self._should_ignore(rel):
            return (IGNORE_PATTERNS_NOTE, IGNORE_PATTERNS_SUMMARY.format(rel=rel)), None
        if is_minified_js(rel):
            return (MINIFIED_FILE_SKIP, not_checked_summary(MINIFIED_FILE_SKIP, rel)), None
        return None, None

    def _said_left_out(self, rel: str, listed: bool = False) -> Optional[Tuple[str, str]]:
        """_left_out of a file whose answer is being made (its result, its naming answer): when a FILE switched off the
        directory that leaves it out, the reason of that directory is handed to the check in hand (result_notes.cut), so
        that the answer names that file and that directory beside the mark's note (design K5, line L1; the
        designer's condition on his answer 1 (a) of 2026-12-19). Only an answer's maker asks it, never a test of another
        file"""
        mark, reason = self._left_out_and_reason(rel, listed)
        if switched_off_by_a_file(reason):
            cut(reason)
        return mark

    def _say_stated(self, rel: str, tree, project_map) -> None:
        """Name in the result of the check in hand what the entries of import_roots and installed_names took from the imports
        of a Python file (tree: its syntax tree, None for another language), whether or not a check judges them
        (checkers.stated_imports; row C07-5)"""
        if tree is None:
            return
        from .checkers.stated_imports import records, uses_of_file
        for record in records(uses_of_file(self.checker_for(rel), rel, tree, project_map)):
            cut(record)

    def _say_stated_of_exempt(self, rel: str, code: str, listed: bool, project_map) -> None:
        """_say_stated of a Python file that the rules leave out of every check (exemptions, ignore_patterns): its imports
        count for the line of an entry as any other file's of the project (the lead's word of 2026-12-29). A file that is
        left out for another reason is none of the scan"""
        from .config_python_start import stated_start
        if stated_start(self.config) is None or not read_by_ast(self.language_of(rel)):
            return
        mark = self._left_out(rel, listed)
        if mark is not None and (mark[0] == IGNORE_PATTERNS_NOTE or mark[0].startswith("file exempt: ")):
            from .checkers.base import parse_python
            self._say_stated(rel, parse_python(code, rel)[0], project_map)

    def _left_out_result(self, rel: str, listed: bool = False):
        """The result of a file the checks leave out whole (_said_left_out): no violation, the risk level
        "not_checked", its note and summary; None otherwise (part of _check_source)"""
        left_out = self._said_left_out(rel, listed)
        if left_out is None:
            return None
        result = self.make_result(rel, [], skipped_checks=[left_out[0]], match_baseline=False)
        result.summary, result.risk_level = failing_summary(result, left_out[1]), NOT_CHECKED_LEVEL
        from .core_not_checked import outside_the_rules  # lazy: core_skips' hub does not reach it
        if left_out[0] == OUTSIDE_SCOPE_NOTE and not self.in_scope(_windows_spelling(rel)):
            outside_the_rules(result)  # outside the rules alone as in its directory (the designer's answer Q6 B)
        return result

    def _over_cap_result(self, rel: str, size: int, cap: int, project_map):
        """The result of a source file over the cap on a source file (repository_files.SOURCE_CAP; the designer's answer
        4 of 2026-12-12), which is never read: a file the checks leave out whole (_left_out) is left out as before,
        and one ignore_patterns exempts says so beside its note; a file no language reads has its result; any other is
        a parse_error that names the file, its size and the cap, with a note for every check that did not run"""
        left_out = self._left_out_result(rel, listed=rel in self._scan_listed(project_map))
        if left_out is not None:
            if left_out.skipped_checks[:1] == [IGNORE_PATTERNS_NOTE]:
                left_out.skipped_checks.append(OVER_CAP_EXEMPTED.format(cap=cap, size=size))
            return left_out
        language = self.language_of(rel)
        if language is None:
            return self._no_language_result(rel)
        from .language_checks import checks_made
        violation = over_cap_violation(rel, over_cap_message(rel, size, cap), OVER_CAP_SUGGESTION)
        skipped = [OVER_CAP_SKIP.format(check=check, size=size, cap=cap) for check in checks_made(language)]
        return self.make_result(rel, [violation], skipped_checks=skipped, checked=rel)

    def _refused_name(self, file_path, rel: str) -> Optional[Violation]:
        """An error-level path violation when the file system refuses the name of rel, the path inside the project
        that file_path names once normalize_path has read it (utils.refused_name, AZL-34: a component or the whole path
        longer than it takes; a component over MAX_NAME_CHARS characters by its length alone, whatever the platform
        reports, as _unusable_target judges it): in the words of _unusable_target where it has some, as check_new_code
        gives them, else "invalid path: <reason>" naming file_path as given; None otherwise"""
        error = refused_name(self.project_path, rel)
        if error is None and not any(len(part) > MAX_NAME_CHARS for part in rel.split("/")):
            return None
        return self._unusable_target(rel, refused=error, shown=str(file_path))

    def _all_checks_skipped(self, rel: str, note: str):
        """The result of a file for which no check ran: no violation, risk 0, go-ahead, the risk level "not_checked"
        (skip_notes.NOT_CHECKED_LEVEL), the one note in skipped_checks and the not-checked summary (not_checked_summary)"""
        result = self.make_result(rel, [], skipped_checks=[note], match_baseline=False)
        result.summary = failing_summary(result, not_checked_summary(note, rel))  # with the rules file's finding
        result.risk_level = NOT_CHECKED_LEVEL
        return result

    def _no_language_result(self, rel: str):
        """The result of a file no language of the project reads (part of _check_source): the r section's artifact
        finding when there is one, otherwise not checked with the note of _unchecked_note (an empty result when it
        gives none)"""
        artifacts = self._r_artifact(rel)
        if artifacts:
            return self.make_result(rel, artifacts)
        notes = self._unchecked_note(rel)
        return self._all_checks_skipped(rel, notes[0]) if notes else self.make_result(rel, [])

    def _language_skips(self, language: str, rel: str = "", generated: bool = False,
                        project_map=None) -> List[str]:
        """Skipped-check notes that depend only on the file's language, path and the rules (in the order the checks
        run): naming and layer dependencies for the languages those checks do not cover, the layer check when no
        layers are configured or when the file (rel, project-relative) matches none of the layers in effect (the two
        notes never appear together), function length for languages other than Python, JS/TS, Go, Java, Kotlin,
        Rust, PHP, C# and Swift (scanner.FUNCTION_LENGTH_FAMILIES), duplicate detection for the languages DuplicationChecker does not
        cover, forbidden patterns for the languages the section does not cover (only when forbidden_patterns has
        something to look for), and the test file check for the languages without test file patterns (only when that
        check is enabled). Notes for other languages read "<check> (not checked for <language>)". The JS/TS, Go,
        Java, Kotlin, Rust, PHP, C# and Swift function length note depends on the content and is added by _check_size. For a
        generated file (generated, see checkers.base.is_generated), the naming, file length, function length and
        test-file notes read "<check> (generated file)" (GENERATED_FILE_SKIPS), each in its place. The note of a file in no layer says that the
        built-in default layers match no file of the project when they match none of project_map's (the scan
        results, or a callable that gives them: _default_layers_unmatched)."""
        from .scanner import FUNCTION_LENGTH_FAMILIES
        naming_skip, file_skip, length_skip, test_skip = GENERATED_FILE_SKIPS
        notes = []
        if generated:
            notes.append(naming_skip)
        elif not NamingChecker.has_rules(language):
            notes.append(f"naming (not checked for {language})")
        if not self.dep_checker.layers:
            notes.append("layer dependencies (no layers configured)")
            notes.extend(self._cycle_layer_notes(language))  # the layer option of dependency_cycles (core_cycles)
        elif not DependencyChecker.supports(language):
            notes.append(f"layer dependencies (not checked for {language})")
        elif rel and self.dep_checker.layer_of(rel) == "unknown":
            notes.append(NO_DEFAULT_LAYER_NOTE if self._default_layers_unmatched(project_map) else NO_LAYER_NOTE)
        if generated:
            notes.extend([file_skip, length_skip])
            notes.extend([nesting_depth_note(length_skip)] if self._nesting_limited(language, rel) else [])
        elif language_family(language) not in FUNCTION_LENGTH_FAMILIES:
            notes.append(f"function length (not checked for {language})")
        if not DuplicationChecker.supports(language):
            notes.append(f"duplicate detection (not checked for {language})")
        if self.checker_of(language, "pattern").active and not ForbiddenPatternChecker.supports(language):
            notes.append(f"forbidden patterns (not checked for {language})")
        if self.checker_of(language, "test").enabled:
            if generated:
                notes.append(test_skip)
            elif not TestCoverageChecker.has_patterns(language):
                notes.append(f"test file check (not checked for {language})")
        return notes

    def _measured(self, rel: str, code: str, language: str, generated: bool):
        """The measurement of a JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++ or R file that is not generated
        (measured_function_report: lengths, the reason tree-sitter could not measure, unread functions, tests), shared
        by the function length check and the duplicate body check, with the nesting depth only where a nesting limit
        is in effect for the file (_nesting_asked); None for Python, a generated file and the other languages"""
        from .scanner import FUNCTION_LENGTH_FAMILIES
        family = language_family(language)
        if read_by_ast(language) or generated or family not in FUNCTION_LENGTH_FAMILIES:
            return None
        return measured_function_report(rel, code, language, self._nesting_limited(language, rel))

    def _nesting_limited(self, language: str, rel: str = "") -> bool:
        """Whether a nesting limit is in effect for the file of language at rel (its family's rules, its entry of
        overrides): only then is the depth computed and are the notes of nesting depth given (a project that sets no
        limit pays nothing and reads nothing of it)"""
        sizes = self.checker_of(language, "size")
        return (sizes.for_path(rel)[0] if rel else sizes).max_nesting is not None

    def _check_content(self, duplication, rel: str, code: str, language: str, tree, project_map: Dict,
                       skipped: Optional[List[str]], generated: bool, measured) -> List[Violation]:
        """The duplicate body check (DuplicationChecker.check_content) with the ranges of the measurement (Python: from
        tree); when it runs for the file and tree-sitter could not measure it, its note (content_tree_sitter_skip)
        follows the function length note"""
        if not duplication.content_applies(code, project_map, rel, generated):
            return []
        if not read_by_ast(language) and measured is None:
            return []
        ranges = tests = None
        if measured is not None:
            lengths, reason, unread, tests = measured
            if reason is not None and skipped is not None:
                skipped.append(content_tree_sitter_skip(FUNCTION_LENGTH_LABELS[language], reason, unread,
                                                        self._load_failure(rel, reason)))
            ranges = [(name, line, lines) for name, line, lines, *_ in lengths]
        return duplication.check_content(code, project_map, rel, tree=tree, ranges=ranges, generated=generated,
                                         tests=tests, skipped=skipped)

    def _check_size(self, rel: str, code: str, language: str, tree, skipped: Optional[List[str]],
                    generated: bool = False, measured=None, project_map=None) -> List[Violation]:
        """File length for every language; function length and methods per class for Python; function length for
        JS/TS, Go, Java, Kotlin, Rust, PHP, C# and Swift, measured with tree-sitter for the functions each language's regex
        rules recognize (the scanner's function_lines path). When tree-sitter cannot measure the file, the function
        length check is added to skipped with the note of the file's language (FUNCTION_LENGTH_LABELS). A generated
        file (generated) gets no size check: its notes are _language_skips' (the designer's answer 4.3 of 2026-11-29:
        no file length either). An R Markdown or Quarto document's length is the lines of its R chunks
        (_size_text). The limits are the file's own (size.overrides, SizeChecker.for_path). Methods per class for the
        seven languages beyond Python, off by default, is core_class_methods' (its notes after function length's;
        project_map: the scan results, for the project's own test locations)."""
        from .scanner import FUNCTION_LENGTH_FAMILIES
        size_checker = self.file_sizes.for_path(rel)[0]
        if read_by_ast(language):
            if not generated:  # a generated file's shapes are not named: its functions' length is not checked
                _shape_notes(code, language, skipped, size_checker.max_nesting is not None, tree)
            return size_checker.check(code, tree=tree, file_path=rel)
        from .core_class_methods import size_step  # lazy: core_skips' hub does not reach it at load
        if generated:
            size_step(self, rel, code, language, True, project_map, skipped)
            return []
        violations = size_checker.check_file_lines(_size_text(code, rel), rel)
        family = language_family(language)
        if family not in FUNCTION_LENGTH_FAMILIES:
            return violations
        if measured is None:
            measured = measured_function_report(rel, code, language, size_checker.max_nesting is not None)
        functions, reason, unread = measured[:3]
        nesting = size_checker.max_nesting is not None  # the notes of nesting depth beside the length's (N8)
        if reason is not None and skipped is not None:
            note = function_length_skip(FUNCTION_LENGTH_LABELS[language], reason, unread,
                                        self._load_failure(rel, reason))
            skipped.extend([note, nesting_depth_note(note)] if nesting else [note])
        _shape_notes(code, language, skipped, nesting, path=rel)
        violations += size_checker.check_function_lengths(functions, rel)
        return violations + size_step(self, rel, code, language, False, project_map, skipped)

    @staticmethod
    def _load_failure(rel: str, reason: Optional[str]) -> str:
        """The reason the grammar of this file could not be loaded, for the GRAMMAR_LOAD_FAILED note ("" otherwise)"""
        if reason != tree_sitter_parser.GRAMMAR_LOAD_FAILED:
            return ""
        return tree_sitter_parser.get_tree_sitter_parser().load_failure(rel) or ""

    @staticmethod
    def _declared_functions(code: str, language: str) -> List[Tuple[str, int]]:
        """The functions [(name, line)] the regex rules of a JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift or C++
        file recognize (checkers.duplication.declared_functions)"""
        return declared_functions(code, language)

    @classmethod
    def _declared_function_lengths(cls, rel: str, code: str, language: str) -> Tuple[List[Tuple], Optional[str], int]:
        """JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift or C++ functions with a measured length [(name, line, lines,
        nested functions, own lines)], why tree-sitter could not measure them, and the number of declared functions
        tree-sitter could not read (checkers.duplication.measured_function_report, without its tests)"""
        return measured_function_report(rel, code, language)[:3]

    def listed_result(self, file_path, code, project_map: Optional[Dict] = None):
        """The check of code as the content of file_path, made for what it does not judge: the one maker of the lines and
        the records of skipped_checks, for a check and for the list alike (the designer's answer I2 (a) of 2026-12-25: "one
        place": "the check's own decisions are the place that knows it"). It starts no program of a second opinion, whose
        line then says that the list cannot know (core_second_opinion.starting_no_program). Its findings and its verdict
        are nobody's: no caller gives them on. project_map: the scan results a check reads; None: none, and the step that
        compares cycles then builds its maps from what the object holds (scan_cache.map_with)"""
        from .core_second_opinion import starting_no_program  # lazy: core_skips' hub does not reach it at load
        with starting_no_program():
            return self.check_new_code(file_path, "" if code is None else str(code), project_map or {})

    def skipped_checks(self, file_path, code: str, project_map: Optional[Dict] = None) -> List[str]:
        """The skipped_checks of the check of code as the content of file_path (listed_result), and nothing else"""
        return list(self.listed_result(file_path, code, project_map).skipped_checks)


def _size_text(code: str, rel: str) -> str:
    """The text whose lines the file length check counts: an R Markdown or Quarto document's R chunks (decisions
    Addendum 8 (5): the prose is no code), every other file whole"""
    from .masking_r import is_r_document, r_chunk_text
    return r_chunk_text(code) if is_r_document(rel) else code


def _shape_notes(code: str, language: str, skipped: Optional[List[str]], nesting: bool, tree=None,
                 path: str = "") -> None:
    """Append to skipped the notes of the shapes of function the check does not measure that the file holds (ruling
    Q10 (b), queue row KN-1), with nesting depth's beside them where a nesting limit is in effect (tree: a Python
    file's syntax tree where the caller has it; path: the file's)"""
    from .core_language_notes import shape_notes, shapes_note
    shapes = shapes_note(code, language, tree, path) if skipped is not None else None
    if shapes:
        skipped.extend(shape_notes(shapes, nesting))
    if skipped is not None:  # a Swift or C# tree with an error: its kinds are not named, which it says (ruling 2)
        from .core_language_notes import kinds_unread_notes
        kinds_unread_notes(code, language, skipped, nesting, path)
