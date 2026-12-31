"""The R package model and its readers (design section 5; tests 21-24 of section 14, cluster B).

- 21: the readers: DESCRIPTION (DCF, 1 MB, UTF-8 then Latin-1, continuations, constraints and R dropped), renv.lock
  (JSON, 4 MB, the keys of Packages), NAMESPACE (1 MB: export, exportPattern, S3method, import, importFrom) and
  .Rbuildignore (64 KB, one regex per line, a bad one dropped with a warning), each bounded;
- 22: the model (r_package_model): sub-projects (a DESCRIPTION with Package:, kind package with R/ beside it, else
  project; a renv.lock), the working directories (*.Rproj, _targets.R), the loose count, the build-ignored files;
- 23: source resolution: the importer's directory, the nearest working-directory or sub-project root, the repository
  root; directory sources; the first scanned file wins;
- 24: pkg::name edges (the arrow-adbc shape): declared and exported gives an edge; undeclared, not exported or
  external gives none; unqualified never; library() never.

Each docstring names the mutant the test catches.
"""
import ast
import json
import os
from pathlib import Path

import pytest


from headrace import r_manifests, r_packages
from headrace.r_manifests import (DESCRIPTION_LIMIT, NAMESPACE_LIMIT, RBUILDIGNORE_LIMIT, RENV_LOCK_LIMIT,
                                build_ignore_patterns, parse_description, parse_namespace, parse_renv_lock)


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            path.write_bytes(text)
        else:
            path.write_text(text, encoding="utf-8")
    return root


# The modules of the R package model: the index and the readers split out of it
PACKAGE_MODULES = ("r_packages.py", "r_manifests.py")


def test_the_modules_import_only_the_logger_languages_source_walk_and_project_paths():
    """The php_composer precedent: the package model imports nothing else from the package, so the scanner, the
    resolver and the checker can all use it (project_paths, a leaf: self-compliance F4). Mutant: an import of the
    recognizer"""
    for name in PACKAGE_MODULES:
        tree = ast.parse((Path(r_packages.__file__).parent / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level:
                # build_file_patterns: split out of source_walk (stream size-headroom), counted with it;
                # repository_files: the one reader of repository files (line R-C), a leaf on log and safe_io
                # repository_regex: the regexes of .Rbuildignore and exportPattern run in its limited child (line R-D)
                # bracket_pairs: a leaf (it imports nothing of the package), the one function that pairs the
                # brackets of a NAMESPACE's directives, shared with the C# syntax helpers;
                # result_notes and visible: a manifest's patterns not used named in the result (line R-D at the join
                # with line R-C), both leaves of the foundation
                assert node.module in (("log", "languages", "source_walk", "build_file_patterns", "project_paths",
                                        "repository_files", "repository_regex", "bracket_pairs", "result_notes",
                                        "visible")
                                       + tuple(m[:-3] for m in PACKAGE_MODULES)), \
                    (name, ast.dump(node))
            elif isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("headrace"), (name, ast.dump(node))


# ---------- 21. the readers ----------

DESCRIPTION = """Type: Package
Package: dplyr
Title: A Grammar of Data Manipulation
Version: 1.2.1.9000
Depends:
    R (>= 4.1.0),
    methods
Imports:
    cli (>= 3.6.2),
    generics,
    rlang (>= 1.1.7)
LinkingTo: cpp11
Suggests:
    testthat (>= 3.1.5), withr,
    knitr
Enhances: dbplyr
Collate:
    'aaa.R'
    "join.R"
    utils.R
Remotes: tidyverse/dplyr, r-lib/rlang@main
Encoding: UTF-8
"""


def test_a_description_gives_its_package_fields_collate_and_remotes():
    """DCF with continuations; constraints and R dropped; Collate names quoted or bare. Mutant: a continuation line
    starts a field, a constraint stays, or R is kept"""
    facts = parse_description(DESCRIPTION)
    assert facts["package"] == "dplyr"
    assert facts["fields"] == {"Depends": ["methods"], "Imports": ["cli", "generics", "rlang"], "LinkingTo": ["cpp11"],
                               "Suggests": ["testthat", "withr", "knitr"], "Enhances": ["dbplyr"]}
    assert facts["collate"] == ["aaa.R", "join.R", "utils.R"]
    assert facts["remotes"] == ["tidyverse/dplyr", "r-lib/rlang@main"]


def test_a_description_without_a_package_line_or_of_the_wrong_shape_is_empty():
    """Mutant: a missing Package line gives a name, or a non-string gives a record"""
    assert parse_description("Title: notes\nImports: x\n") == {"package": "", "type": "", "fields": {"Imports": ["x"]},
                                                              "collate": [], "remotes": []}
    assert parse_description("") == {"package": "", "type": "", "fields": {}, "collate": [], "remotes": []}
    assert parse_description(None) == {"package": "", "type": "", "fields": {}, "collate": [], "remotes": []}
    assert parse_description("Type: project\nImports: x\n")["type"] == "project"  # rework R2, Addendum 12
    assert parse_description("Package: a\n\nPackage: b\nImports: c\n")["package"] == "a"


def test_a_description_is_read_as_utf_8_then_latin_1(tmp_path):
    """Mutant: Latin-1 text is dropped"""
    from headrace.r_manifests import read_description
    _write(tmp_path, {"utf8/DESCRIPTION": "\ufeffPackage: utf\nTitle: Ångström\nImports: x\n".encode("utf-8"),
                      "latin/DESCRIPTION": "Package: pkg\nAuthor: Jos\xe9\nImports: y\n".encode("latin-1")})
    assert read_description(tmp_path, "utf8") == {"package": "utf", "type": "", "fields": {"Imports": ["x"]},
                                                  "collate": [], "remotes": []}
    assert read_description(tmp_path, "latin")["fields"] == {"Imports": ["y"]}
    assert read_description(tmp_path, "none") is None


def test_the_readers_are_bounded(tmp_path, caplog):
    """A manifest above its limit is read as empty, with a warning (the scan's logger). Mutant: a limit missing"""
    from headrace.r_manifests import read_description, read_namespace, read_rbuildignore, read_renv_lock
    assert (DESCRIPTION_LIMIT, RENV_LOCK_LIMIT, NAMESPACE_LIMIT, RBUILDIGNORE_LIMIT) == (1 << 20, 4 << 20, 1 << 20,
                                                                                         64 << 10)
    _write(tmp_path, {"DESCRIPTION": "Package: big\nImports: x\n" + "#" * DESCRIPTION_LIMIT,
                      "renv.lock": json.dumps({"Packages": {"x": {}}}) + " " * RENV_LOCK_LIMIT,
                      "NAMESPACE": "export(a)\n" + "#" * NAMESPACE_LIMIT,
                      ".Rbuildignore": "^x$\n" + "#" * RBUILDIGNORE_LIMIT})
    warnings = []
    assert read_description(tmp_path, "", warnings)["package"] == ""
    assert read_renv_lock(tmp_path, "", warnings) == []
    assert read_namespace(tmp_path, "", warnings)["exports"] == []
    assert read_rbuildignore(tmp_path, "", warnings) == []
    assert len(warnings) == 4 and all("larger than" in warning for warning in warnings)


def test_renv_lock_gives_the_package_names():
    """Mutant: the R entry or another top-level key is read as a package"""
    text = json.dumps({"R": {"Version": "4.3.1"}, "Packages": {"dplyr": {"Version": "1.1"}, "cli": {}}})
    assert parse_renv_lock(text) == ["cli", "dplyr"]
    assert parse_renv_lock("{not json") == [] and parse_renv_lock(json.dumps([1])) == []
    assert parse_renv_lock(json.dumps({"Packages": [1, 2]})) == []


NAMESPACE = """# Generated by roxygen2: do not edit by hand

S3method("$<-",grouped_df)
S3method(arrange,data.frame)
S3method(print, "NULL")
export(across)
export("filter", mutate)
export(
  summarise,
  summarize
)
exportPattern("^[^\\\\.]")
exportPattern("^tidy_")
exportClasses(Lazy)
exportMethods(show)
import(rlang)
importFrom(stats, setNames, sd)
importFrom("utils", head)
if (getRversion() >= "4.3.0") S3method(sort, grouped_df)
useDynLib(dplyr, .registration = TRUE)
"""


def test_a_namespace_gives_its_exports_patterns_s3_methods_and_imports():
    """Directives over several lines, quoted names, a conditional directive. Mutant: a quoted name keeps its quotes,
    or the pattern is not unescaped"""
    facts = parse_namespace(NAMESPACE)
    assert facts["exports"] == ["across", "filter", "mutate", "summarise", "summarize"]
    assert facts["export_patterns"] == ["^[^\\.]", "^tidy_"]
    assert facts["s3_methods"] == [["$<-", "grouped_df"], ["arrange", "data.frame"], ["print", "NULL"],
                                   ["sort", "grouped_df"]]
    assert facts["imports"] == ["rlang", "stats", "utils"]
    assert parse_namespace("") == {"exports": [], "export_patterns": [], "s3_methods": [], "imports": []}


def test_an_export_pattern_that_does_not_compile_is_dropped_with_a_warning():
    """Mutant: a bad pattern raises, or is kept"""
    warnings = []
    patterns = r_manifests.export_patterns(["^[a", "^ok_"], "pkg/NAMESPACE", warnings)
    assert [pattern.pattern for pattern in patterns] == ["^ok_"]
    assert warnings == ["pkg/NAMESPACE: the exportPattern '^[a' is not a regular expression Headrace can read; it is "
                        "not used"]


def test_rbuildignore_gives_one_pattern_per_line_matched_case_insensitively_against_the_relative_path():
    """R CMD build: perl = TRUE, ignore.case = TRUE, a directory match excludes everything below it. Mutant: a
    case-sensitive match, or a pattern tried against the base name only"""
    warnings = []
    patterns = build_ignore_patterns("^revdep$\n^.*\\.Rproj$\n\n^data-raw$\n^[a\n^README\\.Rmd$\n", "pkg/.Rbuildignore",
                                     warnings)
    assert [pattern.pattern for pattern in patterns] == ["^revdep$", "^.*\\.Rproj$", "^data-raw$", "^README\\.Rmd$"]
    assert warnings == ["pkg/.Rbuildignore: the pattern '^[a' is not a regular expression Headrace can read; it is "
                        "not used"]
    ignored = r_manifests.build_ignored
    assert ignored("revdep/check.R", patterns) and ignored("REVDEP/x/y.R", patterns)
    assert ignored("dplyr.Rproj", patterns) and ignored("data-raw/starwars.R", patterns)
    assert ignored("README.Rmd", patterns)
    assert not ignored("R/revdep.R", patterns) and not ignored("data-raw-old/x.R", patterns)
    assert not ignored("R/arrange.R", patterns)


# ---------- 22. the model ----------

from headrace.r_packages import empty_r_package_model, project_r_packages, r_package_model  # noqa: E402

PACKAGE = {
    "DESCRIPTION": "Package: pkg\nImports: rlang, cli (>= 3.0)\nSuggests: testthat\n",
    "NAMESPACE": "export(f)\nexportPattern(\"^g_\")\nS3method(print, pkg)\nimportFrom(rlang, abort)\n",
    ".Rbuildignore": "^data-raw$\n^.*\\.Rproj$\n",
    "pkg.Rproj": "", "R/a.R": "f <- function() 1\n", "R/b.R": "g_x <- function() 2\n",
    "data-raw/make.R": "library(readr)\n", "vignettes/v.Rmd": "", "tests/testthat/test-a.R": "",
}


def _entries(root: Path) -> list:
    return [{"path": str(path.relative_to(root)).replace(os.sep, "/")} for path in sorted(root.rglob("*"))
            if path.is_file()]


def test_a_package_with_its_manifests_and_a_build_ignored_file(tmp_path):
    """Kind package (R/ beside the DESCRIPTION), the manifests read, the declared set, the exports and patterns, the S3
    methods, the build-ignored file loose. Mutant: build_ignored empty, or the kind project"""
    root = _write(tmp_path, PACKAGE)
    model = r_package_model(root, _entries(root))
    assert model == {
        "subprojects": {"": {"kind": "package", "name": "pkg", "manifests": ["DESCRIPTION", "NAMESPACE", ".Rbuildignore"],
                             "declared": ["cli", "rlang", "testthat"], "exports": ["f"], "export_patterns": ["^g_"],
                             "pattern_exports": [], "s3_methods": [["print", "pkg"]], "collate": [],
                             "build_ignored": ["data-raw/make.R"]}},
        "workdirs": [""], "loose": 1}


def test_kinds_a_project_description_a_renv_lock_and_both(tmp_path):
    """A DESCRIPTION without R/ beside it is a project; a renv.lock alone is a project without a name; the two in one
    directory are one sub-project declaring both sets. Mutant: a renv.lock gives no sub-project"""
    root = _write(tmp_path, {"book/DESCRIPTION": "Package: book\nImports: ggplot2\n", "book/index.qmd": "",
                             "pipe/renv.lock": json.dumps({"Packages": {"targets": {}, "dplyr": {}}}), "pipe/run.R": "",
                             "both/DESCRIPTION": "Package: both\nImports: a\n", "both/renv.lock": json.dumps({"Packages": {"b": {}}}),
                             "both/x.R": ""})
    model = r_package_model(root, _entries(root))
    assert model["subprojects"]["book"] == {"kind": "project", "name": "book", "manifests": ["book/DESCRIPTION"],
                                           "declared": ["ggplot2"], "exports": [], "export_patterns": [],
                                           "pattern_exports": [], "s3_methods": [], "collate": [], "build_ignored": []}
    assert model["subprojects"]["pipe"]["kind"] == "project" and model["subprojects"]["pipe"]["name"] == ""
    assert model["subprojects"]["pipe"]["manifests"] == ["pipe/renv.lock"]
    assert model["subprojects"]["pipe"]["declared"] == ["dplyr", "targets"]
    assert model["subprojects"]["both"]["manifests"] == ["both/DESCRIPTION", "both/renv.lock"]
    assert model["subprojects"]["both"]["declared"] == ["a", "b"]
    assert model["workdirs"] == [] and model["loose"] == 0


def test_a_description_without_a_package_line_gives_no_sub_project(tmp_path):
    """Its R files are loose. Mutant: every DESCRIPTION is a sub-project"""
    root = _write(tmp_path, {"DESCRIPTION": "Title: notes\n", "a.R": "", "b.Rmd": ""})
    assert r_package_model(root, _entries(root)) == {"subprojects": {}, "workdirs": [], "loose": 2}


def test_working_directories_and_nested_packages(tmp_path):
    """*.Rproj and _targets.R directories are working-directory roots; a package below the root is a sub-project of
    its own directory; the manifests of a directory with no R file below it are not read. Mutant: a directory
    without R files read, or a workdir recorded as a sub-project"""
    # (pkgs/, not r/: the fixture lives on a case-insensitive file system beside R/)
    files = {"proj.Rproj": "", "_targets.R": "list()\n", "R/f.R": "", "pipeline/_targets.R": "", "pipeline/a.R": "",
             "pkgs/adbcdrivermanager/DESCRIPTION": "Package: adbcdrivermanager\n", "pkgs/adbcdrivermanager/R/a.R": "",
             "pkgs/adbcdrivermanager/adbcdrivermanager.Rproj": "", "docs/DESCRIPTION": "Package: docs\n",
             "docs/index.md": ""}
    root = _write(tmp_path, files)
    model = r_package_model(root, _entries(root))
    assert set(model["subprojects"]) == {"pkgs/adbcdrivermanager"}
    assert model["subprojects"]["pkgs/adbcdrivermanager"]["kind"] == "package"
    assert model["workdirs"] == ["", "pipeline", "pkgs/adbcdrivermanager"]
    assert model["loose"] == 4  # _targets.R, R/f.R, pipeline/_targets.R, pipeline/a.R (the package's R/a.R is its own)


def test_the_empty_model_and_project_r_packages(tmp_path):
    """No R file: the empty model; project_r_packages reads the scan results' model, else the disk under root, else
    the empty model. Mutant: the disk read without a root"""
    assert empty_r_package_model() == {"subprojects": {}, "workdirs": [], "loose": 0}
    root = _write(tmp_path, {"a.py": "", "DESCRIPTION": "Package: x\n"})
    assert r_package_model(root, _entries(root)) == empty_r_package_model()
    _write(root, {"R/a.R": ""})
    held = {"subprojects": {"": {"kind": "package"}}, "workdirs": [], "loose": 0}
    assert project_r_packages({"r_packages": held}, root) is held
    assert project_r_packages({"files": _entries(root)}, root)["subprojects"][""]["name"] == "x"
    assert project_r_packages({"files": _entries(root)}, None) == empty_r_package_model()
    assert project_r_packages(None, None) == empty_r_package_model()


def test_the_scan_records_the_model(tmp_path):
    """The scan results carry r_packages as they carry php_packages. Mutant: project_map builds no R model"""
    from headrace.scanner import ProjectScanner
    root = _write(tmp_path, PACKAGE)
    project_map = ProjectScanner(root, "r", gitignore=None).scan()
    assert project_map["r_packages"] == r_package_model(root, project_map["files"])
    assert project_map["r_packages"]["subprojects"][""]["build_ignored"] == ["data-raw/make.R"]
    empty = ProjectScanner(_write(tmp_path / "py", {"a.py": ""}), "python", gitignore=None).scan()
    assert empty["r_packages"] == empty_r_package_model()


# ---------- 23. source resolution ----------

from headrace.r_packages import RPackageIndex, is_r_path, split_import  # noqa: E402
from headrace.scanner import ProjectScanner  # noqa: E402

SOURCES = {
    "proj.Rproj": "",
    "run.R": 'source("R/a.R")\nsource("missing.R")\nsource(path)\nlapply(list.files("R", full.names = TRUE), source)\n'
             'source("/abs/x.R")\nsource("../outside.R")\n',
    "R/a.R": 'source("b.R")\n',
    "R/b.R": 'source("util/c.R")\nsys.source("sub/d.R", envir = e)\n',
    "util/c.R": "", "R/sub/d.R": "", "R/sub/b.R": "",
    "docs/notes.Rmd": "Prose\n\n```{r}\nsource(\"R/a.R\")\nsource(\"helper.R\")\n```\n", "docs/helper.R": "",
    "pipe/_targets.R": 'library(targets)\ntar_source()\nsource("R/x.R")\n', "pipe/R/x.R": "", "pipe/R/deep/y.R": "",
    "pipe/R/x.py": "", "pipe/scripts/go.R": 'source("R/x.R")\n', "R/x.R": "",
}


def _index(root: Path, files: dict) -> RPackageIndex:
    _write(root, files)
    project_map = ProjectScanner(root, "r", gitignore=None).scan()
    return RPackageIndex(project_map["r_packages"], project_map["files"], project_map["imports"])


def test_the_import_strings_and_their_kinds():
    """split_import reads the scan's forms; is_r_path is case-insensitive. Mutant: the member kept in the package
    name, or .QMD not an R path"""
    assert split_import("source:R/a.R") == ("source", "R/a.R")
    assert split_import("source:R/") == ("source", "R/")
    assert split_import("source:?") == ("source", "?")
    assert split_import("package:dplyr") == ("package", "dplyr")
    assert split_import("package:dplyr::filter") == ("package", "dplyr::filter")
    assert split_import("App\\Thing") == (None, "App\\Thing")
    assert RPackageIndex.package_name("package:dplyr::filter") == "dplyr"
    assert RPackageIndex.package_name("package:dplyr") == "dplyr"
    assert RPackageIndex.package_name("source:R/a.R") is None
    assert RPackageIndex.external_name("package:dplyr::filter") == "package:dplyr"
    assert RPackageIndex.external_name("source:R/a.R") == "source:R/a.R"
    assert all(is_r_path(path) for path in ("a.R", "a.r", "x/a.Rmd", "a.RMD", "a.qmd", "A.QMD"))
    assert not any(is_r_path(path) for path in ("a.py", "R", "a.Rproj", "a.rs"))


def test_a_source_resolves_through_the_importer_directory_the_working_directory_and_the_root(tmp_path):
    """The three bases in order; the first scanned file wins; an absolute path, a path above the root and a dynamic
    path resolve to nothing. Mutant: a base missing, or the order reversed"""
    index = _index(tmp_path, SOURCES)
    assert index.targets("source:R/a.R", "run.R") == ["R/a.R"]
    assert index.targets("source:missing.R", "run.R") == []
    assert index.targets("source:?", "run.R") == []
    assert index.targets("source:/abs/x.R", "run.R") == [] and index.targets("source:../outside.R", "run.R") == []
    assert index.targets("source:b.R", "R/a.R") == ["R/b.R"]            # the importer's directory
    assert index.targets("source:util/c.R", "R/b.R") == ["util/c.R"]    # the working directory (proj.Rproj)
    assert index.targets("source:sub/d.R", "R/b.R") == ["R/sub/d.R"]
    assert index.targets("source:R/a.R", "docs/notes.Rmd") == ["R/a.R"]  # a document: its own directory, then up
    assert index.targets("source:helper.R", "docs/notes.Rmd") == ["docs/helper.R"]
    assert index.targets("source:R/x.R", "pipe/_targets.R") == ["pipe/R/x.R"]
    assert index.targets("source:R/x.R", "pipe/scripts/go.R") == ["pipe/R/x.R"]  # the _targets.R root before "/"
    assert index.targets("source:R/a.R", "R/a.R") == []                  # never the importer itself


def test_a_directory_source_gives_every_r_file_below_it(tmp_path):
    """tar_source() lists its directory recursively (targets' file_list_files: list.files(recursive = TRUE), .R and
    .r files), so a directory source reaches every scanned R file below the directory, documents and other
    languages left out. Mutant: the direct files only, or the .py file among them"""
    index = _index(tmp_path, SOURCES)
    assert index.targets("source:R/", "run.R") == ["R/a.R", "R/b.R", "R/sub/b.R", "R/sub/d.R", "R/x.R"]
    assert index.targets("source:R/", "pipe/_targets.R") == ["pipe/R/deep/y.R", "pipe/R/x.R"]
    assert index.targets("source:nowhere/", "run.R") == []


def test_the_scan_records_the_source_strings_the_index_resolves(tmp_path):
    """The import strings of the R entries are the ones targets reads. Mutant: a form of the scan the index does not
    read"""
    _write(tmp_path, SOURCES)
    project_map = ProjectScanner(tmp_path, "r", gitignore=None).scan()
    assert project_map["imports"]["run.R"] == ["source:R/a.R", "source:missing.R", "source:?", "source:R/",
                                               "source:/abs/x.R", "source:../outside.R"]
    assert project_map["imports"]["pipe/_targets.R"] == ["package:targets", "source:R/", "source:R/x.R"]
    index = RPackageIndex(project_map["r_packages"], project_map["files"], project_map["imports"])
    assert index.targets("package:targets", "pipe/_targets.R") == []
    assert index.is_external("package:targets", "pipe/_targets.R")
    assert not index.is_external("source:R/a.R", "run.R") and not index.is_external("source:?", "run.R")


def test_sub_project_working_directory_and_package_code_of_a_file(tmp_path):
    """subproject_of ("" for the root; None for a loose or build-ignored file), workdir_of (the nearest working
    directory or sub-project root), is_package_code (under a package's R/, not build-ignored) and declared.
    Mutant: a build-ignored file keeps its sub-project"""
    files = {"DESCRIPTION": "Package: pkg\nImports: cli\n", ".Rbuildignore": "^data-raw$\n", "R/a.R": "",
             "data-raw/x.R": "", "tests/testthat/test-a.R": "", "pipe/_targets.R": "", "pipe/R/f.R": "",
             "other/renv.lock": json.dumps({"Packages": {"dplyr": {}}}), "other/run.R": ""}
    index = _index(tmp_path, files)
    assert index.subproject_of("R/a.R") == "" and index.subproject_of("tests/testthat/test-a.R") == ""
    assert index.subproject_of("data-raw/x.R") is None
    assert index.subproject_of("other/run.R") == "other" and index.subproject_of("other/sub/x.R") == "other"
    assert index.workdir_of("pipe/R/f.R") == "pipe" and index.workdir_of("R/a.R") == ""
    assert index.workdir_of("other/run.R") == "other"
    assert index.is_package_code("R/a.R") and not index.is_package_code("tests/testthat/test-a.R")
    assert not index.is_package_code("other/run.R") and not index.is_package_code("pipe/R/f.R")
    assert index.declared("R/a.R") == frozenset({"cli"}) and index.declared("other/run.R") == frozenset({"dplyr"})
    # pipe/ lies inside the root package (the nearest DESCRIPTION encloses it), its _targets.R a working directory only
    assert index.declared("data-raw/x.R") is None and index.declared("pipe/R/f.R") == frozenset({"cli"})
    assert index.subproject_of("pipe/R/f.R") == "" and index.model["loose"] == 1


# ---------- 24. pkg::name ----------

ADBC = {
    "pkgs/adbcdrivermanager/DESCRIPTION": "Package: adbcdrivermanager\nImports: nanoarrow\n",
    "pkgs/adbcdrivermanager/NAMESPACE": "export(adbc_driver)\nexportPattern(\"^adbc_\")\n",
    "pkgs/adbcdrivermanager/R/driver.R": "adbc_driver <- function(x) x\ninternal_fn <- function() 1\n"
                                        "adbc_version <- \"1.0\"\n",
    "pkgs/adbcdrivermanager/R/utils.R": "adbc_driver <- function(y) y\n",
    "pkgs/adbcsqlite/DESCRIPTION": "Package: adbcsqlite\nImports: adbcdrivermanager, nanoarrow\n",
    "pkgs/adbcsqlite/NAMESPACE": "export(adbcsqlite)\n",
    "pkgs/adbcsqlite/R/sqlite.R": "adbcsqlite <- function() {\n  adbcdrivermanager::adbc_driver(1)\n"
                                 "  adbcdrivermanager::internal_fn()\n  adbcdrivermanager::adbc_version\n"
                                 "  nanoarrow::as_nanoarrow_array(1)\n  adbc_driver(2)\n}\n"
                                 "library(adbcdrivermanager)\nrequireNamespace(\"adbcsqlite\")\n",
    "pkgs/adbcpostgresql/DESCRIPTION": "Package: adbcpostgresql\nImports: nanoarrow\n",
    "pkgs/adbcpostgresql/NAMESPACE": "export(adbcpostgresql)\n",
    "pkgs/adbcpostgresql/R/pg.R": "adbcpostgresql <- function() adbcdrivermanager::adbc_driver(1)\n",
    "scripts/try.R": "adbcdrivermanager::adbc_driver(1)\n",
}


def test_a_declared_and_exported_member_gives_an_edge_to_its_defining_file(tmp_path):
    """The arrow-adbc shape (M12): adbcsqlite declares adbcdrivermanager, whose NAMESPACE exports adbc_driver (listed)
    and adbc_version (by pattern); the first defining file in path order wins. Mutant: the export not required, or
    the pattern not tried"""
    index = _index(tmp_path, ADBC)
    assert index.targets("package:adbcdrivermanager::adbc_driver", "pkgs/adbcsqlite/R/sqlite.R") == \
        ["pkgs/adbcdrivermanager/R/driver.R"]
    assert index.targets("package:adbcdrivermanager::adbc_version", "pkgs/adbcsqlite/R/sqlite.R") == \
        ["pkgs/adbcdrivermanager/R/driver.R"]


def test_not_exported_external_and_unqualified_give_none(tmp_path):
    """internal_fn is not exported; nanoarrow is no package of the repository; a bare call and library() never
    link. An undeclared sibling (adbcpostgresql) and a loose script link all the same (decisions Addendum 12: the
    undeclared warning is a finding of its own). Mutant: any of the first gives a file, or the declaration required"""
    index = _index(tmp_path, ADBC)
    assert index.targets("package:adbcdrivermanager::adbc_driver", "pkgs/adbcpostgresql/R/pg.R") == \
        ["pkgs/adbcdrivermanager/R/driver.R"]
    assert index.targets("package:adbcdrivermanager::internal_fn", "pkgs/adbcsqlite/R/sqlite.R") == []
    assert index.targets("package:nanoarrow::as_nanoarrow_array", "pkgs/adbcsqlite/R/sqlite.R") == []
    assert index.targets("package:adbcdrivermanager::adbc_driver", "scripts/try.R") == \
        ["pkgs/adbcdrivermanager/R/driver.R"]
    assert index.targets("package:adbcdrivermanager", "pkgs/adbcsqlite/R/sqlite.R") == []
    assert index.targets("package:adbcsqlite", "pkgs/adbcsqlite/R/sqlite.R") == []
    assert index.targets("package:adbcdrivermanager::adbc_driver", "pkgs/adbcdrivermanager/R/utils.R") == []
    assert index.targets("adbc_driver", "pkgs/adbcsqlite/R/sqlite.R") == []


def test_a_package_of_the_repository_is_own_and_every_other_external(tmp_path):
    """is_external for forbidden_packages: nanoarrow and the base packages are external, the repository's packages
    are not. Mutant: the member form read as the package name"""
    index = _index(tmp_path, ADBC)
    assert index.is_external("package:nanoarrow::as_nanoarrow_array", "pkgs/adbcsqlite/R/sqlite.R")
    assert index.is_external("package:stats", "pkgs/adbcsqlite/R/sqlite.R")
    assert not index.is_external("package:adbcdrivermanager::internal_fn", "pkgs/adbcsqlite/R/sqlite.R")
    assert not index.is_external("package:adbcdrivermanager", "scripts/try.R")
    assert not index.is_external("source:R/a.R", "scripts/try.R")


def test_the_scan_records_the_member_form_the_index_reads(tmp_path):
    """The scan writes package:<pkg>::<member> (cluster A); external_name strips an unresolved one to package:<pkg>.
    Mutant: the import string of the scan is not the one the index parses"""
    _write(tmp_path, ADBC)
    project_map = ProjectScanner(tmp_path, "r", gitignore=None).scan()
    assert project_map["imports"]["pkgs/adbcsqlite/R/sqlite.R"] == [
        "package:adbcdrivermanager::adbc_driver", "package:adbcdrivermanager::internal_fn",
        "package:adbcdrivermanager::adbc_version", "package:nanoarrow::as_nanoarrow_array",
        "package:adbcdrivermanager", "package:adbcsqlite"]
    index = RPackageIndex(project_map["r_packages"], project_map["files"], project_map["imports"])
    assert [index.external_name(imp) for imp in project_map["imports"]["pkgs/adbcsqlite/R/sqlite.R"]] == [
        "package:adbcdrivermanager", "package:adbcdrivermanager", "package:adbcdrivermanager", "package:nanoarrow",
        "package:adbcdrivermanager", "package:adbcsqlite"]


# ---------- the regexes of the R manifests (line R-D of the repair of 2026-12-12: rulings C3 and N-6) ----------

def test_the_commonest_export_pattern_exports_what_r_exports():
    """N-6: package.skeleton() writes exportPattern("^[[:alpha:]]+"); Python read [[:alpha:] as a set and the rest as
    `]+`, so it exported nothing. The POSIX classes are R's (repository_regex.r_regex). Mutant: no translation"""
    patterns = r_manifests.export_patterns(["^[[:alpha:]]+"], "pkg/NAMESPACE")
    assert [bool(pattern.search(name)) for pattern in patterns for name in ("foo", "Hello", ".hidden", "_x")] == \
        [True, True, False, False]
    ignored = build_ignore_patterns("^[[:upper:]]+\\.md$\n", "pkg/.Rbuildignore")
    assert r_manifests.build_ignored("NEWS.md", ignored) and not r_manifests.build_ignored("R/a.R", ignored)


def test_an_rbuildignore_pattern_headrace_cannot_read_reaches_the_scan_warnings(tmp_path):
    """The R manifests' own warnings list reaches the scan results' warnings (the lead's ruling of 2026-12-12 on C3,
    reading b): a pattern not used names its file and itself. Mutant: the list not passed at project_map"""
    from headrace.scanner import ProjectScanner
    root = _write(tmp_path, {**PACKAGE, ".Rbuildignore": "^data-raw$\n^[a\n"})
    project_map = ProjectScanner(root, "r", gitignore=None).scan()
    assert ".Rbuildignore: the pattern '^[a' is not a regular expression Headrace can read; it is not used" in \
        project_map["warnings"], project_map["warnings"]
    assert project_map["r_packages"]["subprojects"][""]["build_ignored"] == ["data-raw/make.R"]


@pytest.fixture(autouse=True)
def _fresh_regex_answers():
    """What the regex child said is kept for the process (repository_regex._known): each test starts without it"""
    import headrace
    module = getattr(headrace, "repository_regex", None)  # absent before the repair (red run)
    kept = [getattr(module, "_known", {}), getattr(module, "_unfinished", {})]  # answers, and regexes that did not finish
    for memo in kept:
        memo.clear()
    yield
    for memo in kept:
        memo.clear()


def _never_answers(monkeypatch):
    """The regex child says ready and then never answers (line R-D: the child's limit shown without a slow regex);
    nothing to set before the repair, where the patterns ran in this process"""
    import headrace
    repository_regex = getattr(headrace, "repository_regex", None)
    if repository_regex is None:
        return
    monkeypatch.setattr(repository_regex, "_CHILD_SCRIPT",
                        "\nsys.stdout.write('ready\\n')\nsys.stdout.flush()\nsys.stdin.readline()\nsys.stdin.read()\n",
                        raising=False)
    monkeypatch.setattr(repository_regex, "PATTERN_SECONDS", 0.2, raising=False)
    # the child's road, never this process's (the look at rd2, M2: no verdict by how fast the child starts)
    monkeypatch.setattr(repository_regex, "_in_process", lambda *args: pytest.fail("ran in this process"),
                        raising=False)


def test_rbuildignore_patterns_are_matched_in_the_limited_child(tmp_path, monkeypatch):
    """17-7: the patterns run in the child, one batch a scan; one that does not answer within its limit leaves out no
    file and is said in the scan's warnings. Mutant: the patterns matched in this process"""
    _never_answers(monkeypatch)
    root = _write(tmp_path, PACKAGE)
    warnings = []
    model = r_package_model(root, _entries(root), warnings)
    assert model["subprojects"][""]["build_ignored"] == []
    assert (".Rbuildignore: the pattern '^data-raw$' did not finish within 0.2 seconds and is not tried again until "
            "Headrace is started again; it is not used") in warnings, warnings


def test_a_catastrophic_rbuildignore_line_is_stopped_and_said(tmp_path):
    """17-7 end to end: `(a+)+b` against a directory name of forty letters (hours in this process before the repair:
    never run on that code) is stopped by the child's limit, and the scan goes on"""
    from headrace import repository_regex
    root = _write(tmp_path, {**PACKAGE, ".Rbuildignore": "(a+)+b\n^data-raw$\n", "a" * 40 + "/x.R": ""})
    warnings = []
    model = r_package_model(root, _entries(root), warnings)
    assert model["subprojects"][""]["build_ignored"] == ["data-raw/make.R"]
    assert warnings == [f".Rbuildignore: the pattern '(a+)+b' did not finish within "
                        f"{repository_regex.PATTERN_SECONDS:g} seconds and is not tried again until Headrace is "
                        "started again; it is not used"]


def test_export_patterns_are_matched_in_the_child_over_the_names_the_package_defines(tmp_path, monkeypatch):
    """The names an exportPattern exports are found when the model is built (pattern_exports), over the names the
    package's R/ files define; one that does not answer exports nothing and is said. Mutant: matched in this
    process at each look-up"""
    root = _write(tmp_path, PACKAGE)
    entries = _entries(root)
    for entry in entries:
        if entry["path"] == "R/b.R":
            entry["top_level_functions"] = ["g_x", "h"]
    model = r_package_model(root, entries)
    assert model["subprojects"][""]["pattern_exports"] == ["g_x"]
    from headrace import repository_regex
    repository_regex._known.clear()  # what the first child said is kept for the process
    _never_answers(monkeypatch)
    warnings = []
    model = r_package_model(root, entries, warnings)
    assert model["subprojects"][""]["pattern_exports"] == []
    assert ("NAMESPACE: the exportPattern '^g_' did not finish within 0.2 seconds and is not tried again until "
            "Headrace is started again; it is not used") in warnings, warnings


def test_a_dropped_pattern_is_logged_once(tmp_path, monkeypatch):
    """The look at rd2, L4: a pattern not used was logged by the manifest reader and again by the scan; with a list
    to carry it, the reader leaves the log to the scan. Mutant: the reader logging as well"""
    from headrace import r_manifests
    logged = []
    monkeypatch.setattr(r_manifests, "write_log", lambda message, *args, **kwargs: logged.append(message))
    root = _write(tmp_path, {**PACKAGE, ".Rbuildignore": "^[a\n^data-raw$\n"})
    warnings = []
    r_package_model(root, _entries(root), warnings)
    assert len(warnings) == 1 and "'^[a'" in warnings[0], warnings
    assert logged == [], logged
    r_package_model(root, _entries(root), None)  # no list to carry it: the reader logs it
    assert len(logged) == 1 and "'^[a'" in logged[0], logged


def test_a_line_that_did_not_finish_is_named_at_every_model_built_and_waited_for_once(tmp_path, monkeypatch):
    """The lead's ruling of 2026-12-17: a regex that ran out of its time stays unused while the process lives, and
    every model built after that names it again (a kept verdict is no silence) without starting a child for it; the
    warning says how long it stays unused. Mutants: the second model silent; the line asked again"""
    from headrace import repository_regex
    _never_answers(monkeypatch)
    root = _write(tmp_path, {**PACKAGE, ".Rbuildignore": "^data-raw$\n"})
    said = (".Rbuildignore: the pattern '^data-raw$' did not finish within 0.2 seconds and is not tried again until "
            "Headrace is started again; it is not used")
    first = []
    r_package_model(root, _entries(root), first)
    assert said in first, first
    monkeypatch.setattr(repository_regex, "_in_child", lambda *args: pytest.fail(f"asked again: {args}"))
    second = []
    model = r_package_model(root, ["R/a.R"], second)
    assert second == [said] and model["subprojects"][""]["build_ignored"] == []


def test_the_documents_say_whose_reading_the_ascii_classes_are():
    """The look at rd2, L6: the POSIX classes are read with their ASCII members, which is how R CMD build reads a
    .Rbuildignore (PCRE); R reads the classes of an exportPattern itself, when the package is loaded, by the
    session's locale. The documents say the first and do not claim the second"""
    root = Path(__file__).resolve().parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    changelog = (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "with their ASCII members, as `R CMD build` does" not in config
    assert "as `R CMD build` reads the classes of a `.Rbuildignore`" in config
    assert "by the locale of the session that loads the package" in config
    assert "are read as R reads them" not in changelog


IN_PROCESS_FORMS = ("export_patterns", "build_ignore_patterns", "build_ignored")


def test_the_in_process_forms_say_that_they_run_without_a_time_limit():
    """The look at rd2, L3 (second half): r_manifests keeps three public forms that compile and run the repository's
    regexes in this process, after the admission alone. Each says so, and that the model matches in the limited
    child instead. Mutant: a docstring that reads like the bounded road"""
    from headrace import r_manifests
    for name in IN_PROCESS_FORMS:
        words = " ".join(getattr(r_manifests, name).__doc__.split())
        assert "in this process" in words and "without a time limit" in words and "r_package_model" in words, name


def test_the_dropping_in_process_forms_say_that_a_dropped_pattern_is_logged_only():
    """The lead's ruling of 2026-12-18 (3): the two forms that drop a pattern hold no project root, so a pattern they
    do not use is written to the log only and named in no result; each says so"""
    from headrace import r_manifests
    for name in ("export_patterns", "build_ignore_patterns"):
        words = " ".join(getattr(r_manifests, name).__doc__.split())
        assert "written to the log only" in words and "named in no result" in words, name


def test_the_package_reaches_the_in_process_forms_only_where_a_model_holds_no_answers():
    """The run sites, which the guard of regex sources (compile sites) does not hold: inside the package,
    export_patterns is called only by RPackageIndex._exports, for a model that was not built by r_package_model (no
    pattern_exports), and nothing calls build_ignore_patterns or build_ignored. A new caller would run the
    repository's regexes in this process without a time limit: it fails here. Mutant: a checker calling
    build_ignored"""
    package = Path(r_packages.__file__).parent
    calls = {}
    for path in sorted(package.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in ast.walk(tree):
            if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in ast.walk(function):
                if isinstance(node, ast.Call):
                    called = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)
                    if called in IN_PROCESS_FORMS:
                        calls.setdefault(called, set()).add((path.relative_to(package).as_posix(), function.name))
    assert calls == {"export_patterns": {("r_packages.py", "_exports")}}, calls
    source = (package / "r_packages.py").read_text(encoding="utf-8")
    exports = source[source.index("def _exports"):source.index("def _definer")]
    assert exports.index('"pattern_exports" in record') < exports.index("export_patterns(")


def test_a_nested_r_regex_where_no_child_can_be_started_says_headrace_runs_it_only_with_a_time_limit(tmp_path,
                                                                                                     monkeypatch):
    """The first look at rd3, m-08 (w72 point 9): the R regex refused by the reading in this process (no child) is
    named with the reason the repository's regexes are refused. Mutant: the reason shortened to the reading's words"""
    from headrace import parse_isolation
    monkeypatch.setattr(parse_isolation, "python_child_check", lambda: (False, "no interpreter"))
    root = _write(tmp_path, {**PACKAGE, ".Rbuildignore": "^data-raw$\n(a+)+$\n"})
    warnings = []
    r_package_model(root, _entries(root), warnings)
    assert (".Rbuildignore: the pattern '(a+)+$' nests a repetition inside a repetition, which Headrace runs only "
            "with a time limit; it is not used") in warnings, warnings
