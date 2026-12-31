"""
Composer reader - PHP packages from composer.json files, and the file an import or include names

The bounded reading of composer.json files (parse_manifest, find_composer_manifests), the package model built from
their autoload sections (build_package_model, php_package_model), and the readers of an import's kind and name and
of an include's target that PhpPackageIndex (php_packages) resolves with. Split out of php_packages, which
re-exports every name; it imports only the one reader of repository files, the glob matchers (globs) and the one
judge of a path written in a file (project_paths) from the package.
"""
import json
import posixpath
import re
from typing import Dict, FrozenSet, Iterable, List, Optional, Tuple

from .repository_files import FILE_KINDS, TOO_LARGE, UNPARSED, load_repository_file
from .globs import SEGMENT_END, AnyChar, PathPattern, Star, name_glob_match
from .project_paths import join_written

# The manifest file of a Composer package (source_walk.COMPOSER_MANIFEST names it too; that module is not imported
# here)
COMPOSER_MANIFEST = "composer.json"
PHP_SUFFIX = ".php"
# A manifest is read up to this many bytes; a longer one is read as an empty manifest
_MAX_MANIFEST_BYTES = FILE_KINDS["composer"].cap
# The two autoload sections, and the standards of a prefix table, in the order Composer tries them
AUTOLOAD_SECTIONS = ("autoload", "autoload-dev")
PREFIX_STANDARDS = ("psr-4", "psr-0")
# Directories named so hold installed dependencies: a manifest below one is never read
_VENDOR = "vendor"
# The path lists of an autoload section: the classmap paths, the autoloaded files, and the path prefixes whose
# files the classmap leaves out
_PATH_LISTS = ("classmap", "files", "exclude-from-classmap")
# The kinds of an import path that carry a prefix
_KIND_PREFIXES = (("function:", "function"), ("const:", "const"))


def _empty_autoload() -> Dict:
    return {"psr-4": {}, "psr-0": {}, "classmap": [], "files": [], "exclude-from-classmap": []}


def _empty_manifest() -> Dict:
    return {"name": "", "autoload": _empty_autoload(), "autoload-dev": _empty_autoload()}


def _paths(value) -> List[str]:
    """A path or a list of paths (other values dropped)"""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str)]
    return []


def _autoload(section) -> Dict:
    table = _empty_autoload()
    if not isinstance(section, dict):
        return table
    for standard in PREFIX_STANDARDS:
        prefixes = section.get(standard)
        if not isinstance(prefixes, dict):
            continue
        for prefix, value in prefixes.items():
            directories = _paths(value)
            if not isinstance(prefix, str) or not directories:
                continue
            prefix = prefix.lstrip("\\")
            if standard == "psr-4" and prefix and not prefix.endswith("\\"):
                prefix += "\\"
            table[standard].setdefault(prefix, []).extend(directories)
    for key in _PATH_LISTS:
        table[key] = _paths(section.get(key)) if isinstance(section.get(key), list) else []
    return table


def parse_manifest(text: str) -> Dict:
    """The facts of one composer.json that the model uses: {"name": the package name ("" without one), "autoload" and
    "autoload-dev": {"psr-4": {prefix: [directories]}, "psr-0": {prefix: [directories]}, "classmap": [paths],
    "files": [paths], "exclude-from-classmap": [path prefixes]}}, paths as written (relative to the manifest's
    directory). A PSR-4 prefix is kept without a leading \\ and with its trailing \\ (added when it is missing; the
    empty prefix maps the root namespace), a PSR-0 prefix without a leading \\; a value of the wrong type is dropped.
    A manifest with "type": "path" repositories also gives "path_repositories": their urls as written. Raises
    ValueError for a text that is not a JSON object: the model of the one load (_read_manifest), which decides that a
    file cannot be read and says so; it has no except of its own"""
    data = json.loads(text.lstrip("\ufeff"))
    if not isinstance(data, dict):
        raise ValueError("its top level is not a JSON object")
    name = data.get("name")
    facts = {"name": name if isinstance(name, str) else "",
             "autoload": _autoload(data.get("autoload")), "autoload-dev": _autoload(data.get("autoload-dev"))}
    repositories = _path_repositories(data.get("repositories"))
    if repositories:
        facts["path_repositories"] = repositories
    return facts


def _path_repositories(value) -> List[str]:
    """The url of every "type": "path" repository of a repositories value (a list, or an object of named ones), as
    written"""
    items = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return [item["url"] for item in items
            if isinstance(item, dict) and item.get("type") == "path" and isinstance(item.get("url"), str)
            and item["url"]]


def _path_repository_packages(package: str, urls: Iterable[str], packages: Iterable[str],
                               groups: Optional[Tuple[Dict, Dict]] = None) -> List[str]:
    """The package directories the path repositories of a package name (each url relative to the package's
    directory, a * matching within one path component), sorted; one leading outside the project names none. A url
    without a wildcard is looked up; one whose wildcards sit in its last component is matched against the packages
    directly below its parent, any other against the packages of its depth (groups: _package_groups of packages,
    built once per model)"""
    known = packages if isinstance(packages, (dict, set, frozenset)) else set(packages)
    by_depth, children = groups if groups is not None else _package_groups(known)
    found = set()
    for url in urls or ():
        pattern = _join(package, str(url))   # as written: the judge's answer has no trailing /
        if pattern is None:
            continue
        if not _wildcard(pattern):
            if pattern != package and pattern in known:
                found.add(pattern)
            continue
        parent, _, last = pattern.rpartition("/")
        if not _wildcard(parent):
            found.update(other for other in children.get(parent, ())
                         if other != package and name_glob_match(last, other.rpartition("/")[2]))
            continue
        parts = pattern.split("/")
        for other in by_depth.get(len(parts), ()):
            if other != package and all(name_glob_match(part, name) for name, part in zip(other.split("/"), parts)):
                found.add(other)
    return sorted(found)


def _wildcard(text: str) -> bool:
    return any(char in text for char in "*?[")


def _package_groups(packages) -> Tuple[Dict[int, List[str]], Dict[str, List[str]]]:
    """({depth: the packages whose directory has depth path components (the root has none)}, {directory: the packages
    directly below it})"""
    by_depth: Dict[int, List[str]] = {}
    children: Dict[str, List[str]] = {}
    for other in packages:
        by_depth.setdefault(other.count("/") + 1 if other else 0, []).append(other)
        if other:
            children.setdefault(other.rpartition("/")[0], []).append(other)
    return by_depth, children


def _normalize(path: str) -> str:
    text = posixpath.normpath(str(path).replace("\\", "/"))
    return "" if text in (".", "/") else text.lstrip("/")


def _read_manifest(root, prefix: str) -> Optional[Dict]:
    """The facts of <root>/<prefix>/composer.json; None when there is none. One that cannot be read is logged as a
    warning (with its project-relative path only) and skipped; one above the size cap, or that is not a JSON object,
    is an empty manifest, said and named by the one load (line K4)."""
    loaded = load_repository_file(root, posixpath.join(prefix, COMPOSER_MANIFEST) if prefix else COMPOSER_MANIFEST,
                                  FILE_KINDS["composer"], _manifest_facts, form="JSON")  # a refusal is said by the one load
    if loaded.refusal is not None:
        return _empty_manifest() if loaded.refusal.kind in (TOO_LARGE, UNPARSED) else None
    return loaded.value


def _manifest_facts(data: bytes) -> Dict:
    """The model of a composer.json: the facts of its text (UTF-8, an undecodable byte replaced)"""
    return parse_manifest(data.decode("utf-8", errors="replace"))


def find_composer_manifests(root, files: Iterable[str]) -> Dict[str, Dict]:
    """The composer.json files of a project's PHP files: {directory prefix ("" for the project root): parse_manifest
    facts}, for every directory on the way from each .php file of files (project-relative paths) up to the project
    root (each directory once) that holds one; a directory below a directory named vendor is never read. Empty when
    files hold no .php file."""
    directories = set()
    for name in files or ():
        rel = _normalize(name)
        if not rel.endswith(PHP_SUFFIX) or rel.startswith("../"):
            continue
        directory = posixpath.dirname(rel)
        while directory not in directories:
            directories.add(directory)
            if not directory:
                break
            directory = posixpath.dirname(directory)
    manifests: Dict[str, Dict] = {}
    for prefix in sorted(directories):
        if _VENDOR in prefix.split("/"):
            continue
        facts = _read_manifest(root, prefix)
        if facts is not None:
            manifests[prefix] = facts
    return manifests


def empty_php_package_model() -> Dict:
    """The package model of a project without PHP files"""
    return {"manifests": {}, "packages": {}, "prefixes": [], "classmap": [], "files": [], "exclude-from-classmap": []}


def _join(package: str, rel: str) -> Optional[str]:
    """A path of a manifest's tables relative to the project root, by the one judge (project_paths.join_written; a
    backslash read as a separator, as before); None when it leads outside the project or is absolute in any spelling"""
    return join_written(package, str(rel).replace("\\", "/"))


def build_package_model(manifests: Optional[Dict[str, Dict]] = None) -> Dict:
    """The package model of composer.json facts ({directory prefix: parse_manifest facts}), JSON-ready:
    - manifests: the facts as given;
    - packages: {directory: {"name", "directories": the autoload paths (PSR-4 and PSR-0 directories, classmap
      paths), "test_directories": the autoload-dev ones}}, each sorted and relative to the project root, and
      "path_repositories" (only when there is one): the package directories its path repositories name;
    - prefixes: [prefix, standard (psr-4 or psr-0), directory, dev (from autoload-dev), package directory] for every
      directory of every prefix, in the order Composer's class loader tries them: every psr-4 prefix before every
      psr-0 prefix, and within each standard the longest prefix first (the empty psr-4 prefix last among the psr-4
      ones), then by package and the order written;
    - classmap and files: [path, dev, package directory] for every classmap path and autoloaded file;
    - exclude-from-classmap: [path, dev, package directory] for every path of the exclude-from-classmap lists of
      both sections (a leading / read as relative to the manifest, as Composer reads it): the classmap leaves out the
      files on or below each one, where * matches within one path segment and ** across segments, as Composer reads
      them (the files tables are never excluded).
    Paths that lead outside the project are left out."""
    model = _autoload_model({str(key): value for key, value in (manifests or {}).items() if isinstance(value, dict)})
    groups = _package_groups(model["manifests"])
    for package in sorted(model["manifests"]):
        repositories = _path_repository_packages(package, model["manifests"][package].get("path_repositories") or (),
                                                 model["manifests"], groups)
        if repositories:
            model["packages"][package]["path_repositories"] = repositories
    return model


def _autoload_model(manifests: Dict[str, Dict]) -> Dict:
    """The package model of composer.json facts without the path repositories (build_package_model)"""
    model = empty_php_package_model()
    model["manifests"] = manifests
    prefixes = []
    for package in sorted(manifests):
        facts = manifests[package]
        main, dev_paths = set(), set()
        for section in AUTOLOAD_SECTIONS:
            dev = section == "autoload-dev"
            table = facts.get(section) or {}
            into = dev_paths if dev else main
            for rank, standard in enumerate(PREFIX_STANDARDS):
                for prefix, directories in (table.get(standard) or {}).items():
                    for directory in directories or ():
                        place = _join(package, directory)
                        if place is None:
                            continue
                        prefixes.append(((rank, -len(prefix), package, len(prefixes)),
                                         [prefix, standard, place, dev, package]))
                        into.add(place)
            for key in _PATH_LISTS:
                for path in table.get(key) or ():
                    if key == "exclude-from-classmap":  # Relative to the manifest, also with a leading /
                        path = str(path).replace("\\", "/").lstrip("/")
                    place = _join(package, path)
                    if place is None:
                        continue
                    model[key].append([place, dev, package])
                    if key == "classmap":
                        into.add(place)
        name = facts.get("name")
        model["packages"][package] = {"name": name if isinstance(name, str) else "",
                                      "directories": sorted(main), "test_directories": sorted(dev_paths)}
    model["prefixes"] = [item for _, item in sorted(prefixes, key=lambda pair: pair[0])]
    return model


def php_package_model(root, entries: Iterable) -> Dict:
    """The package model of scan entries, over the composer.json files on disk under root (find_composer_manifests);
    the empty model when the entries hold no .php file"""
    paths = [str(entry.get("path", "")) for entry in entries or () if isinstance(entry, dict)]
    if not any(path.endswith(PHP_SUFFIX) for path in paths):
        return empty_php_package_model()
    return build_package_model(find_composer_manifests(root, paths) if root is not None else {})


def project_php_packages(project_map: Optional[Dict], root) -> Dict:
    """The package model of scan results: their php_packages when present; otherwise the model of their entries,
    over the composer.json files on disk when the project root is known (without it, the empty model)"""
    project_map = project_map or {}
    model = project_map.get("php_packages")
    if isinstance(model, dict):
        return model
    if root is None:
        return empty_php_package_model()
    return php_package_model(root, project_map.get("files") or [])


def split_import(path: str) -> Tuple[str, str]:
    """(kind, name) of an import path the scan records: ("include", path) for ./x.php, ../x.php, . and ..;
    ("function", name) for function:A\\b and ("const", name) for const:A\\B; ("class", name) otherwise; the name
    without a leading \\"""
    text = str(path)
    if text in (".", "..") or text.startswith(("./", "../")):
        return "include", text
    for prefix, kind in _KIND_PREFIXES:
        if text.startswith(prefix):
            return kind, text[len(prefix):].lstrip("\\")
    return "class", text.lstrip("\\")


def include_target(path: str, importer: str) -> Optional[str]:
    """The project-relative file a PHP include (./x.php, ../x.php, as the scan records it) of the importer names: the
    path relative to the importer's directory, exactly as written (PHP adds no extension and tries no index file);
    None when it leads outside the project"""
    return join_written(posixpath.dirname(_normalize(importer)), str(path).replace("\\", "/"))


def _split_name(name: str) -> Tuple[str, str]:
    """(namespace, last segment) of a qualified name"""
    namespace, _, last = name.rpartition("\\")
    return namespace, last


def _holds(directory: str, path: str) -> bool:
    """Whether a project-relative path is the directory (or file) itself or lies below it ("" holds every path)"""
    return not directory or path == directory or path.startswith(directory + "/")


def _excluded_pattern(place: str) -> PathPattern:
    """The matcher of an exclude-from-classmap path as Composer's autoload generator reads it (globs.PathPattern): *
    matches one or more characters within one path segment and ** one or more characters but a line feed across
    segments, and the path matches as a prefix on a segment boundary (a plain path is a path prefix)"""
    tokens = []
    for part in re.split(r"(\*\*|\*)", place):
        if part == "**":
            tokens += [AnyChar(cross=True, newline=False), Star(cross=True, newline=False)]
        elif part == "*":
            tokens += [AnyChar(cross=False, newline=True), Star(cross=False, newline=True)]
        else:
            tokens += list(part)
    return PathPattern(tokens, end=SEGMENT_END)


# ---------- The closures of the path repositories ----------

def component_closures(packages: Iterable[str], edges: Dict[str, Tuple[str, ...]]
                        ) -> Tuple[Dict[str, int], List[FrozenSet[str]]]:
    """The closures of the path-repository graph (packages, edges: package -> the packages it names), computed once per
    strongly connected component (design section 6; review M1): (package -> its component, component -> the packages
    it reaches, its own included). Tarjan's algorithm, iterative, finishes a component after every component it
    reaches, so each closure is its members and the closures of the components its links lead to, each taken once;
    linear in the packages plus the links but for the union of the closures"""
    index: Dict[str, int] = {}
    low: Dict[str, int] = {}
    stack: List[str] = []
    on_stack: set = set()
    component: Dict[str, int] = {}
    closures: List[FrozenSet[str]] = []
    for start in sorted(packages):
        if start in index:
            continue
        index[start] = low[start] = len(index)
        stack.append(start)
        on_stack.add(start)
        work = [(start, iter(edges.get(start, ())))]
        while work:
            node, pending = work[-1]
            for other in pending:
                if other not in index:
                    index[other] = low[other] = len(index)
                    stack.append(other)
                    on_stack.add(other)
                    work.append((other, iter(edges.get(other, ()))))
                    break
                if other in on_stack:
                    low[node] = min(low[node], index[other])
            else:
                work.pop()
                if work:
                    parent = work[-1][0]
                    low[parent] = min(low[parent], low[node])
                if low[node] == index[node]:
                    _close_component(node, stack, on_stack, edges, component, closures)
    return component, closures


def _close_component(node: str, stack: List[str], on_stack: set, edges: Dict[str, Tuple[str, ...]],
                     component: Dict[str, int], closures: List[FrozenSet[str]]) -> None:
    """Pop the component whose root is node off Tarjan's stack and enter its closure (component_closures)"""
    number = len(closures)
    members = []
    while True:
        item = stack.pop()
        on_stack.discard(item)
        component[item] = number
        members.append(item)
        if item == node:
            break
    reached = {component[other] for item in members for other in edges.get(item, ())} - {number}
    closure = set(members)
    for other in reached:
        closure |= closures[other]
    closures.append(frozenset(closure))
