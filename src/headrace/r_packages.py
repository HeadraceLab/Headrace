"""
R packages - the package model of a project's R manifests, and the resolution of its source() and pkg::name references

The model is read from the DESCRIPTION and renv.lock files on the way from each R file up to the project root
(r_manifests.r_package_model; the NAMESPACE and .Rbuildignore beside a DESCRIPTION with them): a DESCRIPTION with a
Package field or a renv.lock is a sub-project (kind package when R/ sits beside the DESCRIPTION, else project), a
*.Rproj or _targets.R directory a working-directory root, and a file its .Rbuildignore leaves out of the package is
loose (design section 5).

RPackageIndex resolves the imports the scan records (scan_entries.r.r_imports: source:<path>, source:<dir>/ for a
directory source, source:? for a dynamic one, package:<name> for library() and its kin, package:<pkg>::<member> for
pkg::member, package:<pkg>:::<member> for pkg:::member) for an importer:
- a source: the written path relative to the importer's directory (a document's own), then to the nearest
  working-directory or sub-project root, then to the repository root; the first scanned R file wins; a directory
  source reaches every scanned .R and .r file below the directory (targets' tar_source() lists its directory
  recursively; a loader idiom with list.files() is resolved the same way, since the scan records the directory alone);
  a dynamic, absolute or outside path reaches nothing;
- pkg::member: the file of pkg's R/ that defines the member at top level, when pkg is a package sub-project of this
  repository (declared by the importer's manifest or not; the importer's own package from outside its R/) and pkg's
  NAMESPACE exports the member (or an exportPattern matches; pkg:::member whether exported or not); otherwise none,
  and graph.json keeps the string package:pkg (external_name: the member dropped);
- library(pkg) and its kin link to no file (decision 4); a package is external unless it is a package sub-project of
  this repository (is_external); the undeclared rule (undeclared) and the package-code rule (is_package_code) serve
  the dependency warnings of design 5.
Depends only on the logger, the language tables, the build-file matcher (through r_manifests) and the one judge of a
path written in a file (project_paths), so the scanner, the import resolver and the dependency checker can all use it.
"""
import posixpath
from typing import Dict, FrozenSet, Iterable, List, Optional, Set, Tuple

from .languages import R_SOURCE_SUFFIXES, R_SUFFIXES, is_r_document
from .project_paths import join_written
from .r_manifests import (  # noqa: F401  (re-exported: the readers and the model live in r_manifests)
    DEPENDENCY_FIELDS, DESCRIPTION_LIMIT, NAMESPACE_LIMIT, PACKAGE_CODE_DIR, RBUILDIGNORE_LIMIT, RENV_LOCK_LIMIT,
    build_ignore_patterns, build_ignored, empty_r_package_model, export_patterns, parse_description, parse_namespace,
    parse_renv_lock, project_r_packages, r_manifest_signature, r_package_model, read_description, read_namespace,
    read_rbuildignore, read_renv_lock)
from .r_manifests import _nearest, _normalize, names_matched

# The packages of the R distribution (standard packages). A project (not a package) may use any of them without
# declaring it. A package is judged as R CMD check judges it (tools:::.check_packages_used, QC.R): pkg::name,
# requireNamespace() and loadNamespace() may name a standard package other than methods and stats4 without declaring
# it, and library() or require() one of the six default packages; everything else is declared in DESCRIPTION
BASE_PACKAGES = frozenset({"base", "compiler", "datasets", "grDevices", "graphics", "grid", "methods", "parallel",
                           "splines", "stats", "stats4", "tcltk", "tools", "utils"})
_QUALIFIED_IMPLICIT = BASE_PACKAGES - {"methods", "stats4"}
_ATTACH_IMPLICIT = frozenset({"base", "datasets", "grDevices", "graphics", "stats", "utils"})
# The core members of the tidyverse (the packages library(tidyverse) attaches) and every package installing the
# tidyverse installs (the Imports of its DESCRIPTION at TIDYVERSE_PIN: release, commit of
# https://github.com/tidyverse/tidyverse): library(tidyverse) in a file, or a declared tidyverse, declares
# TIDYVERSE_INSTALLS for the undeclared warning (decisions, Addendum 6 ruling 4, widened by Addendum 8 (6)); no
# other meta-package declares more than itself
TIDYVERSE = "tidyverse"
TIDYVERSE_CORE = frozenset({"ggplot2", "dplyr", "tidyr", "readr", "purrr", "tibble", "stringr", "forcats",
                            "lubridate"})
TIDYVERSE_PIN = ("2.0.0", "ce4a7ba700c62bc306e601271076fcfea399c094")
TIDYVERSE_INSTALLS = TIDYVERSE_CORE | frozenset({
    "broom", "cli", "conflicted", "dbplyr", "dtplyr", "googledrive", "googlesheets4", "haven", "hms", "httr",
    "jsonlite", "magrittr", "modelr", "pillar", "ragg", "readxl", "reprex", "rlang", "rstudioapi", "rvest", "xml2"})
# The directory of a package's Rd files, whose documents the undeclared warning leaves out
MANUAL_DIR = "man"
# The manifest the undeclared warning names, by whether the sub-project has a DESCRIPTION
_DESCRIPTION_LABEL = "DESCRIPTION (Imports, Depends or Suggests)"
_RENV_LABEL = "renv.lock"
_R_SUFFIXES_LOWER = tuple(suffix.lower() for suffix in R_SUFFIXES)


def is_r_path(path: str) -> bool:
    """Whether a path names an R file by its extension (languages.R_SUFFIXES, in any case: the resolver reads a
    written file's path as the checks do)"""
    return str(path).replace("\\", "/").rsplit("/", 1)[-1].lower().endswith(_R_SUFFIXES_LOWER)


def package_import(package) -> str:
    """The import string of a package reference of the reader (r_records: name, form, member): package:<name>,
    package:<name>::<member> for pkg::member, package:<name>:::<member> for pkg:::member"""
    if not package.member:
        return f"package:{package.name}"
    return f"package:{package.name}{':::' if package.form == ':::' else '::'}{package.member}"


def split_import(path: str) -> Tuple[Optional[str], str]:
    """(kind, rest) of an import string the scan records: ("source", path) for source:<path>, source:<dir>/ and
    source:?; ("package", name) for package:<name> and package:<pkg>::<member>; (None, path) for any other string"""
    text = str(path)
    for kind in ("source", "package"):
        if text.startswith(kind + ":"):
            return kind, text[len(kind) + 1:]
    return None, text


def r_index_of_project(project_map: Dict, root) -> "RPackageIndex":
    """The index of scan results, over their r_packages or the manifests on disk under root (project_r_packages;
    the of_project hook of the family index, resolution.FAMILY_INDEXES["r"])"""
    return RPackageIndex(project_r_packages(project_map, root), list(project_map.get("files") or ()),
                         project_map.get("imports"))


def r_index_of_scan(project_map: Dict, files: list, given) -> "RPackageIndex":
    """The index of the scan results' files over their r_packages, else over the model of the index given (a callable
    returning the resolution context's index, or None): the of_scan hook of the family index"""
    model = project_map.get("r_packages")
    if not isinstance(model, dict):
        model = given().model if given is not None else {}
    return RPackageIndex(model, files, project_map.get("imports"))


def _join_code(directory: str) -> str:
    """The prefix of the files of a sub-project's R/ ("R/" for the root)"""
    return f"{directory}/{PACKAGE_CODE_DIR}/" if directory else f"{PACKAGE_CODE_DIR}/"


class RPackageIndex:
    """The sub-projects of a project's R manifests (a package model, see r_manifests.r_package_model) and what the
    importers' imports resolve to (see the module docstring for the rules). entries are the scan entries of the
    project's files: a file must be one of them to be reached, and the top_level_functions and r_defines of a
    package's R/ files say what each defines. imports (project_map["imports"]) are taken for the shape of the other
    indexes and not read"""

    def __init__(self, model: Optional[Dict] = None, entries: Iterable = (),
                 imports: Optional[Dict[str, Iterable[str]]] = None):
        self._model = model if isinstance(model, dict) else empty_r_package_model()
        self._subprojects: Dict[str, Dict] = {str(key): value for key, value in
                                              (self._model.get("subprojects") or {}).items() if isinstance(value, dict)}
        self._workdirs = {str(directory) for directory in self._model.get("workdirs") or ()}
        self._build_ignored = {str(path) for record in self._subprojects.values()
                               for path in record.get("build_ignored") or ()}
        # Package name -> the directory of the package sub-project of that name (the first in path order)
        self._packages: Dict[str, str] = {}
        for directory in sorted(self._subprojects):
            record = self._subprojects[directory]
            if record.get("kind") == "package" and record.get("name") and record["name"] not in self._packages:
                self._packages[str(record["name"])] = directory
        self._entries: Dict[str, Dict] = {}
        # Directory -> the scanned R files directly in it (directory sources), and the R scripts (.R, .r) by prefix
        self._files: set = set()
        for entry in entries or ():
            path = _normalize(str(entry.get("path", ""))) if isinstance(entry, dict) else _normalize(str(entry))
            if path and path.endswith(R_SUFFIXES):
                self._files.add(path)
                if isinstance(entry, dict):
                    self._entries[path] = entry
        self._scripts = sorted(path for path in self._files if path.endswith(R_SOURCE_SUFFIXES))
        # Directory -> the scripts below it (built on the first directory source, see _below)
        self._below_index: Optional[Dict[str, List[str]]] = None
        self._patterns: Dict[str, list] = {}
        # Directory of a package -> {a name: the files of its R/ that define it, in path order} (_defining)
        self._definers: Dict[str, Dict[str, List[str]]] = {}

    @property
    def model(self) -> Dict:
        """The package model the index was built from"""
        return self._model

    # ---------- the place of a file ----------

    def subproject_of(self, path: str) -> Optional[str]:
        """The directory ("" for the root) of the sub-project a file belongs to: the nearest DESCRIPTION or renv.lock
        directory above it; None for a loose file and for one the package's .Rbuildignore leaves out"""
        rel = _normalize(path)
        if rel in self._build_ignored:
            return None
        return _nearest(rel, self._subprojects)

    def workdir_of(self, path: str) -> Optional[str]:
        """The nearest working-directory root (a *.Rproj or _targets.R directory) or sub-project directory enclosing
        a file, whichever is nearer; None for none"""
        return _nearest(_normalize(path), self._workdirs | set(self._subprojects))

    def is_package_code(self, path: str) -> bool:
        """Whether a file is package code: below the R/ directory of a package sub-project (kind package) and not
        build-ignored"""
        rel = _normalize(path)
        owner = self.subproject_of(rel)
        if owner is None or self._subprojects[owner].get("kind") != "package":
            return False
        code = f"{owner}/{PACKAGE_CODE_DIR}/" if owner else f"{PACKAGE_CODE_DIR}/"
        return rel.startswith(code)

    def is_manual_document(self, path: str) -> bool:
        """Whether a file is an R Markdown or Quarto document below the man/ directory of its sub-project (a roxygen
        child document such as man/rmd/select.Rmd, evaluated only by the maintainer's document(); decisions
        Addendum 9)"""
        rel = _normalize(path)
        owner = self.subproject_of(rel)
        if owner is None or not is_r_document(rel):
            return False
        return rel.startswith(f"{owner}/{MANUAL_DIR}/" if owner else f"{MANUAL_DIR}/")

    def own_package(self, path: str) -> Optional[str]:
        """The name of the package a file belongs to (its sub-project's Package field); None for a loose file and a
        project sub-project"""
        owner = self.subproject_of(path)
        if owner is None or self._subprojects[owner].get("kind") != "package":
            return None
        name = self._subprojects[owner].get("name")
        return str(name) if name else None

    def declared(self, importer: str) -> Optional[FrozenSet[str]]:
        """The packages the importer's sub-project declares (DESCRIPTION and renv.lock together); None for a loose
        file"""
        owner = self.subproject_of(importer)
        if owner is None:
            return None
        return frozenset(str(name) for name in self._subprojects[owner].get("declared") or ())

    # ---------- the import strings ----------

    @staticmethod
    def package_name(imp: str) -> Optional[str]:
        """The package a package: import names (package:dplyr::filter and package:dplyr both give dplyr); None for
        any other import"""
        kind, rest = split_import(imp)
        return rest.split("::", 1)[0] if kind == "package" and rest else None

    @staticmethod
    def external_name(imp: str) -> str:
        """The string graph.json links to for an import that reaches no file: package:<pkg> for a pkg::member
        reference (the member dropped, decisions Addendum 2), the import itself otherwise"""
        kind, rest = split_import(imp)
        return f"package:{rest.split('::', 1)[0]}" if kind == "package" and "::" in rest else str(imp)

    # ---------- resolution ----------

    def _bases(self, importer: str) -> List[str]:
        """The directories a written source path is tried against, in order: the importer's own, the nearest
        working-directory or sub-project root, the repository root (each once)"""
        own = posixpath.dirname(importer)
        workdir = self.workdir_of(importer)
        return list(dict.fromkeys([own] + ([workdir] if workdir is not None else []) + [""]))

    def _below(self, directory: str) -> List[str]:
        """The scanned R scripts below a directory, at any depth, sorted (every script for ""): from the scripts
        indexed once by each directory above them, so a directory source costs the files it reaches, not a pass over
        every script (decisions Addendum 12 B4)"""
        if self._below_index is None:
            below: Dict[str, List[str]] = {}
            for path in self._scripts:
                directory_of = posixpath.dirname(path)
                while True:
                    below.setdefault(directory_of, []).append(path)
                    if not directory_of:
                        break
                    directory_of = posixpath.dirname(directory_of)
            self._below_index = below
        return list(self._below_index.get(directory, ()))

    def source_targets(self, written: str, importer: str, itself: bool = False) -> List[str]:
        """The files a source string (the part after source:) reaches from the importer: for a file path, the first
        scanned R file of the bases (_bases); for a directory path (ending in /), every scanned R script below the
        first base that holds one; none for ?, an absolute path or one leading outside the project. The importer
        itself is left out unless itself is set"""
        text = str(written).replace("\\", "/")
        if text in ("?", "") or text.startswith("~"):   # ~ is the home directory in R, never the project
            return []
        directory = text.endswith("/")
        for base in self._bases(importer):
            candidate = join_written(base, text)   # as written; the judge's answer has no trailing /
            if candidate is None:
                continue
            if directory:
                found = [path for path in self._below(candidate) if itself or path != importer]
                if found:
                    return found
            elif candidate in self._files and (itself or candidate != importer):
                return [candidate]
        return []

    def keeps_unresolved(self, imp: str, importer: str) -> bool:
        """Whether graph.json keeps the string of a reference that reaches no file (decisions Addendum 12): not for
        a source of a path built at run time (source:?, which unrelated scripts would share as one node), nor for a
        source that reaches the importer itself only (a file sourcing itself, a directory loader of its own
        directory); every other reference, an unresolved literal and a package among them, keeps it"""
        kind, rest = split_import(imp)
        if kind != "source":
            return True
        if rest in ("?", ""):
            return False
        return self.source_targets(rest, _normalize(importer), itself=True) != [_normalize(importer)]

    def _exports(self, directory: str, name: str) -> bool:
        """Whether the NAMESPACE of a package sub-project exports a name (listed, or matched by an exportPattern)"""
        record = self._subprojects[directory]
        if name in (record.get("exports") or ()):
            return True
        if "pattern_exports" in record:  # matched when the model was built, in repository_regex's limited child
            return name in record["pattern_exports"]
        if directory not in self._patterns:
            shown = f"{directory}/NAMESPACE" if directory else "NAMESPACE"
            self._patterns[directory] = export_patterns([str(p) for p in record.get("export_patterns") or ()], shown)
        return any(pattern.search(name) for pattern in self._patterns[directory])

    def _defining(self, directory: str, name: str) -> List[str]:
        """The files of a package's R/ (not build-ignored) that define a name at top level (a top-level function or an
        assignment of r_defines), in path order"""
        if directory not in self._definers:
            found: Dict[str, List[str]] = {}
            for path in sorted(self._entries):
                if not self._in_code_of(directory, path):
                    continue
                entry = self._entries[path]
                names = [str(item) for item in entry.get("top_level_functions") or ()]
                names += [str(item[0]) for item in entry.get("r_defines") or ()
                          if isinstance(item, (list, tuple)) and item]
                for defined in dict.fromkeys(names):
                    found.setdefault(defined, []).append(path)
            self._definers[directory] = found
        return self._definers[directory].get(name, [])

    def _definer(self, directory: str, name: str) -> Optional[str]:
        """The file that a package's name is linked to: the first in path order that defines it (_defining); None for none"""
        return next(iter(self._defining(directory, name)), None)

    def _in_code_of(self, directory: str, path: str) -> bool:
        """Whether a file lies under the R/ of a package sub-project and is not build-ignored: only such a one defines a
        name of the package"""
        return path.startswith(_join_code(directory)) and path not in self._build_ignored

    def _named(self, name: str, importer: str) -> Optional[Tuple[str, str, bool]]:
        """What a package reference (the part after package:) names where the importer may link by it: (the directory of the
        package sub-project, the member, whether it is written pkg:::member, which needs no export); None for a reference
        with no member (library(pkg)), a package that is none of this repository, and code of the package itself. The one
        place of these conditions: package_targets and may_have_led_into ask it, and each asks the export in its own way"""
        package, separator, member = str(name).partition("::")
        internal = member.startswith(":")
        member = member[1:] if internal else member
        directory = self._packages.get(package)
        if not separator or not member or directory is None or (directory == self.subproject_of(importer)
                                                                and self.is_package_code(importer)):
            # A sibling links whether or not the importer declares it, the own package from outside its R/ (tests,
            # vignettes, inst/), whose files have no links among themselves (decisions Addendum 12; the undeclared
            # warning is a finding of its own)
            return None
        return directory, member, internal

    def package_targets(self, name: str, importer: str) -> List[str]:
        """The file a package reference (the part after package:) reaches from the importer: for pkg::member, the
        file of pkg's R/ defining the member at top level when pkg is a package sub-project of this repository
        (declared or not; the importer's own package from outside its R/) and pkg's NAMESPACE exports the member
        (pkg:::member, written member as :member, reaches an internal one too, as in R); none otherwise (library(pkg)
        links nothing)"""
        named = self._named(name, importer)
        if named is None:
            return []
        directory, member, internal = named
        if not (internal or self._exports(directory, member)):
            return []
        found = self._definer(directory, member)
        return [found] if found is not None and found != _normalize(importer) else []

    def may_have_led_into(self, unread: Iterable[str], imports: Dict[str, Iterable[str]]) -> Dict[str, Set[str]]:
        """{an unread file: the files of imports ({file: its import strings}) with a package reference that may have led
        into it}, for the files of an old side that the scan could not read (core_cycles, ledger row N-476): the unread file
        is part of the package named, and may have defined the member, since no file that was read does, or only one after it
        in path order (_definer takes the first). A source() needs nothing here: it goes by the path (source_targets).

        The export is asked as package_targets asks it, but for a member that no file that was read defines: the model
        matched the exportPatterns against the names of the files that were read alone (pattern_exports), so the patterns
        are asked of that member here, in the limited child, once for all, and not before such a member is met"""
        unread = {_normalize(rel) for rel in unread if str(rel).endswith(R_SUFFIXES)}
        found: Dict[str, Set[str]] = {}
        asked: Dict[str, List[Tuple[str, str, List[str]]]] = {}  # directory -> [(the member, the importer, the unread files)]
        for importer, references in imports.items() if unread else ():
            for reference in (references or ()) if str(importer).endswith(R_SUFFIXES) else ():
                kind, rest = split_import(reference)
                named = self._named(rest, importer) if kind == "package" else None
                if named is None:
                    continue
                directory, member, internal = named
                read = next((rel for rel in self._defining(directory, member) if rel not in unread), None)
                into = [rel for rel in unread if self._in_code_of(directory, rel) and rel != _normalize(importer)
                        and (read is None or rel < read)]
                if not into:
                    continue
                if internal or member in (self._subprojects[directory].get("exports") or ()) or (
                        read is not None and self._exports(directory, member)):
                    for rel in into:
                        found.setdefault(rel, set()).add(importer)
                elif read is None:
                    asked.setdefault(directory, []).append((member, importer, into))
        patterns = [([str(each) for each in self._subprojects[directory].get("export_patterns") or ()],
                     [member for member, _, _ in those]) for directory, those in asked.items()]
        for those, exported in zip(asked.values(), names_matched(patterns)):
            for member, importer, into in those:
                for rel in into if member in exported else ():
                    found.setdefault(rel, set()).add(importer)
        return found

    def targets(self, imp: str, importer: str) -> List[str]:
        """The project files an import string of the importer (a project-relative path) reaches, without the
        importer itself: the sources of source_targets, the file of package_targets, none for any other string"""
        kind, rest = split_import(imp)
        importer = _normalize(importer)
        if kind == "source":
            return self.source_targets(rest, importer)
        if kind == "package":
            return self.package_targets(rest, importer)
        return []

    def is_external(self, imp: str, importer: str = "") -> bool:
        """Whether an import lies outside the project: a package reference whose package is no package sub-project
        of this repository (the base packages included); a source is never external"""
        package = self.package_name(imp)
        return package is not None and package not in self._packages

    def undeclared(self, imp: str, importer: str, form: str = "::", attached=()) -> Optional[str]:
        """The manifest an undeclared package reference of the importer is reported against (design 5): the importer
        belongs to a sub-project (not loose, not build-ignored) and the package is neither declared there, nor
        implicit, nor the sub-project's own package; None otherwise. Implicit in a project: every standard package
        (BASE_PACKAGES); in a package, as R CMD check allows: the standard packages but methods and stats4 for a
        qualified name, requireNamespace() or loadNamespace() (form "::", ":::", "requireNamespace",
        "loadNamespace"), the six default packages for library() or require() (form "library", "require"). A
        TIDYVERSE_INSTALLS member is declared when the sub-project declares tidyverse or the importer attaches it
        (attached: the packages the file attaches with library() or require()). The label names DESCRIPTION when the
        sub-project has one, else renv.lock"""
        package = self.package_name(imp)
        owner = self.subproject_of(importer)
        if package is None or owner is None:
            return None
        record = self._subprojects[owner]
        if record.get("kind") != "package":
            implicit = BASE_PACKAGES
        else:
            implicit = _ATTACH_IMPLICIT if form in ("library", "require") else _QUALIFIED_IMPLICIT
        declared = record.get("declared") or ()
        if package in declared or package in implicit or package == record.get("name"):
            return None
        if package in TIDYVERSE_INSTALLS and (TIDYVERSE in declared or TIDYVERSE in attached):
            return None
        manifests = [str(item) for item in record.get("manifests") or ()]
        return _DESCRIPTION_LABEL if any(posixpath.basename(item) == "DESCRIPTION" for item in manifests) \
            else _RENV_LABEL


def with_manifests_above(index: "RPackageIndex", root, path: str) -> "RPackageIndex":
    """The index, extended by the manifests on disk above an R file it does not hold (the first file of a
    package, written before any scan has seen one there: decisions Addendum 12 B2): the sub-projects and
    working-directory roots of r_package_model(root, [path]) that the model lacks (a DESCRIPTION with a Package
    field is a package when the file lies in the R/ beside it, which the file creates); the index itself for a
    file it holds, a path without an R suffix, or without root"""
    rel = _normalize(path)
    if root is None or not rel or rel in index._files or not is_r_path(rel):
        return index
    extra = r_package_model(root, [rel])
    owner = _nearest(rel, extra.get("subprojects") or {})
    record = (extra.get("subprojects") or {}).get(owner)
    if record is not None and record.get("name") and rel.startswith(_join_code(owner)):
        # The file is written into the package's R/, which it creates
        record["kind"] = "package"
    model = dict(index._model)
    model["subprojects"] = {**(extra.get("subprojects") or {}), **index._subprojects}
    model["workdirs"] = sorted(index._workdirs | set(extra.get("workdirs") or ()))
    return RPackageIndex(model, [index._entries.get(file, file) for file in sorted(index._files)])
