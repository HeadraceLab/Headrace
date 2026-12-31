"""Rework R2 of the R package family (decisions Addendum 12, lens behaviour-b of review round 1): check_dependency
from an R source, the write-time model, directory sources, the package references and the scan scope. Each test
was written first and seen failing on 9b43ff31.

Each docstring names the item and the mutant the test catches.
"""
from pathlib import Path

from headrace import Headrace
from headrace.tools.check_tools import CheckDependencyTool

LAYER_RULES = """layers:
  - name: core
    pattern: "core/**"
    forbidden_dependencies: [scripts]
    forbidden_packages: [httr]
  - name: scripts
    pattern: "scripts/**"
    forbidden_dependencies: [pkgcode]
  - name: pkgcode
    pattern: "R/**"
  - name: ui
    pattern: "app/ui.R"
  - name: server
    pattern: "app/server.R"
    forbidden_dependencies: [ui]
forbidden_packages: [DBI]
"""
LAYERS = {
    ".headrace/rules.yaml": LAYER_RULES,
    "DESCRIPTION": "Package: lay\nImports: DBI, httr\n", "NAMESPACE": "exportPattern('.')\n",
    "R/db.R": "db <- function() DBI::dbConnect()\nweb <- function() httr::GET('x')\n",
    "R/ui.R": "ui <- function() 1\n",
    "core/c.R": "source('scripts/a.R')\nlibrary(httr)\n",
    "scripts/a.R": "source('scripts/b.R')\nsource('R/ui.R')\n",
    "scripts/b.R": "source('scripts/a.R')\n",
    "app/ui.R": "x <- 1\n", "app/server.R": "source('ui.R')\n",
}
PACKAGES = {
    ".headrace/rules.yaml": ("layers:\n  - name: core\n    pattern: \"packages/core/**\"\n  - name: app\n"
                           "    pattern: \"packages/app/**\"\n    forbidden_dependencies: [core]\n"),
    "packages/app/DESCRIPTION": "Package: app\nImports: core\n", "packages/app/NAMESPACE": "export(a)\n",
    "packages/app/R/app.R": "a <- function() core::core_fn()\n",
    "packages/core/DESCRIPTION": "Package: core\n", "packages/core/NAMESPACE": "export(core_fn)\n",
    "packages/core/R/core.R": "core_fn <- function() 1\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(root: Path, files: dict) -> Headrace:
    guard = Headrace(str(_write(root, files)))
    guard.scan_project()
    return guard


def _verdict(guard: Headrace, source: str, target: str) -> dict:
    return CheckDependencyTool().execute_tool(guard, {"source": source, "target": target})


# ---------- B1: check_dependency from an R source ----------

def test_check_dependency_reads_the_package_forms_a_user_writes(tmp_path):
    """Addendum 12 B1: from an R source, a bare package name and pkg::name are package references, decided by the
    layer's and the top-level forbidden_packages with the message headrace check gives. Mutant: the R branch of
    execute_tool missing (the bare name read as a module of the generic resolver)"""
    guard = _guard(tmp_path, LAYERS)
    for target in ("httr", "httr::GET", "package:httr"):
        result = _verdict(guard, "core/c.R", target)
        assert result["is_forbidden"] is True, target
        assert result["recommendation"] == "layer 'core' must not import the package 'httr' (imported as 'httr')"
    for target in ("DBI", "DBI::dbConnect"):
        result = _verdict(guard, "R/db.R", target)
        assert result["is_forbidden"] is True, target
        assert result["recommendation"] == "no file may import the package 'DBI' (imported as 'DBI')"
    check = [v.message for v in guard.check_file(str(tmp_path / "R" / "db.R")).violations if v.type == "dependency"]
    assert "no file may import the package 'DBI' (imported as 'DBI')" in check
    assert _verdict(guard, "core/c.R", "jsonlite")["is_forbidden"] is False


def test_check_dependency_reads_a_sibling_package_reference(tmp_path):
    """Addendum 12 B1: core::core_fn from app (which forbids the core layer) reaches core's R/core.R; the scan's
    package: form gives the same verdict. Mutant: pkg::name not turned into the package: form"""
    guard = _guard(tmp_path, PACKAGES)
    for target in ("core::core_fn", "package:core::core_fn"):
        result = _verdict(guard, "packages/app/R/app.R", target)
        assert (result["target_layer"], result["is_forbidden"]) == ("core", True), target


def test_check_dependency_reads_a_file_as_source_would(tmp_path):
    """Addendum 12 B1: a target with an R suffix is a source() path, looked up from the source's own directory
    first (ui.R beside app/server.R), then as a project path (scripts/a.R from core/c.R); the scan's source: form
    stays accepted. Mutant: an R file name without / read as a module name"""
    guard = _guard(tmp_path, LAYERS)
    result = _verdict(guard, "app/server.R", "ui.R")
    assert (result["target_layer"], result["is_forbidden"]) == ("ui", True)
    for target in ("scripts/a.R", "source:scripts/a.R"):
        result = _verdict(guard, "core/c.R", target)
        assert (result["target_layer"], result["is_forbidden"]) == ("scripts", True), target
    check = [v.message for v in guard.check_file(str(tmp_path / "app" / "server.R")).violations
             if v.type == "dependency"]
    assert check == ["dependency from the 'server' layer on the 'ui' layer is forbidden (source:ui.R)"]


def test_the_readme_and_the_schema_name_the_r_forms_of_check_dependency():
    """Addendum 12 B1: the GUIDE row and the tool schema describe the R forms. Mutant: a document left behind"""
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert ("from an R source, a package name (`DBI`), `pkg::name` or `pkg:::name` (`httr::GET`) is a package "
            "reference and a path with an R extension (`ui.R`, `scripts/load.R`) is a `source()` path") in readme
    schema = CheckDependencyTool().get_tool_schema()["inputSchema"]["properties"]["target"]["description"]
    assert "from an R source, a package (DBI), pkg::name, or a file as source() names it (ui.R)" in schema


# ---------- B2: the first R file of a package at write time ----------

FRESH = {
    "run.R": "x <- 1\n",
    "packages/fresh/DESCRIPTION": "Package: fresh\nImports: rlang\n",
    "packages/old/DESCRIPTION": "Package: old\nImports: rlang\n", "packages/old/R/o.R": "o <- function() 1\n",
}
FRESH_CODE = "a <- function() zz::f()\nlibrary(yy)\n"


def _dependency(result) -> list:
    return [(v.line, v.message) for v in result.violations if v.type == "dependency"]


def test_the_first_file_of_a_package_gets_the_package_rules_at_write_time(tmp_path):
    """Addendum 12 B2: a package directory with a DESCRIPTION and no R file yet; the file an agent writes first gets
    the undeclared-package warnings and the attach warning, as a second file of an existing package does, with and
    without a scan before. Mutant: the manifests above the new file not read (the file loose)"""
    _write(tmp_path, FRESH)
    expected = sorted([
        (1, "package 'zz' is used but not declared in DESCRIPTION (Imports, Depends or Suggests)"),
        (2, "package 'yy' is used but not declared in DESCRIPTION (Imports, Depends or Suggests)"),
        (2, "library() in package code attaches 'yy' for the user; declare it in Imports and use yy::name or "
            "importFrom"),
    ])
    unscanned = Headrace(str(tmp_path))
    assert sorted(_dependency(unscanned.check_new_code("packages/fresh/R/a.R", FRESH_CODE))) == expected
    scanned = _guard(tmp_path, {})
    assert sorted(_dependency(scanned.check_new_code("packages/fresh/R/a.R", FRESH_CODE))) == expected
    assert sorted(_dependency(scanned.check_new_code("packages/old/R/b.R", FRESH_CODE))) == expected


def test_the_first_file_of_a_package_gets_the_layer_rules_at_write_time(tmp_path):
    """Addendum 12 B2: the new file's package declares core; its layer forbids core, so core::core_fn is an error
    at write time, as check reports once the file exists. Mutant: the importer's sub-project unknown at write time"""
    files = dict(PACKAGES)
    files[".headrace/rules.yaml"] += ("  - name: fresh\n    pattern: \"packages/fresh/**\"\n"
                                    "    forbidden_dependencies: [core]\n")
    files["packages/fresh/DESCRIPTION"] = "Package: fresh\nImports: core\n"
    guard = _guard(tmp_path, files)
    found = _dependency(guard.check_new_code("packages/fresh/R/a.R", "a <- function() core::core_fn()\n"))
    assert found == [(1, "dependency from the 'fresh' layer on the 'core' layer is forbidden (package:core::core_fn)")]


def test_a_first_file_outside_r_gets_no_package_rules_at_write_time(tmp_path):
    """Addendum 12 B2: the DESCRIPTION makes a package only for a new file in the R/ beside it; a first file under
    tests/ or inst/ is no package code, so the standard packages tools and methods need no declaration there.
    Mutant (round 2 G7): `and rel.startswith(_join_code(owner))` dropped, which reads the directory as a package and
    reports both packages as undeclared"""
    _write(tmp_path, FRESH)
    code = "library(tools)\nx <- methods::new\n"
    for guard in (Headrace(str(tmp_path)), _guard(tmp_path, {})):
        assert _dependency(guard.check_new_code("packages/fresh/tests/helper.R", code)) == []
        assert _dependency(guard.check_new_code("packages/fresh/inst/x.R", code)) == []


# ---------- B3: a directory source judged by every file it links ----------

DIRLAYER = {
    ".headrace/rules.yaml": ("layers:\n  - name: core\n    pattern: \"R/core/**\"\n  - name: ui\n"
                           "    pattern: \"R/ui/**\"\n  - name: pipeline\n    pattern: \"_targets.R\"\n"
                           "    forbidden_dependencies: [ui]\n"),
    "_targets.R": "library(targets)\ntar_source()\nlist()\n",
    "R/core/a.R": "a <- function() 1\n", "R/ui/b.R": "b <- function() 2\n",
}


def test_a_directory_source_is_judged_by_every_file_it_links(tmp_path):
    """Addendum 12 B3: tar_source() links _targets.R to R/core/a.R and R/ui/b.R; the pipeline layer forbids ui, so
    the reference is an error although the first file in path order is in core; layer_edges and check_dependency
    see both layers. Mutant: the layer of the first linked file only"""
    guard = _guard(tmp_path, DIRLAYER)
    found = _dependency(guard.check_file(str(tmp_path / "_targets.R")))
    assert found == [(2, "dependency from the 'pipeline' layer on the 'ui' layer is forbidden (source:R/)")]
    checker = guard._checker.checker_for("_targets.R")
    assert checker.layer_edges(guard.project_map) == [("pipeline", "core"), ("pipeline", "ui")]
    result = _verdict(guard, "_targets.R", "source:R/")
    assert (result["target_layer"], result["is_forbidden"]) == ("ui", True)


# ---------- the lows: package references ----------

def test_a_sibling_package_reference_links_whether_or_not_declared(tmp_path):
    """Addendum 12 (low): app does not declare core; core::core_fn still links to core's R/core.R, so app's layer
    rule reports it, beside the undeclared warning (a separate finding). Mutant: the declaration required for the
    edge"""
    files = dict(PACKAGES)
    files["packages/app/DESCRIPTION"] = "Package: app\n"
    guard = _guard(tmp_path, files)
    found = _dependency(guard.check_file(str(tmp_path / "packages" / "app" / "R" / "app.R")))
    assert found == [
        (1, "dependency from the 'app' layer on the 'core' layer is forbidden (package:core::core_fn)"),
        (1, "package 'core' is used but not declared in DESCRIPTION (Imports, Depends or Suggests)")]
    links = guard.project_map["imports"]["packages/app/R/app.R"]
    assert links == ["package:core::core_fn"]
    resolution = guard._checker.checker_for("packages/app/R/app.R")._context(guard.project_map).resolution
    assert resolution.r_packages.targets(links[0], "packages/app/R/app.R") == ["packages/core/R/core.R"]


OWN = {
    "DESCRIPTION": "Package: own\nSuggests: testthat, knitr\n", "NAMESPACE": "export(f)\n",
    "R/f.R": "f <- function() g()\ng <- function() 1\n", "R/h.R": "h <- function() own::f()\n",
    "tests/testthat/test-f.R": "test_that('f', expect_equal(own::f(), 1))\n",
    "vignettes/intro.Rmd": "```{r}\nown::f()\n```\n", "inst/app/app.R": "own::f()\n",
}


def _targets(guard: Headrace, importer: str, imp: str) -> list:
    resolution = guard._checker.checker_for(importer)._context(guard.project_map).resolution
    return resolution.r_packages.targets(imp, importer)


def test_a_package_s_own_references_from_its_tests_vignettes_and_inst_link(tmp_path):
    """Addendum 12 (low): own::f from the package's tests, vignettes and inst/ links to R/f.R, which defines it;
    the files of the package's R/ still have no links among themselves. Mutant: the own package never linked, or
    linked from R/ too"""
    guard = _guard(tmp_path, OWN)
    for importer in ("tests/testthat/test-f.R", "vignettes/intro.Rmd", "inst/app/app.R"):
        assert _targets(guard, importer, "package:own::f") == ["R/f.R"], importer
    assert _targets(guard, "R/h.R", "package:own::f") == []


def test_a_triple_colon_reference_is_read_like_a_double_colon_one(tmp_path):
    """Addendum 12 (low): core:::hidden reaches the internal object in R, so it links to the file that defines it
    whether or not core exports it, the scan records it as package:core:::hidden, app's layer rule reports it, and
    forbidden_packages matches an external pkg:::name as it matches pkg::name. Mutant: the export rule applied to
    :::, or ::: recorded as ::"""
    files = dict(PACKAGES)
    files["packages/app/R/app.R"] = "a <- function() core:::hidden()\nb <- function() DBI:::con()\n"
    files["packages/app/DESCRIPTION"] = "Package: app\nImports: core, DBI\n"
    files["packages/core/R/core.R"] = "core_fn <- function() 1\nhidden <- function() 2\n"
    files[".headrace/rules.yaml"] += "forbidden_packages: [DBI]\n"
    guard = _guard(tmp_path, files)
    importer = "packages/app/R/app.R"
    assert guard.project_map["imports"][importer] == ["package:core:::hidden", "package:DBI:::con"]
    assert _targets(guard, importer, "package:core:::hidden") == ["packages/core/R/core.R"]
    assert _targets(guard, importer, "package:core::hidden") == []
    assert _dependency(guard.check_file(str(tmp_path / importer))) == [
        (1, "dependency from the 'app' layer on the 'core' layer is forbidden (package:core:::hidden)"),
        (2, "no file may import the package 'DBI' (imported as 'DBI')")]
    result = _verdict(guard, importer, "core:::hidden")
    assert (result["target"], result["is_forbidden"]) == ("package:core:::hidden", True)


# ---------- the lows: scan scope ----------

SITE = {
    "DESCRIPTION": "Package: site\nImports: ggplot2\n", "NAMESPACE": "export(f)\n", "R/f.R": "f <- function() 1\n",
    "_pkgdown.yml": "url: https://example.org\n",
    "docs/deps/jquery-3.6.0/jquery.js": "var a = 1;\n", "docs/reference/f.R": "library(zz)\n",
    "vignettes/intro.Rmd": "```{r}\n1\n```\n",
    "vignettes/intro_files/libs/header-attrs/header-attrs.js": "var b = 2;\n",
    "analysis/report.qmd": "```{r}\n2\n```\n", "analysis/report_cache/html/chunk.R": "library(zz)\n",
    "analysis/other_cache/x.R": "y <- 1\n", "analysis/notes_files/n.R": "z <- 1\n",
}


def _scanned(root: Path) -> list:
    return sorted(entry["path"] for entry in Headrace(str(root)).scan_project()["files"])


def test_the_r_toolchain_output_leaves_the_scan_scope(tmp_path):
    """Addendum 12 (low), design 2: pkgdown's docs/ beside _pkgdown.yml (or pkgdown/_pkgdown.yml), and knitr's
    <doc>_cache/ and rmarkdown's <doc>_files/ beside a document of the same stem, are not scanned; a _cache or _files
    directory without such a document is. Mutant: the R output rules missing"""
    assert _scanned(_write(tmp_path / "a", SITE)) == [
        "R/f.R", "analysis/notes_files/n.R", "analysis/other_cache/x.R", "analysis/report.qmd", "vignettes/intro.Rmd"]
    moved = dict(SITE)
    moved["pkgdown/_pkgdown.yml"] = moved.pop("_pkgdown.yml")
    assert "docs/reference/f.R" not in _scanned(_write(tmp_path / "b", moved))
    alone = {"run.R": "x <- 1\n", "docs/guide.R": "y <- 1\n"}
    assert _scanned(_write(tmp_path / "c", alone)) == ["docs/guide.R", "run.R"]


# ---------- the lows: graph.json ----------

def test_graph_json_keeps_no_dynamic_source_and_no_self_source(tmp_path):
    """Addendum 12 (low): a source() of a path built at run time links nowhere in graph.json (no source:? node shared
    by unrelated scripts), and neither does a file's source() of itself, by path or through a directory loader of
    its own directory; an unresolved literal keeps its string. Mutant: keeps_unresolved true for every R reference"""
    import json
    from headrace.sync import SyncManager
    files = {
        "app.Rproj": "", "01_load.R": "source(paste0('helpers/', x))\nsource('helpers/missing.R')\n",
        "02_clean.R": "source(path)\n", "03_model.R": "source('03_model.R')\n",
        "loaders/load.R": "invisible(lapply(list.files('loaders', full.names = TRUE), source))\n",
    }
    guard = _guard(tmp_path, files)
    assert SyncManager(str(tmp_path)).export(guard).success
    graph = json.loads((tmp_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    links = sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports")
    assert links == [("01_load.R", "source:helpers/missing.R")]


# ---------- the lows: detection order and project DESCRIPTION files ----------

def test_an_rproj_or_renv_lock_alone_comes_after_the_other_families_code_manifests(tmp_path):
    """Addendum 12 (low): RStudio writes an *.Rproj for any folder it opens, so an *.Rproj or a renv.lock alone
    places R after go.mod, Cargo.toml, pom.xml, build.gradle.kts, composer.json and package.json (R stays in the
    set); a DESCRIPTION or a _targets.R keeps R before package.json, and a weak marker alone still gives R. Mutant:
    the weak markers in the strong ones' place"""
    from headrace.detected_languages import detect_languages
    from headrace.utils import detect_language
    script = {"scripts/plot.R": "plot(1)\n"}
    cases = [
        ({"go.mod": "module x\n", "main.go": "package main\n", "x.Rproj": ""}, "go"),
        ({"Cargo.toml": "[package]\nname = \"x\"\n", "src/main.rs": "fn main() {}\n", "renv.lock": "{}"}, "rust"),
        ({"pom.xml": "<project/>\n", "src/main/java/A.java": "class A {}\n", "x.Rproj": ""}, "java"),
        ({"package.json": "{}", "index.js": "1;\n", "x.Rproj": ""}, "javascript"),
        ({"composer.json": "{}", "a.php": "<?php\n", "renv.lock": "{}"}, "php"),
        ({"package.json": "{}", "index.js": "1;\n", "DESCRIPTION": "Package: x\n"}, "r"),
        ({"package.json": "{}", "index.js": "1;\n", "_targets.R": "list()\n"}, "r"),
        ({"x.Rproj": ""}, "r"), ({"renv.lock": "{}"}, "r"),
    ]
    for number, (files, primary) in enumerate(cases):
        root = _write(tmp_path / str(number), {**files, **script})
        assert detect_language(root, gitignore=None) == primary, files
        assert "r" in detect_languages(root, gitignore=None).languages, files


def test_a_project_description_without_a_package_field_declares_its_packages(tmp_path):
    """Addendum 12 (low): renv's project DESCRIPTION (Type: project, no Package field) is a project sub-project of
    its directory, so its Imports are declared and an undeclared package is reported; a DESCRIPTION of another type
    without a Package field stays no sub-project; an R/ beside it holds project helpers, no package code. Mutants:
    the Package field required; the kind package for an R/ beside it (`description["package"] and` dropped from
    _subproject, round 2 G10), which gives R/x.R the attach warning and the test-file finding"""
    files = {"DESCRIPTION": "Type: project\nImports: dplyr\n", "analysis/a.R": "library(dplyr)\nlibrary(ggplot2)\n",
             "R/x.R": "library(dplyr)\nclean <- function(x) x\n",
             ".headrace/rules.yaml": "test_presence:\n  enabled: true\n"}
    guard = _guard(tmp_path / "a", files)
    assert guard.project_map["r_packages"]["subprojects"][""]["kind"] == "project"
    assert _dependency(guard.check_file(str(tmp_path / "a" / "analysis" / "a.R"))) == [
        (2, "package 'ggplot2' is used but not declared in DESCRIPTION (Imports, Depends or Suggests)")]
    helper = guard.check_file(str(tmp_path / "a" / "R" / "x.R")).violations
    assert [v.message for v in helper if v.type in ("dependency", "test_presence")] == []
    other = _guard(tmp_path / "b", {"DESCRIPTION": "Title: notes\nImports: dplyr\n", "analysis/a.R": "library(x)\n"})
    assert other.project_map["r_packages"]["subprojects"] == {}
