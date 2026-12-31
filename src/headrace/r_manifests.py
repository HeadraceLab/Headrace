"""
R manifests - the bounded readers of DESCRIPTION, renv.lock, NAMESPACE and .Rbuildignore, and the package model

The readers (parse_description, parse_renv_lock, parse_namespace, build_ignore_patterns, each with a read_* form that
takes a project root and a directory) and the model r_package_model builds from the manifests on the way from each R
file up to the project root (the php_composer precedent). Split out of r_packages, which re-exports every name; it
imports only the logger, the language tables, the build-file matcher, the project paths, the one reader of
repository files, repository_regex (the regexes of .Rbuildignore and exportPattern are the repository's: matched in its
limited child) and bracket_pairs (the brackets of a NAMESPACE's directives, paired in one pass) from the package.
"""
import json
import os
import posixpath
import re
from typing import Dict, FrozenSet, Iterable, List, Optional, Pattern, Tuple

from .languages import R_SUFFIXES
from .log import write_log
from .project_paths import _ancestors
from .repository_files import FILE_KINDS, read_repository_file
from .repository_regex import NESTED, NOT_COMPILED, Reason, admitted_regex, r_regex, search_written
from .bracket_pairs import round_bracket_pairs
from .build_file_patterns import matches_build_file, named_as_build_file
from .source_walk import (R_BUILD_IGNORE, R_DESCRIPTION, R_MANIFESTS, R_NAMESPACE, RENV_LOCK, RPROJ_FILE,
                          TARGETS_SCRIPT)

# Each manifest is read up to this many bytes; a longer one is read as an empty manifest, with a warning
DESCRIPTION_LIMIT = FILE_KINDS["r_description"].cap
RENV_LOCK_LIMIT = FILE_KINDS["renv_lock"].cap
NAMESPACE_LIMIT = FILE_KINDS["r_namespace"].cap
RBUILDIGNORE_LIMIT = FILE_KINDS["rbuildignore"].cap
# The kind of each manifest for the one reader of repository files
_KINDS = {R_DESCRIPTION: "r_description", R_NAMESPACE: "r_namespace", RENV_LOCK: "renv_lock",
          R_BUILD_IGNORE: "rbuildignore"}
# The DESCRIPTION fields that declare packages (the R entry of Depends is the language, not a package)
DEPENDENCY_FIELDS = ("Depends", "Imports", "LinkingTo", "Suggests", "Enhances")
# The directory of an R package's code, beside its DESCRIPTION
PACKAGE_CODE_DIR = "R"
# A package name as R CMD check accepts it (letters, digits and dots, starting with a letter)
_PACKAGE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9.]*")
# A NAMESPACE directive with its parenthesised arguments (quotes keep a name with special characters)
# A directive's name and its (: the name starts where a run of name characters starts, its leading digits passed
# over, so that a long run of them is not read again from each of its characters (one search per directive)
_DIRECTIVE = re.compile(r"(?<![A-Za-z0-9_.])[0-9]*([A-Za-z_.][A-Za-z0-9_.]*)\s*\(")
_NAMESPACE_ARG = re.compile(r'"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\'|([^,\s()]+)')


def _normalize(path: str) -> str:
    text = posixpath.normpath(str(path).replace("\\", "/"))
    return "" if text in (".", "/") else text.lstrip("/")


def _join(directory: str, name: str) -> str:
    return f"{directory}/{name}" if directory else name


def _read(root, directory: str, name: str, limit: int, warnings: Optional[List[str]]) -> Optional[bytes]:
    """The bytes of <root>/<directory>/<name> (one of the R manifests, read by the one reader with the cap of its
    kind, limit); None when there is none. One the reader refuses (no regular file, above the limit, unreadable) is
    logged (and appended to warnings when a list is given) and read as empty (b"")"""
    kind = FILE_KINDS[_KINDS[name]]._replace(cap=limit)  # its words of what is not used are its row's
    read = read_repository_file(root, _join(directory, name), kind)
    if read.refusal is None:
        return read.data
    return None if read.absent else _warn(read.refusal.warning(kind.what), warnings)


def _warn(message: str, warnings: Optional[List[str]]) -> bytes:
    """A manifest warning: carried in warnings when the caller gives a list (the scan logs its warnings once,
    scanning._log_scan_warnings), else logged here (the look at rd2, L4: it was logged twice)"""
    if warnings is not None:
        warnings.append(message)
    else:
        write_log(message, "warning")
    return b""


def _decode(data: bytes) -> str:
    """UTF-8 (a byte order mark dropped), else Latin-1, as R reads a DESCRIPTION without an Encoding field"""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


# ---------- DESCRIPTION ----------

def _dcf_fields(text: str) -> List[Tuple[str, str]]:
    """The (field, value) pairs of the first record of a DCF text: a field starts a line as Name: value, a line
    starting with whitespace continues the value, and a blank line ends the record"""
    fields: List[Tuple[str, str]] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not line.strip():
            if fields:
                break
            continue
        if line[0] in " \t" and fields:
            name, value = fields[-1]
            fields[-1] = (name, value + "\n" + line.strip())
            continue
        name, separator, value = line.partition(":")
        if separator and name.strip() and " " not in name.strip():
            fields.append((name.strip(), value.strip()))
    return fields


def _package_names(value: str) -> List[str]:
    """The package names of a dependency field: comma-separated entries, each a name with an optional version
    constraint in parentheses; R itself is dropped"""
    names = {}  # each once, in order (a dict, not a list search: repair line R-E)
    for item in value.split(","):
        match = _PACKAGE_NAME.match(item.strip())
        if match and match.group(0) != "R":
            names.setdefault(match.group(0), None)
    return list(names)


def _collate(value: str) -> List[str]:
    """The file names of a Collate field: whitespace-separated, each quoted or bare"""
    return [match.group(1) or match.group(2) or match.group(3) for match in _NAMESPACE_ARG.finditer(value)]


def parse_description(text) -> Dict:
    """The facts of a DESCRIPTION: {"package": the Package field ("" without one), "type": the Type field ("" without
    one), "fields": {field: [package names]} for the DEPENDENCY_FIELDS present (version constraints and R dropped),
    "collate": the Collate file names, "remotes": the Remotes entries as written}. Text of another type is an empty
    record"""
    facts: Dict = {"package": "", "type": "", "fields": {}, "collate": [], "remotes": []}
    if not isinstance(text, str):
        return facts
    for name, value in _dcf_fields(text):
        if name == "Package" and not facts["package"]:
            match = _PACKAGE_NAME.match(value)
            facts["package"] = match.group(0) if match else ""
        elif name in DEPENDENCY_FIELDS:
            facts["fields"][name] = _package_names(value)
        elif name == "Type" and not facts["type"]:
            facts["type"] = value.strip()
        elif name == "Collate":
            facts["collate"] = _collate(value)
        elif name == "Remotes":
            facts["remotes"] = [item.strip() for item in value.replace("\n", ",").split(",") if item.strip()]
    return facts


def read_description(root, directory: str, warnings: Optional[List[str]] = None) -> Optional[Dict]:
    """parse_description of <root>/<directory>/DESCRIPTION (UTF-8, else Latin-1; DESCRIPTION_LIMIT); None for none"""
    data = _read(root, directory, R_DESCRIPTION, DESCRIPTION_LIMIT, warnings)
    return None if data is None else parse_description(_decode(data))


# ---------- renv.lock ----------

def parse_renv_lock(text) -> List[str]:
    """The package names of a renv.lock: the keys of its Packages object, sorted; empty for anything else"""
    try:
        data = json.loads(text) if isinstance(text, str) else None
    except (ValueError, RecursionError):
        return []
    packages = data.get("Packages") if isinstance(data, dict) else None
    return sorted(str(name) for name in packages) if isinstance(packages, dict) else []


def read_renv_lock(root, directory: str, warnings: Optional[List[str]] = None) -> Optional[List[str]]:
    """parse_renv_lock of <root>/<directory>/renv.lock (RENV_LOCK_LIMIT); None for none; one that is not JSON is read
    as empty with a warning"""
    data = _read(root, directory, RENV_LOCK, RENV_LOCK_LIMIT, warnings)
    if data is None:
        return None
    text = data.decode("utf-8-sig", errors="replace")
    if data and not _is_json(text):
        _warn(f"{_join(directory, RENV_LOCK)} is not valid JSON; its packages are not known", warnings)
        return []
    return parse_renv_lock(text)


def _is_json(text: str) -> bool:
    """Whether a text is a JSON document (a renv.lock that is not is read as empty, with a warning)"""
    try:
        json.loads(text)
    except (ValueError, RecursionError):
        return False
    return True


# ---------- NAMESPACE ----------

def _directives(text: str) -> Iterable[Tuple[str, List[str]]]:
    """(name, arguments) of every directive of a NAMESPACE text: comments to the line end dropped, a directive's
    arguments the names between its parentheses (quoted or bare; a nested call such as getRversion() is skipped)"""
    code = "\n".join(line.split("#", 1)[0] for line in text.replace("\r\n", "\n").split("\n"))
    closings = _closings(code)
    position = 0
    while True:
        match = _DIRECTIVE.search(code, position)
        if match is None:
            return
        end = closings.get(match.end() - 1, len(code))  # the index after the ) that closes the directive's (
        position = end
        if code.find("(", match.end(), end - 1) >= 0:  # if (getRversion() >= "4.3.0") S3method(...): no directive
            position = match.end()
            continue
        yield match.group(1), [m.group(1) if m.group(1) is not None else m.group(2) if m.group(2) is not None
                               else m.group(3) for m in _NAMESPACE_ARG.finditer(code, match.end(), end - 1)]


# The index after the ) that closes each ( of a NAMESPACE's code that is closed, found in one pass (an unclosed ( of a
# directive is not counted to the file's end again for every directive after it, finding 17-13). The one function of
# bracket_pairs (bracket_pairs.round_bracket_pairs), under the name this reader knows it by
_closings = round_bracket_pairs


def _unescape(pattern: str) -> str:
    """An exportPattern string as R reads its escapes (\\\\ is one backslash, \\" one quote)"""
    return re.sub(r"\\(.)", r"\1", pattern)


def parse_namespace(text) -> Dict:
    """The facts of a NAMESPACE: {"exports": the names of export() directives, "export_patterns": the strings of
    exportPattern() (escapes resolved, not compiled; see export_patterns), "s3_methods": [generic, class] of each
    S3method(), "imports": the packages of import() and importFrom()}, each in file order, each name once"""
    facts: Dict = {"exports": [], "export_patterns": [], "s3_methods": [], "imports": []}
    if not isinstance(text, str):
        return facts
    held: Dict[str, Dict] = {field: {} for field in facts}  # each once, in order, without a list search (R-E)

    def note(field: str, value) -> None:
        if (tuple(value) if isinstance(value, list) else value) not in held[field]:
            held[field][tuple(value) if isinstance(value, list) else value] = None
            facts[field].append(value)

    for name, args in _directives(text):
        if name == "export":
            for arg in args:
                note("exports", arg)
        elif name == "exportPattern":
            for arg in args:
                note("export_patterns", _unescape(arg))
        elif name == "S3method" and len(args) >= 2:
            note("s3_methods", [args[0], args[1]])
        elif name in ("import", "importFrom") and args:
            for arg in args if name == "import" else args[:1]:
                note("imports", arg)
    return facts


def read_namespace(root, directory: str, warnings: Optional[List[str]] = None) -> Optional[Dict]:
    """parse_namespace of <root>/<directory>/NAMESPACE (NAMESPACE_LIMIT); None for none"""
    data = _read(root, directory, R_NAMESPACE, NAMESPACE_LIMIT, warnings)
    return None if data is None else parse_namespace(data.decode("utf-8-sig", errors="replace"))


# How many characters of a pattern a sentence shows: a line of a .Rbuildignore may be 64 KB long (the first look at
# line rd3, F4 point 6); a longer pattern is cut, with "..." after it
PATTERN_SHOWN_CHARS = 48


def _shown_pattern(pattern: str) -> str:
    """A pattern as a sentence shows it: cut to PATTERN_SHOWN_CHARS, with "..." when it is longer"""
    return pattern if len(pattern) <= PATTERN_SHOWN_CHARS else pattern[:PATTERN_SHOWN_CHARS - 3] + "..."


def _not_used(shown: str, what: str, pattern: str, why: Optional[Reason], warnings: Optional[List[str]]) -> str:
    """Say that a regex of an R manifest is not used, and why (repository_regex's reason, chosen by its kind; None
    for a pattern r_regex cannot read), the pattern cut (_shown_pattern); gives the clause said of it ("the <what>
    '<pattern>' <reason>"), which the note of its manifest gathers (_name_in_result)"""
    if why is None or why.kind == NOT_COMPILED:
        reason = "is not a regular expression Headrace can read"
    elif why.kind == NESTED:
        reason = f"{why}, which Headrace runs only with a time limit"
    else:
        reason = why
    clause = f"the {what} '{_shown_pattern(pattern)}' {reason}"
    _warn(f"{shown}: {clause}; it is not used", warnings)
    return clause


# The kind of file (repository_files.FILE_KINDS) of the manifest whose patterns a use reads (_matched_patterns): a
# .Rbuildignore's patterns leave out files of the package, a NAMESPACE's exportPattern exports names; a pattern not used
# leaves short what the file not read would (its kind's checks)
_PATTERN_KINDS = {"ignore": "rbuildignore", "export": "r_namespace"}


def _name_in_result(dropped: Dict[Tuple[str, str], List[str]]) -> None:
    """One note for each manifest whose patterns are not used, handed to the collector in hand as the record of a cut
    (line rc's road, result_notes.cut; the owner of a kept model keeps it with the model): the count, and the clauses
    of the first FIRST_NAMED patterns ("; and N more" for the others), so that a manifest of 32,768 lines makes one
    note of a bounded length (the first look at line rd3, F4 points 5 and 6); its rule the manifest's kind of file, its
    checks that kind's (dropped: (the manifest, the kind of its use) -> the clauses). Outside a check nothing carries
    it: the log has named each pattern"""
    from .result_notes import Cut, cut
    from .visible import FIRST_NAMED, count_noun
    for (shown, use), clauses in dropped.items():
        more = f"; and {len(clauses) - FIRST_NAMED} more" if len(clauses) > FIRST_NAMED else ""
        kind = FILE_KINDS[_PATTERN_KINDS[use]]
        cut(Cut(cause="not_as_language", rule=kind.name, checks=kind.checks, source=shown,
                words=f"{count_noun(len(clauses), 'pattern', verb='is')} not used: "
                      f"{'; '.join(clauses[:FIRST_NAMED])}{more}"))


def _r_regex(pattern: str) -> Optional[str]:
    """A regex written for R as Python's re reads it (its POSIX classes, repository_regex.r_regex); None for one it
    cannot read"""
    try:
        return r_regex(pattern)
    except ValueError:
        return None


def _compile(patterns: Iterable[str], shown: str, what: str, warnings: Optional[List[str]]) -> List[Pattern]:
    """Each pattern compiled with re in this process, case-insensitively as R CMD build matches .Rbuildignore, after
    the admission of repository_regex (admitted_regex); one it cannot read, or that it refuses, is dropped with a warning.
    The model matches the patterns in a limited child instead (r_package_model); this form serves the look-ups
    without one"""
    compiled = []
    for pattern in patterns:
        translated = _r_regex(pattern)
        found, why = admitted_regex(translated, re.IGNORECASE) if translated is not None else (None, None)
        if found is None:
            _not_used(shown, what, pattern, why, warnings)
        else:
            compiled.append(found)
    return compiled


def export_patterns(patterns: Iterable[str], shown: str, warnings: Optional[List[str]] = None) -> List[Pattern]:
    """The exportPattern strings of parse_namespace compiled in this process (_compile; a bad one dropped with a
    warning naming shown). The form for a caller that holds no model: what it returns is then run in this process,
    without a time limit, after the admission of repository_regex alone. r_package_model matches the same strings in
    the limited child instead and records the names found (pattern_exports); the package calls this form only for a
    model that holds none (RPackageIndex._exports). A pattern it does not use is written to the log only (or to
    warnings) and named in no result: it holds no project root to name the manifest by (the lead's ruling of
    2026-12-18)"""
    return _compile(patterns, shown, "exportPattern", warnings)


def names_matched(asked: Iterable[Tuple[Iterable[str], Iterable[str]]]) -> List[FrozenSet[str]]:
    """For each (the exportPattern strings of a NAMESPACE, names): the names that one of the patterns matches, each read as
    the model reads it (_r_regex, without regard to case), all asked in one batch of repository_regex's limited child.
    Asked of names that no file that was read defines, of which the model holds nothing (RPackageIndex.may_have_led_into).
    A pattern that gives no answer, for whatever reason, counts as matching every name here: whether it exports them
    cannot be told. The model, which asks what IS exported, takes such a pattern to export nothing"""
    asked = [([_r_regex(pattern) for pattern in patterns], sorted(set(names))) for patterns, names in asked]
    sent = [(k, pattern) for k, (patterns, names) in enumerate(asked) if names for pattern in patterns]
    known = [(k, pattern) for k, pattern in sent if pattern is not None]
    matched: List[set] = [set() for _ in asked]
    for k, pattern in sent:
        if pattern is None:
            matched[k].update(asked[k][1])
    for (k, _), (found, _why) in zip(known, search_written([(pattern, re.IGNORECASE, asked[k][1]) for k, pattern in known])):
        matched[k].update(asked[k][1] if found is None else (asked[k][1][place] for place in found))
    return [frozenset(names) for names in matched]


# ---------- .Rbuildignore ----------

def _rbuildignore_lines(text) -> List[str]:
    """The patterns of a .Rbuildignore: one regular expression per non-blank line"""
    return [line.strip() for line in str(text or "").replace("\r\n", "\n").split("\n") if line.strip()]


def build_ignore_patterns(text, shown: str, warnings: Optional[List[str]] = None) -> List[Pattern]:
    """The patterns of a .Rbuildignore: one regular expression per non-blank line, compiled case-insensitively as R
    CMD build matches them (perl = TRUE, ignore.case = TRUE), in this process (_compile); a line re cannot read is
    dropped with a warning. The form for a caller that holds no model: what it returns is then run (build_ignored)
    in this process, without a time limit, after the admission of repository_regex alone. r_package_model matches
    the same lines in the limited child instead (read_rbuildignore gives it the lines); nothing in the package calls
    this form. A pattern it does not use is written to the log only (or to warnings) and named in no result:
    it holds no project root to name the manifest by (the lead's ruling of 2026-12-18)"""
    return _compile(_rbuildignore_lines(text), shown, "pattern", warnings)


def build_ignored(path: str, patterns: Iterable[Pattern]) -> bool:
    """Whether a package-relative POSIX path is left out of the package build: a pattern matches the path or one of
    its ancestor directories (R CMD build removes a matched directory with everything below it). The patterns
    (build_ignore_patterns) are run in this process, without a time limit; r_package_model answers the same
    question in the limited child (a record's build_ignored), and nothing in the package calls this form"""
    return any(pattern.search(candidate) for pattern in patterns for candidate in _candidates(path))


def _candidates(path: str) -> List[str]:
    """A package-relative path and each of its ancestor directories, the texts a .Rbuildignore pattern is tried on"""
    candidates, directory = [path], posixpath.dirname(path)
    while directory:
        candidates.append(directory)
        directory = posixpath.dirname(directory)
    return candidates


def read_rbuildignore(root, directory: str, warnings: Optional[List[str]] = None) -> Optional[List[str]]:
    """The pattern lines of <root>/<directory>/.Rbuildignore (RBUILDIGNORE_LIMIT), not compiled (r_package_model
    matches them in a limited child); None for none"""
    data = _read(root, directory, R_BUILD_IGNORE, RBUILDIGNORE_LIMIT, warnings)
    return None if data is None else _rbuildignore_lines(data.decode("utf-8-sig", errors="replace"))


# ---------- the package model ----------

def empty_r_package_model() -> Dict:
    """The package model of a project without R files"""
    return {"subprojects": {}, "workdirs": [], "loose": 0}


def _r_paths(entries: Iterable) -> List[str]:
    """The normalized paths of the R files (languages.R_SUFFIXES, as written) among scan entries (dicts with a
    path, or paths), sorted; a path leading outside the project is left out"""
    paths = set()
    for entry in entries or ():
        path = entry.get("path", "") if isinstance(entry, dict) else entry
        rel = _normalize(str(path or ""))
        if rel.endswith(R_SUFFIXES) and not rel.startswith("../"):
            paths.add(rel)
    return sorted(paths)


def _holds_workdir_marker(root, directory: str) -> bool:
    """Whether a directory holds a *.Rproj file or a _targets.R (a working-directory root for source())"""
    base = os.path.join(os.fspath(root), *directory.split("/")) if directory else os.fspath(root)
    try:
        with os.scandir(base) as it:
            return any(named_as_build_file(entry, (RPROJ_FILE, TARGETS_SCRIPT)) for entry in it)
    except OSError:
        return False


def _subproject(root, directory: str, warnings: Optional[List[str]]) -> Optional[Dict]:
    """The sub-project record of a directory (design section 5): a DESCRIPTION with a Package field (kind package
    when R/ sits beside it, else project), or with Type: project and no Package field (renv's project DESCRIPTION,
    kind project, decisions Addendum 12), or a renv.lock (kind project); both in one directory are one record. The
    NAMESPACE and .Rbuildignore beside a DESCRIPTION are read with it. None for a directory with neither"""
    description = read_description(root, directory, warnings)
    if description is not None and not description["package"] and description["type"].lower() != "project":
        description = None
    renv = read_renv_lock(root, directory, warnings)
    if description is None and renv is None:
        return None
    manifests, declared, patterns = [], set(), []
    record = {"kind": "project", "name": "", "manifests": manifests, "declared": [], "exports": [],
              "export_patterns": [], "pattern_exports": [], "s3_methods": [], "collate": [], "build_ignored": []}
    if description is not None:
        manifests.append(_join(directory, R_DESCRIPTION))
        record["name"] = description["package"]
        record["collate"] = description["collate"]
        code = os.path.join(os.fspath(root), *directory.split("/"), PACKAGE_CODE_DIR) if directory else \
            os.path.join(os.fspath(root), PACKAGE_CODE_DIR)
        if description["package"] and os.path.isdir(code):
            record["kind"] = "package"
        for field in DEPENDENCY_FIELDS:
            declared.update(description["fields"].get(field, ()))
        namespace = read_namespace(root, directory, warnings)
        if namespace is not None:
            manifests.append(_join(directory, R_NAMESPACE))
            record["exports"], record["export_patterns"] = namespace["exports"], namespace["export_patterns"]
            record["s3_methods"] = namespace["s3_methods"]
        ignore = read_rbuildignore(root, directory, warnings)
        if ignore is not None:
            manifests.append(_join(directory, R_BUILD_IGNORE))
            patterns = ignore
    if renv is not None:
        manifests.append(_join(directory, RENV_LOCK))
        declared.update(renv)
    record["declared"] = sorted(declared)
    record["_patterns"] = patterns
    return record


def r_package_model(root, entries: Iterable, warnings: Optional[List[str]] = None) -> Dict:
    """The package model of scan entries over the manifests on disk under root (the directories on the way from
    each R file up to the project root, each once): {"subprojects": {directory ("" for the root): {"kind" (package
    or project), "name" (the Package field, "" for a renv.lock alone), "manifests" (the manifest paths read),
    "declared" (the packages of Depends, Imports, LinkingTo, Suggests, Enhances and renv.lock, sorted), "exports",
    "export_patterns", "s3_methods", "collate" (of the NAMESPACE and DESCRIPTION), "build_ignored" (the R files below
    the directory its .Rbuildignore leaves out of the package, sorted)}}, "workdirs": the directories holding a
    *.Rproj or _targets.R (sorted), "loose": the R files in no sub-project (a build-ignored file is loose)}; the
    empty model without R files. Unreadable or oversized manifests are logged (and appended to warnings when a list
    is given) and read as empty"""
    entries = list(entries or ())
    paths = _r_paths(entries)
    if not paths:
        return empty_r_package_model()
    model = empty_r_package_model()
    patterns: Dict[str, list] = {}
    for directory in _ancestors(paths):
        record = _subproject(root, directory, warnings)
        if record is not None:
            patterns[directory] = record.pop("_patterns")
            model["subprojects"][directory] = record
        if _holds_workdir_marker(root, directory):
            model["workdirs"].append(directory)
    owners = {path: _nearest(path, model["subprojects"]) for path in paths}
    ignored = _matched_patterns(model["subprojects"], patterns, owners, _defined_names(entries), warnings)
    for path in paths:
        owner = owners[path]
        if owner is None:
            model["loose"] += 1
        elif path in ignored:
            model["subprojects"][owner]["build_ignored"].append(path)
            model["loose"] += 1
    return model


def _defined_names(entries: List) -> Dict[str, List[str]]:
    """{path: the names its scan entry says the file defines at top level (top_level_functions, r_defines)}"""
    names: Dict[str, List[str]] = {}
    for entry in entries:
        if isinstance(entry, dict):
            found = [str(item) for item in entry.get("top_level_functions") or ()]
            found += [str(item[0]) for item in entry.get("r_defines") or () if isinstance(item, (list, tuple)) and item]
            names[_normalize(str(entry.get("path", "")))] = found
    return names


def _matched_patterns(subprojects: Dict[str, Dict], patterns: Dict[str, list], owners: Dict[str, Optional[str]],
                      defined: Dict[str, List[str]], warnings: Optional[List[str]]) -> set:
    """The R files a .Rbuildignore leaves out, with each package's pattern_exports set (the names its R/ files define
    that an exportPattern matches): every pattern of the scan matched in one batch in repository_regex's limited child
    (search_written); a pattern not used is said (_not_used) and leaves out or exports nothing"""
    below: Dict[str, Dict[str, List[str]]] = {}  # directory -> {path: its candidates below the directory}
    for path, owner in owners.items():
        if owner is not None:
            below.setdefault(owner, {})[path] = _candidates(path[len(owner) + 1:] if owner else path)
    uses = []  # (manifest, what, pattern, subjects, the directory whose record a match changes, its kind)
    for directory, lines in sorted(patterns.items()):
        subjects = sorted({candidate for found in below.get(directory, {}).values() for candidate in found})
        uses += [(_join(directory, R_BUILD_IGNORE), "pattern", line, subjects, directory, "ignore") for line in lines]
    for directory, record in sorted(subprojects.items()):
        code = f"{directory}/{PACKAGE_CODE_DIR}/" if directory else f"{PACKAGE_CODE_DIR}/"
        names = sorted({name for path in below.get(directory, {}) if path.startswith(code)
                        for name in defined.get(path, ())})
        if names:
            uses += [(_join(directory, R_NAMESPACE), "exportPattern", pattern, names, directory, "export")
                     for pattern in record["export_patterns"]]
    translated = [_r_regex(use[2]) for use in uses]
    sent = [k for k, text in enumerate(translated) if text is not None]
    answers: List = [(None, None)] * len(uses)
    for k, answer in zip(sent, search_written([(translated[k], re.IGNORECASE, uses[k][3]) for k in sent])):
        answers[k] = answer
    ignored = set()
    dropped: Dict[Tuple[str, str], List[str]] = {}  # (manifest, its use) -> the clauses of its patterns not used
    for (shown, what, pattern, subjects, directory, kind), (found, why) in zip(uses, answers):
        if found is None:
            dropped.setdefault((shown, kind), []).append(_not_used(shown, what, pattern, why, warnings))
        elif kind == "export":
            record = subprojects[directory]
            record["pattern_exports"] = sorted(set(record["pattern_exports"]) | {subjects[k] for k in found})
        else:
            matched = {subjects[k] for k in found}
            ignored.update(path for path, candidates in below.get(directory, {}).items()
                           if any(candidate in matched for candidate in candidates))
    _name_in_result(dropped)
    return ignored


def _nearest(path: str, roots) -> Optional[str]:
    """The nearest directory of roots (models' form, "" for the root) enclosing a path; None for none"""
    directory = posixpath.dirname(path)
    while True:
        if directory in roots:
            return directory
        if not directory:
            return None
        directory = posixpath.dirname(directory)


def r_manifest_signature(root, paths: Iterable[str]) -> Tuple[Tuple[str, int, int], ...]:
    """(path, size, mtime_ns) of every R manifest (source_walk.R_MANIFESTS, matched as build files are: *.Rproj by
    its suffix) in each directory on the way from each R file of paths (project-relative) up to the root, each
    directory listed once, sorted: the files the model reads, so that an edit, addition or removal of one alone
    (a new *.Rproj among them, design M9) rebuilds the scan results; empty without root"""
    if root is None:
        return ()
    signature = []
    for directory in _ancestors(_r_paths(paths)):
        base = os.path.join(os.fspath(root), *directory.split("/")) if directory else os.fspath(root)
        try:
            with os.scandir(base) as it:
                entries = [entry for entry in it if matches_build_file(entry.name, R_MANIFESTS)]
        except OSError:
            continue
        for entry in entries:
            try:
                status = entry.stat()
                if entry.is_file():
                    signature.append((_join(directory, entry.name), status.st_size, status.st_mtime_ns))
            except OSError:
                continue
    return tuple(sorted(signature))


def project_r_packages(project_map: Optional[Dict], root) -> Dict:
    """The package model of scan results: their r_packages when present; otherwise the model of their entries over
    the manifests on disk when the project root is known (without it, the empty model)"""
    project_map = project_map or {}
    model = project_map.get("r_packages")
    if isinstance(model, dict):
        return model
    if root is None:
        return empty_r_package_model()
    return r_package_model(root, project_map.get("files") or [])
