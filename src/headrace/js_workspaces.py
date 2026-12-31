"""
JS workspaces - the workspaces a JavaScript/TypeScript repository declares, and the files their package names name

A workspace root is a directory, on the way from a scanned JS/TS file up to the project root, that declares packages:
a package.json with workspaces (a list of globs, or a mapping whose packages is one), a pnpm-workspace.yaml with
packages, or a lerna.json with packages; the globs of the files one directory holds count together. The globs are
relative to the root: * and ? stay within one path segment, ** crosses segments, a leading ./ and a trailing / are
dropped, and a glob that starts with ! takes directories out. This is the rule Headrace follows; no package manager is
asked.

A workspace package is a directory found the same way (so a directory the scan skips or .gitignore ignores holds
none, and node_modules is never read) that a glob of its nearest enclosing root names and none of its ! globs, and
whose package.json has a non-empty string name. A package that is itself a root brings its packages into the same
workspace; a root that is no package of another root starts a workspace of its own. A file belongs to the workspace
of the nearest package or root above it.

An import of a JS/TS file that is not relative, does not start with /, a backslash or #, holds no : and is no Node
built-in module (NODE_BUILTIN_MODULES) names a package by its first segment (its first two when it starts with @);
when the importer's workspace has a package of that name, the import is a workspace import, and JsWorkspaceIndex.bases gives
the paths inside the package it may name, in order: the bare name the entry the manifest declares (exports for ".",
then module, then main), then the source entry src/index, then index (a declared entry that is no scanned file, such
as build output, falls through); a subpath s the target exports declares for ./s, then s, then src/s. exports is
read to find a file, never to refuse one: of a mapping of conditions only those Node matches for a plain import or
require without flags (NODE_CONDITIONS) give targets, an array gives its first entry that gives any, and a
declaration file is never one (nor a declared module or main). The import resolver and the layer check read each
base as a relative import is read; a base that ends with / (the package directory itself, or a declared directory
with a slash) is read as that directory's index.

The index also holds the project's import aliases (js_aliases.JsAliasIndex), which come first: JsWorkspaceIndex.steps
gives the paths an import may name by the aliases' steps 1 to 3 and then by the workspace names (step 4), the one
order the import resolver and the layer check read.

The reading of exports targets (_targets, NODE_CONDITIONS, DECLARATION_SUFFIXES) and of the JS/TS paths of files
(_paths) lie in js_aliases, which reads package.json imports targets the same way, and are imported from there.

Depends on the logger, the glob matcher of globs, the suffixes of the table of languages, project_paths, safe_io and
js_aliases only.
"""
import json
import posixpath
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from .js_aliases import (CONFIGURATION_FILES, DECLARATION_SUFFIXES, NODE_CONDITIONS, JsAliasIndex,  # noqa: F401
                         _paths, _targets, js_alias_model, js_alias_signature)
from .globs import SEGMENTS, WHOLE, AnyChar, PathPattern, Star
from .language_suffixes import JS_TS_SUFFIXES
from .log import write_log
from .project_paths import _ancestors, absolute_as_written, ancestor_manifest_signature, join_made
from .repository_files import FILE_KINDS, read_repository_file

PACKAGE_MANIFEST = "package.json"
PNPM_WORKSPACE = "pnpm-workspace.yaml"
LERNA_MANIFEST = "lerna.json"
# The files that declare the packages of a workspace root, in the order a root's declaring file is named
WORKSPACE_MANIFESTS = (PACKAGE_MANIFEST, PNPM_WORKSPACE, LERNA_MANIFEST)
# A larger manifest is not used
_MAX_MANIFEST_BYTES = FILE_KINDS["js_manifest"].cap
# The Node built-in modules a bare import names (Node.js 22, module.builtinModules, without the modules that exist
# only with the node: prefix: sea, sqlite, test, test/reporters, whose bare names name packages); an import of one is
# never a workspace import, as Node loads the built-in whatever a workspace holds (review F6, ruled 2026-11-25)
NODE_BUILTIN_MODULES = frozenset((
    "_http_agent", "_http_client", "_http_common", "_http_incoming", "_http_outgoing", "_http_server",
    "_stream_duplex", "_stream_passthrough", "_stream_readable", "_stream_transform", "_stream_wrap",
    "_stream_writable", "_tls_common", "_tls_wrap", "assert", "assert/strict", "async_hooks", "buffer",
    "child_process", "cluster", "console", "constants", "crypto", "dgram", "diagnostics_channel", "dns",
    "dns/promises", "domain", "events", "fs", "fs/promises", "http", "http2", "https", "inspector",
    "inspector/promises", "module", "net", "os", "path", "path/posix", "path/win32", "perf_hooks", "process",
    "punycode", "querystring", "readline", "readline/promises", "repl", "stream", "stream/consumers",
    "stream/promises", "stream/web", "string_decoder", "sys", "timers", "timers/promises", "tls", "trace_events",
    "tty", "url", "util", "util/types", "v8", "vm", "wasi", "worker_threads", "zlib"))
# The glob characters Headrace does not read (a class, a brace list): such a glob is reported and names nothing
_UNREAD_GLOB_CHARACTERS = frozenset("[]{}")
_NOT_USED = FILE_KINDS["js_manifest"].what  # its row's words (repository_files)
# A file a guarded path names: the path itself or with a JS/TS suffix
_GUARD_SUFFIXES = ("",) + JS_TS_SUFFIXES


def _join(directory: str, name: str) -> str:
    return f"{directory}/{name}" if directory else name


def _read(root, rel: str) -> Optional[str]:
    """The text of the file at rel under root; None when there is none. Only a regular file is read, by the one
    reader of repository files (looked at before it is opened, opened non-blocking), so a named pipe or a device
    never blocks; one that is no regular file, cannot be read, or is larger than the size cap is logged as a warning
    (with its project-relative path only) and not used"""
    read = read_repository_file(root, rel, FILE_KINDS["js_manifest"]._replace(cap=_MAX_MANIFEST_BYTES))
    if read.refusal is not None:
        if not read.absent:
            write_log(read.refusal.warning(_NOT_USED), "warning")
        return None
    return read.data.decode("utf-8", errors="replace").lstrip("\ufeff")


def _mapping(root, rel: str, parse: Callable[[str], object]) -> Optional[Dict]:
    """The mapping the manifest at rel holds; None when there is no such file. One that cannot be parsed, or holds
    no mapping, is logged as a warning and not used"""
    text = _read(root, rel)
    if text is None:
        return None
    try:
        data = parse(text)
    except (ValueError, RecursionError, _yaml_error()) as error:
        from .yaml_reading import ExpansionError
        if isinstance(error, ExpansionError) and not error.endless:
            from .budgets import say_over_budget
            say_over_budget(rel, "yaml aliases", _NOT_USED, kind="pnpm-workspace.yaml",
                            held=FILE_KINDS["js_manifest"].cap)
            return None
        data = None
    if not isinstance(data, dict):
        write_log(f"cannot parse {rel}; {_NOT_USED}", "warning")
        return None
    return data


def _yaml_error() -> type:
    import yaml
    return yaml.YAMLError


def _parse_yaml(text: str):
    """pnpm-workspace.yaml read with the bound on what its aliases expand it to: the manifest cap (budgets.TABLE,
    "yaml aliases")"""
    from .yaml_reading import BoundedSafeLoader, load_yaml

    class _ManifestLoader(BoundedSafeLoader):
        budget_kind, budget_cap = "pnpm-workspace.yaml", FILE_KINDS["js_manifest"].cap

    return load_yaml(text, _ManifestLoader)


def _globs(value) -> Optional[List[str]]:
    """The globs of a declaration (its string items); None for a value that is no list"""
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else None


def _declared(root, directory: str, package: Optional[Dict]) -> Optional[Dict]:
    """The workspace root a directory is: {"manifest": the first file of WORKSPACE_MANIFESTS that declares packages,
    "globs": the globs of every such file together}; None for a directory that declares none. package is the
    mapping of its package.json (None for none)"""
    workspaces = (package or {}).get("workspaces")
    found = [(PACKAGE_MANIFEST, _globs(workspaces.get("packages") if isinstance(workspaces, dict) else workspaces))]
    for name, parse in ((PNPM_WORKSPACE, _parse_yaml), (LERNA_MANIFEST, json.loads)):
        data = _mapping(root, _join(directory, name), parse)
        found.append((name, _globs((data or {}).get("packages"))))
    declaring = [(name, globs) for name, globs in found if globs]  # an empty list declares no workspace
    if not declaring:
        return None
    return {"manifest": _join(directory, declaring[0][0]), "globs": [glob for _, globs in declaring for glob in globs]}


def _glob_regex(glob: str) -> PathPattern:
    """The matcher of one workspace glob (without its !; globs.PathPattern, the whole path): * and ? within one
    segment, **/ zero or more whole segments, any other ** any characters but a line feed, a leading ./ and a trailing /
    dropped"""
    text = glob.strip()
    text = text[2:] if text.startswith("./") else text
    text, tokens, index = text.rstrip("/"), [], 0
    while index < len(text):
        if text.startswith("**/", index):
            tokens, index = tokens + [SEGMENTS], index + 3
        elif text.startswith("**", index):
            tokens, index = tokens + [Star(cross=True, newline=False)], index + 2
        elif text[index] == "*":
            tokens, index = tokens + [Star(cross=False, newline=True)], index + 1
        elif text[index] == "?":
            tokens, index = tokens + [AnyChar(cross=False, newline=True)], index + 1
        else:
            tokens, index = tokens + [text[index]], index + 1
    return PathPattern(tokens, end=WHOLE)


def _read_globs(globs: Iterable[str], manifest: str) -> List[str]:
    """The globs Headrace reads; each glob with a character class or a brace list is reported once (with its manifest)
    and left out: it names no directory"""
    found = []
    for glob in globs:
        if _UNREAD_GLOB_CHARACTERS & set(glob):
            write_log(f"the workspace glob '{glob}' of {manifest} holds [...] or {{...}}, which Headrace does not read; "
                      "it names no directory", "warning")
        else:
            found.append(glob)
    return found


def _matchers(globs: Iterable[str]) -> List[PathPattern]:
    """The matchers of globs without their !; one that is absolute as written (project_paths.absolute_as_written, the
    blanks around it dropped as _glob_regex drops them) names no directory, so it is left out"""
    return [_glob_regex(glob) for glob in globs if not absolute_as_written(glob.strip())]


def _names(globs: Iterable[str]) -> Callable[[str], bool]:
    """Whether a path (relative to the root) is named by one of the globs and by none of the ! globs"""
    wanted = _matchers(glob for glob in globs if not glob.startswith("!"))
    unwanted = _matchers(glob[1:] for glob in globs if glob.startswith("!"))

    def named(rel: str) -> bool:
        return any(glob.match(rel) for glob in wanted) and not any(glob.match(rel) for glob in unwanted)
    return named


def _exports(value) -> Dict[str, List[str]]:
    """{subpath key: its string targets in written order} of a package.json exports value: a mapping whose keys all
    start with . maps subpaths; a string or a mapping of conditions is the target of "." """
    if isinstance(value, dict) and value and all(str(key).startswith(".") for key in value):
        return {str(key): _targets(target) for key, target in value.items()}
    targets = _targets(value)
    return {".": targets} if targets else {}


def empty_js_workspace_model() -> Dict:
    """The workspace model of a project that declares no workspace"""
    return {"roots": {}, "packages": {}}


def _enclosing(directory: str, roots: Dict) -> Optional[str]:
    """The nearest workspace root strictly above directory; None for none"""
    while directory:
        directory = posixpath.dirname(directory)
        if directory in roots:
            return directory
    return None


def js_workspace_model(root, files: Iterable) -> Dict:
    """The workspace model of the JS/TS files given (paths or scan entries), read from the manifests on the way from
    each up to the project root root: {"roots": {directory ("" for the project root): {"manifest": the declaring
    file, "globs": [...]}}, "packages": {directory: {"name", "root": its nearest enclosing root, "entries": the
    module and main it declares, "exports": {subpath key: [targets]}}}}; the empty model without root, without
    such files, or when no directory declares a workspace. A name two packages of one workspace declare is logged
    as a warning; the first in path order has it"""
    directories = _ancestors(_paths(files)) if root is not None else []
    manifests = {directory: _mapping(root, _join(directory, PACKAGE_MANIFEST), json.loads)
                 for directory in directories}
    roots = {}
    for directory in directories:
        declared = _declared(root, directory, manifests[directory])
        if declared is not None:
            roots[directory] = declared
    if not roots:
        return empty_js_workspace_model()
    named = {directory: _names(_read_globs(record["globs"], record["manifest"])) for directory, record in roots.items()}
    packages = {}
    for directory in directories:
        owner, manifest = _enclosing(directory, roots), manifests[directory] or {}
        name = manifest.get("name")
        if owner is None or not isinstance(name, str) or not name:
            continue
        if named[owner](directory[len(owner) + 1:] if owner else directory):
            packages[directory] = {
                "name": name, "root": owner, "exports": _exports(manifest.get("exports")),
                "entries": [manifest[key] for key in ("module", "main") if isinstance(manifest.get(key), str)
                            and not manifest[key].endswith(DECLARATION_SUFFIXES)]}
    model = {"roots": roots, "packages": packages}
    _warn_of_names_declared_twice(JsWorkspaceIndex(model))
    return model


def _warn_of_names_declared_twice(index: "JsWorkspaceIndex") -> None:
    for directory in sorted(index.packages):
        first = index.directory_of(index.packages[directory]["name"], directory)
        if first != directory:
            write_log(f"the workspace package name '{index.packages[directory]['name']}' is declared in {first} and "
                      f"in {directory}; an import of it names {first}", "warning")


class JsWorkspaceIndex:
    """The lookup of a workspace model (js_workspace_model): the package an import names for an importer
    (package_of) and the paths inside it the import may name (bases), each in constant time once a directory and
    an import have been seen; with the project's aliases (aliases: an alias model, js_aliases.js_alias_model), the
    paths of every step in order (steps)"""

    def __init__(self, model: Optional[Dict] = None, aliases: Optional[Dict] = None):
        model = model if isinstance(model, dict) else {}
        self.model = model
        self.aliases = JsAliasIndex(aliases)
        self.roots: Dict[str, Dict] = dict(model.get("roots") or {})
        packages = model.get("packages") or {}
        self.packages: Dict[str, Dict] = {directory: record for directory, record in packages.items()
                                          if isinstance(record, dict)}
        # {workspace (its outermost root): {package name: the first directory in path order that declares it}}
        self._by_name: Dict[str, Dict[str, str]] = {}
        for directory in sorted(self.packages):
            record = self.packages[directory]
            self._by_name.setdefault(self._top(str(record.get("root") or "")), {}).setdefault(
                str(record.get("name") or ""), directory)
        self._workspaces: Dict[str, Optional[str]] = {}
        self._bases: Dict[Tuple[str, str], List[str]] = {}

    def _top(self, root: str) -> str:
        """The workspace of a root: the outermost root it belongs to through the packages that are roots"""
        seen = set()
        while root in self.packages and root not in seen:
            seen.add(root)
            root = str(self.packages[root].get("root") or "")
        return root

    def workspace_of(self, directory: str) -> Optional[str]:
        """The workspace of a directory: that of the nearest package or root at or above it; None for none. Read up
        the parents in a loop (a directory of any depth, 17-22), each directory passed on the way recorded with it"""
        passed: List[str] = []
        while directory not in self._workspaces:
            passed.append(directory)
            if directory in self.packages:
                found = self._top(str(self.packages[directory].get("root") or ""))
                break
            if directory in self.roots:
                found = self._top(directory)
                break
            parent = posixpath.dirname(directory)
            if not directory or parent == directory:
                found = None
                break
            directory = parent
        else:
            found = self._workspaces[directory]
        for each in passed:
            self._workspaces[each] = found
        return found

    def directory_of(self, name: str, directory: str) -> Optional[str]:
        """The directory of the package called name in the workspace of directory; None for none"""
        workspace = self.workspace_of(directory)
        return None if workspace is None else self._by_name.get(workspace, {}).get(name)

    def package_of(self, imp: str, importer: str) -> Optional[Tuple[str, str]]:
        """(the directory of the workspace package, the subpath, "" for none) an import of a JS/TS importer names;
        None when it names no package of the importer's workspace (a relative import, one that starts with /, \\ or #
        or holds a :, a name the workspace does not have, an importer of no workspace or of another language)"""
        if not self._by_name or not imp or absolute_as_written(imp) or imp[0] == "#" or ":" in imp \
                or not importer.endswith(JS_TS_SUFFIXES) \
                or imp in (".", "..") or imp.startswith(("./", "../")) or imp in NODE_BUILTIN_MODULES:
            return None
        parts = imp.split("/")
        count = 2 if imp[0] == "@" else 1
        directory = self.directory_of("/".join(parts[:count]), posixpath.dirname(importer))
        return None if directory is None else (directory, "/".join(parts[count:]))

    def bases(self, imp: str, importer: str) -> Optional[List[str]]:
        """The project-relative paths inside the package that a workspace import may name, in the order they are
        tried, each to be read as a relative import is read (the name as written, the extensions, an index); None
        for an import that names no workspace package"""
        found = self.package_of(imp, importer)
        if found is None:
            return None
        if found not in self._bases:
            self._bases[found] = self._package_bases(*found)
        return self._bases[found]

    def steps(self, imp: str, importer: str) -> List[Tuple[str, Optional[str]]]:
        """[(a path the import may name, the path its first segment must name for the layer check, or None)] in the
        order of the rule: the aliases' steps 1 to 3 (js_aliases.JsAliasIndex.steps), then the workspace names"""
        return self.aliases.steps(imp, importer) + [(base, None) for base in self.bases(imp, importer) or ()]

    def reads(self, imp: str, importer: str) -> bool:
        """Whether an alias or a workspace name gives the import a path (forbidden_packages judges it as written)"""
        return bool(self.aliases.steps(imp, importer)) or self.package_of(imp, importer) is not None

    def layer_bases(self, imp: str, importer: str, files, directories) -> List[str]:
        """The paths of steps the layer check of an import that names no file takes, in order: a path whose first
        segment must name something counts only when that is a directory (directories) or a file (files, None when
        the project's files are unknown: every path counts) of the project"""
        return [base for base, guard in self.steps(imp, importer) if guard is None or files is None
                or guard in directories or any(guard + ext in files for ext in _GUARD_SUFFIXES)]

    def _package_bases(self, directory: str, subpath: str) -> List[str]:
        """The bases of a package's import (bases). A target of exports, a module and a main that is absolute as written
        (project_paths.absolute_as_written) names nothing; the subpath is the import's, a name in the package"""
        record = self.packages[directory]
        exports = record.get("exports") if isinstance(record.get("exports"), dict) else {}
        if subpath:
            paths = _export_targets(exports, "./" + subpath) + [subpath, "src/" + subpath]
        else:
            entries = [str(entry) for entry in record.get("entries") or () if not absolute_as_written(entry)]
            paths = _export_targets(exports, ".") + entries + ["src/index", "index"]
        bases = []
        for path in paths:
            base = join_made(directory, path)
            if base is None or (base != directory and not base.startswith(directory + "/")):
                continue  # it leaves the package
            if base == directory or path.endswith("/"):
                base += "/"  # a directory, read as a relative import of it reads it: its index only
            if base not in bases:
                bases.append(base)
        return bases


def _export_targets(exports: Dict, key: str) -> List[str]:
    """The targets an exports map ({subpath key: [targets]}) declares for a subpath key: those of the exact key, then
    those of each key with one * that matches, the longest prefix first, the * replaced in the target. A target that is
    absolute as written, before its * is replaced, names nothing"""
    found = [str(target) for target in exports.get(key) or () if not absolute_as_written(target)]
    patterns = []
    for pattern, targets in exports.items():
        prefix, star, suffix = str(pattern).partition("*")
        if star and "*" not in suffix and key.startswith(prefix) and key.endswith(suffix) \
                and len(key) >= len(prefix) + len(suffix):
            patterns.append((-len(prefix), pattern, key[len(prefix):len(key) - len(suffix)], targets))
    for _, _, middle, targets in sorted(patterns, key=lambda item: item[:2]):
        found += [str(target).replace("*", middle) for target in targets or () if not absolute_as_written(target)]
    return found


def scan_built(project_map: Dict) -> bool:
    """Whether a scan built these results (a scan writes the keys of the language set, project_map.
    _add_language_set): such results hold js_workspaces exactly when the project declares a workspace"""
    return "subprojects" in project_map and "project_languages" in project_map


def js_index_of_project(project_map: Dict, root) -> JsWorkspaceIndex:
    """The index of scan results: over their js_workspaces and js_aliases; for results a scan built, the empty index
    of a model they do not hold; for others (a hand-made mapping of files) over the files on disk when root is
    given"""
    model, aliases = project_map.get("js_workspaces"), project_map.get("js_aliases")
    if not scan_built(project_map) and root is not None:
        files = project_map.get("files") or ()
        model = model if isinstance(model, dict) else js_workspace_model(root, files)
        aliases = aliases if isinstance(aliases, dict) else js_alias_model(root, files)
    return JsWorkspaceIndex(model, aliases)


def js_index_of_scan(project_map: Dict, files, given: Optional[Callable[[], JsWorkspaceIndex]]) -> JsWorkspaceIndex:
    """The index a checker resolves through: over the js_workspaces and js_aliases of the scan results; for results
    a scan built, the empty index of a model they do not hold; for others, the index of the resolution context given
    to the checker (given, a callable; None for none)"""
    model, aliases = project_map.get("js_workspaces"), project_map.get("js_aliases")
    if isinstance(model, dict) or isinstance(aliases, dict) or scan_built(project_map) or given is None:
        return JsWorkspaceIndex(model, aliases)
    return given()


def js_manifest_signature(root, paths, aliases: bool = True) -> tuple:
    """(path, size, mtime_ns) of every workspace manifest and configuration file on the way from each of the JS/TS
    paths up to the root and of every file the configurations' chains name (js_aliases.js_alias_signature), so that an
    edit, addition or removal of one alone rebuilds the scan results; with aliases false (scan.js_aliases off) the
    configuration files on the ways are looked at by size and date only, and no alias source is opened"""
    if not aliases:
        return ancestor_manifest_signature(root, paths, WORKSPACE_MANIFESTS + CONFIGURATION_FILES)
    return ancestor_manifest_signature(root, paths, WORKSPACE_MANIFESTS) + js_alias_signature(root, paths)


# The files the JS/TS index reads besides the source files: the workspace manifests and the configuration files
JS_INDEX_MANIFESTS = WORKSPACE_MANIFESTS + CONFIGURATION_FILES
