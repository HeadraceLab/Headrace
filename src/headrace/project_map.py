"""The project map of a scan: the scan result assembled from the file records with the package models of every language
family, and the function counts, lengths and sizes read from it."""
import os
import posixpath
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from .utils import count_noun, write_log
from .go_modules import find_go_links, find_go_modules
from .jvm_builds import find_jvm_builds
from .php_packages import php_package_model, PhpPackageIndex
from .project_paths import join_written
from .csharp_projects import csharp_project_model, CsharpProjectIndex
from .swift_packages import swift_package_model, SwiftModuleIndex
from .cpp_projects import cpp_project_model, cpp_subproject_roots
from .cpp_symbols import is_cpp_test_file
from .rust_crates import rust_crate_model
from .rust_symbols import rust_locations
from .language_checks import families_running
from .language_table import FAMILY_ROW, language_family_row
from .languages import CPP_SUFFIXES, EXTENSION_MAP, language_family, language_names
from .checkers.base import language_for_path
from .file_info import FileInfo
from .python_scan import import_candidates, recorded_import_lines, recorded_imports
from .source_walk import walk_source_files
from .subprojects import subprojects_summary


def _root_only_families(names) -> list:
    """The family rows the .h rule applies to for the project's languages names (the primary first): each family with
    root_only_suffixes that a language of the set belongs to, when the primary is no language of it, in the order of
    the set"""
    primary = language_family_row(names[0]) if names else None
    rows = []
    for row in map(language_family_row, names):
        if row is not None and row.root_only_suffixes and row != primary and row not in rows:
            rows.append(row)
    return rows


def cpp_header_roots(root, languages, gitignore) -> Tuple[str, ...]:
    """The roots the .h rule reads (checkers.base.language_for_path): the roots of each family of
    _root_only_families (a family whose row has root_only_suffixes, in the set but not the primary's), by its
    _suffix_roots_<family> (the walk of the scan, gitignore its .gitignore index or None), joined in ONE tuple; () when
    there is no such family, where the rule keeps every file. Today C++ is the one such family, so this is C++'s
    roots exactly; a second family given the column needs the roots held per family first (queue row
    h-rule-roots-pooled-across-families)"""
    names = language_names(languages)
    if root is None:
        return ()
    return tuple(found for row in _root_only_families(names)
                 for found in globals()[f"_suffix_roots_{row.name}"](root, gitignore))


def _suffix_roots_cpp(root, gitignore) -> Tuple[str, ...]:
    """C++'s roots of the .h rule (cpp_header_roots): cpp_projects.cpp_subproject_roots over the project's C++
    files"""
    return cpp_subproject_roots(root, walk_source_files(root, set(CPP_SUFFIXES), gitignore=gitignore))


def split_unchecked_headers(files: List[str], languages, cpp_roots) -> Tuple[List[str], List[str]]:
    """(the files the scan parses, the .h files the .h rule drops): a file of one of the root_only_suffixes of the
    families of _root_only_families outside every root of cpp_roots gets no language; it stays known to the C++
    index (cpp_project_model's unchecked_headers), so an include of it still resolves"""
    names = language_names(languages)
    suffixes = tuple(suffix for row in _root_only_families(names) for suffix in row.root_only_suffixes)
    if not suffixes:
        return files, []
    kept, dropped = [], []
    for rel in files:
        if rel.lower().endswith(suffixes) and language_for_path(rel, names, cpp_roots) is None:
            dropped.append(rel)
        else:
            kept.append(rel)
    return kept, dropped


# The scan warning when the scope of the rules file leaves out the source files of the language's family the scan
# found, with what the scan covered of other languages when it covered any (tail-5 item 3; one wording of the files
# left out for both, a family's count without a language word: the lead's ruling on L2 of its review)
OUTSIDE_SCOPE_WARNING = ("no {language} source files in the scope of the rules file: it leaves out the {files} the scan "
                         "found{covered} (headrace rules check tells more)")


def _outside_scope_line(language: str, left_out: int, covered: str) -> str:
    """OUTSIDE_SCOPE_WARNING for left_out files of the language's family, covered the other languages' files"""
    return OUTSIDE_SCOPE_WARNING.format(language=language, files=count_noun(left_out, "source file", plural="source files"),
                                        covered=f"; the scan covered {covered}" if covered else "")


def scan_warnings(project_map: Dict, language: str, outside_scope: Optional[Dict[str, int]] = None) -> List[str]:
    """Warnings about what a scan covered: one warning when the scan results hold no file of the project language's
    family (JS and TS are one family, and so are Java and Kotlin; see languages.language_family), naming the files the
    scan did cover, for example
    "no python source files found under the project; the scan covered 13 javascript files". When the scan covered
    nothing because the scope of the rules file left out the source files of the language's family it found
    (outside_scope: family -> count; the review's L1), the warning says
    that (the designer's answer 1.1 of 2026-11-29: "the scan found no source files" was untrue), and so it does when
    the scope keeps another language's files only, naming them too. Empty otherwise."""
    counts = {name: count for name, count in ((project_map or {}).get("languages") or {}).items() if count}
    if any(language_family(name) == language_family(language) for name in counts):
        return []
    covered = ", ".join(count_noun(count, f"{name} file", plural=f"{name} files") for name, count in sorted(counts.items()))
    left_out = (outside_scope or {}).get(language_family(language), 0)
    if left_out:
        return [_outside_scope_line(language, left_out, covered)]
    detail = f"the scan covered {covered}" if covered else "the scan found no source files"
    return [f"no {language} source files found under the project; {detail}"]


def functions_by_family(project_map: Dict) -> Dict[Optional[str], Dict[str, Dict]]:
    """The functions of the scan results grouped by language family: family -> {name: {"file", "lines"}}, where a
    name defined in several files of one family belongs to the file whose path sorts first (as in the functions
    table), so a short Python function does not hide a long JS/TS function of the same name. The family is the one
    of each file entry's language (see languages.language_family). Results whose files entries carry no functions (the old
    format, or a files list without function information) give their functions table as one group."""
    files = [entry for entry in (project_map or {}).get("files") or []
             if isinstance(entry, dict) and ("functions" in entry or "function_lines" in entry)]
    if not files:
        return {None: dict((project_map or {}).get("functions") or {})}
    groups: Dict[Optional[str], Dict[str, Dict]] = {}
    for entry in sorted(files, key=lambda entry: str(entry.get("path", ""))):
        table = groups.setdefault(language_family(entry.get("language") or None), {})
        lines = entry.get("function_lines") or {}
        for name in entry.get("functions") or []:
            if name not in table:
                table[name] = {"file": entry.get("path", ""), "lines": lines.get(name, 0)}
    return groups


def function_count(project_map: Dict) -> int:
    """The number of functions in the scan results: the (file, function) pairs of the files entries within each
    language family, so a name declared in two files counts twice (and a Python function and a JS/TS function of the
    same name count as two), as graph.json has one function node for each pair. An entry of the functions table whose
    file lists no functions (results of the old format) counts as one pair as well."""
    project_map = project_map or {}
    pairs: Set[Tuple[str, str]] = set()
    for entry in project_map.get("files") or []:
        if isinstance(entry, dict):
            path = str(entry.get("path", ""))
            pairs.update((path, str(name)) for name in entry.get("functions") or [])
    for name, info in (project_map.get("functions") or {}).items():
        pairs.add((str(info.get("file", "")) if isinstance(info, dict) else "", str(name)))
    return len(pairs)


def file_function_count(project_map: Dict, rel: str) -> int:
    """The functions of one file (a project-relative path) as function_count counts them: its own number in a one-file
    report (step 4 of the result design); 0 for a file the scan does not hold"""
    project_map = project_map or {}
    files = [entry for entry in project_map.get("files") or [] if isinstance(entry, dict)
             and str(entry.get("path", "")) == rel]
    functions = {name: info for name, info in (project_map.get("functions") or {}).items()
                 if isinstance(info, dict) and str(info.get("file", "")) == rel}
    return function_count({"files": files, "functions": functions})


# The language families whose function length the checks measure (Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#,
# Swift and C++ with tree-sitter, and R with Headrace's own reader): the table's cell of function length
FUNCTION_LENGTH_FAMILIES = families_running("function length")


def _extension_family(path: str) -> Optional[str]:
    """The language family a file's extension names, for scan results that record no language: Python and JS/TS
    files are known in any project, and any other extension names the family of the first project language whose
    source files it belongs to (.go is go, .java and .kt are jvm); None for a file that is no source file of any
    language (documentation, Kotlin scripts)"""
    return language_family(next((label for label in (language_for_path(path, language) for language in EXTENSION_MAP)
                                 if label), None))


def function_definitions_by_file(project_map: Dict) -> List[Tuple[str, str, int]]:
    """(path, name, judged lines) for each function definition of the scan results, as function_sizes_by_file lists
    the functions, where the judged lines are a leaf's lines, a container's own lines, or its lines in all when no own
    lines are recorded: a name a file defines more than once gives one item for each definition its files entry
    records (function_definition_lines), and one item, judged by its longest definition, when the entry records none"""
    repeated = {str(entry.get("path", "")): entry.get("function_definition_lines") or {}
                for entry in (project_map or {}).get("files") or [] if isinstance(entry, dict)}
    found: List[Tuple[str, str, int]] = []
    for path, name, lines, _, own in function_sizes_by_file(project_map):
        definitions = repeated.get(path, {}).get(name)
        if isinstance(definitions, list) and definitions:
            found.extend((path, name, value) for value in definitions if isinstance(value, int))
        else:
            found.append((path, name, lines if own is None else own))
    return found


def function_lengths_by_file(project_map: Dict) -> List[Tuple[str, str, int]]:
    """(path, name, lines) for each function of the Python, JS/TS, Go, Java, Kotlin, Rust, PHP and C# files of the scan
    results (the families of FUNCTION_LENGTH_FAMILIES), file by file (files sorted by path, names in the order of each
    file's functions list): every file's line counts stand on their own, as the function length check of check_file measures each file. Results whose files entries carry no
    functions (the old format) give their functions table, with each file's language taken from its extension."""
    return [(path, name, lines) for path, name, lines, *_ in function_sizes_by_file(project_map)]


def function_sizes_by_file(project_map: Dict) -> List[Tuple[str, str, int, int, Optional[int]]]:
    """function_lengths_by_file with the nesting of each function: (path, name, lines, nested functions, own lines),
    where nested functions is 0 for a leaf (and for results that record no nesting), and own lines are the lines
    minus the lines the nested functions cover: a leaf's lines, and None for a container whose files entry records
    no own lines"""
    files = [entry for entry in (project_map or {}).get("files") or []
             if isinstance(entry, dict) and ("functions" in entry or "function_lines" in entry)]
    if not files:
        table = (project_map or {}).get("functions") or {}
        return [(str(info.get("file", "")), name, info.get("lines", 0), 0, info.get("lines", 0))
                for name, info in table.items()
                if isinstance(info, dict)
                and _extension_family(str(info.get("file", ""))) in FUNCTION_LENGTH_FAMILIES]
    found: List[Tuple[str, str, int, int, Optional[int]]] = []
    for entry in sorted(files, key=lambda entry: str(entry.get("path", ""))):
        path = str(entry.get("path", ""))
        family = language_family(entry.get("language")) if entry.get("language") else _extension_family(path)
        if family not in FUNCTION_LENGTH_FAMILIES:
            continue
        lines = entry.get("function_lines") or {}
        nested = entry.get("nested_functions") or {}
        own = entry.get("own_function_lines") or {}
        for name in dict.fromkeys(entry.get("functions") or []):
            length, count = lines.get(name, 0), nested.get(name, 0)
            found.append((path, name, length, count, own.get(name) if count else length))
    return found


def build_project_map(infos: Iterable[FileInfo], language: Optional[str] = None, root=None, *, gitignore=None,
                      languages=None, explicit=False, detection_warnings=(), unchecked_headers=(),
                      js_workspaces=True, js_aliases=True, outside_scope: Optional[Dict[str, int]] = None,
                      python_start: Optional[Dict] = None) -> Dict:
    """Build project_map from per-file results (shared by full, incremental and parallel scans).

    files are sorted by path; a function/class with the same name belongs to the defining file whose path is lexicographically smallest, so the result does not depend on scan order.
    languages counts the files per language (sorted by language name).
    warnings holds the scan warnings for the project language (see scan_warnings; none when no language is given),
    followed by one "<path>: <warning>" line for each file entry that carries a warning (FileInfo.warning).
    go_modules maps directory prefixes to Go module paths (see go_modules.find_go_modules), read from the go.mod files
    under root when the project language is go or the results hold .go files; otherwise (or without root) it is empty.
    It is computed from the go.mod files on every build and is not part of the per-file cache.
    jvm_builds maps directory prefixes to the JVM build files they hold ("gradle" for a Gradle settings file, "maven"
    for a pom.xml; see jvm_builds.find_jvm_builds), read under root on the way from each Java and Kotlin file; empty
    without root or without such files. It is computed the same way.
    The imports of a Rust file are its use paths only: its mod name; declarations build the module tree (the modules
    of its entry, read by rust_crates) and are no dependency edges, so a parent that declares a child and a child that
    uses an item of the parent form no cycle. rust_crates is the crate model of the Rust files
    (rust_crates.build_crate_model: the packages of the Cargo.toml files under root, their crate roots and the
    module tree of each), computed the same way; the empty model without Rust files.
    php_packages is the package model of the PHP files (php_packages.build_package_model: the autoload tables of the
    composer.json files under root, each path relative to the project root), computed the same way; the empty model
    without PHP files (or without root). A PHP file in the autoload-dev paths of its packages
    (PhpPackageIndex.in_test_directories) is a test file and records no exported_functions or exported_types, as a
    file the path names a test file (php_symbols.takes_part_in_duplicates); the model is read per build, so the
    cached entries keep what the file declares.
    csharp_projects is the project model of the C# files (csharp_projects.build_project_model: the projects of the
    .csproj files under root, the file each project owns, its references, global usings and whether it is a test
    project), computed the same way; the empty model without C# files. A C# file of a test project
    (CsharpProjectIndex.is_test) records no exported_types, as a file the C# path rule names a test file
    (csharp_symbols.takes_part_in_duplicates); the model is read per build, so the cached entries keep what the file
    declares.
    swift_packages is the module model of the Swift files (swift_packages.swift_package_model: the packages of the
    Package.swift files from the Swift files up to root, their targets, and the module of each file), computed the
    same way; the empty model without Swift files. A Swift file of a test target records no exported_types, as a file
    the Swift path rule names a test file (swift_symbols.takes_part_in_duplicates); the model is read per build, so
    the cached entries keep what the file declares.
    cpp_projects is the project model of the C++ files (cpp_projects.cpp_project_model: the include roots of the
    compilation database and the conventional roots, the CMake-directory roots and the per-file roots), computed the
    same way; the empty model without C++ files; r_packages likewise (r_package_model). The language set: _add_language_set.
    python_start is what the rules file states of where Python imports start (import_roots, installed_names: python_places),
    carried so that every reader of the results resolves by it; the results of a project that states nothing hold no such
    key.
    """
    by_path = {info.path: info for info in infos}
    _locate_by_layout(by_path, root)
    result = {"files": [], "functions": {}, "classes": {}, "imports": {}, "import_lines": {}, "python_import_candidates": {}, "modules": {},
              "languages": {}, "warnings": [], "go_modules": {}, "jvm_builds": {}, "rust_crates": {}, "php_packages": {},
              "csharp_projects": {}, "swift_packages": {}, "cpp_projects": {}, "r_packages": {}}
    if python_start:
        result["python_start"] = python_start
    _add_file_tables(result, by_path, language, languages if explicit else None, detection_warnings, outside_scope, python_start)
    _add_family_models(result, by_path, language, root, gitignore, unchecked_headers, js_workspaces, js_aliases)
    _add_language_set(result, language_names(languages) if languages else (language,) if language else (), root)
    return result


def _add_language_set(result: Dict, names: Tuple[str, ...], root) -> None:
    """The keys of the language set (part of build_project_map): project_languages, the project's languages, primary
    first; subprojects, the sub-projects of every family (subprojects.subprojects_summary). go_links, the declared
    links between the Go modules (go_modules.find_go_links; no links without Go modules), is set with the models, and
    the .h files the .h rule left out of the scan (unchecked_headers, split_unchecked_headers) are listed in the C++
    model, so an include of one still resolves. An explicit set adds today's "no <language> source files" warning for
    each further name without files, and the warnings of a detection that stopped early follow (_add_file_tables)"""
    result["project_languages"] = list(names)
    result["subprojects"] = subprojects_summary(result, root)


def _python_module_test(paths: Iterable[str], python_start: Optional[Dict] = None) -> Callable[[str, str], bool]:
    """(importing file, module string as written in it) -> whether the string names a module or package among the
    scanned files paths, as the import resolver finds the file of an import (resolution.ImportResolver.resolve). A
    string whose last name no scanned module or package carries is answered without resolving. python_start: what the
    rules file states of the start of Python imports; a stated root too finds a file by the last name."""
    from .resolution import ImportResolver, ResolutionContext
    resolver = ImportResolver(paths, context=ResolutionContext(python_start=python_start))
    names = {posixpath.basename(posixpath.dirname(path)) if posixpath.basename(path) == "__init__.py"
             else posixpath.basename(path)[:-len(".py")] for path in resolver.files if path.endswith(".py")}

    def is_module(importer: str, module: str) -> bool:
        return module.rpartition(".")[2] in names and resolver.resolve(importer, module) in resolver.files
    return is_module


def _import_lines(info: FileInfo, is_module) -> List[int]:
    """The line of each import the scan results record for a file (the table import_lines, parallel to imports): its
    reader's line of the statement, the records a Python from import is recorded as taking its line
    (python_scan.recorded_import_lines); 0 for each record of a file whose reader gives no line"""
    lines = info.import_lines
    if lines is None or len(lines) != len(info.imports):
        lines = [0] * len(info.imports)
    return list(lines) if not info.from_imports else recorded_import_lines(lines, info.from_imports, is_module)


def _say_edge_cuts(info: FileInfo) -> None:
    """Say the cuts of the file's own content that travel with the map (budgets.travels_with_the_map: they leave the edges
    of the graph short, as a Rust use tree past its budget or a link not read, and no step names them itself), with each
    build of the results, so that every result that uses them names them (repair line R-E). Its other cuts are named in
    its own file's result (core._entry_in_hand) and by the step of another file's check that read what they left short: the
    cycle step (core_cycles) and the check of duplicate names (checkers/duplication_families)"""
    kept = info.cut_records()
    if kept:
        from .budgets import say_cut, travels_with_the_map
        for record in kept:
            if travels_with_the_map(record):
                say_cut(record)


def _add_file_tables(result: Dict, by_path: Dict[str, FileInfo], language: Optional[str], explicit=None,
                     detection_warnings: Iterable[str] = (), outside_scope: Optional[Dict[str, int]] = None,
                     python_start: Optional[Dict] = None) -> None:
    """Fill the files, imports, functions, classes, languages and warnings of result, in path order (part of
    build_project_map); the imports of a Python file are those python_scan.recorded_imports gives: a from import
    follows each of its names to the module or package of that name among the scanned files"""
    counts: Dict[str, int] = {}
    file_warnings: List[str] = []
    is_module = _python_module_test(by_path, python_start) if any(info.from_imports for info in by_path.values()) else None
    for path in sorted(by_path):
        info = by_path[path]
        if info.language:
            counts[info.language] = counts.get(info.language, 0) + 1
        if info.warning:
            file_warnings.append(f"{path}: {info.warning}")
        _say_edge_cuts(info)
        result["files"].append(info.to_entry())
        result["imports"][path] = list(info.imports) if not info.from_imports else recorded_imports(
            info.imports, info.from_imports, lambda module, path=path: is_module(path, module))
        result["import_lines"][path] = _import_lines(info, lambda module, path=path: is_module(path, module))
        if info.from_imports:
            # The layer edges judge each imported name as the check does (RL2)
            result["python_import_candidates"][path] = import_candidates(info.imports, info.from_imports)
    # The name maps take the first declarer in path order, a generated file only when no other file declares the name
    # (review round 1, behaviour low 1: Catch2's amalgamation no longer names its hand-written types)
    for path in sorted(by_path, key=lambda rel: (by_path[rel].generated is True, rel)):
        info = by_path[path]
        for name in info.functions:
            if name not in result["functions"]:
                kind = "container" if info.nested_functions.get(name) else "leaf"
                result["functions"][name] = {"file": path, "lines": info.function_lines.get(name, 0),
                                             "function_kind": kind}
        for name in info.classes:
            result["classes"].setdefault(name, {"file": path})
    result["languages"] = dict(sorted(counts.items()))
    warnings = scan_warnings(result, language, outside_scope) if language else []
    # Each further name of an explicit set of languages (explicit) without files gets today's warning too
    warnings += [message for name in language_names(explicit or ())[1:]
                 for message in scan_warnings(result, name, outside_scope)]
    result["warnings"] = warnings + list(detection_warnings) + file_warnings


def _add_family_models(result: Dict, by_path: Dict[str, FileInfo], language: Optional[str], root, gitignore,
                       unchecked_headers: Iterable[str] = (), js_workspaces: bool = True,
                       js_aliases: bool = True) -> None:
    """Fill the package models of every family in result and drop the test exports they name (part of
    build_project_map). js_workspaces is the workspace model of the JS/TS files (js_workspaces.js_workspace_model:
    the workspace roots the manifests on the way from each file up to root declare, and their packages), read on
    every build, with js_workspace_packages, the number of its packages; the results of a project that declares no
    workspace, and every result with scan.js_workspaces off (js_workspaces false), hold neither key. js_aliases is
    the alias model of the JS/TS files (js_aliases.js_alias_model), read on every build, whatever scan.js_workspaces;
    the results of a project that declares no alias, and every result with scan.js_aliases off (js_aliases false, no
    configuration file and no package.json imports read), hold no such key"""
    if root is not None and (language == "go" or any(path.endswith(".go") for path in by_path)):
        result["go_modules"] = find_go_modules(root, by_path)
    result["go_links"] = (find_go_links(root, result["go_modules"], by_path) if result["go_modules"]
                          else {"workspaces": {}, "replaces": {}})
    if root is not None:
        result["jvm_builds"] = find_jvm_builds(root, by_path)
    result["rust_crates"] = rust_crate_model(root, result["files"])
    result["php_packages"] = php_package_model(root, result["files"])
    # The C# model is set before any drop of test exports runs, so every drop reads it
    result["csharp_projects"] = csharp_project_model(root, result["files"])
    result["swift_packages"] = swift_package_model(root, result["files"], result.get("imports"))
    result["cpp_projects"] = cpp_project_model(root, result["files"], gitignore=gitignore,
                                               unchecked_headers=unchecked_headers)
    from .r_packages import empty_r_package_model, r_package_model  # lazy: project_map imports what scanner imports
    r_warnings: List[str] = []  # the R manifests' own warnings reach the result's (line R-D, the lead's ruling on C3)
    result["r_packages"] = r_package_model(root, result["files"], r_warnings) if root is not None else \
        empty_r_package_model()
    result["warnings"] += r_warnings
    from .js_workspaces import empty_js_workspace_model, js_workspace_model  # lazy, as the R model above
    workspaces = js_workspace_model(root, by_path) if js_workspaces else empty_js_workspace_model()
    if workspaces["roots"]:  # a project that declares no workspace carries no such key
        result["js_workspaces"] = workspaces
        result["js_workspace_packages"] = len(workspaces["packages"])
    from .js_aliases import empty_js_alias_model, js_alias_model
    aliases = js_alias_model(root, by_path) if js_aliases else empty_js_alias_model()
    if aliases["configurations"] or aliases["imports"]:  # a project that declares no alias carries no such key
        result["js_aliases"] = aliases
    _drop_php_test_exports(result)
    _drop_csharp_test_exports(result)
    _drop_swift_test_exports(result)
    _drop_cpp_test_exports(result)


def _drop_cpp_test_exports(result: Dict) -> None:
    """Clear the exported records (exported_types, exported_functions, gated_types, gated_functions) of the C++
    entries that are test code by the content rule (cpp_symbols.is_cpp_test_file: a test head, or an include of a test
    framework; the path rule already keeps a test path's records out, cpp_symbols.takes_part_in_duplicates): test
    code takes no part in duplicate detection, and the rule is applied per build, so the cached entries keep what the
    file declares. Only the entry fields test_macros and imports are read"""
    for entry in result["files"]:
        if entry.get("test_macros") is None or not (entry.get("exported_types") or entry.get("exported_functions")):
            continue
        if is_cpp_test_file(str(entry.get("path", "")), entry if entry.get("imports") is not None
                            else dict(entry, imports=(result.get("imports") or {}).get(entry.get("path"), []))):
            entry["exported_types"], entry["exported_functions"] = [], []
            entry.pop("gated_types", None)
            entry.pop("gated_functions", None)


def _drop_swift_test_exports(result: Dict) -> None:
    """Clear exported_types of the Swift entries of a test module (the files of a test target; the path rule already
    keeps a test path's types out, swift_symbols.takes_part_in_duplicates): test code takes no part in duplicate
    detection, and the model is read per build, so the cached entries keep what the file declares"""
    index = SwiftModuleIndex(result.get("swift_packages") or {})
    if not index.test_modules:
        return
    for entry in result["files"]:
        path = str(entry.get("path", ""))
        if path.endswith(".swift") and entry.get("exported_types") and index.module_of(path) in index.test_modules:
            entry["exported_types"] = []


def _drop_csharp_test_exports(result: Dict) -> None:
    """Clear exported_types of the C# entries the project index calls test code (the files of a test project; the
    path rule already keeps a test path's types out, csharp_symbols.takes_part_in_duplicates): test code takes no part
    in duplicate detection, and the model is read per build, so the cached entries keep what the file declares"""
    model = result.get("csharp_projects") or {}
    index = CsharpProjectIndex(model)
    if not index.test_projects:
        return
    for entry in result["files"]:
        path = str(entry.get("path", ""))
        if path.endswith(".cs") and entry.get("exported_types") and index.is_test(path):
            entry["exported_types"] = []


def _drop_php_test_exports(result: Dict) -> None:
    """Clear exported_functions and exported_types of the PHP entries in the autoload-dev paths of their Composer
    packages, the files entries included (test files take no part in duplicate detection, see build_project_map)"""
    model = result.get("php_packages") or {}
    # The dev flag of each prefix ([prefix, standard, directory, dev, package]), classmap path and files entry
    # ([path, dev, package]): nothing to clear without an autoload-dev entry of any kind
    flags = [(item, 3) for item in model.get("prefixes") or ()]
    flags += [(item, 1) for key in ("classmap", "files") for item in model.get(key) or ()]
    if not any(isinstance(item, (list, tuple)) and len(item) > at and item[at] is True for item, at in flags):
        return
    index = PhpPackageIndex(model)
    for entry in result["files"]:
        path = str(entry.get("path", ""))
        if path.endswith(".php") and index.in_test_directories(path):
            for field in ("exported_functions", "exported_types"):
                if field in entry:
                    entry[field] = []


def _locate_by_layout(by_path: Dict[str, FileInfo], root) -> None:
    """Set the module of the files of each family whose module the file layout sets (the family row's
    module_from_layout) by the family's _locate_<family>_files, given the family's files (by their language's family)"""
    for row in FAMILY_ROW.values():
        if row.module_from_layout:
            own = {path: info for path, info in by_path.items()
                   if getattr(language_family_row(info.language), "name", None) == row.name}
            globals()[f"_locate_{row.name}_files"](own, by_path, root)


def _locate_rust_files(rust: Dict[str, FileInfo], by_path: Dict[str, FileInfo], root) -> None:
    """Set the module path and crate of every Rust file of rust (rust_locations: the file layout below the nearest
    Cargo.toml and its [package] name), then honour #[path = "..."] on the mod declarations at the module level of
    a file: the file it names (relative to the declaring file's directory), when it lies inside the project and was
    scanned, is the module <declaring module>::<name>"""
    if not rust:
        return
    for path, (crate, module) in rust_locations(root, sorted(rust), lambda rel: rel in by_path or (
            root is not None and os.path.isfile(os.path.join(os.fspath(root), rel)))).items():
        rust[path].crate, rust[path].module = crate, module
    for path in sorted(rust):
        info = rust[path]
        for name, kind, target in info.modules or ():
            if kind != "file" or not target or "::" in name:
                continue
            joined = join_written(posixpath.dirname(path), target.replace("\\", "/"))
            if joined is None or joined not in rust:
                continue
            rust[joined].module = f"{info.module}::{name}" if info.module else name


def report_parse_errors(infos: Iterable[FileInfo]) -> None:
    """Log each file that failed to parse at debug level, then one summary warning"""
    failed = [info for info in infos if info.parse_error]
    for info in failed:
        write_log(f"cannot parse {info.path}: {info.parse_error}", "debug")
    if failed:
        names = ", ".join(info.path for info in failed[:5]) + (", ..." if len(failed) > 5 else "")
        write_log(f"{count_noun(len(failed), 'file')} cannot be parsed, parse_error recorded in the scan results: "
                  f"{names}", "warning")
