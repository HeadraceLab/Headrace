"""
Swift index modules - the part of the module index that answers questions about modules: their kinds and names, the
modules each one depends on and re-exports (closed over the dependencies), and which modules a file sees

Moved out of swift_packages; the methods are a mixin of swift_index.SwiftModuleIndex (_IndexModules), and _close
stores the closures over the walk of cycle_search.close_reach, which the C# project index shares. It imports only
swift_package_files, swift_index_links and cycle_search from Headrace.
"""
import posixpath
from typing import Dict, FrozenSet, Iterable, List, Optional, Set, Tuple

from .cycle_search import close_reach
from .swift_package_files import _under
from .swift_index_links import parse_import


class _IndexModules:
    """The modules and visibility of SwiftModuleIndex (a mixin, see its docstring): module kinds and names, the
    dependency and re-export closures, and the modules a file sees"""

    # ---------- modules and visibility ----------

    def module_kind(self, key: str) -> str:
        """target for a target of a package, xcode_target for a target of an Xcode project file, implicit for a module of no target at or below a package directory (the
        package's own "<dir>/", an app folder "<dir>/", and any other key the model holds that names no target),
        xcode for an Xcode-only module ("<dir>/" outside every package, or "")"""
        if key in self.target_records:
            return "target"
        if key in self.xcode_records:
            return "xcode_target"
        if not key:
            return "xcode"
        if not key.endswith("/"):
            return "implicit"
        place = key[:-1]
        place = "" if place == "." else place
        while True:
            if place in self._package_dirs:
                return "implicit"
            if not place:
                return "xcode"
            place = posixpath.dirname(place)

    def module_name(self, key: str) -> str:
        """The name an import names a module by: a target's name, an Xcode target's module_name (its second name, the
        folder holding all of its files, see _names_of), an Xcode-only module's or an app folder's directory name; "" for a package's own implicit module and for the module of the root files"""
        if key in self.target_records:
            return key.rpartition("/")[2]
        if key in self.xcode_records:
            name = self.xcode_records[key].get("module_name")
            return name if isinstance(name, str) and name else key.rpartition("/")[2]
        if not key or not key.endswith("/"):
            return ""
        place = key[:-1]
        if place == "." or place in self._package_dirs:
            return ""
        return posixpath.basename(place)

    def _index_modules(self) -> None:
        """The tables of the modules: name -> keys, the keys holding .swift files, the edges of the visibility graph
        and of the re-exports, the test modules of each target"""
        held = set(self.files.values()) | set(self._file_owner.values())
        self._with_files: Set[str] = held
        self._module_files: Dict[str, List[str]] = {}
        for path, key in sorted(set(self.files.items()) | set(self._file_owner.items())):
            files = self._module_files.setdefault(key, [])
            if not files or files[-1] != path:
                files.append(path)
        self._xcode: FrozenSet[str] = frozenset(key for key in held if self.module_kind(key) == "xcode")
        self._index_names(held)
        # Xcode-only modules see every target and every Xcode-only module
        self._everything: FrozenSet[str] = frozenset(self._named) | self._xcode
        # Package key -> {lower-case name or directory name: the package key} for product dependencies
        self._package_names: Dict[str, List[str]] = {}
        self._local_closures: Dict[str, FrozenSet[str]] = {}
        for directory, package in self.packages.items():
            names = {str(package.get("name") or "").lower()}
            if directory != ".":
                names.add(posixpath.basename(directory).lower())
            for name in names - {""}:
                self._package_names.setdefault(name, []).append(directory)
        self._index_edges()
        # Module key -> what it sees besides itself (reach: within a cycle itself too), filled per component; the
        # same for the re-exports alone
        self._closures: Dict[str, FrozenSet[str]] = {}
        self._reach: Dict[str, FrozenSet[str]] = {}
        self._reexports: Dict[str, FrozenSet[str]] = {}
        self._reexport_reach: Dict[str, FrozenSet[str]] = {}
        # Package directory ("" for the root) -> what its implicit modules see
        self._implicit_views: Dict[str, FrozenSet[str]] = {}

    def _index_names(self, held: Set[str]) -> None:
        """Module name -> keys (the targets of the manifests, the Xcode targets by each of their names, the folder
        modules of held that have a name), the folder modules, and the second names (_index_modules)"""
        # Module name -> keys, the targets first (by key), then the folder modules holding files (by key)
        self._by_name: Dict[str, List[str]] = {}
        self._folders: Set[str] = set()
        for key in sorted(self.target_records):
            self._by_name.setdefault(key.rpartition("/")[2], []).append(key)
        # (name, key) of an Xcode target named by its second name only: own only through a reached type (M2)
        self._second: Set[Tuple[str, str]] = set()
        for key in sorted(self.xcode_records):
            for position, name in enumerate(self._names_of(key)):
                self._by_name.setdefault(name, []).append(key)
                if position:
                    self._second.add((name, key))
        for key in sorted(held - self._named):
            name = self.module_name(key)
            if name:
                self._folders.add(key)
                self._by_name.setdefault(name, []).append(key)

    def _index_edges(self) -> None:
        """The edges of the visibility graph and of the re-exports of each target, and the test modules of each
        target (_index_modules)"""
        self._edges: Dict[str, Tuple[str, ...]] = {}
        self._reexport_edges: Dict[str, Tuple[str, ...]] = {}
        self._tested: Dict[str, Set[str]] = {}
        for key, target in self.target_records.items():
            direct = self._dependency_keys(key, target)
            exported = self._export_keys(key, target, set(direct))
            self._edges[key] = tuple(dict.fromkeys(direct + exported))
            self._reexport_edges[key] = tuple(dict.fromkeys(exported))
            if key in self.test_modules:
                package, _, _ = key.rpartition("/")
                siblings = (self.packages.get(package) or {}).get("targets") or {}
                for item in target.get("dependencies") or ():
                    item = str(item)
                    for prefix in ("target:", "byName:"):
                        if item.startswith(prefix):
                            item = item[len(prefix):]
                            break
                    if item in siblings:
                        self._tested.setdefault(f"{package}/{item}", set()).add(key)
        # A test bundle of a project file tests the targets of its project it depends on
        for key in sorted(self.test_modules & set(self.xcode_records)):
            project = self._xcode_project[key]
            for item in self.xcode_records[key].get("dependencies") or ():
                host = f"{project}/{item}"
                if host in self.xcode_records and host != key:
                    self._tested.setdefault(host, set()).add(key)

    def _dependency_keys(self, key: str, target: Dict) -> List[str]:
        """The module keys a target depends on: its dependencies resolved and, for a target of the conventions, the
        other targets of its package"""
        package, _, own = key.rpartition("/")
        siblings = (self.packages.get(package) or {}).get("targets") or {}
        found: List[str] = []
        for item in target.get("dependencies") or ():
            item = str(item)
            if item.startswith("product:"):
                found.extend(self._product_keys(item[len("product:"):], package))
                continue
            for prefix in ("target:", "byName:"):
                if item.startswith(prefix):
                    item = item[len(prefix):]
                    break
            if item in siblings and item != own:
                found.append(f"{package}/{item}")
        if target.get("kind") == "conventional":
            test = target.get("test") is True
            found.extend(f"{package}/{name}" for name, other in sorted(siblings.items())
                         if name != own and isinstance(other, dict) and (test or other.get("test") is not True))
        return found

    def _export_keys(self, key: str, target: Dict, direct: Set[str]) -> List[str]:
        """The module keys of the modules a target re-exports (@_exported import: its exported and the scan entries),
        each name taken as the dependency of that name, else the target of its package, else the first of that name"""
        package = key.rpartition("/")[0]
        found: List[str] = []
        exported = set(str(name) for name in target.get("exported") or ()) | self._exports.get(key, set())
        for name in sorted(exported):
            candidates = [other for other in self._by_name.get(name, ()) if other != key and other in self.target_records]
            chosen = [other for other in candidates if other in direct] or \
                [other for other in candidates if other.rpartition("/")[0] == package] or candidates[:1]
            found.extend(chosen[:1])
        return found

    def _product_keys(self, text: str, package_key: str = ".") -> List[str]:
        """The module keys of the targets of a product named as <package>/<product> by a target of the package
        package_key: among the packages of its local-dependency closure (local_dependencies), the package matched by
        its name, its directory name or the name: its dependency was given, without regard to case (any of them for an
        empty package); a package declared by url: alone is none of them"""
        package, _, product = text.partition("/")
        closure = self.local_closure(package_key)
        if package:
            aliases = (self.packages.get(package_key) or {}).get("local_dependency_names") or {}
            directories = [directory for directory in self._package_names.get(package.lower(), [])
                           if directory in closure]
            directories += [key for name, key in sorted(aliases.items())
                            if name.lower() == package.lower() and key in closure and key not in directories]
        else:
            directories = sorted(closure)
        found = []
        for directory in directories:
            record = self.packages.get(directory) or {}
            targets = record.get("targets") or {}
            for name in (record.get("products") or {}).get(product) or ():
                if name in targets:
                    found.append(f"{directory}/{name}")
        return found

    def local_closure(self, package_key: Optional[str]) -> FrozenSet[str]:
        """The package keys a package depends on locally (.package(path:)), transitively, itself left out unless a
        cycle comes back to it; computed once per package"""
        if package_key is None:
            return frozenset()
        held = self._local_closures.get(package_key)
        if held is None:
            seen: Set[str] = set()
            pending = [package_key]
            while pending:
                for other in (self.packages.get(pending.pop()) or {}).get("local_dependencies") or ():
                    if other in self.packages and other not in seen:
                        seen.add(other)
                        pending.append(other)
            held = self._local_closures[package_key] = frozenset(seen)
        return held

    def _close(self, start: str, edges: Dict[str, Tuple[str, ...]], reaches: Dict[str, FrozenSet[str]],
               closures: Dict[str, FrozenSet[str]]) -> None:
        """Store the closure of every module the walk from start reaches over edges (reaches: what each reaches
        besides itself, within a cycle itself too; closures: that and the module): cycle_search.close_reach, Tarjan's
        algorithm, iterative, the closures stored per strongly connected component in reverse topological order, so a
        chain of n modules costs one walk in all; the modules of a cycle share what the cycle reaches"""
        for member in close_reach(start, edges, reaches):
            closures[member] = reaches[member] | {member}

    def visible_modules(self, key: str) -> FrozenSet[str]:
        """The module keys a module sees (see the class docstring), itself included"""
        kind = self.module_kind(key)
        if kind == "xcode":
            return self._everything | {key}
        if kind == "implicit":
            return self._implicit_view(key) | {key}
        if kind == "xcode_target":
            if self._package_of_key(key) is None:
                return self._everything | {key}
            return self._implicit_view(key) | {key}
        if key not in self._closures:
            self._close(key, self._edges, self._reach, self._closures)
        return self._closures[key]

    def _implicit_view(self, key: str) -> FrozenSet[str]:
        """What an implicit module sees besides itself (B-9, C-1): the non-test targets of its package, of the packages
        above it and of the packages nested in it, and the app folder modules of its package"""
        package = self._package_of_key(key)
        place = "" if package in (None, ".") else package
        known = self._implicit_views.get(place)
        if known is None:
            def seen(directory: str) -> bool:
                directory = "" if directory == "." else directory
                return _under(directory, place) or _under(place, directory)

            targets = {other for other in self.target_records if other not in self.test_modules and
                       seen(other.rpartition("/")[0])}
            folders = {other for other in self._folders if self.module_kind(other) == "implicit" and
                       self._package_of_key(other) == package}
            xcode = {other for other in self.xcode_records if other not in self.test_modules and
                     self._package_of_key(other) == package}
            known = self._implicit_views[place] = frozenset(targets | folders | xcode)
        return known

    def _reexported(self, key: str) -> FrozenSet[str]:
        """The modules a module re-exports, transitively (B-1), itself left out unless a cycle of re-exports holds it"""
        if key not in self.target_records:
            return frozenset()
        if key not in self._reexport_reach:
            self._close(key, self._reexport_edges, self._reexport_reach, self._reexports)
        return self._reexport_reach[key]

    def reexported_names(self, path: str, imports: Iterable[str] = ()) -> Set[str]:
        """The module names (own or external) a file reaches through @_exported import without importing them itself
        (RR-9): those re-exported by its own module and by every own module it imports, transitively"""
        key = self.owner(path)
        visible = self.visible_modules(key)
        modules = {key}
        for text in imports:
            module = self._module_named(parse_import(str(text)).module, visible)
            if module is not None:
                modules.add(module)
        found: Set[str] = set()
        for module in list(modules):
            for other in {module} | self._reexported(module):
                found |= self._exports.get(other, set())
                found |= set(str(name) for name in (self.target_records.get(other) or {}).get("exported") or ())
        return found

    def visible(self, importer: str) -> FrozenSet[str]:
        """The module keys the file's module sees: itself, its dependencies transitively and their re-exports"""
        return self.visible_modules(self.owner(importer))

    def sees(self, a: str, b: str) -> bool:
        """Whether the module of file a sees the module of file b"""
        return self.owner(b) in self.visible(a)

    def compile_together(self, a: str, b: str) -> bool:
        """Whether files a and b belong to one module"""
        return self.owner(a) == self.owner(b)
