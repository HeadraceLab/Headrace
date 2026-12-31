"""The normalized r section (config_normalize._normalize_r and config_r; design section 10, M14; test 43 of
section 14, cluster C) and the skip notes and labels of R files (test 44).

The normalized shape is the contract cluster D writes the templates against: every key present, a wrong value
warned once and turned off (its default), an unknown key warned and dropped, a section that is no mapping warned
and dropped (nothing is checked). Each docstring names the mutant the test catches.
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.config import ConfigManager
from headrace.config_r import R_DEFAULTS


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _normalized(section):
    from headrace.config_normalize import _ConfigNormalize
    warnings = []
    return _ConfigNormalize._normalize_r(section, warnings.append), warnings


FULL = {
    "top_level": [{"paths": ["R/**"], "max_ratio": 0.0, "min_statements": 1},
                  {"paths": "scripts/**", "max_ratio": 0.9, "min_statements": 30}],
    "targets_file": True,
    "implicit_globals": {"enabled": True, "severity": "info", "nse_functions": ["my_verb"]},
    "side_effects": [{"paths": ["R/**"], "scope": "anywhere"},
                     {"paths": ["scripts/**"], "scope": "top_level", "calls": ["log_event"]}],
    "file_targets": True,
    "closure_writes": False,
    "read_only": ["data/**"],
    "artifacts": {"allowed": ["data/**", "output/**"]},
    "numbered_files": ["R/**"],
    "entry_points": ["run.R"],
    "require": {"renv_lock": True, "gitignored": ["output/"]},
}


# ---------- 43. _normalize_r ----------

def test_the_defaults_turn_every_check_off():
    """The contract's shape. Mutant: a check on by default"""
    assert R_DEFAULTS == {
        "top_level": [], "targets_file": False,
        "implicit_globals": {"enabled": False, "severity": "warning", "nse_functions": []},
        "side_effects": [], "file_targets": False, "closure_writes": False, "read_only": [], "artifacts": None,
        "numbered_files": [], "entry_points": [], "require": {"renv_lock": False, "gitignored": []}}
    assert _normalized({}) == (R_DEFAULTS, [])


def test_a_valid_section_is_kept_with_every_key_filled():
    """A string of paths becomes a list; min_statements defaults to 1, scope to anywhere, calls to None, suffixes
    to None. Mutant: a valid value dropped, or a default missing"""
    normalized, warnings = _normalized(FULL)
    assert warnings == []
    assert normalized["top_level"] == [{"paths": ["R/**"], "max_ratio": 0.0, "min_statements": 1},
                                       {"paths": ["scripts/**"], "max_ratio": 0.9, "min_statements": 30}]
    assert normalized["side_effects"] == [{"paths": ["R/**"], "scope": "anywhere", "calls": None},
                                          {"paths": ["scripts/**"], "scope": "top_level", "calls": ["log_event"]}]
    assert normalized["artifacts"] == {"allowed": ["data/**", "output/**"], "suffixes": None}
    assert {key: normalized[key] for key in ("implicit_globals", "require", "read_only", "entry_points")} == {
        key: FULL[key] for key in ("implicit_globals", "require", "read_only", "entry_points")}
    assert _normalized({"top_level": [{"paths": ["R/**"], "max_ratio": 0}]})[0]["top_level"] == [
        {"paths": ["R/**"], "max_ratio": 0.0, "min_statements": 1}]


@pytest.mark.parametrize("key,value,message", [
    ("top_level", [{"paths": ["R/**"], "max_ratio": 2}],
     "r.top_level should be a list of {paths, max_ratio (0 to 1), min_statements}, turning it off"),
    ("top_level", "R/**", "r.top_level should be a list of {paths, max_ratio (0 to 1), min_statements}, turning it off"),
    ("targets_file", "yes", "r.targets_file should be true or false, turning it off"),
    ("implicit_globals", {"enabled": True, "severity": "loud"},
     "r.implicit_globals should be a mapping of enabled (true or false), severity (error / warning / info) and "
     "nse_functions (a list of names), turning it off"),
    ("side_effects", [{"paths": ["R/**"], "scope": "always"}],
     "r.side_effects should be a list of {paths, scope (top_level or anywhere), calls}, turning it off"),
    ("read_only", [1], "r.read_only should be a list of globs, turning it off"),
    ("artifacts", ["data/**"], "r.artifacts should be a mapping of allowed (a list of globs) and suffixes, turning "
                               "it off"),
    ("require", {"renv_lock": "yes"}, "r.require should be a mapping of renv_lock (true or false) and gitignored "
                                      "(a list of directories), turning it off"),
])
def test_a_wrong_value_warns_once_and_turns_the_key_off(key, value, message):
    """Mutant: the wrong value kept, the warning missing or repeated"""
    normalized, warnings = _normalized({key: value})
    assert normalized == R_DEFAULTS and warnings == [message]


def test_an_unknown_key_and_a_section_that_is_no_mapping(tmp_path):
    """Mutant: an unknown key kept silently, or a list read as a section"""
    normalized, warnings = _normalized({"top_levels": [], "targets_file": True})
    assert normalized == dict(R_DEFAULTS, targets_file=True)
    assert warnings == ["r.top_levels is not a key of the r section, ignored"]
    root = _write(tmp_path, {".headrace/rules.yaml": "r: [top_level]\n"})
    manager = ConfigManager(root, language="r")
    assert "r" not in manager.config


def test_the_rules_file_section_is_normalized(tmp_path):
    """Through ConfigManager: a string read_only is a list of one, a null section counts as not written (a wrong
    targets_file, which fell back to its default here, is a refusal now: design K1, line A1). Mutant: _normalize_r not
    called"""
    root = _write(tmp_path, {".headrace/rules.yaml": "r:\n  read_only: data/**\n"})
    config = ConfigManager(root, language="r").config
    assert config["r"] == dict(R_DEFAULTS, read_only=["data/**"])
    root = _write(tmp_path / "null", {".headrace/rules.yaml": "r: null\n"})
    assert "r" not in ConfigManager(root, language="r").config


# ---------- 44. skip notes and labels ----------

def test_the_r_label_and_the_outside_project_note():
    """Mutant: the note or the label missing"""
    from headrace.core import FILE_OUTSIDE_PROJECT_NOTES, FUNCTION_LENGTH_LABELS
    from headrace.skip_notes import R_FILE_OUTSIDE_R_PROJECT
    assert FUNCTION_LENGTH_LABELS["r"] == "R"
    assert FILE_OUTSIDE_PROJECT_NOTES["r"] == R_FILE_OUTSIDE_R_PROJECT == (
        "all checks (the project language is {language}; set --language r to check R files)")


def test_an_r_script_in_another_project_says_so_and_a_document_says_where_it_is_checked(tmp_path):
    """A .R or .r file of a project without R gets the note; an .Rmd or .qmd (Quarto and R Markdown are written
    for Python too) does not get the script's note, and since D8.6 (2026-11-12) says that it is checked as R only in
    an R project. Mutant: the documents given the script's note, or the scripts not noted"""
    root = _write(tmp_path, {"a.py": "x = 1\n", "plot.R": "x <- 1\n", "old.r": "x <- 1\n", "notes.qmd": "# x\n",
                             "report.Rmd": "# x\n"})
    guard = Headrace(str(root), language="python")
    note = "all checks (the project language is python; set --language r to check R files)"
    for rel in ("plot.R", "old.r"):
        assert guard.check_file(str(root / rel)).skipped_checks == [note], rel
    for rel, extension in (("notes.qmd", ".qmd"), ("report.Rmd", ".Rmd")):
        assert guard.check_file(str(root / rel)).skipped_checks == [
            f"all checks (a {extension} file is checked as R only in an R project)"], rel


SCRIPT = "f <- function(x) {\n  x\n}\n"


@pytest.mark.parametrize("rel,code", [("R/a.R", SCRIPT), ("vignettes/a.Rmd", "```{r}\n" + SCRIPT + "```\n")])
def test_skipped_checks_of_an_r_file_list_no_tree_sitter_note(tmp_path, rel, code):
    """R lengths come from Headrace's own reader (decision 6): with or without the tree-sitter extra, skipped_checks
    (what safe_write reports) lists no function length note, and agrees with check_file. Mutant: tree-sitter asked
    for R, which has no grammar"""
    root = _write(tmp_path, {"DESCRIPTION": "Package: app\n", rel: code, ".headrace/rules.yaml":
                             "layers:\n  - {name: core, pattern: 'R/**, vignettes/**'}\n"})
    guard = Headrace(str(root), language="r")
    notes = guard._checker.skipped_checks(rel, code)
    assert notes == guard.check_file(str(root / rel)).skipped_checks
    assert not [note for note in notes if note.startswith("function length")]
    assert not [note for note in notes if "(not checked for r)" in note]


def test_a_generated_r_file_lists_the_generated_notes(tmp_path):
    """Mutant: generated R files not recognized by the core checker"""
    code = "# Generated by roxygen2: do not edit by hand\nf <- function() 1\n"
    root = _write(tmp_path, {"DESCRIPTION": "Package: app\n", "R/RcppExports.R": code})
    result = Headrace(str(root), language="r").check_file(str(root / "R" / "RcppExports.R"))
    assert "naming (generated file)" in result.skipped_checks
    assert "function length (generated file)" in result.skipped_checks
