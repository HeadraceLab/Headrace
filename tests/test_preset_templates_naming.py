"""The templates strict and relaxed write their three limits and no naming style (the designer's answer 4.5 of
2026-11-29, option B): the naming of the rules they give is what plain init writes, the language's defaults, or the
styles inferred for C++ and R, so the header line "naming as inferred from the project" is true in every project. In
a Python project nothing changes: the three styles the templates held are Python's defaults. headrace init --template,
generate_rules of the API and the MCP tool follow, and so does the rule_ui API (apply_template, reset_config: the
lead's ruling of 2026-11-29): the two templates' own data carries no naming style. Where a project has no rules file,
what RuleUI shows and starts from for naming is the naming in effect, the defaults of the project's language (the
lead's ruling on load_config's fallback, the last section).
"""
import json
import re
from pathlib import Path

import pytest
import yaml

from conformance import languages as listed
from conformance.entry_calls import cli, cli_json, tool
from headrace import Headrace

LIMITS = {"strict": {"max_file_lines": 300, "max_function_lines": 30, "max_class_methods": 15},
          "relaxed": {"max_file_lines": 1500, "max_function_lines": 100, "max_class_methods": 50}}  # design A, ruling 9
# What the shared size section holds with a preset: the preset's limits as main writes them, and range_percent beside
# the blocks (the lead's ruling 1 after the independent look of design D); the preset's limits also go into each
# family's block (the designer's ruling 6 (a) of 2026-12-14), methods per class only where the family has the check
SHARED = {preset: {**limits, "range_percent": 10} for preset, limits in LIMITS.items()}


def _blocks(rules: dict) -> dict:
    """{family: its size} of rules' languages section"""
    return {family: entry["size"] for family, entry in (rules.get("languages") or {}).items() if "size" in entry}


def _preset_blocks(rules: dict, preset: str) -> bool:
    """Whether every family block of rules holds the preset's limits, methods per class only where it has the check"""
    from headrace.config_keys import row
    return bool(_blocks(rules)) and all(size == {key: value for key, value in LIMITS[preset].items()
                                                 if family in row(f"size.{key}").families}
                                        for family, size in _blocks(rules).items())
PYTHON_STYLES = {"functions": "snake_case", "classes": "PascalCase", "constants": "UPPER_SNAKE_CASE"}
# Names the inference of C++ and R decides a style from (five counted names of one style at least)
_CAMEL = ("loadItems", "saveItems", "readConfig", "writeConfig", "parseLine", "formatLine")
OWN_CODE = {"cpp": {"src/own.cpp": "".join(f"int {name}() {{ return 1; }}\n" for name in _CAMEL)},
            "r": {"R/own.R": "".join(f"{name} <- function() {{\n  1\n}}\n" for name in _CAMEL)}}
OTHERS = [name for name in listed.LANGUAGE_NAMES if name != "python"]
CASES = [pytest.param(language, preset, id=f"{language}-{preset}") for language in OTHERS for preset in LIMITS]


def _project(base: Path, language: str) -> Path:
    """The smallest project the language's first root marker marks, with code of its own for C++ and R"""
    files = {**next(iter(listed.MARKERS[language].values())), **OWN_CODE.get(language, {})}
    for rel, text in files.items():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text, encoding="utf-8")
    return base


def _without(rules: dict, *keys: str) -> dict:
    return {key: value for key, value in rules.items() if key not in keys}


@pytest.mark.parametrize("language, preset", CASES)
def test_generate_rules_with_a_preset_gives_plain_naming_and_the_three_limits(tmp_path, language, preset):
    root = _project(tmp_path / "p", language)
    plain = Headrace(str(root)).generate_rules()
    rules = Headrace(str(root)).generate_rules(template=preset)
    assert rules["naming"] == plain["naming"]
    assert rules["size"] == SHARED[preset]
    assert _without(rules, "size", "languages") == _without(plain, "size", "languages")
    assert _preset_blocks(rules, preset)  # every family's limit is the preset's


@pytest.mark.parametrize("language, preset", CASES)
def test_init_with_a_preset_writes_plain_init_s_naming_under_a_true_header(tmp_path, language, preset):
    plain, templated = _project(tmp_path / "plain" / "p", language), _project(tmp_path / "templated" / "p", language)
    assert cli(plain, "init")[0] == 0 and cli(templated, "init", "--template", preset)[0] == 0
    text = (templated / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert text.splitlines()[1] == (f"# Template: {preset} (headrace init --template {preset}); naming as inferred "
                                    "from the project")
    written, reference = yaml.safe_load(text), yaml.safe_load((plain / ".headrace" / "rules.yaml").read_text("utf-8"))
    assert written["naming"] == reference["naming"]
    assert written["size"] == SHARED[preset]
    assert _without(written, "size", "languages") == _without(reference, "size", "languages")
    assert _preset_blocks(written, preset)  # every family's limit is the preset's


@pytest.mark.parametrize("language", ["cpp", "r"])
def test_the_styles_inferred_for_cpp_and_r_are_the_naming_a_preset_s_rules_hold(tmp_path, language):
    root = _project(tmp_path / "p", language)
    naming = Headrace(str(root)).generate_rules(template="strict")["naming"]
    assert naming["functions"] == "camelCase"  # inferred from the project's own names
    assert naming == Headrace(str(root)).generate_rules()["naming"]


@pytest.mark.parametrize("preset", list(LIMITS))
def test_the_mcp_tool_follows(tmp_path, preset):
    root = _project(tmp_path / "p", "go")
    plain, rules = tool(root, "generate_rules", {}), tool(root, "generate_rules", {"template": preset})
    assert rules["naming"] == plain["naming"] and rules["size"] == SHARED[preset]


@pytest.mark.parametrize("preset", list(LIMITS))
def test_a_go_project_gets_no_naming_finding_from_a_preset(tmp_path, preset):
    """The flood the answer names (chi: 0 naming findings after plain init, 249 after init --template relaxed): Go's
    own names against Python's styles"""
    root = _project(tmp_path / "p", "go")
    (root / "store.go").write_text("package main\n\ntype ItemStore struct{}\n\nfunc LoadItems() int {\n\treturn 1\n}\n\n"
                                   "func saveItems() int {\n\treturn 2\n}\n", encoding="utf-8")
    assert cli(root, "init", "--template", preset)[0] == 0
    answer = cli_json(root, "check", ".", "--format", "json", "--no-baseline")
    assert [v["message"] for v in answer["violations"] if v["type"] == "naming"] == []


@pytest.mark.parametrize("preset", list(LIMITS))
def test_in_a_python_project_the_naming_is_what_it_was(tmp_path, preset):
    root = _project(tmp_path / "p", "python")
    plain, rules = Headrace(str(root)).generate_rules(), Headrace(str(root)).generate_rules(template=preset)
    assert rules["naming"] == plain["naming"]
    assert {key: rules["naming"][key] for key in PYTHON_STYLES} == PYTHON_STYLES
    assert rules["size"] == SHARED[preset]


def test_a_template_that_is_no_preset_still_writes_its_styles_for_the_keys_nothing_decided(tmp_path):
    """The rule of generate_rules for every other template is unchanged: the styles a template names are written for
    the keys neither the rules file nor the inference decided (javascript_standard in a JavaScript project)"""
    from headrace.rule_ui import RuleUI
    root = _project(tmp_path / "p", "javascript")
    styles = next(item.config["naming"] for item in RuleUI.TEMPLATES if item.name == "javascript_standard")
    naming = Headrace(str(root)).generate_rules(template="javascript_standard")["naming"]
    assert {key: naming[key] for key in styles} == styles


# ---------- the lead's ruling of 2026-11-29 on the open point: the rule_ui API follows ----------
# One template holds the same thing at every entry point (the designer's rule 3): the two templates' own data carries
# no naming style, so every way of applying one writes none

GO_RULES = "naming:\n  functions: MixedCaps\n  classes: MixedCaps\nsize:\n  max_file_lines: 800\n"
PRESET = pytest.mark.parametrize("preset", list(LIMITS))


def _rules(root: Path) -> dict:
    return yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))


@PRESET
def test_the_two_templates_hold_their_three_limits_and_no_naming_style(preset):
    from headrace.rule_ui import RuleUI
    assert next(item.config for item in RuleUI.TEMPLATES if item.name == preset) == {"size": LIMITS[preset]}
    assert RuleUI().get_template_config(preset) == {"size": LIMITS[preset]}


@PRESET
def test_apply_template_with_a_preset_leaves_the_naming_of_the_rules_file_as_it_is(tmp_path, preset):
    from headrace.rule_ui import RuleUI
    root = _project(tmp_path / "p", "go")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(GO_RULES, encoding="utf-8")
    assert RuleUI(str(root)).apply_template(preset) is True
    assert _rules(root) == {"naming": {"functions": "MixedCaps", "classes": "MixedCaps"}, "size": LIMITS[preset]}


def test_reset_config_puts_the_limits_of_strict_back_and_leaves_the_naming(tmp_path):
    from headrace.rule_ui import RuleUI
    root = _project(tmp_path / "p", "go")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(GO_RULES, encoding="utf-8")
    assert RuleUI(str(root)).reset_config() is True
    assert _rules(root) == {"naming": {"functions": "MixedCaps", "classes": "MixedCaps"}, "size": LIMITS["strict"]}


def test_a_language_s_standard_template_still_writes_its_naming_through_the_api(tmp_path):
    """The rule of the other templates is unchanged: a language template's naming replaces the current one (here,
    without a rules file, Python's defaults, whose files style the template does not name)"""
    from headrace.rule_ui import RuleUI
    root = _project(tmp_path / "p", "python")
    assert RuleUI(str(root)).apply_template("python_standard") is True
    assert _rules(root)["naming"] == {"files": "snake_case", **PYTHON_STYLES}


def test_the_documents_say_what_the_presets_hold():
    root = Path(__file__).resolve().parents[1]
    sentence = "The presets `strict` and `relaxed` hold their three size limits and no naming style"
    assert sentence in (root / "docs" / "API.md").read_text(encoding="utf-8")
    assert "`reset_config()`, write the three limits and leave the naming of the rules file as it is" in (
        root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    for name, fallback in (("API.md", "answers the naming in effect for the project, the naming defaults of the "
                                      "language the shared rules reach"),
                           ("CHANGELOG.md", "`load_config()` answers the naming in effect, the naming defaults of the "
                                            "project's language")):
        assert fallback in (root / "docs" / name).read_text(encoding="utf-8"), name


# ---------- A project without a rules file: RuleUI shows and starts from the naming in effect ----------
# The lead's ruling of 2026-11-29 on load_config's fallback: the naming defaults of the project's language (the
# built-in defaults the checks use, the ones plain init writes), never a template's and never nothing; the size
# limits of the fallback are the built-in ones in effect (ruling 3 of the same day; they were strict's)

# Without a rules file load_config answers no size limit, and nothing written from it holds one: each language
# family's built-in limits apply (design A)
SHOWN = {"python": PYTHON_STYLES, "go": {"functions": "MixedCaps", "classes": "MixedCaps", "constants": "MixedCaps"}}
WITHOUT_RULES = pytest.mark.parametrize("language", list(SHOWN))


def _defaults(language: str) -> dict:
    from headrace.checkers.naming import NamingChecker
    return NamingChecker.default_naming(language)


def _naming_cells(page: str) -> dict:
    return dict(re.findall(r'<td id="naming_(\w+)">([^<]*)</td>', page))


@WITHOUT_RULES
def test_the_preview_page_without_a_rules_file_shows_the_naming_of_the_project_s_language(tmp_path, language):
    from headrace.rule_ui import RuleUI
    root = _project(tmp_path / "p", language)
    assert _naming_cells(RuleUI(str(root)).generate_html()) == SHOWN[language]
    assert not (root / ".headrace").exists()  # a read-only operation writes no file


@WITHOUT_RULES
def test_load_config_and_export_config_without_a_rules_file_answer_the_naming_in_effect(tmp_path, language):
    from headrace.rule_ui import RuleUI
    root = _project(tmp_path / "p", language)
    expected = {"naming": _defaults(language)}
    assert {key: expected["naming"][key] for key in SHOWN[language]} == SHOWN[language]
    plain = Headrace(str(_project(tmp_path / "plain" / "p", language))).generate_rules()  # what plain init writes
    assert expected["naming"] == plain["naming"]
    answer = RuleUI(str(root)).load_config()
    assert answer == expected
    answer["naming"]["functions"] = "changed"  # the caller's own copy
    assert RuleUI(str(root)).load_config() == expected
    assert RuleUI(str(root)).export_config(str(tmp_path / "exported.json")) is True
    assert json.loads((tmp_path / "exported.json").read_text(encoding="utf-8")) == expected
    assert not (root / ".headrace").exists()


@WITHOUT_RULES
def test_update_config_without_a_rules_file_starts_from_the_naming_in_effect(tmp_path, language):
    from headrace.rule_ui import RuleUI
    root = _project(tmp_path / "p", language)
    assert RuleUI(str(root)).update_config({"size": {"max_file_lines": 400}}) is True
    assert _rules(root) == {"naming": _defaults(language), "size": {"max_file_lines": 400}}


@PRESET
def test_apply_template_with_a_preset_without_a_rules_file_writes_the_naming_in_effect_and_the_limits(tmp_path, preset):
    from headrace.rule_ui import RuleUI
    root = _project(tmp_path / "p", "go")
    assert RuleUI(str(root)).apply_template(preset) is True
    assert _rules(root) == {"naming": _defaults("go"), "size": LIMITS[preset]}


def test_a_family_without_a_family_file_still_has_no_rules_of_its_own(tmp_path):
    from headrace.rule_ui import RuleUI
    assert RuleUI(str(_project(tmp_path / "p", "go")), family="go").load_config() == {}
