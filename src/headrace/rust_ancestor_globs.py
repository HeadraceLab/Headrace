"""What a glob use can bring into a Rust module, read name by name for the ancestor rule of file cycle detection
(rust_ancestor_names): the scan entries' tables, the use paths of each file as the module index resolves them, and
the answer to "may a glob of this file bring that name?", with everything the scan cannot see into counted as "may
bring it".

The Rust rules the reading rests on: a name is bound in a module only by an item declared there, a named use, a glob
use, an extern crate, a macro expansion there and (at a crate root) #[macro_export]; a use binds in the module it is
written in (an inline module is a module); a glob imports the names of its target that are visible from the
importing module (pub ones, and private ones when the importer is the target or lies inside it); a glob of an enum
imports its variants, which the scan does not record; an item macro can expand to any item, a use or a mod
included; #[path] and #[cfg_attr(.., path = ..)] choose a module's file, and the scan records nothing of the second."""
import posixpath
from typing import Dict, Generator, List, Optional, Set, Tuple

from .project_paths import join_written
from .rust_entries import _aliases_and_scopes
from .rust_module_index import RUST_SUFFIX, _normalize

STD_CRATES = {"std", "core", "alloc", "proc_macro", "test"}
# One use path of a file: (whether it is a glob, whether it is internal, the files it reaches, the settles the trace
# recorded, the first settle of the path (file, rest), the path as written, the inline module it is written in ("" at
# file level), its index among the file's use paths)
_Path = Tuple[bool, bool, List[str], List[Tuple[str, Tuple[str, ...], bool]], Optional[Tuple[str, Tuple[str, ...]]],
              str, str, int]
# One named use of a file: (the name it binds, the inline module it is written in, pub, its index, its segments)
_Bind = Tuple[str, str, bool, int, Tuple[str, ...]]
# One step of the glob reading (GlobReading.supplies): a generator that yields each reading it asks for (another step)
# and is sent that reading's answer; it returns its own answer, the reason ("" when nothing can be brought)
_Step = Generator["_Step", str, str]


def _read(step: _Step) -> str:
    """The answer of a step of the glob reading, its asks followed on an explicit stack rather than the interpreter's,
    so that the depth of a chain of globs is bounded by nothing but the project (14-15)"""
    stack: List[_Step] = [step]
    answer: Optional[str] = None
    while stack:
        try:
            asked = stack[-1].send(answer)
        except StopIteration as done:
            stack.pop()
            answer = done.value
            continue
        stack.append(asked)
        answer = None
    return answer


def _strings(items) -> Set[str]:
    return {str(item) for item in items or ()}


def _firsts(items) -> Set[str]:
    return {str(item[0]) for item in items or () if isinstance(item, (list, tuple)) and item}


def _binds(entry: Dict, imports: List[str]) -> Tuple[List[_Bind], List[_Bind]]:
    """The named uses of a scan entry: (every name each may bind, the names bound for certain). The scan records an
    alias with the path it imports, not with the import's place, so the aliases of a path pair with its imports in
    order only when every import of that path has one; when the path is also imported plain, each of its imports may
    bind its last segment or any of those aliases (r# dropped)"""
    aliases, scopes = _aliases_and_scopes(entry)
    public = set(entry.get("public_imports") or ())
    count: Dict[str, int] = {}
    for imported in imports:
        count[str(imported)] = count.get(str(imported), 0) + 1
    written = {path: list(names) for path, names in aliases.items()}  # every alias of each path, before pairing
    every: List[_Bind] = []
    certain: List[_Bind] = []
    for number, imported in enumerate(imports):
        segments = tuple(str(imported).split("::"))
        if not segments[-1] or segments[-1] == "*":
            continue
        held = written.get(str(imported), [])
        exact = not held or len(held) >= count[str(imported)]
        pending = aliases.get(str(imported))
        first = pending.popleft() if pending else segments[-1]
        names = [first] if exact else list(dict.fromkeys([segments[-1]] + held))
        for name in names:
            bind = (name[2:] if name.startswith("r#") else name, scopes.get(number, ""), number in public, number,
                    segments)
            every.append(bind)
            if exact:
                certain.append(bind)
    return every, certain


def _undeclared_files(index, entries: Dict[str, Dict]) -> List[str]:
    """The .rs files the crate model places by their path though no mod declaration names them and no #[path] value
    points at them (both readings of a relative #[path]; one that is absolute as written points at none,
    project_paths.join_written): such a file may be a module's file in another configuration
    (#[cfg_attr(windows, path = "windows.rs")] mod imp; beside a default imp.rs)"""
    declared: Dict[str, Set[str]] = {}
    pointed: Set[str] = set()
    for path, entry in entries.items():
        for item in entry.get("modules") or ():
            if isinstance(item, (list, tuple)) and len(item) > 2 and item[2] and item[1] != "inline":
                directory = posixpath.dirname(path)
                stem = posixpath.splitext(posixpath.basename(path))[0]
                pointed.update(place for place in (join_written(directory, item[2]),
                                                   join_written(posixpath.join(directory, stem), item[2]))
                               if place is not None)
        declared[path] = _firsts(entry.get("modules"))
    found = []
    for file, places in index._locations.items():
        if file in pointed:
            continue
        for crate_root, segments in places:
            if not segments:
                continue
            parent = index._deepest(crate_root, segments[:-1], 0)
            if parent is not None and "::".join(segments[parent[1]:]) not in declared.get(parent[0], set()):
                found.append(file)
                break
    return found


def last_rest(settled, file: str) -> Optional[Tuple[str, ...]]:
    """The rest of the path after the last settle on file (None: no settle there)"""
    last = [rest for where, rest, _ in settled if where == file][-1:]
    return tuple(last[0]) if last else None


def own_rest(rest: Optional[Tuple[str, ...]], written: str) -> Tuple[str, ...]:
    """What a glob that reaches its own file names there: the rest of its settle, or (a bare path the index
    answers without a settle: a name the file declares) the path as written, without self and the final *"""
    if rest is not None:
        return rest
    segments = [part for part in written.split("::") if part != "*"]
    while segments and segments[0] in ("self", ""):
        segments = segments[1:]
    return tuple(segments)


class GlobReading:
    """The tables of the ancestor rule and the reading of what a glob can bring (module docstring)"""

    def __init__(self, index, project_map: Optional[Dict], main, test_files):
        """main: the reading of the rule before U1b over the same index (rust_cycles._UseReading), whose trace and
        tables this reading shares; test_files: rust_cycles._test_files (given by the caller, so that this module
        imports nothing of rust_cycles)"""
        self._main = main
        self._index, self._trace = index, self._main._trace
        self._modules, self._item_macros = self._main._modules, self._main._item_macros
        self._foreign_macros = self._main._foreign_macros
        self._paths: Dict[str, List[_Path]] = {}
        self._asked = ""  # the target whose name is being asked (a chain of globs that comes back to it)
        self._top: Dict[str, Optional[Set[str]]] = {}
        self._any: Dict[str, Set[str]] = {}
        self._twins: Dict[str, Set[str]] = {}
        self._own_macros: Dict[str, Set[str]] = {}
        self._extern: Dict[str, Set[str]] = {}
        self._public: Dict[str, Set[int]] = {}
        self._tests: Dict[str, Optional[Set[int]]] = {}
        self._binds: Dict[str, Tuple[List[_Bind], List[_Bind]]] = {}  # read on demand from the entries
        self._entries: Dict[str, Dict] = {}
        entries = {_normalize(entry["path"]): entry for entry in (project_map or {}).get("files") or ()
                   if isinstance(entry, dict) and str(entry.get("path", "")).endswith(RUST_SUFFIX)}
        for path, entry in entries.items():
            self._read_entry(path, entry)
        self._whole_test = test_files(index, entries.values())
        self._undeclared: Dict[str, Set[str]] = {}
        for file in _undeclared_files(index, entries):
            for crate_root, _ in index._locations.get(file, ()):
                self._undeclared.setdefault(crate_root, set()).add(file)

    def _read_entry(self, path: str, entry: Dict) -> None:
        top = entry.get("top_names")
        self._top[path] = _firsts(top) if isinstance(top, list) else None
        words = set()
        files_of: Dict[str, Set[str]] = {}
        for item in entry.get("modules") or ():
            if isinstance(item, (list, tuple)) and item:
                words |= set(str(item[0]).split("::"))
                if len(item) > 2 and item[1] != "inline":
                    files_of.setdefault(str(item[0]), set()).add(str(item[2]))
        # A module name the file declares more than once with different files (cfg twins with #[path])
        self._twins[path] = {name for name, files in files_of.items() if len(files) > 1}
        self._own_macros[path] = _firsts(entry.get("macros"))
        self._any[path] = (_strings(entry.get("classes")) | _strings(entry.get("functions"))
                           | _strings(entry.get("top_level_functions")) | _strings(entry.get("constants")) | words
                           | self._own_macros[path] | (self._top[path] or set()))
        self._extern[path] = {str(item[1]) for item in entry.get("extern_crates") or ()
                              if isinstance(item, (list, tuple)) and len(item) > 1}
        self._public[path] = set(entry.get("public_imports") or ())
        self._tests[path] = set(entry.get("test_imports") or ()) if isinstance(top, list) else None
        self._entries[path] = entry

    def binds(self, path: str) -> List[_Bind]:
        """The named uses of a file, with every name each may bind (read on first use: most files are never asked)"""
        return self._read_binds(path)[0]

    def certain_binds(self, path: str) -> List[_Bind]:
        """The named uses of a file whose bound name is certain"""
        return self._read_binds(path)[1]

    def _read_binds(self, path: str) -> Tuple[List[_Bind], List[_Bind]]:
        if path not in self._binds:
            entry = self._entries.get(path)
            self._binds[path] = _binds(entry, self._main._imports.get(path, [])) if entry is not None else ([], [])
        return self._binds[path]

    def paths(self, importer: str) -> List[_Path]:
        """The use paths of a file as the index resolves them, each with what the trace records for it"""
        if importer not in self._paths:
            held = self._main._scopes.get(importer)
            found = []
            for number, path in enumerate(self._main._imports.get(importer, ())):
                self._trace.settled = []
                self._trace.first[0] = None
                scope = None if held is None else held.get(number, "")
                internal, files = self._trace.resolve(str(path), importer, scope)
                found.append((str(path).endswith("*"), internal, list(files), self._trace.settled,
                              self._trace.first[0], str(path), scope or "", number))
            self._paths[importer] = found
        return self._paths[importer]

    def _hidden_module(self, file: str, rest: Tuple[str, ...]) -> bool:
        """Whether rest names a module file declares with mod name; and whose file the index does not hold
        (#[cfg_attr(unix, path = "unix.rs")] mod imp;, a file outside the scan): what it holds cannot be told"""
        every, inline = self._modules.get(file, (set(), set()))
        return bool(rest) and rest[0] in every - inline

    def _outside(self, file: str, number: int, segments: Tuple[str, ...]) -> bool:
        """Whether a named use of file certainly names something outside the project: the index says it is no path
        of the project and its first segment is a crate (a leading ::, std, a dependency of the package, an extern
        crate of the crate root)"""
        held = self.paths(file)
        if number >= len(held) or held[number][1]:
            return False
        return segments[0] == "" or self._is_crate_name(file, segments[0])

    def _is_crate_name(self, file: str, first: str) -> bool:
        if first in STD_CRATES:
            return True
        index = self._index
        package = index._package_of(file)
        names = (index._packages.get(package) or {}).get("dependencies") if package is not None else None
        normal = first.replace("-", "_")
        if names is not None and any(str(item).replace("-", "_") == normal for item in names):
            return True
        return any(normal in self._extern.get(crate_root, ()) for crate_root, _ in index.locations(file))

    def _external_glob(self, file: str, written: str) -> str:
        """A glob of a path outside the project brings no project name when its first segment is a crate; with any
        other first segment (an enum a glob brought in) it may bring anything"""
        first = written.split("::")[1 if written.startswith("::") else 0]
        if not written.startswith("::") and not self._is_crate_name(file, first):
            return "glob:first-segment-unknown(%s)" % written
        return ""

    def supplies(self, target: str, name: str, seen: Set) -> str:
        """Why a glob use written at target's file level may bring name ("" when none can). Target's own content is
        harmless; another file's is not. The reading follows a chain of globs as far as it goes, on a stack of its
        own (_read), so a chain of any length is read (14-15)"""
        return _read(self._supplies(target, name, seen))

    def _supplies(self, target: str, name: str, seen: Set) -> _Step:
        """supplies, as a step of the reading"""
        key = (target, "T", "", name)
        if key in seen:
            return ""
        seen.add(key)
        for glob, internal, files, settled, _, written, held, _ in self.paths(target):
            if not glob or held:
                continue
            if not internal:
                reason = self._external_glob(target, written)
                if reason:
                    return reason
                continue
            if not files:
                return "glob:reaches-nothing(%s)" % written
            for reached in files:
                rest = last_rest(settled, reached)
                if reached != target:
                    reason = yield self._glob_of_file(reached, rest, name, target, written, seen)
                else:
                    reason = yield self._own_glob(target, name, own_rest(rest, written), False, written, seen)
                if reason:
                    return reason
        return ""

    def _own_glob(self, target: str, name: str, rest: Tuple[str, ...], inside: bool, written: str,
                  seen: Set) -> _Step:
        """A glob of target that reaches target itself: its own module (written inside an inline module: its top
        level; at file level: nothing new), an inline module of it, a module without its file, or one of its items"""
        if self._hidden_module(target, rest):
            return "glob:module-of-T-without-file(%s)" % written
        if not rest:
            return (yield self._top_level_brings(target, name, seen)) if inside else ""
        inline = self._modules.get(target, (set(), set()))[1]
        if rest[0] in inline:
            return (yield self._inline_brings(target, name, "::".join(rest), seen))
        return (yield self._own_item(target, rest[0], written, seen))

    def _top_level_brings(self, target: str, name: str, seen: Set) -> _Step:
        if any(bound == name and not held and not self._outside(target, number, segments)
               for bound, held, _, number, segments in self.binds(target)):
            return "glob-of-T's-top-level:named-use-binds"
        return (yield self._supplies(target, name, seen))

    def _inline_brings(self, target: str, name: str, inner: str, seen: Set) -> _Step:
        """An inline module of target globbed: its named uses and every glob written inside it (pub or not: the glob
        that reads it may sit inside it)"""
        if any(bound == name and held == inner and not self._outside(target, number, segments)
               for bound, held, _, number, segments in self.binds(target)):
            return "glob-of-T's-inline-module:named-use-binds"
        key = (target, "T", inner, name)
        if key in seen:
            return ""
        seen.add(key)
        for glob, internal, files, settled, _, written, held, _ in self.paths(target):
            if not glob or held != inner:
                continue
            if not internal:
                reason = self._external_glob(target, written)
                if reason:
                    return reason
                continue
            if not files:
                return "glob:reaches-nothing(%s)" % written
            for reached in files:
                rest = last_rest(settled, reached)
                if reached != target:
                    reason = yield self._glob_of_file(reached, rest, name, target, written, seen)
                else:
                    reason = yield self._own_glob(target, name, own_rest(rest, written), True, written, seen)
                if reason:
                    return reason
        return ""

    def _own_item(self, target: str, item: str, written: str, seen: Set) -> _Step:
        """A glob of an item of target (use Kind::*;): its variants are target's own when that item is certainly
        target's own: in its top_names, bound by no file-level named use, brought by no glob of target"""
        top = self._top.get(target)
        if top is None or item not in top:
            return "glob:item-not-in-T's-top-names(%s)" % written
        if any(bound == item and not held and not self._outside(target, number, segments)
               for bound, held, _, number, segments in self.binds(target)):
            return "glob:item-bound-by-a-use(%s)" % written
        return (yield self._supplies(target, item, seen))

    def _glob_of_file(self, reached: str, rest, name: str, viewer: str, written: str, seen: Set) -> _Step:
        """Why a glob written in viewer that reaches another file (with rest after its module) may bring name"""
        wide = False  # an inline module of that file globbed: every scope of the file is read
        if rest is None or rest:
            if not (rest and rest[0] in self._modules.get(reached, (set(), set()))[1]):
                return "glob:item-of-a-file(%s)" % written  # the variants of an enum, which the scan does not record
            wide = True
        if reached == self._asked and not wide:
            return ""  # the chain of globs is back at the target itself: nothing it does not hold already
        if self._is_twin(reached):
            return "glob:module-declared-twice(%s)" % written
        if self._beside_undeclared(reached):
            return "glob:module-beside-an-undeclared-file(%s)" % written
        key = (reached, wide, name)
        if key in seen:
            return ""
        seen.add(key)
        return (yield self._module_supplies(reached, name, viewer, wide, seen))

    def _is_twin(self, module_file: str) -> bool:
        """Whether the file that declares the module of module_file, or a module on the way down to it, declares that
        name twice with different files (#[cfg(unix)] #[path = "unix.rs"] mod imp; and its windows twin): the index
        holds one of the two"""
        index = self._index
        for crate_root, segments in index._locations.get(module_file, ()):
            for depth in range(1, len(segments) + 1):
                parent = index._deepest(crate_root, segments[:depth - 1], 0)
                if parent is not None and segments[depth - 1] in self._twins.get(parent[0], ()):
                    return True
        return False

    def _beside_undeclared(self, module_file: str) -> bool:
        """Whether the crate tree of module_file holds an undeclared .rs file other than module_file"""
        index = self._index
        for crate_root, segments in index._locations.get(module_file, ()):
            if segments and index._deepest(crate_root, segments[:-1], 0) is not None and \
                    self._undeclared.get(crate_root, set()) - {module_file}:
                return True
        return False

    def _module_supplies(self, module: str, name: str, viewer: str, wide: bool, seen: Set) -> _Step:
        """Why the module of another file may give name to a glob written in viewer ("" when it cannot)"""
        if self._top.get(module) is None:
            return "globbed-module-unknown(%s)" % module
        if name in self._any.get(module, ()) or name in self._index._declared.get(module, ()):
            return "globbed-module-names(%s)" % module
        inside = viewer == module or self._index.holds_ancestor(viewer, module)
        if any(bound == name and (wide or (not scope and (public or inside)))
               and not self._outside(module, number, segments)
               for bound, scope, public, number, segments in self.binds(module)):
            return "globbed-module-use-binds(%s)" % module
        if name in self._extern.get(module, ()) or name in self._index._exported_at.get(module, ()):
            return "globbed-module-binds(%s)" % module
        if module in self._item_macros:
            return "globbed-module-item-macro(%s)" % module
        return (yield self._module_globs(module, name, viewer, inside, wide, seen))

    def _module_globs(self, module: str, name: str, viewer: str, inside: bool, wide: bool, seen: Set) -> _Step:
        """The globs a module passes on to viewer: its file-level globs that are pub, or all of them when viewer is
        the module or lies inside it; every glob when wide"""
        public = self._public.get(module, set())
        for glob, internal, files, settled, _, written, scope, number in self.paths(module):
            if not glob or (not wide and (scope or not (number in public or inside))):
                continue
            if not internal:
                reason = self._external_glob(module, written)
                if reason:
                    return reason
                continue
            if not files:
                return "glob:reaches-nothing(%s)" % written
            for reached in files:
                rest = last_rest(settled, reached)
                if reached != module:
                    reason = yield self._glob_of_file(reached, rest, name, module, written, seen)
                elif not own_rest(rest, written):
                    continue  # the module itself
                elif own_rest(rest, written)[0] not in self._modules.get(module, (set(), set()))[1]:
                    return "glob:item-of-a-file(%s)" % written
                elif (module, True, name) in seen:
                    continue
                else:
                    seen.add((module, True, name))
                    reason = yield self._module_supplies(module, name, viewer, True, seen)
                if reason:
                    return reason
        return ""
