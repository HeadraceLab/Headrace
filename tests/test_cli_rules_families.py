"""Step D3 of rules per language (design 0.3.3, 2.1, 2.2 and section 6, row "rules check"; traceability T-06, T-12,
T-52): headrace rules check prints, for each language family of the project, what the family holds, which source each
section in effect comes from, and every per-language key with its value in effect, its source, and the reach of the
shared value, so the built-in defaults become visible. A project with family rules (a languages entry or a family file
written) gets the view from plain rules check; a project without family rules gets main's output, byte for byte, and
the view with --families (the designer's first rule)."""
import json
import sys

import pytest

from headrace.config_keys import size_default

from headrace import cli
from headrace.cli_rules import lint_rules
from headrace.config_keys import FAMILY_SECTIONS, family_keys, row
from headrace.languages import FAMILY_NAMES
from test_cli_init_families import GO, PYTHON, _write

# The keys of duplicate bodies the view names after the other keys of duplication (S0 fact A-30)
CONTENT_VIEW_KEYS = ["duplication.content.enabled", "duplication.content.severity"]
SHARED = "naming: {functions: snake_case}\nsize: {max_file_lines: 400}\n"


def _is_view(message: str) -> bool:
    from headrace.languages import family_label
    return message.startswith(("family ", "primary family ", "layers: ")) or any(
        message.startswith(f"{family_label(family)}: ") and " = " in message for family in FAMILY_NAMES)


def _view(root, *extra, families=True) -> list:
    return [f["message"] for f in lint_rules(root, *extra, families=families) if _is_view(f["message"])]


def _lines(view, family):
    return [line for line in view if line.startswith(f"{family}: ")]


@pytest.fixture
def project(tmp_path):
    return _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.yaml": SHARED,
                                               ".headrace/rules.go.yaml": "size: {max_function_lines: 80}\n"})


@pytest.mark.parametrize("family_rules", [
    {".headrace/rules.go.yaml": "size: {max_function_lines: 80}\n"},
    {".headrace/rules.yaml": SHARED + "languages:\n  go: {size: {max_function_lines: 80}}\n"}],
    ids=["family-file", "languages"])
def test_a_project_with_family_rules_gets_one_line_per_family_and_the_view_with_the_option(tmp_path, family_rules):
    """The designer's third reply, D3 point 1 (R3-15): by default one line per family that has rules; the full view
    with --families (before: the full view by default, D3's C2)"""
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.yaml": SHARED}, family_rules)
    plain, asked = lint_rules(root), lint_rules(root, families=True)
    lines = [f["message"] for f in plain if _is_view(f["message"])]
    assert len(lines) == 1 and lines[0].startswith("family go: rules from .headrace/rules.")
    assert [m for m in _view(root) if m.startswith("family ")][1].startswith("family go: naming from ")
    # the lines come after every other finding, and the other findings are the same with the option
    for findings in (plain, asked):
        first = next(i for i, f in enumerate(findings) if _is_view(f["message"]))
        assert all(_is_view(f["message"]) for f in findings[first:])
    assert [f for f in plain if not _is_view(f["message"])] == [f for f in asked if not _is_view(f["message"])]


@pytest.mark.parametrize("files", [{".headrace/rules.yaml": SHARED}, {},
                                   {".headrace/rules.yaml": SHARED + "languages:\n  go: {}\n"}],
                         ids=["shared-file", "no-rules-file", "empty-entry"])
def test_a_project_without_family_rules_gets_no_view_without_the_option(tmp_path, files):
    """An entry that writes no key is no family rules for the composition (config_family.has_family_rules), as for
    thresholds.sources and by_family"""
    root = _write(tmp_path / "p", PYTHON, GO, files)
    plain = lint_rules(root)
    assert not any(_is_view(f["message"]) for f in plain)
    assert [f for f in lint_rules(root, families=True) if not _is_view(f["message"])] == plain


def test_each_family_of_the_project_has_its_header_naming_what_it_holds_and_each_section_s_source(project):
    view = _view(project)
    headers = [line for line in view if line.startswith("family ")]
    assert headers[0].startswith("family python (primary): naming from .headrace/rules.yaml, built-in "
                                 "defaults; size from .headrace/rules.yaml, built-in defaults; duplication from built-in "
                                 "defaults")
    assert headers[1].startswith("family go: naming from built-in defaults; size from .headrace/rules.go.yaml, "
                                 ".headrace/rules.yaml, built-in defaults")
    assert len(headers) == 2


def test_every_per_language_key_with_an_effect_for_the_family_has_a_line(project):
    view = _view(project)
    for family in ("python", "go"):
        expected = [path for section in FAMILY_SECTIONS for path in
                    [f"{section}.{key}" for key in family_keys(section)] + CONTENT_VIEW_KEYS * (section == "duplication")
                    if family in row(path).families or path == "size.max_class_methods"]  # its state, ruling 12
        assert [line.split(" = ", 1)[0].split(": ", 1)[1] for line in _lines(view, family)] == expected


def test_the_built_in_defaults_are_visible_with_the_reach_of_the_shared_value(project):
    go = _lines(_view(project), "go")
    assert ("go: naming.functions = MixedCaps (built-in defaults; reach primary: the shared value reaches the files of "
            "python)") in go
    assert f"go: size.max_function_lines = 80 (.headrace/rules.go.yaml; the family's own value governs; the family's " \
        f"built-in value is {size_default('max_function_lines', 'go')})" \
        in go
    assert "go: size.max_file_lines = 400 (.headrace/rules.yaml; reach all: the shared value reaches every family)" in go
    assert ("go: test_presence.patterns = not set: the built-in test file conventions of the family (built-in "
            "defaults; reach primary+py/js: the shared value reaches the files of python and js = JavaScript + "
            "TypeScript)") in go
    python = _lines(_view(project), "python")
    assert ("python: naming.functions = snake_case (.headrace/rules.yaml; reach primary: the shared value reaches the "
            "files of python)") in python
    assert "python: naming.files = snake_case (built-in defaults; reach primary: the shared value reaches the files " \
        "of python)" in python
    assert "python: naming.ignore = not set (built-in defaults; reach all: the shared value reaches every family)" \
        in python


def test_the_view_also_shows_a_project_without_family_rules(tmp_path):
    root = _write(tmp_path / "p", PYTHON, GO)
    view = _view(root)
    assert "family go: naming from built-in defaults; size from built-in defaults; duplication from built-in " \
        "defaults; test_presence from built-in defaults; dependency_cycles from built-in defaults; forbidden_patterns " \
        "from built-in defaults" in view


def test_the_cli_option_in_text_and_json(project, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(project), "--families"])
    assert cli.main() == 0
    out = capsys.readouterr().out.splitlines()
    assert any(line.startswith("info: family go: naming from built-in defaults; size from .headrace/rules.go.yaml, "
                               ".headrace/rules.yaml, built-in defaults") for line in out)
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(project), "--families", "--format", "json"])
    assert cli.main() == 0
    findings = json.loads(capsys.readouterr().out)
    assert {"level": "info", "message": "go: size.max_function_lines = 80 (.headrace/rules.go.yaml; the family's own "
                                        "value governs; the family's built-in value is "
                                        f"{size_default('max_function_lines', 'go')})", "file": None} in findings


R_PROJECT = {"DESCRIPTION": "Package: demo\nVersion: 0.1\n", "R/a.R": "f <- function(x) {\n  x\n}\n"}


@pytest.mark.parametrize("family_file", [None, "r: {side_effects: 7}\n"], ids=["shared", "invalid-in-family-file"])
def test_each_r_key_has_the_source_of_the_level_that_set_it(tmp_path, family_file):
    """Review of D3, finding 6, and answer G2 (every value has its own source): with an r section in the shared file,
    only the keys it writes have it as their source; the others are built-in defaults, also a key whose value in R's
    family file is not valid and falls back"""
    from headrace import Headrace
    files = {**R_PROJECT, ".headrace/rules.yaml": "r: {closure_writes: true}\n"}
    if family_file:
        files[".headrace/rules.r.yaml"] = family_file
    root = _write(tmp_path / "p", files)
    sources = Headrace(str(root)).rules_for("R/a.R").sources
    r_sources = {key: source for key, source in sources.items() if key.startswith("r.")}
    assert r_sources.pop("r.closure_writes") == ".headrace/rules.yaml"
    assert set(r_sources.values()) == {"built-in defaults"} and "r.side_effects" in r_sources
    view = _view(root)
    assert "r: r.closure_writes = true (.headrace/rules.yaml; reach all: the shared value reaches every family)" in view
    assert "r: r.side_effects = [] (built-in defaults; reach all: the shared value reaches every family)" in view
