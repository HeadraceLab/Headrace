"""The cache side of scan scheduling (a mixin of ProjectScanning): the warm start from the incremental cache, change
detection and incremental scans, the parallel scan and its per-file cache, the statistics, and the scan results as
they would be with one file's content replaced (the dependency_cycle step of the checks, core_cycles)."""
import copy
import posixpath
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .parallel import CacheBatches
from .scan_links import walk_warnings
from .file_info import InConflict, UnreadOld, clear_symbols
from .languages import SWIFT_MANIFEST, family_suffixes, is_minified_js, is_swift_manifest
from .language_table import language_family_row
from .scanner import (FileInfo, R_FIELDS, RUST_NAME_FIELDS, build_project_map, file_digest, nested_copy, parse_data,
                      parse_each, report_parse_errors, split_unchecked_headers, walk_source_files)


# The fields of a file's scan entry that measure the file and take no part in its edges (lines, function lengths and
# body hashes), and those a build sets from the file's place (crate and module)
_MEASURES = ("lines", "function_lines", "nested_functions", "own_function_lines", "function_definition_lines",
             "function_definition_starts", "content_hashes", "content_hashes_truncated", "test_code", "crate", "module",
             "import_lines")


def _graph_record(info: FileInfo) -> Dict:
    """What a file's scan results give the file edges: its entry without its measures, its imports as recorded"""
    entry = {key: value for key, value in info.to_entry().items() if key not in _MEASURES}
    return dict(entry, imports=list(info.imports), from_imports=info.from_imports)


def _cached_family_fields(data: Dict) -> Dict:
    """The FileInfo fields of a cached entry that the families record, from package to vendored (part of
    _ScanCache._info_from_cache)"""
    return dict(
        package=data.get("package"),
        top_level_properties=(None if data.get("top_level_properties") is None
                              else list(data["top_level_properties"])),
        top_level_types=(None if data.get("top_level_types") is None
                         else [list(item) if isinstance(item, list) else item for item in data["top_level_types"]]),
        exported_types=(None if data.get("exported_types") is None
                        else [list(item) if isinstance(item, list) else item for item in data["exported_types"]]),
        exported_functions=(None if data.get("exported_functions") is None
                            else [list(item) for item in data["exported_functions"]]),
        file_facade=data.get("file_facade"),
        generated=data.get("generated"),
        referenced_names=(None if data.get("referenced_names") is None else list(data["referenced_names"])),
        qualified_references=(None if data.get("qualified_references") is None
                              else [list(item) for item in data["qualified_references"]]),
        member_calls=None if data.get("member_calls") is None else list(data["member_calls"]),
        function_calls=None if data.get("function_calls") is None else list(data["function_calls"]),
        implicit_members=(None if data.get("implicit_members") is None else list(data["implicit_members"])),
        declared_members=(None if data.get("declared_members") is None
                          else [list(item) for item in data["declared_members"]]),
        gated_types=None if data.get("gated_types") is None else nested_copy(data["gated_types"]),
        module=data.get("module"),
        crate=data.get("crate"),
        constants=None if data.get("constants") is None else list(data["constants"]),
        modules=None if data.get("modules") is None else [list(item) for item in data["modules"]],
        has_tests=data.get("has_tests"),
        gated_modules=None if data.get("gated_modules") is None else [list(item) for item in data["gated_modules"]],
        use_aliases=None if data.get("use_aliases") is None else [list(item) for item in data["use_aliases"]],
        import_scopes=None if data.get("import_scopes") is None else [list(item) for item in data["import_scopes"]],
        macros=None if data.get("macros") is None else [list(item) for item in data["macros"]],
        item_macros=data.get("item_macros"),
        namespace=data.get("namespace"),
        enum_members=None if data.get("enum_members") is None else nested_copy(data["enum_members"]),
        include_kinds=None if data.get("include_kinds") is None else nested_copy(data["include_kinds"]),
        gated_functions=None if data.get("gated_functions") is None else nested_copy(data["gated_functions"]),
        is_header=data.get("is_header"),
        part_of=data.get("part_of"),
        test_macros=data.get("test_macros"),
        vendored=data.get("vendored"),
    )


def unread_old(infos: Dict[str, FileInfo]) -> Dict[str, UnreadOld]:
    """The files among these per-file results that the scan cannot read (a parse_error), by path: what the cycle step asks of
    the old side of a comparison (core_cycles.OldSide). The scan results hold neither the names nor the mark of a limit"""
    return {rel: UnreadOld(info.parse_error, bool(info.transient),
                           None if info.unread_names is None else frozenset(info.unread_names))
            for rel, info in infos.items() if info.parse_error is not None}


# Why a file in conflict counts as one that the scan cannot read on the old side (old_side_infos)
CONFLICT_REASON = "a merge conflict stands in it, lines {first} to {last}"


def old_side_infos(infos: Dict[str, FileInfo]) -> Dict[str, FileInfo]:
    """These per-file results as the old side of a comparison, before a write or at a commit, holds them for a cycle through a
    file in conflict: a text that holds a whole conflict cannot tell what the file held before (the designer's letter of
    2026-12-28, section 3; ledger row N-459), so such a file (FileInfo.conflict) is one that the scan cannot read, a copy with no
    symbols, whose parse_error is CONFLICT_REASON. That holds for the families of the column conflict_is_unread; in the five
    others, which wait for row N-476, such a file counts as the scan reads it. A file with a parse_error of its own is left as it
    is, also where it holds a conflict: it is unread already, and its reason is that of its parser. Every other file is the same
    object; where no file is in conflict, the mapping itself comes back"""
    found = {}
    for rel, info in infos.items():
        if info.conflict is not None and info.parse_error is None and getattr(
                language_family_row(info.language), "conflict_is_unread", False):
            first, last = info.conflict
            found[rel] = copy.copy(info)
            clear_symbols(found[rel])
            found[rel].parse_error, found[rel].transient = CONFLICT_REASON.format(first=first, last=last), False
    return {**infos, **found} if found else infos


def infos_at(scanner, reuse: Dict[str, FileInfo]) -> Dict[str, FileInfo]:
    """The per-file results of the files a scanner of another root (_ScanCache.scanner_at) lists under its root: each
    from reuse where it holds the path, else parsed from the file there"""
    infos: Dict[str, FileInfo] = {}
    for rel in scanner.list_files():
        info = reuse.get(rel) or scanner.parse_path(rel)
        if info is not None:
            infos[rel] = info
    return infos



def with_language_marks(marks: Optional[Dict[str, str]], result: Dict) -> Dict:
    """The scan results with language_marks right after project_languages (scan.detect_by_files true, the lead's ruling
    F6); the results unchanged with the key off (marks None)"""
    if marks is None:
        return result
    ordered = {}
    for key, value in result.items():
        ordered[key] = value
        if key == "project_languages":
            ordered["language_marks"] = dict(marks)
    return ordered

class _ScanCache:
    """The cache methods of ProjectScanning: warm start, changes, incremental and parallel scans, statistics"""

    def _read_manifest_signature(self, paths) -> tuple:
        """(path, size, mtime_ns) of the build files the project models of these files read, family by family
        (sync.FamilyIndex.signature, asked for each family of sync.RESOLUTION_INDEXES whose source suffixes the paths
        carry: the .csproj and Directory.Build.props files of the C# files, csharp_projects.csharp_manifest_signature;
        the go.mod and go.work files on the ancestor chain of the Go files, sync.GO_INDEX);
        empty when no family has such a hook or no path is of such a family. Then (path, size, digest) of every
        .gitignore the last listing read (ProjectScanner.gitignore_files, taken without walking again), so that an
        edit of a .gitignore alone rebuilds the results, and the scan's warnings of what that listing did not enter
        (scan_links.walk_warnings: unreadable directories, counted links), so that a link added or removed or a
        directory that became unreadable or readable rebuilds them (H1 of the links-named review: no tool of a session
        names them from an older listing than another). With scan.js_aliases off the JS/TS part opens no alias
        source (js_workspaces.js_manifest_signature)"""
        from .sync import RESOLUTION_INDEXES
        paths = list(paths)
        signature: tuple = ()
        for family, index in RESOLUTION_INDEXES.items():
            own = [path for path in paths if path.endswith(tuple(family_suffixes(family)))]
            off = {"aliases": False} if family == "js" and not self._scanner.js_aliases else {}
            if own:
                signature += tuple(index.signature(self._scanner.project_path, own, **off))
        return signature + tuple(self._scanner.gitignore_files) + tuple(walk_warnings(self._scanner))

    def _manifests_changed(self) -> bool:
        """Whether a build file a project model reads (a C# project file, see _read_manifest_signature) was added,
        removed or written since the scan results were built, or what the walk did not enter changed: the model is
        read on every build and no source file changed, so the results are built again from the same entries"""
        return self._read_manifest_signature(self._infos) != self._manifest_signature

    def has_changes(self) -> bool:
        """Whether any source file was added, modified or deleted (only walks the directories and takes file status; reads content only when the mtime is suspect).
        It speaks of the files alone: entries another version of Headrace or of Python recorded count as known, though the next scan parses them again"""
        with self._lock:
            changed, deleted = self._detect_changes()
            return bool(changed or deleted)

    def _warm_start(self) -> Dict:
        """First scan in a process: entries in the on-disk incremental cache that can be reused directly (valid local signature, file state exactly matching the record,
        trustworthy record time, same key (_entry_key); see IncrementalScanner.reusable_result) are not parsed again; the remaining files are parsed and
        recorded in the cache; files that no longer exist are removed from it. The result is the same as a full scan; the cache is written to disk only when something was parsed or deleted.
        Entries shipped in the repository without a local signature are used only for change detection (has_changes) and never enter project_map."""
        key = self._entry_key()
        on_disk = self._scanner.list_files()
        infos: List[FileInfo] = []
        to_parse: List[str] = []
        for path in on_disk:
            record = self._incremental.reusable_result(path)
            if record is not None and record.get("_format") == key:
                infos.append(self._info_from_record(path, record))
            else:
                to_parse.append(path)
        parsed = parse_each(self._scanner.parse_path, to_parse, self.progress)
        present = set(on_disk)
        stale = [path for path in self._incremental._cache if path not in present]
        for path in stale:
            self._incremental.invalidate(path, save=False)
        for info in parsed:
            self._record(info)
        infos.extend(parsed)
        report_parse_errors(sorted(infos, key=lambda info: info.path))
        self._infos = {info.path: info for info in infos}
        self._project_map = self._kept_map(infos)
        self._scanner._functions = self._project_map["functions"]
        self._last_scan_time = time.time()
        if parsed or stale:
            self._save_incremental()
        self._log_scan_warnings()
        self._record_trend()
        return self._project_map

    def _incremental_cache_shown(self) -> str:
        cache_file = Path(self._incremental._abs_cache_file)
        try:
            return cache_file.relative_to(self._incremental._abs_project).as_posix()
        except ValueError:
            return cache_file.name

    def _detect_changes(self) -> Tuple[List[str], List[str]]:
        """(new or modified files, deleted files), all as relative POSIX paths.

        Compared with project_map when there is one; otherwise with the incremental cache on disk.
        """
        on_disk = self._scanner.list_files()
        if self._project_map is not None:
            known = set(self._infos)
        else:
            suffixes = tuple(self._scanner.supported_extensions)
            known = {p for p in self._incremental._cache if p.endswith(suffixes)}
        present = set(on_disk)
        deleted = sorted(known - present)
        changed = [p for p in on_disk if p not in known or self._incremental.is_changed(p)]
        return changed, deleted

    def _apply_changes(self, changed: List[str], deleted: List[str]) -> Dict:
        """Parse only the changed files again, then rebuild project_map from all per-file results"""
        for path in deleted:
            self._infos.pop(path, None)
            self._incremental.invalidate(path, save=False)
        infos = self._scanner.scan_files(changed, self.progress)
        parsed = {info.path for info in infos}
        for path in changed:
            if path not in parsed:  # Deleted after detection
                self._infos.pop(path, None)
                self._incremental.invalidate(path, save=False)
        for info in infos:
            self._infos[info.path] = info
            self._record(info)
        self._project_map = self._kept_map(self._infos.values())
        self._scanner._functions = self._project_map["functions"]
        self._save_incremental()
        self._log_scan_warnings()
        return self._project_map

    def _scan_incremental(self) -> Dict:
        """Incremental scan: parse only new or modified files again and remove deleted ones (same as accessing project_map)"""
        return self.project_map

    def get_incremental_stats(self) -> Dict:
        """Return incremental scan statistics"""
        return self._incremental.get_stats()

    def _collect_files(self) -> List[str]:
        """All files in the project inside scope (relative POSIX paths, sorted; directories excluded per should_skip_dir),
        without the .h files the .h rule leaves out (ProjectScanner.keep_checked)"""
        return self._scanner.within_scope(
            self._scanner.keep_checked(walk_source_files(self.project_path, gitignore=self.gitignore)))

    def scan_parallel(self) -> Dict:
        """Scan the project in parallel"""
        fresh: List[FileInfo] = []
        with CacheBatches(self._cache) as made:
            results = self._parallel.scan_files(self._collect_files(), lambda f: self._scan_single_file(f, fresh, made),
                                                set(self._scanner.supported_extensions))
        report_parse_errors(sorted(fresh, key=lambda info: info.path))
        return self._build_map(self._info_from_cache(path, data) for path, data in results.items())

    @staticmethod
    def _info_from_cache(path: str, data: Dict) -> FileInfo:
        return FileInfo(
            path=path,
            language=data.get("language", ""),
            lines=data.get("lines", 0),
            functions=list(data.get("functions", [])),
            classes=list(data.get("classes", [])),
            imports=list(data.get("imports", [])),
            from_imports=None if data.get("from_imports") is None else nested_copy(data["from_imports"]),
            import_lines=None if data.get("import_lines") is None else list(data["import_lines"]),
            function_lines=dict(data.get("function_lines", {})),
            nested_functions=dict(data.get("nested_functions", {})),
            own_function_lines=dict(data.get("own_function_lines", {})),
            function_definition_lines=dict(data.get("function_definition_lines") or {}),
            function_definition_starts=nested_copy(data.get("function_definition_starts") or {}),
            top_level_functions=list(data.get("top_level_functions", [])),
            # The fields the families record, from package to vendored
            **_cached_family_fields(data),
            content_hashes=None if data.get("content_hashes") is None else nested_copy(data["content_hashes"]),
            content_hashes_truncated=data.get("content_hashes_truncated"),
            test_code=data.get("test_code"),
            extern_crates=None if data.get("extern_crates") is None else [list(item) for item in data["extern_crates"]],
            **{name: nested_copy(data.get(name)) for name in R_FIELDS + RUST_NAME_FIELDS},
            cuts=None if data.get("cuts") is None else nested_copy(data["cuts"]),
            parse_error=data.get("parse_error"),
            unread_names=None if data.get("unread_names") is None else list(data["unread_names"]),
            conflict=None if data.get("conflict") is None else list(data["conflict"]),
            warning=data.get("warning"),
        )

    def map_with(self, rel: str, data: bytes,
                 project_map: Dict) -> Optional[Tuple[Dict, Dict, Dict[str, UnreadOld], Optional[InConflict]]]:
        """(the scan results, the scan results as a scan would give them once the file rel holds data, the files of the first
        that the scan cannot read: unread_old, and the old side for a cycle through a file in conflict, None where no file is:
        old_side_infos): the held
        per-file results with rel parsed from data in place of its own (or added), built as every scan builds them; in the
        second a file in conflict is read as the scan reads it, with the imports of both sides where its language does so.
        The first is project_map when it is the scan results these per-file results gave, else a build of them. None
        when data is the content the scan read for rel (its file_hash, a byte order mark before it or not), when data
        gives rel the record of the scan but for its measures (_graph_record: the scan results would differ in no
        file edge), could be read (two contents the scan cannot read alike have equal records and may have other
        edges: ledger row N-17) and rel is in no conflict (a resolution with the imports of the marked text may close a cycle
        that no branch held), and when the scan would not read rel (a name no language of the project reads,
        outside scope, or
        a .h the .h rule leaves out)"""
        with self._lock:
            held = self._infos.get(rel)
            info = self.entry_with(rel, data)
            if info is None or info is held:
                return None
            infos = dict(self._infos)
            old = old_side_infos(infos)
            if (held is not None and old[rel] is held and info.parse_error is None
                    and _graph_record(info) == _graph_record(held)):
                return None
            before = project_map if project_map is self._project_map else self._map_of(infos)
            unread = unread_old(infos)
            in_conflict = None if old is infos else InConflict(
                frozenset(each for each in infos if old[each] is not infos[each]), self._map_of(old), unread_old(old))
            infos[rel] = info
            return before, self._map_of(infos), unread, in_conflict

    def entry_with(self, rel: str, data: bytes) -> Optional[FileInfo]:
        """The scan entry of rel holding data: the held one when data is the content the scan read for rel (its
        file_hash, a byte order mark before it or not), otherwise rel parsed from data as every scan parses it, kept for
        the next question about the same rel and content (the check of new code asks for its verdict, then its
        dependency_cycle step builds its map with it: one parse); None when the scan would not read rel (map_with).
        The weight of a file's names is decided here, once, and every check takes this entry's verdict
        (core.CoreChecker._heavy_name; repair line R-E)"""
        with self._lock:
            held = self._infos.get(rel)
            digest = file_digest(data)
            if held is not None and held.file_hash in (digest, file_digest(b"\xef\xbb\xbf" + data)):
                return held
            if held is None and not self._would_list(rel):
                return None
            kept = getattr(self, "_parsed_entry", None)
            if kept is not None and kept[0] == rel and kept[1] == digest:
                return kept[2]
            info = parse_data(self._scanner, FileInfo(path=rel, language=self._scanner.file_language(rel)), data)
            self._parsed_entry = (rel, digest, info)
            return info

    def _map_of(self, infos: Dict[str, FileInfo], scanner=None) -> Dict:
        """The scan results of per-file results, as _build_map gives them (the Rust results copied, since the build
        sets their crate and module); scanner: the scanner of another root (scanner_at), whose build files, .gitignore
        files and left-out headers the build reads in place of the project's. The results copied are those of every
        family whose row has module_from_layout"""
        scanner = scanner or self._scanner
        infos = [copy.copy(info) if getattr(language_family_row(info.language), "module_from_layout", False) else info
                 for info in infos.values()]
        return with_language_marks(getattr(self, "language_marks", None), build_project_map(
            infos, self.language, scanner.project_path, gitignore=scanner.gitignore, languages=self.languages,
            explicit=self.explicit, unchecked_headers=scanner.unchecked_headers, js_workspaces=scanner.js_workspaces,
            js_aliases=scanner.js_aliases, python_start=getattr(scanner, "python_start", None)))  # None: nothing is stated

    # The scan results of other contents of the project's files: the commit-time cycle check (cli_cycles) builds those
    # of a revision and of the index from the held per-file results with several files replaced, added or removed,
    # and, when a build file differs, over an extraction of the revision as the root (design-cycle-followups.md 1.3)

    def held_infos(self) -> Dict[str, FileInfo]:
        """The per-file results of the current scan results, path by path (a copy of the mapping)"""
        with self._lock:
            return dict(self._infos)

    def parsed(self, rel: str, data: bytes) -> FileInfo:
        """The per-file result of rel holding data, as a scan would parse it"""
        return parse_data(self._scanner, FileInfo(path=rel, language=self._scanner.file_language(rel)), data)

    def over_cap(self, rel: str, size: int, cap: int) -> FileInfo:
        """The per-file result of rel whose content of size bytes is over the cap on a source file and was never read
        (an object git gave the size of: repository_files.OverCap), as a scan gives a file over the cap"""
        from .repository_files import over_cap_message
        return FileInfo(path=rel, language=self._scanner.file_language(rel), parse_error=over_cap_message(rel, size, cap))

    def map_of_infos(self, infos: Dict[str, FileInfo], scanner=None) -> Dict:
        """The scan results of these per-file results, built over the project, or over the root of scanner"""
        return self._map_of(infos, scanner)

    def scanner_at(self, root: Path):
        """A scanner of another root (an extraction of a revision or of the index) under the project's rules: its
        languages, scope, body thresholds, workspace switch, alias switch and stated start of Python, and that root's .gitignore files when
        the project reads .gitignore"""
        from .gitignore import GitignoreIndex
        from .scanner import ProjectScanner
        scanner = ProjectScanner(root, languages=self.languages,
                                 gitignore=GitignoreIndex(root) if self._scanner.gitignore is not None else None)
        scanner.scope, scanner.js_workspaces = self._scanner.scope, self._scanner.js_workspaces
        scanner.js_aliases, scanner.python_start = self._scanner.js_aliases, self._scanner.python_start
        scanner.content_thresholds = self._scanner.content_thresholds
        return scanner

    def _would_list(self, rel: str) -> bool:
        """Whether the walk of the scan would list rel, a file in no skipped directory and not ignored by .gitignore
        (the checks have left such files out before): its name is one the scan reads, inside scope, not a .h the .h
        rule leaves out, and no Go file the go tool ignores"""
        from .source_walk import in_go_ignored_dir, is_go_ignored_file
        scanner, name = self._scanner, posixpath.basename(rel)
        suffixes = tuple(scanner.supported_extensions)
        if not name.endswith(suffixes) or is_minified_js(name) or (is_swift_manifest(name)
                                                                    and SWIFT_MANIFEST not in suffixes):
            return False
        if is_go_ignored_file(name, in_go_ignored_dir(self.project_path, posixpath.dirname(rel))):
            return False
        return bool(scanner.within_scope(split_unchecked_headers([rel], scanner.languages, scanner.cpp_roots)[0]))

    def get_performance_stats(self) -> Dict:
        """Return performance statistics"""
        return {
            "parallel": self._parallel.get_stats(),
            "cache": self._cache.get_stats(),
            "incremental": self._incremental.get_stats(),
        }
