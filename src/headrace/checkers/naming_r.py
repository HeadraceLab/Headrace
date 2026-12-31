"""
Naming rules for R - the mixin of NamingChecker (checkers/naming) that checks the names of R files

From the file's content (r_symbols; a document in its R chunks): the functions of kinds function and generic (class
members and S4 definitions carry names their class or generic fixes), the top-level variables (assignments of a
value, not of a literal, which would be a constant, nor of an alias), the classes and the file name (design section
8). Leading dots and underscores are stripped before the style check (.wrap_arrow is checked as wrap_arrow); R's
hook names, ..x.. names and backtick names (no identifier) are exempt.
"""
import posixpath
import re
from typing import Dict, FrozenSet, Iterable, List, Optional, Set, Tuple

from .base import Violation, line_at, newline_offsets, windows_file_name
from .naming_languages import render_style, style_keyed
from ..language_table import FAMILY_ROW, language_row

# The functions R calls by name when a package is loaded, attached, unloaded or detached
R_HOOK_NAMES = frozenset({".onLoad", ".onAttach", ".onUnload", ".onDetach", ".Last.lib", ".First.lib"})
# The file stems R projects fix (README.Rmd, the index of a book or site) are the family row's exempt_file_stems (the
# table of languages)
# The stems exempt in any case: Shiny's R/_disable_autoload.R (r_file_stem strips its leading _)
R_EXEMPT_LOWER_STEMS = frozenset({"disable_autoload"})
# A numbered execution-order prefix of a file name (01_load.R, 2-clean.R, 02a-clean.R): a separator right after the
# digits, or after one letter that follows a step number of two or more digits, so 2d_plot.R and 3d_hist.R (a
# dimension) carry none (decisions Addendum 13 (6), F32 (5))
R_NUMBERED_PREFIX = re.compile(r"(?:\d+|\d{2,}[a-z])[_-]")
# A syntactic R name; any other name was written in backticks
_R_NAME = re.compile(r"[A-Za-z.][A-Za-z0-9._]*")
# A predicate or coercion: is.<x>, as.<x>
_PREDICATE = re.compile(r"(?:is|as)\..+")
# ..data.. and the like
_R_DOTTED_SPECIAL = re.compile(r"\.\.\w*\.\.")
# lintr's suppressions: # nolint, # nolint start, # nolint end, each with an optional linter list after a colon
_NOLINT = re.compile(r"#\s*nolint(?:\s+(start|end))?\s*(?::([^\n]*))?")
_OBJECT_NAME_LINTERS = frozenset({"object_name_linter", "object_name"})


def r_file_stem(file_path: str) -> str:
    """The part of an R file name the file style applies to: the stem before the first dot, one leading _ stripped
    (_targets.R, _common.R), then a numbered prefix stripped (02_clean.R)"""
    stem = windows_file_name(file_path).split(".", 1)[0]
    stem = stem[1:] if stem.startswith("_") else stem
    numbered = R_NUMBERED_PREFIX.match(stem)
    return stem[numbered.end():] if numbered else stem


def nolint_lines(code: str, path: Optional[str]) -> Set[int]:
    """The lines lintr's suppressions exclude from its object-name linter: a line with # nolint, the lines from #
    nolint start to # nolint end (or the end of the file), each only when its linter list (after a colon) is absent
    or names object_name_linter; read in the comments only"""
    from ..masking_r import mask_r_path
    comments: List[Tuple[int, int]] = []
    mask_r_path(code, path, comments)
    lines: Set[int] = set()
    start: Optional[int] = None
    breaks: Optional[List[int]] = None  # the line breaks, indexed once at the first suppression (C10-4's class)
    for begin, end in comments:
        found = _NOLINT.match(code, begin, end)
        if found is None:
            continue
        breaks = newline_offsets(code) if breaks is None else breaks
        line = line_at(breaks, begin)
        if found.group(1) == "end":
            if start is not None:
                lines.update(range(start, line + 1))
            start = None
            continue
        listed = found.group(2)
        if listed is not None and not _OBJECT_NAME_LINTERS & {item.strip().rstrip(".").strip()
                                                              for item in listed.split(",")}:
            continue
        if found.group(1) == "start":
            start = line if start is None else start
        else:
            lines.add(line)
    if start is not None:
        lines.update(range(start, code.count("\n") + 2))
    return lines


def is_s3_method(name: str, generics: FrozenSet[str], pairs: FrozenSet[Tuple[str, str]]) -> bool:
    """Whether name reads as <generic>.<class> for one of generics (split at any of its dots: as.data.frame.x), or
    is a registered (generic, class) pair"""
    position = name.find(".", 1)
    while position != -1:
        if name[:position] in generics or (name[:position], name[position + 1:]) in pairs:
            return name[position + 1:] != ""
        position = name.find(".", position + 1)
    return False


def s3_facts(symbols, declared, other_functions, other_pairs, own_generics: Iterable[str] = (),
             namespace_generics: Iterable[str] = ()) -> Tuple[FrozenSet[str], FrozenSet[Tuple[str, str]]]:
    """The generics whose methods an R file may define and the (generic, class) pairs registered for it: base R's
    S3 generics, the shipped generics of the declared packages, the generics of its package's NAMESPACE S3method()
    entries (namespace_generics), the file's own generics (own_generics, r_symbols.r_generic_names) and
    other_functions (the generics of the other R files of its sub-project, the r_generics of their scan entries; any
    container with `in`): decisions Addendum 13 (5), F31; the file's literal registrations and other_pairs"""
    from ..r_names import BASE_S3_GENERICS, PACKAGE_S3_GENERICS
    generics = set(BASE_S3_GENERICS)
    for package in declared:
        generics |= PACKAGE_S3_GENERICS.get(package, frozenset())
    generics |= set(own_generics) | set(namespace_generics)
    if isinstance(other_functions, (set, frozenset)):
        generics |= other_functions
    else:
        generics = _Either(frozenset(generics), other_functions)
    pairs = {(generic, name) for generic, name, _ in symbols.s3_registrations}
    if isinstance(other_pairs, (set, frozenset)):
        return generics, frozenset(pairs | other_pairs)
    return generics, _Either(frozenset(pairs), other_pairs)


class _Either:
    """A name test over two containers"""

    def __init__(self, first, second):
        self.first, self.second = first, second

    def __contains__(self, name) -> bool:
        return name in self.first or name in self.second


class _Others:
    """The names (or pairs) some file other than path holds: owners maps each to at most two of its files"""

    def __init__(self, owners: Dict, path: str):
        self.owners, self.path = owners, path

    def __contains__(self, name) -> bool:
        return any(owner != self.path for owner in self.owners.get(name, ()))


class _RProjectFacts:
    """What the naming check of every R file reads from one scan results' files list, built once: the package
    model and index, the generics of each sub-project (r_generics) and the S3 registrations of every file (each
    with at most two of its files), and the NAMESPACE S3method pairs of each sub-project"""

    def __init__(self, project_map: Dict, files: List[Dict], project_root):
        from ..r_packages import RPackageIndex, is_r_path, project_r_packages
        self.model = project_r_packages(project_map, project_root)
        self.index = RPackageIndex(self.model, files)
        self.functions: Dict[Optional[str], Dict[str, List[str]]] = {}
        self.pairs: Dict[Tuple[str, str], List[str]] = {}
        for entry in files:
            path = str(entry.get("path", ""))
            if not is_r_path(path):
                continue
            for item in entry.get("r_s3_registrations") or ():
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    _add_owner(self.pairs, (str(item[0]), str(item[1])), path)
            names = self.functions.setdefault(self.index.subproject_of(path), {})
            for name in entry.get("r_generics") or ():
                _add_owner(names, str(name), path)


def _add_owner(owners: Dict, key, path: str) -> None:
    found = owners.setdefault(key, [])
    if len(found) < 2 and path not in found:
        found.append(path)


def file_s3_facts(code: str, symbols, file_path: str, facts: Optional[_RProjectFacts], model,
                  index) -> Tuple[FrozenSet[str], FrozenSet[Tuple[str, str]]]:
    """s3_facts of an R file (see _NamingR._r_s3_facts) from its package model and index and the facts of the scan
    results (None without them); the S3 pairing of the test-file check reads the same (coverage_r)"""
    from ..r_symbols import r_generic_names
    declared = index.declared(file_path) if file_path else None
    if declared is None:
        declared = frozenset(package.name for package in symbols.packages)
    owner = index.subproject_of(file_path) if file_path else None
    if facts is None:
        others, pairs = set(), set()
    else:
        others = _Others(facts.functions.get(owner, {}), file_path)
        pairs = _Others(facts.pairs, file_path)
    namespace: set = set()
    if owner is not None:
        namespace = {(str(item[0]), str(item[1])) for item in model["subprojects"][owner].get("s3_methods") or ()
                     if isinstance(item, (list, tuple)) and len(item) >= 2}
        pairs = namespace if facts is None else _Either(namespace, pairs)
    return s3_facts(symbols, declared, others, pairs, r_generic_names(code, symbols, file_path or None),
                    {generic for generic, _ in namespace})


def exempt_function(name: str) -> bool:
    """The function names that take no style besides _exempt's: base R's predicates and coercions, is.<x> and
    as.<x> (dplyr's is.tbl, as.tbl)"""
    return _exempt(name) or bool(_PREDICATE.fullmatch(name))


def _exempt(name: str) -> bool:
    """R's hook names, ..x.. names and backtick names take no style"""
    return name in R_HOOK_NAMES or bool(_R_DOTTED_SPECIAL.fullmatch(name)) or not _R_NAME.fullmatch(name)


class _NamingR:
    """The R check of NamingChecker (checkers/naming)"""

    def _r_style_ok(self, style, name: str) -> bool:
        """The style check after leading dots and underscores are stripped"""
        return self._style_ok(style, name, strip="._")

    def _check_r(self, code: str, file_path: str = "", project_map=None) -> List[Violation]:
        """R names (see the module docstring)"""
        from ..r_symbols import r_symbols
        symbols = r_symbols(code, file_path or None)
        generics, pairs = self._r_s3_facts(code, symbols, file_path, project_map)
        suppressed = nolint_lines(code, file_path or None)
        lines = code.split("\n")

        def backticked(name: str, line: int) -> bool:
            """Whether the name is written in backticks where it is defined (a syntactic name included)"""
            text = lines[line - 1] if 0 < line <= len(lines) else ""
            return f"`{name}`" in text and re.search(rf"`{re.escape(name)}`\s*(?:<<?-|=)", text) is not None
        violations: List[Violation] = []
        self._check_r_file_name(file_path, violations)
        classes = {item.name for item in symbols.classes}
        functions = render_style(self.config.get("functions"))
        for function in symbols.functions:
            name = function.name
            if function.kind not in ("function", "generic") or exempt_function(name) or self._ignored(name) \
                    or backticked(name, function.line) or function.line in suppressed \
                    or is_s3_method(name, generics, pairs):
                continue
            if self._r_style_ok(self.function_pattern, name):
                continue
            violations.append(style_keyed("functions", Violation(type="naming", severity="warning", message=f"function name '{name}' does not follow the naming convention", line=function.line, file=file_path, suggestion=f"use {functions} naming")))
        if self.variable_pattern is not None:
            variables = render_style(self.config.get("variables"))
            seen = set()
            for assigned in symbols.assignments:
                name = assigned.name
                if assigned.value_kind != "value" or name in seen or name in classes or _exempt(name) \
                        or backticked(name, assigned.line) \
                        or self._ignored(name) or assigned.line in suppressed:
                    continue
                seen.add(name)
                if self._r_style_ok(self.variable_pattern, name):
                    continue
                violations.append(style_keyed("variables", Violation(type="naming", severity="info", message=f"variable name '{name}' does not follow the naming convention", line=assigned.line, file=file_path, suggestion=f"use {variables} naming for top-level variables")))
        class_style = render_style(self.config.get("classes"))
        for declared in symbols.classes:
            if _exempt(declared.name) or self._ignored(declared.name) or declared.line in suppressed \
                    or self._r_style_ok(self.class_pattern, declared.name):
                continue
            violations.append(style_keyed("classes", Violation(type="naming", severity="warning", message=f"class name '{declared.name}' does not follow the naming convention", line=declared.line, file=file_path, suggestion=f"use {class_style} naming")))
        return sorted(violations, key=lambda v: v.line)

    def _r_s3_facts(self, code: str, symbols, file_path: str,
                    project_map) -> Tuple[FrozenSet[str], FrozenSet[Tuple[str, str]]]:
        """The generics whose methods an R file may define, and the (generic, class) pairs registered for it: the
        base S3 generics; the generics of the shipped package lists for the packages its sub-project declares (a loose
        file: those it attaches or names); the generics of its package's NAMESPACE S3method() entries; its own
        generics and those of the other R files of its sub-project in the scan results (the function kind generic,
        r_generics: decisions Addendum 13 (5)); the S3method pairs of its package's NAMESPACE and the literal S3
        registrations of every other R file. The scan results are read once per files list (_RProjectFacts); without
        them the package model comes from the manifests on disk under the project root"""
        from ..r_packages import RPackageIndex, r_package_model
        files = [entry for entry in ((project_map or {}).get("files") or ()) if isinstance(entry, dict)]
        if project_map and files:
            raw = project_map.get("files")
            cached = self._r_facts
            if cached is None or cached[0] is not raw or cached[1] != len(raw):
                cached = self._r_facts = (raw, len(raw), _RProjectFacts(project_map, files, self.project_root))
            facts = cached[2]
            model, index = facts.model, facts.index
        else:
            facts = None
            model = r_package_model(self.project_root, [file_path]) if self.project_root is not None and file_path \
                else None
            index = RPackageIndex(model, files)
        return file_s3_facts(code, symbols, file_path, facts, model, index)

    def _check_r_file_name(self, file_path: str, violations: List[Violation]) -> None:
        """The file name rule for R (r_file_stem; the conventional stems exempt)"""
        if not file_path or not self.config.get("files"):
            return
        name = posixpath.basename(file_path)
        stem = r_file_stem(file_path)
        row = language_row(self.language)  # the stems the language's family fixes (a value outside the table: none)
        if (row is not None and stem in FAMILY_ROW[row.family].exempt_file_stems) \
                or stem.lower() in R_EXEMPT_LOWER_STEMS or self._ignored(stem) or self._ignored(name):
            return
        if not stem or not self.file_pattern.match(stem):
            violations.append(style_keyed("files", Violation(type="naming", severity="info", file=file_path,
                                        message=f"file name '{name}' does not follow the naming convention",
                                        suggestion=f"use {render_style(self.config.get('files'))} naming (with the "
                                                   f"{posixpath.splitext(name)[1] or '.R'} extension)")))
