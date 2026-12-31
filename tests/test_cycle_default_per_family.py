"""The default level of the dependency_cycle finding per language family (the designer's reply 5, Q1; traceability
row Q1): error for Python, JavaScript/TypeScript, Go, C++ and R, warning for C#, Swift, Java/Kotlin, Rust and PHP, at
level 0 of the chain of rules (the built-in value of the file's family); a shared dependency_cycles.severity (reach
all) overrules every family, and a family's rules set their own; dependency_cycles.layers is read from the shared
rules only, default false. Each family closes a cycle through check_new_code and pre_flight_check; the schema, the
view of rules check --families and CONFIG.md state the same."""
import json
import re
from pathlib import Path

import pytest

from conformance.entry_calls import cli, tool
from cycle_projects import FAMILIES, path, project, source
from headrace import Headrace

ROOT = Path(__file__).resolve().parent.parent
ERROR_FAMILIES = ("python", "js", "go", "cpp", "r")
WARNING_FAMILIES = ("csharp", "swift", "jvm", "rust", "php")
DEFAULT = {**dict.fromkeys(ERROR_FAMILIES, "error"), **dict.fromkeys(WARNING_FAMILIES, "warning")}
_LAYERS = ("layers:\n  - name: low\n    pattern: '{alpha}'\n    forbidden_dependencies: []\n"
           "  - name: high\n    pattern: '{beta}'\n    forbidden_dependencies: []\n")


def _closing(tmp_path, family, rules=""):
    """(the root, the path written, the code that closes a cycle) of a project of family where beta depends on alpha"""
    root = project(tmp_path, family, {"alpha": [], "beta": ["alpha"]}, rules)
    return root, path(family, "alpha"), source(family, "alpha", ["beta"])


def _levels(result):
    return [v.severity for v in result.violations if v.type == "dependency_cycle"]


def test_the_ten_families_are_split_by_the_ruling():
    assert sorted(DEFAULT) == sorted(FAMILIES)


# ---------- level 0: the default of each family, in a project without family rules and without the key ----------

@pytest.mark.parametrize("family", FAMILIES)
def test_check_new_code_reports_a_new_cycle_at_the_default_of_the_family(tmp_path, family):
    root, rel, code = _closing(tmp_path, family)
    result = Headrace(str(root)).check_new_code(rel, code)
    assert _levels(result) == [DEFAULT[family]]
    assert result.go_ahead == (DEFAULT[family] != "error")
    assert result.score_points.get("dependency_cycle") == {"error": 30, "warning": 10}[DEFAULT[family]]


@pytest.mark.parametrize("family", FAMILIES)
def test_pre_flight_check_reports_a_new_cycle_at_the_default_of_the_family(tmp_path, family):
    root, rel, code = _closing(tmp_path, family)
    answer = tool(root, "pre_flight_check", {"file_path": rel, "code": code})
    assert [v["severity"] for v in answer["violations"] if v["type"] == "dependency_cycle"] == [DEFAULT[family]]
    assert answer["go_ahead"] is (DEFAULT[family] != "error")


# ---------- the shared key overrules every family; a family's rules set their own ----------

@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("level", ["error", "warning", "info"])
def test_the_shared_severity_overrules_the_default_of_every_family(tmp_path, family, level):
    root, rel, code = _closing(tmp_path, family, f"dependency_cycles:\n  severity: {level}\n")
    assert _levels(Headrace(str(root)).check_new_code(rel, code)) == [level]


@pytest.mark.parametrize("family", ["python", "csharp"])
def test_a_family_s_own_severity_beats_the_shared_one_and_the_default(tmp_path, family):
    own = "info"
    rules = f"dependency_cycles:\n  severity: error\nlanguages:\n  {family}:\n    dependency_cycles:\n      severity: {own}\n"
    root, rel, code = _closing(tmp_path, family, rules)
    assert _levels(Headrace(str(root)).check_new_code(rel, code)) == [own]


def test_the_severity_key_is_per_language_and_reaches_every_family():
    from headrace.config_keys import ALL_REACH, LANGUAGE, PER_LANGUAGE, row
    key = row("dependency_cycles.severity")
    assert (key.scope, key.reach, key.default) == (LANGUAGE, ALL_REACH, PER_LANGUAGE)


def test_the_family_defaults_are_the_cells_of_the_finding_s_row():
    """One place holds the defaults: the row of the kind (core_findings), one cell per family, in the order of the
    families; the step and every output read them from there"""
    from headrace import core_cycles
    from headrace.core_findings import BY_NAME
    from headrace.languages import FAMILY_NAMES
    cells = BY_NAME["dependency_cycle"].severity_by_family
    assert [(family, severity) for family, severity, _ in cells] == [(family, DEFAULT[family]) for family in FAMILY_NAMES]
    assert core_cycles.FAMILY_SEVERITY == DEFAULT


# ---------- dependency_cycles.layers: shared only, default false ----------

def test_the_layer_option_is_shared_only_with_default_false():
    from headrace.config_keys import ALL_REACH, SHARED, family_keys, row
    key = row("dependency_cycles.layers")
    assert (key.scope, key.default) == (SHARED, False)
    assert family_keys("dependency_cycles") == ("enabled", "severity", "commits")  # commits: the answer 22
    assert row("dependency_cycles.enabled").reach == ALL_REACH


def _layered(tmp_path, family, rules, family_file=""):
    alpha, beta = path(family, "alpha"), path(family, "beta")
    root, rel, code = _closing(tmp_path, family, _LAYERS.format(alpha=alpha, beta=beta) + rules)
    if family_file:
        (root / ".headrace" / f"rules.{family}.yaml").write_text(family_file, encoding="utf-8")
    return root, rel, code


def _layer_findings(root, rel, code):
    return [v for v in Headrace(str(root)).check_new_code(rel, code).violations
            if v.type == "dependency_cycle" and "between layers" in v.message]


@pytest.mark.parametrize("family", ["python", "rust", "csharp"])
def test_the_shared_layer_option_reaches_every_family(tmp_path, family):
    """and a new cycle between layers takes the level of the written file's family (review of Q1, L2)"""
    assert not _layer_findings(*_layered(tmp_path / "off", family, ""))
    found = _layer_findings(*_layered(tmp_path / "on", family, "dependency_cycles:\n  layers: true\n"))
    assert [v.severity for v in found] == [DEFAULT[family]]


@pytest.mark.parametrize("where", ["section", "file"])
def test_a_family_s_layer_option_is_not_read_and_rules_check_says_so(tmp_path, where):
    option = "dependency_cycles:\n  layers: true\n"
    if where == "section":
        root, rel, code = _layered(tmp_path, "python", "languages:\n  python:\n    " + option.replace("\n  ", "\n      "))
        named = "languages.python.dependency_cycles.layers"
    else:
        root, rel, code = _layered(tmp_path, "python", "", family_file=option)
        named = "dependency_cycles.layers"
    out = cli(root, "rules", "check")[1]  # a refusal, whatever its value (the designer's letter 3 (b) of 2026-12-23)
    assert re.search(r"rules file cannot be loaded: \S+ \(" + re.escape(named) + " at line ", out), out


def test_a_family_cannot_turn_off_the_shared_layer_option(tmp_path):
    """Written in family rules it is a refusal of the rules file, whatever its value, looser than the one in force too
    (the designer's letter 3 (b) of 2026-12-23)"""
    root, rel, code = _layered(tmp_path, "python", "dependency_cycles:\n  layers: true\n"
                                                   "languages:\n  python:\n    dependency_cycles:\n      layers: false\n")
    out = cli(root, "rules", "check")[1]
    assert "rules file cannot be loaded: .headrace/rules.yaml (languages.python.dependency_cycles.layers at line " in out, out


# ---------- the schema, rules check --families, and the documents ----------

def test_the_schema_allows_the_layer_option_in_the_rules_file_only():
    from headrace.config_schema import family_schema, rules_schema
    shared = rules_schema()["properties"]["dependency_cycles"]["properties"]
    assert set(shared) == {"enabled", "severity", "commits", "layers"}
    assert shared["layers"]["default"] is False
    assert "default" not in shared["severity"]  # the default is the family's (level 0), not one value
    for family in FAMILIES:
        own = family_schema(family)["properties"]["dependency_cycles"]
        assert set(own["properties"]) == {"enabled", "severity", "commits"}, family


def test_the_printed_and_committed_schemas_agree(tmp_path):
    from headrace.config_schema import COPIES_DIR
    root = project(tmp_path, "python", {"alpha": []})
    printed = json.loads(cli(root, "rules", "schema", "--file", "family", "--family", "jvm")[1])
    assert "layers" not in printed["properties"]["dependency_cycles"]["properties"]
    committed = json.loads((ROOT / COPIES_DIR / "rules.jvm.schema.v1.json").read_text(encoding="utf-8"))
    assert committed == printed


@pytest.mark.parametrize("family", FAMILIES)
def test_rules_check_families_names_the_default_of_the_family(tmp_path, family):
    """The view of rules check --families states the built-in value of the family (a project with family rules: the
    view is printed for every family the project reads)"""
    root = project(tmp_path, family, {"alpha": []}, f"languages:\n  {family}:\n    size:\n      max_file_lines: 400\n")
    out = cli(root, "rules", "check", "--families")[1]
    lines = [line for line in out.splitlines() if "dependency_cycles.severity" in line]
    assert lines and all(f"dependency_cycles.severity = {DEFAULT[family]} " in line for line in lines), out


def _config_md() -> str:
    return (ROOT / "CONFIG.md").read_text(encoding="utf-8")


def test_config_md_section_16_states_the_default_of_each_family():
    text = _config_md()
    section = text[text.index("## 16. Dependency cycles"):]
    row = next(line for line in section.splitlines() if line.startswith("| `severity` |"))
    assert "error for Python, JavaScript/TypeScript, Go, C++ and R" in row
    assert "warning for C#, Swift, Java/Kotlin, Rust and PHP" in row
    assert "In the rules of a language family (section 1, \"Rules per language\") this section may hold `enabled`, " \
           "`severity`, `commits`; read from the shared rules only: `layers`." in section


def test_config_md_family_rules_table_puts_the_layer_option_in_the_shared_column():
    assert "| `dependency_cycles` | `enabled`, `severity`, `commits` | `layers` |" in _config_md()


def test_the_header_init_writes_states_the_default_of_each_family(tmp_path):
    root = project(tmp_path, "python", {"alpha": []})
    (root / ".headrace" / "rules.yaml").unlink()
    assert cli(root, "init")[0] == 0
    header = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    start = header.index("#   dependency_cycles")
    row = " ".join(line.lstrip("#").strip() for line in header[start:].splitlines()[:2])
    assert "an error by default, a warning for C#, Swift, Java/Kotlin, Rust and PHP" in row


# ---------- the MCP instructions' sentence states the levels of the files the checks read (review of Q1, M1, L1) ----

_SENTENCE = "New dependency cycles (dependency_cycles.enabled): on, at level {level} (dependency_cycles.severity){more}."
_PER_FAMILY = _SENTENCE.format(level="set per language family",
                               more=", other values per language (headrace rules check --families)")


def _instructions(root):
    from headrace.mcp_server import server_instructions
    return server_instructions(Headrace(str(root)))


def _with(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def test_a_python_project_without_family_rules_states_error(tmp_path):
    assert _SENTENCE.format(level="error", more="") in _instructions(project(tmp_path, "python", {"alpha": []}))


@pytest.mark.parametrize("family", ["csharp", "rust"])
def test_a_project_of_a_warning_family_alone_states_warning(tmp_path, family):
    assert _SENTENCE.format(level="warning", more="") in _instructions(project(tmp_path, family, {"alpha": []}))


@pytest.mark.parametrize("family,extra", [
    ("csharp", {"tools/alpha.py": "VALUE = 1\n"}),  # a Python file beside the project language (Q11; ruling F6)
    ("jvm", {"web/a.js": "export const a = 1;\n"}),
])
def test_files_of_an_error_family_beside_a_warning_family_give_the_per_family_form(tmp_path, family, extra):
    root = _with(project(tmp_path, family, {"alpha": []}), extra)
    assert len(Headrace(str(root)).languages) == 1  # no project language of the error group: the files alone count
    text = _instructions(root)
    assert _PER_FAMILY in text and _SENTENCE.format(level="warning", more="") not in text


def test_two_project_languages_of_the_two_groups_give_the_per_family_form(tmp_path):
    root = project(tmp_path, "csharp", {"alpha": []})
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8").replace("language: csharp", "language: [python, csharp]"),
                     encoding="utf-8")
    _with(root, {"app/__init__.py": "", "app/beta.py": "VALUE = 1\n"})
    assert Headrace(str(root)).languages == ("python", "csharp")
    assert _PER_FAMILY in _instructions(root)
