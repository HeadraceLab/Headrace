"""The user-facing surface of the R milestone (design sections 10 and 14, tests 45-50, cluster D): the r section in
rules check, init --template, the four R templates, generate_rules(template) through MCP and the Python API, project
and artifact findings in check <dir> and report, and the write-time gates (pre_flight_check, safe_write).

Each docstring names the mutants run against the implementation (each killed, then restored byte for byte). Tests
46-48 are in tests/test_r_surface_templates.py.
"""
from pathlib import Path

import pytest

from headrace.cli_commands import RULES_TOP_LEVEL_KEYS

from _r_surface import _write, _findings, _generated


# ---------- 45. the r section in rules check ----------

def test_r_is_a_known_top_level_key(tmp_path):
    """A valid r section is read without any warning or error. Mutant: r left out of RULES_TOP_LEVEL_KEYS (the lint
    warns "unknown top-level key 'r'")"""
    assert "r" in RULES_TOP_LEVEL_KEYS
    root = _write(tmp_path, {"run.R": "x <- 1\n", ".headrace/rules.yaml": (
        "r:\n  top_level: [{paths: ['R/**'], max_ratio: 0.0}]\n  entry_points: [run.R]\n")})
    findings = _findings(root)
    assert not [f for f in findings if f[0] != "info"], findings


def test_rules_check_reports_an_invalid_r_key_once(tmp_path):
    """An unknown key and a wrong value of the r section are each reported once, as the normalizer warns them, the
    unknown key as a warning (decisions Addendum 11, D8) and the wrong value as the refusal of the rules file, an error
    (design K1, line A1); the top-level key itself is not reported. Mutants: r left out of
    RULES_TOP_LEVEL_KEYS (a third finding); the r keys also linted as a mapping section (each unknown key reported
    twice)"""
    root = _write(tmp_path, {"run.R": "x <- 1\n", ".headrace/rules.yaml": (
        "r:\n  entry_point: [run.R]\n  targets_file: maybe\n")})
    findings = [f for f in _findings(root) if f[0] != "info"]
    assert sorted(findings) == [
        # a wrong r value is a refusal (design K1, line A1), where it was turned off
        ("error", "rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.yaml "
                  "(r.targets_file at line 3 is 'maybe'; a right value is true or false)"),
        ("warning", "rules file .headrace/rules.yaml: r.entry_point is not a key of the r section, ignored"),
    ], findings


# ---------- 49. project and artifact findings in check <dir> and report; the write-time artifact rule ----------

R_TYPES = ("script_structure", "implicit_global", "side_effect", "artifact_placement")

FIXTURES = {
    "r_package": {
        "conforming": {
            "DESCRIPTION": "Package: tidy\nVersion: 0.1\n",
            "R/add.R": "add_one <- function(x) {\n  x + 1\n}\n",
            "tests/testthat/test-add.R": "test_that('adds', expect_equal(add_one(1), 2))\n",
            "data/example.csv": "x\n1\n",
        },
        "broken": {
            "DESCRIPTION": "Package: tidy\nVersion: 0.1\n",
            "R/add.R": "add_one <- function(x) {\n  x + 1\n}\nmessage('loaded')\nwrite.csv(mtcars, 'cars.csv')\n",
            "tests/testthat/test-add.R": "test_that('adds', expect_equal(add_one(1), 2))\n",
            "cars.csv": "x\n1\n",
        },
        "expected": {("script_structure", "R/add.R"), ("side_effect", "R/add.R"), ("artifact_placement", "cars.csv")},
    },
    "r_targets": {
        # the file-target idiom (H6): a function under R/ that writes a file and returns its path, a format = "file"
        # target
        "conforming": {
            "renv.lock": "{}\n",
            "_targets.R": ("library(targets)\ntar_source()\nlist(\n  tar_target(raw_file, 'data/raw.csv', format = 'file'),\n"
                           "  tar_target(summary_file, write_summary(raw_file), format = 'file')\n)\n"),
            "R/functions.R": ("write_summary <- function(path) {\n  out <- 'output/summary.csv'\n"
                              "  write.csv(read.csv(path), out)\n  out\n}\n"),
            "data/raw.csv": "x\n1\n",
        },
        "broken": {
            "_targets.R": ("library(targets)\ntar_source()\nprint('start')\n"
                           "list(\n  tar_target(summary_file, write_summary('data/raw.csv'))\n)\n"),
            "R/functions.R": "write_summary <- function(path) {\n  write.csv(read.csv(path), 'output/summary.csv')\n}\n",
            "data/raw.csv": "x\n1\n",
            "plot.png": "png\n",
        },
        "expected": {("script_structure", "renv.lock"), ("script_structure", "_targets.R"),
                     ("side_effect", "R/functions.R"), ("artifact_placement", "plot.png")},
    },
    "r_pipeline": {
        "conforming": {
            "renv.lock": "{}\n",
            ".gitignore": "output/\n",
            "run.R": "source('R/helpers.R')\nsource('scripts/load.R')\n",
            "R/helpers.R": "clean_data <- function(df) {\n  df[!is.na(df$x), , drop = FALSE]\n}\n",
            "scripts/load.R": "raw <- read.csv('data/raw.csv')\nsaveRDS(raw, 'output/raw.rds')\n",
            "data/raw.csv": "x\n1\n",
        },
        "broken": {
            "run.R": "source('scripts/load.R')\n",
            "R/helpers.R": "clean_data <- function(df) {\n  df[!is.na(df$x), , drop = FALSE]\n}\nmessage('helpers')\n",
            "scripts/load.R": "source('R/helpers.R')\nraw <- read.csv('data/raw.csv')\nsaveRDS(raw, 'results.rds')\n",
            "data/raw.csv": "x\n1\n",
            "results.rds": "rds\n",
        },
        "expected": {("script_structure", "renv.lock"), ("script_structure", ".gitignore"),
                     ("script_structure", "scripts/load.R"), ("script_structure", "R/helpers.R"),
                     ("artifact_placement", "results.rds")},
    },
}


def _templated(root: Path, name: str, kind: str) -> Path:
    """The fixture of a template, with the rules init --template writes"""
    import yaml
    _write(root, FIXTURES[name][kind])
    return _write(root, {".headrace/rules.yaml": yaml.safe_dump(_generated(root, name), sort_keys=False)})


def _cli_json(monkeypatch, capsys, *argv):
    import json
    import sys
    from headrace.cli import main
    monkeypatch.setattr(sys, "argv", ["headrace", *argv, "--format", "json"])
    main()
    return json.loads(capsys.readouterr().out)


def _r_findings(violations):
    return {(v["type"], v["file"]) for v in violations if v["type"] in R_TYPES}


@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_check_and_report_on_a_conforming_project_carry_no_r_finding(tmp_path, monkeypatch, capsys, name):
    """A project laid out as its template asks: no project, artifact or per-file R finding (the conforming r_targets
    fixture holds a format = "file" writer). Characterisation of the templates against C's checks"""
    root = _templated(tmp_path, name, "conforming")
    assert _r_findings(_cli_json(monkeypatch, capsys, "check", str(root))["violations"]) == set()
    assert _r_findings(_cli_json(monkeypatch, capsys, "report", str(root))["violations"]) == set()


@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_check_and_report_on_a_broken_project_carry_the_project_and_artifact_findings(tmp_path, monkeypatch,
                                                                                      capsys, name):
    """check <dir> and report list the project findings (checkers.r_structure.project_findings) and the misplaced
    artifacts (artifact_findings) beside the per-file findings, each under its file, a file no check reads (renv.lock,
    .gitignore, an artifact) as a result of its own. Mutants: check without the r findings; report without the
    artifact findings; the helper gated on a language other than r"""
    root = _templated(tmp_path, name, "broken")
    checked = _cli_json(monkeypatch, capsys, "check", str(root))
    assert _r_findings(checked["violations"]) == FIXTURES[name]["expected"]
    files = {entry["file"] for entry in checked["files"]}
    assert {file for _, file in FIXTURES[name]["expected"]} <= files
    reported = _cli_json(monkeypatch, capsys, "report", str(root))
    assert _r_findings(reported["violations"]) == FIXTURES[name]["expected"]
    assert {file for _, file in FIXTURES[name]["expected"]} <= {entry["file"] for entry in reported["files"]}


def test_a_merged_finding_joins_its_files_result_once(tmp_path, monkeypatch, capsys):
    """A project finding on a checked file (a source() outside the entry point) joins that file's result: the file is
    listed once, with its own findings and the project finding. Mutant: a second result for the file"""
    root = _templated(tmp_path, "r_pipeline", "broken")
    checked = _cli_json(monkeypatch, capsys, "check", str(root))
    entries = [entry for entry in checked["files"] if entry["file"] == "scripts/load.R"]
    assert len(entries) == 1 and entries[0]["violations_count"] >= 1


def test_check_of_a_subdirectory_carries_only_the_findings_below_it(tmp_path, monkeypatch, capsys):
    """check R/ shows the findings of files below R/, not renv.lock, .gitignore or a root artifact. Mutant: the
    findings not filtered by the target"""
    root = _templated(tmp_path, "r_pipeline", "broken")
    checked = _cli_json(monkeypatch, capsys, "check", str(root / "R"))
    assert _r_findings(checked["violations"]) == {("script_structure", "R/helpers.R")}


def test_check_text_output_names_a_project_finding(tmp_path, monkeypatch, capsys):
    """The text output lists a project finding with its message (quoted from r_structure). Mutant: the findings added
    to the JSON output only (the directory loop of check without them)"""
    import sys
    from headrace.checkers.r_structure import RENV_MESSAGE
    from headrace.cli import main
    root = _templated(tmp_path, "r_targets", "broken")
    monkeypatch.setattr(sys, "argv", ["headrace", "check", str(root)])
    assert main() == 1
    out = capsys.readouterr().out
    assert "renv.lock" in out and RENV_MESSAGE in out


def test_the_write_time_gates_apply_the_artifact_rule(tmp_path):
    """pre_flight_check and check_new_code go through Headrace.check_new_code, which applies the artifact rule to a
    path no check reads. Characterisation of C's write-time rule through the MCP tools. Mutant: pre_flight_check
    checking the code without the path rule (CoreChecker._r_artifact returning [])"""
    from headrace import Headrace
    from headrace.tools.check_tools import CheckNewCodeTool, PreFlightCheckTool
    root = _templated(tmp_path, "r_pipeline", "conforming")
    guard = Headrace(str(root))
    gate = PreFlightCheckTool().execute(guard, {"file_path": "results/table.csv", "code": "a,b\n"})
    assert [v["type"] for v in gate["violations"]] == ["artifact_placement"]
    allowed = PreFlightCheckTool().execute(guard, {"file_path": "output/table.csv", "code": "a,b\n"})
    assert allowed["violations"] == []
    checked = CheckNewCodeTool().execute(guard, {"file_path": "results/table.csv", "code": "a,b\n"})
    assert [v["type"] for v in checked["violations"]] == ["artifact_placement"]


# ---------- 50. safe_write of an R file ----------

def _enforced(root: Path, extensions=()):
    """The conforming r_pipeline fixture with the enforcement configuration init writes (and the extensions added by
    hand under safe_write.allow_extensions)"""
    import json
    from headrace import Headrace
    from headrace.cli_rules import _init_enforcement_text
    _templated(root, "r_pipeline", "conforming")
    config = json.loads(_init_enforcement_text())
    if extensions:
        config["safe_write"] = {"allow_extensions": list(extensions)}
    _write(root, {".headrace/enforcement.json": json.dumps(config)})
    return Headrace(str(root))


def _safe_write(guard, path: str, content: str):
    from headrace.tools.enforcement_tools import SafeWriteTool
    return SafeWriteTool().execute(guard, {"file_path": path, "content": content})


def _pre_write_types(guard, path: str, content: str):
    from headrace.enforcement import get_enforcement
    return [(v["type"], v["severity"]) for v in get_enforcement(str(guard.project_path), guard=guard)
            .check_before_write(path, content).violations]


def test_safe_write_of_an_r_file_runs_the_r_checks(tmp_path):
    """A write into the read-only data/ from R/ is an error and blocks the write; top-level code and a side effect in
    R/ are warnings that let it through with their risk; a clean function file is written at risk 0.
    Characterisation of the R checks through safe_write (the enforcement layer reads Headrace.check_new_code). Mutants:
    RStructureChecker not run for R files (CoreChecker._run_checkers); the side-effect rule without read_only"""
    root = tmp_path
    guard = _enforced(root)
    blocked = _safe_write(guard, "R/save.R", "save_raw <- function(x) {\n  write.csv(x, 'data/raw.csv')\n}\n")
    assert blocked["action"] == "blocked" and not (root / "R" / "save.R").exists()
    assert ("side_effect", "error") in [(v["type"], v["severity"]) for v in blocked["violations"]]
    loose = "tidy_up <- function(df) {\n  df\n}\nmessage('loaded')\n"
    assert ("script_structure", "warning") in _pre_write_types(guard, "R/tidy.R", loose)
    written = _safe_write(guard, "R/tidy.R", loose)
    assert written["action"] == "written" and written["risk_score"] > 0
    clean = _safe_write(guard, "R/ok.R", "ok_fn <- function(x) {\n  x\n}\n")
    assert clean["action"] == "written" and clean["risk_score"] == 0


def test_safe_write_applies_the_artifact_rule_to_an_allowed_extension(tmp_path):
    """With .csv added under safe_write.allow_extensions, a .csv outside r.artifacts.allowed gets the artifact
    finding at write time and one inside does not. Characterisation of C's write-time rule through safe_write.
    Mutant: CoreChecker._r_artifact returning []"""
    guard = _enforced(tmp_path, [".csv"])
    assert _pre_write_types(guard, "results/table.csv", "a,b\n") == [("artifact_placement", "warning")]
    assert _pre_write_types(guard, "data/table.csv", "a,b\n") == []
    written = _safe_write(guard, "results/table.csv", "a,b\n")
    assert written["action"] == "written" and written["risk_score"] > 0
