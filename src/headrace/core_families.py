"""The language-family part of the core checker (a mixin of CoreChecker): the dependency checker of a family, the
signature of its files on disk that decides when its index is rebuilt, and the entries the index is built from."""
import os
import posixpath
from typing import Dict, List, Set, Tuple, Union
from .checker import DependencyChecker
from .checkers.dependency import DISK_INDEX_FAMILIES
from .language_table import MANIFEST_INDEX_FAMILIES
from .languages import family_suffixes, language_family, XCODE_PROJECT_FILE
from .build_file_patterns import build_file_walk_suffix, matches_build_file
from .source_walk import walk_source_files
from .source_decoding import read_source_file


class _CoreFamilies:
    """The family methods of CoreChecker: disk signatures, family files and the entries of the family indexes"""

    # What gives, of paths of the project, those of files that are on no side of the commit that is checked, or None: set for
    # a commit alone (cli_cycles.leave_out_files_of_no_side)
    on_no_side = None

    def _cpp_disk_definitions(self) -> Set[str]:
        """The own-definition set of the dangerous calls (R31) read from every C++ file of the project on disk,
        whatever the scope (checkers.patterns.cpp_file_definitions per file): read again only for the files whose
        size or mtime changed since the last read, and only when the disk signature of the C++ files changed. Each
        file is another file than the one in hand: its symbols are asked for through the one place, and a file too
        heavy to walk gives no definitions and is said, at every asking (the memos keep the refusal; brief w76 at
        line R-E: a reader the derived guard found)"""
        from .budgets import NotUsed, symbols_of_another_file
        from .checkers.patterns import cpp_file_definitions
        from .cpp_symbols import cpp_symbols
        signature = self._disk_signature("cpp")
        cached = self._cpp_definitions
        if cached is not None and cached[0] == signature:
            for refused in cached[2]:
                refused.say()
            return cached[1]
        names: Set[str] = set()
        refusals: List[NotUsed] = []
        known = self._cpp_file_definitions
        fresh: Dict[str, Tuple[int, int, Union[Set[str], NotUsed]]] = {}
        for rel, size, mtime in signature:
            item = known.get(rel)
            if item is None or item[:2] != (size, mtime):
                try:
                    code = read_source_file(self.project_path, rel, "cpp")
                except (OSError, ValueError):
                    continue
                symbols = symbols_of_another_file(cpp_symbols, code, rel, "its definitions are not used to tell the "
                                                  "project's own functions from the dangerous calls",
                                                  checks=("pattern",))
                item = (size, mtime, symbols if isinstance(symbols, NotUsed) else cpp_file_definitions(rel, code, symbols))
            elif isinstance(item[2], NotUsed):
                item[2].say()
            fresh[rel] = item
            if isinstance(item[2], NotUsed):
                refusals.append(item[2])
            else:
                names |= item[2]
        self._cpp_file_definitions = fresh
        self._cpp_definitions = (signature, names, tuple(refusals))
        return names

    def _dependency_checker(self, language: str) -> DependencyChecker:
        """A layer dependency checker for language. With a scope, imports resolve against every source file of the
        project, not only the scanned ones: scope decides which files are checked, not which files an import reaches."""
        checker = DependencyChecker(self.config.get("layers", []), language, self.config.get("forbidden_packages"),
                                    resolution=lambda: self._fallback_resolution(language), languages=self.languages)
        checker.project_root = self.project_path
        checker.on_no_side = lambda paths: self.on_no_side(paths) if self.on_no_side is not None else frozenset()
        if self.scope:
            checker.project_files = self._source_files
            families = self._disk_families(language)
            if families:
                checker.disk_signature = lambda: tuple(self._disk_signature(family) for family in families)
        return checker

    def _disk_families(self, language: str) -> List[str]:
        """The disk-index families of the project's languages and of language (DISK_INDEX_FAMILIES order)"""
        families = {language_family(name) for name in self.languages} | {language_family(language)}
        return [family for family in DISK_INDEX_FAMILIES if family in families]

    def hold_disk_signature(self, held: bool):
        """Within a scan snapshot (held True, until it is called with False) the disk signature of each family is
        read once and then reused, as the scan results are, so checking N files of a scoped Java, Kotlin or Rust
        project walks the project tree once, not N times; outside one it is read on every check"""
        self._held_signature = {} if held else None

    def _disk_signature(self, family: str = "jvm") -> Tuple[Tuple[str, int, int], ...]:
        held = self._held_signature
        if held is None:
            return self._family_signature(family)
        if family not in held:
            held[family] = self._family_signature(family)
        return held[family]

    def _family_files(self, family: str) -> List[str]:
        """The files of the project, whatever the scope, that the index of a disk-index family is built from: the
        source files of the family, and its build files (sync.FAMILY_INDEXES: the Gradle and Maven build files for
        Java and Kotlin, every Cargo.toml for Rust, every composer.json for PHP, every .csproj, .sln, .slnx and
        Directory.Build.props for C#)"""
        from .sync import FAMILY_INDEXES
        suffixes = tuple(family_suffixes(family))
        manifests = FAMILY_INDEXES[family].manifests if family in FAMILY_INDEXES else ()
        if not manifests:
            # every family of FAMILY_INDEXES has manifests today; the fallback for a future family without them
            return walk_source_files(self.project_path, set(suffixes), gitignore=self.gitignore)
        # A *.suffix manifest is walked by its suffix and a glob by its literal tail, then every name is matched as
        # build_file_patterns.matches_build_file reads it (*.csproj without regard to case, Directory.Build.props exactly,
        # Package@swift-*.swift as a case-sensitive glob)
        walked = set(suffixes) | {build_file_walk_suffix(manifest) for manifest in manifests}
        files = [rel for rel in walk_source_files(self.project_path, None if None in walked else walked,
                                                  swift_manifests=True, gitignore=self.gitignore)
                 if rel.endswith(suffixes) or matches_build_file(posixpath.basename(rel), manifests)]
        if family == "swift" and self.gitignore is not None:
            files = self._with_ignored_xcode_projects(files, suffixes)
        return files

    def _with_ignored_xcode_projects(self, files: List[str], suffixes: tuple) -> List[str]:
        """files with the project.pbxproj of every .xcodeproj directory the Swift model reads (those beside the
        directories of the Swift files, swift_packages.swift_manifest_signature) that the walk left out because
        .gitignore ignores the .xcodeproj directory: configuration is read whatever .gitignore says, so the scoped
        mode watches the project files the full scan reads and watches"""
        from .swift_packages import swift_manifest_signature
        listed = set(files)
        sources = [rel for rel in files if rel.endswith(suffixes)]
        extra = {item[0] for item in swift_manifest_signature(self.project_path, sources)
                 if posixpath.basename(item[0]) == XCODE_PROJECT_FILE and item[0] not in listed}
        return sorted(listed | extra) if extra else files

    def _family_signature(self, family: str) -> Tuple[Tuple[str, int, int], ...]:
        """(path, size, mtime_ns) of every file of the project the index of a disk-index family is built from (see
        _family_files), whatever the scope: changes whenever one of them is added, removed or written"""
        # os.stat on a string: this runs on every check of a file in a scoped Java, Kotlin or Rust project
        signature, root = [], os.path.join(str(self.project_path), "")
        for rel in self._family_files(family):
            try:
                st = os.stat(root + rel)
            except OSError:
                continue
            signature.append((rel, st.st_size, st.st_mtime_ns))
        return tuple(signature)

    def _fallback_resolution(self, language: str):
        """The resolution context for checks of a file in language without (complete) scan results, read from disk:
        for Go (in the project's languages), the Go modules of the go.mod files on the ancestor chain of every Go file
        and their declared links (the go_modules of scan results take precedence); for a
        disk-index family, the index of every source file of that family in the project, whatever the scope, over its
        build files on disk (sync.FAMILY_INDEXES: the package index of the Java and Kotlin files over the build files,
        the crate model of the Rust files over the Cargo.toml files, the autoload index of the PHP files over the
        composer.json files; used when the scan results hold no files, or when a scope leaves files out of them); for
        JS/TS (in the project's languages), the workspaces the manifests on the way up from every JS/TS file of the
        project declare, whatever the scope (js_workspaces), unless scan.js_workspaces is off, and the aliases its
        configuration files declare (js_aliases), unless scan.js_aliases is off"""
        from .sync import FAMILY_INDEXES, ResolutionContext
        indexes = {}
        # Every disk-index family of the project's languages: the project-wide checker of a TypeScript primary
        # resolves the imports of a Rust file through the Rust index of every Rust file
        for family in self._disk_families(language):
            index = FAMILY_INDEXES[family]
            entries = self._family_entries(family)
            project_map = {"files": entries}
            if family == "cpp":
                # the model's .inc files are source fragments: listed with the index, as the scan lists them
                from .cpp_projects import cpp_project_model
                project_map["cpp_projects"] = cpp_project_model(
                    self.project_path, entries, gitignore=self.gitignore,
                    unchecked_headers=getattr(self, "_unchecked_headers", {}).get(family, ()))
            indexes[index.field] = index.of_project(project_map, self.project_path)
        families = {language_family(name) for name in self.languages} | {language_family(language)}
        # Every manifest-index family of the project's languages (the table's MANIFEST_INDEX_FAMILIES): the fields of
        # its model read from disk (_fallback_<family>)
        for family in MANIFEST_INDEX_FAMILIES:
            if family in families:
                indexes.update(getattr(self, f"_fallback_{family}")())
        from .config_python_start import stated_start
        return ResolutionContext(python_start=stated_start(self.config), **indexes)

    def _fallback_go(self) -> Dict:
        """The Go fields of the fallback context: the go.mod files on the ancestor chain of every Go file of the
        project (a nested module too), and the declared links between them (go.work, local replace)"""
        from .go_modules import find_go_links, find_go_modules
        go_files = walk_source_files(self.project_path, set(family_suffixes("go")), gitignore=self.gitignore)
        go_modules = find_go_modules(self.project_path, go_files)
        return {"go_modules": go_modules, "go_links": find_go_links(self.project_path, go_modules, go_files)}

    def _fallback_js(self) -> Dict:
        """The JS/TS field of the fallback context: the workspaces the manifests on the way up from every JS/TS file of
        the project declare (unless scan.js_workspaces is off) and the aliases its configuration files declare (unless
        scan.js_aliases is off)"""
        from .js_workspaces import JsWorkspaceIndex, js_alias_model, js_workspace_model
        js_files = walk_source_files(self.project_path, set(family_suffixes("js")), gitignore=self.gitignore)
        scan = self.config.get("scan") or {}
        on, aliases = scan.get("js_workspaces", True), scan.get("js_aliases", True)
        return {"js_workspaces": JsWorkspaceIndex(js_workspace_model(self.project_path, js_files) if on else None,
                                                  js_alias_model(self.project_path, js_files) if aliases else None)}

    def _family_entries(self, family: str) -> List[Dict]:
        """The scan entries of every source file of a disk-index family (Java and Kotlin, Rust, PHP) of the project, each
        with its imports, whatever the scope (with the regex rules only: function lengths are not needed here); a file
        is parsed again only when its size or mtime changed. These entries live in this object's memory only, never on
        disk, so the program that made them is the one that reads them and they need no token of it (derived)"""
        from .scanner import ProjectScanner
        scanner = ProjectScanner(self.project_path, languages=self.languages, cpp_roots=self.cpp_roots,
                                 gitignore=self.gitignore)
        # Only the packages, modules and declarations are read: no file needs tree-sitter here
        scanner._use_tree_sitter = False
        entries, cache = [], {}
        known = self._family_entry_cache.get(family, {})
        # A .h the .h rule leaves out is no source file of the family (ProjectScanner.keep_checked)
        listed = scanner.keep_checked(walk_source_files(self.project_path, set(family_suffixes(family)),
                                                        gitignore=self.gitignore))
        # They stay known to the family's index, as in the full scan (cpp_project_model's unchecked_headers), held
        # per family: the files of the family the .h rule left out (none for a family without root_only_suffixes)
        self._unchecked_headers = {**getattr(self, "_unchecked_headers", {}), family: list(scanner.unchecked_headers)}
        for rel in listed:
            try:
                st = (self.project_path / rel).stat()
            except OSError:
                continue
            cached = known.get(rel)
            if cached is not None and cached[:2] == (st.st_size, st.st_mtime_ns):
                entry = cached[2]
            else:
                info = scanner.parse_path(rel)
                if info is None:
                    continue
                entry = info.to_entry()
                # The use paths too, which RustModuleIndex reads from the entry (the names a file re-exports), so
                # the fallback resolves as a full scan does
                entry["imports"] = list(info.imports)
            cache[rel] = (st.st_size, st.st_mtime_ns, entry)
            entries.append(entry)
        self._family_entry_cache[family] = cache
        return entries
