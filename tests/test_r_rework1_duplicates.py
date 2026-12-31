"""Rework R1 of the R duplicate checks (decisions Addendum 10 (6)): an R function whose body is a single
UseMethod(...) call is a generic and takes no part in the content duplicates. Written first and seen failing on
05e22083.

Each docstring names the ruling and the mutant the test catches.
"""
from pathlib import Path

from headrace import Headrace

GENERIC = """{name} <- function(.data,
                 ...,
                 .by = NULL,
                 .groups = NULL,
                 .keep = c("all", "used", "unused", "none"),
                 .before = NULL,
                 .after = NULL) {{
  UseMethod("{name}")
}}
"""
WORKER = """{name} <- function(.data,
                 ...,
                 .by = NULL,
                 .groups = NULL,
                 .keep = c("all", "used", "unused", "none"),
                 .before = NULL,
                 .after = NULL) {{
  out <- compute(.data, .by, .keep)
  finish(out, .groups, .before, .after)
}}
"""


def _content(root: Path, rel: str):
    result = Headrace(str(root), language="r").check_file(str(root / rel))
    return [v.message for v in result.violations if v.type == "duplicate_content"]


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_dispatching_generics_take_no_part_in_the_content_duplicates(tmp_path):
    """Addendum 10 (6). Two generics with the same parameters are no duplicate bodies, while two workers with the
    same body still are. Mutant: the generics measured for the body hashes, at scan or at check time"""
    files = {"DESCRIPTION": "Package: app\n",
             "R/a.R": GENERIC.format(name="summarise_a") + WORKER.format(name="work_a"),
             "R/b.R": GENERIC.format(name="summarise_b") + WORKER.format(name="work_b")}
    root = _write(tmp_path, files)
    assert [message.split(" (")[0] for message in _content(root, "R/a.R")] == ["function 'work_a'"]


def test_the_dispatching_generics_of_a_file():
    """Addendum 10 (6): a body that is one UseMethod() call, braced or bare, with calls in the parameter defaults;
    a body with anything more is no dispatcher. Mutant: the defaults' calls counted, or any generic taken"""
    from headrace.r_symbols import r_dispatchers, r_symbols
    code = ("a <- function(x, keep = c('a', 'b')) {\n  UseMethod('a')\n}\nb <- function(x, ...) UseMethod('b')\n"
            "c2 <- function(x) {\n  x <- prepare(x)\n  UseMethod('c2')\n}\n"
            "d <- function(x) {\n  y <- 1\n  UseMethod('d')\n}\n")
    assert sorted(r_dispatchers(code, r_symbols(code))) == [("a", 1), ("b", 4)]


def test_the_scan_records_no_body_hash_for_a_dispatcher(tmp_path):
    """Addendum 10 (6), the scan side. Mutant: the scan notes the generic's range for the body hashes"""
    from headrace.scanner import ProjectScanner
    root = _write(tmp_path, {"DESCRIPTION": "Package: app\n",
                             "R/a.R": GENERIC.format(name="summarise_a") + WORKER.format(name="work_a")})
    entry = next(e for e in ProjectScanner(root, "r", gitignore=None, languages=("r",)).scan()["files"]
                 if e["path"] == "R/a.R")
    assert [record[0] for record in entry["content_hashes"]] == ["work_a"]


def test_the_check_takes_no_dispatcher_of_the_checked_file(tmp_path):
    """Addendum 10 (6), the check side, against scan results that still hold a generic's hash. Mutant: the checked
    file's ranges keep the generic"""
    from headrace.checkers.duplication import DuplicationChecker
    from headrace.content_hash import function_hashes
    other = GENERIC.format(name="summarise_b")
    records = function_hashes(other, "r", [("summarise_b", 1, 9)], min_lines=8, min_tokens=40, path="R/b.R").records
    assert records
    files = [{"path": "R/b.R", "content_hashes": records}]
    found = DuplicationChecker("r", {}).check_content(GENERIC.format(name="summarise_a"), {"files": files}, "R/a.R")
    assert found == []
