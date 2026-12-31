"""
C# project index - the project that owns each C# file, its test view, and the projects each project sees

CsharpProjectIndex over a project model (see csharp_projects): the owning project of a file, whether a file is test
code, the closure of the project references (the projects each project sees) and whether two files compile together
(never two files under the folders of two different platforms); its resolution of the type names a file references
is the mixin in csharp_resolve. Split out of csharp_projects, which re-exports every name; it imports only
csharp_symbols, csharp_resolve and cycle_search (the closure walk) from the package.
"""
import posixpath
from typing import Dict, FrozenSet, Iterable, Optional, Tuple

from .budgets import PrefixIndex
from .cycle_search import close_reach
from .csharp_symbols import is_csharp_test_path
from .csharp_resolve import _CsharpResolve, _normalize

# The platform folders of a .NET MAUI (or Xamarin) project: Platforms/<name>/ compiles for that platform's target only
PLATFORM_FOLDERS = frozenset({"Android", "iOS", "MacCatalyst", "Windows", "Tizen"})


def platform_folder(path: str) -> Optional[str]:
    """The platform of a file under a Platforms/<Android|iOS|MacCatalyst|Windows|Tizen>/ directory (the first such
    pair of its path), None for any other file"""
    parts = str(path).replace("\\", "/").split("/")[:-1]
    for number, part in enumerate(parts[:-1]):
        if part == "Platforms" and parts[number + 1] in PLATFORM_FOLDERS:
            return parts[number + 1]
    return None


def different_platforms(a: str, b: str) -> bool:
    """Whether two files lie under the folders of two different platforms, which never compile together"""
    first = platform_folder(a)
    return first is not None and platform_folder(b) not in (None, first)


class CsharpProjectIndex(_CsharpResolve):
    """The C# projects of a model (see the module docstring); a missing or malformed model holds no project, so
    only the path rule makes a file test code and every file belongs to the implicit project of the root.

    With entries (the scan entries of the project's files) and imports (project_map["imports"]; without them each
    entry's own imports), the index resolves the type names each .cs file references (its referenced_names), by the
    compiler's lookup order (links):
    1. the namespaces enclosing the file innermost first (the file's own namespace included), then the global
       namespace: the files of that namespace that declare the name (top_level_types; for an entry without them,
       its classes in its namespace);
    2. then the usings: the file's own (global usings included) and the global usings of its project (the global
       using directives of the project's other files and its Using items), an alias before a namespace using (an
       alias binds its name); a namespace using A.B gives the files of A.B declaring the name; using static A.B.C
       and an alias to A.B.C give the files declaring type C in A.B (every part of a partial type), else the files
       declaring type B in A (which holds a nested C), else, for an alias of a namespace, the files of A.B.C
       declaring a referenced name.
    The first level that declares a name gives its edges, and later levels none; the file's own using static and type
    aliases, and the project's global aliases, give their edges whatever the file references; a global using static
    of the project that the file does not write itself gives its edges only when the file references the type's name
    or, for an enum, one of its members (the enum_members of the declaring file's entry; a bare member of any other
    type gives none). Only the files of the projects the importer sees count (visible), and
    a file that is not test code never links to test code (is_test). A file whose entry records no referenced names
    (above csharp_symbols.MAX_REFERENCED_NAMES) links to nothing. A using written inside a namespace block is resolved
    as the compiler does (resolve_using; the scan entry records its block in import_scopes): its name is tried as
    <enclosing namespace>.<name> from the innermost enclosing namespace outward, the first that is the project's own
    (is_external's rule) winning, then as written; its links, the own rule and forbidden_packages read that form.

    is_external: a namespace using is the project's own when a file the importer sees (under the same test view)
    declares exactly that namespace, or when the namespace equals, or is a .-segment prefix of, the RootNamespace or
    AssemblyName of a project the importer sees (a test project only for a test importer); using static and an alias
    are the project's own when resolution finds the files of the type they name (a nested type included), else when
    such a file declares the namespace of that type (or, for an alias of a namespace, that namespace) exactly; the
    aliases are the importer's content's when given (a file being written), else its scan entry's; anything else is
    external (the BCL, NuGet packages, vendor namespaces under the
    project's root namespace, and a namespace merely above one the project declares, such as System above a
    System.Diagnostics.CodeAnalysis polyfill). A vendor namespace a file of the project declares
    (Microsoft.Extensions.DependencyInjection extension hosts, System.* polyfills) counts as the project's own for
    every using of it."""

    def __init__(self, model: Optional[Dict] = None, entries: Iterable = (),
                 imports: Optional[Dict[str, Iterable[str]]] = None):
        model = model if isinstance(model, dict) else {}
        projects = model.get("projects")
        files = model.get("files")
        self.model: Dict = model
        self.projects: Dict[str, Dict] = {directory: project for directory, project in (projects or {}).items()
                                          if isinstance(directory, str) and isinstance(project, dict)} \
            if isinstance(projects, dict) else {}
        self.files: Dict[str, str] = {path: directory for path, directory in (files or {}).items()
                                      if isinstance(path, str) and isinstance(directory, str)} \
            if isinstance(files, dict) else {}
        self.test_projects: FrozenSet[str] = frozenset(directory for directory, project in self.projects.items()
                                                       if project.get("test") is True)
        self._references: Dict[str, Tuple[str, ...]] = {
            directory: tuple(place for place in (project.get("references") or ()) if isinstance(place, str))
            for directory, project in self.projects.items()}
        # Project -> its root namespaces (RootNamespace, AssemblyName), each kept once, answering whether a namespace
        # is one of them or a .-segment prefix of one (budgets.PrefixIndex; repair line R-E, 16-4: every prefix was kept
        # as a new string)
        self._roots: Dict[str, PrefixIndex] = {
            directory: PrefixIndex(".", (str(name) for name in project.get("root_namespaces") or ()))
            for directory, project in self.projects.items()}
        self._transitive: Dict[str, FrozenSet[str]] = {}
        # Project -> every project reachable from it in one step or more (itself only within a reference cycle)
        self._reach: Dict[str, FrozenSet[str]] = {}
        self._visible: Dict[str, FrozenSet[str]] = {}
        self._nearest: Dict[str, str] = {}
        self._index_entries(entries, imports)

    def project_of(self, path: str) -> Optional[str]:
        """The directory of the project that owns the file at the project-relative path (None for a file the model
        does not hold)"""
        return self.files.get(path)

    def owner(self, path: str) -> str:
        """The project of a file: the one the model gives it, else the nearest project directory at or above it,
        else the implicit project of the root ("")"""
        found = self.files.get(path)
        if found is not None:
            return found
        directory = posixpath.dirname(_normalize(path))
        known = self._nearest.get(directory)
        if known is not None:
            return known
        place = directory
        while place not in self.projects and place:
            place = posixpath.dirname(place)
        result = place if place in self.projects else ""
        self._nearest[directory] = result
        return result

    def is_test(self, path: str) -> bool:
        """Whether the file at the project-relative path is test code: its project is a test project, or its path
        matches the C# path rule (a directory named tests, test, Tests or Test, or a path component ending in Tests,
        Test or Specs)"""
        parts = path.replace("\\", "/").split("/")
        if is_csharp_test_path(parts[:-1], parts[-1]):
            return True
        return self.owner(path) in self.test_projects

    def _compute_closure(self, project: str) -> FrozenSet[str]:
        """Every project the project references, transitively (without itself). Worked out per strongly connected
        component of the reference graph (cycle_search.close_reach, Tarjan's algorithm, iterative), in reverse
        topological order: every project the walk reaches gets its closure stored, so a chain of n projects costs one
        walk in all; the projects of a reference cycle share what the cycle reaches (each without itself)"""
        for member in close_reach(project, self._references, self._reach):
            self._transitive[member] = self._reach[member] - {member}
        return self._transitive[project]

    def _closure(self, project: str) -> FrozenSet[str]:
        known = self._transitive.get(project)
        if known is None:
            known = self._transitive[project] = self._compute_closure(project)
        return known

    def visible_projects(self, project: str) -> FrozenSet[str]:
        """The projects a project's files see: itself and the projects it references, transitively for an
        SDK-style project (a model project without the sdk field is one), directly for an old-style one"""
        known = self._visible.get(project)
        if known is None:
            details = self.projects.get(project) or {}
            references = self._closure(project) if details.get("sdk", True) is not False \
                else frozenset(self._references.get(project, ()))
            known = self._visible[project] = references | {project}
        return known

    def visible(self, importer: str) -> FrozenSet[str]:
        """The project directories whose files a file sees: its own project and the projects it references (see
        visible_projects)"""
        return self.visible_projects(self.owner(importer))

    def compile_together(self, a: str, b: str) -> bool:
        """Whether two files compile together: one project (unless they lie under the folders of two different
        platforms, Platforms/iOS/ and Platforms/MacCatalyst/, which compile for different targets), or the project of
        one sees the project of the other"""
        first, second = self.owner(a), self.owner(b)
        if first == second:
            return not different_platforms(a, b)
        return second in self.visible_projects(first) or first in self.visible_projects(second)

    # ---------- resolution ----------
