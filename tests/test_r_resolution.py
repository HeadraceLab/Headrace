"""The R family index, the import resolver, the dependency checker, the graph and the sub-projects (design section 5;
tests 25-30 of section 14, cluster B).

- 25: FAMILY_INDEXES["r"] (field r_packages, the six manifests, r_manifest_signature): an edit of a DESCRIPTION and
  the addition of a *.Rproj alone rebuild the scan results;
- 26: the resolver branches for an R importer (case-insensitive): resolve_targets, resolve, keeps_unresolved (always,
  an unresolved pkg::member linked as package:pkg), implicit_targets empty;
- 27: the dependency warnings: an undeclared package against the nearest sub-project's manifest, the implicit
  packages, Suggests, a loose file, library() in a package's R/, dplyr's build-ignored data-raw/ silent;
- 28: forbidden_packages matches package names exactly, external packages only;
- 29: file edges, cycles, the dependency graph and graph.json (package nodes; the member form stripped);
- 30: subprojects (roots, kinds, loose; a build-ignored file loose) and DISK_INDEX_FAMILIES.

Each docstring names the mutant the test catches.
"""
import json
import os
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.r_packages import RPackageIndex, r_manifest_signature
from headrace.resolution import FAMILY_INDEXES, RESOLUTION_INDEXES, ImportResolver, ResolutionContext
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _rewrite(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))


def _names(signature) -> list:
    return [item[0] for item in signature]


PROJECT = {
    "DESCRIPTION": "Package: app\nImports: cli\n", "NAMESPACE": "export(f)\n", "R/a.R": "f <- function() 1\n",
    "run.R": 'source("R/a.R")\nsource("missing.R")\nsource(path)\nlibrary(cli)\ncli::cli_h1("x")\napp::f()\n',
    "scripts/plot.R": 'source("../R/a.R")\n',
}


# ---------- 25. the family index and its signature ----------

def test_the_r_family_index():
    """Mutant: a manifest missing, the field misnamed, or the signature hook the empty default"""
    index = FAMILY_INDEXES["r"]
    assert index.field == "r_packages"
    assert index.manifests == ("DESCRIPTION", "renv.lock", "NAMESPACE", ".Rbuildignore", "*.Rproj", "_targets.R")
    assert index.signature is r_manifest_signature
    assert RESOLUTION_INDEXES["r"] is index
    assert isinstance(ResolutionContext().r_packages, RPackageIndex)


def test_the_signature_lists_the_manifests_of_the_r_files_directories(tmp_path):
    """Each ancestor directory once, a *.Rproj by its suffix (M9). Mutant: *.Rproj not matched, or a directory
    without R files listed"""
    root = _write(tmp_path, {"DESCRIPTION": "", "a.Rproj": "", "R/a.R": "", "pipe/_targets.R": "", "pipe/renv.lock": "",
                             "pipe/R/x.R": "", "other/DESCRIPTION": "", "other/a.py": "", "docs/n.Rmd": "",
                             "docs/.Rbuildignore": "", "R/NAMESPACE": ""})
    signature = r_manifest_signature(root, ["R/a.R", "pipe/R/x.R", "docs/n.Rmd", "other/a.py"])
    assert _names(signature) == ["DESCRIPTION", "R/NAMESPACE", "a.Rproj", "docs/.Rbuildignore", "pipe/_targets.R",
                                 "pipe/renv.lock"]
    assert all(isinstance(size, int) and isinstance(mtime, int) for _, size, mtime in signature)
    assert r_manifest_signature(None, ["R/a.R"]) == () and r_manifest_signature(root, ["a.py"]) == ()
    assert FAMILY_INDEXES["r"].signature(root, ["R/a.R"]) == r_manifest_signature(root, ["R/a.R"])


def test_a_description_edit_and_an_rproj_addition_alone_rebuild_the_scan_results(tmp_path):
    """Mutant: the signature hook missing (the results stay as they were)"""
    root = _write(tmp_path, PROJECT)
    scanning = ProjectScanning(root, "r", gitignore=None)
    assert scanning.project_map["r_packages"]["subprojects"][""]["declared"] == ["cli"]
    assert scanning.project_map["r_packages"]["workdirs"] == []
    _rewrite(root / "DESCRIPTION", "Package: app\nImports: cli, rlang\n")
    assert scanning.project_map["r_packages"]["subprojects"][""]["declared"] == ["cli", "rlang"]
    _write(root, {"app.Rproj": ""})
    assert scanning.project_map["r_packages"]["workdirs"] == [""]
    (root / "app.Rproj").unlink()
    assert scanning.project_map["r_packages"]["workdirs"] == []


def test_the_scoped_index_reads_the_manifests_from_disk(tmp_path):
    """core._family_files walks the R manifests (a *.Rproj by its suffix) with the R files. Mutant: a manifest left
    out of the walk"""
    root = _write(tmp_path, {**PROJECT, "app.Rproj": "", ".Rbuildignore": "^x$\n", "renv.lock": "{}",
                             "pipe/_targets.R": ""})
    checker = Headrace(str(root), language="r")._checker
    assert sorted(checker._family_files("r")) == [".Rbuildignore", "DESCRIPTION", "NAMESPACE", "R/a.R", "app.Rproj",
                                                  "pipe/_targets.R", "renv.lock", "run.R", "scripts/plot.R"]


# ---------- 26. the resolver branches ----------

def _resolver(root: Path, files: dict):
    _write(root, files)
    project_map = ProjectScanner(root, "r", gitignore=None).scan()
    context = ResolutionContext.from_project_map(project_map, root)
    return ImportResolver([entry["path"] for entry in project_map["files"]], context=context), project_map


def test_resolve_targets_and_resolve_for_an_r_importer(tmp_path):
    """Mutant: the R branch missing (the generic rule never resolves source:), or case-sensitive"""
    resolver, project_map = _resolver(tmp_path, PROJECT)
    assert resolver.resolve_targets("run.R", "source:R/a.R") == ["R/a.R"]
    assert resolver.resolve_targets("scripts/plot.R", "source:../R/a.R") == ["R/a.R"]
    assert resolver.resolve_targets("run.R", "source:missing.R") == []
    assert resolver.resolve_targets("run.R", "package:cli") == []
    # The own package from outside its R/ (decisions Addendum 12, rework R2)
    assert resolver.resolve_targets("run.R", "package:app::f") == ["R/a.R"]
    assert resolver.resolve("run.R", "source:R/a.R") == "R/a.R"
    assert resolver.resolve("run.R", "source:missing.R") == "source:missing.R"
    assert resolver.resolve("notes.QMD", "source:R/a.R") == "R/a.R"
    assert resolver.resolve_targets("a.py", "source:R/a.R") == []


def test_keeps_unresolved_and_the_external_name(tmp_path):
    """Every R import that reaches no file keeps a string: package:<pkg> (the member dropped) and the unresolved
    literal; source:? does not (decisions Addendum 12, rework R2). Mutant: an unresolved literal dropped, or the
    member kept"""
    resolver, _ = _resolver(tmp_path, PROJECT)
    for imp in ("package:cli", "package:cli::cli_h1", "source:missing.R", "package:app::f"):
        assert resolver.keeps_unresolved("run.R", imp), imp
    assert not resolver.keeps_unresolved("run.R", "source:?")
    assert resolver.external_name("run.R", "package:cli::cli_h1") == "package:cli"
    assert resolver.external_name("run.R", "package:cli") == "package:cli"
    assert resolver.external_name("run.R", "source:missing.R") == "source:missing.R"
    assert resolver.external_name("a.py", "package:cli::cli_h1") == "package:cli::cli_h1"
    assert resolver.implicit_targets("run.R") == []


def test_the_context_of_scan_results_without_the_model_reads_the_disk(tmp_path):
    """from_project_map builds the index over the disk when the results carry no r_packages (and the empty index
    without a root). Mutant: the model never read from disk"""
    root = _write(tmp_path, PROJECT)
    project_map = ProjectScanner(root, "r", gitignore=None).scan()
    stripped = {key: value for key, value in project_map.items() if key != "r_packages"}
    context = ResolutionContext.from_project_map(stripped, root)
    assert context.r_packages.model["subprojects"][""]["name"] == "app"
    assert context.r_packages.targets("source:R/a.R", "run.R") == ["R/a.R"]
    assert ResolutionContext.from_project_map(stripped, None).r_packages.model["subprojects"] == {}


# ---------- 27. the dependency warnings ----------

PACKAGE = {
    "DESCRIPTION": "Package: pkg\nImports: cli\nSuggests: testthat\n", "NAMESPACE": "export(f)\n",
    ".Rbuildignore": "^data-raw$\n",
    "R/a.R": ('f <- function(x) {\n  cli::cli_h1("x")\n  rlang::abort("no")\n  base::paste(x)\n  stats::sd(x)\n'
              '  testthat::expect_true(x)\n  pkg::g()\n  rlang::warn("twice")\n  methods::is(x)\n}\nlibrary(cli)\n'
              'require(withr)\nrequireNamespace("cli")\nloadNamespace("jsonlite")\nlibrary(stats)\n'
              'requireNamespace("grid")\n'),
    "R/g.R": "g <- function() 1\n",
    "data-raw/make.R": "library(readr)\nreadr::read_csv('x')\n",
    "tests/testthat/test-a.R": "library(testthat)\nwithr::local_tempfile()\n",
}

RENV = {
    "renv.lock": json.dumps({"Packages": {"dplyr": {}, "targets": {}}}),
    "run.R": 'library(dplyr)\nlibrary(ggplot2)\nstats::sd(1)\nutils::head(1)\nlibrary(stats)\n',
}


def _warnings(root: Path, files: dict, path: str) -> list:
    guard = Headrace(str(_write(root, files)), language="r")
    return [(v.line, v.severity, v.message) for v in guard.check_file(str(root / path)).violations
            if v.type == "dependency"]


def test_an_undeclared_package_of_a_package_file_is_a_warning_against_its_description(tmp_path):
    """Each undeclared package once per file, at its first reference; declared, Suggests and the own package silent;
    the standard packages implicit as R CMD check allows them (stats:: and requireNamespace("grid") silent,
    methods:: not; library(stats) attaches a default package, so no undeclared warning); library() and require() in
    R/ reported too; requireNamespace() and loadNamespace() attach nothing. Mutant: Suggests not declared, stats
    reported for ::, methods not reported, the own package reported, or every reference reported"""
    assert _warnings(tmp_path, PACKAGE, "R/a.R") == [
        (3, "warning", "package 'rlang' is used but not declared in DESCRIPTION (Imports, Depends or Suggests)"),
        (9, "warning", "package 'methods' is used but not declared in DESCRIPTION (Imports, Depends or Suggests)"),
        (11, "warning", "library() in package code attaches 'cli' for the user; declare it in Imports and use "
                        "cli::name or importFrom"),
        (12, "warning", "package 'withr' is used but not declared in DESCRIPTION (Imports, Depends or Suggests)"),
        (12, "warning", "library() in package code attaches 'withr' for the user; declare it in Imports and use "
                        "withr::name or importFrom"),
        (14, "warning", "package 'jsonlite' is used but not declared in DESCRIPTION (Imports, Depends or Suggests)"),
        (15, "warning", "library() in package code attaches 'stats' for the user; declare it in Imports and use "
                        "stats::name or importFrom"),
    ]


def test_a_default_package_may_be_attached_but_a_standard_one_may_not(tmp_path):
    """R CMD check: library(grid) in a package needs grid in Depends or Suggests, stats is a default package.
    Mutant: one implicit set for every form"""
    files = {**PACKAGE, "R/b.R": "library(grid)\nlibrary(stats)\ngrid::unit(1)\n"}
    assert [(line, message) for line, _, message in _warnings(tmp_path, files, "R/b.R")] == [
        (1, "package 'grid' is used but not declared in DESCRIPTION (Imports, Depends or Suggests)"),
        (1, "library() in package code attaches 'grid' for the user; declare it in Imports and use grid::name or "
            "importFrom"),
        (2, "library() in package code attaches 'stats' for the user; declare it in Imports and use stats::name or "
            "importFrom"),
    ]


def test_a_build_ignored_file_and_a_loose_script_are_silent_and_tests_are_judged_by_the_manifest(tmp_path):
    """dplyr's data-raw/ (build-ignored) warns nothing; a file in no sub-project warns nothing; a test file of the
    package is judged by the DESCRIPTION, without the library() rule. Mutant: the build-ignored file judged, or
    library() reported outside R/"""
    assert _warnings(tmp_path, PACKAGE, "data-raw/make.R") == []
    assert _warnings(tmp_path, PACKAGE, "tests/testthat/test-a.R") == [
        (2, "warning", "package 'withr' is used but not declared in DESCRIPTION (Imports, Depends or Suggests)")]
    assert _warnings(tmp_path / "loose", {"scripts/a.R": "library(x)\ny::z()\n"}, "scripts/a.R") == []


def test_a_project_is_judged_by_its_renv_lock_with_the_base_packages_implicit(tmp_path):
    """Mutant: the base packages reported in a project, or the message naming DESCRIPTION"""
    assert _warnings(tmp_path, RENV, "run.R") == [
        (2, "warning", "package 'ggplot2' is used but not declared in renv.lock")]


def test_the_warnings_come_with_suggestions_and_run_without_layers(tmp_path):
    """Always on for R: no layers, no forbidden_packages. Mutant: the warnings behind the layer rules"""
    guard = Headrace(str(_write(tmp_path, RENV)), language="r")
    result = guard.check_file(str(tmp_path / "run.R"))
    found = [v for v in result.violations if v.type == "dependency"]
    assert len(found) == 1 and found[0].suggestion == "add 'ggplot2' to renv.lock (renv::snapshot())"
    assert any(note.startswith("layer dependencies (") for note in result.skipped_checks)
    guard = Headrace(str(_write(tmp_path / "pkg", PACKAGE)), language="r")
    found = [v for v in guard.check_file(str(tmp_path / "pkg" / "R" / "a.R")).violations if v.type == "dependency"]
    assert found[0].suggestion == "add 'rlang' to Imports in DESCRIPTION"
    assert found[2].suggestion == "replace library(cli) with cli::name calls or importFrom(cli, name) in NAMESPACE"


def test_the_dependency_checker_supports_r_and_check_new_code_reads_the_content(tmp_path):
    """check_new_code judges a file being written by its content. Mutant: supports without r"""
    from headrace.checker import DependencyChecker
    assert DependencyChecker.supports("r")
    guard = Headrace(str(_write(tmp_path, PACKAGE)), language="r")
    result = guard.check_new_code(str(tmp_path / "R" / "new.R"), "h <- function() purrr::map(1, 2)\n")
    assert [(v.line, v.message) for v in result.violations if v.type == "dependency"] == [
        (1, "package 'purrr' is used but not declared in DESCRIPTION (Imports, Depends or Suggests)")]


# ---------- 28. forbidden_packages and the layers ----------

LAYER_RULES = """layers:
  - name: scripts
    pattern: "scripts/**"
    forbidden_dependencies: [core]
    forbidden_packages: [ggplot2]
  - name: core
    pattern: "R/**"
forbidden_packages: [data.table, 'stats']
"""

LAYERED = {
    ".headrace/rules.yaml": LAYER_RULES,
    "DESCRIPTION": "Package: app\nImports: ggplot2, data.table, stats\n", "NAMESPACE": "export(f)\n",
    "R/f.R": "f <- function() 1\n",
    "scripts/run.R": ('source("../R/f.R")\nlibrary(ggplot2)\nggplot2::ggplot()\ndata.table::fread("x")\n'
                      'stats::sd(1)\nstatsmodels::x()\nlibrary(data.tablex)\napp::f()\n'),
    "R/inner.R": "source(\"f.R\")\nlibrary(data.table)\n",
}


def test_forbidden_packages_match_r_package_names_exactly_for_external_packages(tmp_path):
    """ggplot2 forbidden in the scripts layer (once per line, library() and :: alike), data.table and stats at the
    top level; statsmodels is not stats and data.tablex is not data.table; the repository's own package never
    matches. Mutant: a prefix match, or the own package matched"""
    guard = Headrace(str(_write(tmp_path, LAYERED)), language="r")
    found = [(v.line, v.message) for v in guard.check_file(str(tmp_path / "scripts" / "run.R")).violations
             if v.type == "dependency" and ("forbidden" in v.message or "import the package" in v.message)]
    assert found == [
        (1, "dependency from the 'scripts' layer on the 'core' layer is forbidden (source:../R/f.R)"),
        (8, "dependency from the 'scripts' layer on the 'core' layer is forbidden (package:app::f)"),
        (2, "layer 'scripts' must not import the package 'ggplot2' (imported as 'ggplot2')"),
        (3, "layer 'scripts' must not import the package 'ggplot2' (imported as 'ggplot2')"),
        (4, "no file may import the package 'data.table' (imported as 'data.table')"),
        (5, "no file may import the package 'stats' (imported as 'stats')"),
    ]
    inner = [(v.line, v.message) for v in guard.check_file(str(tmp_path / "R" / "inner.R")).violations
             if v.type == "dependency"]
    assert inner == [(2, "no file may import the package 'data.table' (imported as 'data.table')"),
                     (2, "library() in package code attaches 'data.table' for the user; declare it in Imports and use "
                         "data.table::name or importFrom")]


def test_check_dependency_and_layer_of_import_for_r(tmp_path):
    """The MCP form: a source reference is classified by the file it reaches, a package by none. Mutant: the R
    branch of _classify missing"""
    guard = Headrace(str(_write(tmp_path, LAYERED)), language="r")
    checker = guard._checker.checker_for("scripts/run.R")
    assert checker.layer_of_import("scripts/run.R", "source:../R/f.R", guard.project_map) == "core"
    assert checker.layer_of_import("scripts/run.R", "package:ggplot2", guard.project_map) == "unknown"
    # The own package from outside its R/ links to its defining file (decisions Addendum 12, rework R2)
    assert checker.layer_of_import("scripts/run.R", "package:app::f", guard.project_map) == "core"
    violation = checker.forbidden_package("scripts/run.R", "package:ggplot2::ggplot", guard.project_map)
    assert violation is not None and "ggplot2" in violation.message
    assert checker.forbidden_package("scripts/run.R", "package:app::f", guard.project_map) is None


# ---------- 29. file edges, cycles, the graph and graph.json ----------

from headrace.dep_graph import build_dep_graph  # noqa: E402
from headrace.graph_json import GraphJsonReader, GraphJsonVisualizer  # noqa: E402
from headrace.sync import SyncManager  # noqa: E402

A, B, C = "R/a.R", "R/b.R", "scripts/run.R"
CYCLE = {
    "app.Rproj": "",
    A: 'source("b.R")\nlibrary(cli)\ncli::cli_h1("x")\n',
    B: 'source("a.R")\nsource("missing.R")\nsource(path)\n',
    C: 'source("R/a.R")\nlapply(list.files("R", full.names = TRUE), source)\n',
}


def _export(guard: Headrace) -> dict:
    result = SyncManager(str(guard.project_path)).export(guard)
    assert result.success, result.message
    return json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))


def _import_links(graph: dict) -> list:
    return sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports")


def test_source_references_are_file_edges_and_form_cycles(tmp_path):
    """Mutant: the R branch of the resolver missing (no edge), or the directory source not expanded"""
    guard = Headrace(str(_write(tmp_path, CYCLE)), language="r")
    assert guard.project_map["imports"][A] == ["source:b.R", "package:cli", "package:cli::cli_h1"]
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(A, B), (B, A), (C, A), (C, B)]
    report = guard.get_dependency_report()
    assert report["file_cycles"] == [[A, B]] and report["total_cycles"] == 1
    graph = build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None)
    assert sorted((e.source, e.target) for e in graph.edges) == [(A, B), (B, A), (C, A), (C, B)]
    assert "File cycle 1" in guard._checker.visualize_cycles(guard.project_map)


def test_graph_json_links_sources_to_files_and_keeps_package_nodes(tmp_path):
    """A package reference keeps its string as the link target, a pkg::member stripped to package:<pkg> (Addendum 2);
    an unresolved literal keeps its own, a dynamic source links nowhere (decisions Addendum 12, rework R2). Mutant:
    the member kept, or the unresolved literal dropped"""
    guard = Headrace(str(_write(tmp_path, CYCLE)), language="r")
    graph = _export(guard)
    # scripts/run.R reaches R/a.R twice (its source() and its directory loader): one link per import string, as for
    # the other languages; its two cli references link package:cli once
    assert _import_links(graph) == sorted([(A, B), (A, "package:cli"), (B, A), (B, "source:missing.R"),
                                           (C, A), (C, A), (C, B)])
    file_ids = {node["id"] for node in graph["nodes"] if node["kind"] == "file"}
    assert {A, B, C} <= file_ids
    reader = GraphJsonReader(str(guard.project_path))
    assert reader.load(str(guard.project_path / ".headrace" / "graph.json"))
    assert GraphJsonVisualizer(reader).detect_cycles() == [[A, B]]


def test_a_resolved_member_reference_is_a_file_edge_across_packages(tmp_path):
    """The arrow-adbc shape in the graph: adbcsqlite -> adbcdrivermanager through a declared, exported member; the
    edge is one of the layer and cycle edges. Mutant: package_targets not reached from the resolver"""
    files = {
        "pkgs/driver/DESCRIPTION": "Package: driver\nImports: sqlite\n", "pkgs/driver/NAMESPACE": "export(adbc_driver)\n",
        "pkgs/driver/R/driver.R": "adbc_driver <- function() sqlite::open()\n",
        "pkgs/sqlite/DESCRIPTION": "Package: sqlite\nImports: driver\n", "pkgs/sqlite/NAMESPACE": "export(open)\n",
        "pkgs/sqlite/R/sqlite.R": "open <- function() driver::adbc_driver()\n",
    }
    guard = Headrace(str(_write(tmp_path, files)), language="r")
    edges = sorted(guard._checker.file_import_edges(guard.project_map))
    assert edges == [("pkgs/driver/R/driver.R", "pkgs/sqlite/R/sqlite.R"), ("pkgs/sqlite/R/sqlite.R", "pkgs/driver/R/driver.R")]
    assert guard.get_dependency_report()["file_cycles"] == [["pkgs/driver/R/driver.R", "pkgs/sqlite/R/sqlite.R"]]
    assert _import_links(_export(guard)) == edges


# ---------- 30. sub-projects and the disk-index families ----------

from headrace.subprojects import SUBPROJECT_FAMILIES, subproject_of, subproject_roots, subprojects_summary  # noqa: E402


def test_r_is_a_sub_project_family_and_a_disk_index_family():
    """Mutant: r missing from either tuple"""
    from headrace.checkers.dependency import DISK_INDEX_FAMILIES
    assert SUBPROJECT_FAMILIES == ("js", "go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r")
    assert DISK_INDEX_FAMILIES == ("jvm", "rust", "php", "csharp", "swift", "cpp", "r")


R_MAP = {
    "files": [{"path": p} for p in ("R/a.R", "data-raw/x.R", "vignettes/v.Rmd", "pipe/run.R", "pipe/R/f.R",
                                    "scripts/s.R", "scripts/n.qmd")],
    "r_packages": {
        "subprojects": {"": {"kind": "package", "name": "pkg", "manifests": ["DESCRIPTION", "NAMESPACE"],
                             "declared": [], "exports": [], "export_patterns": [], "s3_methods": [], "collate": [],
                             "build_ignored": ["data-raw/x.R"]},
                        "pipe": {"kind": "project", "name": "", "manifests": ["pipe/renv.lock"], "declared": [],
                                 "exports": [], "export_patterns": [], "s3_methods": [], "collate": [],
                                 "build_ignored": []}},
        "workdirs": ["", "pipe"], "loose": 1},
}


def test_r_roots_are_the_sub_projects_with_their_kinds_and_manifests():
    """A working directory alone is no sub-project; the manifest shown is the DESCRIPTION, else the renv.lock.
    Mutant: the workdirs listed as roots"""
    assert subproject_roots(R_MAP)["r"] == [
        {"root": ".", "manifest": "DESCRIPTION", "kind": "package"},
        {"root": "pipe", "manifest": "pipe/renv.lock", "kind": "project"},
    ]


@pytest.mark.parametrize("path, expected", [("R/a.R", "."), ("vignettes/v.Rmd", "."), ("pipe/run.R", "pipe"),
                                            ("pipe/R/f.R", "pipe"), ("scripts/s.R", "."), ("data-raw/x.R", None)])
def test_an_r_file_belongs_to_its_nearest_sub_project_unless_build_ignored(path, expected):
    """Mutant: the build-ignored file kept, or the nearest root not taken"""
    assert subproject_of(path, "r", R_MAP) == expected


def test_the_summary_counts_the_loose_r_files():
    """Documents count as R files; the build-ignored file is loose. Mutant: documents left out of the count"""
    summary = subprojects_summary(R_MAP)
    assert summary["loose"] == {"r": 1}
    assert [entry["root"] for entry in summary["roots"]["r"]] == [".", "pipe"]
    assert subprojects_summary({"files": [{"path": "a.R"}]}) == {"roots": {}, "loose": {"r": 1}}


def test_the_scan_of_a_package_lists_its_r_sub_project(tmp_path):
    """Mutant: the scan's subprojects key without the R family"""
    guard = Headrace(str(_write(tmp_path, PACKAGE)), language="r")
    assert guard.project_map["subprojects"]["roots"]["r"] == [{"root": ".", "manifest": "DESCRIPTION",
                                                               "kind": "package"}]
    assert guard.project_map["subprojects"]["loose"] == {"r": 1}
