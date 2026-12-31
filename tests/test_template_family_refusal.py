"""The designer's answer 35 (B) of 2026-11-27, as the lead's ruling Q35 of 2026-11-28 builds it: a language's standard
template is refused where the project does not have its family, in a project of one family as in one of several
(exit 2 in init, ValueError in generate_rules, {"error": ...} in the MCP tool; nothing written).

The project's families for this one question: (a) the families with files (scanned_languages, unchanged); (b) the
family of a language the project names, only when the template names it (for the API and the tool the guard's named
languages; for init the language key of the rules file it keeps, never under --force), written as its family's rules;
(c) without (a) and (b), the primary's family when a marker or a name decides it, and every template as today when
nothing does (the detection's last-line fallback). Each test names the mutant it kills."""
import sys

import pytest
import yaml

from headrace import Headrace, cli
from headrace.cli_init_families import family_file_rules  # a family's rules but its size limits (design D)
from headrace.tools.refactor_tools import GenerateRulesTool
from test_cli_init_families import _family_files, _write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)

MESSAGE = ("the template {template} writes the rules of the family {family}, which is not one of this project's "
           "languages ({languages}): use {fits}, or name {names} in the language key of the rules file")
FORCED = ("the template {template} writes the rules of the family {family}, which is not one of this project's "
          "languages ({languages}): use {fits}, run init without --force (--force replaces the rules file and the "
          "language key that names {names}), or name {names} in the language key of the rules file")
PY = {"pyproject.toml": "[project]\nname = 'p'\n", "app/main.py": "def run():\n    return 1\n"}
KEY = {".headrace/rules.yaml": "language: [python, go]\n"}
GO_SUB = {"svc/go.mod": "module example.com/svc\n\ngo 1.21\n", "svc/main.go": "package main\n\nfunc Main() {}\n"}
PKG_GO = {"package.json": "{\"name\": \"x\"}\n", **GO_SUB}
MODES = [(), ("--force",), ("--single-file",), ("--force", "--single-file")]
LANGUAGE_TEMPLATES = ["python_standard", "javascript_standard", "jvm_standard", "go_standard", "rust_standard",
                      "php_standard", "csharp_standard", "swift_standard", "cpp_standard", "r_standard"]
GO_IN_PYTHON = MESSAGE.format(template="go_standard", family="go", languages="python", fits="python_standard",
                              names="go")


def _run(monkeypatch, capsys, root, *flags):
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", *flags])
    capsys.readouterr()
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _api(root, template, language=None):
    """generate_rules' families under languages (their rules but the size limits, design D), or its refusal"""
    try:
        return sorted(family_file_rules(Headrace(str(root), language=language).generate_rules(template=template).get(
            "languages") or {}))
    except ValueError as error:
        return str(error)


def _tool(guard, template):
    result = GenerateRulesTool().execute_tool(guard, {"template": template})
    return result["error"] if "error" in result else sorted(family_file_rules(result.get("languages") or {}))


def _refused_everywhere(monkeypatch, capsys, root, template, message, modes=MODES):
    """init refuses in every mode with message, writing nothing; the API and the MCP tool give the same words"""
    before = sorted(path.name for path in root.rglob("*"))
    for mode in modes:
        code, _, err = _run(monkeypatch, capsys, root, "--template", template, *mode)
        assert (code, err.splitlines()) == (2, [f"error: {message}"]), mode
        assert sorted(path.name for path in root.rglob("*")) == before
    assert _api(root, template) == message
    assert _tool(Headrace(str(root)), template) == message


def _first_line(root, name="rules.yaml"):
    return (root / ".headrace" / name).read_text(encoding="utf-8").splitlines()[0]


# ---------- R1, R2: a project of one family ----------

def test_a_foreign_template_is_refused_in_a_project_of_one_family(tmp_path, monkeypatch, capsys):
    """Mutant: a project of one family takes any template (main)"""
    root = _write(tmp_path / "p", PY)
    _refused_everywhere(monkeypatch, capsys, root, "go_standard", GO_IN_PYTHON)


@pytest.mark.parametrize("mode", MODES, ids=["plain", "force", "single-file", "force-single-file"])
def test_the_project_s_own_template_writes_the_shared_file_as_today(tmp_path, monkeypatch, capsys, mode):
    root = _write(tmp_path / "p", PY)
    code, _, err = _run(monkeypatch, capsys, root, "--template", "python_standard", *mode)
    assert code == 0 and not err and "python_standard" in _first_line(root) and _family_files(root) == []
    assert _api(root, "python_standard") == [] == _tool(Headrace(str(root)), "python_standard")


# ---------- R3 to R6: the family a project names ----------

def test_a_kept_rules_file_naming_the_family_gets_the_template_as_its_family_s_rules(tmp_path, monkeypatch, capsys):
    """The ruling's flow: the shared file is left unchanged and the Go family's rules are written in its family file.
    Mutants: the kept file's key does not count (refused); the template written into the shared rules"""
    from headrace.cli_init_families import FAMILY_TEMPLATE_FIRST_LINE
    root = _write(tmp_path / "p", PY, KEY)
    code, out, err = _run(monkeypatch, capsys, root, "--template", "go_standard")
    assert code == 0 and not err and _family_files(root) == ["rules.go.yaml"]
    assert (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8") == KEY[".headrace/rules.yaml"]
    assert _first_line(root, "rules.go.yaml") == FAMILY_TEMPLATE_FIRST_LINE.format(family="go", template="go_standard")
    assert "created .headrace/rules.go.yaml" in out.splitlines()
    body = yaml.safe_load((root / ".headrace" / "rules.go.yaml").read_text(encoding="utf-8"))
    assert body["naming"]["functions"] == "MixedCaps"


def test_the_api_and_the_tool_read_the_key_alike(tmp_path):
    """Mutant: the guard's named languages do not count"""
    root = _write(tmp_path / "p", PY, KEY)
    rules = Headrace(str(root)).generate_rules(template="go_standard")
    assert list(family_file_rules(rules["languages"])) == ["go"] and rules["languages"]["go"]["naming"]["functions"] == (
        "MixedCaps")
    assert rules["naming"].get("functions") != "MixedCaps"  # the shared rules are written as without the template
    assert _tool(Headrace(str(root)), "go_standard") == ["go"]


@pytest.mark.parametrize("mode", [("--force",), ("--force", "--single-file")], ids=["force", "force-single-file"])
def test_under_force_the_key_does_not_count_and_the_message_names_force(tmp_path, monkeypatch, capsys, mode):
    """Mutants: the key counts under --force (A7R-2); the plain message under --force"""
    root = _write(tmp_path / "p", PY, KEY)
    code, _, err = _run(monkeypatch, capsys, root, "--template", "go_standard", *mode)
    assert code == 2 and err.splitlines() == ["error: " + FORCED.format(
        template="go_standard", family="go", languages="python", fits="python_standard", names="go")]
    assert (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8") == KEY[".headrace/rules.yaml"]
    assert _family_files(root) == []


def test_force_beside_a_file_that_does_not_name_the_family_gives_the_plain_message(tmp_path, monkeypatch, capsys):
    """Mutant: every refusal under --force names --force"""
    root = _write(tmp_path / "p", PY, {".headrace/rules.yaml": "language: python\n"})
    code, _, err = _run(monkeypatch, capsys, root, "--force", "--template", "go_standard")
    assert code == 2 and err.splitlines() == [f"error: {GO_IN_PYTHON}"]


def test_the_language_argument_and_headrace_language_name_the_family(tmp_path, monkeypatch):
    """Mutant: only the rules file's key counts"""
    from headrace import mcp_server
    root = _write(tmp_path / "p", PY)
    assert _api(root, "go_standard", language="python,go") == ["go"]
    monkeypatch.setenv("HEADRACE_LANGUAGE", "python,go")
    monkeypatch.delenv("HEADRACE_CONFIG", raising=False)
    assert _tool(mcp_server._guard_at(str(root)), "go_standard") == ["go"]


def test_a_named_family_counts_only_for_its_own_template(tmp_path, monkeypatch, capsys):
    """(b) counts only when the template names the family: rust_standard stays refused beside a key naming go.
    Mutant: every named family counts"""
    root = _write(tmp_path / "p", PY, KEY)
    message = MESSAGE.format(template="rust_standard", family="rust", languages="python", fits="python_standard",
                             names="rust")
    assert _api(root, "rust_standard") == message
    code, _, err = _run(monkeypatch, capsys, root, "--template", "rust_standard")
    assert code == 2 and err.splitlines() == [f"error: {message}"]


def test_a_kept_file_with_single_file_is_accepted_and_left_unchanged(tmp_path, monkeypatch, capsys):
    """The section would belong to the kept file, which init leaves unchanged without --force (the q35 report: points for the lead, point 2)"""
    root = _write(tmp_path / "p", PY, KEY)
    code, out, err = _run(monkeypatch, capsys, root, "--single-file", "--template", "go_standard")
    assert code == 0 and not err and _family_files(root) == []
    assert (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8") == KEY[".headrace/rules.yaml"]


# ---------- R7 to R9: no family with files ----------

@pytest.mark.parametrize("template", LANGUAGE_TEMPLATES + ["strict"])
def test_an_empty_directory_takes_every_template_as_today(tmp_path, monkeypatch, capsys, template):
    """Nothing decides the primary (the detection's last-line fallback). Mutant: the fallback primary counts"""
    root = tmp_path / "p"
    root.mkdir()
    code, _, err = _run(monkeypatch, capsys, root, "--template", template)
    assert code == 0 and "error" not in err and template in _first_line(root) and _family_files(root) == []
    assert _api(root, template) == [] == _tool(Headrace(str(root)), template)


UNDECIDED = ("no language was decided (no source file, no marker file, no language named): the template {template} "
             "is written as the project's rules; name the language in the language key of the rules file once the "
             "project has files")


@pytest.mark.parametrize("template", ["go_standard", "python_standard"])
def test_where_nothing_decides_the_language_the_template_comes_with_one_note(tmp_path, monkeypatch, capsys, template):
    """The designer's reply 8, item 4, and the lead's ruling on its place: one of generate_rules' notes, so that the
    API, the MCP tool and init carry the same words. Mutant: no note"""
    root = tmp_path / "p"
    root.mkdir()
    note = UNDECIDED.format(template=template)
    assert note in Headrace(str(root)).generate_rules(template=template)["notes"]
    assert note in GenerateRulesTool().execute_tool(Headrace(str(root)), {"template": template})["notes"]
    code, out, _ = _run(monkeypatch, capsys, root, "--template", template)
    assert code == 0 and [line for line in out.splitlines() if "no language was decided" in line] == [f"note: {note}"]


@pytest.mark.parametrize("files, template", [({}, "strict"), ({}, None), (PY, "python_standard"),
                                             ({"pyproject.toml": PY["pyproject.toml"]}, "python_standard"),
                                             ({".headrace/rules.yaml": "language: go\n"}, "go_standard")],
                         ids=["preset", "no-template", "python", "marker", "named"])
def test_no_other_project_gets_the_note(tmp_path, monkeypatch, capsys, files, template):
    """Mutant: the note for every template or every project. init keeps a rules file that names the language (under
    --force its key would not count, and nothing would decide)"""
    root = _write(tmp_path / "p", files)
    root.mkdir(exist_ok=True)
    assert not [n for n in Headrace(str(root)).generate_rules(template=template)["notes"] if "no language was" in n]
    code, out, _ = _run(monkeypatch, capsys, root, *(("--template", template) if template else ()))
    assert code == 0 and "no language was decided" not in out


def test_a_marked_primary_without_files_is_the_project_s_family(tmp_path, monkeypatch, capsys):
    """pyproject.toml alone: python_standard as today, go_standard refused. Mutant: a marker does not decide"""
    root = _write(tmp_path / "p", {"pyproject.toml": PY["pyproject.toml"]})
    _refused_everywhere(monkeypatch, capsys, root, "go_standard", GO_IN_PYTHON, modes=[()])
    code, _, err = _run(monkeypatch, capsys, root, "--template", "python_standard")
    assert code == 0 and "error" not in err and "python_standard" in _first_line(root)


def test_a_named_primary_without_files_is_the_project_s_family(tmp_path, monkeypatch, capsys):
    """The kept key decides the primary of an empty directory. Mutant: a name does not decide"""
    root = _write(tmp_path / "p", {".headrace/rules.yaml": "language: rust\n"})
    message = MESSAGE.format(template="go_standard", family="go", languages="rust", fits="rust_standard", names="go")
    assert _api(root, "go_standard") == message == _tool(Headrace(str(root)), "go_standard")
    code, _, err = _run(monkeypatch, capsys, root, "--template", "go_standard")
    assert code == 2 and err.splitlines() == [f"error: {message}"]
    assert _api(root, "rust_standard") == []


def test_a_root_package_json_beside_go_files(tmp_path, monkeypatch, capsys):
    """The families are {go}: go_standard as today into the shared file, javascript_standard refused.
    Mutant: the marked primary without files counts"""
    root = _write(tmp_path / "p", PKG_GO)
    message = MESSAGE.format(template="javascript_standard", family="js = JavaScript + TypeScript", languages="go",
                             fits="go_standard", names="javascript or typescript")
    _refused_everywhere(monkeypatch, capsys, root, "javascript_standard", message, modes=[()])
    code, _, err = _run(monkeypatch, capsys, root, "--template", "go_standard")
    assert code == 0 and "error" not in err and "go_standard" in _first_line(root) and _family_files(root) == []


# ---------- R10, R11: several families, other templates ----------

def test_the_refusal_in_a_project_of_several_families_lists_their_templates(tmp_path, monkeypatch, capsys):
    """Mutant: the message without the way out"""
    root = _write(tmp_path / "p", PY, GO_SUB)
    message = MESSAGE.format(template="rust_standard", family="rust", languages="python, go",
                             fits="python_standard or go_standard", names="rust")
    _refused_everywhere(monkeypatch, capsys, root, "rust_standard", message, modes=[()])
    code, _, err = _run(monkeypatch, capsys, root, "--template", "go_standard")
    assert code == 0 and _family_files(root) == ["rules.go.yaml"]


@pytest.mark.parametrize("template", ["strict", "relaxed", "go_layout", "django"])
@pytest.mark.parametrize("files", [PY, PKG_GO, {}], ids=["python", "package-json-go", "empty"])
def test_a_template_that_is_no_language_s_standard_template_is_written_as_today(tmp_path, monkeypatch, capsys,
                                                                               template, files):
    root = _write(tmp_path / "p", files)
    root.mkdir(exist_ok=True)
    code, _, err = _run(monkeypatch, capsys, root, "--template", template)
    assert code == 0 and "error" not in err and template in _first_line(root) and _family_files(root) == []
