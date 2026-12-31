"""The Rust edges that count for no file cycle. A Rust file's edge to the file T that holds one of its own ancestor
modules (RustModuleIndex.holds_ancestor) counts for none when everything the file takes from T is certainly T's own
(ancestor_edges): the rule is read name by name in rust_ancestor_names (U1b, rule E1). A target whose scan entry
records no top_names (an earlier scan, another tool) is judged by the rule before it (wishlist U1, _UseReading), under
which every use path of the file that reaches T is of one of two kinds:
(a) it names a name T declares: the path settles on T because T declares the name (not by the fallback for a file
    that holds a glob use or an item macro, and not through a module of T, whose names the index does not tell from
    the names it passes on), no named use of T binds that name (r# dropped), T invokes no item macro, no
    #[macro_export] macro of another file puts that name at T as a crate root (such a macro is declared in the file
    that defines it), and no glob use of T reaches another file or reaches nothing (a glob of a module T declares
    whose file the index does not hold, #[cfg_attr(unix, path = "unix.rs")] mod imp;, counts as reaching nothing);
(b) it is a glob of a module whose file is T, or a path that names that module itself (use crate::p;, use crate as
    root;), and no use of T reaches a project file outside the importer's own subtree (the importer and its
    descendants), nor is an internal path that reaches no file or a glob or named use through such a module of T
    without its file.
Any other path keeps the edge in the cycle search, and so does an edge none of the importer's known use paths reaches.
An edge only test code makes counts for none either (edges_of_test_code). The edges stay in every dependency view and
in the layer check; the two detection paths (core_report._CoreReport.detect_file_cycles, dep_graph.DepGraph.
detect_cycles) leave them out before the cycles are searched."""
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from .rust_ancestor_names import NameReading
from .rust_module_index import RUST_SUFFIX, RustModuleGates, RustModuleIndex, _normalize

# One use path of a file: (whether it is a glob, whether it is internal, the files it reaches (the file itself
# included), the files it settled on with the rest of the path after each and whether the file declares the rest's
# first name or the rest is empty)
_Path = Tuple[bool, bool, List[str], List[Tuple[str, Tuple[str, ...], bool]]]


class _SettleTrace(RustModuleIndex):
    """A view of a RustModuleIndex over the same tables that records each file a path settles on itself (_settle
    returning that file), with the rest of the path and whether the file declares the rest's first name"""

    def __init__(self, index: RustModuleIndex):  # the tables are the index's own: nothing is built again
        self.__dict__.update(index.__dict__)
        self.settled: List[Tuple[str, Tuple[str, ...], bool]] = []
        # The first settle the path being read asks for (file, rest), whatever it returns; one list shared with the
        # copies the glob search makes of the trace
        self.first: List[Optional[Tuple[str, Tuple[str, ...]]]] = [None]
        # The trace's own memo of the glob search, which keeps with each answer the settles the search recorded
        # and records them again when a later look-up reads it (rust_globs._search)
        self._glob_memo = {}

    def _mark(self):
        return len(self.settled)

    def _since(self, mark):
        return list(self.settled[mark:])

    def _replay(self, recorded) -> None:
        self.settled.extend(recorded or ())

    def _settle(self, file: str, rest: Tuple[str, ...], hops: int,
                visited: frozenset) -> Tuple[List[str], Optional[str]]:
        if self.first[0] is None:
            self.first[0] = (file, tuple(rest))
        found = super()._settle(file, rest, hops, visited)
        if found[0] == [file]:
            self.settled.append((file, tuple(rest), not rest or rest[0] in self._declared.get(file, ())))
        return found


class _UseReading:
    """The use paths of the project's Rust files read through a settle trace, each file read once"""

    def __init__(self, index: RustModuleIndex, project_map: Optional[Dict]):
        from .resolution import rust_import_scopes
        project_map = project_map or {}
        self._index = index
        self._trace = _SettleTrace(index)
        self._imports = {_normalize(path): list(held or ()) for path, held in (project_map.get("imports") or {}).items()}
        self._scopes = rust_import_scopes(project_map)
        # File -> the names of its modules (mod declarations and inline modules) and of its inline modules; the files
        # that invoke a macro at item level
        self._modules: Dict[str, Tuple[Set[str], Set[str]]] = {}
        self._item_macros: Set[str] = set()
        # Crate root -> the names of the #[macro_export] macros its other files define (the index declares them at
        # the root as well, at every root their file has a place under)
        self._foreign_macros: Dict[str, Set[str]] = {}
        for entry in project_map.get("files") or ():
            if isinstance(entry, dict) and str(entry.get("path", "")).endswith(RUST_SUFFIX):
                path = _normalize(entry["path"])
                for macro in entry.get("macros") or ():
                    if isinstance(macro, (list, tuple)) and len(macro) > 1 and macro[1]:
                        for root, _ in index._locations.get(path, ()):
                            if root != path:
                                self._foreign_macros.setdefault(root, set()).add(str(macro[0]))
                declared = [item for item in entry.get("modules") or () if isinstance(item, (list, tuple)) and item]
                self._modules[path] = (
                    {str(item[0]).split("::")[0] for item in declared},
                    {str(item[0]).split("::")[0] for item in declared if len(item) > 1 and item[1] == "inline"})
                if entry.get("item_macros"):
                    self._item_macros.add(path)
        self._paths: Dict[str, List[_Path]] = {}

    def paths(self, importer: str) -> List[_Path]:
        """The use paths of a file, each with what the trace records for it"""
        if importer not in self._paths:
            held = self._scopes.get(importer)
            found = []
            for number, path in enumerate(self._imports.get(importer, ())):
                self._trace.settled = []
                scope = None if held is None else held.get(number, "")
                internal, files = self._trace.resolve(str(path), importer, scope)
                found.append((str(path).endswith("*"), internal, list(files), self._trace.settled))
            self._paths[importer] = found
        return self._paths[importer]

    def certain(self, importer: str, target: str) -> bool:
        """Whether every use path of the importer that reaches target is of kind (a) or (b) (module docstring); false
        when none of the importer's use paths reaches target, as for an importer whose use paths are not known or for
        scan results without them (the code cannot tell)"""
        modules, inline = self._modules.get(target, (set(), set()))
        reached = False
        for glob, _, files, settled in self.paths(importer):
            if target not in files:
                continue
            reached = True
            own = [(rest, declared) for file, rest, declared in settled if file == target]
            if not own or not all(declared for _, declared in own):
                return False
            for rest, _ in own:
                if not rest or rest[0] in modules:
                    # The module itself, named or globbed, or a glob of an inline module of target: kind (b); any other
                    # path through a module of target (an inline module, a mod declaration without its file) counts
                    if not ((not rest or (glob and rest[0] in inline)) and self._uses_stay_inside(target, importer)):
                        return False
                elif not self._only_declared(target, rest[0]):
                    return False
        return reached

    def _only_declared(self, target: str, name: str) -> bool:
        """Whether nothing but target's own top-level declaration can put name into target's namespace (kind a): no
        named use of target binds name, target invokes no item macro, no #[macro_export] macro of another file puts
        name at target as a crate root, and no glob use of target reaches another file or reaches nothing (or a
        module of target without its file). The scan
        records names of other levels too (items of inline modules, associated items, function-local items), and the
        index declares the exported macros of a crate at its root, so a recorded name alone is no proof; these four
        conditions are"""
        # pub use unix::r#name; binds name (the scan drops r# from the names it declares)
        if any(bound[2:] == name if bound.startswith("r#") else bound == name
               for _, bound, _ in self._trace._uses.get(target, ())):
            return False
        if target in self._item_macros or name in self._foreign_macros.get(target, ()):
            return False
        return not any(glob and ((internal and not files) or any(item != target for item in files)
                                 or self._through_hidden_module(target, settled, str(written)))
                       for (glob, internal, files, settled), written
                       in zip(self.paths(target), self._imports.get(target, ())))

    def _through_hidden_module(self, target: str, settled, written: str) -> bool:
        """Whether a use of target that reaches target itself goes through a module target declares with mod name;
        whose file the index does not hold (#[cfg_attr(unix, path = "unix.rs")] mod imp;, a file outside the scan):
        what it brings in cannot be told, as for a use that reaches nothing"""
        # The path's settle on target, or (a bare `imp::*`, which the index answers without one) the path as written
        rest = [tuple(rest) for file, rest, _ in settled if file == target][-1:]
        segments = list(rest[0]) if rest else written.split("::")
        modules, inline = self._modules.get(target, (set(), set()))
        return bool(segments) and segments[0] in modules - inline

    def _uses_stay_inside(self, target: str, importer: str) -> bool:
        """Whether every use of target reaches only files of the importer's own subtree (kind b)"""
        for (_, internal, files, settled), written in zip(self.paths(target), self._imports.get(target, ())):
            # An internal path that reaches no file, or a glob or named use through a module of target without its
            # file (pub use imp::*;, pub use imp::name;): what it brings in cannot be told
            if (internal and not files) or (target in files
                                            and self._through_hidden_module(target, settled, str(written))):
                return False
            if any(item not in (target, importer) and not self._index.holds_ancestor(item, importer)
                   for item in files):
                return False
        return True


def ancestor_edges(edges: Iterable[Tuple[str, str]], index: RustModuleIndex,
                   project_map: Optional[Dict] = None) -> Set[Tuple[str, str]]:
    """The file edges (importer, target) between two .rs files whose target holds one of the importer's own ancestor
    modules in its crate (RustModuleIndex.holds_ancestor) and gives the importer only certain names of its own (kinds
    a and b of the module docstring, read from the use paths of project_map): they count for no file cycle"""
    candidates = [(source, target) for source, target in edges
                  if source.endswith(RUST_SUFFIX) and target.endswith(RUST_SUFFIX)
                  and index.holds_ancestor(source, target)]
    if not candidates:
        return set()
    reading = NameReading(index, project_map, _UseReading(index, project_map), _test_files)
    return {(source, target) for source, target in candidates
            if reading.certain(_normalize(source), _normalize(target))}


def _test_files(index: RustModuleIndex, entries: Iterable[Dict]) -> Callable[[str], bool]:
    """Whether every use of a file is test code: a file of test targets only (tests/, [[test]]), or a file a
    #[cfg(test)] mod declaration puts in the tests (RustModuleGates.test_only); bench and example targets are not"""
    kinds: Dict[str, str] = {}
    for package in (index.model.get("packages") or {}).values():
        for kind, _, root in package.get("roots") or ():
            kinds[root] = kind
    gates = RustModuleGates(index, entries)

    def whole(path: str) -> bool:
        found = {kinds.get(root, "?") for root, _ in index.locations(path)}
        return bool(found) and found <= {"test"} or gates.test_only(path)
    return whole


def edges_of_test_code(edges: Iterable[Tuple[str, str]], index: RustModuleIndex,
                       project_map: Optional[Dict] = None) -> Set[Tuple[str, str]]:
    """The file edges (importer, target) of a .rs importer whose every use path that reaches target is test code
    (row F23): a use the scan marks as test code (test_imports: under #[cfg(test)], or inside a function with a test
    attribute), or any use of a file whose uses are all test code (_test_files). They count for no file cycle and stay
    dependencies in every other view. An importer whose scan entry records no top_names (an earlier scan, another
    tool) cannot tell a test use: none of its edges is left out"""
    from .resolution import rust_import_scopes
    project_map = project_map or {}
    importers = {source for source, _ in edges if source.endswith(RUST_SUFFIX)}
    entries = {_normalize(entry["path"]): entry for entry in project_map.get("files") or ()
               if isinstance(entry, dict) and str(entry.get("path", "")).endswith(RUST_SUFFIX)}
    whole = _test_files(index, entries.values())
    imports = {_normalize(path): list(held or ()) for path, held in (project_map.get("imports") or {}).items()}
    scopes = rust_import_scopes(project_map)
    found: Set[Tuple[str, str]] = set()
    for importer in importers:
        entry = entries.get(importer) or {}
        if not isinstance(entry.get("top_names"), list):
            continue
        flagged = set(entry.get("test_imports") or ())
        every = whole(importer)
        if not flagged and not every:
            continue
        held = scopes.get(importer)
        test_of: Dict[str, bool] = {}
        for number, path in enumerate(imports.get(importer, ())):
            for target in index.targets(str(path), importer, None if held is None else held.get(number, "")):
                test_of[target] = test_of.get(target, True) and (every or number in flagged)
        found |= {(importer, target) for target, test in test_of.items() if test}
    return found
