"""
Swift index links - the import directives as the scan entries record them (parse_import), the links a file makes to
the types and functions it uses (SwiftLink), and the part of the module index that resolves them: the tables built
from the scan entries, the links, and locate

Moved unchanged out of swift_packages, which re-exports every name; the methods are a mixin of
swift_index.SwiftModuleIndex (_IndexLinks). It imports only swift_package_files from Headrace.
"""
import posixpath
from typing import Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Set, Tuple

from .swift_package_files import _is_swift_source


def _normalize(path: str) -> str:
    return posixpath.normpath(str(path).replace("\\", "/"))


# The kinds of a declaration import (struct:M.T and the like) that link to the files declaring a type, and the kind
# that links to the files declaring a free function; var:M.x and let:M.x link to nothing
_TYPE_IMPORT_KINDS = frozenset({"struct", "class", "enum", "protocol", "typealias"})
_FUNCTION_IMPORT_KIND = "func"
_DECLARATION_IMPORT_KINDS = _TYPE_IMPORT_KINDS | {_FUNCTION_IMPORT_KIND, "var", "let"}
# The access levels of a top-level type that no other file can see (it attracts no link, O-3)
_FILE_SCOPED = frozenset({"private", "fileprivate"})


class SwiftImport(NamedTuple):
    """An import as the scan entry records it, read: kind (module for M and M.Sub, testable, exported, or a
    declaration kind such as struct), module (the first segment of the path) and name (the declared name of a
    declaration import, the last segment; "" otherwise)"""
    kind: str
    module: str
    name: str


def parse_import(text: str) -> SwiftImport:
    """The parts of an import as the scan entry records it: M, M.Sub, testable:M, exported:M, struct:M.T and the other
    declaration kinds"""
    text = str(text)
    kind, separator, rest = text.partition(":")
    if not separator:
        kind, rest = "module", text
    elif kind not in ("testable", "exported") and kind not in _DECLARATION_IMPORT_KINDS:
        kind, rest = "module", text
    module = rest.split(".", 1)[0]
    name = rest.rpartition(".")[2] if kind in _DECLARATION_IMPORT_KINDS and "." in rest else ""
    return SwiftImport(kind, module, name)


class SwiftLink(NamedTuple):
    """A type (or, for import func, a function) a file links to and the files it resolves to: source is the import
    that gives it (as the scan entry records it), None for an implicit link within the file's own module; module is
    the module key of the files"""
    source: Optional[str]
    name: str
    module: str
    targets: Tuple[str, ...]


# The access levels of a top-level type another module reaches through a plain import (B-2), and package
_PUBLIC = frozenset({"open", "public"})
_PACKAGE = "package"


def _type_items(entry: Dict) -> List[Tuple[str, str]]:
    """(name, access) of the top-level types of a scan entry that other files can see (top_level_types as [name,
    access], a bare name read as internal; private and fileprivate ones left out), each (name, access) once"""
    found = []
    for item in entry.get("top_level_types") or ():
        if isinstance(item, (list, tuple)) and item:
            access = str(item[1]) if len(item) > 1 else "internal"
            if access in _FILE_SCOPED:
                continue
            found.append((str(item[0]), access))
        elif isinstance(item, str):
            found.append((item, "internal"))
    return list(dict.fromkeys(found))


def _declared_names(entry: Dict) -> Set[str]:
    """The names of every top-level type a scan entry declares, private and fileprivate ones included"""
    found: Set[str] = set()
    for item in entry.get("top_level_types") or ():
        if isinstance(item, (list, tuple)) and item:
            found.add(str(item[0]))
        elif isinstance(item, str):
            found.add(item)
    return found


# The tables of the types a link may reach: every non-private type (the file's own module, @testable import), the
# open and public ones (a plain import), and those plus the package ones (a plain import within one manifest)
_ALL, _PUBLIC_ONLY, _WITH_PACKAGE = "all", "public", "package"


class _IndexLinks:
    """The entries and links of SwiftModuleIndex (a mixin, see its docstring): the tables built from the scan
    entries, the links of each file, and the files an import or a name resolves to"""

    # ---------- resolution ----------

    def _index_entries(self, entries: Iterable, imports: Optional[Dict[str, Iterable[str]]]) -> None:
        """The tables resolution reads, from the scan entries of the .swift files"""
        self._entries: Dict[str, Dict] = {}
        self._imports: Dict[str, List[str]] = {}
        self._file_owner: Dict[str, str] = {}
        self._tests: Set[str] = set()
        # Table (_ALL, _PUBLIC_ONLY, _WITH_PACKAGE) -> module key -> type name -> the files declaring it (by path);
        # and the free functions likewise
        self._tables: Dict[str, Dict[str, Dict[str, List[str]]]] = {_ALL: {}, _PUBLIC_ONLY: {}, _WITH_PACKAGE: {}}
        self._types = self._tables[_ALL]
        self._functions: Dict[str, Dict[str, List[str]]] = {}
        # Module name -> the test modules whose files @testable import it (tested_by)
        self._testable: Dict[str, Set[str]] = {}
        # Module key -> the module names its files @_exported import
        self._exports: Dict[str, Set[str]] = {}
        self._links: Dict[str, List[SwiftLink]] = {}
        # Table level -> type name -> [(module key, the files declaring it)]: the declarations of every module by name,
        # built once on the first import through re-exports (R2R-3)
        self._declarers: Optional[Dict[str, Dict[str, List[Tuple[str, List[str]]]]]] = None
        # Follow-up item 12 as decided: table level -> module key -> name -> the files of a target declaring an open,
        # public or package free function of that name, from the entries' declared_members; name -> the modules
        # declaring a free function of that name, and name -> those declaring it in any other kind (extension member,
        # method, enum case), whatever the access
        self._member_tables: Dict[str, Dict[str, Dict[str, Dict[str, List[str]]]]] = {
            "func": {_ALL: {}, _PUBLIC_ONLY: {}, _WITH_PACKAGE: {}}}
        self._function_owners: Dict[str, Set[str]] = {}
        self._other_owners: Dict[str, Set[str]] = {}
        given = {_normalize(key): [str(item) for item in value or ()] for key, value in (imports or {}).items()}
        for entry in entries or ():
            if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                continue
            path = _normalize(entry["path"])
            if not _is_swift_source(path):
                continue
            self._entries[path] = entry
            self._imports[path] = given[path] if path in given else \
                [str(item) for item in entry.get("imports") or ()]
        self._index_paths()

    def _index_paths(self) -> None:
        """The tables of each indexed file, in path order: its module, whether it is a test, the types and free
        functions it declares by visibility, its members, and its @testable and @_exported imports
        (_index_entries)"""
        for path in sorted(self._entries):
            entry = self._entries[path]
            key = self._file_owner[path] = self.owner(path)
            if self.is_test(path):
                self._tests.add(path)
            for name, access in _type_items(entry):
                levels = (_ALL, _PUBLIC_ONLY, _WITH_PACKAGE) if access in _PUBLIC else \
                    (_ALL, _WITH_PACKAGE) if access == _PACKAGE else (_ALL,)
                for level in levels:
                    files = self._tables[level].setdefault(key, {}).setdefault(name, [])
                    if not files or files[-1] != path:
                        files.append(path)
            for name in dict.fromkeys(str(name) for name in entry.get("top_level_functions") or ()):
                self._functions.setdefault(key, {}).setdefault(name, []).append(path)
            self._index_members(key, path, entry.get("declared_members"))
            for item in self._imports[path]:
                if item.startswith("testable:") and key in self.test_modules:
                    self._testable.setdefault(item[len("testable:"):].split(".", 1)[0], set()).add(key)
                elif item.startswith("exported:") and key in self.target_records:
                    self._exports.setdefault(key, set()).add(item[len("exported:"):].split(".", 1)[0])

    def _index_members(self, key: str, path: str, declared) -> None:
        """Enter the declared_members of a file of module key: a free function makes key a function declarer of its
        name, every other record (an extension member, a method, an enum case by the name after the last dot) a
        declarer in another kind; an open or public free function of a target (of a manifest or of an Xcode project
        file) enters the link tables at every level, a package one where package access holds. Folder modules enter
        no link table: they are own only through a type the file reaches (B-3)"""
        target = key in self._named
        for item in declared or ():
            if not isinstance(item, (list, tuple)) or len(item) < 3:
                continue
            name, access, kind = str(item[0]), str(item[1]), str(item[2])
            if kind == "case":
                name = name.rpartition(".")[2]
            (self._function_owners if kind == "func" else self._other_owners).setdefault(name, set()).add(key)
            if not target or kind != "func":
                continue
            levels = (_ALL, _PUBLIC_ONLY, _WITH_PACKAGE) if access in _PUBLIC else \
                (_ALL, _WITH_PACKAGE) if access == _PACKAGE else ()
            for level in levels:
                files = self._member_tables[kind][level].setdefault(key, {}).setdefault(name, [])
                if not files or files[-1] != path:
                    files.append(path)

    def _sole_declarer(self, name: str, visible: FrozenSet[str]) -> Optional[str]:
        """The one module among the visible ones that declares a free function named name, when no other visible module
        does and no visible module declares the name in another kind (an extension member, a method, an enum case);
        None otherwise. Each test takes the fewer of the declarers and the visible modules"""
        found = None
        owners = self._function_owners.get(name) or set()
        for module in (owners if len(owners) <= len(visible) else visible):
            if module in visible and module in owners:
                if found is not None:
                    return None
                found = module
        others = self._other_owners.get(name)
        if found is None or not others:
            return found
        if any(module in visible and module in others
               for module in (others if len(others) <= len(visible) else visible)):
            return None
        return found

    def _module_named(self, name: str, visible: FrozenSet[str]) -> Optional[str]:
        """The module key named name among the visible ones (a target first, then a folder module; the first in key
        order when two are)"""
        for key in self._by_name.get(name, ()):
            if key in visible:
                return key
        return None

    def _level(self, key: str, module: str) -> str:
        """The table a plain import of module from module key reaches (B-2): package types too when the two are
        targets of one manifest"""
        if key in self.target_records and module in self.target_records and \
                key.rpartition("/")[0] == module.rpartition("/")[0]:
            return _WITH_PACKAGE
        return _PUBLIC_ONLY

    def links(self, importer: str, imports: Optional[Iterable[str]] = None, names: Optional[Iterable[str]] = None,
              qualified: Optional[Iterable] = None, declared: Optional[Iterable[str]] = None,
              calls: Optional[Iterable[str]] = None, functions: Optional[Iterable[str]] = None,
              implicit: Optional[Iterable[str]] = None, own: Optional[Iterable[str]] = None) -> List[SwiftLink]:
        """The links of a file (see the class docstring), from its scan entry, or, when any of imports (as the entry
        records them), names (the referenced names; None for a file above the bound) and qualified (the [qualifier,
        name] pairs) is given, from those facts (a file being written; declared: the names of the types it declares,
        for the qualifier rule; calls, functions and implicit: its member_calls, function_calls and implicit_members,
        of which only the bare calls (functions) link an import, to the free functions of the module and its
        re-exports, follow-up items 12 and 16; own: the names of its declared_members, which never link)"""
        importer = _normalize(importer)
        if imports is None and names is None and qualified is None and calls is None and functions is None \
                and implicit is None:
            known = self._links.get(importer)
            if known is not None:
                return known
            entry = self._entries.get(importer)
            if entry is None:
                return []
            found = self._resolve(importer, self._imports.get(importer, []), entry.get("referenced_names"),
                                  entry.get("qualified_references"), _declared_names(entry),
                                  {"extension": entry.get("member_calls"), "func": entry.get("function_calls"),
                                   "case": entry.get("implicit_members")})
            self._links[importer] = found
            return found
        return self._resolve(importer, [str(item) for item in imports or ()],
                             None if names is None else list(names), qualified or (),
                             set(str(name) for name in declared or ()),
                             {"extension": calls, "func": functions, "case": implicit}, own)

    def _resolve(self, importer: str, imports: List[str], names, qualified, declared: Set[str],
                 members: Optional[Dict[str, Optional[Iterable[str]]]] = None,
                 own: Optional[Iterable[str]] = None) -> List[SwiftLink]:
        if names is None:
            return []
        key = self._file_owner.get(importer) or self.owner(importer)
        tests = importer in self._tests if importer in self._entries else self.is_test(importer)
        visible = self.visible_modules(key)
        own_types = self._types.get(key) or {}
        wanted = set(str(name) for name in names)
        for pair in qualified or ():
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                qualifier, name = str(pair[0]), str(pair[1])
                if qualifier in declared:
                    continue  # the file's own type (RR-6)
                if qualifier in own_types or self._module_named(qualifier, visible) is not None:
                    wanted.update((qualifier, name))

        candidates = None
        by_declarer: Optional[Dict[str, List[Tuple[str, str]]]] = None

        def files(table: Dict[str, List[str]], name: str) -> Tuple[str, ...]:
            return tuple(path for path in table.get(name, ()) if path != importer and (tests or path not in self._tests))

        def lookup(source: Optional[str], module: str, level: str) -> List[SwiftLink]:
            """The links to the types of a module the file references, testing the smaller side against the other"""
            table = self._tables[level].get(module)
            if not table or not wanted:
                return []
            hits = [name for name in wanted if name in table] if len(wanted) <= len(table) \
                else [name for name in table if name in wanted]
            linked = []
            for name in sorted(hits):
                targets = files(table, name)
                if targets:
                    linked.append(SwiftLink(source, name, module, targets))
            return linked

        found = lookup(None, key, _ALL)
        self._import_links(imports, key, visible, wanted, members, own, files, lookup, found, candidates, by_declarer)
        return found

    def _import_links(self, imports: List[str], key: str, visible: FrozenSet[str], wanted: Set, members, own,
                      files, lookup, found: List[SwiftLink], candidates, by_declarer) -> None:
        """The links each import of a file makes (_resolve, given its files and lookup): a declaration import to the
        files declaring the name, a module import to the referenced types and members of the module and of the
        modules it re-exports; appended to found"""
        for text in dict.fromkeys(imports):
            parsed = parse_import(text)
            module = self._module_named(parsed.module, visible)
            if module is None or module == key:
                continue
            if parsed.kind in _DECLARATION_IMPORT_KINDS:
                table = self._tables[self._level(key, module)].get(module) if parsed.kind in _TYPE_IMPORT_KINDS else \
                    self._functions.get(module) if parsed.kind == _FUNCTION_IMPORT_KIND else None
                targets = files(table, parsed.name) if table and parsed.name else ()
                if targets:
                    found.append(SwiftLink(text, parsed.name, module, targets))
                continue
            level = _ALL if parsed.kind == "testable" else self._level(key, module)
            found.extend(lookup(text, module, level))
            closure = self._reexported(module)
            if members:
                if by_declarer is None:
                    by_declarer = self._member_names(key, visible, members, own)
                if by_declarer:
                    found.extend(self._member_links(text, key, module, level, closure, by_declarer, files))
            if not closure:
                continue
            # The types of the re-exported modules: each referenced name looked up once among the declarations by
            # name (R2R-3), trying the fewer of its declarers and the modules of the closure (R3-2), so the cost is
            # neither the size of the closure nor the number of modules declaring the name
            if candidates is None:
                candidates = self._declared_candidates(wanted)
            hits = []
            for level in (_PUBLIC_ONLY, _WITH_PACKAGE):
                tables = self._tables[level]
                for name, declarers in candidates[level]:
                    if len(declarers) > len(closure):
                        declarers = [(other, tables[other][name]) for other in closure
                                     if name in (tables.get(other) or ())]
                    for other, declared_in in declarers:
                        if other in closure and other != module and other != key and self._level(key, other) == level:
                            targets = files({name: declared_in}, name)
                            if targets:
                                hits.append((other, name, targets))
            found.extend(SwiftLink(text, name, other, targets) for other, name, targets in sorted(hits))

    def _member_names(self, key: str, visible: FrozenSet[str], members: Dict[str, Optional[Iterable[str]]],
                      own: Optional[Iterable[str]]) -> Dict[str, List[Tuple[str, str]]]:
        """The names a file of module key calls bare (members["func"]: its function_calls; its member_calls and
        implicit_members link nothing), grouped by the one visible module that declares a free function of that name
        and no other kind of it (_sole_declarer), names that module key or the file itself (own) declares left out:
        module key -> [(kind, name)]"""
        skipped = set(str(name) for name in own or ())
        sole: Dict[str, Optional[str]] = {}
        grouped: Dict[str, List[Tuple[str, str]]] = {}
        for kind in ("func",):
            for name in sorted(set(str(name) for name in members.get(kind) or ())):
                if name in skipped:
                    continue
                if name not in sole:
                    sole[name] = self._sole_declarer(name, visible)
                module = sole[name]
                if module is not None and module != key:
                    grouped.setdefault(module, []).append((kind, name))
        return grouped

    def _member_links(self, source: str, key: str, module: str, level: str, closure: FrozenSet[str],
                      by_declarer: Dict[str, List[Tuple[str, str]]], files) -> List[SwiftLink]:
        """The links of one import (source) of module key to the files of module (at level) and of the modules it
        re-exports (closure: at the level each is reached, never the testable one) declaring a free function that the
        file calls bare and that only that module declares among the visible ones (by_declarer, see _member_names;
        follow-up item 12); the fewer of the reached modules and the declarers is tried"""
        reached = {module} | closure
        hits = []
        for other in (reached if len(reached) <= len(by_declarer) else by_declarer):
            if other not in reached or other not in by_declarer or other == key:
                continue
            at = level if other == module else self._level(key, other)
            for kind, name in by_declarer[other]:
                table = self._member_tables[kind][at].get(other)
                targets = files(table, name) if table and name in table else ()
                if targets:
                    hits.append((0 if other == module else 1, other, name, targets))
        return [SwiftLink(source, name, other, targets) for _, other, name, targets in sorted(hits)]

    def _declared_candidates(self, wanted: Set[str]) -> Dict[str, List[Tuple[str, List[Tuple[str, List[str]]]]]]:
        """Per table level (_PUBLIC_ONLY, _WITH_PACKAGE), the referenced names some module declares at that level,
        each with its [(module key, files)]; the declarations by name are built once per index"""
        if self._declarers is None:
            self._declarers = {}
            for level in (_PUBLIC_ONLY, _WITH_PACKAGE):
                by_name: Dict[str, List[Tuple[str, List[str]]]] = {}
                for module, table in self._tables[level].items():
                    for name, declared_in in table.items():
                        by_name.setdefault(name, []).append((module, declared_in))
                self._declarers[level] = by_name
        return {level: [(name, by_name[name]) for name in sorted(wanted) if name in by_name]
                for level, by_name in self._declarers.items()}

    def targets(self, path: str, importer: str) -> List[str]:
        """The files an import of the importer (as its scan entry records it) links to, sorted"""
        path = str(path)
        return sorted({target for link in self.links(importer) if link.source == path for target in link.targets})

    def implicit_targets(self, importer: str) -> List[str]:
        """The files the importer links to through no import: the files of its own module declaring a type it
        references, sorted"""
        return sorted({target for link in self.links(importer) if link.source is None for target in link.targets})

    def unlinked_import_files(self, path: str, importer: str) -> List[str]:
        """The files an own import (as the scan entry records it) is judged by when it links to no file (RR-2: a
        module used only through extensions, enum cases, macros or property wrappers): the files of the target of
        that name the importer sees, in path order, test code only for a test importer; none for the importer's own
        module, for a module it does not see, for an external import and for a folder module (Xcode-only, app
        folder), which is own only through a linked file (B-3)"""
        importer = _normalize(importer)
        key = self.owner(importer)
        name = parse_import(path).module
        module = self._module_named(name, self.visible_modules(key))
        if module is None or module == key or not self._named_as(name, module):
            return []
        tests = importer in self._tests if importer in self._entries else self.is_test(importer)
        return [other for other in self._module_files.get(module, ())
                if other != importer and (tests or not (other in self._tests or self.is_test(other)))]

    def is_external(self, path: str, importer: str = "", links: Optional[Iterable[SwiftLink]] = None) -> bool:
        """Whether an import (as the scan entry records it; testable: and exported: may be left out) names a module
        outside the project (see the own rule in the class docstring): a target of that name holding a .swift file
        is own whatever the importer (an own module it does not see is unresolved, not external); an Xcode-only module
        or an app folder of that name is own only when the importer's links (links, else those of its scan entry;
        without an importer, always) reach one of its files through an import of that module"""
        name = parse_import(path).module
        keys = [key for key in self._by_name.get(name, ()) if key in self._with_files]
        if not keys:
            return True
        if not importer:
            return False
        named = [key for key in keys if self._named_as(name, key)]
        if named and self._reaches_package(importer, named):
            return False
        held = set(keys)
        for link in (self.links(importer) if links is None else links):
            if link.source is not None and link.module in held and parse_import(link.source).module == name:
                return False
        return True

    def _reaches_package(self, importer: str, keys: Iterable[str]) -> bool:
        """Whether one of these named modules is the importer's own (design section 6): a module it sees, or a target
        of its package or of a package its package depends on locally; an importer of no package and an Xcode target
        keep the name rule (every named module is own)"""
        package = self.package_of(importer)
        if package is None:
            return True
        reached = self.local_closure(package) | {package}
        visible = self.visible(importer)
        for key in keys:
            owner = self._package_of_key(key) if key in self.target_records else None
            if owner is None or owner in reached or key in visible:
                return True
        return False

    def locate(self, name: str, importer: str = "") -> List[str]:
        """The files an import (as the scan entry records it) names for the importer, whatever it references: the files
        of the module (a declaration import: the files declaring its name), among the modules the importer sees (every
        module without an importer), test code only for a test importer; the importer itself left out"""
        parsed = parse_import(name)
        importer = _normalize(importer) if importer else ""
        visible = self.visible(importer) if importer else self._everything
        module = self._module_named(parsed.module, visible)
        if module is None or (importer and not self._named_as(parsed.module, module) and
                              self.is_external(name, importer)):
            return []  # a folder module the importer reaches no type of is the external module of that name (B-3)
        tests = self.is_test(importer) if importer else False
        if parsed.kind in _DECLARATION_IMPORT_KINDS:
            table = self._types.get(module) if parsed.kind in _TYPE_IMPORT_KINDS else \
                self._functions.get(module) if parsed.kind == _FUNCTION_IMPORT_KIND else None
            candidates = (table or {}).get(parsed.name, [])
        else:
            candidates = [path for path, key in self.files.items() if key == module]
            candidates += [path for path, key in self._file_owner.items() if key == module and path not in self.files]
        return sorted(path for path in set(candidates)
                      if path != importer and (tests or not (path in self._tests or self.is_test(path))))
