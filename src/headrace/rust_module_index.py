"""
Rust module index - the module file each Rust path names, and the cfg gates of each module

RustModuleIndex over a crate model (see rust_crates) resolves a use path or a mod declaration to the file of the
module it names, inside the importer's crate or in a crate of the workspace, and tells external crates apart;
RustModuleGates holds the #[cfg(...)] gates of the modules. The model's path helpers both use live here too. Split
out of rust_crates, which re-exports every name; it imports only rust_symbols, rust_entries (the reading of the
scan entries), rust_globs (the glob fallback) and project_paths (the one rule of a path written in a file) from the
package.
"""
import posixpath
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from .project_paths import join_written
from .rust_entries import (  # noqa: F401  (RUST_SUFFIX, _normalize and the entry readers are re-exported)
    RUST_SUFFIX, _aliases_and_scopes, _declare_exported_macros, _entry_names, _index_entries, _normalize)
from .rust_globs import _GlobFollow, note_cut, searches_cut
from .rust_symbols import crate_root_of, module_path, normalize_crate_name


def empty_crate_model() -> Dict:
    """The crate model of a project without Rust files"""
    return {"manifests": {}, "packages": {}, "crates": {}, "modules": {}}


def _package_finder(packages: Iterable[str]) -> Callable[[str], Optional[str]]:
    """A function from a project-relative path to its package: the nearest directory among packages at or above the
    path's directory (None when there is none); each directory is looked up once"""
    known = set(packages)
    memo: Dict[str, Optional[str]] = {}

    def of_directory(directory: str) -> Optional[str]:
        chain = []
        found = None
        while True:
            if directory in memo:
                found = memo[directory]
                break
            if directory in known:
                found = directory
                break
            chain.append(directory)
            if not directory:
                break
            directory = posixpath.dirname(directory)
        for item in chain:
            memo[item] = found
        return found

    return lambda path: of_directory(posixpath.dirname(path))


# The key that marks the file of a module in the tries of RustModuleIndex (no segment is None)
_FILE = None
_INTERNAL_FIRST = ("crate", "self", "super")
# How many re-exports (and use bindings) a path is followed through
_MAX_HOPS = 8


class RustModuleGates:
    """The #[cfg(...)] gates of the mod name; declarations of scan entries (files[].gated_modules), by the place of
    the declared module in a crate root's tree (index: the RustModuleIndex of the crate model); test_only is the one
    rule of the files a #[cfg(test)] mod declaration puts in the tests only (duplicate detection and the test-file
    check)"""

    def __init__(self, index: "RustModuleIndex", entries: Iterable = ()):
        self._index = index
        self._gates: Dict[Tuple[str, Tuple[str, ...]], Tuple[str, bool]] = {}
        for entry in entries or ():
            if not isinstance(entry, dict) or not entry.get("gated_modules"):
                continue
            for root, module in index.locations(str(entry.get("path", ""))):
                for item in entry["gated_modules"]:
                    if isinstance(item, (list, tuple)) and len(item) >= 3:
                        path = module + tuple(str(item[0]).split("::"))
                        self._gates[(root, path)] = (str(item[1] or ""), bool(item[2]))

    def gate(self, root: str, module: Tuple[str, ...]) -> Tuple[str, bool]:
        """(the non-test predicate, whether it is #[cfg(test)]) of the declaration of a module of a crate root's tree;
        ("", False) for an ungated one"""
        return self._gates.get((root, tuple(module)), ("", False))

    def test_only(self, path: str) -> bool:
        """Whether a #[cfg(test)] mod declaration (the file's own, or one of a module that holds it) puts the file in
        the tests only"""
        for root, module in self._index.locations(path):
            if any(self.gate(root, module[:depth])[1] for depth in range(1, len(module) + 1)):
                return True
        return False


def _index_tries(model: Dict, packages: Dict[str, Dict], tries: Dict[str, Dict],
                 locations: Dict[str, List[Tuple[str, Tuple[str, ...]]]], files: set) -> None:
    """The trie of each crate root's module tree, in package root order, and the locations of each file (part of
    RustModuleIndex.__init__)"""
    root_order = []
    for directory in sorted(packages):
        for _, _, root in packages[directory].get("roots") or ():
            root_order.append(root)
    modules = model.get("modules") or {}
    for root in root_order + sorted(set(modules) - set(root_order)):
        tree = modules.get(root)
        if not isinstance(tree, dict) or root in tries:
            continue
        trie: Dict = {}
        for module, file in tree.items():
            segments = tuple(module.split("::")) if module else ()
            node = trie
            for segment in segments:
                node = node.setdefault(segment, {})
            node[_FILE] = file
            files.add(file)
            locations.setdefault(file, []).append((root, segments))
        tries[root] = trie


def _declared_targets(manifests: Dict[str, Dict]) -> Dict[str, set]:
    """{crate root: the package directories whose manifest declares it as a [[bin]], [[test]], [[example]] or
    [[bench]] target with a path}, the path read as the crate model reads it (project_paths.join_written; a backslash
    a separator): one that names nothing in the project declares nothing (part of RustModuleIndex.__init__)"""
    found: Dict[str, set] = {}
    for directory, facts in manifests.items():
        for target in (facts or {}).get("targets") or ():
            if isinstance(target, (list, tuple)) and len(target) > 2 and target[2]:
                root = join_written(directory, str(target[2]).replace("\\", "/"))
                if root is not None:
                    found.setdefault(root, set()).add(directory)
    return found


def _index_workspace_crates(packages: Dict[str, Dict], workspace_crates: Dict[str, Dict[str, str]]) -> None:
    """{library crate name: crate root} of the members of each workspace, the first package in path order winning
    (part of RustModuleIndex.__init__)"""
    for directory in sorted(packages):
        package = packages[directory]
        if package.get("lib") and package.get("lib_name"):
            workspace_crates.setdefault(package.get("workspace", directory), {}).setdefault(
                package["lib_name"], package["lib"])


def _path_segments(path: str) -> Tuple[List[str], bool]:
    """The segments of a use path without a leading :: or a final glob, and whether it starts with :: (part of
    RustModuleIndex._resolve)"""
    segments = [segment[2:] if segment.startswith("r#") else segment for segment in path.split("::")]  # r#name: name
    absolute = len(segments) > 1 and segments[0] == ""
    if absolute:
        segments = segments[1:]
    if segments and segments[-1] == "*":
        segments = segments[:-1]
    return segments, absolute


class RustModuleIndex(_GlobFollow):
    """The module trees of a project's crate roots (a crate model, see build_crate_model) as tries of module path
    segments, and what the importers' use paths resolve to (see the module docstring for the rules). entries are the
    scan entries of the project's files: the names each .rs file declares (classes, top_level_functions, constants,
    its inline modules and its mod declarations) are never external for it. imports are the use paths of each file
    (project_map["imports"]; an entry's own imports when it carries them): the names a file re-exports are followed to
    the file that defines them, and a file whose use paths are not known may re-export any name. A name a file may
    only bring in through a glob use is followed to the one file that defines it (rust_globs)."""

    _HOP_LIMIT = _MAX_HOPS

    def __init__(self, model: Optional[Dict] = None, entries: Iterable = (),
                 imports: Optional[Dict[str, Iterable[str]]] = None):
        entries = list(entries or ())  # read twice: the declared names and uses, then the glob tables
        self._model = model if isinstance(model, dict) else empty_crate_model()
        self._packages: Dict[str, Dict] = self._model.get("packages") or {}
        # Crate root -> the trie of its module tree; file -> [(crate root, module segments)] in package root order
        self._tries: Dict[str, Dict] = {}
        self._locations: Dict[str, List[Tuple[str, Tuple[str, ...]]]] = {}
        self._files = set()
        _index_tries(self._model, self._packages, self._tries, self._locations, self._files)
        self._find_package = _package_finder(self._packages)
        # Workspace directory -> {library crate name: crate root} of its members (the first package in path order wins)
        self._workspace_crates: Dict[str, Dict[str, str]] = {}
        _index_workspace_crates(self._packages, self._workspace_crates)
        # The crate root of a target a manifest declares with a path -> the packages that declare it; library root ->
        # its package
        self._declared_targets = _declared_targets(self._model.get("manifests") or {})
        self._lib_package = {package["lib"]: directory for directory, package in sorted(self._packages.items(),
                                                                                         reverse=True) if package.get("lib")}
        # File -> the names it declares (types, functions, constants, macro_rules! macros, its inline modules and mod
        # declarations, and at a crate root the #[macro_export] macros of its crate); the non-glob use paths it
        # records, each with the name it binds (its alias, otherwise its last segment); whether it may declare any
        # name (a glob use of another module, or an item-level macro invocation)
        self._declared: Dict[str, frozenset] = {}
        self._uses: Dict[str, List[Tuple[Tuple[str, ...], str, str]]] = {}
        # File -> {use path: the inline modules (joined by ::, "" for the file's own module) it is written in}
        self._path_scopes: Dict[str, Dict[str, set]] = {}
        self._open: Dict[str, bool] = {}
        exported: Dict[str, List[str]] = {}
        # File -> its extern crate statements at file level [(crate, the name it binds)]; (file, name) of those that
        # bind an external crate's name; crate root -> {name: crate} of its extern prelude
        extern_crates: Dict[str, List[Tuple[str, str]]] = {}
        self._extern_names = set()
        _index_entries(entries, imports, self._declared, self._uses, self._open, self._path_scopes, exported,
                       extern_crates, self._extern_names)
        _declare_exported_macros(exported, self._locations, self._declared)
        # The glob uses, the names each file binds visibly at top level, the exported macros of each crate root
        self._index_globs(entries, imports, exported)
        # (path, importer, scope) -> the targets a use path has: a pure function of the index, so the file edges,
        # the cycle rules and the layer check share each resolution
        self._targets_memo: Dict[Tuple[str, str, Optional[str]], Tuple[str, ...]] = {}
        # the keys of _targets_memo whose look-up had its glob search cut: a check that reads the kept answer is told
        # of the cut again (rust_globs.note_cut), as if it had made the look-up itself
        self._targets_cut: set = set()
        self._extern_prelude: Dict[str, Dict[str, str]] = {
            root: {name: crate for crate, name in extern_crates[root]} for root in self._tries if root in extern_crates}
        # The roots of the procedural macro crates: they export their macros only, which they declare through
        # attributes, so every name a path reaches them with is theirs
        manifests = self._model.get("manifests") or {}
        self._macro_roots = frozenset(package["lib"] for directory, package in self._packages.items()
                                      if package.get("lib") and (manifests.get(directory) or {}).get("proc_macro"))

    @property
    def model(self) -> Dict:
        """The crate model the index was built from"""
        return self._model

    def _package_of(self, path: str) -> Optional[str]:
        return self._find_package(path)

    def locations(self, importer: str) -> List[Tuple[str, Tuple[str, ...]]]:
        """[(crate root, module path segments)] of a file: the crate roots whose trees hold it, in package order; for a
        file the model does not hold (a file being written), the place the file layout gives it (its crate root's tree,
        at the module path of its place), or none (for a crate root the model does not hold)"""
        importer = _normalize(importer)
        known = self._locations.get(importer)
        if known is not None:
            return known
        package = self._package_of(importer)
        if package is None:
            return []
        prefix = package + "/" if package else ""
        rel = importer[len(prefix):]
        def exists(inner):
            return (prefix + inner) in self._files
        module = module_path(rel, exists)
        info = self._packages.get(package) or {}
        if not module:
            # A crate root the model does not hold: its tree is not known
            return []
        owner = crate_root_of(rel, exists)
        owner = prefix + owner if owner else (info.get("lib", "") if rel.startswith("src/")
                                              and not rel.startswith("src/bin/") else "")
        return [(owner, tuple(module.split("::")))] if owner in self._tries else []

    def holds_ancestor(self, importer: str, target: str) -> bool:
        """Whether target holds an ancestor module of the importer in the same crate, in at least one of the importer's
        places: its crate root, the file of a module above it, or the file an inline ancestor is written in"""
        target = _normalize(target)
        return any((self._deepest(root, module[:depth], 0) or ("",))[0] == target
                   for root, module in self.locations(importer) for depth in range(len(module)))

    def _crate_root(self, importer: str, name: str) -> Optional[str]:
        """The crate root of the library crate a first segment names for the importer: a path dependency of its
        package, or a member of its workspace that its package declares in a dependency table or that is its own
        library; None when the name is none of them. The package of a file is the package whose crate roots' trees
        hold it when that is not its nearest package (a target declared with a path: [[example]] path = ...)"""
        package = self._package_of(importer)
        if package is None:
            return None
        owners = {owner for root, _ in self._locations.get(_normalize(importer), ())
                  for owner in self._declared_targets.get(root, ())}
        if owners and package not in owners:
            package = min(owners)
        info = self._packages.get(package) or {}
        name = normalize_crate_name(name)
        target = (info.get("path_dependencies") or {}).get(name)
        if target is not None:
            lib = (self._packages.get(target) or {}).get("lib")
            if lib:
                return lib
        lib = self._workspace_crates.get(info.get("workspace", package), {}).get(name)
        return lib if lib is None or self._declares(info, lib) else None

    def _declares(self, info: Dict, lib: str) -> bool:
        """Whether a package (info) may name the member whose library is lib: its own library, or a crate its
        dependency tables name (by package or library name; a path dependency is found before, under its own key);
        true for a crate model without the dependency names"""
        names = info.get("dependencies")
        if names is None or lib == info.get("lib"):
            return True
        member = self._lib_package.get(lib)
        other = self._packages.get(member) or {}
        own = {normalize_crate_name(other.get("name") or ""), normalize_crate_name(other.get("lib_name") or "")}
        return bool((own - {""}) & set(names))

    def _deepest(self, root: str, segments: Tuple[str, ...], minimum: int) -> Optional[Tuple[str, int]]:
        """(the file of the longest module prefix of segments in the tree of root, at a depth of at least minimum, that
        depth)"""
        node = self._tries.get(root)
        if node is None:
            return None
        found = (node[_FILE], 0) if minimum == 0 and _FILE in node else None
        for depth, segment in enumerate(segments, 1):
            node = node.get(segment)
            if node is None:
                break
            if depth >= minimum and _FILE in node:
                found = (node[_FILE], depth)
        return found

    def _inline_above(self, root: str, segments: Tuple[str, ...], minimum: int) -> Optional[Tuple[str, int]]:
        """When no file holds the module at depth minimum of segments (a self::/super:: base inside an inline module):
        (the nearest file above it, its depth) when the modules between that file and the base are inline (they
        have no file of their own); the rest then starts with the inline module's name, which that file declares"""
        node = self._tries.get(root)
        if node is None or minimum <= 0:
            return None
        found = (node[_FILE], 0) if _FILE in node else None
        for depth, segment in enumerate(segments[:minimum], 1):
            node = node.get(segment)
            if node is None:
                return None
            if _FILE in node:
                found = (node[_FILE], depth) if depth < minimum else None
        return found

    def _in_inline_scope(self, segments: List[str], locations, scope: Optional[str], hops: int,
                         visited: frozenset) -> Optional[Tuple[bool, List[str], Optional[str]]]:
        """A bare path written inside an inline module (scope) whose first segment is a module declared inside that
        inline module: the file of that module (rustc reads a bare path in the module it is written in); None when
        the scope is the file's own module or no such module has a file"""
        if not scope or segments[0] in _INTERNAL_FIRST:
            return None
        inner = tuple(scope.split("::"))
        for root, module in locations:
            full = module + inner + tuple(segments)
            found = self._deepest(root, full, len(module) + len(inner) + 1)
            if found is not None:
                return (True,) + self._settle(found[0], full[found[1]:], hops, visited)
        return None

    def _settle(self, file: str, rest: Tuple[str, ...], hops: int,
                visited: frozenset) -> Tuple[List[str], Optional[str]]:
        """(the files a path reaches, the external path it reaches through an extern crate alias of file or None) when
        the longest module prefix that is a file is file and rest follows it: file itself when rest is empty, when
        file declares rest[0], when it is the root of a procedural macro crate, or when it holds a glob use (it may
        declare it); the file that defines rest[0] when file re-exports it with a use of its own (followed up to
        _MAX_HOPS times; an item of another crate reaches no file, and a re-export that names nothing further stays
        at file); otherwise none (an unresolved path)"""
        if not rest or rest[0] in self._declared.get(file, ()) or file in self._macro_roots:
            return [file], None
        name, tail = rest[0], rest[1:]
        # A use inside an inline module binds its name in that module only, not in the file's own
        candidates = [segments for segments, bound, scope in self._uses.get(file, ()) if bound == name and not scope]
        if candidates:
            if hops >= _MAX_HOPS:
                return [file], None
            unresolved = False
            for segments in candidates:
                found = self._resolve("::".join(segments + tail), file, hops + 1, visited, "")
                if found is None:
                    return [file], None
                if found[1]:
                    return found[1][:1], None
                if not found[0] and (file, name) in self._extern_names:
                    # crate::tk::... through the crate root's extern crate tokio as tk;: the tokio crate's path
                    return [], found[2]
                unresolved = unresolved or found[0]
            # A re-export of an item of another crate reaches no file; one the index cannot follow further (a
            # re-export of a name its target file lacks) stays at the file that re-exports it
            return ([file] if unresolved else []), None
        # The glob fallback: through the file's globs to the one file that defines the name, or file itself
        return self._through_globs(file, rest, hops, visited) if self._open.get(file) else ([], None)

    def _bound_by_use(self, first: str, path: str, importer: str, scope: Optional[str]) -> List[Tuple[str, ...]]:
        """The non-glob use paths of the importer, in any order (rustc reads the uses of a module together), that bind
        first (as their last segment or their alias), other than the path itself: the paths that bring first into
        scope"""
        segments = tuple(path.split("::"))
        # The use binds first where the path is written, in that module only (rustc's rule: a use is an item of its
        # own module, and the modules inside it do not see it): the scope of the occurrence when the caller gives
        # it; otherwise every place the path is written in (a use counts only in the module of all of them), or any
        # place for a path the importer does not record
        written = {scope} if scope is not None else self._path_scopes.get(importer, {}).get(path)
        return [use for use, bound, held in self._uses.get(importer, ())
                if bound == first and (len(use) > 1 or use[0] != bound) and use != segments
                and (written is None or all(held == place for place in written))]

    def _prelude(self, importer: str, name: str) -> Optional[str]:
        """The crate an extern crate x as name; (or extern crate self as name;, given as crate) at the root of the
        importer's crate binds name to in every file of that crate (the extern prelude); None when none does"""
        for root, _ in self.locations(importer):
            crate = self._extern_prelude.get(root, {}).get(name)
            if crate is not None:
                return crate
        return None

    def resolve(self, path: str, importer: str, scope: Optional[str] = None) -> Tuple[bool, List[str]]:
        """(whether the path is internal, the project files it reaches, the importer included); see the module
        docstring for the rules. scope is the inline module the path is written in (joined by ::, "" at file level,
        from the importer's import_scopes) when the caller knows the occurrence; without it, a use counts only when it
        sits in the same module as every place the importer writes the path (for a path written in several modules,
        give the scope of each occurrence)"""
        found = self._look_up(str(path), _normalize(importer), scope)
        return (found[0], found[1]) if found is not None else (True, [])

    def external_path(self, path: str, importer: str = "", scope: Optional[str] = None) -> Optional[str]:
        """The path outside the project a use path of the importer names, read through the uses that bind its first
        segment and the extern prelude of its crate (tokio::net::TcpStream for tk::net::TcpStream and
        crate::tk::net::TcpStream after extern crate tokio as tk; at the crate root), without a leading ::; None for a
        path of the project"""
        found = self._look_up(str(path), _normalize(importer), scope)
        if found is None or found[1]:
            return None
        return found[2]

    def _resolve(self, path: str, importer: str, hops: int, visited: frozenset,
                 scope: Optional[str] = None) -> Optional[Tuple[bool, List[str], Optional[str]]]:
        """(whether the path is internal, the files it reaches, the external path it names or None), hops re-exports
        and use bindings deep (None past _MAX_HOPS or on a path already being followed)"""
        if hops > _MAX_HOPS or (path, importer) in visited:
            return None
        visited = visited | {(path, importer)}
        segments, absolute = _path_segments(path)
        if not segments or not segments[0]:
            return True, [], None
        first = segments[0]
        locations = self.locations(importer)
        if not absolute and first in _INTERNAL_FIRST:
            for root, module in locations:
                if first == "crate":
                    base, rest = (), tuple(segments[1:])
                elif first == "self":
                    base, rest = module, tuple(segments[1:])
                else:
                    supers = 0
                    while supers < len(segments) and segments[supers] == "super":
                        supers += 1
                    if supers > len(module):
                        continue
                    base, rest = module[:len(module) - supers], tuple(segments[supers:])
                full = base + rest
                found = self._deepest(root, full, len(base)) or self._inline_above(root, full, len(base))
                if found is not None:
                    return (True,) + self._settle(found[0], full[found[1]:], hops, visited)
            return True, [], None
        if not absolute:
            found = self._in_inline_scope(segments, locations, scope, hops, visited)
            if found is not None:
                return found
            for root, module in locations:
                full = module + tuple(segments)
                found = self._deepest(root, full, len(module) + 1)
                if found is not None:
                    return (True,) + self._settle(found[0], full[found[1]:], hops, visited)
            if first in self._declared.get(importer, ()):
                return True, [importer], None
            for use in self._bound_by_use(first, path, importer, scope):
                found = self._resolve("::".join(use + tuple(segments[1:])), importer, hops + 1, visited, scope)
                if found is not None:
                    return found
        # Through the extern prelude, a crate of the workspace, or else an external path
        return self._resolve_crate(importer, first, segments, locations, hops, visited, scope)

    def _resolve_crate(self, importer: str, first: str, segments: List[str], locations, hops: int, visited: frozenset,
                       scope: Optional[str]) -> Tuple[bool, List[str], Optional[str]]:
        """The tail of _resolve, which every path of it ends: a path through the extern prelude, a path into a crate
        of the workspace, or an external path"""
        crate = self._prelude(importer, first)
        if crate is not None and hops < _MAX_HOPS:
            # The extern prelude: the crate itself (extern crate self as name;), or the crate x, as after a leading ::
            rewritten = ("crate",) if crate == "self" else ("", crate)
            found = self._resolve("::".join(rewritten + tuple(segments[1:])), importer, hops + 1, visited, scope)
            if found is not None:
                return found
        lib = self._crate_root(importer, first)
        if lib is not None:
            if lib in self._macro_roots and all(root != lib for root, _ in locations):
                # Another crate reaches only the macros of a proc-macro crate, which its root declares
                return True, [lib], None
            rest = tuple(segments[1:])
            found = self._deepest(lib, rest, 0)
            return (True,) + self._settle(found[0], rest[found[1]:], hops, visited) if found is not None \
                else (True, [], None)
        return False, [], "::".join(segments)

    def targets(self, path: str, importer: str, scope: Optional[str] = None) -> List[str]:
        """The project files a use path of the importer (a project-relative path) reaches, without the importer
        itself: one file, or none for an external path and for an internal one that names nothing found; scope as for
        resolve"""
        importer = _normalize(importer)
        key = (str(path), importer, scope)
        found = self._targets_memo.get(key)
        if found is None:
            with searches_cut() as cut:
                found = tuple(item for item in self.resolve(path, importer, scope)[1] if item != importer)
            if cut:  # marked before the answer is kept, so a reader that finds the answer finds the mark (N3)
                self._targets_cut.add(key)
            self._targets_memo[key] = found
        elif key in self._targets_cut:
            note_cut(importer)
        return list(found)

    def is_external(self, path: str, importer: str = "", scope: Optional[str] = None) -> bool:
        """Whether a use path of the importer lies outside the project (see the module docstring); scope as for
        resolve"""
        return not self.resolve(path, importer, scope)[0]
