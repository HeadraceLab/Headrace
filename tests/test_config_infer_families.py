"""Step D3 of rules per language (design 0.3.3, 2.1 and section 6, row "Templates"; the designer's answers C6 and C7):
a language's standard template writes its own family's rules in full, in a project of several families into that
family's file (or section with --single-file); it is refused with a message when its family is not one of the
project's languages; in a project of one family it writes the shared file, as before. A framework template stays
shared. The defect that the template's language was ignored (the primary's naming written whatever the template) is
repaired."""
import sys

import pytest
import yaml

from headrace import Headrace, cli
from headrace.checkers.naming import NamingChecker
from headrace.cli_init_families import family_file_rules  # a family's rules but its size limits (design D)
from headrace.config_infer_families import TEMPLATE_NOT_A_PROJECT_FAMILY
from headrace.rule_ui import RuleUI, template_family
from headrace.tools.refactor_tools import GenerateRulesTool
from test_cli_init_families import CPP, GO, JVM, PYTHON, _body, _family_files, _write, controlled_path  # noqa: F401


def _init(monkeypatch, capsys, root, *flags):
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", *flags])
    capsys.readouterr()
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.mark.parametrize("template, family", [
    ("python_standard", "python"), ("javascript_standard", "js"), ("jvm_standard", "jvm"), ("go_standard", "go"),
    ("rust_standard", "rust"), ("php_standard", "php"), ("csharp_standard", "csharp"), ("swift_standard", "swift"),
    ("cpp_standard", "cpp"), ("r_standard", "r"), ("strict", None), ("django", None), ("r_package", None), (None, None)])
def test_each_language_s_standard_template_names_its_family(template, family):
    assert template_family(template) == family
    assert {template_family(t.name) for t in RuleUI.TEMPLATES if t.category == "language"} == set(
        ("python", "js", "jvm", "go", "rust", "php", "csharp", "swift", "cpp", "r"))


def test_in_a_project_of_several_families_the_template_writes_its_family_s_file_in_full(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO)
    plain = _write(tmp_path / "q", PYTHON, GO)
    code, out, _ = _init(monkeypatch, capsys, root, "--template", "go_standard")
    assert code == 0 and _family_files(root) == ["rules.go.yaml"]
    assert _body(root / ".headrace" / "rules.go.yaml")["naming"] == NamingChecker.default_naming("go")
    first = (root / ".headrace" / "rules.go.yaml").read_text(encoding="utf-8").splitlines()[0]
    assert "family go," in first  # go says what it holds (R3-17) and "template go_standard" in first
    assert not [line for line in out.splitlines() if line.startswith("no family file")]  # python is the primary
    # the defect repaired: the shared file holds what plain init writes, not Go's naming as the primary's
    _init(monkeypatch, capsys, plain)
    # design D: go's size limits are in its family file either way (the designer's ruling 3)
    assert _body(root / ".headrace" / "rules.yaml") == _body(plain / ".headrace" / "rules.yaml")


def test_with_single_file_the_template_writes_its_family_s_section_in_full(tmp_path, monkeypatch, capsys):
    """Another project family's template (R3-20: the primary family's writes into the shared file)"""
    root = _write(tmp_path / "p", PYTHON, GO)
    code, _, _ = _init(monkeypatch, capsys, root, "--template", "go_standard", "--single-file")
    assert code == 0 and _family_files(root) == []
    rules = _body(root / ".headrace" / "rules.yaml")
    assert family_file_rules(rules["languages"]) == {"go": {"naming": NamingChecker.default_naming("go")}}
    assert "template go_standard" in (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8").split(
        "languages:", 1)[1]


def test_the_inferred_styles_of_the_template_s_family_stay_over_its_naming(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, CPP)
    _init(monkeypatch, capsys, root, "--template", "cpp_standard")
    assert _body(root / ".headrace" / "rules.cpp.yaml")["naming"] == {
        **NamingChecker.default_naming("cpp"), "functions": "snake_case"}


def test_in_a_project_of_several_families_a_template_whose_family_is_no_project_language_is_refused(
        tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO)
    code, out, err = _init(monkeypatch, capsys, root, "--template", "rust_standard")
    assert code == 2 and not (root / ".headrace").exists()
    message = TEMPLATE_NOT_A_PROJECT_FAMILY.format(template="rust_standard", family="rust", languages="python, go",
                                                   fits="python_standard or go_standard", names="rust")
    assert err.splitlines() == [f"error: {message}"]
    assert GenerateRulesTool().execute_tool(Headrace(str(root)), {"template": "rust_standard"}) == {"error": message}


def test_in_a_project_of_one_family_another_family_s_template_is_refused(tmp_path, monkeypatch, capsys):
    """The designer's answer 35 (B) and the lead's ruling Q35, replacing answer C6's "as today": a project of one family
    refuses another family's standard template as one of several does, and nothing is written. Mutant: a project of
    one family takes any template (main)"""
    root = _write(tmp_path / "p", PYTHON)
    code, out, err = _init(monkeypatch, capsys, root, "--template", "go_standard")
    message = TEMPLATE_NOT_A_PROJECT_FAMILY.format(template="go_standard", family="go", languages="python",
                                                   fits="python_standard", names="go")
    assert code == 2 and err.splitlines() == [f"error: {message}"] and not (root / ".headrace").exists()
    with pytest.raises(ValueError) as raised:
        Headrace(str(root)).generate_rules(template="go_standard")
    assert str(raised.value) == message


def test_in_a_project_of_one_family_its_own_template_writes_the_shared_file_as_before(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON)
    code, _, _ = _init(monkeypatch, capsys, root, "--template", "python_standard")
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert code == 0 and _family_files(root) == []
    assert text.startswith("# Headrace rules file, created by headrace init from the template python_standard\n")
    assert family_file_rules(yaml.safe_load(text).get("languages") or {}) == {}


def test_a_framework_template_stays_shared(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, {"manage.py": "import django\n"})
    code, _, _ = _init(monkeypatch, capsys, root, "--template", "django")
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert code == 0 and _family_files(root) == ["rules.go.yaml"]  # go's size limits alone (design D)
    assert list(_body(root / ".headrace" / "rules.go.yaml")) == ["size"]
    assert text.startswith("# Headrace rules file, created by headrace init from the template django\n")


def test_generate_rules_with_the_template_gives_its_family_s_rules_under_languages(tmp_path):
    root = _write(tmp_path / "p", PYTHON, GO)
    rules = Headrace(str(root)).generate_rules(template="go_standard")
    assert family_file_rules(rules["languages"]) == {"go": {"naming": NamingChecker.default_naming("go")}}
    assert rules["naming"] == Headrace(str(root)).generate_rules()["naming"]


@pytest.mark.parametrize("parts, template, message", [
    ((PYTHON, GO), "javascript_standard", TEMPLATE_NOT_A_PROJECT_FAMILY.format(
        template="javascript_standard", family="js = JavaScript + TypeScript", languages="python, go",
        fits="python_standard or go_standard", names="javascript or typescript")),
    ((PYTHON, GO, JVM), "rust_standard", TEMPLATE_NOT_A_PROJECT_FAMILY.format(
        template="rust_standard", family="rust", languages="python, go, jvm = Java + Kotlin",
        fits="python_standard or go_standard or jvm_standard", names="rust"))], ids=["js", "jvm"])
def test_the_refusal_says_what_a_family_of_two_languages_holds(tmp_path, monkeypatch, capsys, parts, template, message):
    """Design 4 and answer G7, T-37 (review of D3, finding 3)"""
    root = _write(tmp_path / "p", *parts)
    code, _, err = _init(monkeypatch, capsys, root, "--template", template)
    assert code == 2 and err.splitlines() == [f"error: {message}"]
    assert "js = JavaScript + TypeScript" in message or "jvm = Java + Kotlin" in message


P07 = {".headrace/rules.yaml": "language: [python, go, javascript]\n", "app/main.py": "def run():\n    return 1\n",
       "svc/main.go": "package main\n\nfunc Main() {}\n", "web/app.js": "function run() { return 1; }\n"}


def test_generate_rules_goes_by_the_families_the_scan_records_as_init_does(tmp_path, monkeypatch, capsys):
    """Review of D3, finding 5, and R3-19: a rules file whose language key names three families while the scan finds
    other ones. The families with files are the scan's, for generate_rules as for init: here python alone, since
    Python and JS/TS wherever the scan finds their files count only for what the user names (the designer's answer
    Q11 of 2026-11-24). The ruling Q35: a family the key names counts for its own template, as its family's rules
    (go_standard under languages, and init keeping the file writes rules.go.yaml); init --force replaces the key, so
    there go_standard is refused naming --force, and rust_standard, which the key does not name, is refused alike"""
    root = _write(tmp_path / "p", P07)
    guard = Headrace(str(root))
    assert guard.languages == ("python", "go", "javascript")
    assert list(family_file_rules(guard.generate_rules(template="go_standard")["languages"])) == ["go"]
    assert list(family_file_rules(GenerateRulesTool().execute_tool(Headrace(str(root)), {"template": "go_standard"})[
        "languages"])) == ["go"]
    assert "error" in GenerateRulesTool().execute_tool(Headrace(str(root)), {"template": "rust_standard"})
    for template, forced in (("go_standard", True), ("rust_standard", False)):
        code, _, err = _init(monkeypatch, capsys, root, "--force", "--template", template)
        assert code == 2 and ("--force" in err) is forced
    code, _, err = _init(monkeypatch, capsys, root, "--template", "go_standard")
    assert code == 0 and "error" not in err and _family_files(root) == ["rules.go.yaml"]
