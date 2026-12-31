"""
C# projects - the project index of the C# files: which project file owns each file, which projects are test
projects, and which projects see each other

The model is read from the project files on the way from each .cs file up to the project root (find_csharp_manifests;
a directory at or below one named bin or obj is never read), by a safe XML reader (msbuild_facts: expat, streaming,
with no tree and no recursion; a file above 1 MB, or one holding a DOCTYPE or ENTITY declaration, reads as an empty
manifest, and nothing outside the file is ever fetched). The nearest Directory.Build.props at or above a project's
directory contributes every property and item the reader knows, the project file winning on a property (MSBuild
itself imports the nearest one only; its Import elements are not followed). A property or item with a Condition (on
itself or on a group holding it) is read only when the condition is true or $(MSBuildProjectName.EndsWith('X')),
optionally negated with !, evaluated against the project file name; any other condition leaves it unread.

The model is JSON-ready and carried in the scan results as csharp_projects:

    {"projects": {project directory: {"name": the project file name without its extension,
                                      "references": [the directories of the projects it references],
                                      "test": whether it is a test project,
                                      "global_usings": [the global usings of its Using items],
                                      "sdk": whether it is an SDK-style project,
                                      "root_namespaces": its RootNamespace and AssemblyName, each defaulting to
                                                         the project file name}},
     "files": {project-relative path of a .cs file: the directory of the project that owns it}}

- The project directory is the project-relative POSIX directory of the .csproj ("" for the implicit project of the
  root, which owns the files that no project file holds; it references nothing and nothing references it; when a
  project file lies in the root, that project keeps "" and the implicit project, holding the files its Compile
  Remove leaves out, takes the key "."). When two project files share a directory, the one named like the directory
  owns the files, else the first in sorted order.
- A file belongs to its nearest project: an SDK-style project (<Project Sdk=...>, an <Sdk> element or an Import with
  an Sdk attribute) holds every .cs file below its directory except those its Compile Remove items name (a plain
  path, or a path ending in /** or /**/*.cs, or ** itself; other patterns are ignored); an old-style project with a
  Compile Include list holds the files it names (a plain path, dir/*.cs or a bare *.cs for one directory level, or
  dir/**/*.cs, dir/** and **/*.cs globs) and an old-style project without one holds its directory like an SDK-style
  one. A file its nearest project does not hold belongs to the next project above, and in the end to the implicit
  project of the root. Compile Include paths reaching outside the project directory are not followed.
- references: the ProjectReference items (paths with \\ read as /, relative to the project directory; a list
  separated by ; read item by item) inside the project root; a referenced project without .cs files is read too, so
  the references it makes still flow.
- test: IsTestProject is true, a PackageReference names a test framework (TEST_PACKAGES, without regard to case,
  with or without Version), or the directory or file name ends in .Tests, .Test, .UnitTests, .IntegrationTests or
  .Specs.
- global_usings: the Using items, Include read item by item, as the scan entries record usings (A.B, static:A.B.C
  for Static="true", the target name for an Alias), minus the Using Remove items.

CsharpProjectIndex reads such a model. is_test is the one test predicate the resolver, duplicate detection and the
test-file check share: a file is test code when its project is a test project or its path matches the C# path rule
(csharp_symbols.is_csharp_test_path). visible(importer) gives the projects a file sees: its own and the ones its
project references, transitively for an SDK-style project (the SDK's default; DisableTransitiveProjectReferences is
not read) and directly for an old-style one; a non-test project never references a test project, so the main-only
view falls out of the reference graph. compile_together(a, b) says whether two files compile together (one project,
or one project seeing the other); two files of one project under different Platforms/<Android|iOS|MacCatalyst|
Windows|Tizen>/ directories (the .NET MAUI and Xamarin layout, by path alone) never do. A file the model does not hold belongs to the nearest project directory above it.

Besides the modules split out of it (msbuild, csharp_resolve, csharp_index), it depends only on the logger, the
extension table, csharp_symbols, the one judge of a path written in a file (project_paths) and expat, so the scanner, the import resolver and
the dependency checker can all use it.
"""
import os
import posixpath
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .csharp_symbols import is_csharp_test_path, using_directive_texts  # noqa: F401  (kept from before the split)
from .languages import CSHARP_SUFFIXES, CSPROJ_SUFFIX  # noqa: F401  (kept from before the split)
from .log import write_log
from .project_paths import drive_on_this_host, join_written
from .msbuild import (  # noqa: F401  (re-exported: moved to msbuild)
    MsbuildFacts, _EMPTY_FACTS, _ENDS_WITH, _EVALUATED, _GROUPS, _MAX_MANIFEST_BYTES, _OTHERWISE, _REFUSED, _Refused,
    _condition_holds, _read_bytes, _read_facts)
from .csharp_resolve import (  # noqa: F401  (re-exported: moved to csharp_resolve)
    CsharpLink, _is_csharp, _normalize, _scopes, _strip_global, file_namespaces)
from .csharp_index import (  # noqa: F401  (re-exported: moved to csharp_index)
    CsharpProjectIndex, PLATFORM_FOLDERS, different_platforms, platform_folder)

DIRECTORY_BUILD_PROPS = "Directory.Build.props"
# The key of the implicit project of the root when a project file in the root takes the key ""
IMPLICIT_BESIDE_A_ROOT_PROJECT = "."
# The build files of a C# project the scoped mode watches (names, or *.suffix patterns as
# build_file_patterns.matches_build_file reads them): the project files, the solutions and Directory.Build.props
CSHARP_MANIFESTS = ("*" + CSPROJ_SUFFIX, "*.sln", "*.slnx", DIRECTORY_BUILD_PROPS)
# The directories of a project's build output: a project file at or below one is never read
_OUTPUT_DIRS = frozenset({"bin", "obj"})
# The PackageReference names (in lower case) that make a test project: the test SDK, the xUnit, NUnit, MSTest and
# TUnit frameworks and their adapters
TEST_PACKAGES = frozenset(name.lower() for name in (
    "Microsoft.NET.Test.Sdk", "xunit", "xunit.v3", "xunit.core", "nunit", "MSTest.TestFramework", "MSTest", "TUnit",
    "xunit.runner.visualstudio", "NUnit3TestAdapter", "MSTest.TestAdapter"))
# The endings of a test project's directory or file name
TEST_PROJECT_SUFFIXES = (".Tests", ".Test", ".UnitTests", ".IntegrationTests", ".Specs")
_WILDCARD = re.compile(r"[*?]")


# ---------- finding the project files ----------


def _below_output(directory: str) -> bool:
    return any(part in _OUTPUT_DIRS for part in directory.split("/")) if directory else False


def _candidate_directories(files: Iterable[str]) -> List[str]:
    """Every directory from each .cs file up to the root, each once, sorted, without those at or below bin or obj"""
    directories: Set[str] = set()
    for name in files or ():
        rel = _normalize(name)
        if not _is_csharp(rel):
            continue
        directory = posixpath.dirname(rel)
        while directory not in directories:
            directories.add(directory)
            if not directory:
                break
            directory = posixpath.dirname(directory)
    return sorted(directory for directory in directories if not _below_output(directory))


def find_csharp_manifests(root, files: Iterable[str]) -> Dict[str, Dict]:
    """The project files of a project's C# files: {directory ("" for the root): {"projects": the .csproj file names
    there, sorted, "props": whether a Directory.Build.props is there}} for every directory on the way from each .cs
    file of files (project-relative paths) up to the root (each directory listed once) that holds one; a directory at
    or below one named bin or obj is never read"""
    found: Dict[str, Dict] = {}
    for directory in _candidate_directories(files):
        try:
            with os.scandir(os.path.join(os.fspath(root), *directory.split("/")) if directory else
                            os.fspath(root)) as entries:
                listed = [(entry.name, entry.is_file()) for entry in entries]
        except OSError:
            continue
        names = [name for name, regular in listed if regular]
        for name, regular in listed:  # an odd project file is asked of the one reader, which refuses and names it
            if not regular and (name == DIRECTORY_BUILD_PROPS or (name.lower().endswith(CSPROJ_SUFFIX)
                                                                  and len(name) > len(CSPROJ_SUFFIX))):
                _read_bytes(root, f"{directory}/{name}" if directory else name)
        projects = sorted(name for name in names if name.lower().endswith(CSPROJ_SUFFIX)
                          and len(name) > len(CSPROJ_SUFFIX))
        props = DIRECTORY_BUILD_PROPS in names
        if projects or props:
            found[directory] = {"projects": projects, "props": props}
    return found


def csharp_manifest_signature(root, files: Iterable[str]) -> Tuple[Tuple[str, int, int], ...]:
    """(path, size, mtime_ns) of every project file and Directory.Build.props find_csharp_manifests finds for the
    files: it changes whenever one of them is added, removed or written (the scan rebuilds its results then)"""
    signature = []
    for directory, held in sorted(find_csharp_manifests(root, files).items()):
        names = list(held["projects"]) + ([DIRECTORY_BUILD_PROPS] if held["props"] else [])
        for name in sorted(names):
            rel = posixpath.join(directory, name) if directory else name
            try:
                status = os.stat(os.path.join(os.fspath(root), *rel.split("/")))
            except OSError:
                continue
            signature.append((rel, status.st_size, status.st_mtime_ns))
    return tuple(signature)


# ---------- the project model ----------

def empty_csharp_project_model() -> Dict:
    """The project model of a project without C# files"""
    return {"projects": {}, "files": {}}


def _implicit_project() -> Dict:
    return {"name": "", "references": [], "test": False, "global_usings": [], "sdk": True, "root_namespaces": []}


def _split_items(value: str) -> List[str]:
    return [part.strip() for part in str(value or "").split(";") if part.strip()]


def _join_inside(directory: str, rel: str) -> Optional[str]:
    """A path of a project file relative to the project root, by the one judge (project_paths.join_written; a backslash
    read as a separator, as MSBuild writes it); None when it leads outside the project or is absolute in any spelling"""
    return join_written(directory, str(rel).replace("\\", "/"))


class _Compile:
    """Which .cs files below its directory a project compiles: prefixes (paths below which every file is included
    or removed, "" for all) and exact paths, all relative to the project root"""

    def __init__(self, directory: str, sdk: bool, items):
        self.directory = directory
        self.removed: List[str] = []
        self.included: Optional[List[Tuple[str, str]]] = None
        for kind, attributes, _ in items:
            if kind != "Compile":
                continue
            if sdk and "Remove" in attributes:
                for pattern in _split_items(attributes["Remove"]):
                    prefix = self._prefix(pattern, ("**", "**/*", "**/*.cs"))
                    if prefix is not None:
                        self.removed.append(prefix)
            elif not sdk and "Include" in attributes:
                if self.included is None:
                    self.included = []
                for pattern in _split_items(attributes["Include"]):
                    prefix = self._prefix(pattern, ("**", "**/*.cs"))
                    if prefix is not None:
                        self.included.append(("tree" if _WILDCARD.search(pattern) else "file", prefix))
                    elif pattern.strip() == "*.cs":
                        # The bare form: the level of the project directory itself
                        self.included.append(("level", directory))
                    elif pattern.replace("\\", "/").endswith("/*.cs") and not _WILDCARD.search(pattern[:-5]) and \
                            _join_inside(directory, pattern) is not None:   # the judge first, as written
                        place = _join_inside(directory, pattern.replace("\\", "/")[:-5])
                        if place is not None and self._inside(place):
                            self.included.append(("level", place))

    def _inside(self, place: str) -> bool:
        return not self.directory or place == self.directory or place.startswith(self.directory + "/")

    def _prefix(self, pattern: str, tails: Tuple[str, ...]) -> Optional[str]:
        """The project-relative path a pattern covers: a plain path, or a path followed by one of tails (or a tail
        alone, which covers the project directory); None for any other pattern, and for one outside the directory"""
        text = pattern.replace("\\", "/").strip()
        if _join_inside(self.directory, text) is None:   # the judge first, with the text as written
            return None
        text = text.rstrip("/")
        if "$(" in text or "@(" in text or "%(" in text:
            return None
        base = text
        for tail in tails:
            if text == tail:
                base = ""
                break
            if text.endswith("/" + tail):
                base = text[:-len(tail) - 1]
                break
        if _WILDCARD.search(base):
            return None
        place = _join_inside(self.directory, base) if base else self.directory
        return place if place is not None and self._inside(place) else None

    def holds(self, path: str) -> bool:
        def under(prefix: str) -> bool:
            return not prefix or path == prefix or path.startswith(prefix + "/")

        if self.included is not None:
            for kind, place in self.included:
                if (kind == "file" and path == place) or (kind == "tree" and under(place)) or \
                        (kind == "level" and posixpath.dirname(path) == place):
                    return True
            return False
        return not any(under(prefix) for prefix in self.removed)


def _property_name(value: Optional[str], project_name: str) -> str:
    """A RootNamespace or AssemblyName value: $(MSBuildProjectName) read as the project file name; empty, or holding
    any other property reference, the project file name (MSBuild's default for both)"""
    text = str(value or "").replace("$(MSBuildProjectName)", project_name).strip()
    return project_name if not text or "$(" in text else text


def _owner_file(directory: str, projects: List[str]) -> str:
    """The project file of a directory that owns its files: the one named like the directory, else the first in
    sorted order"""
    base = posixpath.basename(directory)
    for name in projects:
        if name[:-len(CSPROJ_SUFFIX)] == base:
            return name
    return sorted(projects)[0]


def _evaluated_facts(props: MsbuildFacts, facts: MsbuildFacts, name: str) -> Tuple[Dict[str, str], List]:
    """The properties (the project file winning over its Directory.Build.props) and the items of a project whose
    conditions hold for the project named name (part of build_project_model)"""
    properties: Dict[str, str] = {}
    items = []
    for source in (props, facts):
        for key, value, conditions in source.properties:
            if _condition_holds(conditions, name):
                properties[key] = value
        items.extend(item for item in source.items if _condition_holds(item[2], name))
    return properties, items


def _project_items(items: List, directory: str, projects: Dict[str, Dict], pending: List) -> Tuple:
    """The project references, usings, removed usings and package names of a project's items; a referenced project
    not read yet is appended to pending, and one at a name with a part this system reads as a drive, which no file can
    have, is none and is logged (project_paths.drive_on_this_host; part of build_project_model)"""
    references, usings, removed, packages = [], [], set(), set()
    referenced = set()  # the places of references, each once without a list search (repair line R-E, 16-9)
    for kind, attributes, _ in items:
        include = attributes.get("Include")
        if kind == "ProjectReference" and include:
            for path in _split_items(include):
                target = _join_inside(directory, path)
                if target is None or not target.lower().endswith(CSPROJ_SUFFIX):
                    continue
                if drive_on_this_host(target):
                    write_log(f"the ProjectReference '{target}' names no file this system can hold; it is not followed",
                              "warning")
                    continue
                place = posixpath.dirname(target)
                if place not in referenced and place != directory and not _below_output(place):
                    referenced.add(place)
                    references.append(place)
                    if place not in projects:
                        pending.append((place, posixpath.basename(target)))
        elif kind == "PackageReference" and include:
            packages.update(part.lower() for part in _split_items(include))
        elif kind == "Using":
            if include:
                static = attributes.get("Static", "").strip().lower() == "true"
                usings.extend(("static:" if static else "") + part for part in _split_items(include))
            if attributes.get("Remove"):
                removed.update(_split_items(attributes["Remove"]))
    return references, usings, removed, packages


def _project_record(directory: str, name: str, facts: MsbuildFacts, properties: Dict[str, str], references: List,
                    usings: List, removed: Set, packages: Set) -> Dict:
    """The record of one project in the model (part of build_project_model)"""
    base = posixpath.basename(directory) if directory else ""
    test = (properties.get("IsTestProject", "").strip().lower() == "true" or bool(packages & TEST_PACKAGES)
            or name.endswith(TEST_PROJECT_SUFFIXES) or base.endswith(TEST_PROJECT_SUFFIXES))
    return {"name": name, "references": sorted(references), "test": test,
            "global_usings": list(dict.fromkeys(using for using in usings if using.split(":")[-1] not in removed)),
            "sdk": facts.sdk,
            "root_namespaces": list(dict.fromkeys(_property_name(properties.get(key), name)
                                                  for key in ("RootNamespace", "AssemblyName")))}


def _nearest_props(root, directory: str, props_cache: Dict[str, Optional[MsbuildFacts]],
                   held_props: Dict[str, bool]) -> Optional[MsbuildFacts]:
    """The facts of the nearest Directory.Build.props at or above directory, memoized per directory in props_cache
    (held_props: whether the listing found one in a directory; part of build_project_model)"""
    chain, place, facts = [], directory, None
    while True:
        if place in props_cache:
            facts = props_cache[place]
            break
        chain.append(place)
        present = held_props.get(place)
        if present is None:
            present = os.path.isfile(os.path.join(os.fspath(root), *place.split("/"), DIRECTORY_BUILD_PROPS)) \
                if place else os.path.isfile(os.path.join(os.fspath(root), DIRECTORY_BUILD_PROPS))
        if present:
            facts = _read_facts(root, posixpath.join(place, DIRECTORY_BUILD_PROPS) if place else
                                DIRECTORY_BUILD_PROPS)
            break
        if not place:
            break
        place = posixpath.dirname(place)
    for place in chain:
        props_cache[place] = facts
    return facts


def _chain_of(directory: str, chains: Dict[str, List[str]], compiles: Dict[str, "_Compile"]) -> List[str]:
    """The project directories at and above directory, nearest first, memoized per directory in chains (part of
    build_project_model)"""
    walked, place = [], directory
    while place not in chains:
        walked.append(place)
        if not place:
            break
        place = posixpath.dirname(place)
    above = chains.get(place, []) if place in chains else []
    for place in reversed(walked):
        above = ([place] if place in compiles else []) + above
        chains[place] = above
    return chains[directory]


def build_project_model(root, files: Iterable[str]) -> Dict:
    """The project model (see the module docstring) of the .cs files among files (project-relative paths), read from
    the project files under root; without root every file belongs to the implicit project of the root"""
    paths = sorted({rel for rel in (_normalize(name) for name in files or ()) if _is_csharp(rel)})
    if not paths:
        return empty_csharp_project_model()
    manifests = find_csharp_manifests(root, paths) if root is not None else {}
    props_cache: Dict[str, Optional[MsbuildFacts]] = {}
    held_props: Dict[str, bool] = {directory: held["props"] for directory, held in manifests.items()}

    projects: Dict[str, Dict] = {}
    compiles: Dict[str, _Compile] = {}
    pending = [(directory, _owner_file(directory, held["projects"]))
               for directory, held in sorted(manifests.items()) if held["projects"]]
    while pending:
        directory, file_name = pending.pop(0)
        if directory in projects:
            continue
        rel = posixpath.join(directory, file_name) if directory else file_name
        facts = _read_facts(root, rel)
        if facts is None:
            continue
        name = file_name[:-len(CSPROJ_SUFFIX)]
        props = _nearest_props(root, directory, props_cache, held_props) or _EMPTY_FACTS
        # The properties and items whose conditions hold, the project's items, and its record
        properties, items = _evaluated_facts(props, facts, name)
        references, usings, removed, packages = _project_items(items, directory, projects, pending)
        projects[directory] = _project_record(directory, name, facts, properties, references, usings, removed,
                                              packages)
        compiles[directory] = _Compile(directory, facts.sdk, items)

    # The project directories above each directory, nearest first (worked out once per directory)
    chains: Dict[str, List[str]] = {}

    # The implicit project of the root: "", or "." when a project file in the root holds the key ""
    implicit = IMPLICIT_BESIDE_A_ROOT_PROJECT if "" in compiles else ""
    owners: Dict[str, str] = {}
    for path in paths:
        owner = next((directory for directory in _chain_of(posixpath.dirname(path), chains, compiles)
                      if compiles[directory].holds(path)), implicit)
        owners[path] = owner
    for path, owner in owners.items():
        if owner not in projects:
            projects[owner] = _implicit_project()
    known = set(projects)
    for project in projects.values():
        project["references"] = [place for place in project["references"] if place in known]
    return {"projects": {directory: projects[directory] for directory in sorted(projects)}, "files": owners}


def csharp_project_model(root, entries: Iterable) -> Dict:
    """The project model of scan entries, over the project files on disk under root (build_project_model); the empty
    model when the entries hold no .cs file"""
    paths = [str(entry.get("path", "")) for entry in entries or () if isinstance(entry, dict)]
    if not any(_is_csharp(_normalize(path)) for path in paths):
        return empty_csharp_project_model()
    return build_project_model(root, paths)


def project_csharp_projects(project_map: Optional[Dict], root) -> Dict:
    """The project model of scan results: their csharp_projects when present; otherwise the model of their entries,
    over the project files on disk when the project root is known (without it, every file in the implicit project)"""
    project_map = project_map or {}
    model = project_map.get("csharp_projects")
    if isinstance(model, dict):
        return model
    return csharp_project_model(root, project_map.get("files") or [])


# ---------- the index ----------


def top_level_types(symbols) -> List[str]:
    """The qualified names (Namespace.Name, or Name in the global namespace) of the types no other type holds, partial
    types included, each once, in source order: the top_level_types of a C# scan entry"""
    return list(dict.fromkeys(f"{item.namespace}.{item.name}" if item.namespace else item.name
                              for item in symbols.types if not item.container))


def using_aliases(symbols) -> List[List[str]]:
    """[path as the entry records it, alias] of every using alias whose target is a name: the use_aliases of a C# scan
    entry"""
    return [[using.path, using.alias] for using in symbols.usings if using.alias and using.path]


_GLOBAL_QUALIFIER = re.compile(r"\bglobal\s*::")


def using_scopes(symbols, code: str, masked: Optional[str] = None) -> List[List]:
    """[index among the usings with a path, the enclosing namespace] of every using written in a namespace (a block
    or after a file-scoped namespace): the import_scopes of a C# scan entry. A using whose own text holds global::
    names the top-level namespace whatever encloses it and is left out (a comment or another using on its line
    does not count). Pass masked (mask_source(code, "csharp")) to reuse one masking"""
    if not any(using.path and using.namespace for using in symbols.usings):
        return []
    lines = None
    found = []
    number = -1
    for using, text in zip(symbols.usings, using_directive_texts(symbols, code, masked)):
        if not using.path:
            continue
        number += 1
        if not using.namespace:
            continue
        if text is None:
            # Not found in the masked text: the raw line decides, as a fallback
            if lines is None:
                lines = str(code).replace("\r\n", "\n").replace("\r", "\n").split("\n")
            text = lines[using.line - 1] if 0 < using.line <= len(lines) else ""
        if not _GLOBAL_QUALIFIER.search(text):
            found.append([number, using.namespace])
    return found


