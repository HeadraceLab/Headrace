"""
Scanning - project scanning module

Handles project scanning and caching: language detection, plus three ways of scanning: full, incremental and parallel.

All three (full, incremental and parallel) first produce per-file results (FileInfo) and then build project_map with
scanner.build_project_map, so their results agree: paths are project-relative POSIX strings, and a symbol defined under the same name in several files belongs to the file with the smallest path.
"""

import os
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import derived, parse_isolation
from .languages import EXTENSION_MAP, language_family, LANGUAGE_NAMES, normalize_languages
from .detected_languages import detect_languages
from .result_notes import check_in_hand, hand
from .scanner import (FileInfo, ProjectScanner, build_project_map, nested_copy)
from .tree_sitter_parser import tree_sitter_max_bytes
from .ts_languages import grammar_versions_token
from .utils import detect_language, write_log  # noqa: F401  (detect_language stays importable from here)
from .incremental import IncrementalScanner, RACY_WINDOW
from .parallel import CacheBatches, ParallelScanner, OptimizedCache
from .scan_cache import _ScanCache, with_language_marks
from .scan_links import unreadable_dirs_warning, walk_warnings  # noqa: F401  (moved: re-exported)


# Supported languages and file extensions
# The extension table is defined once only, in ProjectScanner.EXTENSION_MAP
SUPPORTED_LANGUAGES = {lang: sorted(exts) for lang, exts in ProjectScanner.EXTENSION_MAP.items()}

# What the key of a cached entry holds (ProjectScanning._entry_key, one key for both disk caches): the tokens of the
# program and of the interpreter that read the file (derived), and the settings it was read under: the language families,
# the parser (whether tree-sitter is used, with its size limit, HEADRACE_TREE_SITTER_MAX_KB, and its grammars' versions),
# the thresholds of the body hashes and the parse isolation level. An entry under another key is not reused. No number
# stands for the program, so a change of what an entry holds has nothing to step (the designer's answer 24 of
# 2026-12-22; the numbers stepped by hand until then, and the reason of each step, are in the history of this file)


def _content_hash_suffix(thresholds: Optional[Tuple[int, int]] = None) -> str:
    """The thresholds the bodies are hashed at, in the key of a cached entry (":ch:<min_lines>:<min_tokens>", or
    ":ch:off" when the body check is off and nothing is hashed), so entries whose content_hashes were made at other
    thresholds are parsed again"""
    if thresholds is None:
        return ":ch:off"
    return f":ch:{thresholds[0]}:{thresholds[1]}"


def _isolation_suffix() -> str:
    """Parse isolation level in the key of a cached entry: empty for off (exactly the same signature as without this option), otherwise ":iso-<level>".
    The level decides the verdict on source such as overly long import names, so after switching levels, entries left by the other level are not reused"""
    mode = parse_isolation.current_mode()
    return "" if mode == "off" else f":iso-{mode}"


# scan_warnings lives in scanner (next to build_project_map, which records its result in project_map["warnings"]) and
# stays importable from here
def named_languages(value) -> Tuple[str, ...]:
    """The languages a language argument names, primary first: None or "" names none (they are detected), a
    comma-separated string or a list is normalised (languages.normalize_languages: an unknown name, or a list element
    that holds a comma, raises ValueError), and a name outside the eleven language names that a language of the
    extension table carries (a test's stand-in language) is kept as it is"""
    if value is None or not isinstance(value, (str, list, tuple)):
        return normalize_languages(value)
    names, listed = [], not isinstance(value, str)
    for item in (value.split(",") if isinstance(value, str) else value):
        name = item.strip().lower() if isinstance(item, str) else item
        known = isinstance(name, str) and name not in LANGUAGE_NAMES and name in EXTENSION_MAP
        for found in ((name,) if known else normalize_languages([item] if listed else item)):
            if found not in names:
                names.append(found)
    return tuple(names)


def family_token(languages) -> str:
    """The language slot of the key of a cached entry: the sorted families of the project's languages joined with +
    (go+js), so that a change of the primary within the set keeps the records (design section 9, L3)"""
    return "+".join(sorted({language_family(name) or name for name in languages}))


def _log_reason(error: BaseException) -> str:
    """Failure reason for logs: for OSError only strerror (its string form includes the file's absolute path); for other exceptions only the type name"""
    if isinstance(error, OSError) and error.strerror:
        return error.strerror
    return type(error).__name__


def _detection(project_path: Path, gitignore, by_files, scope):
    """_detected with its notes: the refusals of its reads, collected while it is built and kept with it (the lead's
    ruling A of 2026-12-18: the owner of a kept thing keeps the notes of its build)"""
    import dataclasses
    from .result_notes import check_in_hand
    with check_in_hand() as collected:
        detected = _detected(project_path, gitignore, by_files, scope)
    return dataclasses.replace(detected, notes=collected.notes(), cuts=collected.cuts())


def _detected(project_path: Path, gitignore, by_files, scope):
    """detect_languages with scan.detect_by_files (the designer's answer 31): by_files adds the families found by their
    own files, whose evidence lies inside scope (the rules file's scope, read before the languages; path_in_scope)"""
    if not by_files:
        return detect_languages(project_path, gitignore=gitignore)  # the key off: the detection's call as before it
    from .checkers.path_globs import path_in_scope
    in_scope = (lambda rel: path_in_scope(scope, rel)) if scope else None
    return detect_languages(project_path, gitignore=gitignore, by_files=True, in_scope=in_scope)


def _language_marks(detected, languages: Tuple[str, ...], by_files) -> Optional[Dict[str, str]]:
    """language -> "named" or "detected" (the lead's ruling F1) with scan.detect_by_files true, None with it off: the
    detection's marks, or every language named when the project names them (F2)"""
    if not by_files:
        return None
    return dict(detected.marks) if detected is not None else {name: "named" for name in languages}


_HELD_DETECTION: ContextVar = ContextVar("headrace_held_detection", default=None)


@contextmanager
def held_detection(detected):
    """Within the block, a ProjectScanning without named languages takes detected (None: its own): an MCP session's
    retry changes the one file it tries again, not the languages detected at its start (the lead's invariant A)"""
    token = _HELD_DETECTION.set(detected)
    try:
        yield
    finally:
        _HELD_DETECTION.reset(token)


class ProjectScanning(_ScanCache):
    """Project scanner"""

    def __init__(self, project_path: str | os.PathLike, language: Optional[str] = None, *, gitignore, languages=None,
                 js_workspaces: bool = True, js_aliases: bool = True, detect_by_files=False, detection_scope=None):
        from .unsearchable import project_or_refused  # a str or any os.PathLike, kept as a Path; refused untold (IT-2)
        project_path = project_or_refused(project_path)
        self.project_path = project_path
        # The project's .gitignore index (headrace.gitignore.GitignoreIndex), or None for the hard-coded rules only;
        # detection and every walk of the scan read it
        self.gitignore = gitignore
        # The project's languages, primary first: the languages or the language given (one name or a comma-separated
        # list) are the exact set (explicit); without either they are detected (detected_languages.detect_languages),
        # and a detection that stopped early adds its sentence to the scan warnings
        named = named_languages(languages if languages else language)
        self.explicit = bool(named)
        self.detection_scope = detection_scope  # bounds scan.detect_by_files' evidence; detected: None when named
        self.detected = (_HELD_DETECTION.get() or _detection(project_path, gitignore, detect_by_files, detection_scope)) if not named else None  # a session's retry keeps its detection (held_detection)
        named = self.detected.languages if self.detected is not None else named
        self._detection_warnings: List[str] = self.detected.warnings() if self.detected is not None else []
        self.languages: Tuple[str, ...] = tuple(named)
        self.language_marks = _language_marks(self.detected, self.languages, detect_by_files)  # answer 31 (F1, F6)
        self.language = self.languages[0]
        self.reach_language = self.language  # the shared rules' reach: Headrace and rules check set it (scanning_reach)
        self._scanner = ProjectScanner(project_path, languages=self.languages, gitignore=gitignore)
        # scan.js_workspaces and scan.js_aliases: whether the scan results carry the JS/TS workspace and alias models
        self._scanner.js_workspaces, self._scanner.js_aliases = bool(js_workspaces), bool(js_aliases)
        # The C++ sub-project roots of the .h rule (ProjectScanner.cpp_roots: () unless cpp is in the set but not the
        # primary), worked out once per instance
        self.cpp_roots: Tuple[str, ...] = self._scanner.cpp_roots
        # The source files the last listing of the tree walked past because no language of the project reads them,
        # inside scope: the list of ProjectScanner.unread_files itself, which each listing refills (ruling S1)
        self.unread_files: List[str] = self._scanner.unread_files

        self._incremental = IncrementalScanner(project_path, gitignore=gitignore)  # incremental scanner
        self._parallel = ParallelScanner(project_path)  # parallel scanner
        self._cache = OptimizedCache(project_path / ".headrace" / "cache" / "files")  # optimized cache

        # Current project_map and its per-file results
        self._project_map: Optional[Dict] = None
        # the notes of the build of the kept map (_kept_map), and the records of its cuts, handed with it by project_map
        self.map_notes: Tuple[str, ...] = ()
        self.map_cuts: Tuple = ()
        self._infos: Dict[str, FileInfo] = {}
        self._last_scan_time = 0  # Time of the most recent full scan
        self._scan_cache_ttl = 300  # 5-minute cache
        self._logged_warnings: List[str] = []  # Scan warnings last written to the log (each is logged again only after it changes)
        self._lock = threading.RLock()  # The background sensing thread and tool calls may access this at the same time
        self._stats_lock = threading.Lock()
        # Called with the fresh results at the end of every full scan (_full_scan and _warm_start) to record a size
        # trend snapshot (see trend.py); Headrace sets it with the rules in effect, None records nothing
        self.trend_recorder: Optional[Callable[[Dict], None]] = None
        # (files parsed, files to parse) from the parse loops, set for a call (mcp_progress); None reports nothing
        self.progress: Optional[Callable[[int, int], None]] = None
        # The signature of the build files the current results were built over (see _manifests_changed)
        self._manifest_signature: tuple = ()

    @property
    def project_map(self) -> Dict:
        """Current project scan results, whose kept notes (the refusals of the reads that built them) are handed to the
        check in hand (result_notes.hand: using the results brings their notes; the lead's ruling A of 2026-12-18).

        The first access in a process reuses the incremental cache on disk (see _warm_start) and parses only new and modified files.
        Every later access checks for changes (walks the directories and takes file status, reading content only when the mtime is suspect); any addition, modification or deletion triggers an
        incremental refresh, so a long-running process never sees stale results; with no changes it returns directly, without parsing or writing to disk.
        An edit of a C# project file (a .csproj or Directory.Build.props the project model reads) alone rebuilds the
        results from the same entries, without parsing, and so does a change of what the walk did not enter (a
        symbolic link added or removed, a directory that became unreadable or readable: _read_manifest_signature), so
        that the warnings that name them are those of the listing of this access.
        When more than _scan_cache_ttl seconds have passed since the last full scan, a full rescan runs once, as an upper bound on revalidation.
        """
        found = self._current_map()
        hand(self.map_notes + self.map_cuts)
        return found

    def _current_map(self) -> Dict:
        """project_map without the handing of its notes"""
        with self._lock:
            if self._project_map is None:
                return self._warm_start()
            if time.time() - self._last_scan_time >= self._scan_cache_ttl:
                return self._full_scan()
            changed, deleted = self._detect_changes()
            if changed or deleted:
                return self._apply_changes(changed, deleted)
            if self._manifests_changed():
                self._project_map = self._kept_map(self._infos.values())
                self._scanner._functions = self._project_map["functions"]
                self._log_scan_warnings()
            return self._project_map

    def invalidate_cache(self):
        """Invalidate the cache: on the next access every file is parsed again (entries in the incremental cache are not reused)"""
        with self._lock:
            self._project_map = None
            self._infos = {}
            self._last_scan_time = 0
            self._incremental.invalidate(save=False)

    @property
    def scope(self) -> Optional[List[str]]:
        """The scope of the rules file: only matching files are scanned (None: every file)"""
        return self._scanner.scope

    @scope.setter
    def scope(self, scope: Optional[List[str]]) -> None:
        with self._lock:
            self._scanner.scope = list(scope) if scope else None

    @property
    def python_start(self) -> Optional[Dict]:
        """What the rules file states of the start of Python imports (config_python_start.stated_start), carried by the scan
        results; None for nothing"""
        return self._scanner.python_start

    @python_start.setter
    def python_start(self, stated: Optional[Dict]) -> None:
        with self._lock:
            self._scanner.python_start = stated

    @property
    def content_thresholds(self) -> Optional[Tuple[int, int]]:
        """The (min_lines, min_tokens) the scan hashes function bodies at, None when the body check is off
        (ProjectScanner.content_thresholds); a change makes the next read start over, under the new key"""
        return self._scanner.content_thresholds

    @content_thresholds.setter
    def content_thresholds(self, thresholds: Optional[Tuple[int, int]]) -> None:
        value = None if thresholds is None else (int(thresholds[0]), int(thresholds[1]))
        with self._lock:
            if value != self._scanner.content_thresholds:
                self._scanner.content_thresholds = value
                self._project_map = None

    def get_supported_extensions(self) -> List[str]:
        """The extensions the scan collects (sorted): Python and JS/TS, plus the project language's own extensions"""
        return sorted(self._scanner.supported_extensions)

    def scan(self, incremental: bool = False) -> Dict:
        """Scan the project

        Args:
            incremental: Whether to scan incrementally
        """
        if incremental:
            return self._scan_incremental()
        return self.project_map

    def held_map_notes(self) -> Tuple[str, ...]:
        """The notes kept with the map this scanner holds now; none while it holds none (nothing is scanned here)"""
        return self.map_notes if self._project_map is not None else ()

    def held_map_cuts(self) -> Tuple:
        """The records of the cuts kept with the map this scanner holds now, as held_map_notes gives their notes"""
        return self.map_cuts if self._project_map is not None else ()

    def _kept_map(self, infos) -> Dict:
        """_build_map of the results this scanner keeps (self._project_map), with the notes of its build kept beside
        them in map_notes, and the records of its cuts in map_cuts (never as a key of the map, which is exported): the
        one place a kept map is built"""
        with check_in_hand() as collected:
            built = self._build_map(infos)
        self.map_notes, self.map_cuts = collected.notes(), collected.cuts()
        return built

    def _build_map(self, infos) -> Dict:
        """project_map from per-file results, with the warnings for the project language in its "warnings"; the
        signature of the build files their project models were built over is kept (see _manifests_changed)"""
        infos = list(infos)
        self._manifest_signature = self._read_manifest_signature(info.path for info in infos)
        return with_language_marks(self.language_marks, build_project_map(
            infos, self.language, self._scanner.project_path, gitignore=self._scanner.gitignore,
            languages=self.languages, explicit=self.explicit,
            detection_warnings=self._detection_warnings + walk_warnings(self._scanner),
            unchecked_headers=self._scanner.unchecked_headers, js_workspaces=self._scanner.js_workspaces,
            js_aliases=self._scanner.js_aliases, outside_scope=self._scanner.outside_by_family,
            python_start=self._scanner.python_start))

    def _log_scan_warnings(self) -> None:
        """Log the warnings of freshly built scan results; the same warnings are not logged again on later rebuilds,
        and the unreadable directories, which the walk reports itself, are not logged here"""
        warnings = list(self._project_map.get("warnings", []))
        if warnings != self._logged_warnings:
            reported = unreadable_dirs_warning(self._scanner.unreadable_dirs)
            for message in warnings:
                if message not in reported:
                    write_log(message, "warning")
            self._logged_warnings = warnings

    def _full_scan(self) -> Dict:
        """Full scan, rebuilding the incremental cache from the file fingerprints taken at read time"""
        infos = self._scanner.scan_files(progress=self.progress)
        self._infos = {info.path: info for info in infos}
        self._project_map = self._kept_map(infos)
        self._scanner._functions = self._project_map["functions"]
        self._last_scan_time = time.time()
        self._incremental.invalidate(save=False)
        for info in infos:
            self._record(info)
        self._save_incremental()
        self._log_scan_warnings()
        self._record_trend()
        return self._project_map

    def _record_trend(self) -> None:
        """Hand the results of a full scan to trend_recorder; a failure is only logged and leaves the scan as it is"""
        recorder = self.trend_recorder
        if recorder is None:
            return
        try:
            recorder(self._project_map)
        except Exception as e:
            write_log(f"failed to record the size trend snapshot: {_log_reason(e)}", "warning")

    def _parser_name(self) -> str:
        """The parsing method in the key of a cached entry: "regex", or "tree-sitter-<limit in bytes>-<versions token>", since
        the tree-sitter size limit (HEADRACE_TREE_SITTER_MAX_KB) decides which files get function lengths and the
        installed versions of tree-sitter and its grammars decide what they read"""
        if not self._scanner._use_tree_sitter:
            return "regex"
        return f"tree-sitter-{tree_sitter_max_bytes()}-{grammar_versions_token()}"

    def _entry_key(self) -> str:
        """The key of a cached entry, kept in it as format (the parallel cache) and _format (the incremental cache):
        after a change of Headrace's own code, of the interpreter, the language families, tree-sitter use, its size
        limit, the installed grammar versions, the thresholds of the body hashes or the parse isolation level, old
        entries are not reused. Without a token of the program no disk cache is used, and the key serves this
        process's own entries alone"""
        return (f"{derived.program_token()}:{derived.interpreter_token()}:{family_token(self.languages)}:"
                f"{self._parser_name()}{_content_hash_suffix(self._scanner.content_thresholds)}{_isolation_suffix()}")

    def _record(self, info: FileInfo) -> None:
        """Record the fingerprint taken when the file was read, together with the complete scan entry, in the incremental cache (so a new process can reuse it without parsing again)"""
        entry = info.to_entry()
        del entry["path"]
        entry["imports"] = list(info.imports)
        if info.from_imports:
            entry["from_imports"] = nested_copy(info.from_imports)
        if info.import_lines is not None:
            entry["import_lines"] = list(info.import_lines)
        if info.unread_names is not None:
            entry["unread_names"] = list(info.unread_names)
        if info.conflict is not None:
            entry["conflict"] = list(info.conflict)
        entry["_format"] = self._entry_key()
        # Inconclusive parse failures (trial parse timeout, memory limit exceeded, etc.) are used only for change detection within this process and not written to disk: the next process parses again
        self._incremental.update_cache(info.path, entry, save=False,
                                       fingerprint=(info.mtime, info.size, info.inode, info.ctime),
                                       file_hash=info.file_hash, durable=not info.transient)

    def _info_from_record(self, path: str, record: Dict) -> FileInfo:
        info = self._info_from_cache(path, record)
        cached = self._incremental._cache[path]
        info.mtime, info.file_hash = cached.mtime, cached.file_hash
        info.size, info.inode, info.ctime = record["_fp_size"], record["_fp_inode"], record["_fp_ctime"]
        return info

    def _save_incremental(self) -> None:
        try:
            self._incremental._save_cache()
        except Exception as e:
            # The log carries only the project-relative path and the reason (the string form of OSError includes absolute paths; other exceptions log only the type name)
            write_log(f"failed to write the incremental cache ({self._incremental_cache_shown()}): {_log_reason(e)}", "warning")

    def _scan_single_file(self, file_path: str, fresh: List[FileInfo], made: CacheBatches) -> Optional[Dict]:
        """Scan a single file: the cache is reused only when the file fingerprint (mtime in nanoseconds, size, inode, status change time) matches it;
        a file parsed here is added to fresh, and its entry, when it may be kept, to made, which writes the cache"""
        full_path = self.project_path / file_path
        try:
            st = full_path.stat()
        except OSError:
            return None
        # The status change time counts too: when a file is rewritten in place and its mtime is then restored (cp -p, touch -r), it is the only thing that changes
        # ... and where the project holds the file (IncrementalScanner.place_of): an entry made while a link led inside
        # (or outside) is not used once it leads elsewhere (the second look's k2scanb-1, k2scanb-x1)
        fingerprint = [st.st_mtime_ns, st.st_size, st.st_ino, st.st_ctime_ns, self._incremental.place_of(file_path)]

        try:
            cached = self._cache.get(file_path, fingerprint)
        except Exception as e:  # A corrupt cache does not affect the scan
            write_log(f"failed to read the parallel scan cache ({file_path}): {_log_reason(e)}", "debug")
            cached = None
        if isinstance(cached, dict) and cached.get("format") == self._entry_key():
            with self._stats_lock:
                self._parallel._stats.cache_hits += 1
            return cached
        with self._stats_lock:
            self._parallel._stats.cache_misses += 1

        info = self._scanner.parse_path(file_path)
        if info is None:
            return None
        fresh.append(info)
        result = info.to_entry()
        del result["path"]
        result["imports"] = list(info.imports)
        if info.from_imports:
            result["from_imports"] = nested_copy(info.from_imports)
        if info.import_lines is not None:
            result["import_lines"] = list(info.import_lines)
        if info.unread_names is not None:
            result["unread_names"] = list(info.unread_names)
        if info.conflict is not None:
            result["conflict"] = list(info.conflict)
        result["format"] = self._entry_key()
        # Files whose mtime was too close to now when read (there may be more changes with the same timestamp within the timestamp granularity) are not cached;
        # nor are unreadable files (changing only the permissions leaves the mtime unchanged), nor inconclusive parse failures that depend on load or limits
        if info.file_hash and not info.transient and time.time() - st.st_mtime > RACY_WINDOW:
            made.add(file_path, result, fingerprint)
        return result
