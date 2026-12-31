"""The entry-file order of check (b), implicit globals (checkers/r_globals.py; decisions Addendum 6, the ruling on
cluster D's gap 2): an entry file (a path of r.entry_points, and _targets.R with r.targets_file on) loads the files it
sources directly, through a directory loader (tar_source(), lapply(list.files(...), source); a directory in sorted
path order) or transitively. For a name used in file U and defined in file D that U does not source, an entry file
loading both resolves a use inside a function body, and a top-level use when it loads D before U; otherwise the use is
an order finding. Without such an entry file the hidden-order rule stands.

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


def _globals(root: Path, rel: str):
    result = Headrace(str(root), language="r").check_file(str(root / rel))
    return [(v.line, v.severity, v.message) for v in result.violations if v.type == "implicit_global"]


ENTRY = "r:\n  implicit_globals: {enabled: true}\n  entry_points: [run.R]\n"
HELPERS = "clean_data <- function(x) x[!is.na(x)]\n"
STEP = "summarise_step <- function(d) clean_data(d)\nkept <- clean_data(raw)\n"


def _order(entry: str, definer: str, name: str) -> str:
    return f"{entry} sources this file before {definer}, which defines '{name}'"


def test_the_pipeline_idiom_is_resolved_by_its_entry_file(tmp_path):
    """r_pipeline's own idiom: run.R sources R/helpers.R, then scripts/01_step.R, which calls clean_data() inside
    and outside a function; no finding. Without the entry file the hidden order stands. Mutant: entry files not read,
    or the order compared the wrong way round"""
    files = {".headrace/rules.yaml": ENTRY, "R/helpers.R": HELPERS, "scripts/01_step.R": STEP,
             "run.R": "source('R/helpers.R')\nsource('scripts/01_step.R')\n"}
    assert _globals(_write(tmp_path / "entry", files), "scripts/01_step.R") == []
    files[".headrace/rules.yaml"] = "r:\n  implicit_globals: {enabled: true}\n"
    assert _globals(_write(tmp_path / "none", files), "scripts/01_step.R") == [
        (1, "warning", "uses 'clean_data', which only R/helpers.R defines; this file does not source it, so it works "
                       "only when helpers.R ran first (run.R sources both)")]


def test_the_reversed_order_reports_the_top_level_use_only(tmp_path):
    """run.R sources the step before the helpers: the use inside the function (line 1) is resolved, the top-level
    use (line 2) is an order finding at the configured severity. Mutant: the first use's line taken for the
    top-level one, or the use inside the function reported"""
    files = {".headrace/rules.yaml": ENTRY.replace("{enabled: true}", "{enabled: true, severity: error}"),
             "R/helpers.R": HELPERS, "scripts/01_step.R": STEP,
             "run.R": "source('scripts/01_step.R')\nsource('R/helpers.R')\n"}
    assert _globals(_write(tmp_path, files), "scripts/01_step.R") == [
        (2, "error", _order("run.R", "R/helpers.R", "clean_data"))]


def test_a_value_used_inside_a_function_only_is_resolved(tmp_path):
    """A value of the definer used only inside a function body is resolved even when the entry file loads the
    definer after the user. Mutant: the function-body rule applied to functions only"""
    files = {".headrace/rules.yaml": ENTRY, "R/settings.R": "cutoff <- 0.05\n",
             "scripts/filter.R": "keep <- function(p) p[p < cutoff]\n",
             "run.R": "source('scripts/filter.R')\nsource('R/settings.R')\n"}
    assert _globals(_write(tmp_path, files), "scripts/filter.R") == []


def test_two_entry_files(tmp_path):
    """Each entry file that loads both files is an order of its own: one loading the definer first and one loading
    it last give a finding naming the second; when both load it first there is none; an entry file that loads only
    one of the files says nothing. Mutant: only the first entry file read"""
    rules = "r:\n  implicit_globals: {enabled: true}\n  entry_points: [run.R, report.R]\n"
    files = {".headrace/rules.yaml": rules, "R/helpers.R": HELPERS, "scripts/01_step.R": STEP,
             "run.R": "source('R/helpers.R')\nsource('scripts/01_step.R')\n",
             "report.R": "source('scripts/01_step.R')\nsource('R/helpers.R')\n"}
    assert _globals(_write(tmp_path / "mixed", files), "scripts/01_step.R") == [
        (2, "warning", _order("report.R", "R/helpers.R", "clean_data"))]
    files["report.R"] = "source('R/helpers.R')\nsource('scripts/01_step.R')\n"
    assert _globals(_write(tmp_path / "both", files), "scripts/01_step.R") == []
    files["report.R"] = "source('scripts/01_step.R')\n"
    assert _globals(_write(tmp_path / "one", files), "scripts/01_step.R") == []


def test_a_directory_loader_loads_its_files_in_sorted_order(tmp_path):
    """run.R loads R/ through lapply(list.files(...), source): R/a_use.R's top-level use of a value of R/b_def.R
    comes first and is reported, R/c_use.R's comes after and is not. Mutant: the directory's files in another order"""
    files = {".headrace/rules.yaml": ENTRY, "R/a_use.R": "x <- threshold + 1\n", "R/b_def.R": "threshold <- 3\n",
             "R/c_use.R": "y <- threshold * 2\n",
             "run.R": "invisible(lapply(list.files('R', full.names = TRUE), source))\n"}
    root = _write(tmp_path, files)
    assert _globals(root, "R/a_use.R") == [(1, "warning", _order("run.R", "R/b_def.R", "threshold"))]
    assert _globals(root, "R/c_use.R") == []


def test_targets_file_and_tar_source(tmp_path):
    """_targets.R with r.targets_file on is an entry file: tar_source() loads R/, whose two files call each other
    inside functions; no finding. With targets_file off they are hidden orders. Mutant: _targets.R not an entry
    file"""
    files = {".headrace/rules.yaml": "r:\n  implicit_globals: {enabled: true}\n  targets_file: true\n",
             "_targets.R": "library(targets)\ntar_source()\nlist(tar_target(fit, fit_all(raw)))\n",
             "R/model.R": "fit_one <- function(d) prepare(d)\n",
             "R/prepare.R": "prepare <- function(d) d\nfit_all <- function(d) lapply(d, fit_one)\n"}
    root = _write(tmp_path / "on", files)
    assert _globals(root, "R/model.R") == []
    assert _globals(root, "R/prepare.R") == []
    files[".headrace/rules.yaml"] = "r:\n  implicit_globals: {enabled: true}\n"
    root = _write(tmp_path / "off", files)
    assert [message.split(";")[0] for _, _, message in _globals(root, "R/model.R")] == [
        "uses 'prepare', which only R/prepare.R defines"]


def test_a_source_cycle_ends(tmp_path):
    """run.R sources a.R, which sources b.R, which sources a.R again, then c.R: c.R's use of a value of a.R is
    resolved, a.R's top-level use of a value of c.R is an order finding. Mutant: a file loaded twice (the cycle
    followed), or the position of its second load used"""
    files = {".headrace/rules.yaml": ENTRY, "a.R": "first <- 1\nsource('b.R')\nz <- last + 1\n",
             "b.R": "source('a.R')\n", "c.R": "last <- first + 1\n",
             "run.R": "source('a.R')\nsource('c.R')\n"}
    root = _write(tmp_path, files)
    assert _globals(root, "c.R") == []
    assert _globals(root, "a.R") == [(3, "warning", _order("run.R", "c.R", "last"))]


def _project_map(files):
    return {"files": [{"path": path, "r_defines": defines, "r_saves": [], "top_level_functions": []}
                      for path, (defines, _) in files.items()],
            "imports": {path: imports for path, (_, imports) in files.items()}}


def test_the_entry_order_is_computed_once_per_entry_file():
    """run.R, an entry file, sources n leaves, each using the values of its next four neighbours at top level (an
    order finding each, but for the neighbours past the last leaf, which run.R loads first): four times the leaves in
    at most eight times the time, the fastest of five runs, a 100 ms floor. Mutant: the entry order computed per
    use"""
    from headrace.checkers.r_structure import RStructureChecker

    def best(n):
        files = {"run.R": ([], [f"source:leaves/l{i:05d}.R" for i in range(n)])}
        for i in range(n):
            files[f"leaves/l{i:05d}.R"] = ([[f"v{i}", 1, "value"]], [])
        project_map = _project_map(files)

        def setup():
            return RStructureChecker({"implicit_globals": {"enabled": True}, "top_level": [],
                                      "targets_file": False, "numbered_files": [], "side_effects": [],
                                      "file_targets": False, "read_only": [], "entry_points": ["run.R"]})

        def run(checker):
            found = sum(len(checker.check(f"leaves/l{i:05d}.R",
                                          "x <- " + " + ".join(f"v{(i + k) % n}" for k in range(1, 5)) + "\n",
                                          project_map))
                        for i in range(n))
            assert found == 4 * n - 10
        return fastest(run, setup=setup)

    small, large = best(500), best(2000)
    assert large < 8 * max(small, 0.1), f"500 leaves took {small:.3f}s, 2,000 took {large:.3f}s"


def test_the_records_keep_the_first_top_level_use_of_each_free_name():
    """RSymbols.free_now: the free names with a use that runs when the file runs (local() frames run; function
    bodies, anonymous ones included, do not), each at the line of its first such use; free_names keeps the first use.
    Mutant: every use counted as top level"""
    from headrace.r_symbols import r_symbols
    symbols = r_symbols("f <- function() a\nb\nlocal({ c })\nlapply(x, function(i) d)\na\n")
    assert symbols.free_now == (("b", 2), ("local", 3), ("c", 3), ("lapply", 4), ("x", 4), ("a", 5))
    assert dict(symbols.free_names)["a"] == 1
