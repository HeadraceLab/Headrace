"""The R-specific checks of checkers/r_structure.py (design section 9; tests 40 and 41 of section 14, cluster C):
(d) artifact placement and the project findings. Split out of tests/test_r_structure.py, which keeps tests 37 to
39 and the timing test of the artifact walk.

Each docstring names the mutant the test catches.
"""
from pathlib import Path

from headrace import Headrace

from test_r_structure import _write, _artifacts, ARTIFACTS


# ---------- 40. (d) artifact placement ----------

def test_artifacts_outside_the_allowed_directories(tmp_path):
    """The default suffixes (case-insensitive) and .Rhistory; data/ and output/ allowed; a source and another file
    are none; .gitignore'd files and directories are not reported, also when the caller passes no index (the rule
    reads .gitignore whatever scan.gitignore says). Mutant: case-sensitive suffixes, .Rhistory left out, or
    .gitignore not read"""
    files = {"data/a.rds": "", "output/p.png": "", "r_objects/x.rds": "", ".Rhistory": "", "notes.txt": "",
             "R/a.R": "", "results.CSV": "", "cache/y.rds": "", "report.html": "", "figs/plot.PDF": "",
             ".gitignore": "cache/\n*.html\n"}
    root = _write(tmp_path, files)
    message = "artifact '{}' lies outside the allowed directories (data/**, output/**)"
    assert _artifacts(root, ARTIFACTS) == [
        (".Rhistory", "warning", message.format(".Rhistory")),
        ("figs/plot.PDF", "warning", message.format("figs/plot.PDF")),
        ("r_objects/x.rds", "warning", message.format("r_objects/x.rds")),
        ("results.CSV", "warning", message.format("results.CSV"))]


def test_configured_suffixes_and_absent_settings(tmp_path):
    """suffixes replaces the default list; no artifacts key, or no r section, checks nothing. Mutant: the default
    list kept beside the configured one, or a default allowed list"""
    root = _write(tmp_path, {"a.xlsx": "", "b.rds": ""})
    rules = "r:\n  artifacts: {allowed: ['data/**'], suffixes: ['.xlsx']}\n"
    assert [item[0] for item in _artifacts(root, rules)] == ["a.xlsx"]
    assert _artifacts(root, "r:\n  top_level: []\n") == []
    assert _artifacts(root, "") == []


def test_the_artifact_rule_at_write_time(tmp_path):
    """check_new_code of a non-source path applies the path rule when r is in the set and artifacts is configured.
    Mutant: the write-time rule missing, or applied without r"""
    root = _write(tmp_path, {".headrace/rules.yaml": ARTIFACTS, "run.R": "x <- 1\n", ".gitignore": "cache/\n"})
    guard = Headrace(str(root), language="r")
    assert guard.check_new_code("cache/deep/z.rds", "").violations == []
    _write(root, {".headrace/rules.yaml": ARTIFACTS + "scan:\n  gitignore: false\n"})
    assert Headrace(str(root), language="r").check_new_code("cache/deep/z.rds", "").violations == []
    result = guard.check_new_code("r_objects/y.rds", "")
    assert [(v.type, v.message) for v in result.violations] == [
        ("artifact_placement", "artifact 'r_objects/y.rds' lies outside the allowed directories (data/**, output/**)")]
    assert guard.check_new_code("data/y.rds", "").violations == []
    assert Headrace(str(root), language="python").check_new_code("r_objects/y.rds", "").violations == []


# ---------- 41. project findings ----------

def _project(root: Path, rules: str, gitignore=None):
    import yaml
    from headrace.checkers.r_structure import project_findings
    guard = Headrace(str(root), language="r")
    config = yaml.safe_load(rules) if rules else {}
    return [(v.file, v.line, v.severity, v.message) for v in project_findings(guard.project_map, config, root,
                                                                                gitignore)]


def test_the_renv_lock_requirement(tmp_path):
    """Mutant: the requirement ignored, or a renv.lock below the root counted"""
    rules = "r:\n  require: {renv_lock: true}\n"
    root = _write(tmp_path, {"run.R": "x <- 1\n", "sub/renv.lock": "{}"})
    assert _project(root, rules) == [
        ("renv.lock", 0, "error", "the project has no renv.lock at its root; record the package versions with "
                                  "renv::init() and renv::snapshot()")]
    assert _project(_write(tmp_path / "ok", {"run.R": "x <- 1\n", "renv.lock": "{}"}), rules) == []


def test_the_gitignored_requirement(tmp_path):
    """A probe file inside each listed directory must be ignored, so output/* and /output both count; read whatever
    scan.gitignore says. Mutant: the directory itself probed (output/* would fail), or no .gitignore read"""
    rules = "r:\n  require: {gitignored: ['output/']}\n"
    for name, text in (("star", "output/*\n"), ("anchored", "/output\n")):
        assert _project(_write(tmp_path / name, {"run.R": "", ".gitignore": text}), rules) == [], name
    assert _project(_write(tmp_path / "none", {"run.R": ""}), rules) == [
        (".gitignore", 0, "error", "output/ is not ignored by .gitignore; add it, so that generated outputs stay out "
                                   "of the repository")]


def test_entry_points(tmp_path):
    """Only the entry points may source() files (tests aside), a finding of each file's own check (decisions
    Addendum 17); each listed entry point must exist, a project finding. Mutant: the entry points' own sources
    reported, or a missing entry point not"""
    rules = "r:\n  entry_points: ['run.R', 'main.R']\n"
    files = {"run.R": "source('R/a.R')\n", "R/a.R": "x <- 1\nsource('R/b.R')\n", "R/b.R": "y <- 2\n",
             "tests/testthat/test-a.R": "source('helpers.R')\n", ".headrace/rules.yaml": rules}
    root = _write(tmp_path, files)
    assert _project(root, rules) == [("main.R", 0, "error", "entry point main.R does not exist")]
    guard = Headrace(str(root), language="r")
    found = [(v.file, v.line, v.severity, v.message) for rel in sorted(files) if rel.endswith(".R")
             for v in guard.check_file(rel).violations if v.type == "script_structure"]
    assert found == [("R/a.R", 2, "error", "only run.R and main.R may source() files; call functions instead")]


def test_no_section_and_no_requirement_find_nothing(tmp_path):
    """Mutant: a default requirement"""
    root = _write(tmp_path, {"run.R": "source('a.R')\n", "a.R": "source('b.R')\n", "b.R": ""})
    assert _project(root, "") == [] and _project(root, "r:\n  top_level: []\n") == []
