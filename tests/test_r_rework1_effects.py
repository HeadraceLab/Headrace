"""Rework R1 of the side effects, the read-only directories and the artifact walk (checkers/r_structure.py; design
9(c) and 9(d); review round 1 of the R milestone): each test was written first and seen failing (or, for a missing
test, seen killing its mutant).

Each docstring names the review item and the mutant the test catches.
"""
from pathlib import Path

from _size_limits import limit, over
from headrace import Headrace

TAIL = " from R/ft.R; keep functions under R/ free of side effects and do I/O in the entry point or in a target"


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _effects(root: Path, rel: str):
    result = Headrace(str(root), language="r").check_file(str(root / rel))
    return [(v.line, v.severity, v.message) for v in result.violations if v.type == "side_effect"]


# ---------- F28: invisible(path) and a ;-joined body return the written path ----------

FILE_TARGETS = """invisible_path <- function(df, path) {
  write_csv(df, path)
  invisible(path)
}
one_liner <- function(df, path) { write_csv(df, path); path }
returned <- function(df, path) {
  write_csv(df, path)
  return(invisible(path))
}
other <- function(df, path) { write_csv(df, path); df }
"""


def test_invisible_and_semicolon_forms_of_the_file_target_idiom(tmp_path):
    """Review F28. Mutant: the last expression compared line by line without unwrapping invisible() or splitting at
    ;, so these file targets are reported"""
    rules = "r:\n  side_effects:\n    - {paths: ['R/**'], scope: anywhere}\n  file_targets: true\n"
    root = _write(tmp_path, {".headrace/rules.yaml": rules, "R/ft.R": FILE_TARGETS})
    assert _effects(root, "R/ft.R") == [(10, "warning", "write_csv() writes a file" + TAIL)]


# ---------- F29: console output is no file write ----------

def test_cat_to_the_console_and_writelines_to_stdout_write_no_file(tmp_path):
    """Review F29. Mutant: any file or con argument counts as a written file, so file = "" and stdout() are
    reported"""
    rules = "r:\n  side_effects:\n    - {paths: ['R/**'], scope: anywhere}\n"
    code = ("f <- function(x) {\n  cat('x', file = '')\n  writeLines('x', stdout())\n  writeLines('x', con = stderr())\n"
            "  cat('x', file = \"\")\n  writeLines('x', con = base::stdout())\n  cat('x', file = 'log.txt')\n}\n")
    root = _write(tmp_path, {".headrace/rules.yaml": rules, "R/ft.R": code})
    assert _effects(root, "R/ft.R") == [(7, "warning", "cat() writes a file" + TAIL)]


# ---------- F50: the artifact walk uses the scan's skip rules ----------

def test_the_artifact_walk_skips_what_the_scan_skips(tmp_path):
    """Review F50 (design 9(d): one walk with the scan's skip rules). Mutant: a walk of every directory, so renv's
    library, node_modules and .git are reported"""
    import yaml
    from headrace.checkers.r_structure import artifact_findings
    root = _write(tmp_path, {"renv.lock": "{}", "renv/library/a.rds": "", "node_modules/x.csv": "",
                             ".git/objects/y.rds": "", "r_objects/z.rds": ""})
    config = yaml.safe_load("r:\n  artifacts: {allowed: ['data/**']}\n")
    assert [v.file for v in artifact_findings(root, config, None)] == ["r_objects/z.rds"]


# ---------- F52: the read-only rule reads path = and con = ----------

def test_the_read_only_rule_reads_the_path_and_con_arguments(tmp_path):
    """Review F52. Mutant: path and con missing from the names a path is read by"""
    code = "write_csv(x, path = 'data/a.csv')\nwriteLines(x, con = 'data/a.txt')\nsink(file = 'data/log.txt')\n"
    root = _write(tmp_path, {".headrace/rules.yaml": "r:\n  read_only: ['data/**']\n", "analysis/w.R": code})
    assert _effects(root, "analysis/w.R") == [
        (1, "error", "write_csv() writes into data/, which this project keeps read-only"),
        (2, "error", "writeLines() writes into data/, which this project keeps read-only"),
        (3, "error", "sink() writes into data/, which this project keeps read-only")]


# ---------- Addendum 9: sink() without arguments closes a diversion ----------

def test_an_argument_less_sink_is_no_side_effect(tmp_path):
    """Addendum 9. sink() ends the last diversion and writes nothing. Mutant: every sink() call reported"""
    rules = "r:\n  side_effects:\n    - {paths: ['R/**'], scope: anywhere}\n"
    code = "f <- function() {\n  sink('log.txt')\n  sink()\n  sink( )\n}\n"
    root = _write(tmp_path, {".headrace/rules.yaml": rules, "R/ft.R": code})
    assert _effects(root, "R/ft.R") == [(2, "warning", "sink() writes a file" + TAIL)]


# ---------- Addendum 8 (5): a document's size counts the lines of its R chunks ----------

def test_the_size_of_a_document_counts_its_r_chunks(tmp_path):
    """Addendum 8 (5) (r4ds: 21 of 45 size findings were chapters measured on prose). Mutant: the document's
    whole text counted"""
    prose = "Some prose.\n" * 600
    chunk = "```{r}\n" + "x <- 1\n" * 30 + "```\n"
    n = over("r") - 30  # with the 30 lines of the first chunk: one past the range of R's file limit (design A)
    long_chunk = "```{r}\n" + "x <- 1\n" * n + "```\n"
    root = _write(tmp_path, {"book/a.Rmd": prose + chunk, "book/b.qmd": chunk + prose + long_chunk,
                             "R/c.R": "x <- 1\n" * over("r")})

    def size(rel):
        result = Headrace(str(root), language="r").check_file(str(root / rel))
        return [v.message for v in result.violations if v.type == "size"]
    assert size("book/a.Rmd") == []
    assert size("book/b.qmd") == [f"file exceeds {limit('r')} lines ({over('r')} lines)"]
    assert size("R/c.R") == [f"file exceeds {limit('r')} lines ({over('r')} lines)"]


# ---------- F12 (a Q item whose code lies in r_structure): documents and r.entry_points ----------

def test_a_document_may_source_its_helpers_under_entry_points(tmp_path):
    """Review F12. run.R renders report.Rmd, whose setup chunk sources R/helpers.R: the r_pipeline idiom, and a
    document cannot be turned into functions the entry point calls. A script that sources is still reported.
    Mutant: documents held to the entry-point source rule (RStructureChecker._entry_point, decisions Addendum 17)"""
    from headrace import Headrace
    files = {"run.R": "rmarkdown::render('report.Rmd', output_dir = 'output')\n",
             "report.Rmd": "---\ntitle: r\n---\n\n```{r setup}\nsource('R/helpers.R')\n```\n",
             "report2.qmd": "```{r}\nsource('R/helpers.R')\n```\n",
             "R/helpers.R": "h <- function() 1\n", "scripts/a.R": "source('R/helpers.R')\n",
             ".headrace/rules.yaml": "r:\n  entry_points: [run.R]\n"}
    root = _write(tmp_path, files)
    guard = Headrace(str(root), language="r")
    found = [(v.file, v.line) for rel in sorted(files) if not rel.startswith(".")
             for v in guard.check_file(rel).violations if v.type == "script_structure"]
    assert found == [("scripts/a.R", 1)]
