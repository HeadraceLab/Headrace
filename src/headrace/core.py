"""
Core - core checking logic

Holds the main checking methods and data classes: runs the checkers, computes the risk score, and builds the summary.
"""

import ntpath
import os
import posixpath
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field

from .repository_files import FILE_KINDS, TOO_LARGE, OverCap, read_repository_file
from .source_decoding import code_problem, read_source, python_stops_at_a_mark, whole_conflicts
from .safe_io import path_exists, path_is_file
from .checker import (
    NamingChecker,
    DependencyChecker,
    DuplicationChecker,
)
from .budgets import heavy_words
from .checkers.base import (
    Violation,
    heavy_name_error,
    decode_new_python_code,
    decode_python_source,
    language_for_path,
    normalize_rel_path,
    normalize_listed_path,
    parse_python,
    parsed_python,
    is_generated,
    is_generated_go,  # noqa: F401  (re-exported: the Go rule of is_generated)
    strip_bom,
    too_complex_violation,
    open_conflict_error,
    undecodable_source_error,
)
from .config_not_read import add_not_read_notes
from .file_info import file_digest
from .result_notes import OPEN_CONFLICT, Cut, check_in_hand, cut, cuts_in_hand, hand, in_a_check, notes_in_hand
from .visible import visible
from .core_findings import KIND, cap_setting, made_for
from .core_rules_file import unloaded_for, with_finding
from .language_checks import languages_running
from .language_table import read_by_ast
from .utils import error_reason
from .unsearchable import untold_within
from .skip_notes import (  # noqa: F401  (re-exported: moved to skip_notes)
    content_tree_sitter_skip, CPP_FILE_OUTSIDE_CPP_PROJECT, CPP_FUNCTION_LENGTH_SKIPS,
    CSHARP_FILE_OUTSIDE_CSHARP_PROJECT, CSHARP_FUNCTION_LENGTH_SKIPS, FUNCTION_LENGTH_LABELS, function_length_skip,
    FUNCTION_LENGTH_SKIPS, GENERATED_FILE_SKIPS, GITIGNORED_FILE_NOTE, GO_FILE_OUTSIDE_GO_PROJECT,
    GO_FUNCTION_LENGTH_SKIPS, grammar_load_failed_note, GRAMMAR_LOAD_FAILED_SKIP, JAVA_FUNCTION_LENGTH_SKIPS,
    JS_FUNCTION_LENGTH_SKIPS, JVM_FILE_OUTSIDE_JVM_PROJECT, KOTLIN_FUNCTION_LENGTH_SKIPS, MINIFIED_FILE_SKIP,
    PHP_FILE_OUTSIDE_PHP_PROJECT, PHP_FUNCTION_LENGTH_SKIPS, R_FILE_OUTSIDE_R_PROJECT, RUST_FILE_OUTSIDE_RUST_PROJECT,
    RUST_FUNCTION_LENGTH_SKIPS, SWIFT_FILE_OUTSIDE_SWIFT_PROJECT, SWIFT_FUNCTION_LENGTH_SKIPS, SWIFT_MANIFEST_NOTE,
    NOT_CHECKED_LEVEL)
from .core_scope import MAX_NAME_CHARS  # noqa: F401  (re-exported: moved to core_scope)
from .core_scope import _CoreScope
from .core_families import _CoreFamilies
from .core_skips import FILE_OUTSIDE_PROJECT_NOTES  # noqa: F401  (re-exported: moved to core_skips)
from .core_skips import _CoreSkips
from .skip_notes import ParseErrorNote  # the note of a check that stops at a parse_error
from .core_naming import _CoreNaming
from .core_unclosed import unclosed_notes
from .core_report import _CoreReport
from .core_cycles import _CoreCycles
from .core_baseline import _CoreBaseline
from .core_languages import _CoreLanguages
from .core_second_opinion import _CoreSecondOpinion, of_rules
from .core_score import (SEVERITY_SCORES, ZERO_POINT_INFO_TYPES, FULL_POINT_TYPES,  # noqa: F401  (moved to core_score)
                         violation_points, DUPLICATION_MAX_SCORE, SIZE_MAX_SCORE, risk_score_of, SEVERITY_NAMES,
                         _SEVERITY_PLURALS,
                         severity_counts_text, block_reason, risk_level_of, decide, score_points, points_sum_text,
                         threshold_text)
from .baseline import (counted, counted_of, group_header, judged_lines, known_line, known_paragraph,  # noqa: F401
                       known_tail, marks, moved_files, tagged, total_counts)  # (the outputs' helpers)


# Whether check_bytes recognizes drive letters by Windows rules: on Windows C:/x, C:\x, and C:x all carry a drive
# and are rejected as absolute paths; on POSIX they are ordinary relative paths
_WINDOWS = os.name == "nt"
# The languages the unused-imports check reads (the table's cell: Python's tree only)
UNUSED_IMPORT_LANGUAGES = languages_running("unused imports")


# The suggestion of a "file does not exist" or "not a file" result (decision D10 of 2026-11-12)
# (rework RN3: in words true for the Python API too, where the directory given to Headrace decides)
RESOLVED_AGAINST_PROJECT = ("the path is resolved against the project directory (the directory given to Headrace, "
                            "HEADRACE_PROJECT or the client's workspace root for the MCP server, or the directory the "
                            "server or the command was started in)")


@dataclass
class CheckResult:
    """Check result"""
    file: str
    violations: List[Violation] = field(default_factory=list)
    risk_score: int = 0
    go_ahead: bool = True
    summary: str = ""
    timestamp: float = field(default_factory=time.time)
    # "low", "medium" or "high" (risk_level_of), or "not_checked" (NOT_CHECKED_LEVEL) when no check ran for the file
    risk_level: str = "low"
    # The checks that did not run for this file, one English sentence each (for example "layer dependencies (no
    # layers configured)"); empty when every check ran
    skipped_checks: List[str] = field(default_factory=list)
    # The size thresholds in effect: max_file_lines, max_function_lines, max_class_methods, warn_file_lines and
    # warn_function_lines (None when not set), and source, where the rules come from ("built-in defaults" or the
    # project-relative path of the rules file); empty for a result built without a checker
    thresholds: Dict[str, Any] = field(default_factory=dict)
    # The points each violation type adds to the risk score (core_score.score_points); empty when nothing adds points
    score_points: Dict[str, int] = field(default_factory=dict)
    # Why the result does not pass (core_score.block_reason); None when it passes
    block_reason: Optional[str] = None
    # How the check read the file (core_analysis_mode): "ast", "own" or "own+tree-sitter"; None when no check ran for
    # the file, and for a file or path error
    analysis_mode: Optional[str] = None
    # The records of the cuts this result names (result_notes.Cut: a check that ran on less than the file holds), each
    # once, each with its note among skipped_checks (design K3, the record of a cut: its one way out; one name, skips,
    # in the API as in every output); empty when none
    skips: List[Cut] = field(default_factory=list)


def written_size(code, cap: Optional[int]) -> Optional[int]:
    """The size in bytes of code as safe_write writes it (UTF-8), when it is over cap (the cap on a source file, counted
    in bytes before decode, the designer's answer 4); None when it is not (a text of at most cap // 4 characters is
    never encoded to tell)"""
    if cap is None or not isinstance(code, str) or len(code) * 4 <= cap:
        return None
    size = len(code.encode("utf-8", "surrogatepass"))
    return size if size > cap else None


class CoreChecker(_CoreScope, _CoreFamilies, _CoreSkips, _CoreNaming, _CoreReport, _CoreBaseline, _CoreLanguages,
                  _CoreCycles, _CoreSecondOpinion):
    """Core checker"""

    # The rules file that could not be loaded (core_rules_file.Unloaded), set by Headrace; None: the rules loaded. And
    # the enforcement file that could not be loaded, and the family files by family (core_rules_file.unloaded_for)
    rules_unloadable = enforcement_unloadable = None
    family_unloadable: Dict = {}
    # The ConfigManager that read the rules (the rules as written: core_class_methods.limit_for; the notes of the
    # settings it did not read, not_read_notes), set by Headrace
    config_manager = None

    @staticmethod
    def kept_notes() -> Tuple[str, ...]:
        """The notes kept with the guard's detection, which every result of the guard uses: the guard sets it
        (Headrace.__init__); none for a checker made alone. The scan's map is not here: using it hands its notes"""
        return ()

    @staticmethod
    def held_notes() -> Tuple[str, ...]:
        """The notes kept with the scan's map the guard holds now (none before a scan): the guard sets it"""
        return ()

    @staticmethod
    def kept_cuts() -> Tuple[Cut, ...]:
        """The records of the cuts kept with the guard's detection, as kept_notes gives their notes: the guard sets it;
        none for a checker made alone"""
        return ()

    @staticmethod
    def root_cuts() -> Tuple[Cut, ...]:
        """The record of the guard's root where it lies below a rules file not used (project_roots.root_below_rules,
        decided once in each call): the guard sets it; none for a checker made alone"""
        return ()

    @staticmethod
    def held_cuts() -> Tuple[Cut, ...]:
        """The records of the cuts kept with the scan's map the guard holds now, as held_notes gives their notes: the
        guard sets it"""
        return ()

    @property
    def named_cuts(self) -> Tuple[Cut, ...]:
        """The records of the cuts a result names, each once, as not_read_notes names their notes: inside a check
        (a road), those of the kept things it used and those its readers and steps handed (the file's scan entry's
        among them: _entry_in_hand); outside one, those kept with what the guard holds"""
        found = dict.fromkeys(self.kept_cuts())
        found.update(dict.fromkeys(self.root_cuts()))  # the root's record (letter 10 (a)), asked, never kept
        found.update(dict.fromkeys(cuts_in_hand() if in_a_check() else self.held_cuts()))
        return tuple(found)

    def gated_cuts(self, file_path) -> Tuple[Tuple[Cut, ...], Set[str]]:
        """The records of the cuts a result of file_path names after the exemption gate (_exempt_cuts_dropped), and the
        notes, as visible writes them, of those the gate takes out, which leave the result with them: the one gate of
        cuts for every result of a file (make_result)"""
        named = self.named_cuts
        cuts = self._exempt_cuts_dropped(file_path, named)
        return cuts, {visible(record.note()) for record in named} - {visible(record.note()) for record in cuts}

    @property
    def not_read_notes(self):
        """The notes of the rules' settings the loader did not read as written (config_not_read), and of the files of
        the project not used, each once. Inside a check (a road): what the readers of this check and of the kept things
        it used refused (detection's kept notes, then the notes in hand). Outside one: a statement about the guard's
        data as it stands, the notes kept with what it holds (detection's; the scan's kept map's once one is held),
        never the memory of a collector (brief w73, ruling 4)"""
        found = dict.fromkeys(getattr(self.config_manager, "not_read_notes", ()))
        found.update(dict.fromkeys(visible(note) for note in self.kept_notes()))
        found.update(dict.fromkeys(visible(record.note()) for record in self.root_cuts()))  # the root's (10 (a))
        found.update(dict.fromkeys(notes_in_hand() if in_a_check() else
                                   tuple(visible(note) for note in self.held_notes())))
        return tuple(found)
    
    def __init__(self, project_path: Path, language: str, config: Dict,
                 go_ahead_threshold: int = 60, ignore_patterns: List[str] = None,
                 warn_unmatched_layers: bool = False, rules_source: str = "built-in defaults", *, gitignore,
                 languages=None, cpp_roots=None, reach_language: Optional[str] = None, config_manager=None):
        from .unsearchable import absolute_project
        self.project_path = absolute_project(project_path)  # the place its reads are judged against (k2scan-1)
        # the rules as written, before the checkers are built: their limit of methods per class is its one answer
        self.config_manager = config_manager
        self.languages: Tuple[str, ...] = tuple(languages) if languages else (language,)
        self.cpp_roots: Tuple[str, ...] = tuple(cpp_roots or ())
        # The project's .gitignore index (headrace.gitignore.GitignoreIndex), or None for the hard-coded rules only: a
        # file it ignores is not checked (GITIGNORED_FILE_NOTE), and the walks below leave such files out
        self.gitignore = gitignore
        self.language = language
        # The language whose family the reach of the shared rules follows (config_infer_families.reach_language; the
        # primary when not given)
        self.reach_language = reach_language or language
        self.config = config
        self.go_ahead_threshold = go_ahead_threshold
        self.ignore_patterns = ignore_patterns or []
        # The scope of the rules file (None: every file is in scope)
        self.scope = config.get("scope") or None
        # The exemptions of the rules file: [{"pattern", "reason"}]
        self.exemptions = config.get("exemptions") or []
        self.warn_unmatched_layers = warn_unmatched_layers
        self._warned_layers = set()
        # The scan results the unmatched layers were last worked out for: (files list, its length)
        self._layers_checked_for: Optional[Tuple[List, int]] = None
        # Source files outside scope, listed on first need (see _lies_outside_scope)
        self._files_outside_scope: Optional[List[str]] = None
        # Initialize the checkers of the project language from its effective rules (rules_for_language); checkers for files in
        # other languages are created on demand (_checkers_for, checker_of)
        primary_rules = self.rules_for_language(language)
        self.naming_checker = NamingChecker(primary_rules.get("naming", {}), language, project_path)
        self.dep_checker = self._dependency_checker(language)
        self.dup_checker = self._exempting(DuplicationChecker(language, primary_rules.get("duplication", {}),
                                                              project_path))
        self._other_language_checkers: Dict[str, tuple] = {}
        # The scan entries of the project's files of each disk-index family (DISK_INDEX_FAMILIES: Java and Kotlin,
        # Rust, PHP) read from disk, by family and path, with the size and mtime they were read at (see _family_entries)
        self._family_entry_cache: Dict[str, Dict[str, Tuple[int, int, Dict]]] = {}
        # The disk signatures held for the length of a scan snapshot (see hold_disk_signature): None outside one,
        # {family: signature} of the signatures read within one
        self._held_signature: Optional[Dict[str, Tuple]] = None
        # C++ with a scope: the scan results hold only the files within it, so the own-definition set of the
        # dangerous calls (R31) is read from every C++ file on disk (_cpp_disk_definitions): (the disk signature it
        # was read at, the set, the files too heavy to walk), and path -> (size, mtime_ns, names or the refusal) of
        # each file read
        self._cpp_definitions: Optional[Tuple[Tuple, Set[str], Tuple]] = None
        self._cpp_file_definitions: Dict[str, Tuple[int, int, object]] = {}
        # The size, test-file, pattern and unused-import checkers: the shared rules', the primary family's (the public
        # attributes) and each family's own (core_languages); the project thresholds
        self._init_family_checkers(rules_source)
        self.second_opinion = of_rules(config, project_path)  # None: the rules name none (the designer's answer 40)

    def write_closed(self, paths, shown: str) -> Optional[str]:
        """Why a write to paths is closed for this checker's session, None when it is not: the one answer
        (core_second_opinion_closed.closed_reason) of what closes for it (closing_of: its second opinion, or every
        file while its rules file cannot be loaded), for a writer below the engine (sync)"""
        from .core_second_opinion_closed import closed_reason, closing_of
        return closed_reason(closing_of(self), self.project_path, paths, shown)

    def language_of(self, rel: str) -> Optional[str]:
        """languages holds the project's languages, primary first, and cpp_roots the C++ roots of the .h rule. The
        language a file (project-relative path) is checked in: the one its suffix names within the project's
        set, with the .h rule (checkers.base.language_for_path); None for a file no check covers"""
        return language_for_path(rel, self.languages, self.cpp_roots)

    def checker_for(self, file_path: str) -> DependencyChecker:
        """The layer dependency checker of a file's own language (the project's checker for a file of no language)"""
        return self._checkers_for(self.language_of(normalize_rel_path(file_path)) or self.language)[1]

    def _checkers_for(self, language: str) -> tuple:
        """(naming, dependency, duplication) checkers of a language, from its effective rules (rules_for_language): the
        project language's family (JS and TS, Java and Kotlin, see languages.language_family) takes the naming rules
        of the rules file, files in other languages that language's default naming rules with only naming.ignore and
        naming.override_bases of the rules file (the shared naming styles are written for the project language), each
        with its family's rules (languages) laid over them."""
        if language == self.language:
            return self.naming_checker, self.dep_checker, self.dup_checker
        if language not in self._other_language_checkers:
            rules = self.rules_for_language(language)
            self._other_language_checkers[language] = (
                NamingChecker(dict(rules.get("naming", {}) or {}), language, self.project_path),
                self._dependency_checker(language),
                self._exempting(DuplicationChecker(language, rules.get("duplication", {}), self.project_path)),
            )
        return self._other_language_checkers[language]
    
    @property
    def duplication_max_score(self) -> int:
        """duplication.max_score of the rules (normalised to an integer from 0 to 100 when they are read), else 20"""
        return cap_setting(self.config, DUPLICATION_MAX_SCORE)  # a cap key of the table (core_findings)

    @property
    def size_max_score(self) -> int:
        """size.max_score of the rules (normalised to an integer from 0 to 100 when they are read), else 100"""
        return cap_setting(self.config, SIZE_MAX_SCORE, "size.max_score")  # a cap key of the table (core_findings)

    def make_result(self, file_path: str, violations: List[Violation],
                    skipped_checks: Optional[List[str]] = None, checked: Optional[str] = None,
                    match_baseline: bool = True, tree=None, owners=None, text: Optional[str] = None) -> CheckResult:
        """Build the check result under contract C4: its risk score is the sum of its points, capped at 100
        (core_score), whoever builds it (queue row AZL-13). skipped_checks is carried over (it does not affect the
        verdict). checked: the path of a file the checks ran on, whose result reports its own thresholds
        (size.overrides, ruling A6.9). The findings are marked against the baseline in effect (_apply_baseline; tree,
        Python's, or owners, another language's: the classes of methods; text, the source as the checks read it, by
        whose digest a moved file is recognised) unless match_baseline is false (their marks are kept). A file the
        checks ran on, with its text, is first asked about by the project's second opinion (core_second_opinion)."""
        opinion = None
        if checked is not None and text is not None and self.second_opinion is not None:
            skipped_checks = [] if skipped_checks is None else skipped_checks
            opinion = self._opinion_asked(checked, text, violations, skipped_checks)
        # A finding a checker wrote under the slashed form of a name that holds a backslash (on a platform whose
        # separator is the slash) names the file as it is called (ruling RV8 of 2026-11-13)
        violations = with_finding(unloaded_for(self, file_path), violations)  # files that cannot be loaded (1.3, Q1, Q3)
        slashed = normalize_rel_path(file_path) if not _WINDOWS and "\\" in str(file_path) else None
        for v in violations:
            if not v.file or (slashed is not None and v.file == slashed != file_path):
                v.file = file_path
        skipped = self._exempt_checks_dropped(file_path, violations, skipped_checks, checked)  # W19, ruling D4
        self._record_digest(file_path, text)
        counts = self._apply_baseline(file_path, violations, skipped, tree, owners, text) if match_baseline else None
        cuts, dropped = self.gated_cuts(file_path)  # the cuts, and the notes of those the gate takes out
        # every result, one whose checks did not run too (config_not_read)
        add_not_read_notes(skipped, (note for note in self.not_read_notes if note not in dropped))
        self.name_rules(violations, file_path)  # rule_id and rule_source after the marks (answer 2)
        caps = (self.duplication_max_score, self.size_max_score)
        score, go_ahead, level = decide(violations, self.go_ahead_threshold, *caps)
        reason = None if go_ahead else block_reason(violations, self.go_ahead_threshold, *caps)
        result = CheckResult(file=file_path, violations=violations, risk_score=score, go_ahead=go_ahead,
                             summary=self._generate_summary(violations, score, go_ahead, level), risk_level=level,
                             skipped_checks=skipped, thresholds=self._thresholds_of(checked),
                             score_points=score_points(violations, *caps), block_reason=reason, skips=list(cuts))
        if counts is not None:
            result.baseline = counts  # only with a usable baseline: without one the result is as before
        return self._opinion_decided(result, opinion)  # the field second_opinion, where the rules name an opinion

    def _file_error(self, file_path: str, message: str, suggestion: str = "") -> CheckResult:
        violation = Violation(type="file", severity="error", message=message, file=file_path, suggestion=suggestion)
        result = self.make_result(file_path, [violation])
        result.summary = f"❌ {message}"
        return result
    
    def check_new_code(self, file_path: str, code: str, 
                       project_map: Dict) -> CheckResult:
        """Check new code that is about to be written to file_path. When the path is outside the project directory, points
        to a directory, or is unusable on the file system, return an error-level path violation (no go-ahead) without
        raising."""
        rel, path_error = self.normalize_path(file_path)
        if path_error is None:
            text = "" if file_path is None else str(file_path).replace("\\", "/")
            path_error = (self._directory_target(text, rel) or self._unusable_target(rel)
                          or self._refused_name(file_path, rel))  # a name the file system refuses (AZL-34)
        if path_error is not None:
            return self.make_result(path_error.file, [path_error])
        size = written_size(code, FILE_KINDS["source"].cap)
        if size is not None:  # the file check's verdict for a file of that size (the lead's ruling 4 of w74)
            return self._over_cap_result(rel, size, FILE_KINDS["source"].cap, project_map)
        return self._check_source(rel, code, project_map)
    
    def _check_source(self, rel: str, code: str, project_map: Dict, data: Optional[bytes] = None,
                      source_error: Optional[Violation] = None) -> CheckResult:
        """_checked_source with a check in hand (result_notes.check_in_hand): a note of the given content made in it
        is named in its result only"""
        with check_in_hand():
            return self._checked_source(rel, code, project_map, data, source_error)

    def _checked_source(self, rel: str, code: str, project_map: Dict, data: Optional[bytes] = None,
                        source_error: Optional[Violation] = None) -> CheckResult:
        """Check one piece of source code. data: the file's bytes, from which code has already been decoded (Python per
        PEP 263, the coding declaration not checked again; another language by source_decoding);
        source_error is the parse_error of a failed decode (code is then used only for line counts).
        New code (data None) is read the way the language would read what safe_write puts on disk (see
        decode_new_python_code; another language: a NUL left in its code cannot be decoded, source_decoding)."""
        # A file the scan listed is never under a directory the scan skips: no such test for it (ruling RV9)
        listed = rel in self._scan_listed(project_map)
        self._say_stated_of_exempt(rel, code, listed, project_map)
        left_out = self._left_out_result(rel, listed=listed)  # the order: _left_out
        if left_out is not None:
            return left_out
        self._warn_unmatched_layers(project_map)
        language = self.language_of(rel)
        if language is None:
            # Non-source files (documentation, configuration, the code of other languages): no check runs, and the
            # result says so (_unchecked_note gives the reason)
            return self._no_language_result(rel)
        
        decoded_from_file = data is not None
        # What the cycle step hands the scan: the bytes on disk, or those safe_write would write (but for a byte order
        # mark at the start of the text, dropped here and written by safe_write), taken before the text
        # is read as the interpreter will read it (a declared encoding would otherwise be applied twice)
        held = data if data is not None else strip_bom(code).encode("utf-8", errors="replace")
        # The source as the checks read it, whether it is generated, and the notes of the checks its language skips
        code, generated, skipped = self._prepared_source(rel, code, language, project_map)
        code, tree, parse_error, syntax = self._readable_source(rel, code, language, decoded_from_file, source_error)
        still_open = [] if decoded_from_file else self._still_open(rel, code, language, held)
        if parse_error is not None:
            # Parse or decode failure: an error (no go-ahead), and only the checks that need no syntax run, which is said. A
            # syntax error of a text in which a conflict of the file is still open is let go, and the record alone says it (the
            # designer's P2 of 2026-12-28): a conflict is resolved one at a time so. Not where every mark stands in a string:
            # the error is another one then
            let_go = bool(still_open and syntax and python_stops_at_a_mark(code, still_open))
            if let_go:
                self._hand_open_conflict(rel, still_open, syntax)
            else:
                skipped.append(ParseErrorNote())
            violations = [] if let_go else [parse_error]
            violations += self.file_sizes.for_path(rel)[0].check_file_lines(code, rel)
            return self._read(self.make_result(rel, violations + self.checker_of(language, "test").check(rel, code),
                                               skipped_checks=skipped, checked=rel, text=code), rel, code, language)
        
        self._say_stated(rel, tree, project_map)
        heavy = self._heavy_name(rel, code, language)  # the scan entry's verdict on the weight of the file's names
        if heavy is not None:
            return self._heavy_result(rel, code, language, heavy, generated, skipped)
        if still_open:
            self._hand_open_conflict(rel, still_open)
        measured: List = []  # the measurement of the functions, which _run_checkers makes, for the analysis mode
        violations = self._conflicts_of_a_change(rel, code, language)
        violations += self._run_checkers(rel, code, language, tree, project_map or {}, skipped, generated, measured,
                                         data=held)
        # 7. Check for a test file (steps 1 to 6 run in _run_checkers); not for a generated file
        if not generated and KIND.test_presence not in self.partly_exempt(rel):
            violations.extend(self.checker_of(language, "test").check(rel, code, project_map))
        skipped.extend(unclosed_notes(self, rel, code, language, generated, skipped, project_map))  # brackets (AZL-31)
        from .core_language_notes import not_made_notes
        skipped.extend(not_made_notes(language, self.partly_exempt(rel)))  # the checks not made for the language, last (ruling Q10 (a))
        result = self.make_result(rel, violations, skipped_checks=skipped, checked=rel, tree=tree,
                                  owners=lambda: self._source_owners(rel, code, language, violations), text=code)
        if tree is not None:  # one line for an entry that took imports of this file and of a cycle (row C07-5)
            from .checkers.stated_imports import name_each
            name_each(result, each=False)
        return self._read(result, rel, code, language, measured[0] if measured else None)

    def _conflicts_of_a_change(self, rel: str, code: str, language: str) -> List[Violation]:
        """[the finding of the whole merge conflicts in the text that the check read] of a file of a change, [] where there is
        none and for a checker whose files are not those of a change (files_of_a_change). A file with a parse_error of its own
        never comes here, so it has one parse_error and not two"""
        if not self.files_of_a_change:
            return []
        from .js_scan import extract_js_imports
        conflicts = whole_conflicts(code, language, rel, js_imports=extract_js_imports, prose=True)
        return [open_conflict_error(rel, conflicts)] if conflicts else []

    # Set by Headrace: rel -> the scan entry of the file on the disk (ProjectScanning.held_infos), None where the scan holds none;
    # not set for pre-commit's checker, which is given no code about to be written
    held_entry = None

    def _still_open(self, rel: str, code: str, language: str, data: bytes) -> List[Tuple[int, int]]:
        """The whole merge conflicts of code about to be written as rel (data: its bytes), where the file on the disk, as the last
        scan read it, holds one too; [] otherwise, and where the text is the content of that file, which is checked as the file
        is (told as ProjectScanning.map_with tells it, a byte order mark before it or not)"""
        from .js_scan import extract_js_imports
        conflicts = whole_conflicts(code, language, rel, js_imports=extract_js_imports)
        entry = self.held_entry(rel) if conflicts and self.held_entry is not None else None
        if entry is None or entry.conflict is None:
            return []
        return [] if entry.file_hash in (file_digest(data), file_digest(b"\xef\xbb\xbf" + data)) else conflicts

    @staticmethod
    def _hand_open_conflict(rel: str, conflicts: List[Tuple[int, int]], unread: str = "") -> None:
        """Hand the check in hand the record of the conflicts that a text about to be written leaves open; unread: the words of
        Python's parser, where it cannot read the text. The record has no file and no source, so that safe_write, whose lists are
        those of the written file's recheck, keeps it (enforcement._read_before_the_write)"""
        spans = ", ".join(f"{first} to {last}" for first, last in conflicts)
        judged = (f"Python cannot read it ({unread}), so its imports, and every check that needs its syntax, were not judged"
                  if unread else "it was checked as it stands, with both sides of the conflict")
        cut(Cut(cause="error", rule=OPEN_CONFLICT, files=(rel,),
                words=f"{rel} still holds a merge conflict in the text offered, lines {spans}; {judged}"))

    # Set by Headrace: (rel, bytes) -> the scan entry of rel holding the bytes (ProjectScanning.entry_with: the held
    # one when they are the content the scan read, else rel parsed as the scan parses it), or None when the scan would
    # not read rel. None: the checker makes the entry itself (_own_scan_entry)
    scan_entry = None

    def _heavy_name(self, rel: str, code: str, language: str) -> Optional[str]:
        """The words of the verdict that a name of the file rel, holding code in language, is too heavy to walk
        (budgets.NameWeight), None when it is not. The weight is decided once, where the file is read for its scan
        entry, and every check takes that verdict, whatever checks run for the file and wherever it lies: the
        designer's sentence, confirmed on 2026-12-12, "holds for every language: such a file is parse_error, code too
        complex, and does not pass" (repair line R-E, the lead's ruling H1 after the independent look). Python's
        rule is its parse's (prescreen), read in parse_python"""
        if read_by_ast(language):
            return None
        return heavy_words(self._entry_in_hand(rel, code, language).parse_error)

    def _entry_in_hand(self, rel: str, code: str, language: str):
        """The scan entry of rel holding code in language (scan_entry, else _own_scan_entry), the one a check of the
        file's content takes: its cuts (what the readers of the file's own content read less of, FileInfo.cuts) are
        handed here to the check in hand, so that the file's result names them (named_cuts; design K3, the record of a
        cut). A file of a language read by Python's own parser takes none: its check reads the content itself"""
        data = code.encode("utf-8", errors="replace")
        entry = self.scan_entry(rel, data) if (self.scan_entry is not None and rel) else None
        if entry is None:
            entry = self._own_scan_entry(rel, language, data)
        hand(entry.cut_records())
        return entry

    def _own_scan_entry(self, rel: str, language: str, data: bytes):
        """The scan entry of rel holding data, made as a scan makes it, by a scanner of the checker's own (made once):
        for a checker that no Headrace gave a scan, a name the scan would not read (check_naming of a path outside the
        project) and code checked with no path"""
        from .file_info import FileInfo
        from .scanner import ProjectScanner, parse_data
        scanner = getattr(self, "_entry_scanner", None)
        if scanner is None:
            scanner = ProjectScanner(Path(self.project_path), self.language, gitignore=self.gitignore,
                                     languages=self.languages, cpp_roots=self.cpp_roots)
            # The verdict needs the names only: no body hashes, no lengths measured by tree-sitter
            scanner.content_thresholds, scanner._use_tree_sitter = None, False
            self._entry_scanner = scanner
        return parse_data(scanner, FileInfo(path=rel or "-", language=language), data)

    def _heavy_result(self, rel: str, code: str, language: str, words: str, generated: bool,
                      skipped: List[str]) -> CheckResult:
        """The result of a file with a name too heavy to walk: an error (no go-ahead), as Python's heavy import name,
        and only the checks that need no syntax run: the file length, which a generated file does not take
        (budgets.NameWeight; repair line R-E, ruling 5); the others are said to be left out (ParseErrorNote)"""
        skipped.append(ParseErrorNote())
        violations = [heavy_name_error(rel, language, words)]
        if not generated:
            violations += self.file_sizes.for_path(rel)[0].check_file_lines(code, rel)
        return self._read(self.make_result(rel, violations, skipped_checks=skipped, checked=rel, text=code), rel, code,
                          language)

    @staticmethod
    def _readable_source(rel: str, code: str, language: str, decoded_from_file: bool = False,
                         source_error: Optional[Violation] = None) -> Tuple[str, object, Optional[Violation], str]:
        """(the source as the checks read it, its syntax tree or None, the parse error at which the checks stop or
        None, the words of Python's parser where that error is a syntax error of its own, else "") of code as rel's content:
        for a language read by Python's own parser, decoded as the interpreter reads what safe_write writes
        (decode_new_python_code) unless decoded_from_file, then parsed; any other language as
        it is, except that code not decoded from a file with a NUL left in its code cannot be decoded as its language
        reads it (source_decoding.code_problem: a parse_error, undecodable_source_error); source_error is the
        parse_error of a failed decode of a file's bytes (decoded_from_file), in any language. The one decision of
        whether the checks of the content run"""
        tree, parse_error, syntax = None, source_error, ""
        if read_by_ast(language):
            if not decoded_from_file:
                code, parse_error = decode_new_python_code(code, rel)
            code = strip_bom(code)
            if parse_error is None:
                tree, parse_error, syntax = parsed_python(code, rel)
        elif not decoded_from_file:
            problem, line = code_problem(code, language, rel)
            parse_error = undecodable_source_error(rel, language, problem, line) if problem else None
        return code, tree, parse_error, syntax

    @staticmethod
    def _read(result: CheckResult, rel: str, code: str, language: str, measured=None) -> CheckResult:
        """The result with the analysis mode of the file the checks read (core_analysis_mode)"""
        from .core_analysis_mode import analysis_mode
        result.analysis_mode = analysis_mode(rel, code, language, measured)
        return result
    
    def _prepared_source(self, rel: str, code: str, language: str,
                         project_map: Dict) -> Tuple[str, bool, List[str]]:
        """The source of a file of language as the checks read it, whether it is generated, and the notes of the
        checks its language skips with the scan results project_map (part of _check_source)"""
        if not read_by_ast(language):
            # Content passed as a string may start with a byte order mark (check_file and check_bytes decode
            # utf-8-sig): drop it, so a directive on line 1 (#pragma, #if, //go:build) is read as one. Python is
            # decoded below, BOM included, as the interpreter does
            code = strip_bom(code)
        generated = is_generated(code, language, rel)
        skipped = self._language_skips(language, rel, generated, project_map)
        return code, generated, skipped

    def _run_checkers(self, rel: str, code: str, language: str, tree, project_map: Dict,
                      skipped: Optional[List[str]] = None, generated: bool = False,
                      measured_out: Optional[List] = None, *, data: bytes) -> List[Violation]:
        """Naming, dependency, size, duplication, forbidden pattern, and (for Python) unused import checks (Python shares
        one syntax tree), each unless the file is exempt from it (partly_exempt); a check that cannot run for this
        content is added to skipped. A generated file gets no naming and no size check (_language_skips, _check_size).
        The measurement of the functions is appended to measured_out when one is given. data: the bytes that are, or
        would be, on disk, which the scan is handed for the cycle step."""
        naming, dependency, duplication = self._checkers_for(language)
        naming = self.naming_checker_at(language, rel, naming)  # an entry of overrides (answer 41)
        violations: List[Violation] = []
        exempt = self.partly_exempt(rel)
        try:
            if not generated and KIND.naming not in exempt:  # 1. Check naming conventions
                # Every family's naming check takes the scan results (an R file's S3 methods and declared packages
                # come from them)
                violations.extend(naming.check(code, rel, tree=tree, project_map=project_map))
            if KIND.dependency not in exempt:  # 2. Check dependency direction
                # with the note of a Rust glob search of this check cut at its limit (finding 14-1)
                violations.extend(dependency.check(rel, code, project_map, tree=tree, skipped=skipped))
            if KIND.dependency_cycle not in exempt:  # 2b. A cycle between files the write would newly close
                violations.extend(self._check_cycles(rel, data, language, project_map, skipped))
            measured = self._measured(rel, code, language, generated)  # also the ranges of the duplicate body check
            if measured_out is not None:
                measured_out.append(measured)  # the analysis mode reads it (core_analysis_mode)
            if KIND.size not in exempt:  # 3. Check file size
                violations.extend(self._check_size(rel, code, language, tree, skipped, generated, measured,
                                                   project_map))
            if KIND.duplication not in exempt:  # 4. Check duplicate code: names, then bodies (duplication.content)
                violations.extend(duplication.check(code, project_map, current_file=rel, tree=tree))
            if KIND.duplicate_content not in exempt:
                violations.extend(self._check_content(duplication, rel, code, language, tree, project_map, skipped,
                                                      generated, measured))
            if KIND.pattern not in exempt:  # 5. Check forbidden patterns
                violations.extend(self.checker_of(language, "pattern").check(code, language, tree=tree, file_path=rel,
                                                                             project_map=project_map))
            # 6. Check unused imports (the languages of the table's cell: Python), and the R checks of the r section
            # (R; for a generated file the entry-point rule only; make_result drops the findings of an exempted one)
            if made_for(KIND.unused_import, language) and KIND.unused_import not in exempt:
                violations.extend(self.checker_of(language, "unused").check(code, rel, tree=tree))
            elif made_for(KIND.script_structure, language):  # the r section's checks: their languages (R)
                violations.extend(self.checker_of(language, "r").check(rel, code, project_map, skipped, generated))
        except (RecursionError, MemoryError) as e:
            violations.append(too_complex_violation(rel, e))
        return violations
    
    def check_file(self, file_path: str, project_map: Dict) -> CheckResult:
        """Check an existing file. A name the file system refuses (_refused_name) is the error-level path violation
        check_new_code gives (the designer's answer Q12 of 2026-11-27), not a file finding"""
        untold = untold_within(Path(self.project_path).resolve(), file_path) if isinstance(file_path, str) else None
        if untold is not None:  # its contents cannot be told: the state's sentence, never "does not exist" (IT-2)
            shown = Path(os.path.relpath(os.path.abspath(Path(self.project_path).resolve() / file_path),
                                         Path(self.project_path).resolve())).as_posix()
            return self._file_error(shown, f"{shown} cannot be read: {untold}")
        rel, path_error = self.normalize_path(file_path, listed=True)
        if path_error is None:
            path_error = self._refused_name(file_path, rel)
        if path_error is not None:
            return self.make_result(path_error.file, [path_error])
        full_path = Path(self.project_path) / rel
        try:
            if not path_exists(full_path):
                return self._file_error(rel, f"file does not exist: {rel}", RESOLVED_AGAINST_PROJECT)
            if not path_is_file(full_path):
                return self._file_error(rel, f"not a file: {rel}", RESOLVED_AGAINST_PROJECT)
            read = read_repository_file(self.project_path, full_path, FILE_KINDS["source"])
            if read.refusal is not None and read.refusal.kind == TOO_LARGE:  # never read (the designer's answer 4)
                return self._over_cap_result(rel, read.refusal.size, read.refusal.cap, project_map)
            data = read.raise_for_refusal()
        except (OSError, ValueError) as e:
            # Use only strerror as the reason (the string form of OSError contains the absolute path)
            return self._file_error(rel, f"cannot read file: {rel} ({error_reason(e)})")
        return self.check_bytes(rel, data, project_map)
    
    def check_bytes(self, file_path: str, data: bytes, project_map: Dict) -> CheckResult:
        """Check a file by its byte content: what check_file reads and the staged content of pre-commit share this verdict, but that the
        checker of pre-commit, and that of check --base, also refuses a file whose code holds a whole merge conflict
        (files_of_a_change, _conflicts_of_a_change).

        - Python is decoded per PEP 263 (BOM and coding declaration, as the interpreter does), and content the
          interpreter cannot read gets no go-ahead, as a parse_error; another language is read by its byte-order mark
          (UTF-8, UTF-16, UTF-32), else as UTF-8, and a file with an undecodable byte or a NUL left in its code cannot
          be decoded as its language reads it: a parse_error as well (source_decoding.read_source);
        - file_path is a project-relative path used literally: only lexical normalization (backslashes, ./, repeated /),
          no symlink resolution; resolving file_path reads nothing but the .gitignore files of its ancestors that are
          real directories (is_gitignored); when it is empty, normalizes to the project root itself
          (forms such as x/..), is absolute, or lies outside the project directory, an error-level path violation is
          returned (risk score 100).
          On Windows, a path with a drive (C:/x, C:\\x, C:x) also counts as absolute: both the raw path the caller gave
          and the normalized path are examined, and a .. after the drive does not remove the drive (C:x/../y.py and
          C:/.. are rejected as well).
        - data may be repository_files.OverCap: staged content over the cap on a source file, never fetched (git gave
          its size), whose verdict is the cap's.
        """
        raw = os.fspath(file_path) if isinstance(file_path, (str, os.PathLike)) else ""
        # The path of existing content: a backslash belongs to the name only when a file of that name exists (V5, V5b)
        rel = normalize_listed_path(raw, self.project_path)
        # POSIX normalization treats "C:" as an ordinary segment that a following .. would pop;
        # ntpath.splitdrive accepts both / and \, so the raw path needs no separator conversion first
        if (not rel or rel in (".", "..") or rel.startswith("../") or posixpath.isabs(rel)
                or (_WINDOWS and (ntpath.splitdrive(raw)[0] or ntpath.splitdrive(rel)[0]))):
            shown = "" if file_path is None else str(file_path)
            violation = Violation(type="path", severity="error", file=shown, message=f"invalid path: {shown}",
                                  suggestion="only files inside the project directory are checked (project-relative paths)")
            return self.make_result(shown, [violation])
        cap = FILE_KINDS["source"].cap
        size = data.size if isinstance(data, OverCap) else len(data)
        if cap is not None and size > cap:  # staged bytes over the cap: the verdict of the file on disk
            return self._over_cap_result(rel, size, cap, project_map)
        if read_by_ast(self.language_of(rel)):
            code, decode_error = decode_python_source(bytes(data), rel)
            if decode_error is not None:
                # Decode failure: the content is used only for line counts (lenient decoding); the
                # verdict comes from parse_error
                code = bytes(data).decode("utf-8", errors="replace")
            return self._check_source(rel, code, project_map, data=bytes(data), source_error=decode_error)
        language = self.language_of(rel)
        source = read_source(data, language, rel)
        error = undecodable_source_error(rel, language, source.problem, source.line) if source.problem else None
        return self._check_source(rel, source.text, project_map, data=bytes(data), source_error=error)
    
    def check_naming(self, code: str, file_path: str = "") -> List[Violation]:
        """Check naming (the check_naming tool). With a path, a language name (Q6 ruling 2: never refused), the
        language is chosen by extension; otherwise the project language is used. No names are checked where
        naming_target gives none (naming_skips says why)"""
        rel, language, mark = self.naming_target(code, file_path)
        if mark is not None:
            # No names are checked; where naming_target decided a language (generated code), the scan entry's verdict
            # on a name too heavy to walk is taken, as check_file takes it (the lead's ruling on M2 of the look of
            # 2026-12-18, and L4 of the second look: the language as naming_target decided it; repair line R-E)
            heavy = self._heavy_name(rel, strip_bom(code), language) if language else None
            return [heavy_name_error(rel, language, heavy)] if heavy is not None else []
        code = strip_bom(code)  # As _check_source reads it: a directive on line 1 stays one
        naming = self.naming_checker_at(language, rel if file_path else None, self._checkers_for(language)[0])
        tree = None
        if read_by_ast(language):
            tree, parse_error = parse_python(code, rel)
            if parse_error is not None:
                return [parse_error]
        heavy = self._heavy_name(rel, code, language)  # the scan entry's verdict, as _check_source takes it
        if heavy is not None:
            return [heavy_name_error(rel, language, heavy)]
        found = naming.check(code, rel, tree=tree)
        self.name_rules(found, rel if file_path else None, language)  # without a path: no per-path level
        return found
    
    def _calculate_risk_score(self, violations: List[Violation]) -> int:
        return risk_score_of(violations, self.duplication_max_score, self.size_max_score)
    
    def _generate_summary(self, violations: List[Violation], risk_score: int,
                          go_ahead: Optional[bool] = None, risk_level: Optional[str] = None) -> str:
        """Summary: the level agrees with go_ahead (contract C4)"""
        if go_ahead is None:
            go_ahead = not any(v.severity == "error" and counted(v) for v in violations) \
                and risk_score < self.go_ahead_threshold
        if risk_level is None:
            risk_level = risk_level_of(go_ahead, risk_score, self.go_ahead_threshold)
        counts = severity_counts_text(violations) + known_tail(violations)
        if not go_ahead:
            reason = block_reason(violations, self.go_ahead_threshold, self.duplication_max_score, self.size_max_score)
            return f"❌ high risk ({risk_score}/100, {reason}, does not pass): {counts}"
        if risk_level == "medium":
            return f"⚠️ medium risk ({risk_score}/100): {counts}"
        return f"✅ low risk ({risk_score}/100): {counts}"
