"""Rework R3 of the R checks (decisions Addendum 15): each behaviour test was written first and seen failing on
51318d31.

Each docstring names the ruling and the mutant the test catches.
"""
from pathlib import Path

from headrace import Headrace
from headrace.checkers.coverage_rules import NO_TEST_FILE_READING_MESSAGE
from headrace.language_checks import TEST_FILE_READS

PACKAGE = {"DESCRIPTION": "Package: app\n", "NAMESPACE": "", "R/plot.R": "draw <- function() 1\n"}
MISSING = "no test file named after this file was found (the check goes by file name)"
# An R file's finding says what the check reads of its code (language_checks.TEST_FILE_READS)
R_MISSING = NO_TEST_FILE_READING_MESSAGE.format(words=TEST_FILE_READS["r"])


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _coverage(root: Path, rel: str):
    result = Headrace(str(root)).check_file(str(root / rel))
    return [v.message for v in result.violations if v.type == "test_presence"]


# ---------- Addendum 15 (1): the test-file check is off by default for R ----------

def test_the_test_file_check_is_off_by_default_for_r(tmp_path):
    """Addendum 15 (1): an R package with an unpaired R/ file and no test_presence key reports nothing. Mutant: the
    R files checked by the default of the other languages"""
    root = _write(tmp_path, PACKAGE)
    assert _coverage(root, "R/plot.R") == []


def test_turning_the_test_file_check_on_brings_the_finding_back(tmp_path):
    """Addendum 15 (1): test_presence.enabled true checks the R files with the pairing rules of Addendum 10.
    Mutant: the R files never checked"""
    root = _write(tmp_path, {**PACKAGE, ".headrace/rules.yaml": "test_presence:\n  enabled: true\n"})
    assert _coverage(root, "R/plot.R") == [R_MISSING]


def test_the_other_languages_keep_the_check_on_by_default(tmp_path):
    """Addendum 15 (1), R files only: in an R-primary project an unpaired JS file is still reported and an unpaired R
    file is not, and a key without enabled (severity alone) leaves the R files unchecked; a Python project keeps the
    check on. Mutant: the check off for every file of an R project (the default by primary language)"""
    python = _write(tmp_path / "py", {"setup.py": "", "app/build.py": "def build():\n    return 1\n"})
    assert _coverage(python, "app/build.py") == [MISSING]
    root = _write(tmp_path / "r", {**PACKAGE, "srcjs/app.js": "function main() { return 1 }\n",
                                   ".headrace/rules.yaml": "test_presence:\n  severity: warning\n"})
    assert Headrace(str(root)).languages[0] == "r"
    assert _coverage(root, "R/plot.R") == []
    assert _coverage(root, "srcjs/app.js") == [MISSING]


def test_the_r_templates_leave_the_test_file_check_off():
    """Addendum 15 (1): the four R templates write no test_presence key, so their projects keep the R default.
    Mutant: a template that turns the check on"""
    from headrace.rule_ui import RuleUI
    templates = [template for template in RuleUI.TEMPLATES if template.name.startswith("r_")]
    assert sorted(template.name for template in templates) == ["r_package", "r_pipeline", "r_standard", "r_targets"]
    assert [template.name for template in templates if "test_presence" in template.config] == []


def test_the_documents_say_when_to_turn_the_r_test_file_check_on():
    """Addendum 15 (1): CONFIG section 6, the GUIDE's R paragraph and the CHANGELOG say when to turn the check on,
    in positive words. Mutant: a document left with the earlier default"""
    root = Path(__file__).resolve().parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    changelog = (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    advice = "turn on `test_presence` when your testthat files pair with the source files by name"
    section6 = config[config.index("## 6. Test-file check"):config.index("## 7. Risk score")]
    assert advice in section6
    assert "| `enabled` | Boolean | `true` (`false` for R files) |" in section6
    assert "R files are checked when `enabled` is `true`" in section6
    paragraph = next(line for line in readme.splitlines() if line.startswith("R is a language family of its own"))
    assert "The test-file check reads R files when `test_presence.enabled` is `true` in the rules file: " + advice + \
           "." in paragraph
    assert "- R test-file check (for R files, on with `test_coverage: {enabled: true}`; " \
           "turn it on when your testthat files pair with the source files by name)" in changelog  # the history (q32)


# ---------- Round 2 G12: the CHANGELOG lines of the R1-Q changes ----------

def _changelog_entry(opening: str) -> str:
    text = (Path(__file__).resolve().parents[1] / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    start = text.index("\n- " + opening) + 1
    return text[start:text.index("\n", start)]


def test_the_changelog_names_the_r1q_changes():
    """Round 2 G12: the directory-mode entry names the files the project and artifact findings leave out, the
    exemption rules check counts, and Headrace.left_out; the MCP instructions entry names the r line; the R support
    entry names the warning of a renv.lock that is not JSON; the templates entry names the header rows. Each named
    method and message exists in the code. Mutant: a clause left out"""
    import inspect
    from headrace import Headrace
    from headrace import cli_init, r_manifests
    directory = _changelog_entry("`headrace check <dir>` and `headrace report` list the R project findings")
    assert ("in directory mode they leave out the files outside `scope`, ignored by `.gitignore`, exempt, or matched "
            "by the enforcement `ignore_patterns`, as `check <file>` does (the `renv.lock` and `.gitignore` "
            "requirements aside), and `headrace rules check` counts an exemption that matches an artifact as in effect; "
            "the new `Headrace.left_out(file_path)` makes that decision") in directory
    assert callable(Headrace.left_out)
    instructions = _changelog_entry("MCP server instructions:")
    assert ("and, for an R project, a line on its `r` section (`R structure (r section): ...`) naming the checks it "
            "turns on)") in instructions
    assert "R structure (r section): " in inspect.getsource(__import__("headrace.mcp_r_line").mcp_r_line)
    support = _changelog_entry("R support, the family and its resolution")
    assert "a `renv.lock` that is not valid JSON gives the warning `<path> is not valid JSON; its packages are not " \
           "known` and declares no package" in support
    assert "is not valid JSON; its packages are not known" in inspect.getsource(r_manifests)
    templates = _changelog_entry("R rule templates and `headrace init --template NAME`")
    assert ("with a header line naming the template and, when the rules hold them, rows for the `r` section and the "
            "R `variables` naming key") in templates
    assert "variables (R)" in cli_init._NAMING_ROW_R and "the R structure checks" in cli_init.R_HEADER_ROW


# ---------- Round 2 G15: sink(NULL) and sink(file = NULL) close a diversion ----------

def test_a_sink_of_null_closes_a_diversion(tmp_path):
    """Round 2 G15 (Addendum 9's reason): sink(NULL), sink(file = NULL) and a sink() without a file argument
    (type = 'message') end the last diversion and write nothing, as the bare sink() does; a file argument still
    writes, by name or by position. Mutant: only the argument-less call exempt (path is None and no argument)"""
    rules = "r:\n  side_effects:\n    - {paths: ['R/**'], scope: anywhere}\n"
    code = "sink()\nsink('log.txt')\nsink(file = NULL)\nsink(NULL)\nsink( NULL )\nsink(file = 'b.txt')\n" \
           "sink(NULL, type = 'message')\nsink(type = 'message')\nsink(con, append = TRUE)\n"
    root = _write(tmp_path, {".headrace/rules.yaml": rules, "R/s.R": code})
    result = Headrace(str(root), language="r").check_file(str(root / "R" / "s.R"))
    assert [v.line for v in result.violations if v.type == "side_effect"] == [2, 6, 9]
    config = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert "`sink()` with a file other than `NULL`, `ggsave()`)" in config
    assert "a `sink()` without a file (`sink()`, `sink(NULL)`, `sink(file = NULL)`), which ends a diversion" in \
        _changelog_entry("R side effects and project requirements:")


# ---------- Round 2 G14: the S3 pairing needs a known generic (Addendum 13 (5)) ----------

ON = {".headrace/rules.yaml": "test_presence:\n  enabled: true\n"}


def test_the_s3_pairing_needs_a_known_generic(tmp_path):
    """Round 2 G14: a file is tested by a generic's test file only when each of its functions is a method of a known
    generic, the one the naming check reads: a project generic by kind in another file (describe), a generic of the
    NAMESPACE S3method() entries (fmt), base R's (print), or one of a declared package (dplyr's filter). my.helper and
    is.widget name no generic, so test-my.R and test-is.R test nothing. Mutant: every dotted prefix a generic"""
    files = {**ON, "DESCRIPTION": "Package: app\nImports: dplyr\n", "NAMESPACE": "S3method(fmt, thing)\n",
             "R/generics.R": "describe <- function(x, ...) UseMethod('describe')\n",
             "R/tbl.R": "describe.tbl <- function(x, ...) 1\n", "R/thing.R": "fmt.thing <- function(x) x\n",
             "R/shape.R": "print.shape <- function(x, ...) 1\n", "R/ts.R": "filter.ts <- function(.data, ...) 1\n",
             "R/helpers.R": "my.helper <- function(x) x\nmy.other <- function(x) x\n",
             "R/predicates.R": "is.widget <- function(x) TRUE\n",
             **{f"tests/testthat/test-{stem}.R": "x <- 1\n" for stem in
                ("generics", "describe", "fmt", "print", "filter", "my", "is")}}
    root = _write(tmp_path, files)
    guard = Headrace(str(root))
    guard.scan_project()
    found = {rel: [v.message for v in guard.check_file(str(root / rel)).violations if v.type == "test_presence"]
             for rel in ("R/tbl.R", "R/thing.R", "R/shape.R", "R/ts.R", "R/helpers.R", "R/predicates.R")}
    assert found == {"R/tbl.R": [], "R/thing.R": [], "R/shape.R": [], "R/ts.R": [],
                     "R/helpers.R": [R_MISSING], "R/predicates.R": [R_MISSING]}
    config = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert "where a generic is one the naming check reads (section 3)" in config
    assert "`R/ts.R` by `test-filter.R`), the generics the naming check reads," in \
        _changelog_entry("R test files: a test file of")


# ---------- Round 2 G16, G17: the r line of the MCP instructions names every check the section turns on ----------

def test_the_r_line_names_the_checks_an_r_section_turns_on(tmp_path):
    """Round 2 G16 (Addendum 11 D5): an r section that turns on only implicit_globals, targets_file, top_level,
    side_effects and numbered_files still gets its line, naming each; the GUIDE's instructions paragraph names the
    line. Mutant: the line written only for read_only, entry_points, artifacts and require"""
    from headrace.mcp_server import server_instructions
    rules = ("r:\n  implicit_globals: {enabled: true}\n  targets_file: true\n"
             "  top_level: [{paths: ['R/**'], max_ratio: 0}]\n  side_effects: [{paths: ['R/**'], scope: anywhere}]\n"
             "  numbered_files: ['scripts/**']\n")
    root = _write(tmp_path, {".headrace/rules.yaml": rules, "renv.lock": "{}\n", "run.R": "x <- 1\n"})
    text = server_instructions(Headrace(str(root)))
    line = next(line for line in text.splitlines() if line.startswith("R structure (r section):"))
    assert line == ("R structure (r section): top-level code limited in 'R/**'; _targets.R holds target definitions "
                    "only; implicit globals reported; side effects reported in 'R/**'; numbered file names reported in "
                    "'scripts/**'.")
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "for an R project whose rules hold an `r` section, a line naming the checks it turns on " \
           "(`R structure (r section): ...`)" in readme


# ---------- Round 2 G20: the GUIDE names the pkg:::name rule ----------

def test_the_readme_names_the_triple_colon_rule():
    """Round 2 G20 (Addendum 12 low): pkg:::name links to the defining file whether or not pkg exports name, and is
    a recorded package form; the R paragraph and the Known-limitations item say so, as r_packages.package_targets
    does. Mutant: the GUIDE without the ::: rule"""
    import inspect
    from headrace import r_packages
    assert "pkg:::member whether exported or not" in inspect.getsource(r_packages)
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    paragraph = next(line for line in readme.splitlines() if line.startswith("R is a language family of its own"))
    assert "when its `NAMESPACE` exports `name` (`pkg:::name` whether exported or not)" in paragraph
    item = next(line for line in readme.splitlines() if "**R recognition is approximate**" in line)
    assert "`loadNamespace()`, `pkg::name`, and `pkg:::name`, so" in item


# ---------- Round 2 G22: the TESTING sentence on the R timing tests ----------

def test_the_testing_doc_names_what_each_r_timing_test_times():
    """Round 2 G22: the bracket-text clause covers tests/test_r_timing.py and tests/test_r_structure.py, and the
    rework timing tests time synthetic projects of 300 to 8,000 files (rework1: 300 to 2,400 files; rework2: 2,000 and
    8,000 paths). Mutant: one clause for all four files"""
    root = Path(__file__).resolve().parents[1]
    testing = (root / "docs" / "TESTING.md").read_text(encoding="utf-8")
    assert ("The timing tests of `tests/test_r_timing.py`, `tests/test_r_rework1_timing.py`, "
            "`tests/test_r_rework2_timing.py`, and `tests/test_r_structure.py` follow the rule above: those of "
            "`tests/test_r_timing.py` and `tests/test_r_structure.py` read synthetic text with at most 10,000 brackets, "
            "without recursion, and the two rework files time synthetic projects of 300 to 8,000 files.") in testing
    rework1 = (root / "tests" / "test_r_rework1_timing.py").read_text(encoding="utf-8")
    rework2 = (root / "tests" / "test_r_rework2_timing.py").read_text(encoding="utf-8")
    assert '_best(tmp_path, 300, "naming")' in rework1 and "best(2400)" in rework1
    assert "2,000 files took" in rework2 and "8,000 took" in rework2


# ---------- Round 2 G23: CONTRIBUTING names the new R modules ----------

def test_contributing_names_the_new_r_modules():
    """Round 2 G23: the R sentence of CONTRIBUTING's language section names every module the R milestone added below
    src/headrace, each of which exists. Mutant: a module left out (checkers/r_targets.py, checkers/coverage_r.py,
    cli_init.py, mcp_sections.py, source_walk_r.py before this round)"""
    root = Path(__file__).resolve().parents[1]
    contributing = (root / "docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")
    paragraph = next(line for line in contributing.splitlines() if line.startswith("Extensions are defined once"))
    modules = ["checkers/coverage_r.py", "checkers/dangerous_calls/r.py", "checkers/naming_r.py",
               "checkers/r_globals.py", "checkers/r_structure.py", "checkers/r_targets.py", "cli_init.py",
               "config_r.py", "masking_r.py", "mcp_sections.py", "r_calls.py", "r_frames.py", "r_manifests.py",
               "r_names.py", "r_packages.py", "r_reader.py", "r_records.py", "r_resolve.py", "r_symbols.py",
               "rule_templates_r.py", "scan_entries/r.py", "source_walk_r.py"]
    assert [module for module in modules if f"`{module}`" not in paragraph] == []
    assert all((root / "src" / "headrace" / module).is_file() for module in modules)


# ---------- Round 2 G24: Headrace.left_out, each of its four reasons ----------

def test_left_out_names_each_reason_a_file_is_not_checked(tmp_path):
    """Round 2 G24 (Addendum 11 D1): Headrace.left_out is true for a file outside scope, one .gitignore ignores, an
    exempt one and one the enforcement ignore_patterns match, and false for a checked file. Mutants: the
    _should_ignore term dropped (ignore_patterns), or _not_checked dropped (scope, .gitignore, exemptions)"""
    import json
    rules = ("scope: ['R/**', 'scripts/**', 'out/**', 'legacy/**', 'gen/**']\n"
             "exemptions:\n  - {pattern: 'legacy/**', reason: 'kept as delivered'}\n")
    files = {".headrace/rules.yaml": rules, ".gitignore": "out/\n", "renv.lock": "{}\n",
             ".headrace/enforcement.json": json.dumps({"enforcement": {"ignore_patterns": ["gen/**"]}}),
             "R/a.R": "f <- function() 1\n", "scripts/b.R": "x <- 1\n", "other/c.R": "x <- 1\n",
             "out/d.R": "x <- 1\n", "legacy/e.R": "x <- 1\n", "gen/g.R": "x <- 1\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert {rel: guard.left_out(rel) for rel in ("R/a.R", "scripts/b.R", "other/c.R", "out/d.R", "legacy/e.R",
                                                 "gen/g.R")} == {
        "R/a.R": False, "scripts/b.R": False, "other/c.R": True, "out/d.R": True, "legacy/e.R": True,
        "gen/g.R": True}


def test_an_artifact_in_a_gitignored_directory_is_not_reported(tmp_path, monkeypatch, capsys):
    """Round 2 G24 (Addendum 11 D1): check <dir> leaves out an artifact below a directory .gitignore ignores, and
    keeps one elsewhere. Two guards hold it, the walk of artifact_findings and Headrace.left_out; the mutant drops both
    (gitignore=None in the walk, and the _not_checked term of left_out), and either alone survives"""
    import json
    import sys
    from headrace.cli import main
    rules = "r:\n  artifacts: {allowed: ['output/**']}\n"
    files = {".headrace/rules.yaml": rules, ".gitignore": "cache/\n", "renv.lock": "{}\n", "run.R": "x <- 1\n",
             "cache/d.rds": "rds\n", "results.rds": "rds\n"}
    root = _write(tmp_path, files)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", str(root), "--format", "json"])
    main()
    data = json.loads(capsys.readouterr().out)
    placed = {v["file"] for v in data["violations"] if v["type"] == "artifact_placement"}
    assert placed == {"results.rds"}
