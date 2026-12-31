"""A mistake in a gate setting never loosens the gate (design K1, line A1; the designer's 12-12 :10 and his P1 of
2026-12-20; the lead's rulings of 2026-12-19, section 7, and of 2026-12-20, section 10): a wrong value of a key whose
fallback can check less (config_keys.LOOSENS) makes its file "cannot be loaded", with the key, the value as written, its
line and what a right value looks like, in the result and in rules check alike; a wrong value of a TIGHTENS key keeps
its fallback. The one function that asks the column is config_not_read's."""

import ast
import json
import sys
from pathlib import Path

import pytest

from headrace import config_keys
from headrace.cli import main

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"


def _project(root: Path, files: dict) -> Path:
    for rel, text in {"app.py": "def main():\n    return 1\n", ".git/HEAD": "", **files}.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _cli(root, monkeypatch, capsys, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    try:
        code = main()
    except SystemExit as stop:
        code = stop.code
    printed = capsys.readouterr()
    return code, printed.out, printed.err


# Each case of a LOOSENS key: the rules file, the key's place as the reason names it, and its line
REFUSED = {
    "a layers item that is no mapping": ("layers:\n  - views\n", "layers[1]", 2),
    "a layer without a name": ("layers:\n  - pattern: src/**\n", "layers[1].name", 2),
    "a layer without a pattern": ("layers:\n  - name: views\n", "layers[1].pattern", 2),
    "forbidden_dependencies of the wrong type": ("layers:\n  - name: views\n    pattern: src/**\n"
                                                 "    forbidden_dependencies: 5\n",
                                                 "layers[1].forbidden_dependencies", 4),
    "a forbidden name that names no layer (C03-1)": (
        "layers:\n  - name: views\n    pattern: src/views/**\n    forbidden_dependencies: [repositorys]\n"
        "  - name: repositories\n    pattern: src/repositories/**\n", "layers[1].forbidden_dependencies", 4),
    "a second entry of a layer's name (C04-3)": (
        "layers:\n  - name: views\n    pattern: src/views/**\n  - name: views\n    pattern: lib/**\n"
        "    forbidden_dependencies: [views]\n", "layers[2].name", 4),
    "forbidden_packages of the wrong type": ("forbidden_packages: 5\n", "forbidden_packages", 1),
    "a forbidden package that is no package name": ("forbidden_packages: ['not a package']\n",
                                                    "forbidden_packages", 1),
    "a size section that is no mapping": ("size: 5\n", "size", 1),
    "a switch section that is no mapping": ("unused_imports: 5\n", "unused_imports", 1),
    "a layers section that is no list": ("layers: 5\n", "layers", 1),
    "a forbidden_patterns section that is no mapping": ("forbidden_patterns: 5\n", "forbidden_patterns", 1),
    "an r section that is no mapping": ("r: 5\n", "r", 1),
    "a second_opinion section that is no mapping (C03-3)": ("second_opinion: [x]\n", "second_opinion", 1),
    "dangerous_calls": ("forbidden_patterns:\n  dangerous_calls: maybe\n", "forbidden_patterns.dangerous_calls", 2),
    "forbidden_patterns.severity": ("forbidden_patterns:\n  severity: loud\n", "forbidden_patterns.severity", 2),
    "custom that is no list": ("forbidden_patterns:\n  custom: 5\n", "forbidden_patterns.custom", 2),
    "a custom item that is no mapping": ("forbidden_patterns:\n  custom:\n    - 5\n",
                                         "forbidden_patterns.custom[1]", 3),
    "a custom item without id": ("forbidden_patterns:\n  custom:\n    - regex: x\n",
                                 "forbidden_patterns.custom[1].id", 3),
    "a custom item without regex": ("forbidden_patterns:\n  custom:\n    - id: x\n",
                                    "forbidden_patterns.custom[1].regex", 3),
    "a custom item's languages with a wrong name": (
        "forbidden_patterns:\n  custom:\n    - id: x\n      regex: eval\n      languages: [python, pyton]\n",
        "forbidden_patterns.custom[1].languages", 5),
    "a custom item's severity": ("forbidden_patterns:\n  custom:\n    - id: x\n      regex: eval\n      severity: loud\n",
                                 "forbidden_patterns.custom[1].severity", 5),
    "a custom regex that does not compile": ("forbidden_patterns:\n  custom:\n    - id: x\n      regex: 'a('\n",
                                             "forbidden_patterns.custom[1].regex", 4),
    "size.container_severity": ("size:\n  container_severity: loud\n", "size.container_severity", 2),
    "size.severity": ("size:\n  severity: loud\n", "size.severity", 2),
    "a kind of size.severity that is no kind": ("size:\n  severity:\n    files: error\n", "size.severity.files", 3),
    "a level of size.severity": ("size:\n  severity:\n    file: loud\n", "size.severity.file", 3),
    "unused_imports.enabled": ("unused_imports:\n  enabled: maybe\n", "unused_imports.enabled", 2),
    "dependency_cycles.layers": ("dependency_cycles:\n  layers: maybe\n", "dependency_cycles.layers", 2),
    "duplication.skip_common_names": ("duplication:\n  skip_common_names: maybe\n",
                                      "duplication.skip_common_names", 2),
    "a switch section's severity": ("test_presence:\n  severity: loud\n", "test_presence.severity", 2),
    "a duplication.content that is no mapping": ("duplication:\n  content: 5\n", "duplication.content", 2),
    "duplication.content.include_tests": ("duplication:\n  content:\n    include_tests: maybe\n",
                                          "duplication.content.include_tests", 3),
    "duplication.content.severity": ("duplication:\n  content:\n    severity: loud\n",
                                     "duplication.content.severity", 3),
    "an r key": ("r:\n  top_level: 5\n", "r.top_level", 2),
    "an override entry's severity": ("size:\n  overrides:\n    - pattern: 'src/**'\n      severity: loud\n",
                                     "size.overrides[1].severity", 4),
    "an override entry's container_severity": (
        "size:\n  overrides:\n    - pattern: 'src/**'\n      container_severity: loud\n",
        "size.overrides[1].container_severity", 4),
    "a languages section that is no mapping": ("languages: 5\n", "languages", 1),
    "a languages entry that is no mapping": ("languages:\n  python: 5\n", "languages.python", 2),
    # a key of the shared rules whose mistake loosens, written in family rules (the designer's letter 6 (b))
    "a shared-only key in family rules": ("languages:\n  python:\n    forbidden_packages: [requests]\n",
                                          "languages.python.forbidden_packages", 3),
    "a family's section that is no mapping": ("languages:\n  python:\n    size: 5\n", "languages.python.size", 3),
    "a shared-only key of a section in family rules": (
        "languages:\n  python:\n    dependency_cycles:\n      layers: true\n",
        "languages.python.dependency_cycles.layers", 4),
    "a family's level": ("languages:\n  python:\n    size:\n      severity: loud\n",
                         "languages.python.size.severity", 4),
    "an enforcement section of the rules file that is no mapping": ("enforcement: [1]\n", "enforcement", 1),
    "enforcement.rules that is no list": ("enforcement:\n  rules: 5\n", "enforcement.rules", 2),
    "a rule whose check type cannot be used": ("enforcement:\n  rules:\n    - check_type: always\n",
                                               "enforcement.rules[1].check_type", 3),
    "a rule's threshold": ("enforcement:\n  rules:\n    - check_type: pre-write\n      threshold: high\n",
                           "enforcement.rules[1].threshold", 4),
    # the limits (the lead's ruling on the count, point 2): a limit whose finding can reach a verdict
    "a size limit": ("size:\n  max_file_lines: lots\n", "size.max_file_lines", 2),
    "size.max_nesting (the check would be off)": ("size:\n  max_nesting: deep\n", "size.max_nesting", 2),
    "size.range_percent": ("size:\n  range_percent: 99\n", "size.range_percent", 2),
    "duplication.max_score": ("duplication:\n  max_score: 200\n", "duplication.max_score", 2),
    "a limit of duplication.content": ("duplication:\n  content:\n    min_lines: few\n",
                                       "duplication.content.min_lines", 3),
    "a soft threshold": ("size:\n  warn_file_lines: none\n", "size.warn_file_lines", 2),
    "size.overrides that is no list": ("size:\n  overrides: 5\n", "size.overrides", 2),
    "a size.overrides entry without pattern": ("size:\n  overrides:\n    - max_file_lines: 300\n",
                                               "size.overrides[1].pattern", 3),
    "a size.overrides entry's limit": ("size:\n  overrides:\n    - pattern: 'src/**'\n      max_file_lines: lots\n",
                                       "size.overrides[1].max_file_lines", 4),
    "overrides that is no list": ("overrides: 5\n", "overrides", 1),
    "an overrides entry without pattern": ("overrides:\n  - max_file_lines: 300\n", "overrides[1].pattern", 2),
    # what names what is checked, whose fallback can let pass what the written value refuses
    "a naming style": ("naming:\n  files: no_such_style\n", "naming.files", 2),
    "a naming section that is no mapping": ("naming: 5\n", "naming", 1),
    "an overrides entry's style": ("overrides:\n  - pattern: 'src/**'\n    files: no_such_style\n",
                                   "overrides[1].files", 3),
    "test_presence.patterns": ("test_presence:\n  patterns: 5\n", "test_presence.patterns", 2),
    "scan.gitignore": ("scan:\n  gitignore: maybe\n", "scan.gitignore", 2),
    "scan.detect_by_files": ("scan:\n  detect_by_files: maybe\n", "scan.detect_by_files", 2),
    "a scan section that is no mapping": ("scan: 5\n", "scan", 1),
    "the language key": ("language: cobol\n", "language", 1),
    # one wrong item of the three lists, whatever stands beside it (the designer's letter 7 (a) of 2026-12-22, "one wrong
    # item refuses the rules file")
    "a scope item that is no glob": ("scope:\n  - app.py\n  - lib/**: the library\n", "scope[2]", 3),
    "a scope item that names no file": ("scope:\n  - app.py\n  - ' , '\n", "scope[2]", 3),
    "a scope item that is no glob beside an exclusion only": ("scope:\n  - lib/**: the library\n  - '!gen/**'\n", "scope[1]", 2),
    "a protect item that is no glob where no opinion is named": (
        "second_opinion:\n  protect:\n    - tools/**\n    - 5\n", "second_opinion.protect[2]", 4),
    "a second_opinion.files item that is no glob": (
        "second_opinion:\n  command: [tools/review]\n  files:\n    - app.py\n    - lib/**: the library\n",
        "second_opinion.files[2]", 5),
    "a second_opinion.protect item that is no glob": (
        "second_opinion:\n  command: [tools/review]\n  protect:\n    - tools/**\n    - 5\n",
        "second_opinion.protect[2]", 5),
}


@pytest.mark.parametrize("name", sorted(REFUSED))
def test_a_mistake_on_a_loosens_key_makes_the_rules_file_cannot_be_loaded(tmp_path, monkeypatch, capsys, name):
    """Every file fails with one error that names the rules file, the key's place, its line and a right value; rules
    check gives the same words as an error and exits 1"""
    text, where, line = REFUSED[name]
    root = _project(tmp_path, {".headrace/rules.yaml": text})
    code, out, _ = _cli(root, monkeypatch, capsys, "check", "app.py", "--format", "json")
    answer = json.loads(out)
    found = [v for v in answer["violations"] if v["type"] == "rules_file"]
    assert (code, answer["go_ahead"], answer["risk_score"], len(found)) == (1, False, 100, 1), answer["violations"]
    message = found[0]["message"]
    assert f"{where} at line {line} is " in message and "a right value is " in message, message
    code, out, _ = _cli(root, monkeypatch, capsys, "rules", "check")
    # a wrong value claims its effect (of the rules file, or of the enforcement layer's configuration in it); a key of
    # the shared rules in family rules (k1a3d-1) and one wrong item of a list (k1a3k-2) are refused by the rule
    errors = [row for row in out.splitlines() if row.startswith("error: ") and " cannot be loaded" in row]
    assert code == 1 and errors and f"{where} at line {line} is " in errors[0], out


def test_the_reason_gives_the_place_the_line_the_value_as_written_and_a_right_value(tmp_path, monkeypatch, capsys):
    """The lead's condition (design K1, section 7): the whole reason, word for word"""
    root = _project(tmp_path, {".headrace/rules.yaml": "size:\n  max_file_lines: 400\n  severity: loud\n"})
    code, out, _ = _cli(root, monkeypatch, capsys, "rules", "check")
    assert "error: rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.yaml " \
           "(size.severity at line 3 is 'loud'; a right value is error, warning or info, or a mapping of file, function, " \
           "class or nesting to one of them)" in out.splitlines(), out


def test_a_family_file_with_a_loosens_mistake_fails_the_files_of_its_family_only(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, {".headrace/rules.yaml": "size:\n  max_file_lines: 400\n",
                               ".headrace/rules.python.yaml": "size:\n  severity: loud\n",
                               "web.js": "export function main() {\n  return 1\n}\n"})
    code, out, _ = _cli(root, monkeypatch, capsys, "check", "app.py", "--format", "json")
    answer = json.loads(out)
    found = [v for v in answer["violations"] if v["type"] == "rules_file"]
    assert (code, answer["risk_score"], len(found)) == (1, 100, 1), answer["violations"]
    assert ".headrace/rules.python.yaml" in found[0]["message"] and "size.severity at line 2 is " in found[0]["message"]
    code, out, _ = _cli(root, monkeypatch, capsys, "check", "web.js", "--format", "json")
    assert not [v for v in json.loads(out)["violations"] if v["type"] == "rules_file"], out


@pytest.mark.parametrize("enforcement, where", [
    ({"enforcement": {"rules": 5}}, "enforcement.rules"),
    ({"enforcement": {"rules": [{"check_type": "sometimes"}]}}, "enforcement.rules[1].check_type"),
    ({"enforcement": {"rules": [{"check_type": "pre-write", "threshold": "high"}]}}, "enforcement.rules[1].threshold"),
    ({"enforcement": [1]}, "enforcement"),
])
def test_a_mistake_on_a_loosens_key_of_the_enforcement_file_makes_it_cannot_be_loaded(tmp_path, monkeypatch, capsys,
                                                                                         enforcement, where):
    root = _project(tmp_path, {".headrace/enforcement.json": json.dumps(enforcement, indent=1)})
    code, out, _ = _cli(root, monkeypatch, capsys, "check", "app.py", "--format", "json")
    answer = json.loads(out)
    found = [v for v in answer["violations"] if v["type"] == "rules_file"]
    assert (code, answer["risk_score"], len(found)) == (1, 100, 1), answer["violations"]
    assert ".headrace/enforcement.json" in found[0]["message"] and f"{where} at " in found[0]["message"], found
    code, out, _ = _cli(root, monkeypatch, capsys, "rules", "check")
    assert code == 1 and f"{where} at " in out, out
    from headrace.config import load_enforcement_config  # the file is not used: the default settings apply
    assert load_enforcement_config(root / ".headrace" / "enforcement.json") == {"rules": [], "enabled": True,
                                                                               "ignore_patterns": []}


@pytest.mark.parametrize("rules, words", [
    ("exemptions:\n  - pattern: app.py\n    reason: old\nsize:\n  max_file_lines: 400\nexemptions:\n  - pattern: x\n"
     "    reason: y\n", "duplicate key 'exemptions' (lines 1 and 6)"),
    ("size:\n  max_file_lines: 400\n  max_file_lines: 900\n", "duplicate key 'max_file_lines' (lines 2 and 3)"),
])
def test_a_duplicate_key_makes_the_rules_file_cannot_be_parsed(tmp_path, monkeypatch, capsys, rules, words):
    """C03-7: YAML says the keys of a mapping are unique; the last one no longer wins without a word"""
    root = _project(tmp_path, {".headrace/rules.yaml": rules})
    code, out, _ = _cli(root, monkeypatch, capsys, "check", "app.py", "--format", "json")
    answer = json.loads(out)
    found = [v for v in answer["violations"] if v["type"] == "rules_file"]
    assert (code, answer["risk_score"], len(found)) == (1, 100, 1) and words in found[0]["message"], found


def test_a_duplicate_key_of_the_enforcement_file_makes_it_cannot_be_parsed(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, {".headrace/enforcement.json":
                               '{"enforcement": {"enabled": true,\n "enabled": false}}\n'})
    code, out, _ = _cli(root, monkeypatch, capsys, "check", "app.py", "--format", "json")
    answer = json.loads(out)
    found = [v for v in answer["violations"] if v["type"] == "rules_file"]
    assert (code, len(found)) == (1, 1) and "duplicate key 'enabled'" in found[0]["message"], found


# Each case of a TIGHTENS key: the rules file and the words of its warning, which keeps its fallback
KEPT = {
    "an exemption without reason": ("exemptions:\n  - pattern: app.py\n", "has no reason, skipped"),
    "naming.ignore": ("naming:\n  ignore: 5\n", "naming.ignore should be a string or a list of strings"),
    "scope": ("scope: 5\n", "scope should be a non-empty list of glob patterns"),
    "duplication.enabled (on by default)": ("duplication:\n  enabled: maybe\n", "duplication.enabled should be true"),
    "enforcement.enabled (a blocking switch, read as blocking)": ("enforcement:\n  enabled: maybe\n",
                                                                  "enabled should be true or false, treated as true"),
    "size.max_score (its default is the top of its range)": ("size:\n  max_score: 500\n",
                                                             "size.max_score should be an integer from 0 to 100"),
    "scan.js_aliases (on by default)": ("scan:\n  js_aliases: maybe\n", "scan.js_aliases should be true or false"),
    "a family's soft threshold not below its limit (dropping it checks as much)": (
        "languages:\n  python:\n    size:\n      max_file_lines: 400\n      warn_file_lines: 450\n",
        "languages.python.size.warn_file_lines should be a positive integer less than max_file_lines (400)"),
    "a soft threshold not below its limit (dropping it checks as much)": (
        "size:\n  max_file_lines: 400\n  warn_file_lines: 450\n", "size.warn_file_lines should be a positive integer less "
        "than max_file_lines (400), ignored"),
    # the one item of the three lists that warns (the designer's Ruled 4 of 2026-12-23): an exclusion with a note
    "a scope item that is an exclusion with a note": (
        "scope:\n  - app.py\n  - '!gen/**': made\n", "an exclusion that is no glob, dropped"),
}


@pytest.mark.parametrize("name", sorted(KEPT))
def test_a_mistake_on_a_tightens_key_keeps_its_fallback(tmp_path, monkeypatch, capsys, name):
    text, words = KEPT[name]
    root = _project(tmp_path, {".headrace/rules.yaml": text})
    code, out, err = _cli(root, monkeypatch, capsys, "check", "app.py", "--format", "json")
    answer = json.loads(out)
    assert not [v for v in answer["violations"] if v["type"] == "rules_file"], answer["violations"]
    assert words in err, err


def test_an_exemption_without_checks_that_holds_a_key_it_does_not_read_is_dropped(tmp_path, monkeypatch, capsys):
    """C04-5 and the designer's answer 5 (a): a misspelt checks would exempt the file from every check; the loader
    drops the entry (the strict side), and rules check reports it as an error"""
    root = _project(tmp_path, {".headrace/rules.yaml": "exemptions:\n  - pattern: app.py\n    reason: old\n"
                                                       "    chekcs: [naming]\n",
                               "BadName.py": "def BadFunction():\n    return 1\n"})
    code, out, _ = _cli(root, monkeypatch, capsys, "rules", "check")
    assert code == 1 and "error: rules file .headrace/rules.yaml: exemption app.py" in out, out
    from headrace.config import ConfigManager
    assert ConfigManager(str(root)).get_exemptions() == []


def test_every_row_has_its_on_wrong():
    assert {key.path: key.on_wrong for key in config_keys.ROWS if key.on_wrong not in config_keys.ON_WRONG} == {}


def test_a_section_s_on_wrong_is_derived_from_its_keys():
    """A section or a list of entries LOOSENS when a key below it does, or is a blocking switch (a section of the
    wrong shape drops the strict value with it); it is never written by hand"""
    for key in config_keys.ROWS:
        below = [other for other in config_keys.ROWS
                 if other.path.startswith(key.path + ".") or other.path.startswith(key.path + "[].")]
        if below:
            expected = config_keys.LOOSENS if any(other.on_wrong == config_keys.LOOSENS or other.blocking_switch
                                                  for other in below) else config_keys.TIGHTENS
            assert key.on_wrong == expected, key.path
            assert key.path not in config_keys._ON_WRONG_BY_HAND, key.path


@pytest.mark.parametrize("path, on_wrong", [
    ("size.severity", "loosens"), ("size.max_file_lines", "loosens"), ("size.max_nesting", "loosens"),
    ("unused_imports.enabled", "loosens"), ("duplication.enabled", "tightens"), ("naming.ignore", "tightens"),
    ("enforcement.enabled", "tightens"), ("second_opinion.required", "tightens"), ("second_opinion", "loosens"),
    ("exemptions", "tightens"), ("layers", "loosens"), ("size.max_score", "tightens"),
])
def test_the_column_of_some_rows(path, on_wrong):
    assert config_keys.row(path).on_wrong == on_wrong


def test_no_module_but_config_not_read_calls_refuse():
    """The one decision (the lead's ruling on the count, point 1): config_not_read asks the column and calls refuse;
    a site hands its key, value and place, and decides nothing"""
    callers = []
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", None)) == "refuse":
                callers.append(path.relative_to(SRC).as_posix())
    assert set(callers) == {"config_not_read.py"}, callers


def test_key_line_finds_a_key_an_item_and_says_none_where_it_cannot():
    from headrace.yaml_reading import key_line
    text = "a:\n  b:\n    - x\n    - c: 1\n"
    assert key_line(text, ("a", "b", 1, "c")) == 4 and key_line(text, ("a", "b", 0)) == 3
    assert key_line(text, ("a", "nothing")) == 1 and key_line("a: [\n", ("a",)) is None
