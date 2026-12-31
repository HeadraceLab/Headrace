"""The user-facing surface of the R milestone, continued (design section 10, tests 46-48, cluster D): init
--template, the four R templates, and generate_rules(template) through MCP and the Python API.

Each docstring names the mutants run against the implementation (each killed, then restored byte for byte). Split
out of tests/test_r_surface.py.
"""
from pathlib import Path

import pytest

from _r_surface import _write, _findings, _generated
from _size_block import without_fallback  # the fallback init says (design D)


# ---------- 46. init --template ----------

def _init(monkeypatch, *argv):
    import sys
    from headrace.cli import main
    monkeypatch.setattr(sys, "argv", ["headrace", "init", *argv])
    return main()


def _rules_file(root: Path):
    import yaml
    from headrace.config import RulesYamlLoader
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    return text, yaml.load(text, Loader=RulesYamlLoader)


def test_init_parser_takes_a_template():
    """Mutants: the option missing; a default template"""
    from headrace.cli import create_parser
    assert create_parser().parse_args(["init"]).template is None
    args = create_parser().parse_args(["init", "x", "--template", "r_package", "--force"])
    assert (args.path, args.template, args.force) == ("x", "r_package", True)


def test_init_with_a_template_writes_its_rules_a_header_line_and_one_note(tmp_path, monkeypatch, capsys):
    """rules.yaml holds generate_rules(template=NAME) under a header line naming the template; the directories the
    template's layers and the r section's structure keys name that the project lacks get one note (read_only,
    artifacts.allowed and require.gitignored name places, not structure, and are left out). Mutants: init ignoring
    the template; the CLI not passing it; no header line; no note; read_only counted; the note naming a directory
    that exists"""
    # Since ruling T3 of 2026-11-15 the layers that match no file (build, docs) are left out with a per-layer note,
    # and the missing-directory note speaks for the r section's structure globs only (R/** exists here: no note)
    root = _write(_camel_project(tmp_path), {"tests/testthat/test-m0.R": "test_that('a', expect_true(TRUE))\n"})
    expected = _with_size_block(_generated(root, "r_package"))
    expected["layers"] = [{"name": "core", "pattern": "R/**", "forbidden_dependencies": ["tests"]},
                          {"name": "tests", "pattern": "tests/**"}]
    assert _init(monkeypatch, str(root), "--template", "r_package") == 0
    text, rules = _rules_file(root)
    assert rules == expected
    assert "# Template: r_package (headrace init --template r_package); naming as inferred from the project\n" in text
    out = capsys.readouterr().out
    notes = [line for line in without_fallback(out.splitlines()) if line.startswith("note:")]
    assert notes == ["note: layer 'core' matches 7 files", "note: layer 'tests' matches 1 file",
                     "note: layer 'build' matches no file of this project and was left out",
                     "note: layer 'docs' matches no file of this project and was left out"], out
    root = _write(tmp_path / "bare", {"DESCRIPTION": "Package: app\n", "main.R": "f <- function() 1\n"})
    assert _init(monkeypatch, str(root), "--template", "r_package") == 0
    assert ("note: the template r_package names directories this project does not have: R/; its rules for them apply "
            "once they exist") in capsys.readouterr().out.splitlines()


def test_init_with_a_template_whose_directories_exist_gives_no_note(tmp_path, monkeypatch, capsys):
    """No missing-directory note, and every layer kept (only the per-layer notes of ruling T3 of 2026-11-15). Mutant:
    the note printed whatever exists"""
    root = _write(_camel_project(tmp_path), {"_targets.R": "list()\n"})
    assert _init(monkeypatch, str(root), "--template", "r_targets") == 0
    assert [line for line in without_fallback(capsys.readouterr().out.splitlines()) if line.startswith("note:")] == [
        "note: layer 'functions' matches 7 files", "note: layer 'pipeline' matches 1 file"]
    assert _rules_file(root)[1]["r"]["entry_points"] == ["_targets.R"]


def test_init_without_a_template_is_unchanged(tmp_path, monkeypatch, capsys):
    """No template line, no note. Mutant: the header line written without a template ('Template: None')"""
    root = _camel_project(tmp_path)
    assert _init(monkeypatch, str(root)) == 0
    text, rules = _rules_file(root)
    assert "# Template:" not in text and "r" not in rules and "note:" not in "\n".join(without_fallback(
        capsys.readouterr().out.splitlines()))


def test_init_with_an_unknown_template_is_a_clean_error(tmp_path, monkeypatch, capsys):
    """Exit code 2, the choices named, nothing written. Mutants: enforcement.json written before the template is
    checked; a traceback (the ValueError raised on)"""
    from headrace.rule_ui import RuleUI
    root = _camel_project(tmp_path)
    assert _init(monkeypatch, str(root), "--template", "nope") == 2
    err = capsys.readouterr().err
    names = ", ".join(template.name for template in RuleUI.TEMPLATES)
    assert err == f"error: unknown template 'nope' (one of: {names})\n"
    assert not (root / ".headrace").exists()


def test_init_with_a_template_keeps_or_overwrites_an_existing_file(tmp_path, monkeypatch, capsys):
    """Without --force an existing rules.yaml stays; with --force the template's rules replace it. Mutant: the
    template writing over an existing file without --force"""
    root = _write(_camel_project(tmp_path), {".headrace/rules.yaml": "size:\n  max_file_lines: 9\n"})
    assert _init(monkeypatch, str(root), "--template", "r_pipeline") == 0
    assert _rules_file(root)[1] == {"size": {"max_file_lines": 9}}
    assert _init(monkeypatch, str(root), "--template", "r_pipeline", "--force") == 0
    assert _rules_file(root)[1]["r"]["entry_points"] == ["run.R"]


# ---------- 47. the four R templates (section 10 table; H1: a template never overrides the inferred naming) ----------

R_PACKAGE_ARTIFACTS = ["data/**", "data-raw/**", "inst/**", "man/**", "vignettes/**", "pkgdown/**", "docs/**",
                       "tests/**"]
TEMPLATE_TABLE = {
    "r_package": {
        "layers": [
            {"name": "core", "pattern": "R/**", "forbidden_dependencies": ["tests", "build", "docs"]},
            {"name": "tests", "pattern": "tests/**"},
            {"name": "build", "pattern": "data-raw/**"},
            {"name": "docs", "pattern": ["vignettes/**", "inst/**"]},
        ],
        "forbidden_patterns": {"dangerous_calls": True},
        "r": {
            "top_level": [{"paths": ["R/**"], "max_ratio": 0.0}],
            "side_effects": [{"paths": ["R/**"], "scope": "top_level"}],
            "artifacts": {"allowed": R_PACKAGE_ARTIFACTS},
            "numbered_files": ["R/**"],
        },
    },
    "r_targets": {
        "layers": [
            {"name": "functions", "pattern": "R/**", "forbidden_dependencies": ["pipeline"]},
            {"name": "pipeline", "pattern": "_targets.R"},
        ],
        "forbidden_patterns": {"dangerous_calls": True},
        "r": {
            "top_level": [{"paths": ["R/**"], "max_ratio": 0.0}],
            "targets_file": True,
            "implicit_globals": {"enabled": True},
            "side_effects": [{"paths": ["R/**"], "scope": "anywhere"}],
            "file_targets": True,
            "read_only": ["data/**"],
            "artifacts": {"allowed": ["data/**", "output/**"]},
            "numbered_files": ["R/**"],
            "entry_points": ["_targets.R"],
            "require": {"renv_lock": True},
        },
    },
    "r_pipeline": {
        "layers": [
            {"name": "functions", "pattern": "R/**", "forbidden_dependencies": ["steps", "entry"]},
            {"name": "steps", "pattern": "scripts/**", "forbidden_dependencies": ["entry"]},
            {"name": "entry", "pattern": "run.R"},
        ],
        "forbidden_patterns": {"dangerous_calls": True},
        "r": {
            "top_level": [{"paths": ["R/**"], "max_ratio": 0.0},
                          {"paths": ["scripts/**"], "max_ratio": 0.9, "min_statements": 30}],
            "implicit_globals": {"enabled": True},
            "side_effects": [{"paths": ["R/**"], "scope": "anywhere"}],
            "read_only": ["data/**"],
            "artifacts": {"allowed": ["data/**", "output/**"]},
            "numbered_files": ["R/**"],
            "entry_points": ["run.R"],
            "require": {"renv_lock": True, "gitignored": ["output/"]},
        },
    },
}


def _camel_project(root: Path) -> Path:
    """shiny's shape (test 33's fixture): camelCase functions and variables in a package"""
    files = {"DESCRIPTION": "Package: app\n"}
    for i in range(6):
        files[f"R/m{i}.R"] = f"renderPart{i} <- function(x) x\nappState{i} <- reactiveVal(0)\nrun <- function() 1\n"
    files["R/odd.R"] = "odd_one <- function() 1\n"
    return _write(root, files)


def _with_size_block(rules):
    """rules (ConfigManager.generate_rules': the shared rules) with what Headrace.generate_rules and init add for this R
    project, the size limits of design D (config_size_block): range_percent in the shared size, R's under languages"""
    from headrace.config_keys import DEFAULT_RANGE_PERCENT
    from headrace.config_size_block import family_sizes
    return {**rules, "size": {"range_percent": DEFAULT_RANGE_PERCENT}, "languages": {"r": {"size": family_sizes("r")}}}


def _with_notes(rules):
    """What Headrace.generate_rules and the tool return: the rules and their notes (decision D4 of 2026-11-12: one note
    when the rules hold no layer). With layers_from auto (the default since design A7 of 2026-11-13), rules without a
    layer also hold layer_inference, the decline of the import graph inference of this small project, and the note
    names it (ruling A7.10b)"""
    from headrace.layer_graph_infer import AUTO_DECLINED_NOTE
    rules = _with_size_block(rules)
    if rules["layers"]:
        return {**rules, "notes": []}
    reason = "fewer than 20 source files"
    return {**rules, "layer_inference": {"from": "graph", "declined": reason},
            "notes": [AUTO_DECLINED_NOTE.format(reason=reason)]}


def test_the_r_templates_are_listed():
    """RuleUI.TEMPLATES gains r_package, r_targets and r_pipeline (category framework) and r_standard (category
    language, the R naming defaults); no R structure template names a naming style (H1). Mutants: a template missing;
    r_standard without naming_language; a naming section in r_package"""
    from headrace.checkers.naming import NamingChecker
    from headrace.rule_ui import RuleUI
    templates = {template.name: template for template in RuleUI.TEMPLATES}
    assert {name: templates[name].category for name in TEMPLATE_TABLE} == dict.fromkeys(TEMPLATE_TABLE, "framework")
    assert templates["r_standard"].category == "language" and templates["r_standard"].naming_language == "r"
    assert RuleUI(".").get_template_config("r_standard") == {"naming": NamingChecker.default_naming("r")}
    assert not [name for name in TEMPLATE_TABLE if "naming" in templates[name].config]
    from headrace.rule_templates_frameworks import FRAMEWORK_TEMPLATE_NAMES
    framework = {item["name"] for item in RuleUI(".").get_templates("framework")}
    # The framework layout templates (design A10, ruling 12) share the category
    assert framework == set(TEMPLATE_TABLE) | set(FRAMEWORK_TEMPLATE_NAMES)


@pytest.mark.parametrize("name", sorted(TEMPLATE_TABLE))
def test_each_template_writes_the_table_and_keeps_the_inferred_naming(tmp_path, name):
    """The rules generate_rules(template=NAME) writes: the inferred rules, the template's keys over them (the section
    10 table, exactly), the inferred camelCase naming kept (H1). Mutants: a key of the table changed (side_effects
    scope of r_package anywhere; r_targets without file_targets; r_pipeline without the scripts/** entry); a
    template with a naming section"""
    root = _camel_project(tmp_path)
    plain = _generated(root)
    rules = _generated(root, name)
    assert {key: value for key, value in rules.items() if key not in ("naming", "size")} == TEMPLATE_TABLE[name]
    assert rules["naming"] == plain["naming"]
    assert rules["naming"]["functions"] == "camelCase" and rules["naming"]["variables"] == "camelCase"
    assert rules.get("size") == plain.get("size")  # none: no built-in size is written (design A)


@pytest.mark.parametrize("name", sorted(TEMPLATE_TABLE) + ["r_standard"])
def test_rules_check_is_clean_on_each_template(tmp_path, name):
    """The rules file a template gives passes rules check: no error, no warning (the r section reads without a
    normalizer warning, every key is known) on a project holding every directory the template names. Mutant: a template key outside the r section's keys"""
    import yaml
    root = _write(_camel_project(tmp_path), {
        "tests/testthat/test-m0.R": "test_that('a', expect_true(TRUE))\n", "data-raw/make.R": "x <- 1\n",
        "vignettes/intro.R": "x <- 1\n", "inst/app.R": "x <- 1\n", "_targets.R": "list()\n",
        "scripts/clean.R": "x <- 1\n", "run.R": "main()\n", "renv.lock": "{}\n", ".gitignore": "output/\n"})
    _write(root, {".headrace/rules.yaml": yaml.safe_dump(_generated(root, name), sort_keys=False)})
    assert [f for f in _findings(root) if f[0] in ("error", "warning")] == []


# ---------- 48. generate_rules(template) through MCP and the Python API ----------

def test_the_python_api_forwards_the_template(tmp_path):
    """Headrace.generate_rules(template=) is ConfigManager.generate_rules(template=); an unknown name raises C's
    ValueError. Characterisation of the forwarding test 46 needed (written there first). Mutant: the template not
    forwarded"""
    import pytest
    from headrace import Headrace
    root = _camel_project(tmp_path)
    guard = Headrace(str(root))
    assert guard.generate_rules(template="r_targets") == _with_notes(_generated(root, "r_targets"))
    assert guard.generate_rules() == _with_notes(_generated(root))
    with pytest.raises(ValueError, match="unknown template 'nope'"):
        guard.generate_rules(template="nope")


def test_the_mcp_tool_takes_a_template(tmp_path):
    """The generate_rules tool's schema names the templates (enum), so an unknown name is an invalid-arguments
    error naming the choices; a valid one returns the template's rules; an unknown name in a direct call is the same
    argument error (A-6d), not an exception. Mutants: no enum; the template not passed on"""
    from headrace import Headrace
    from headrace.rule_ui import RuleUI
    from headrace.tools.base import is_error_result, validate_arguments
    from headrace.tools.refactor_tools import GenerateRulesTool
    root = _camel_project(tmp_path)
    tool, guard = GenerateRulesTool(), Headrace(str(root))
    schema = tool.get_tool_schema()["inputSchema"]
    assert schema["properties"]["template"]["enum"] == [template.name for template in RuleUI.TEMPLATES]
    assert "template" not in schema.get("required", [])
    problem = validate_arguments(schema, {"template": "nope"})
    assert problem and "argument template must be one of: " in problem and "'r_package'" in problem
    assert not validate_arguments(schema, {"template": "r_package"}) and not validate_arguments(schema, {})
    assert tool.execute(guard, {"template": "r_package"}) == _with_notes(_generated(root, "r_package"))
    assert tool.execute(guard, {}) == _with_notes(_generated(root))
    result = tool.execute(guard, {"template": "nope"})
    # a direct call is validated as the server validates it (A-6d of 2026-11-24)
    assert is_error_result(result) and result["error"] == "invalid arguments: " + problem
