"""The package index of the JVM family (Java and Kotlin): the packages the project's files declare, per build, and how an
import resolves to the files that declare its package."""
import posixpath
from typing import Dict, Iterable, List, Optional
from .jvm_builds import jvm_build_of, jvm_subproject_of
from .checkers.base import is_test_path
from .languages import JVM_SUFFIXES


# The key that marks a package name in the trie of JvmPackageIndex (no name segment is None)
_PACKAGE = None


class JvmPackageIndex:
    """The packages of a project's Java and Kotlin files, from their scan entries: package name -> the files that
    declare it, with the top-level types each file declares (top_level_types, or classes for entries that do not
    record them; plus the Kotlin file facade, file_facade, through which Java imports Kotlin top-level functions and
    properties) and its Kotlin top-level functions and properties (top_level_functions, top_level_properties). The
    directory layout is not used: a Kotlin file need not sit in its package's directory. Entries of other languages,
    and Java and Kotlin entries without a package (the default package) or without symbols (a parse error), are left
    out.

    An import (as the scan records it: static and aliases dropped, wildcards kept) resolves by these rules, through the
    longest prefix of its name that is a project package:
    1. a.b.C, where a file of the package a.b declares a top-level type C: every such file;
    2. otherwise a.b.m, where a file of a.b declares a Kotlin top-level function or property m: every such file;
    3. a.b.C.D or a.b.C.m (a nested type, a static member): every file of a.b that declares the top-level type C;
    4. a.b.*: every file of the package a.b that declares a top-level type, function or property (a wildcard imports
       those, so package-info.java is left out); a.b.C.*, when a.b.C is no package: as in rule 3.
    An import that lies under no project package is external (the standard library, java, javax, kotlin and kotlinx,
    among them); an import under a project package resolves by the rules whatever its first segment, so a project
    whose own packages lie under such a prefix (a kotlinx library) keeps its internal edges, and one that names
    nothing found resolves to nothing and is not external. Only a test file (checkers.base.is_test_path) resolves to
    test files, and for any other importer a package that only test files declare is no project package; the importer
    is left out.

    builds, {directory prefix: "gradle" or "maven"} (see jvm_builds.find_jvm_builds), tells apart the separate builds
    of one repository: an importer (a project-relative path) then resolves, and decides what is external, against the
    files of its own build only (jvm_builds.jvm_build_of), and an importer whose build holds no indexed file sees no
    project package. Within a build, an import that the importer's own subproject (a Gradle build script's directory,
    see jvm_builds.jvm_subproject_of) declares links to that subproject's files only; otherwise to the whole build. An
    importer of unknown path, and every importer when builds are not given, sees every file."""

    def __init__(self, entries: Iterable = (), builds: Optional[Dict[str, str]] = None):
        self._builds = dict(builds or {})
        # The build of each file's entry -> the index of that build's entries; None when every file lies in one build
        # (then the index of that build is this one, and _build_names names it)
        self._by_build: Optional[Dict[str, "JvmPackageIndex"]] = None
        self._build_names = set()
        # File -> its subproject (jvm_subproject_of), worked out on demand
        self._subprojects: Dict[str, str] = {}
        if self._builds:
            entries = list(entries or ())
            groups: Dict[str, list] = {}
            for entry in entries:
                if isinstance(entry, dict):
                    path = posixpath.normpath(str(entry.get("path") or "").replace("\\", "/"))
                    groups.setdefault(jvm_build_of(path, self._builds), []).append(entry)
            self._build_names = set(groups)
            if len(groups) > 1:
                self._by_build = {build: JvmPackageIndex(group, builds=self._builds) for build, group in groups.items()}
        # Package -> its files; package -> top-level type name -> files; package -> top-level function or property
        # name -> files (each list sorted by path); the test files; a trie of the package names' segments, and one of
        # the packages that at least one file other than a test file declares (what a non-test importer can see)
        self._files: Dict[str, List[str]] = {}
        # Package -> its files that declare at least one top-level type, function or property (sorted by path)
        self._declaring: Dict[str, List[str]] = {}
        self._types: Dict[str, Dict[str, List[str]]] = {}
        self._members: Dict[str, Dict[str, List[str]]] = {}
        self._tests = set()
        # File -> the top-level types, functions and properties it declares; file -> the names it uses (recorded for
        # the files with a wildcard import, see referenced_names)
        self._declared: Dict[str, frozenset] = {}
        self._referenced: Dict[str, frozenset] = {}
        self._trie: Dict = {}
        self._main_trie: Dict = {}
        # Index each entry of a JVM file that declares a package
        self._index_entries(entries)
        for files in self._declaring.values():
            files.sort()
        for package, files in self._files.items():
            files.sort()
            for kind in (self._types, self._members):
                for named in kind[package].values():
                    named.sort()
            tries = (self._trie,) if all(path in self._tests for path in files) else (self._trie, self._main_trie)
            for node in tries:
                for part in package.split("."):
                    node = node.setdefault(part, {})
                node[_PACKAGE] = package

    def _index_entries(self, entries: Iterable) -> None:
        """Record the files, declared names, used names and test files of the entries (part of __init__)"""
        for entry in entries or ():
            if not isinstance(entry, dict):
                continue
            path = posixpath.normpath(str(entry.get("path") or "").replace("\\", "/"))
            package = entry.get("package")
            if posixpath.splitext(path)[1].lower() not in JVM_SUFFIXES or not isinstance(package, str) or not package:
                continue
            types = entry.get("top_level_types")
            types = list(entry.get("classes") or []) if types is None else list(types)
            if entry.get("file_facade"):
                types.append(entry["file_facade"])
            members = list(entry.get("top_level_functions") or []) + list(entry.get("top_level_properties") or [])
            self._files.setdefault(package, []).append(path)
            if types or members:
                self._declaring.setdefault(package, []).append(path)
            self._declared[path] = frozenset(str(name) for name in types + members)
            used = entry.get("referenced_names")
            if isinstance(used, (list, tuple)):
                self._referenced[path] = frozenset(str(name) for name in used)
            for kind, names in ((self._types, types), (self._members, members)):
                by_name = kind.setdefault(package, {})
                for name in dict.fromkeys(str(name) for name in names):
                    by_name.setdefault(name, []).append(path)
            if is_test_path(path):
                self._tests.add(path)

    def _index_for(self, importer: str) -> "JvmPackageIndex":
        """The index an importer (a project-relative path; empty when unknown) resolves against: the one of its own
        build, or an empty one when its build holds no indexed file; this index itself for an importer of unknown path
        or when no builds were given"""
        if not importer or not self._builds:
            return self
        build = jvm_build_of(str(importer), self._builds)
        if self._by_build is not None:
            return self._by_build.get(build) or _EMPTY_INDEX
        return self if build in self._build_names or not self._build_names else _EMPTY_INDEX

    def _is_test_importer(self, importer: str) -> bool:
        """Whether the importer (a project-relative path; empty when unknown) is a test file"""
        return bool(importer) and is_test_path(posixpath.normpath(str(importer).replace("\\", "/")))

    def _resolve(self, name: str, tests: bool = True, names: Optional[frozenset] = None) -> Optional[List[str]]:
        """The files an import names (rules 1 to 4, before the importer's own files are left out); None when the
        import lies under no project package (with tests false, under no package that a file other than a test file
        declares). The project's packages come first, whatever the first segment of the name (a standard-library
        prefix included)"""
        wildcard = name.endswith(".*")
        parts = (name[:-2] if wildcard else name).split(".")
        # The longest project package among the prefixes of the name: all of it for a wildcard, otherwise without
        # the last segment (which names a member of the package). One step down the trie per segment
        node, found = (self._trie if tests else self._main_trie), None
        for depth, part in enumerate(parts if wildcard else parts[:-1], 1):
            node = node.get(part)
            if node is None:
                break
            if _PACKAGE in node:
                found = (depth, node[_PACKAGE])
        if found is None:
            return None
        depth, package = found
        if depth == len(parts):
            files = self._declaring.get(package, [])
            if names is None:
                return files
            return [path for path in files if not self._declared[path].isdisjoint(names)]
        member = parts[depth]
        files = self._types[package].get(member)
        if not files and not wildcard and depth == len(parts) - 1:
            files = self._members[package].get(member)
        return files or []

    def referenced_names(self, importer: str) -> Optional[frozenset]:
        """The names the importer (a project-relative path) uses, as its entry records them (referenced_names); None
        when its entry records none"""
        return self._referenced.get(posixpath.normpath(str(importer).replace("\\", "/"))) if importer else None

    def targets(self, name: str, importer: str = "", names: Optional[Iterable[str]] = None) -> List[str]:
        """The project files an import of the importer (a project-relative path) reaches, sorted by path: the files
        the rules give, without the importer itself, and without test files unless the importer is a test file;
        empty for an external import or one that names nothing found. Only the files of the importer's own build
        count (see builds), and when the importer's own subproject (jvm_builds.jvm_subproject_of) declares what the
        import names, only its files. With names, the simple names the importer uses, a wildcard import of a package (a.b.*)
        reaches only the files of a.b that declare a top-level type, function or property among them"""
        index = self._index_for(importer)
        if index is not self:
            return index.targets(name, importer, names)
        tests = self._is_test_importer(importer)
        files = self._resolve(str(name), tests, None if names is None else frozenset(names))
        if not files:
            return []
        importer = posixpath.normpath(str(importer).replace("\\", "/")) if importer else ""
        found = [path for path in files if path != importer and (tests or path not in self._tests)]
        if self._builds and importer and len(found) > 1:
            # The importer's own subproject first: when it declares what the import names, the import links there only
            own = self._subproject(importer)
            mine = [path for path in found if self._subproject(path) == own]
            if mine:
                return mine
        return found

    def _subproject(self, path: str) -> str:
        known = self._subprojects.get(path)
        if known is None:
            known = self._subprojects[path] = jvm_subproject_of(path, self._builds)
        return known

    def is_external(self, name: str, own_package: str = "", importer: str = "") -> bool:
        """Whether an import of the importer (a project-relative path; empty when unknown, which counts as a file other
        than a test file) lies outside the project: under no project package the importer can see (for an importer
        that is not a test file, a package only test files declare is none), the project's packages coming first
        whatever the first segment; then one under own_package, the importer's own package, is not external (the file
        being checked may be the first to declare it), whatever its first segment; and otherwise an import is. Only the
        packages of the importer's own build count (see builds)"""
        index = self._index_for(importer)
        if index is not self:
            return index.is_external(name, own_package, importer)
        name = str(name)
        if self._resolve(name, self._is_test_importer(importer)) is not None:
            return False
        return not (own_package and name.startswith(own_package + "."))

    @property
    def builds(self) -> Dict[str, str]:
        """The build files the index tells builds apart by ({directory prefix: "gradle" or "maven"}; empty when none
        were given)"""
        return dict(self._builds)

    @property
    def packages(self) -> Dict[str, List[str]]:
        """Package name -> the project-relative paths of the files that declare it (sorted)"""
        return {name: list(files) for name, files in sorted(self._files.items())}


# The index an importer whose build holds no indexed file resolves against
_EMPTY_INDEX = JvmPackageIndex()
