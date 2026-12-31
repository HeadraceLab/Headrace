"""
PHP packages - the Composer package model of a project's composer.json manifests, and PHP import resolution

The model is read from the composer.json files on the way from each .php file up to the project root
(find_composer_manifests; a composer.json below a directory named vendor is never read), each one a package: its
name, and the psr-4, psr-0, classmap and files tables of its autoload and autoload-dev sections (parse_manifest).
build_package_model places every path of those tables relative to the project root (a path that leads outside the
project is left out) and gives the prefixes, the classmap paths and the autoloaded files of every package; a nested
package (a monorepo package, a path repository) is a package of its own. A file sees its own package, the packages
enclosing it and their "type": "path" repository packages, transitively (design section 6 of the multi-language
milestone); only their classmaps, prefixes, functions and constants resolve its imports, so the root's PSR-4 may
still cover a nested package's directory, and a name only an unrelated package would own is external.

PhpPackageIndex resolves the imports the scan records (php_symbols: \\ kept, groups expanded, aliases dropped,
function: and const: for those kinds, includes as ./x.php or ../x.php relative to the file) for an importer:
- a class import A\\B\\C, in the order Composer's class loader tries them: the class index (the files of the classmap
  paths and the autoloaded files of the files tables that declare A\\B\\C, the first in path order), then every
  PSR-4 prefix longest first (the empty PSR-4 prefix last among them), then every PSR-0 prefix longest first, of one
  standard and length in package and then written order (PSR-4 maps the rest of the name below the prefix to
  <dir>/B/C.php; PSR-0 maps the whole name to <dir>/A/B/C.php, with _ in the class name read as a directory
  separator); of the prefixes, the first file that exists in the scan and, when its scan entry records a namespace,
  declares the namespace A\\B and a type C (so that a stale path does not link to an unrelated file);
- a name that reaches no file is the project's own (internal, it reaches no file) when its namespace A\\B, or a
  namespace below it, is declared by a scanned file the importer sees (a bare name A: when A or a namespace below it
  is), or when a prefix of the project the importer sees (any prefix but the empty one; an autoload-dev one for a
  test importer only) that matches the name on a segment boundary (\\, or for PSR-0 also _, unless the prefix ends
  in one) maps it into a directory that holds a scanned PHP file the importer sees; anything else is external (a
  vendor/ package, also one whose namespace lies under a prefix of the project such as Composer\\Pcre under
  Composer\\, or a global class such as Exception);
- a function: or const: import: the files that declare that free function (by namespace, the function name in any
  case) or namespace-level constant (const NAME in the namespace, or a define of the fully qualified name), the
  autoloaded files (the files tables) first when some of them declare it; otherwise the project's own or external
  by the rule above;
- an include (./x.php, ../x.php): the file of exactly that path relative to the importer's directory (include_target:
  no extension added, no index file), always internal;
- a non-test importer never resolves into the autoload-dev paths of the packages (the main-only view: a path whose
  nearest autoload path is an autoload-dev one only); a test importer (one in such a path, or a PHP test path, see
  php_symbols.is_php_test_path) sees both.

Depends only on the logger and php_symbols, so the scanner, the import resolver and the dependency checker can all
use it.
"""

import posixpath
from typing import Dict, Iterable, List, Optional, Tuple

from .budgets import PrefixIndex
from .log import write_log  # noqa: F401  (kept from before the split)
from .php_symbols import is_php_test_path, php_lower
from .php_composer import (  # noqa: F401  (re-exported: moved to php_composer)
    AUTOLOAD_SECTIONS, COMPOSER_MANIFEST, PHP_SUFFIX, PREFIX_STANDARDS, _KIND_PREFIXES, _MAX_MANIFEST_BYTES,
    _PATH_LISTS, _VENDOR, _autoload, _empty_autoload, _empty_manifest, _excluded_pattern, _holds, _join, _normalize,
    _paths, _read_manifest, _split_name, build_package_model, empty_php_package_model, find_composer_manifests,
    include_target, parse_manifest, php_package_model, project_php_packages, split_import)
from .php_visibility import _PackageVisibility


# ---------- The package model ----------


# ---------- Resolution ----------


def _note_autoload_paths(prefixes: List[Tuple[str, str, str, bool]], model: Dict,
                         autoload_paths: Dict[str, set]) -> None:
    """The dev flags of each autoload path: the prefix directories, the classmap paths and the autoloaded files
    (part of PhpPackageIndex.__init__)"""
    for _, _, directory, dev in prefixes:
        autoload_paths.setdefault(directory, set()).add(dev)
    for key in ("classmap", "files"):
        for item in model.get(key) or ():
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                autoload_paths.setdefault(str(item[0]), set()).add(bool(item[1]))


def _note_functions(entry: Dict, namespace: str, path: str, functions_of: Dict[Tuple[str, str], List[str]]) -> None:
    """The (namespace, name) of the free functions a file declares, both in lower case, noted with its path (part of
    PhpPackageIndex.__init__)"""
    functions = {(php_lower(namespace), php_lower(str(name))) for name in entry.get("top_level_functions") or ()}
    functions |= {(php_lower(str(pair[1])), php_lower(str(pair[0]))) for pair in entry.get("exported_functions") or ()
                  if isinstance(pair, (list, tuple)) and len(pair) >= 2}
    for key in sorted(functions):
        functions_of.setdefault(key, []).append(path)


def _note_constants(entry: Dict, namespace: str, path: str, constants_of: Dict[Tuple[str, str], List[str]]) -> None:
    """The (namespace, name) of the namespace-level constants a file declares, noted with its path once (part of
    PhpPackageIndex.__init__)"""
    for constant in entry.get("constants") or ():
        constant = str(constant)
        if "::" in constant:
            continue
        key = _split_name(constant[1:]) if constant.startswith("\\") else (namespace, constant)
        files = constants_of.setdefault(key, [])
        if not files or files[-1] != path:  # the files come one after another: each once without a list search (R-E)
            files.append(path)


class PhpPackageIndex(_PackageVisibility):
    """The autoload tables of a project's Composer packages (a package model, see build_package_model) and what the
    importers' imports resolve to (see the module docstring for the rules). entries are the scan entries of the
    project's files: a file must be one of them to be reached, and their namespace, classes, exported_types,
    top_level_functions, exported_functions and constants say what each file declares. imports (project_map
    ["imports"]) are taken for the shape of the other indexes and not read: PHP has no re-exports."""

    def __init__(self, model: Optional[Dict] = None, entries: Iterable = (),
                 imports: Optional[Dict[str, Iterable[str]]] = None):
        self._model = model if isinstance(model, dict) else empty_php_package_model()
        self._entries: Dict[str, Dict] = {}
        for entry in entries or ():
            if isinstance(entry, dict) and entry.get("path"):
                self._entries[_normalize(entry["path"])] = entry
        self._prefixes: List[Tuple[str, str, str, bool]] = []
        for item in self._model.get("prefixes") or ():
            if isinstance(item, (list, tuple)) and len(item) >= 4:
                self._prefixes.append((str(item[0]), str(item[1]), str(item[2]), bool(item[3])))
        self._index_prefixes()
        # Autoload path -> the set of its dev flags (an autoload path of both sections counts as main)
        self._autoload_paths: Dict[str, set] = {}
        _note_autoload_paths(self._prefixes, self._model, self._autoload_paths)
        self._autoloaded = {str(item[0]) for item in self._model.get("files") or ()
                            if isinstance(item, (list, tuple)) and item}
        self._dev_cache: Dict[str, bool] = {}
        # Fully qualified type name -> the files of the classmap paths and the autoloaded files that declare it;
        # (namespace, name) of the free functions (both in lower case) and of the namespace-level constants -> the
        # files that declare them
        self._classmap: Dict[str, List[str]] = {}
        self._functions: Dict[Tuple[str, str], List[str]] = {}
        self._constants: Dict[Tuple[str, str], List[str]] = {}
        # The namespaces the PHP files declare, each kept once and answering for every namespace above it too
        # (budgets.PrefixIndex; repair line R-E, 16-4: every prefix was kept as a new string), and the directories that
        # hold a PHP file at any depth: of every file, and of the files outside the autoload-dev paths only (what a
        # non-test importer sees)
        self._namespaces: Dict[bool, PrefixIndex] = {True: PrefixIndex("\\"), False: PrefixIndex("\\")}
        self._held: Dict[bool, set] = {True: set(), False: set()}
        classmap, autoloaded_files, excluded = ([str(item[0]) for item in self._model.get(key) or ()
                                                 if isinstance(item, (list, tuple)) and item]
                                                for key in _PATH_LISTS)
        excluded_patterns = [_excluded_pattern(place) for place in excluded if place]
        self._init_visibility()
        for path in sorted(self._entries):
            entry = self._entries[path]
            if not path.endswith(PHP_SUFFIX):
                continue
            namespace = str(entry.get("namespace") or "")
            self._note_namespaces(path, entry)
            if any(_holds(place, path) for place in autoloaded_files) or (
                    any(_holds(place, path) for place in classmap)
                    and not any(pattern.match(path) for pattern in excluded_patterns)):
                for name in sorted(self._type_names(entry)):
                    self._classmap.setdefault(name, []).append(path)
            _note_functions(entry, namespace, path, self._functions)
            _note_constants(entry, namespace, path, self._constants)

    def _note_namespaces(self, path: str, entry: Dict) -> None:
        """Record the namespaces a PHP file declares (its namespace and those of its exported names), which answer for
        every namespace above them too, and the directories that hold the file"""
        declared = {str(entry.get("namespace") or "")}
        for field in ("exported_types", "exported_functions"):
            declared |= {str(pair[1]) for pair in entry.get(field) or ()
                         if isinstance(pair, (list, tuple)) and len(pair) >= 2}
        views = (True,) if self._dev(path) else (True, False)
        for view in views:
            self._namespaces[view].update(declared)
        self._note_package_namespaces(path, declared, views)
        for view in views:
            held, directory = self._held[view], posixpath.dirname(path)
            while directory not in held:
                held.add(directory)
                if not directory:
                    break
                directory = posixpath.dirname(directory)

    @staticmethod
    def _type_names(entry: Dict) -> set:
        """The fully qualified names of the class-like types a scan entry declares: each of its exported_types in
        its own namespace, every other one of its classes in the entry's namespace"""
        namespace = str(entry.get("namespace") or "")
        names, placed = set(), set()
        for pair in entry.get("exported_types") or ():
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                placed.add(str(pair[0]))
                names.add(f"{pair[1]}\\{pair[0]}" if pair[1] else str(pair[0]))
        for name in entry.get("classes") or ():
            if str(name) not in placed:
                names.add(f"{namespace}\\{name}" if namespace else str(name))
        return names

    @property
    def model(self) -> Dict:
        """The package model the index was built from"""
        return self._model

    def _dev(self, path: str) -> bool:
        """Whether a path lies in the autoload-dev paths only: its nearest autoload path (the path itself or a
        directory holding it) is an autoload-dev one and no autoload one"""
        known = self._dev_cache.get(path)
        if known is not None:
            return known
        found, place = False, path
        while True:
            flags = self._autoload_paths.get(place)
            if flags is not None:
                found = flags == {True}
                break
            if not place:
                break
            place = posixpath.dirname(place)
        self._dev_cache[path] = found
        return found

    def in_test_directories(self, path: str) -> bool:
        """Whether a file (a project-relative path) lies in the autoload-dev paths only: its nearest autoload path is an
        autoload-dev one and no autoload one (see _dev), whatever its name"""
        return self._dev(_normalize(path))

    def is_test_path(self, path: str) -> bool:
        """Whether a file (a project-relative path) is test code for resolution: it lies in the autoload-dev paths
        only (see _dev), or it is a PHP test path (php_symbols.is_php_test_path)"""
        rel = _normalize(path)
        parts = rel.split("/")
        return self._dev(rel) or is_php_test_path(parts[:-1], parts[-1])

    def test_directories(self) -> List[str]:
        """The autoload-dev paths of every package (PSR-4 and PSR-0 directories, classmap paths), sorted"""
        return sorted({place for package in (self._model.get("packages") or {}).values() if isinstance(package, dict)
                       for place in package.get("test_directories") or ()})

    def locations(self, path: str) -> List[Tuple[str, str, bool]]:
        """Where the autoload prefixes place a file (a project-relative path, in the scan or not): (package
        directory, the namespace its place gives, whether from autoload-dev) for every PSR-4 and PSR-0 directory
        that holds it, the deepest directory first; empty for a file no prefix covers"""
        rel = _normalize(path)
        found = []
        for item in self._model.get("prefixes") or ():
            if not isinstance(item, (list, tuple)) or len(item) < 5:
                continue
            prefix, standard, directory, dev, package = str(item[0]), item[1], str(item[2]), bool(item[3]), item[4]
            if not _holds(directory, rel) or rel == directory:
                continue
            below = posixpath.dirname(rel[len(directory) + 1:] if directory else rel)
            segments = "\\".join(below.split("/")) if below else ""
            namespace = (prefix + segments if standard == "psr-4" else segments).rstrip("\\")
            found.append((-directory.count("/") - bool(directory), str(package), namespace, dev))
        return [(package, namespace, dev) for _, package, namespace, dev in sorted(set(found))]

    def _declares(self, path: str, name: str) -> bool:
        """Whether the file a prefix maps a class name to declares it: always when its entry records no namespace
        (or there is no entry), otherwise when the entry declares the namespace and the type"""
        entry = self._entries.get(path)
        if entry is None or not entry.get("namespace"):
            return True
        return name in self._type_names(entry)

    def _candidate(self, prefix: str, standard: str, directory: str, name: str) -> str:
        if standard == "psr-4":
            rest = name[len(prefix):].replace("\\", "/")
        else:
            namespace, last = _split_name(name)
            rest = (namespace.replace("\\", "/") + "/" if namespace else "") + last.replace("_", "/")
        return posixpath.join(directory, rest + PHP_SUFFIX) if directory else rest + PHP_SUFFIX

    @staticmethod
    def _on_boundary(prefix: str, standard: str, name: str) -> bool:
        """Whether a prefix matches a qualified name on a segment boundary: the name is the prefix (without its
        trailing \\), or continues it after a \\ (for PSR-0 also after a _), or the prefix ends in one"""
        if name + "\\" == prefix:
            return True
        if not name.startswith(prefix):
            return False
        separators = ("\\", "_") if standard == "psr-0" else ("\\",)
        rest = name[len(prefix):]
        return prefix.endswith(separators) or not rest or rest.startswith(separators)

    def _index_prefixes(self) -> None:
        """Prefix -> the numbers of its rows in _prefixes, and the distinct prefix lengths, sorted: a name is looked
        up by its leading parts of those lengths rather than tried against every prefix (_prefix_rows_of)"""
        self._rows_of_prefix: Dict[str, List[int]] = {}
        for number, row in enumerate(self._prefixes):
            self._rows_of_prefix.setdefault(row[0], []).append(number)
        self._prefix_lengths = sorted({len(prefix) for prefix in self._rows_of_prefix})

    def _prefix_rows_of(self, name: str, whole: bool = False) -> List[Tuple[Tuple[str, str, str, bool], str]]:
        """The (prefix row, package) of every prefix the name starts with (the empty one included; with whole also
        the name followed by a \\), in Composer's order (that of _prefixes)"""
        numbers = []
        for length in self._prefix_lengths:
            if length > len(name):
                break
            numbers.extend(self._rows_of_prefix.get(name[:length], ()))
        if whole:
            numbers.extend(self._rows_of_prefix.get(name + "\\", ()))
        return [(self._prefixes[number], self._prefix_packages[number]) for number in sorted(numbers)]

    def _own(self, name: str, tests: bool, view=None) -> bool:
        """Whether a qualified name that reaches no file is the project's own (see the module docstring): its namespace
        (a bare name: the name itself) is a namespace a file the importer sees declares or lies above one, or a prefix
        of the project the importer sees (the empty one excluded; an autoload-dev one for a test importer only) maps
        it into a directory that holds a PHP file the importer sees"""
        namespace, _ = _split_name(name)
        if self._sees_namespace(view, namespace or name, tests):
            return True
        for (prefix, standard, directory, dev), package in self._prefix_rows_of(name, whole=True):
            if not prefix or (dev and not tests) or not self._on_boundary(prefix, standard, name):
                continue
            if not self._in_view(view, package):
                continue
            if name + "\\" == prefix:
                place = directory
            else:
                place = posixpath.dirname(self._candidate(prefix, standard, directory, name))
            if place in self._held[tests]:
                return True
        return False

    def _class_file(self, name: str, tests: bool, view) -> Optional[str]:
        """The file the first prefix a class name starts with maps it to, when that file is scanned, declares the
        name and is visible to the importer; None for none"""
        for (prefix, standard, directory, dev), package in self._prefix_rows_of(name):
            if (dev and not tests) or name == prefix:
                continue
            if not self._in_view(view, package):
                continue
            candidate = self._candidate(prefix, standard, directory, name)
            # a prefix of a package the importer sees reaches the files below it (the root package's autoload
            # keeps a monorepo linked)
            if candidate in self._entries and self._declares(candidate, name) and (tests or not self._dev(candidate)):
                return candidate
        return None

    def resolve(self, path: str, importer: str) -> Tuple[bool, List[str]]:
        """(whether an import path of the importer, a project-relative path, is the project's own, the project files
        it reaches) by the rules of the module docstring"""
        importer = _normalize(importer)
        kind, name = split_import(path)
        if kind == "include":
            target = include_target(name, importer)
            return True, [target] if target is not None and target in self._entries else []
        if not name:
            return False, []
        tests = self.is_test_path(importer)
        view = self._view(importer)

        def visible(files: Iterable[str]) -> List[str]:
            return [file for file in files if (tests or not self._dev(file)) and self._sees_file(view, file)]

        if kind == "class":
            found = visible(self._classmap.get(name, ()))
            if found:
                return True, found[:1]
            candidate = self._class_file(name, tests, view)
            if candidate is not None:
                return True, [candidate]
        else:
            namespace, last = _split_name(name)
            if kind == "function":
                found = visible(self._functions.get((php_lower(namespace), php_lower(last)), ()))
            else:
                found = visible(self._constants.get((namespace, last), ()))
            autoloaded = [file for file in found if file in self._autoloaded]
            found = autoloaded or found
        if found:
            return True, sorted(found)
        return self._own(name, tests, view), []

    def targets(self, path: str, importer: str) -> List[str]:
        """The project files an import path of the importer (a project-relative path) reaches, without the importer
        itself: one file for a class import and an include, the declaring files for a function or constant import,
        none for an external path and for an internal one that names nothing found"""
        importer = _normalize(importer)
        return [found for found in self.resolve(path, importer)[1] if found != importer]

    def is_external(self, path: str, importer: str = "") -> bool:
        """Whether an import path of the importer lies outside the project (see the module docstring)"""
        return not self.resolve(path, importer)[0]
