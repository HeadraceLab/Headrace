"""
Headrace - a lightweight code architecture checker: main module

The Headrace main class: combines configuration, scanning, checking, sync, and benchmarking behind a single entry point.
"""

import os  # noqa: F401  (still offered by guard)
from contextlib import contextmanager
from typing import Dict, Optional, Callable
from typing import List, Tuple, Union  # noqa: F401  (still offered by guard)

from .result_notes import hand
from .config import ConfigManager
from .gitignore import GitignoreIndex
from .languages import LanguageValueError, normalize_languages, ONE_LANGUAGE, unknown_language, wrong_value
from .layer_graph_infer import DEFAULT_LAYERS_FROM  # noqa: F401  (still offered by guard)
from .config_reach import scanning_reach
from .unsearchable import project_or_refused
from .config_scope import scanning_options
from .scanning import ProjectScanning, named_languages
from .core import CoreChecker, Violation, CheckResult
from .core_second_opinion import consented
from .core_rules_file import unloaded_into
from .config_lint import unknown_key_notes
from .checkers.base import normalize_rel_path
from .checkers.duplication import DuplicationChecker
from .checkers.package_names import check_operation, current_operation
from .project_roots import BY_API
from .benchmark import BenchmarkSuite, benchmark_guard  # noqa: F401  (still offered by guard)
from .sync import SyncManager
from . import trend
from .guard_checks import _HeadraceChecks
from .guard_analysis import _HeadraceAnalysis
from .guard_sync import _HeadraceSync

__all__ = ["Headrace", "Violation", "CheckResult"]


class Headrace(_HeadraceChecks, _HeadraceAnalysis, _HeadraceSync):
    """A lightweight code architecture checker"""

    # What an object starts with before its first use of them (set per object from then on): no sync manager and no
    # automatic sync (guard_sync), no callback for a violation (guard_checks)
    _sync_manager: Optional[SyncManager] = None
    _auto_sync_enabled = False
    # What the walk the scan snapshot was taken by did not enter (source_links.WalkedLinks; None outside the block)
    _snapshot_walk = None
    _on_violation_callback: Optional[Callable] = None

    def __init__(self, project_path: str, config_path: Optional[str] = None, language: Optional[str] = None,
                 gitignore: Optional[bool] = None, baseline: bool = True, tracked_paths: bool = False,
                 external_commands: Union[str, bool] = False, root_taken_from: str = BY_API):
        """gitignore: whether the paths the repository's .gitignore files ignore are left out of the scan, the
        detection and the checks; None takes scan.gitignore of the rules file (true by default), True or False
        overrides it. language: one language name or a comma-separated list (or a list), primary first, the exact set
        of the project's languages; without it the rules file's language key (ConfigManager.get_languages), and
        without that the languages are detected (detected_languages.detect_languages). The set is fixed per instance:
        languages holds it, language its primary, cpp_roots the C++ roots of the .h rule. baseline: False reads no
        baseline, so every finding counts (headrace check --no-baseline). tracked_paths (the pre-commit check): True applies
        the R artifact rule to ignored paths, as Git does to its index, and makes no dependency_cycle finding (core_cycles),
        and a file whose code holds a whole merge conflict has a parse_error (core.CoreChecker._conflicts_of_a_change;
        check --base asks that too, without tracked_paths).
        external_commands: the identity of the command the rules name as second_opinion, "sha256:<hex>" as headrace
        rules check prints it, is the host's consent to run that program (consented); True names no command and
        enables nothing.
        root_taken_from: what chose project_path as the project root (project_roots: BY_API, the path the caller gives,
        by default; a road that chose it otherwise says so), so that every result names the root where it lies below a
        rules file this guard does not read (the designer's letter 10 (a); _root_cuts)"""
        self.project_path = project_or_refused(project_path)  # one whose contents cannot be told: refused (IT-2)
        # The scan section is read before the language is known, since it decides which files detection sees
        self._config_manager = manager = ConfigManager(self.project_path, config_path)
        scan = manager.get_scan_config()
        switch = scan["gitignore"] if gitignore is None else bool(gitignore)
        self._gitignore = GitignoreIndex(self.project_path) if switch else None  # one index for every walk
        named = named_languages(language) or self._config_manager.get_languages()
        self._scanner = scanner = ProjectScanning(self.project_path, languages=named or None, gitignore=self._gitignore,
                                                  **scanning_options(manager))  # with scan.detect_by_files (answer 31)
        self.language, self.languages, self.cpp_roots = scanner.language, scanner.languages, scanner.cpp_roots
        self.reach_language = scanner.reach_language = scanning_reach(scanner)  # the shared rules' reach (answer 7)
        manager.language, manager.languages, manager.reach_language = self.language, self.languages, self.reach_language
        self._config_manager.gitignore = self._gitignore
        config = self._config_manager.config
        self._scanner.scope = self._config_manager.get_scope()
        from .config_python_start import stated_start
        self._scanner.python_start = stated_start(config)  # which file a Python import loads
        # The body check's thresholds (None: off): the scan hashes only the functions that meet them
        self._scanner.content_thresholds = DuplicationChecker.scan_thresholds(config.get("duplication"))
        self._checker = CoreChecker(self.project_path, self.language, config,
                                    go_ahead_threshold=self._config_manager.get_go_ahead_threshold(),
                                    ignore_patterns=self._config_manager.get_ignore_patterns(),
                                    warn_unmatched_layers=self._config_manager.layers_from_file,
                                    rules_source=self._config_manager.rules_source, gitignore=self._gitignore,
                                    languages=self.languages, cpp_roots=self.cpp_roots,
                                    reach_language=self.reach_language,
                                    config_manager=manager)  # the rules as written and their notes not read
        self._checker.default_layers = not self._config_manager.layers_from_file
        # the notes kept with the guard's detection, which every result of the guard uses (result_notes; the lead's ruling
        # A of 2026-12-18); the scan's map hands its own notes when a check uses it (ProjectScanning.project_map)
        self._checker.kept_notes = lambda: scanner.detected.notes if scanner.detected is not None else ()
        self._checker.held_notes = scanner.held_map_notes  # the scan's kept map's, while one is held (ruling 4 of w73)
        # and the records of the cuts among them (design K3, the record of a cut), from the same owners
        self._checker.kept_cuts = lambda: scanner.detected.cuts if scanner.detected is not None else ()
        self._checker.held_cuts = scanner.held_map_cuts
        # and the record of the root below a rules file not used, asked once in each call, never kept (_root_cuts)
        self.root_taken_from, self._config_path, self._root_held = root_taken_from, config_path, None
        self._checker.root_cuts = self._root_cuts
        unknown_key_notes(manager)  # an unknown key of the rules is a note too, once per load (config_lint)
        from .config_not_read import loader_warning
        from .config_family import soft_unused_notes  # a shared soft threshold some family's files do not read
        from .config_infer_families import walked_family_languages
        if manager.loaded_from is not None:
            soft_unused_notes(manager, lambda message: loader_warning(manager, manager.loaded_from, message),
                              lambda: walked_family_languages(self))  # for the families whose files are read
        unloaded_into(self._checker, manager, self.project_path, self.languages)  # cannot be loaded (1.3, Q1, Q3)
        self._checker.baseline_enabled, self._checker.tracked_paths = bool(baseline), bool(tracked_paths)
        self._checker.files_of_a_change = bool(tracked_paths)  # what pre-commit checks is the change of a commit
        consented(self._checker, external_commands)
        # The after scan of the dependency_cycle step (core_cycles); none for Git's index (tracked_paths, pre-commit)
        self._checker.scan_with = None if tracked_paths else self._scanner.map_with
        self._checker.held_infos = self._scanner.held_infos  # the imports of the files that a change leaves alone (row C07-5)
        # The entry of the file on the disk, of which a text about to be written is asked whether it leaves a conflict open
        self._checker.held_entry = None if tracked_paths else lambda rel: self._scanner.held_infos().get(rel)
        # The scan entry of a file, whose verdict on the weight of its names every check takes (core._heavy_name)
        self._checker.scan_entry = self._scanner.entry_with
        # The layer dependency checker of a file's own language (CoreChecker.checker_for), for the tools that judge
        # one file's imports
        self.checker_for = self._checker.checker_for
        # The scan results held by scan_snapshot (None: every read of project_map looks for changes)
        self._snapshot: Optional[Dict] = None
        # Each full scan appends a size trend snapshot to .headrace/cache/history.jsonl unless it equals the last one
        # (see headrace.trend)
        self._scanner.trend_recorder = self._record_trend
    
    def _root_cuts(self) -> tuple:
        """The record of this guard's root where it lies below a directory whose rules file this guard does not read
        (project_roots.root_below_rules, told root_taken_from and asked with the rules file the guard reads,
        config_files.shared_file_path of its config_path): decided once in each call (the check operation in progress,
        as package_names reads the index once in it) and again outside one, so that it never outlives its cause"""
        operation = current_operation()
        held = self._root_held
        if held is None or operation is None or held[0] is not operation or held[1] != self.root_taken_from:
            from pathlib import Path
            from .config_files import shared_file_path
            from .project_roots import root_below_rules
            record = root_below_rules(Path(str(self.project_path)), taken_from=self.root_taken_from,
                                      rules_in_use=lambda root: shared_file_path(self._config_path, str(root)))
            held = self._root_held = (operation, self.root_taken_from, () if record is None else (record,))
        return held[2]

    @property
    def config(self) -> Dict:
        return self._config_manager.config
    
    @property
    def project_map(self) -> Dict:
        if self._snapshot is not None:
            # the held scan results bring their notes and cuts, as the scanner's accessor does
            hand(self._scanner.map_notes + self._scanner.map_cuts)
            return self._snapshot
        return self._scanner.project_map

    @contextmanager
    def scan_snapshot(self):
        """Within the block, project_map is the scan results of its first line: the project tree is walked once to
        look for changes, not once per read, so checking N files costs one walk instead of N (for commands that
        check many files at one moment, such as the directory mode of check; a long-running process outside the
        block still sees every change)"""
        if self._snapshot is not None:
            yield self._snapshot
            return
        # The Java and Kotlin files on disk that a scoped project resolves imports against are read once as well
        # (from the scan that takes the snapshot on), and the snapshot is one check operation: the files read for a
        # Python package's names are checked for change once in it (package_names.check_operation)
        self._checker.hold_disk_signature(True)
        try:
            with check_operation():
                self._snapshot = self._scanner.project_map
                self._snapshot_walk = self._scanner._scanner.walked_links
                yield self._snapshot
        finally:
            self._snapshot = self._snapshot_walk = None
            self._checker.hold_disk_signature(False)
    
    @contextmanager
    def operation(self):
        """One check operation for the calls inside the block (with guard.operation(): ...): the files read for a
        Python package's names are checked for change once in it, and a module's resolution and a path's layer are
        worked out once (package_names.check_operation); a nested block joins the outer one. A file changed inside
        the block is seen when the block ends"""
        with check_operation():
            yield
    
    @property
    def go_ahead_threshold(self) -> float:
        """Go-ahead threshold (contract C4: the go-ahead is given only when the risk score is below it and there is no
        error-level violation)"""
        return self._checker.go_ahead_threshold
    
    @property
    def thresholds(self) -> Dict:
        """The size thresholds in effect and where the rules come from, as every check result reports them (see
        CheckResult.thresholds)"""
        return self._checker._thresholds_of(None)
    
    @property
    def gitignore_index(self):
        """The project's .gitignore index (headrace.gitignore.GitignoreIndex) every walk reads, or None when the
        .gitignore switch is off"""
        return self._gitignore
    
    def left_out_of_checks(self, path: str = ".") -> Dict:
        """{"total": n, "by_kind": {kind: count}} of the scanned files the checks leave out, by the kind
        CoreChecker.exempt_kind names ("exempt", "ignore_patterns"; largest first, ties by kind): the files
        suggest_refactoring, the suggestions of analyze_architecture and the size trend's over-limit counts leave out;
        with path (project-relative), those that are path or lie under it only"""
        from .checkers.path_globs import normalize_rel_path
        path = normalize_rel_path(path) or "."  # ./src, src/ and src//x name src and src/x (12-16)

        def kind(rel: str):
            inside = path == "." or rel == path or rel.startswith(path.rstrip("/") + "/")
            return self._checker.exempt_kind(rel) if inside else None
        return trend.exempt_counts(self.project_map, kind)

    def _record_trend(self, project_map: Dict, merge_same_minute: bool = False) -> bool:
        """Append the size trend snapshot of project_map, with the size limits in effect and the file-level and
        layer-level cycles counted as dependency_report counts them, and, when the edges they are found on are cut, the
        one note of the cuts (not_checked) and the whole of them (edges_cut). A scan the
        trend did not record for the bound of its history is said in the warnings of project_map, the answer of the
        scan, before the others, so that the 20 warnings an MCP answer lists hold it"""
        limits = self._checker.thresholds
        cycles = (len(self._checker.detect_file_cycles(project_map))
                  + len(self._checker.dep_checker.detect_cycles(project_map)))
        sizes = self._checker.file_sizes  # each file's limits: its family's, under its size.overrides entry
        from .config_family import families_limits, scanned_families
        from .resolution import edge_cut_value
        # the families of the scan being recorded (project_families would read project_map, which is being made)
        read = scanned_families([entry.get("path") for entry in project_map.get("files") or []
                                 if isinstance(entry, dict)], self)
        snapshot = trend.build_snapshot(project_map, limits["max_file_lines"], limits["max_function_lines"], cycles,
                                        limits_of=lambda path: _file_limits(sizes, path),
                                        size_overrides=len(sizes.override_patterns),
                                        exempt_kind=self._checker.exempt_kind,  # by_family as the baseline (R3-04)
                                        by_family=families_limits(self.config, read, self.reach_language,
                                                                  self._config_manager, every_off=False),
                                        not_checked=self._checker.edge_notes(project_map),
                                        edges_cut=edge_cut_value(project_map, self._checker.project_path))
        recorded = trend.record_snapshot(self.project_path, snapshot, merge_same_minute=merge_same_minute)
        if recorded.not_recorded is not None and recorded.not_recorded not in project_map.setdefault("warnings", []):
            project_map["warnings"].insert(0, recorded.not_recorded)
        return recorded.kept

    def invalidate_cache(self):
        self._scanner.invalidate_cache()
        self._checker.refresh_test_checkers()
    
    def rules_for_language(self, language: str) -> Dict:
        """The effective rules of a file of language: the rules file's shared rules as far as they reach the
        language's family, with the family's rules (languages) laid over them (CONFIG.md, "Rules per language").
        language is one name of languages.LANGUAGE_NAMES (any case); any other value raises ValueError, as a language
        argument does; for a value that is not a string, languages.LanguageValueError, which says it as it was given
        ("a number", "a list")"""
        if not isinstance(language, str):
            raise wrong_value(language, ONE_LANGUAGE)
        try:
            names = normalize_languages(language)
        except LanguageValueError as e:  # the one sentence of every entry point, with what this argument takes (LW-2)
            raise LanguageValueError(e.given, ONE_LANGUAGE) from None
        if len(names) != 1:
            raise unknown_language(language, ONE_LANGUAGE)
        return self._checker.rules_for_language(names[0])

    def rules_for(self, path: str):
        """The effective rules of the file at path (project-relative) and the source of every value: rules (the
        effective rules, as rules_for_language gives them, with the matching entry of size.overrides laid over size)
        and sources (for each value rules gives of a per-language key, section.key, the name of its source: the shared file,
        "<shared file>: languages.<family>", "size.overrides '<pattern>'" or "built-in defaults"); CONFIG.md, section 1,
        "Rules per language"
        """
        return self._checker.rules_for(normalize_rel_path(str(path)))

    def directory_thresholds(self) -> Dict:
        """The thresholds of a result for more than one file: the shared values with the project's source, and under
        by_family, for each family the project reads (config_family.project_families) whose rules set a limit, its
        limits with an effect for it and the source of each (CONFIG.md, section 1, "Rules per language")"""
        from .config_family import project_families
        return self._checker.directory_thresholds(project_families(self))

    @property
    def file_sizes(self):
        """The size settings of each file: file_sizes.for_path(path) gives the size checker of the file's language
        family with its size.overrides entry laid over it, and that entry's pattern (None when none matches)"""
        return self._checker.file_sizes

    # Backward-compatible aliases
    @property
    def naming_checker(self):
        return self._checker.naming_checker
    
    @property
    def dep_checker(self):
        return self._checker.dep_checker
    
    @property
    def dup_checker(self):
        return self._checker.dup_checker
    
    @property
    def size_checker(self):
        return self._checker.size_checker
    
    @property
    def test_checker(self):
        return self._checker.test_checker


def _file_limits(size_checker, path: str):
    """The (max_file_lines, max_function_lines) of the file at path: its own under size.overrides"""
    sized = size_checker.for_path(path)[0]
    return sized.max_file_lines, sized.max_function_lines
