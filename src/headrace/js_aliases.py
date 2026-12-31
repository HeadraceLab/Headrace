"""
JS aliases - the import aliases a JavaScript/TypeScript project declares in its tsconfig.json or jsconfig.json (paths
and baseUrl) and in its package.json (imports), and the paths an import through one may name

The configuration of a JS/TS file is the nearest directory, on the way from the file up to the project root, that holds
a tsconfig.json or a jsconfig.json (both in one directory: tsconfig.json); it governs every JS/TS file below it,
whatever its include, and a nearer configuration without aliases ends the search. A configuration file is read as JSON
with // and /* */ comments outside strings, a comma before } or ], and a byte order mark (parse_lenient_json); 1 MB at
most; one that cannot be read or parsed is logged as a warning and holds no alias. Its extends (a string or a list) is
followed when it is a relative path (.json added when the path names no file) to a file inside the project root, a later
entry of a list over an earlier one and the file's own values over all of them, paths replacing paths whole; a relative
extends that names no file is logged as a warning (a generated file it extends may lie in a directory the scan does not
walk: it is read when it is there); a package name is not read (SvelteKit's $app/tsconfig, whose #lib alias is in
package.json imports, step 2); a chain reads at most MAX_CHAIN distinct files, each once however many entries name it,
and a file met again while it is being read (a loop) gives nothing. baseUrl is relative to the file that writes it, and
the targets of paths to the baseUrl in effect, or without one to the directory of the file that writes paths. A
configuration with neither paths nor baseUrl that lists references takes the referenced configurations (a directory as
its tsconfig.json) together in written order, each with its own base: where two give one pattern, the first wins; a
reference that names no file gives nothing, without a warning, such as the .nuxt/tsconfig.{app,server,shared,node}.json
a Nuxt project's tsconfig.json references before Nuxt's prepare step has run (read when they are there, in a directory
the scan does not walk).

The steps an import is tried by (JsAliasIndex.steps), for a JS/TS importer and an import that is not relative, does
not start with / or a backslash and holds no : : 1. paths: the key equal to the import, else the key with one * whose
text before the * is the longest the import starts with (and whose text after it the import ends with); its targets in written
order, the * replaced by what it matched; a target outside the project root gives none. 2. For an import that starts
with #, the imports of the nearest package.json above the importer (with or without imports, the package ends
there): keys as in step 1, a target read as the workspaces read exports (js_workspaces), and only a target that
starts with ./ is a path, relative to that directory. 3. baseUrl: the import below it. The workspace names follow
(js_workspaces.JsWorkspaceIndex.steps), and each path is read as a relative import is read. A candidate of baseUrl,
or of a pattern that is * alone, carries the path its first segment must name for the layer check of an import that
names no file. This is the rule Headrace follows; no compiler or bundler is asked, and aliases a bundler alone declares
are not read.

It holds the reading of exports targets the workspaces share (_targets: of the conditions Node matches without flags,
NODE_CONDITIONS, and never a declaration file) and the JS/TS paths of files (_paths).

Depends on the logger, the suffixes of the table of languages, project_paths and safe_io only.
"""
import json
import os
import posixpath
import stat
from typing import Dict, Iterable, List, Optional, Tuple

from .language_suffixes import JS_TS_SUFFIXES
from .log import write_log
from .project_paths import (_ancestors, absolute_as_written, ancestor_manifest_signature, drive_on_this_host,
                            join_made, join_written)
from .repository_files import FILE_KINDS, read_repository_file

# The configuration files of a directory, the first that is there governing it
CONFIGURATION_FILES = ("tsconfig.json", "jsconfig.json")
PACKAGE_MANIFEST = "package.json"
# A larger configuration file is not used
_MAX_CONFIGURATION_BYTES = FILE_KINDS["js_config"].cap
# A chain of extends ends at this many files
MAX_CHAIN = 16
_NOT_USED = FILE_KINDS["js_config"].what  # its row's words (repository_files)
# Conditions of an exports map nested deeper than this give no target
_MAX_CONDITION_DEPTH = 32
# The conditions Node matches for a plain import or require without flags (its documentation, "Conditional
# exports"): an exports target under any other condition (types, react-server, browser, worker, development ...) is
# not taken
NODE_CONDITIONS = frozenset(("node-addons", "node", "import", "require", "module-sync", "default"))
# A declaration file is never a target
DECLARATION_SUFFIXES = (".d.ts", ".d.mts", ".d.cts")


def parse_lenient_json(text: str):
    """The value of a configuration file's text: JSON with // and /* */ comments outside strings, a comma before } or ]
    and a leading byte order mark allowed; ValueError for a text that is no JSON of that kind"""
    out: List[str] = []
    index, size = 0, len(text)
    text = text[1:] if text.startswith("\ufeff") else text
    size = len(text)
    while index < size:
        char = text[index]
        if char == '"':
            end = index + 1
            while end < size and text[end] != '"':
                end += 2 if text[end] == "\\" else 1
            out.append(text[index:end + 1])
            index = end + 1
        elif text.startswith("//", index):
            end = text.find("\n", index)
            index = size if end < 0 else end
        elif text.startswith("/*", index):
            end = text.find("*/", index + 2)
            if end < 0:
                raise ValueError("a comment that is not closed")
            out.append(" ")
            index = end + 2
        else:
            if char in "}]":
                last = len(out) - 1
                while last >= 0 and out[last].isspace():
                    last -= 1
                if last >= 0 and out[last] == ",":
                    del out[last]
            out.append(char)
            index += 1
    return json.loads("".join(out))


def _targets(value, depth: int = 0) -> List[str]:
    """The string targets of an exports value in written order: those of the conditions Node matches without flags
    (NODE_CONDITIONS), nested ones included, and no declaration file; of an array, those of its first entry that
    gives any (Node's fallbacks); null (and any other value) gives none"""
    if isinstance(value, str):
        return [] if value.endswith(DECLARATION_SUFFIXES) else [value]
    if depth >= _MAX_CONDITION_DEPTH:
        return []
    if isinstance(value, dict):
        return [target for key, item in value.items() if key in NODE_CONDITIONS for target in _targets(item, depth + 1)]
    if isinstance(value, list):
        return next((found for found in (_targets(item, depth + 1) for item in value) if found), [])
    return []


def _paths(files: Iterable) -> List[str]:
    """The JS/TS paths of files (paths or scan entries), project-relative, / separated"""
    found = []
    for item in files or ():
        path = item.get("path") if isinstance(item, dict) else item
        text = posixpath.normpath(str(path or "").replace("\\", "/")).lstrip("/")
        if text.endswith(JS_TS_SUFFIXES) and not text.startswith(".."):
            found.append(text)
    return found


def _join(directory: str, path: str) -> Optional[str]:
    """The project-relative form of path written in directory ("" for the root), by the one judge
    (project_paths.join_written; a backslash read as a separator, as before); None for one outside the root or
    absolute in any spelling"""
    return join_written(directory, path.replace("\\", "/"))


class _Reader:
    """The files of one model build, each read once: a regular file of at most _MAX_CONFIGURATION_BYTES; with warn,
    one that cannot be read, is larger, or cannot be parsed is logged as a warning (with its project-relative path)"""

    def __init__(self, root, warn: bool):
        self.root, self.warn = os.fspath(root), warn
        self._texts: Dict[str, Optional[str]] = {}
        self._data: Dict[Tuple[str, bool], Optional[Dict]] = {}

    def _log(self, message: str) -> None:
        if self.warn:
            write_log(message, "warning")

    def regular(self, rel: str) -> bool:
        try:
            return stat.S_ISREG(os.stat(os.path.join(self.root, *rel.split("/"))).st_mode)
        except (OSError, ValueError):
            return False

    def text(self, rel: str) -> Optional[str]:
        if rel not in self._texts:
            self._texts[rel] = self._read(rel)
        return self._texts[rel]

    def _read(self, rel: str) -> Optional[str]:
        read = read_repository_file(self.root, rel, FILE_KINDS["js_config"]._replace(cap=_MAX_CONFIGURATION_BYTES))
        if read.refusal is not None:
            if not read.absent:
                self._log(read.refusal.warning(_NOT_USED))
            return None
        return read.data.decode("utf-8", errors="replace")

    def data(self, rel: str, lenient: bool = True) -> Optional[Dict]:
        """The mapping a file holds; None for no file, and for one that cannot be read or parsed or holds no mapping
        (logged, for a configuration file)"""
        if (rel, lenient) not in self._data:
            text, value = self.text(rel), None
            if text is not None:
                try:
                    value = parse_lenient_json(text) if lenient else json.loads(text.lstrip("\ufeff"))
                except (ValueError, RecursionError):
                    value = None
                if not isinstance(value, dict):
                    value = None
                    if lenient:
                        self._log(f"cannot parse {rel}; {_NOT_USED}")
            self._data[(rel, lenient)] = value
        return self._data[(rel, lenient)]


class _Chains:
    """The options in effect of the configuration files of one model build, and every file their chains name"""

    def __init__(self, reader: _Reader):
        self.reader = reader
        self.named: set = set()
        self._options: Dict[str, Dict] = {}
        self._top, self._cut = "", set()

    def _extended(self, directory: str, written, rel: str) -> Optional[str]:
        """The file a relative extends names (.json added when the path names no file); None for a package name, a
        path outside the root, or a file that is not there (logged): a name with a part this system reads as a drive among
        them, which no file can have and is looked for nowhere (project_paths.drive_on_this_host)"""
        if not isinstance(written, str) or not (written in (".", "..") or written.startswith(("./", "../"))):
            return None
        target = _join(directory, written)
        if target is None:
            return None
        candidates = [target] if target.endswith(".json") else [target, target + ".json"]
        if drive_on_this_host(target):
            candidates = []
        self.named.update(candidates)
        found = next((candidate for candidate in candidates if self.reader.regular(candidate)), None)
        if found is None:
            self.reader._log(f"the extends '{written}' of {rel} names no file; it gives no aliases")
        return found

    def _referenced(self, directory: str, item) -> Optional[str]:
        """The configuration file a reference names: the file, or a directory's tsconfig.json; None as for _extended, and
        never logged"""
        written = item.get("path") if isinstance(item, dict) else None
        target = _join(directory, written) if isinstance(written, str) else None
        if target is None or drive_on_this_host(target):
            return None
        candidates = [target, posixpath.join(target, CONFIGURATION_FILES[0]) if target else CONFIGURATION_FILES[0]]
        self.named.update(candidates)
        return next((candidate for candidate in candidates if self.reader.regular(candidate)), None)

    def options(self, rel: str) -> Dict:
        """{"paths": {pattern: [targets as written]} or None, "paths_dir", "base_url": a project-relative directory or
        None, "references": [files]} in effect for the configuration file rel, computed once per model build"""
        if rel not in self._options:
            self._top = rel
            self._options[rel] = self._walk(rel, {}, set())
        return self._options[rel]

    def _walk(self, rel: str, done: Dict[str, Dict], walking: set) -> Dict:
        """The options of rel within one chain: each file of the chain is read and merged once (done), a file met again
        while it is being read gives nothing (walking: a loop), and a chain reads at most MAX_CHAIN distinct files"""
        if rel in done:
            return done[rel]
        found = {"paths": None, "paths_dir": "", "base_url": None, "references": []}
        self.named.add(rel)
        if rel in walking:
            return found
        if len(done) + len(walking) >= MAX_CHAIN:
            if self._top not in self._cut:  # the first file the limit leaves unread, once per chain
                self._cut.add(self._top)
                self.reader._log(f"the extends chain of {self._top} reads at most {MAX_CHAIN} files; {rel} is not "
                                 "read, nor what it extends")
            return found
        data = self.reader.data(rel)
        if data is not None:
            walking.add(rel)
            directory = posixpath.dirname(rel)
            extends = data.get("extends")
            for written in [extends] if isinstance(extends, str) else extends if isinstance(extends, list) else []:
                parent = self._extended(directory, written, rel)
                if parent is not None:
                    _merge(found, self._walk(parent, done, walking))
            _merge(found, _own_options(data, directory))
            references = data.get("references")
            found["references"] = [file for file in (self._referenced(directory, item) for item in (
                references if isinstance(references, list) else ())) if file is not None]
            walking.discard(rel)
        done[rel] = found
        return found


def _own_options(data: Dict, directory: str) -> Dict:
    """The paths and baseUrl a configuration file writes itself. A baseUrl that names nothing in the project (one that is
    absolute as written, or leads above the root) counts as none: the targets of paths are then relative to the file's
    directory, and it replaces no baseUrl of a file it extends"""
    options = data.get("compilerOptions")
    options = options if isinstance(options, dict) else {}
    own = {"paths": None, "paths_dir": directory, "base_url": None}
    if isinstance(options.get("baseUrl"), str):
        own["base_url"] = _join(directory, options["baseUrl"])
    if isinstance(options.get("paths"), dict):
        own["paths"] = {str(key): [target for target in value if isinstance(target, str)]
                        for key, value in options["paths"].items() if isinstance(value, list) and str(key).count("*") <= 1}
    return own


def _merge(found: Dict, other: Dict) -> None:
    """Take the values other gives over those of found (paths whole, with the directory it was written in)"""
    if other["paths"] is not None:
        found["paths"], found["paths_dir"] = other["paths"], other["paths_dir"]
    if other["base_url"] is not None:
        found["base_url"] = other["base_url"]


def _table(options: Dict) -> List[List]:
    """[[pattern, [project-relative targets]]] of options in effect: each target relative to the baseUrl in effect, or
    to the directory of the file that writes paths; a target outside the root, absolute, or with two * is left out"""
    base = options["base_url"] if options["base_url"] is not None else options["paths_dir"]
    rows = []
    for pattern, targets in (options["paths"] or {}).items():
        joined = [_join(base, target) for target in targets if target.count("*") <= 1]
        rows.append([pattern, [target for target in joined if target is not None]])
    return rows


def _configuration(chains: _Chains, rel: str) -> Dict:
    """{"file", "paths": rows, "base_url"} of the configuration file rel, with its references when it declares no alias"""
    options = chains.options(rel)
    rows, base_url = _table(options), options["base_url"]
    if options["paths"] is None and base_url is None:
        for reference in options["references"]:
            other = chains.options(reference)
            known = {row[0] for row in rows}
            rows += [row for row in _table(other) if row[0] not in known]
            base_url = other["base_url"] if base_url is None else base_url
    return {"file": rel, "paths": rows, "base_url": base_url}


def _imports(reader: _Reader, directory: str) -> Optional[List[List]]:
    """[[key, [project-relative targets]]] of the package.json of directory (empty for one without imports); None for a
    directory without one"""
    rel = posixpath.join(directory, PACKAGE_MANIFEST) if directory else PACKAGE_MANIFEST
    if not reader.regular(rel):
        return None
    declared = (reader.data(rel, lenient=False) or {}).get("imports")
    rows = []
    for key, value in declared.items() if isinstance(declared, dict) else ():
        if str(key).startswith("#") and str(key).count("*") <= 1:
            joined = [_join(directory, target) for target in _targets(value) if target.startswith("./")]
            rows.append([str(key), [target for target in joined if target is not None]])
    return rows


def empty_js_alias_model() -> Dict:
    """The alias model of a project that declares no alias"""
    return {"configurations": {}, "imports": {}, "files": []}


# The files the chains of the last model build of a project named, by the project root and the signature of the
# configuration files on the ways up then: the signature reads them again only when those files changed
_NAMED: Dict[str, Tuple[tuple, List[str], tuple]] = {}


def named_configuration_files(root) -> List[str]:
    """The configuration files the chains of extends and references of the last model build under root named (paths
    relative to root, found or not); empty before a build"""
    held = _NAMED.get(os.fspath(root))
    return list(held[1]) if held else []


def _stats(root, named: Iterable[str]) -> tuple:
    """(path, size, mtime_ns) of each of the named files that is a regular file"""
    found = []
    for rel in named:
        try:
            status = os.stat(os.path.join(os.fspath(root), *rel.split("/")))
        except (OSError, ValueError):
            continue
        if stat.S_ISREG(status.st_mode):
            found.append((rel, status.st_size, status.st_mtime_ns))
    return tuple(found)


def _read_model(root, files: Iterable, warn: bool) -> Tuple[Dict, Tuple[tuple, List[str], tuple]]:
    """The alias model of the files read from the configuration files on their ways up to root, and the record of
    the files its chains named that this build stores in _NAMED (returned as well, since a build for another root on
    another thread may clear _NAMED before the caller reads it)"""
    paths = _paths(files)
    reader = _Reader(root, warn)
    chains = _Chains(reader)
    configurations, imports = {}, {}
    for directory in _ancestors(paths):
        for name in CONFIGURATION_FILES:
            rel = posixpath.join(directory, name) if directory else name
            if reader.regular(rel):
                configurations[directory] = _configuration(chains, rel)
                break
            if os.path.lexists(os.path.join(reader.root, *rel.split("/"))):
                reader.text(rel)  # an odd one: the one reader refuses it and names it; the next name is tried
        rows = _imports(reader, directory)
        if rows is not None:
            imports[directory] = rows
    named = sorted(chains.named)
    if len(_NAMED) > 64:
        _NAMED.clear()
    record = (ancestor_manifest_signature(root, paths, CONFIGURATION_FILES), named, _stats(root, named))
    _NAMED[os.fspath(root)] = record
    return {"configurations": configurations, "imports": imports, "files": named}, record


def js_alias_model(root, files: Iterable) -> Dict:
    """The alias model of the JS/TS files given (paths or scan entries), read from the files on the way from each up to
    the project root root: {"configurations": {directory: {"file", "paths": [[pattern, [targets]]], "base_url"}},
    "imports": {directory of a package.json: [[key, [targets]]]}, "files": every configuration file the chains name,
    found or not}, targets and base_url project-relative; the empty model without root or when nothing declares an
    alias that gives a path (a key whose targets all name packages or leave the root gives none)"""
    if root is None:
        return empty_js_alias_model()
    model = _read_model(root, files, warn=True)[0]
    if not any(any(row[1] for row in item["paths"]) or item["base_url"] is not None
               for item in model["configurations"].values()) \
            and not any(row[1] for rows in model["imports"].values() for row in rows):
        return empty_js_alias_model()
    return model


def js_alias_signature(root, paths) -> tuple:
    """(path, size, mtime_ns) of every configuration file on the way from each of the JS/TS paths up to the root and of
    every file their chains name, so that an edit, addition or removal of one alone rebuilds the scan results. The
    files the project's last model build named are taken while those files and the configuration files on the ways up
    are unchanged; otherwise the chains are read again (without warnings), so that the signature kept after a rebuild
    is the one the next access computes"""
    if root is None:
        return ()
    ways = ancestor_manifest_signature(root, paths, CONFIGURATION_FILES)
    held = _NAMED.get(os.fspath(root))
    if held is None or held[0] != ways or _stats(root, held[1]) != held[2]:
        held = _read_model(root, paths, warn=False)[1]
    return tuple(sorted(set(ways) | set(held[2])))


def _match(rows, imp: str) -> Tuple[List[str], str, bool]:
    """(the targets as written of the row an import matches, what its * matched, whether its pattern is * alone): the
    key equal to the import, else the key with one * whose prefix is the longest the import starts with (the first
    written of equal ones) and whose suffix it ends with; ([], "", False) for none"""
    best = None
    for pattern, targets in rows or ():
        if pattern == imp:
            return list(targets), "", False
        prefix, star, suffix = pattern.partition("*")
        if star and len(imp) >= len(prefix) + len(suffix) and imp.startswith(prefix) and imp.endswith(suffix) \
                and (best is None or len(prefix) > len(best[0])):
            best = (prefix, suffix, targets, pattern == "*")
    if best is None:
        return [], "", False
    return list(best[2]), imp[len(best[0]):len(imp) - len(best[1])], best[3]


def _inside(path: str) -> Optional[str]:
    """A path the model made of a judged target (_join) and the import's own text, as a name of the project; None for
    one outside the root (project_paths.join_made; a backslash read as a separator, as _join reads it)"""
    return join_made("", path.replace("\\", "/"))


class JsAliasIndex:
    """The lookup of an alias model (js_alias_model): the paths an import may name by steps 1 to 3 (steps), the
    nearest configuration and package.json of a directory each found once"""

    def __init__(self, model: Optional[Dict] = None):
        model = model if isinstance(model, dict) else {}
        self.model = model
        self.configurations: Dict[str, Dict] = {key: value for key, value in (model.get("configurations") or {}).items()
                                                if isinstance(value, dict)}
        self.imports: Dict[str, List] = dict(model.get("imports") or {})
        self._nearest: Dict[Tuple[int, str], Optional[str]] = {}

    def _near(self, table: Dict, kind: int, directory: str) -> Optional[str]:
        """The nearest directory at or above directory that table holds; None for none. Read up the parents in a loop
        (a directory of any depth, 17-22), each directory passed on the way recorded with it"""
        passed: List[str] = []
        while (kind, directory) not in self._nearest:
            passed.append(directory)
            if directory in table:
                found = directory
                break
            parent = posixpath.dirname(directory)
            if not directory or parent == directory:
                found = None
                break
            directory = parent
        else:
            found = self._nearest[(kind, directory)]
        for each in passed:
            self._nearest[(kind, each)] = found
        return found

    def steps(self, imp: str, importer: str) -> List[Tuple[str, Optional[str]]]:
        """[(a project-relative path the import may name, the path its first segment must name for the layer check of
        an import that names no file, or None)] by steps 1 to 3, in order, each inside the project root; [] for an
        import the rule does not read (relative, absolute as written (project_paths.absolute_as_written), holding a :
        anywhere, or of an importer that is no JS/TS file)"""
        if not (self.configurations or self.imports) or not imp or absolute_as_written(imp) or ":" in imp \
                or imp in (".", "..") or imp.startswith(("./", "../")) or not str(importer).endswith(JS_TS_SUFFIXES):
            return []
        directory, first = posixpath.dirname(importer), imp.split("/")[0]
        near = self._near(self.configurations, 0, directory)
        config = self.configurations[near] if near is not None else {}
        targets, middle, alone = _match(config.get("paths"), imp)
        found = [(target.replace("*", middle), target.replace("*", first) if alone else None) for target in targets]
        if imp.startswith("#"):
            package = self._near(self.imports, 1, directory)
            targets, middle, _ = _match(self.imports.get(package) if package is not None else (), imp)
            found += [(target.replace("*", middle), None) for target in targets]
        base = config.get("base_url")
        if isinstance(base, str):
            found.append((posixpath.join(base, imp), posixpath.join(base, first)))
        return [(path, guard if guard is None else _inside(guard)) for path, guard in
                ((_inside(path), guard) for path, guard in found) if path is not None]
