"""Step D4 of rules per language (the designer's third reply, D3 points 1 and 10; rows R3-15 and R3-24): by default
rules check adds one line per family that has rules (a source, R3-00), naming its source and the option; rules check
--families prints the full view for any project, and the view names where it took the primary family from (the scan,
or the language key) and that a check started with --language or HEADRACE_LANGUAGE may differ. A project without family
rules gets main's output, byte for byte."""
import sys

import pytest

from headrace import cli
from headrace.cli_rules import lint_rules
from test_cli_init_families import GO, PYTHON, _write

JS = {"web/app.js": "function run() { return 1; }\n"}
OPTION = "the view: rules check --families"


def _messages(root, families=False):
    return [f["message"] for f in lint_rules(root, families=families)]


def test_the_default_is_one_line_per_family_that_has_rules(tmp_path):
    root = _write(tmp_path / "p", PYTHON, GO, JS, {
        ".headrace/rules.yaml": "size: {max_file_lines: 400}\nlanguages:\n  js: {naming: {files: kebab-case}}\n"
                              "  python: {unused_imports: {nope: 1}}\n",  # no key with an effect: no source
        ".headrace/rules.go.yaml": "size: {max_function_lines: 80}\n"})
    messages = _messages(root)
    lines = [m for m in messages if m.startswith(("family ", "primary family "))]
    assert lines == [f"family js = JavaScript + TypeScript: rules from .headrace/rules.yaml: languages.js; {OPTION}",
                     f"family go: rules from .headrace/rules.go.yaml; {OPTION}"]
    assert messages[-2:] == lines  # after every other finding
    assert not [m for m in messages if ": naming.functions = " in m]  # no key line of the view by default
    assert "rules file of the family go: .headrace/rules.go.yaml" in messages  # D2's info is kept (reading 5)


def test_the_option_prints_the_full_view_in_place_of_the_lines(tmp_path):
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.go.yaml": "size: {max_function_lines: 80}\n"})
    messages = _messages(root, families=True)
    assert not [m for m in messages if m.endswith(OPTION)]
    assert any(m.startswith("family go: naming from ") for m in messages)
    assert any(m.startswith("go: size.max_function_lines = 80 (.headrace/rules.go.yaml; ") for m in messages)


BASIS = ("primary family {family}: taken from {basis}; a check started with --language or HEADRACE_LANGUAGE may take "
         "another")


@pytest.mark.parametrize("shared, family, basis", [
    (None, "python", "the scan"),
    ("size: {max_file_lines: 400}\n", "python", "the scan"),
    ("language: [go, python]\n", "go", "the language key of .headrace/rules.yaml"),
])
def test_the_view_names_where_it_took_the_primary_family_from(tmp_path, shared, family, basis):
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.yaml": shared} if shared else {})
    messages = _messages(root, families=True)
    view = [m for m in messages if m.startswith(("family ", "primary family "))]
    assert view[0] == BASIS.format(family=family, basis=basis)
    assert any(line.startswith(f"family {family} (primary): ") for line in view[1:])


# rules check of a project without family rules, as main 8e0761d6 prints it (taken from main's tree, R1/scratch/d4)
MAIN_TEXT = [
    "info: rules file: .headrace/rules.yaml",
    "info: no enforcement configuration, the built-in enforcement rules apply",
    "info: the layer dependency check is off because no layers are configured",
]


@pytest.mark.parametrize("files", [{".headrace/rules.yaml": "size: {max_file_lines: 400}\n"},
                                   {".headrace/rules.yaml": "size: {max_file_lines: 400}\nlanguages:\n  go: {}\n"},
                                   {".headrace/rules.yaml": "size: {max_file_lines: 400}\n",
                                    ".headrace/rules.go.yaml": "size: {max_class_methods: 9}\n"}],
                         ids=["shared-file", "empty-entry", "no-effect-file"])
def test_without_family_rules_the_default_output_is_main_s(tmp_path, monkeypatch, capsys, files):
    """The first two byte for byte as main 8e0761d6 prints them; the third (a family file with only a key without
    effect) printed the view on main, and now prints main's lines with the file's info and warning (R3-22)"""
    root = _write(tmp_path / "p", PYTHON, GO, files)
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(root)])
    capsys.readouterr()
    cli.main()
    out = capsys.readouterr().out.splitlines()[1:]  # the first line names the version and the package's directory
    from test_rules_check_version import _extra_lines  # second without the extra (class-methods-check, NS4)
    assert out[:len(_extra_lines())] == _extra_lines()
    out = out[len(_extra_lines()):]
    family_file = ["info: rules file of the family go: .headrace/rules.go.yaml"] if len(files) == 2 else []
    warning = ["warning: .headrace/rules.go.yaml: size.max_class_methods has no effect for the files of the family go"] \
        if len(files) == 2 else []
    assert out == MAIN_TEXT[:1] + family_file + MAIN_TEXT[1:] + warning


def test_what_init_writes_points_to_the_option_that_prints_the_view():
    """The header of a family file and the comment of a section name the command that prints the rules in effect,
    which is now rules check --families (R3-15)"""
    from headrace.cli_init_families import family_file_text, languages_section_text
    assert "the built-in defaults included: headrace rules check --families\n" in family_file_text("go", {"size": {}})
    section = languages_section_text({"go": {"naming": {"functions": "camelCase"}, "size": {"max_file_lines": 9}}})
    assert "the rules in effect for each family: headrace rules check --families\n" in section
