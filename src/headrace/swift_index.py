"""
Swift module index - SwiftModuleIndex, the Swift modules of a model as the checks read them: the module that owns
each file, and through its mixins the modules each one sees (swift_index_modules) and the links of each file
(swift_index_links)

Moved unchanged out of swift_packages, which re-exports it (swift_packages.SwiftModuleIndex stays its import path).
It imports only swift_symbols, swift_package_files and the two mixin modules from Headrace.
"""
import posixpath
from typing import Dict, FrozenSet, Iterable, List, Optional, Set, Tuple

from .swift_symbols import is_swift_test_path
from .swift_package_files import _FolderOwners, _holds, _package_key, _under
from .swift_index_links import _IndexLinks, _normalize
from .swift_index_modules import _IndexModules


class SwiftModuleIndex(_IndexModules, _IndexLinks):
    """The Swift modules of a model (see the module docstring); a missing or malformed model holds no module, so only
    the path rule makes a file test code, and a file the model does not hold takes the module of its place (owner).

    Visibility (visible): a target sees itself, its dependencies ("Name", target:Name and byName:Name a target of its
    package; product:<package>/<name> the targets of that product of a package of the local-dependency closure of
    its package (.package(path:), local_dependencies) whose name, directory name or given name: is <package> without
    regard to case, the package empty matching any of them) and the modules each of those re-exports
    (@_exported import, from the targets' exported and the scan entries), transitively, the closures computed once per
    strongly connected component; a target of the conventions (whose dependencies are unknown) sees the other
    targets of its package (a main one the main ones, a test one all); an implicit module below a package (the
    package's own "<dir>/", an app folder of an .xcodeproj) sees the non-test targets of that package, of the
    packages above it and of the packages nested in it, and the app folder modules of that package (B-9, C-1;
    nothing else sees an implicit module; the non-test Xcode targets of that package too); an Xcode target sees what an
    implicit module of its place sees (below a package) or what an Xcode-only module sees; an Xcode-only module ("<dir>/" outside every package, or "") sees every target and every Xcode-only
    module of the repository (an approximation: there is no dependency information).

    Module names (module_name): a target's name; an Xcode-only module's and an app folder's directory name; a
    package's own implicit module and the root files have none.

    With entries (the scan entries of the project's files) and imports (project_map["imports"]; without them each
    entry's own imports), the index resolves each .swift file's imports and the type names it references (links):
    - implicit links: the other files of the file's own module that declare a top-level type (top_level_types, never
      an extension, never a private or fileprivate one) whose name the file references, whatever its access;
    - import M and exported:M: the files of the module named M the file sees, and of every module M re-exports
      (@_exported import, transitively, the closure per strongly connected component; B-1), that declare such a type
      it references and the import reaches: open or public, or package when the importer and that module are two
      targets of one manifest (B-2); testable:M also reaches M's internal types (not those of the modules M
      re-exports); with two modules of one name, the one the file sees wins (a target before a folder module);
    - a declaration import struct:M.T (class, enum, protocol, typealias alike): the files of M declaring the type T
      the import reaches; func:M.f the files of M whose top_level_functions hold f; var:M.x and let:M.x nothing;
    - import M, exported:M and testable:M of a target also link to the files of M, and of the modules M re-exports,
      declaring an open or public free function (package under the B-2 rule) that the file calls bare (name( after
      no . in the entry's function_calls; follow-up items 12 and 16), only when exactly one module the file sees
      declares a free function of that name, no module it sees declares the name in another kind (an extension
      member, a method, an enum case: declared_members), and that module is not the file's own and the file does not
      declare the name itself; member_calls (.name() and implicit_members (.case) are recorded but link nothing, and
      folder modules take part in no such link (B-3);
    - the referenced names are the entry's referenced_names, plus N and Q of each qualified reference [Q, N] whose
      qualifier Q is the name of a module the file sees or a type of the file's own module, unless the file itself
      declares Q (RR-6; Foundation.Date adds nothing); a file without referenced_names (above
      swift_symbols.MAX_REFERENCED_NAMES) links to nothing;
    - a file that is not test code (is_test) never links to test code, in every clause and within one module too.
    The own rule (is_external): a module name is the project's own when a target of a scanned package or of an Xcode
    project file of that name (an Xcode target by its module name) holds a .swift file, for an importer of a package
    only when the target is one it sees or one of its package or of that package's local-dependency closure (another
    package's module is external); an Xcode target named by its
    second name (the folder holding its files), an Xcode-only module or an app folder of that name is the importer's own only when the
    import links to one of its files (a type the import reaches is referenced, B-3: so Apple's Network stays
    external beside a folder Network of internal types); anything else (Foundation, XCTest, Darwin.C, a module of a
    dependency, a C or system-library target) is external."""

    def __init__(self, model: Optional[Dict] = None, entries: Iterable = (),
                 imports: Optional[Dict[str, Iterable[str]]] = None):
        model = model if isinstance(model, dict) else {}
        packages = model.get("packages")
        files = model.get("files")
        self.model: Dict = model
        self.packages: Dict[str, Dict] = {directory: package for directory, package in packages.items()
                                          if isinstance(directory, str) and isinstance(package, dict)} \
            if isinstance(packages, dict) else {}
        self.files: Dict[str, str] = {_normalize(path): key for path, key in files.items()
                                      if isinstance(path, str) and isinstance(key, str)} \
            if isinstance(files, dict) else {}
        # Module key -> its target record (for the targets of the packages)
        self.target_records: Dict[str, Dict] = {}
        for directory, package in self.packages.items():
            targets = package.get("targets")
            for name, target in (targets.items() if isinstance(targets, dict) else ()):
                if isinstance(name, str) and isinstance(target, dict):
                    self.target_records[f"{directory}/{name}"] = target
        self._index_xcode_targets(model)
        # The modules with an exact name: the targets of the manifests and of the project files
        self._named: Set[str] = set(self.target_records) | set(self.xcode_records)
        self.test_modules: FrozenSet[str] = frozenset(
            key for records in (self.target_records, self.xcode_records) for key, target in records.items()
            if target.get("test") is True)
        # Directory -> the Xcode target of all the model's files of that directory (None when they are not all one
        # Xcode target's), built on the first owner() that needs it
        self._dir_target: Optional[Dict[str, Optional[str]]] = None
        # The package directories ("" for the root)
        self._package_dirs: Set[str] = {"" if directory == "." else directory for directory in self.packages}
        self._index_placements()
        # The keys of the modules of no target the model holds (owner places a new file in the nearest one), and the
        # directories that hold an Xcode project (owner splits their app folders as the scan does)
        self._place_keys: Set[str] = {key for key in self.files.values() if key not in self._named}
        xcode = model.get("xcode")
        self._project_dirs: FrozenSet[str] = frozenset(_normalize(item) for item in xcode if isinstance(item, str)) \
            if isinstance(xcode, list) else frozenset()
        self._owners: Dict[str, str] = {}
        self._index_entries(entries, imports)
        self._index_modules()

    def _index_xcode_targets(self, model: Dict) -> None:
        """The targets of the model's Xcode project files, their projects, and the owners of their synchronized
        folders (__init__)"""
        # Module key ("<project>.xcodeproj/<target>") -> its record (for the targets of the Xcode project files), and
        # owned synchronized folder -> [(module key, exclusions)], the non-test targets first
        projects = model.get("projects")
        self.projects: Dict[str, Dict] = {path: project for path, project in projects.items()
                                          if isinstance(path, str) and isinstance(project, dict)} \
            if isinstance(projects, dict) else {}
        self.xcode_records: Dict[str, Dict] = {}
        self._xcode_project: Dict[str, str] = {}   # module key -> its project (a target name may hold a /: L4)
        self._folder_keys = _FolderOwners()
        for project_path, project in self.projects.items():
            targets = project.get("targets")
            for name, target in (targets.items() if isinstance(targets, dict) else ()):
                if isinstance(name, str) and isinstance(target, dict):
                    self.xcode_records[f"{project_path}/{name}"] = target
                    self._xcode_project[f"{project_path}/{name}"] = project_path
        # Folder -> {entry: (rank, module key)} of the exception-set additions (the lowest rank kept); an older
        # record without "additions" adds nothing
        self._added: Dict[str, Dict[str, Tuple[int, str]]] = {}
        ranked = sorted(self.xcode_records.items(), key=lambda item: item[1].get("test") is True)
        for rank, (key, target) in enumerate(ranked):
            folders = target.get("folders")
            for place, exclusions in (folders.items() if isinstance(folders, dict) else ()):
                if isinstance(place, str):
                    self._folder_keys.add(place, (rank, key), frozenset(str(item) for item in exclusions or ()))
            additions = target.get("additions")
            for place, entries in (additions.items() if isinstance(additions, dict) else ()):
                if isinstance(place, str) and isinstance(entries, list):
                    into = self._added.setdefault(place, {})
                    for entry in entries:
                        into.setdefault(str(entry), (rank, key))

    def _index_placements(self) -> None:
        """The targets of each package directory that hold files, as owner() places a file (__init__)"""
        # Package directory ("" for the root) -> [(path, exclude, sources, module key)] of its targets that hold files
        self._placements: Dict[str, List[Tuple[str, FrozenSet[str], Optional[FrozenSet[str]], str]]] = {}
        for key, target in self.target_records.items():
            if target.get("kind") == "binaryTarget":
                continue
            package = key.rpartition("/")[0]
            held = target.get("path")
            held = "" if held in (".", None) else _normalize(held)
            sources = target.get("sources")
            self._placements.setdefault("" if package == "." else package, []).append(
                (held, frozenset(str(item) for item in target.get("exclude") or ()),
                 None if not isinstance(sources, list) else frozenset(str(item) for item in sources), key))

    # ---------- the model's questions ----------

    def module_of(self, path: str) -> Optional[str]:
        """The module key of the file at the project-relative path (None for a file the model does not hold)"""
        return self.files.get(_normalize(path))

    def owner(self, path: str) -> str:
        """The module of a file: the one the model gives it, else the one its place gives (a file being written), by
        the scan's rules (B-7): the target of the nearest package above it whose path holds it (the longest), unless
        an exclude: path of that target holds it or its sources: paths do not; else, at the nearest directory above it
        and below the package that the model holds as a module of no target (an app folder, a top-level directory) or
        that holds an Xcode project (the model's xcode), that module or the app folder split of that project's
        directory (R2B-6: a new app folder is its own module); else that package's implicit module, and without a
        package above it the module of its top-level directory ("" in the root). Before the folder rules, an Xcode
        target (decision 8, _xcode_owner): the one owning a synchronized folder that holds the file, else the one all
        the model's files of its directory belong to; the scan keeps an unlisted file in its folder module (the
        asymmetry is on purpose)"""
        rel = _normalize(path)
        found = self.files.get(rel)
        if found is not None:
            return found
        known = self._owners.get(rel)
        if known is not None:
            return known
        directory = posixpath.dirname(rel)
        directory = "" if directory in (".", "/") else directory
        package = self._package_above(directory)
        result = None
        if package is not None:
            best = None
            for held, exclude, sources, key in self._placements.get(package, ()):
                if _under(rel, held) and _holds(exclude, sources, rel) and (best is None or len(held) > len(best[0])):
                    best = (held, key)
            if best is not None:
                result = best[1]
        if result is None and self.xcode_records:
            result = self._xcode_owner(rel, directory)
        result = self._folder_module(result, rel, directory, package)
        if result is None:
            if package is not None:
                result = _package_key(package) + "/"
            else:
                result = rel.split("/", 1)[0] + "/" if "/" in rel else ""
        self._owners[rel] = result
        return result

    def _package_above(self, directory: str) -> Optional[str]:
        """The nearest package directory at or above directory, None when there is none (owner)"""
        package = None
        place = directory
        while True:
            if place in self._package_dirs:
                package = place
                break
            if not place:
                break
            place = posixpath.dirname(place)
        return package

    def _folder_module(self, result: Optional[str], rel: str, directory: str, package: Optional[str]) -> Optional[str]:
        """owner's folder rules when no target placed the file (result None): the nearest directory above it and
        below its package that holds an Xcode project (its app folder split) or is a module of no target"""
        if result is None:
            place = directory
            while place and place != package and (package is None or _under(place, package)):
                if place in self._project_dirs:
                    rest = rel[len(place) + 1:]
                    result = place + "/" + (rest.split("/", 1)[0] + "/" if "/" in rest else "")
                    break
                if place + "/" in self._place_keys:
                    result = place + "/"
                    break
                place = posixpath.dirname(place)
        return result

    def _xcode_owner(self, rel: str, directory: str) -> Optional[str]:
        """The Xcode target a file being written belongs to (decision 8): the innermost synchronized folder at or above
        it decides, as in the scan (Addendum 4, M1): its first owner whose exclusions do not hold the file, else none
        (the folder rules, as the scan gives); an exception-set addition at or above the file in a folder on the way
        up to it competes by rank, as in the scan (O1); without either, the Xcode target of all the model's files of
        its directory; None otherwise"""
        place = directory
        best: Optional[Tuple[int, str]] = None
        while True:
            entries = self._added.get(place)
            if entries:
                below = rel[len(place) + 1:] if place else rel
                while True:
                    found = entries.get(below)
                    if found is not None and (best is None or found < best):
                        best = found
                    if not below:
                        break
                    below = posixpath.dirname(below)
            decided, owner = self._folder_keys.at(place, rel)
            if owner is not None and (best is None or owner < best):
                best = owner
            if decided or not place:
                break
            place = posixpath.dirname(place)
        if best is not None:
            return best[1]
        if decided:
            return None
        if self._dir_target is None:
            found: Dict[str, Optional[str]] = {}
            for path, key in self.files.items():
                held = posixpath.dirname(path)
                found[held] = key if found.get(held, key) == key else None
            self._dir_target = {held: key for held, key in found.items() if key in self.xcode_records}
        return self._dir_target.get(directory)

    def package_of(self, path: str) -> Optional[str]:
        """The directory of the package whose module holds the file (None for a file of an Xcode-only module or one
        the model does not hold): the package of a target, or the nearest package directory at or above an implicit
        module's directory"""
        key = self.module_of(path)
        if not key:
            return None
        return self._package_of_key(key)

    def _package_of_key(self, key: str) -> Optional[str]:
        """The package key of a module key (see package_of)"""
        directory = key.rpartition("/")[0]
        while True:
            if directory in self.packages:
                return directory
            if directory in ("", "."):
                return "." if "." in self.packages else None
            directory = posixpath.dirname(directory) or "."

    def same_package(self, a: str, b: str) -> bool:
        """Whether the modules of files a and b are two targets of one manifest (package access holds between them;
        an implicit module of a package is no target of it, B-2)"""
        first, second = self.owner(a), self.owner(b)
        return first in self.target_records and second in self.target_records and \
            first.rpartition("/")[0] == second.rpartition("/")[0]

    def target_kind(self, path: str) -> Optional[str]:
        """The kind of the target that holds the file (target, executableTarget, testTarget, macro, plugin, ...), None
        for a file of no target"""
        key = self.module_of(path)
        target = self.target_records.get(key) if key else None
        kind = target.get("kind") if target else None
        return kind if isinstance(kind, str) else None

    def target_of(self, path: str) -> Optional[str]:
        """The name of the target that holds the file, None for a file of no target"""
        key = self.module_of(path)
        return key.rpartition("/")[2] if key and key in self.target_records else None

    def is_test(self, path: str) -> bool:
        """Whether the file at the project-relative path is test code: its module is a test module, or its path
        matches the Swift path rule (swift_symbols.is_swift_test_path)"""
        return is_swift_test_path(path) or self.module_of(path) in self.test_modules

    def tested_by(self, path: str) -> FrozenSet[str]:
        """The test modules that test the file's module: those of its package whose dependencies name its target, and
        those whose files @testable import its module (empty for a file of no target); the first part is one table
        built with the index (RB-8)"""
        key = self.module_of(path)
        if not key or key not in self._named:
            return frozenset()
        found: Set[str] = set()
        for name in self._names_of(key):
            found |= self._testable.get(name, set())
        found |= self._tested.get(key, set())
        found.discard(key)
        return frozenset(found)

    def _named_as(self, name: str, key: str) -> bool:
        """Whether an import of name names the module key by an exact name: a target of a manifest, or an Xcode target
        by its module name (its second name, the folder, is own only through a reached type, as a folder module: M2)"""
        return key in self._named and (name, key) not in self._second

    def _names_of(self, key: str) -> List[str]:
        """The names an import names a module with an exact name by: a target's name; an Xcode target's module name
        and, when it differs, the name of the directory that holds all of its files (H5)"""
        record = self.xcode_records.get(key)
        if record is None:
            return [key.rpartition("/")[2]]
        names = [self.module_name(key)]
        folder = record.get("folder")
        second = posixpath.basename(folder) if isinstance(folder, str) else ""
        if second and second not in names:
            names.append(second)
        return names

    def module_files(self, key: str) -> List[str]:
        """The .swift files of a module (the model's and the scanned entries'), sorted"""
        return list(self._module_files.get(key, ()))
