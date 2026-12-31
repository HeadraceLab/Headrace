"""The R-specific checks (checkers/r_structure.py; design section 9; tests 37-41 of section 14, cluster C), each
read from the normalized r section of the rules (an absent section checks and notes nothing).

- 37: (a) top-level statements: the ratio outside function definitions per r.top_level entry (first match wins),
  the package kinds of a package's R/ (re-exports, on_load registrations and aliases silent), documents and files
  below min_statements not measured; r.targets_file: _targets.R holds target definitions only (tar_map values and
  crew controllers allowed); r.numbered_files: a numbered execution-order prefix reported;
- 38: (b) implicit globals; 39: (c) side effects by directory; the timing test of 40 (d), the artifact walk
  (docs/TESTING.md names the timing tests of this file); the other tests of 40 (d) artifact placement and of
  41 project findings are in tests/test_r_structure_artifacts.py.

Each docstring names the mutant the test catches.
"""
from pathlib import Path

from headrace import Headrace
from _timing import fastest


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _found(root: Path, rel: str, types=("script_structure",)):
    result = Headrace(str(root), language="r").check_file(str(root / rel))
    return [(v.line, v.severity, v.message) for v in result.violations if v.type in types]


PACKAGE = {"DESCRIPTION": "Package: app\nImports: rlang, magrittr\n", "NAMESPACE": ""}
TOP_LEVEL = "r:\n  top_level:\n    - {paths: ['R/**'], max_ratio: 0.0, min_statements: 1}\n"


# ---------- 37. (a) top-level statements, _targets.R, numbered files ----------

def test_bare_calls_in_a_package_r_directory(tmp_path):
    """In a package's R/ the assignments, aliases, registrations and re-exports are definitions (M3): only bare
    calls count. One finding per file, at the first statement outside a definition. Mutant: the package kinds
    counted, or a finding per statement"""
    code = ("clean <- function(x) x\n"
            "cache <- new.env()\n"
            "print('loading')\n"
            "summarize <- summarise\n"
            "message('done')\n"
            "on_load(local_setup())\n"
            "#' @export\n"
            "rlang::enquo\n"
            "#' @importFrom magrittr %>%\n"
            "NULL\n")
    root = _write(tmp_path, {**PACKAGE, ".headrace/rules.yaml": TOP_LEVEL, "R/clean.R": code})
    assert _found(root, "R/clean.R") == [
        (3, "warning", "R/clean.R has 2 of 8 top-level statements outside function definitions (25 %, limit 0 %)")]


def test_roxygen_documented_objects_are_definitions(tmp_path):
    """dplyr's shapes: a re-export written as a bare name after its roxygen block (glimpse), a documented dataset (a
    string after its block), the package documentation ("_PACKAGE") and usethis's namespace block (NULL after its ##
    end line) are definitions; a bare name without a block
    is not; in a package's R/ a replacement assignment (shiny's .globals$options <- list()) is an assignment too.
    Mutant: the documented objects or the replacement assignments counted as statements"""
    code = ("#' @importFrom pillar glimpse\n#' @export\nglimpse\n\n"
            "#' Band members\n#'\n\"band_members\"\n\n"
            "#' @keywords internal\n\"_PACKAGE\"\n\n"
            "f <- function() 1\n"
            "invisible\n"
            ".globals$options <- list()\n"
            "registry[[\"a\"]] <- f\n"
            "## usethis namespace: start\n#' @import R6\n## usethis namespace: end\nNULL\n")
    root = _write(tmp_path, {**PACKAGE, ".headrace/rules.yaml": TOP_LEVEL, "R/docs.R": code})
    assert _found(root, "R/docs.R") == [
        (13, "warning", "R/docs.R has 1 of 8 top-level statements outside function definitions (12 %, limit 0 %)")]

def test_a_script_counts_its_assignments_and_the_first_entry_wins(tmp_path):
    """Outside a package the assignments are statements too; the first entry whose paths match applies; a file
    below min_statements, a document and a file no entry matches are not measured. Mutant: the last entry
    applied, min_statements ignored, documents measured"""
    rules = ("r:\n  top_level:\n    - {paths: ['scripts/**'], max_ratio: 0.5, min_statements: 3}\n"
             "    - {paths: ['**'], max_ratio: 1.0, min_statements: 1}\n")
    root = _write(tmp_path, {".headrace/rules.yaml": rules,
                             "scripts/run.R": "f <- function() 1\nx <- read.csv('a')\ny <- f()\nplot(y)\n",
                             "scripts/short.R": "x <- f()\nplot(x)\n",
                             "scripts/report.Rmd": "```{r}\nx <- f()\nplot(x)\ny <- 2\nz <- g()\n```\n"})
    assert _found(root, "scripts/run.R") == [
        (2, "warning", "scripts/run.R has 3 of 4 top-level statements outside function definitions (75 %, limit "
                       "50 %)")]
    assert _found(root, "scripts/short.R") == []
    assert _found(root, "scripts/report.Rmd") == []


def test_no_r_section_checks_nothing(tmp_path):
    """Mutant: a default list applied without the section"""
    root = _write(tmp_path, {**PACKAGE, "R/clean.R": "print('x')\nmessage('y')\n", "_targets.R": "f <- 1\nprint(f)\n",
                             "R/02_clean.R": "f <- function() 1\n"})
    for rel in ("R/clean.R", "_targets.R", "R/02_clean.R"):
        assert _found(root, rel, types=("script_structure", "naming")) == [], rel


TARGETS = """library(targets)
library(tarchetypes)
tar_source()
options(clustermq.scheduler = "multicore")
tar_option_set(packages = c("dplyr"))
values <- tibble::tibble(dataset = c("a", "b"))
controller <- crew::crew_controller_local(workers = 2)
clean <- function(x) x
print("building")
tar_option_set(controller = crew_controller_local())
list(
  tar_target(raw, "data/raw.csv", format = "file"),
  tar_map(values = values, tar_target(model, clean(raw)))
)
"""


def test_the_targets_file_holds_target_definitions_only(tmp_path):
    """With r.targets_file: library, tar_source, options, tar_option_set, value assignments (tar_map values, crew
    controllers) and the final list are allowed; a function definition and a bare call are reported, each. Mutant:
    the switch ignored, an allowed form reported, or only the first offence reported"""
    root = _write(tmp_path, {".headrace/rules.yaml": "r:\n  targets_file: true\n", "_targets.R": TARGETS,
                             "renv.lock": '{"Packages": {}}'})
    message = "_targets.R should hold target definitions only; move this into a function under R/"
    assert _found(root, "_targets.R") == [(8, "warning", message), (9, "warning", message)]
    root = _write(tmp_path / "off", {".headrace/rules.yaml": "r:\n  targets_file: false\n", "_targets.R": TARGETS})
    assert _found(root, "_targets.R") == []


def test_numbered_files_are_reported_where_listed(tmp_path):
    """r.numbered_files lists the directories where an execution-order prefix is reported (naming, info). Mutant:
    reported everywhere, or never"""
    root = _write(tmp_path, {**PACKAGE, ".headrace/rules.yaml": "r:\n  numbered_files: ['R/**']\n",
                             "R/02_clean.R": "f <- function() 1\n", "scripts/02_clean.R": "f <- function() 1\n"})
    assert _found(root, "R/02_clean.R", types=("naming",)) == [
        (0, "info", "file name '02_clean.R' carries an execution-order prefix; let an entry point or a pipeline "
                    "order the steps")]
    assert _found(root, "scripts/02_clean.R", types=("naming",)) == []


# ---------- 38. (b) implicit globals ----------

GLOBALS = "r:\n  implicit_globals: {enabled: true}\n"


def _globals(root: Path, rel: str):
    result = Headrace(str(root), language="r").check_file(str(root / rel))
    return ([(v.line, v.severity, v.message) for v in result.violations if v.type == "implicit_global"],
            [note for note in result.skipped_checks if note.startswith("implicit globals")])


def test_hidden_order_and_the_direct_importer_note(tmp_path):
    """02_clean.R uses raw_counts, which only 01_load.R defines, and does not source it; run.R sources both. A
    name no project file defines (read.csv, df) is never reported. Mutant: the definer search over every file, or
    the note from an importer that does not source the definer"""
    files = {".headrace/rules.yaml": GLOBALS,
             "analysis/01_load.R": "raw_counts <- read.csv('counts.csv')\n",
             "analysis/02_clean.R": "x <- 1\nclean_counts <- raw_counts[raw_counts > 0]\nprint(df)\n"}
    root = _write(tmp_path, files)
    message = ("uses 'raw_counts', which only analysis/01_load.R defines; this file does not source it, so it works "
               "only when 01_load.R ran first")
    assert _globals(root, "analysis/02_clean.R") == ([(2, "warning", message)], [])
    root = _write(tmp_path / "run", {**files, "run.R": "source('analysis/01_load.R')\nsource('analysis/02_clean.R')\n"})
    assert _globals(root, "analysis/02_clean.R") == ([(2, "warning", message + " (run.R sources both)")], [])
    root = _write(tmp_path / "main", {**files, "main.R": "source('analysis/02_clean.R')\n"})
    assert _globals(root, "analysis/02_clean.R") == ([(2, "warning", message)], [])


def test_global_through_source_and_functions(tmp_path):
    """A value a sourced file creates is an info finding; a function a sourced file defines is none; a definer
    reached through two source() hops counts. Mutant: functions reported, or the search one hop deep"""
    files = {".headrace/rules.yaml": GLOBALS,
             "R/setup.R": "cutoff <- 0.05\nsource('R/funcs.R')\n",
             "R/funcs.R": "clean <- function(x) x\nthreshold <- compute()\n",
             "run.R": "source('R/setup.R')\nkept <- p[p < cutoff]\ny <- clean(kept) + threshold\n"}
    assert _globals(_write(tmp_path, files), "run.R") == ([
        (2, "info", "reads 'cutoff', a global that R/setup.R creates; pass it as an argument"),
        (3, "info", "reads 'threshold', a global that R/funcs.R creates; pass it as an argument")], [])


def test_save_and_load_pairs(tmp_path):
    """A literal load() of a file another script saves binds the saved names and is itself a hidden order; sourcing
    the saver silences it. Mutant: the saved names reported, or the load not paired"""
    files = {".headrace/rules.yaml": GLOBALS,
             "scripts/01_prelim.R": "counts <- read.csv('a.csv')\nsave(counts, file = 'r_objects/prelim.rda')\n",
             "scripts/02_model.R": "load('r_objects/prelim.rda')\nfit <- model(counts)\n"}
    root = _write(tmp_path, files)
    assert _globals(root, "scripts/02_model.R") == ([
        (1, "warning", "loads prelim.rda, which only scripts/01_prelim.R writes; this file does not source it, so it "
                       "works only when 01_prelim.R ran first")], [])


def test_an_opaque_file_is_checked_up_to_its_first_unknown_load(tmp_path):
    """A load() with a dynamic path (or of a file no script saves) ends the candidates at its line, with a note.
    Mutant: names after the line reported, or the note missing"""
    files = {".headrace/rules.yaml": GLOBALS, "a.R": "alpha <- 1\nbeta <- 2\n",
             "b.R": "x <- alpha\nload(file.path(dir, name))\ny <- beta\n",
             "c.R": "load('nobody_saves.rda')\ny <- beta\n"}
    root = _write(tmp_path, files)
    hidden = "uses 'alpha', which only a.R defines; this file does not source it, so it works only when a.R ran first"
    assert _globals(root, "b.R") == ([(1, "warning", hidden)], [
        "implicit globals after line 2 (the file calls load(); the names it creates are unknown)"])
    assert _globals(root, "c.R") == ([], [
        "implicit globals after line 1 (the file calls load(); the names it creates are unknown)"])


def test_data_masking_base_calls_and_nse_functions(tmp_path):
    """A column name inside a data-masking call (mutate, aes), a base function in call position (paste, which a.R
    redefines) and an argument of a configured nse_functions call are no uses; !! keeps a use. Mutant: a list not
    applied"""
    rules = "r:\n  implicit_globals: {enabled: true, nse_functions: [my_verb]}\n"
    files = {".headrace/rules.yaml": rules, "a.R": "score <- 1\npaste <- function(...) 'x'\nlevel <- 2\n",
             "b.R": "d <- mutate(df, s = score * 2)\np <- ggplot(df, aes(score))\nlabel <- paste('a')\n"
                    "e <- my_verb(df, level)\nf <- filter(df, x > !!level)\n"}
    found, _ = _globals(_write(tmp_path, files), "b.R")
    assert [(line, message.split(",")[0]) for line, _, message in found] == [(5, "uses 'level'")]


def test_scope_sub_projects_and_the_switch(tmp_path):
    """Package R/ files and tests are not checked; a definer of another sub-project does not count; without
    enabled nothing is checked. Mutant: the scope or the sub-project ignored"""
    files = {".headrace/rules.yaml": GLOBALS, "DESCRIPTION": "Package: app\n", "R/a.R": "f <- function() limit\n",
             "R/b.R": "limit <- 3\n", "tests/testthat/test-a.R": "x <- limit\n",
             "other/renv.lock": '{"Packages": {}}', "other/use.R": "y <- shared\n", "lib.R": "shared <- 1\n"}
    root = _write(tmp_path, files)
    for rel in ("R/a.R", "tests/testthat/test-a.R", "other/use.R"):
        assert _globals(root, rel) == ([], []), rel
    root = _write(tmp_path / "off", {"a.R": "alpha <- 1\n", "b.R": "x <- alpha\n",
                                     ".headrace/rules.yaml": "r:\n  implicit_globals: {enabled: false}\n"})
    assert _globals(root, "b.R") == ([], [])


def _project_map(files):
    """A scan result by hand: entries with r_defines and the imports of the source edges"""
    return {"files": [{"path": path, "r_defines": defines, "r_saves": [], "top_level_functions": []}
                      for path, (defines, _) in files.items()],
            "imports": {path: imports for path, (_, imports) in files.items()}}


def _fan_in(n):
    files = {"run.R": ([], [f"source:leaves/l{i}.R" for i in range(n)])}
    for i in range(n):
        files[f"leaves/l{i}.R"] = ([[f"v{i}", 1, "value"]], [])
    return _project_map(files)


def _check_leaves(project_map, n):
    from headrace.checkers.r_structure import RStructureChecker
    checker = RStructureChecker({"implicit_globals": {"enabled": True}, "top_level": [], "targets_file": False,
                                 "numbered_files": [], "side_effects": [], "file_targets": False, "read_only": []})
    found = 0
    for i in range(n):
        found += len(checker.check(f"leaves/l{i}.R", f"x <- v{(i + 1) % n}\n", project_map))
    return found


def test_the_fan_in_shape_is_linear():
    """One run.R sourcing n leaves, each leaf checked (each uses its neighbour's value: a hidden order with the
    importer note): four times the leaves in at most eight times the time, the fastest of five runs, a 100 ms
    floor (H5). Mutant: the index rebuilt per file, or the note searched over every file"""

    def best(n):
        project_map = _fan_in(n)

        def run():
            assert _check_leaves(project_map, n) == n
        return fastest(run)

    small, large = best(500), best(2000)
    assert large < 8 * max(small, 0.1), f"500 leaves took {small:.3f}s, 2,000 took {large:.3f}s"


def test_a_chain_beyond_the_cap_gives_the_note_and_no_finding():
    """A chain of 2,100 scripts, each sourcing the next, the last defining the value the first uses: the search
    stops at 2,000 files with the note. Mutant: no cap, or a finding past it"""
    from headrace.checkers.r_structure import RStructureChecker
    n = 2100
    files = {f"s{i}.R": ([], [f"source:s{i + 1}.R"]) for i in range(n - 1)}
    files[f"s{n - 1}.R"] = ([["deep", 1, "value"]], [])
    checker = RStructureChecker({"implicit_globals": {"enabled": True}, "top_level": [], "targets_file": False,
                                 "numbered_files": [], "side_effects": [], "file_targets": False, "read_only": []})
    notes = []
    assert checker.check("s0.R", "x <- deep\n", _project_map(files), notes) == []
    assert notes == ["implicit globals (more than 2,000 sourced files)"]


# ---------- 39. (c) side effects by directory ----------

def _effects(root: Path, rel: str):
    result = Headrace(str(root), language="r").check_file(str(root / rel))
    return [(v.line, v.severity, v.message) for v in result.violations if v.type == "side_effect"]


SUMMARY = """summarise_runs <- function(df) {
  out <- aggregate(df)
  write_csv(out, "output/summary.csv")
  set.seed(1)
  writeLines("progress")
  writeLines(lines, con)
  cat("note\\n")
  cat("note\\n", file = "log.txt")
  options(digits = 3)
  out
}
set.seed(42)
"""


def test_side_effects_anywhere_and_at_top_level(tmp_path):
    """anywhere: the writes in functions too, without set.seed, options and dev.off; top_level: the code that runs
    when the file runs, set.seed and options included; writeLines() with a con and cat() with a file only. Mutant:
    the scopes' lists swapped, or every cat() reported"""
    rules = "r:\n  side_effects:\n    - {paths: ['R/**'], scope: anywhere}\n"
    root = _write(tmp_path, {".headrace/rules.yaml": rules, "R/summary.R": SUMMARY})
    tail = " from R/summary.R; keep functions under R/ free of side effects and do I/O in the entry point or in a target"
    assert _effects(root, "R/summary.R") == [(3, "warning", "write_csv() writes a file" + tail),
                                             (6, "warning", "writeLines() writes a file" + tail),
                                             (8, "warning", "cat() writes a file" + tail)]
    rules = "r:\n  side_effects:\n    - {paths: ['R/**'], scope: top_level}\n"
    root = _write(tmp_path / "top", {".headrace/rules.yaml": rules, "R/summary.R": SUMMARY})
    assert _effects(root, "R/summary.R") == [(12, "warning", "set.seed() changes the session" + tail)]


def test_a_configured_call_list_and_unmatched_paths(tmp_path):
    """calls replaces the default list; a file no entry matches is not checked. Mutant: calls ignored, or every
    file checked"""
    rules = "r:\n  side_effects:\n    - {paths: ['R/**'], scope: anywhere, calls: [log_event]}\n"
    root = _write(tmp_path, {".headrace/rules.yaml": rules,
                             "R/a.R": "f <- function() { log_event('x'); write_csv(d, 'x.csv') }\n",
                             "scripts/b.R": "log_event('y')\n"})
    assert [message.split(" ")[0] for _, _, message in _effects(root, "R/a.R")] == ["log_event()"]
    assert _effects(root, "scripts/b.R") == []


FILE_TARGET = """save_plot <- function(data, path) {
  ggsave(path, plot(data))
  path
}
save_table <- function(data) {
  write_csv(data, "output/table.csv")
  return("output/table.csv")
}
save_other <- function(data, path) {
  saveRDS(data, path)
  invisible(NULL)
}
save_mixed <- function(data) {
  write_csv(data, "output/m.csv")
  return(data)
}
"""


def test_the_file_target_idiom(tmp_path):
    """With r.file_targets, a write in a function whose last expression or every return() is the written path (the
    same name or literal) is the targets file-target idiom and not reported. Mutant: the switch ignored, or every
    function exempt"""
    rules = "r:\n  side_effects:\n    - {paths: ['R/**'], scope: anywhere}\n  file_targets: true\n"
    root = _write(tmp_path, {".headrace/rules.yaml": rules, "R/targets.R": FILE_TARGET})
    assert [(line, message.split(" ")[0]) for line, _, message in _effects(root, "R/targets.R")] == [
        (10, "saveRDS()"), (14, "write_csv()")]
    rules = "r:\n  side_effects:\n    - {paths: ['R/**'], scope: anywhere}\n"
    root = _write(tmp_path / "off", {".headrace/rules.yaml": rules, "R/targets.R": FILE_TARGET})
    assert [line for line, _, _ in _effects(root, "R/targets.R")] == [2, 6, 10, 14]


def test_read_only_directories(tmp_path):
    """A write whose literal path (here(), file.path() and paste0() of literals included) lands in a read-only
    directory is an error from any file; another directory, a path that is not literal and a read are none.
    Mutant: here() not evaluated, or the rule tied to side_effects"""
    rules = "r:\n  read_only: ['data/**']\n"
    code = ("write.csv(x, here::here('data', 'x.csv'))\n"
            "write.csv(x, 'output/x.csv')\n"
            "saveRDS(y, file = file.path('data', 'raw', 'y.rds'))\n"
            "write_csv(z, path)\n"
            "d <- read.csv('data/x.csv')\n"
            "ggsave(filename = paste0('data/', 'p.png'))\n")
    root = _write(tmp_path, {".headrace/rules.yaml": rules, "analysis/clean.R": code})
    assert _effects(root, "analysis/clean.R") == [
        (1, "error", "write.csv() writes into data/, which this project keeps read-only"),
        (3, "error", "saveRDS() writes into data/, which this project keeps read-only"),
        (6, "error", "ggsave() writes into data/, which this project keeps read-only")]


# ---------- 40. (d) artifact placement: the timing test (the others: test_r_structure_artifacts.py) ----------

def _artifacts(root: Path, rules: str, gitignore=None):
    import yaml
    from headrace.checkers.r_structure import artifact_findings
    config = yaml.safe_load(rules) if rules else {}
    return [(v.file, v.severity, v.message) for v in artifact_findings(root, config, gitignore)]


ARTIFACTS = "r:\n  artifacts: {allowed: ['data/**', 'output/**']}\n"


def test_the_artifact_walk_is_linear(tmp_path):
    """One walk: four times the files in at most eight times the time, the fastest of five runs, a 100 ms floor.
    Mutant: a .gitignore lookup per file that rereads the files"""

    def best(n, name):
        root = _write(tmp_path / name, {f"d{i % 50}/f{i}.rds": "" for i in range(n)})

        def run():
            assert len(_artifacts(root, ARTIFACTS)) == n
        return fastest(run)

    small, large = best(500, "small"), best(2000, "large")
    assert large < 8 * max(small, 0.1), f"500 files took {small:.3f}s, 2,000 took {large:.3f}s"
