"""
C# resolution - how the C# project index links each file's type names to the files that declare them

The mixin of CsharpProjectIndex (csharp_index) that indexes the scan entries and resolves the type names each .cs
file references by the compiler's lookup order (links, locate, is_external, resolve_using; see CsharpProjectIndex),
with the records and path helpers it shares with the project model: CsharpLink, file_namespaces and the path
normalization. Split out of csharp_projects, which re-exports every name; it imports only languages from the
package.
"""
import posixpath
from typing import Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Set, Tuple

from .languages import CSHARP_SUFFIXES


def _normalize(path: str) -> str:
    text = posixpath.normpath(str(path).replace("\\", "/"))
    return "" if text in (".", "/") else text.lstrip("/")


def _is_csharp(rel: str) -> bool:
    return rel.endswith(CSHARP_SUFFIXES) and not rel.startswith("../") and rel != ".."


class CsharpLink(NamedTuple):
    """A type name a file references and the files it resolves to: source is the using that gives it (as the scan
    entry records it, global: and static: included), or "" for the enclosing namespaces, the global namespace and
    the global usings the file's project declares elsewhere; namespace and name are the type's"""
    source: str
    namespace: str
    name: str
    targets: Tuple[str, ...]


def file_namespaces(namespace: str, types: Iterable[str]) -> List[str]:
    """The namespaces a file declares: its namespace (the first it declares) and the namespace of each of its
    top-level types (qualified names, see top_level_types), each once, in that order"""
    found = [str(namespace or "")]
    for qualified in types or ():
        found.append(str(qualified).rpartition(".")[0])
    return list(dict.fromkeys(found))


def _strip_global(path: str) -> str:
    return path[len("global:"):] if path.startswith("global:") else path


def _scopes(pairs) -> Dict[int, str]:
    """{import index: the namespace block it is written in} from [index, namespace] pairs (import_scopes)"""
    return {item[0]: str(item[1]) for item in pairs or ()
            if isinstance(item, (list, tuple)) and len(item) > 1 and isinstance(item[0], int) and item[1]}


def _read_entries(entries: Iterable, imports: Optional[Dict[str, Iterable[str]]], by_path: Dict[str, Dict],
                  imports_of: Dict[str, List[str]], scopes_of: Dict[str, Dict[int, str]],
                  enum_members: Dict[str, Dict[str, FrozenSet[str]]]) -> None:
    """The scan entries of the .cs files by path, with their imports (those given first), import scopes and enum
    members (part of _CsharpResolve._index_entries)"""
    given = {}
    for key, value in (imports or {}).items():
        given[_normalize(key)] = [str(item) for item in value or ()]
    for entry in entries or ():
        if not isinstance(entry, dict) or not entry.get("path"):
            continue
        path = _normalize(entry["path"])
        if not _is_csharp(path):
            continue
        by_path[path] = entry
        imports_of[path] = given.get(path, [str(item) for item in entry.get("imports") or ()])
        scopes_of[path] = _scopes(entry.get("import_scopes"))
        enums = {str(item[0]): frozenset(str(name) for name in item[1] or ())
                 for item in entry.get("enum_members") or ()
                 if isinstance(item, (list, tuple)) and len(item) > 1 and isinstance(item[1], (list, tuple))}
        if enums:
            enum_members[path] = enums


def _alias_targets(aliases, remaining: Set[str]) -> Set[str]:
    """The targets of a file's aliases; an alias name is no type name to look up, so it leaves remaining (part of
    _CsharpResolve._resolve)"""
    alias_paths = set()
    for pair in aliases or ():
        if isinstance(pair, (list, tuple)) and len(pair) >= 2:
            alias_paths.add(_strip_global(str(pair[0])))
            remaining.discard(str(pair[1]))
    return alias_paths


def _ordered_usings(own: List[Tuple[str, str]], typed: List[str], written: Set[str],
                    alias_paths: Set[str]) -> List[Tuple[str, str, str]]:
    """The usings to resolve as (source, as written, as resolved): the file's own, then the project's global usings
    naming a type or no namespace declared here that the file does not write, aliases and using static first (part
    of _CsharpResolve._resolve)"""
    ordered = [(using, _strip_global(using), path) for using, path in own] + \
        [("", using, using) for using in typed if using not in written]
    ordered.sort(key=lambda item: not (item[1].startswith("static:") or item[1] in alias_paths))
    return ordered


def _global_links(remaining: Set[str], merged: Dict[str, List[str]], written: Set[str],
                  types: Dict[str, Dict[str, List[str]]], can_see, found: List[CsharpLink]) -> None:
    """The links of the remaining names through the project's global usings of namespaces (merged), except those
    the file writes itself, appended to found (part of _CsharpResolve._resolve)"""
    hits = [name for name in remaining if name in merged] if len(remaining) <= len(merged) \
        else [name for name in merged if name in remaining]
    for name in sorted(hits):
        for namespace in merged[name]:
            if namespace in written:
                continue
            files = tuple(path for path in types[namespace][name] if can_see(path))
            if files:
                found.append(CsharpLink("", namespace, name, files))


def _link_names(types: Dict, source: str, namespace: str, remaining: Set[str], can_see, found: List[CsharpLink]
                ) -> Set[str]:
    """Link the remaining names namespace declares (in types, visible by can_see), appending to found; the names
    linked (part of _CsharpResolve._resolve)"""
    table = types.get(namespace)
    if not table or not remaining:
        return set()
    hits = [name for name in remaining if name in table] if len(remaining) <= len(table) \
        else [name for name in table if name in remaining]
    linked = set()
    for name in sorted(hits):
        files = tuple(path for path in table[name] if can_see(path))
        if files:
            found.append(CsharpLink(source, namespace, name, files))
            linked.add(name)
    return linked


class _CsharpResolve:
    """The resolution half of CsharpProjectIndex (csharp_index): the index of the scan entries, the links of each
    file's type names, and the own-or-external rule of a using"""

    def _index_entries(self, entries: Iterable, imports: Optional[Dict[str, Iterable[str]]]) -> None:
        """The tables resolution reads, from the scan entries of the .cs files"""
        self._entries: Dict[str, Dict] = {}
        self._imports: Dict[str, List[str]] = {}
        # File -> import index -> the namespace block a using is written in (import_scopes)
        self._scopes: Dict[str, Dict[int, str]] = {}
        self._file_owner: Dict[str, str] = {}
        self._tests: Set[str] = set()
        # Namespace -> type name -> the files declaring it (sorted by path)
        self._types: Dict[str, Dict[str, List[str]]] = {}
        # Namespace -> project -> whether a file of the project that is not test code declares it exactly
        self._exact: Dict[str, Dict[str, bool]] = {}
        # Project -> the global usings of its files and of its Using items (without global:)
        self._project_usings: Dict[str, List[str]] = {}
        self._links: Dict[str, List[CsharpLink]] = {}
        # Namespace -> the files declaring it (sorted by path)
        self._namespace_files: Dict[str, List[str]] = {}
        # File -> the qualified name of each enum it declares -> its member names (enum_members)
        self._enum_members: Dict[str, Dict[str, FrozenSet[str]]] = {}
        _read_entries(entries, imports, self._entries, self._imports, self._scopes, self._enum_members)
        for directory, project in self.projects.items():
            self._project_usings[directory] = [str(using) for using in project.get("global_usings") or ()
                                               if isinstance(using, str)]
        for path in sorted(self._entries):
            entry = self._entries[path]
            owner = self._file_owner[path] = self.owner(path)
            main = not self.is_test(path)
            if not main:
                self._tests.add(path)
            types = self._entry_types(entry)
            # Each entry is visited once, so a name listed once per entry lists the file once (the classes of an
            # entry without top_level_types repeat a name declared in both branches of an #if)
            for namespace, name in dict.fromkeys(types):
                self._types.setdefault(namespace, {}).setdefault(name, []).append(path)
            declared = file_namespaces(entry.get("namespace") or "", [f"{ns}.{name}" if ns else name
                                                                     for ns, name in types])
            for namespace in declared:
                self._namespace_files.setdefault(namespace, []).append(path)
                self._note(self._exact, namespace, owner, main)
            usings = self._project_usings.setdefault(owner, [])
            for using in self._imports[path]:
                if using.startswith("global:"):
                    usings.append(using[len("global:"):])
        for owner, usings in self._project_usings.items():
            self._project_usings[owner] = list(dict.fromkeys(usings))
        # Project -> (type name -> the namespaces of its global usings declaring it, the global usings naming a type
        # or no namespace declared here), joined once per project (see _project_tables)
        self._tables: Dict[str, Tuple[Dict[str, List[str]], List[str]]] = {}

    @staticmethod
    def _note(table: Dict[str, Dict[str, bool]], namespace: str, owner: str, main: bool) -> None:
        held = table.setdefault(namespace, {})
        held[owner] = held.get(owner, False) or main

    @staticmethod
    def _entry_types(entry: Dict) -> List[Tuple[str, str]]:
        """(namespace, name) of the types a scan entry declares at namespace level: its top_level_types, or, for an
        entry without them, its classes in its namespace"""
        qualified = entry.get("top_level_types")
        if qualified is None:
            namespace = str(entry.get("namespace") or "")
            return [(namespace, str(name)) for name in entry.get("classes") or ()]
        found = []
        for item in qualified:
            namespace, _, name = str(item).rpartition(".")
            found.append((namespace, name))
        return found

    def _declared(self, table: Dict[str, Dict[str, bool]], namespace: str, visible: FrozenSet[str],
                  tests: bool) -> bool:
        return any(project in visible and (tests or main) for project, main in (table.get(namespace) or {}).items())

    @staticmethod
    def _enclosing(namespaces: Iterable[str]) -> List[str]:
        """The namespaces enclosing a file, innermost first, then the global namespace"""
        levels = []
        for namespace in namespaces or ():
            namespace = str(namespace)
            while namespace:
                levels.append(namespace)
                namespace = namespace.rpartition(".")[0]
        ordered = sorted(dict.fromkeys(levels), key=lambda name: -name.count("."))
        return ordered + [""]

    def _type_files(self, qualified: str, can_see, static: bool = False) -> Tuple[str, str, List[str]]:
        """(namespace, name, files) of the type a qualified name A.B.C names: type C of A.B, else type B of A (which
        holds a nested C), and for a using static (static) further outward, type A of the global namespace (which
        holds B holding C); empty files when none is declared by a file the importer sees"""
        namespace, _, name = qualified.rpartition(".")
        files = [path for path in self._types.get(namespace, {}).get(name, ()) if can_see(path)]
        levels = qualified.count(".") if static else 1
        while not files and namespace and levels > 0:
            namespace, _, name = namespace.rpartition(".")
            files = [path for path in self._types.get(namespace, {}).get(name, ()) if can_see(path)]
            levels -= 1
        return namespace, name, files

    def links(self, importer: str, namespaces: Optional[Iterable[str]] = None,
              usings: Optional[Iterable[str]] = None, names: Optional[Iterable[str]] = None,
              aliases: Optional[Iterable] = None, scopes: Optional[Iterable] = None) -> List[CsharpLink]:
        """The links of a file (see the class docstring), from its scan entry, or, when any of namespaces (the
        namespaces it declares), usings (as the entry records them), names (the referenced names; None for a file
        above the bound), aliases ([path, alias] pairs) and scopes ([index in usings, the namespace block it is
        written in] pairs, as import_scopes) is given, from those facts (a file being written)"""
        importer = _normalize(importer)
        if namespaces is None and usings is None and names is None and aliases is None and scopes is None:
            known = self._links.get(importer)
            if known is not None:
                return known
            entry = self._entries.get(importer)
            if entry is None:
                return []
            found = self._resolve(importer, file_namespaces(entry.get("namespace") or "",
                                                            [f"{ns}.{name}" if ns else name
                                                             for ns, name in self._entry_types(entry)]),
                                  self._imports.get(importer, []), entry.get("referenced_names"),
                                  entry.get("use_aliases") or (), self._scopes.get(importer, {}))
            self._links[importer] = found
            return found
        return self._resolve(importer, list(namespaces or ()), [str(using) for using in usings or ()],
                             None if names is None else list(names), aliases or (), _scopes(scopes))

    def _resolve(self, importer: str, namespaces: List[str], usings: List[str], names, aliases,
                 scopes: Dict[int, str]) -> List[CsharpLink]:
        if names is None:
            return []
        owner = self.owner(importer)
        tests = self.is_test(importer) if importer not in self._entries else importer in self._tests
        visible = self.visible_projects(owner)

        def can_see(path: str) -> bool:
            return path != importer and self._file_owner.get(path, "") in visible and (tests or path not in self._tests)

        found: List[CsharpLink] = []
        referenced = set(str(name) for name in names)
        remaining = set(referenced)

        for namespace in self._enclosing(namespaces):
            remaining -= _link_names(self._types, "", namespace, remaining, can_see, found)
        alias_paths = _alias_targets(aliases, remaining)
        own = self._own_usings(importer, usings, scopes, alias_paths, visible, tests)
        # The project's global usings the file writes itself give their links as its own usings
        written = {_strip_global(using) for using, _ in own}
        merged, typed = self._project_tables(owner)
        # An alias before a namespace using: the aliases (and using static) first, whatever their order
        ordered = _ordered_usings(own, typed, written, alias_paths)
        for source, as_written, path in ordered:
            static = path.startswith("static:")
            target = path[len("static:"):] if static else path
            if not target:
                continue
            if static or as_written in alias_paths or not self._types.get(target):
                namespace, name, files = self._type_files(target, can_see, static)
                if files and static and not source and target.rpartition(".")[2] not in referenced \
                        and name not in referenced and not self._uses_member(target, files, referenced):
                    # A project-wide using static links a file that names the type, or a member of the enum it
                    # names, only (a bare member of any other type gives no edge); a project-wide alias keeps its
                    # link (the model records the target, not the alias)
                    continue
                if files:
                    found.append(CsharpLink(source, namespace, name, tuple(files)))
                    continue
                if static or source == "":
                    continue
            _link_names(self._types, source, target, remaining, can_see, found)
        # The project's global usings of namespaces, through the table joined once per project: the file's referenced
        # names cost one lookup each, whatever the number of global usings
        _global_links(remaining, merged, written, self._types, can_see, found)
        return found

    def _own_usings(self, importer: str, usings: List[str], scopes: Dict[int, str], alias_paths: Set[str],
                    visible: FrozenSet[str], tests: bool) -> List[Tuple[str, str]]:
        """Each using as written (the source of its links) and as resolved, once each: a using inside a namespace block
        is tried from the enclosing namespaces outward (_scoped; part of _resolve)"""
        return list(dict.fromkeys(
            (using, self._scoped(_strip_global(using), scopes.get(number, ""), alias_paths, importer, visible, tests))
            for number, using in enumerate(usings)))

    def _uses_member(self, target: str, files: Iterable[str], referenced: Set[str]) -> bool:
        """Whether one of files declares the enum target names (its qualified name) with a member among the
        referenced names"""
        for path in files:
            members = self._enum_members.get(path, {}).get(target)
            if members and not members.isdisjoint(referenced):
                return True
        return False

    def _project_tables(self, owner: str) -> Tuple[Dict[str, List[str]], List[str]]:
        """(type name -> the namespaces among the project's global usings that declare it, the project's global
        usings that are static or name no namespace declared in the project's view, which name a type), joined once
        per project"""
        known = self._tables.get(owner)
        if known is not None:
            return known
        merged: Dict[str, List[str]] = {}
        typed: List[str] = []
        for using in self._project_usings.get(owner, ()):
            table = None if using.startswith("static:") else self._types.get(using)
            if not table:
                typed.append(using)
                continue
            for name in table:
                merged.setdefault(name, []).append(using)
        known = self._tables[owner] = (merged, typed)
        return known

    def locate(self, name: str, importer: str = "") -> List[str]:
        """The files a qualified name (a using as the scan entry records it, or a type name) names for the importer,
        whatever it references: the files of the type it names (as for the links; a using static through every
        holding level), else the files declaring it as a namespace, those the importer sees; the importer itself left
        out"""
        importer = _normalize(importer)
        text = _strip_global(str(name))
        static = text.startswith("static:")
        if static:
            text = text[len("static:"):]
        if not text:
            return []
        tests = self.is_test(importer)
        visible = self.visible(importer)

        def can_see(path: str) -> bool:
            return path != importer and self._file_owner.get(path, "") in visible and (tests or path not in self._tests)

        files = self._type_files(text, can_see, static)[2]
        return files or [path for path in self._namespace_files.get(text, ()) if can_see(path)]

    def targets(self, path: str, importer: str) -> List[str]:
        """The project files a using of the importer (as its scan entry records it) links to, sorted"""
        path = str(path)
        return sorted({target for link in self.links(importer) if link.source == path for target in link.targets})

    def implicit_targets(self, importer: str) -> List[str]:
        """The project files the importer links to through no using of its own: the enclosing namespaces, the global
        namespace and its project's global usings declared elsewhere, sorted"""
        return sorted({target for link in self.links(importer) if not link.source for target in link.targets})

    def is_external(self, path: str, importer: str = "", aliases: Optional[Iterable] = None,
                    scope: Optional[str] = None) -> bool:
        """Whether a using of the importer (as the scan entry records it) lies outside the project (see the class
        docstring), judged in its resolved form (resolve_using); aliases are the [path, alias] pairs of the
        importer's content (a file being written), by default its scan entry's use_aliases; scope the namespace block
        the using is written in, by default the one its scan entry records for the first using of that text"""
        importer = _normalize(importer)
        alias_paths = self._alias_paths(importer, aliases)
        visible, tests = self.visible(importer), self.is_test(importer)
        text = _strip_global(str(path))
        written = text[len("static:"):] if text.startswith("static:") else text
        text = self._scoped(text, self._scope_of(importer, str(path)) if scope is None else scope, alias_paths,
                            importer, visible, tests)
        static = text.startswith("static:")
        if static:
            text = text[len("static:"):]
        if not text:
            return True
        return not self._own(text, static or written in alias_paths, importer, visible, tests, static)

    def resolve_using(self, path: str, importer: str = "", scope: Optional[str] = None,
                      aliases: Optional[Iterable] = None) -> str:
        """A using of the importer (as the scan entry records it) in its resolved form: for a using written inside a
        namespace block (scope, by default from the scan entry as for is_external), the first of
        <enclosing namespace>.<name>, from the innermost enclosing namespace outward, that is the project's own for the
        importer, else the using as written (static: and global: kept)"""
        importer = _normalize(importer)
        prefix = "global:" if str(path).startswith("global:") else ""
        return prefix + self._scoped(_strip_global(str(path)),
                                     self._scope_of(importer, str(path)) if scope is None else scope,
                                     self._alias_paths(importer, aliases), importer, self.visible(importer),
                                     self.is_test(importer))

    def _alias_paths(self, importer: str, aliases: Optional[Iterable]) -> Set[str]:
        if aliases is None:
            aliases = (self._entries.get(importer) or {}).get("use_aliases") or ()
        return {_strip_global(str(pair[0])) for pair in aliases if isinstance(pair, (list, tuple)) and pair}

    def _scope_of(self, importer: str, path: str) -> str:
        """The namespace block the importer's scan entry records for the first using of that text ("" for none)"""
        scopes = self._scopes.get(importer)
        if not scopes:
            return ""
        for number, using in enumerate(self._imports.get(importer, ())):
            if using == path:
                return scopes.get(number, "")
        return ""

    def _scoped(self, text: str, scope: str, alias_paths: Set[str], importer: str, visible: FrozenSet[str],
                tests: bool) -> str:
        """A using's text (without global:) resolved from the namespace block scope it is written in: the first of
        scope.text, then the namespaces above scope, that is the project's own, else text itself"""
        if not scope or not text or "::" in text:
            # An extern alias X::A.B names the alias's namespace, never an enclosing one
            return text
        static = text.startswith("static:")
        body = text[len("static:"):] if static else text
        typed = static or body in alias_paths
        namespace = scope
        while namespace and body:
            candidate = f"{namespace}.{body}"
            if self._own(candidate, typed, importer, visible, tests, static):
                return ("static:" if static else "") + candidate
            namespace = namespace.rpartition(".")[0]
        return text

    def _own(self, text: str, typed: bool, importer: str, visible: FrozenSet[str], tests: bool,
             static: bool = False) -> bool:
        """The own rule of a using's text (without global: and static:) for an importer that sees visible under the
        test view tests; typed for using static and an alias, static for using static (every holding level, as for
        the links)"""
        if typed:
            # A type: own when resolution finds the files of the type it names (a nested one included), else when a
            # file the importer sees declares its namespace exactly (an alias of a namespace: that namespace)
            def can_see(place: str) -> bool:
                return place != importer and self._file_owner.get(place, "") in visible and \
                    (tests or place not in self._tests)

            if self._type_files(text, can_see, static)[2]:
                return True
            parent = text.rpartition(".")[0]
            return self._declared(self._exact, text, visible, tests) or \
                bool(parent and self._declared(self._exact, parent, visible, tests))
        if self._declared(self._exact, text, visible, tests):
            return True
        return any(text in self._roots.get(project, ()) for project in visible
                   if tests or project not in self.test_projects)
