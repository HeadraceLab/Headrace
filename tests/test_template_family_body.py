"""S0 B-19, the designer's ruling (reply 6, group 4): a language's standard template written as a family's rules writes
the full body from the registry (language_table, NamingChecker.default_naming of the family's language), files
included, since choosing a template is a deliberate pin; the template written into the shared file stays as it was
(rule 1). The entry points that write a family's rules from a template: headrace init --template (the family file, and
with --single-file the languages section), generate_rules(template=) under languages (the MCP tool and the Python
API), and RuleUI(family=).apply_template. The shared file is pinned byte for byte to what main edf61710 wrote
(tests/conformance/template_shared_files.json, written by the code path of main before the change), but for one line
in sixteen copies of RuleUI().apply_template on a project without rules (a Python project): load_config's fallback
gave them the three naming styles of the preset strict and gives them the naming in effect, Python's defaults, since
the presets carry no naming style (the designer's answer 4.5 of 2026-11-29, the lead's rulings on the rule_ui API).
The three styles are Python's, so each copy holds what it held and the line `files: snake_case` more, wherever the
template names no files style of its own (the two presets, the eight framework and structure templates, and the
standards of Python, JavaScript, PHP, C#, Swift and C++). Design A (size limits by language, 2026-12-12) regenerated
the file from the head: no template writes the built-in size limits any more (each family's own apply), init's header
names each family's built-in limits, and the preset relaxed writes its larger file limit. Design D (the size defaults
written at init, 2026-12-14) regenerated it again: init and generate_rules write each family's size limits under
languages and range_percent in the shared size, and the header's size row names no family's values."""
import contextlib
import io
import json
from pathlib import Path

import pytest
import yaml

from conformance import languages as listed
from headrace import Headrace
from headrace.checkers.naming import NamingChecker
from headrace.languages import FAMILY_NAMES, LANGUAGE_NAMES, language_family
from headrace.rule_ui import RuleUI

PINS = Path(__file__).resolve().parent / "conformance" / "template_shared_files.json"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _language(family: str) -> str:
    """The family's first language in the table of languages"""
    return next(name for name in LANGUAGE_NAMES if language_family(name) == family)


def _template(family: str) -> str:
    return next(row.template for row in listed.ROWS if row.family == family)


def _marker(language: str) -> dict:
    return next(iter(listed.MARKERS[language].values()))


def _second_family_project(root: Path, family: str) -> Path:
    """A project of two families, family the non-primary one: a Go project with a Python file for python, otherwise a
    Python project with a sub-project of the family (its first marker, below sub/)"""
    if family == "python":
        return _write(root, {"go.mod": "module x\n", "main.go": "package main\n", "tool/app.py": "x = 1\n"})
    return _write(root, {"pyproject.toml": "[project]\nname = 'app'\n", "app.py": "x = 1\n",
                         **{f"sub/{rel}": text for rel, text in _marker(_language(family)).items()}})


def _registry_body(family: str) -> dict:
    return {"naming": NamingChecker.default_naming(_language(family))}


def _init(root: Path, template: str, single_file: bool = False) -> None:
    from headrace.cli_init import init_project
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        assert init_project(root, template=template, enforcement=False, single_file=single_file) == 0


# ---------- A template written as a family's rules: the full body from the registry ----------

def test_the_registry_names_a_files_style_the_python_template_does_not():
    """The case of the ruling stays a case: without it the tests below would not tell the two bodies apart"""
    assert "files" in _registry_body("python")["naming"]
    assert "files" not in RuleUI().get_template_config("python_standard")["naming"]


@pytest.mark.parametrize("family", FAMILY_NAMES)
def test_generate_rules_writes_the_registry_body_for_the_template_s_family(family, tmp_path):
    """The body beside the family's size limits (design D: config_size_block, the one builder of them)"""
    from headrace.config_size_block import family_sizes
    root = _second_family_project(tmp_path / "project", family)
    written = Headrace(str(root)).generate_rules(template=_template(family))["languages"][family]
    assert written == {**_registry_body(family), "size": family_sizes(family)}


@pytest.mark.parametrize("family", FAMILY_NAMES)
def test_init_writes_the_registry_body_into_the_family_file(family, tmp_path):
    root = _second_family_project(tmp_path / "project", family)
    _init(root, _template(family))
    text = (root / ".headrace" / f"rules.{family}.yaml").read_text(encoding="utf-8")
    from headrace.config_size_block import family_sizes  # with the family's size limits (design D, ruling 3)
    assert yaml.safe_load(text) == {**_registry_body(family), "size": family_sizes(family)}


@pytest.mark.parametrize("family", FAMILY_NAMES)
def test_init_single_file_writes_the_same_body_into_the_languages_section(family, tmp_path):
    """The languages section holds what the family file would (generate_rules' languages key, one body)"""
    root = _second_family_project(tmp_path / "project", family)
    _init(root, _template(family), single_file=True)
    written = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    from headrace.config_size_block import family_sizes  # beside the family's size limits (design D)
    assert written["languages"][family] == {**_registry_body(family), "size": family_sizes(family)}


@pytest.mark.parametrize("family", FAMILY_NAMES)
def test_rule_ui_applies_the_registry_body_to_a_family_file(family, tmp_path):
    root = _write(tmp_path / "project", {"app.py": "x = 1\n"})
    ui = RuleUI(str(root), family=family)
    assert ui.apply_template(_template(family)) is True
    assert ui.load_config() == _registry_body(family)


# The order of the naming a family's rules hold: the template's own keys first, in its order, then the registry's other
# keys (the lead's ruling on review L1: main's text for javascript_standard, whose values equal the registry's)
ORDERS = {"python": ["functions", "classes", "constants", "files"], "js": ["functions", "classes", "constants"]}


def _naming_lines(text: str) -> list:
    """The keys of the naming mapping in the order the text writes them"""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "naming:") + 1
    indent = len(lines[start]) - len(lines[start].lstrip())
    keys = []
    for line in lines[start:]:
        if len(line) - len(line.lstrip()) != indent or not line.strip():
            break
        keys.append(line.strip().split(":", 1)[0])
    return keys


@pytest.mark.parametrize("family", sorted(ORDERS))
def test_the_family_file_s_text_writes_the_template_s_own_keys_first(family, tmp_path):
    root = _second_family_project(tmp_path / "project", family)
    _init(root, _template(family))
    assert _naming_lines((root / ".headrace" / f"rules.{family}.yaml").read_text(encoding="utf-8")) == ORDERS[family]
    assert list(Headrace(str(root)).generate_rules(template=_template(family))["languages"][family]["naming"]) == \
        ORDERS[family]


@pytest.mark.parametrize("family", sorted(ORDERS))
def test_the_languages_section_s_text_writes_the_template_s_own_keys_first(family, tmp_path):
    root = _second_family_project(tmp_path / "project", family)
    _init(root, _template(family), single_file=True)
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert _naming_lines(text[text.index(f"\n  {family}:\n"):]) == ORDERS[family]


def test_apply_template_on_a_family_file_merges_into_it(tmp_path):
    """Review L4: the keys the template does not name are kept; its naming styles replace the file's (files too)"""
    root = _write(tmp_path / "project", {"app.py": "x = 1\n", ".headrace/rules.python.yaml": (
        "naming:\n  files: kebab-case\n  functions: camelCase\n  ignore:\n  - Legacy*\nsize:\n  max_file_lines: 77\n")})
    ui = RuleUI(str(root), family="python")
    assert ui.apply_template("python_standard") is True
    assert ui.load_config() == {"naming": {**_registry_body("python")["naming"], "ignore": ["Legacy*"]},
                                "size": {"max_file_lines": 77}}


# ---------- The template written into the shared file: as main wrote it ----------

def shared_outputs(base: Path) -> dict:
    """{case: text} of every shared rules file a template writes: init --template of each template in a project of
    the template's family (presets and framework templates in a Python project), python_standard in a Python project
    with a Go sub-project (the primary family's template goes to the shared file), and RuleUI().apply_template of each
    template on a project without rules, python_standard in a Python project (in one of another family it is
    refused: the ruling Q35); and generate_rules(template=)
    of the same projects, as JSON"""
    found = {}
    for item in RuleUI.TEMPLATES:
        family = TEMPLATE_FAMILY.get(item.name, "python")
        root = _write(base / f"init-{item.name}", _marker(_language(family)))
        _init(root, item.name)
        found[f"init {item.name}"] = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
        rules = Headrace(str(root)).generate_rules(template=item.name)
        found[f"generate_rules {item.name}"] = json.dumps(rules, sort_keys=True)
        ui_root = _write(base / f"ui-{item.name}", {"app.py": "x = 1\n"})
        assert RuleUI(str(ui_root)).apply_template(item.name) is True
        found[f"apply_template {item.name}"] = (ui_root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    root = _write(base / "one-python", _marker(_language("python")))  # in a project of another family: refused (Q35)
    _init(root, "python_standard")
    found["init python_standard, one family python"] = (root / ".headrace" / "rules.yaml").read_text("utf-8")
    root = _write(base / "primary", {"pyproject.toml": "[project]\nname = 'app'\n", "app.py": "x = 1\n",
                                     "sub/go.mod": "module x\n", "sub/main.go": "package main\n"})
    _init(root, "python_standard")
    found["init python_standard, primary of two"] = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    found["generate_rules python_standard, primary of two"] = json.dumps(
        Headrace(str(root)).generate_rules(template="python_standard"), sort_keys=True)
    return found


TEMPLATE_FAMILY = {row.template: row.family for row in listed.ROWS}


@pytest.mark.parametrize("family", [name for name in FAMILY_NAMES if name != "python"])
def test_python_standard_in_a_project_of_one_other_family_is_refused(tmp_path, family):
    """The designer's answer 35 (B), the lead's ruling Q35: it wrote the shared file before (answer C6)"""
    from headrace.cli_init import init_project
    root = _write(tmp_path / f"one-{family}", _marker(_language(family)))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        assert init_project(root, template="python_standard", enforcement=False) == 2
    assert not (root / ".headrace").exists()


def test_the_shared_file_a_template_writes_is_as_main_wrote_it(tmp_path):
    pinned = json.loads(PINS.read_text(encoding="utf-8"))
    found = shared_outputs(tmp_path)
    assert sorted(found) == sorted(pinned)
    for case, text in pinned.items():
        assert found[case] == text, case
