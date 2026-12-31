"""The designer's answers Q11 and Q12 of 2026-11-24 (D4 points 1 and 2): which families init and generate_rules count.

Q11: Python and JS/TS, whose files every project checks, count as a family of their own only for what the user names:
a family that is no project language gets its own template accepted (into its family file), and otherwise no line of
init and no refusal of another family's template. The line "no family file for ..." names only the families that are
project languages: by the primary or by a scan of their own language's files (a language key is read as the scan's
languages, so that init and generate_rules agree: R3-19). Their family rules are still read and used. Q12: a primary
language with no file is not a family, so a JavaScript-only project without package.json (Python by the detection's
fallback) is a project of one family. Each test names the mutant it kills."""
import sys

import pytest
import yaml

from headrace import Headrace, cli
from headrace.cli_init_families import family_file_rules  # a family's rules but its size limits (design D)
from headrace.tools.enforcement_tools import EnforcementStatusTool
from test_cli_init_families import _family_files, _own_files, _write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)

NOTHING = "no family file for {families}: nothing in {their} rules differs from the rules already in effect"
NO_SECTION = "no languages section for {families}: nothing in {their} rules differs from the rules already in effect"
REFUSED = ("error: the template {template} writes the rules of the family {family}, which is not one of this project's "
           "languages ({languages}): use {fits}, or name {names} in the language key of the rules file")
FORCED = ("error: the template {template} writes the rules of the family {family}, which is not one of this project's "
          "languages ({languages}): use {fits}, run init without --force (--force replaces the rules file and the "
          "language key that names {names}), or name {names} in the language key of the rules file")
FITS = {"python": "python_standard", "go": "go_standard", "rust": "rust_standard", "csharp": "csharp_standard"}


def _refused(template, family, languages, form=REFUSED):
    """The refusal of the ruling Q35: the project's families, their templates, the family's language names"""
    return form.format(template=template, family=family, languages=languages, names=family,
                       fits=" or ".join(FITS[name] for name in languages.split(", ")))
# Rust as a sub-project (confirmed by a scan of its own files), and Rust marked at the root (the primary)
RUST = {"core/Cargo.toml": "[package]\nname = \"core\"\nversion = \"0.1.0\"\n", "core/src/lib.rs": "pub fn run() {}\n"}
RUST_ROOT = {"Cargo.toml": RUST["core/Cargo.toml"], "src/lib.rs": RUST["core/src/lib.rs"]}
CSHARP = {"app/App.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n",
          "app/Program.cs": "namespace App;\n\npublic class Program\n{\n    public void Run() {}\n}\n"}
STRAY_PY = {"scripts/build.py": "def build():\n    return 1\n"}
STRAY_JS = {"tools/gen.js": "function gen() {\n  return 1;\n}\n"}
# A JavaScript-only project without package.json: nothing marks a language, so the primary falls back to Python
JS_ONLY = {"src/app.js": "function start() { return 1; }\n", "src/util.js": "function helper() { return 2; }\n"}
# A Python marker without a Python file, and Go and Rust sub-projects with their files
PY_MARKER = {"pyproject.toml": "[project]\nname = 'shell'\n"}
GO_SUB = {"svc/go.mod": "module example.com/svc\n\ngo 1.21\n", "svc/main.go": "package main\n\nfunc Main() {}\n"}


def _run(monkeypatch, capsys, root, *flags):
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", *flags])
    capsys.readouterr()
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _lines(out, *starts):
    return [line for line in out.splitlines() if line.startswith(starts)]


def _first_line(root, name="rules.yaml"):
    return (root / ".headrace" / name).read_text(encoding="utf-8").splitlines()[0]


# ---------- Q11: no extra line ----------

@pytest.mark.parametrize("flags", [(), ("--single-file",)], ids=["files", "single-file"])
def test_python_and_js_files_of_a_project_of_one_family_give_no_line(tmp_path, monkeypatch, capsys, flags):
    """Mutant: Python and JS/TS count wherever their files are (R3-18): the line names python and js"""
    root = _write(tmp_path / "p", RUST_ROOT, STRAY_PY, STRAY_JS)
    assert Headrace(str(root)).languages == ("rust",)
    code, out, _ = _run(monkeypatch, capsys, root, *flags)
    assert code == 0 and not _lines(out, "no family file", "no languages section") and _family_files(root) == []
    assert family_file_rules(yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")).get(
        "languages") or {}) == {}


@pytest.mark.parametrize("flags, line", [((), NOTHING), (("--single-file",), None)], ids=["files", "single-file"])
def test_the_line_names_only_the_project_language_families(tmp_path, monkeypatch, capsys, flags, line):
    """C# and Rust are project languages (the primary and a scan of Rust's own files); Python and JS/TS are not.
    With --single-file rust gets a section, its size limits (design D), so no line names it.
    Mutant: the line also names python and js"""
    root = _write(tmp_path / "p", CSHARP, RUST, STRAY_PY, STRAY_JS)
    assert Headrace(str(root)).languages == ("csharp", "rust")
    code, out, _ = _run(monkeypatch, capsys, root, *flags)
    # design D: rust gets its family file or section (its size limits), so no line names it in either form; the line
    # would name rust alone, never python or js (nothing_differs_line, tests/test_reply3_repairs.py)
    assert code == 0 and _lines(out, "no family file", "no languages section") == [] and line in (NOTHING, None)


# ---------- Q11: no refusal of another family's template ----------

@pytest.mark.parametrize("template, family", [("go_standard", "go"), ("python_standard", "python"),
                                              ("javascript_standard", "js = JavaScript + TypeScript")])
def test_a_project_of_one_family_refuses_another_family_s_template_beside_unnamed_python_and_js(
        tmp_path, monkeypatch, capsys, template, family):
    """Rust with Python files: go_standard is no project family's and is refused (the designer's answer 35, B; it wrote
    the shared file after Q11). python_standard names Python, so Python counts where it has files (next test): here
    the project has no Python file. javascript_standard's family has no file either.
    Mutants: Python counts though unnamed (the refusal names python); a project of one family takes any template"""
    root = _write(tmp_path / "p", RUST_ROOT, STRAY_PY)
    if template == "python_standard":
        root = _write(tmp_path / "q", RUST_ROOT)  # no Python file: Python is not a family here
    names = "javascript or typescript" if template == "javascript_standard" else family
    message = REFUSED.format(template=template, family=family, languages="rust", fits="rust_standard", names=names)
    code, out, err = _run(monkeypatch, capsys, root, "--template", template)
    assert code == 2 and err.splitlines() == [message] and not (root / ".headrace").exists()
    with pytest.raises(ValueError) as raised:
        Headrace(str(root)).generate_rules(template=template)
    assert str(raised.value) == message[len("error: "):]


def test_the_refusal_of_a_template_names_only_the_project_language_families(tmp_path, monkeypatch, capsys):
    """Mutant: the families of the refusal include python, which the user did not name"""
    root = _write(tmp_path / "p", CSHARP, RUST, STRAY_PY, STRAY_JS)
    code, out, err = _run(monkeypatch, capsys, root, "--template", "go_standard")
    assert code == 2 and err.splitlines() == [_refused("go_standard", "go", "csharp, rust")]
    with pytest.raises(ValueError, match=r"\(csharp, rust\): use csharp_standard or rust_standard, or name go in"):
        Headrace(str(root)).generate_rules(template="go_standard")


# ---------- Q11: its own template is accepted, into its family file ----------

@pytest.mark.parametrize("template, family, stray", [("python_standard", "python", STRAY_PY),
                                                     ("javascript_standard", "js", STRAY_JS)])
def test_a_named_python_or_js_family_gets_its_own_template_in_its_family_file(tmp_path, monkeypatch, capsys,
                                                                              template, family, stray):
    """Mutant: Python and JS/TS never count unless project languages (the template goes into the shared file)"""
    root = _write(tmp_path / "p", RUST_ROOT, stray)
    code, out, err = _run(monkeypatch, capsys, root, "--template", template)
    assert code == 0 and "error" not in err and _family_files(root) == [f"rules.{family}.yaml"]
    assert template in _first_line(root, f"rules.{family}.yaml") and template not in _first_line(root)
    assert not _lines(out, "no family file")
    assert list(family_file_rules(Headrace(str(root)).generate_rules(template=template)["languages"])) == [family]


def test_a_named_family_s_template_goes_into_its_section_with_single_file(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", RUST_ROOT, STRAY_PY)
    code, out, _ = _run(monkeypatch, capsys, root, "--single-file", "--template", "python_standard")
    body = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert code == 0 and list(family_file_rules(body["languages"])) == ["python"] and _family_files(root) == []


P07 = {".headrace/rules.yaml": "language: [python, go, javascript]\n", "app/main.py": "def run():\n    return 1\n",
       "svc/main.go": "package main\n\nfunc Main() {}\n", "web/app.js": "function run() { return 1; }\n"}


def test_generate_rules_and_init_agree_on_a_project_whose_language_key_names_more(tmp_path, monkeypatch, capsys):
    """R3-19 kept: the families with files are the scan's for both (Python alone here; the JS file is not named).
    The ruling Q35: the key names go, so generate_rules gives go_standard as the go family's rules (b), and init
    without --force, keeping the file, writes rules.go.yaml beside it; under --force the key does not count and the
    refusal names --force. rust_standard is named nowhere and refused alike. Mutants: Python and JS/TS count unnamed;
    the key counts under --force"""
    root = _write(tmp_path / "p", P07)
    assert list(family_file_rules(Headrace(str(root)).generate_rules(template="go_standard")["languages"])) == ["go"]
    code, out, err = _run(monkeypatch, capsys, root, "--force", "--template", "go_standard")
    assert code == 2 and err.splitlines() == [_refused("go_standard", "go", "python", FORCED)]
    code, out, err = _run(monkeypatch, capsys, root, "--template", "go_standard")
    assert code == 0 and "error" not in err and _family_files(root) == ["rules.go.yaml"]
    message = _refused("rust_standard", "rust", "python")
    with pytest.raises(ValueError) as raised:
        Headrace(str(root)).generate_rules(template="rust_standard")
    assert str(raised.value) == message[len("error: "):]
    code, out, err = _run(monkeypatch, capsys, root, "--force", "--template", "rust_standard")
    assert code == 2 and err.splitlines() == [message]


# ---------- Q11: the family rules of Python and JS/TS are still read and used ----------

def test_the_rules_of_an_unnamed_js_family_are_still_read_and_used(tmp_path, capsys):
    """A family file of js in a Rust project with JS files: read (no "not read" mark), shown by rules check
    --families with its source, and applied to the JS file. Mutant: such a family is left out of the walk"""
    root = _write(tmp_path / "p", RUST_ROOT, STRAY_JS, {".headrace/rules.js.yaml": "size: {max_file_lines: 1}\n"})
    guard = Headrace(str(root))
    status = EnforcementStatusTool().execute_tool(guard, {})
    assert status["families"] == {"js": ".headrace/rules.js.yaml"} and "family_notes" not in status
    result = guard.check_file(str(root / "tools" / "gen.js"))
    assert "size" in [v.type for v in result.violations]
    sys.argv = ["headrace", "rules", "check", str(root), "--families"]
    capsys.readouterr()
    cli.main()
    out = capsys.readouterr().out
    assert "family js = JavaScript + TypeScript: " in out and ".headrace/rules.js.yaml" in out


# ---------- Q12: a primary language with no file is not a family ----------

@pytest.mark.parametrize("template", ["javascript_standard", "strict"])
def test_a_javascript_only_project_without_package_json_is_a_project_of_one_family(tmp_path, monkeypatch, capsys,
                                                                                     template):
    """The designer's example: no extra line, and the template writes the shared file.
    Mutant: the primary counts without files (the template goes to rules.js.yaml)"""
    root = _write(tmp_path / "p", JS_ONLY)
    assert Headrace(str(root)).languages == ("python",)
    code, out, err = _run(monkeypatch, capsys, root)
    assert code == 0 and "error" not in err and not _lines(out, "no family file") and _family_files(root) == []
    code, out, err = _run(monkeypatch, capsys, root, "--force", "--template", template)
    assert code == 0 and "error" not in err and _family_files(root) == [] and template in _first_line(root)
    assert not _lines(out, "no family file")
    assert family_file_rules(Headrace(str(root)).generate_rules(template=template).get("languages") or {}) == {}


@pytest.mark.parametrize("template", [None, "go_standard"])
def test_a_marked_primary_without_files_leaves_a_project_of_one_family(tmp_path, monkeypatch, capsys, template):
    """pyproject.toml without a Python file beside a Go sub-project: Go alone is a family, so no line names it, and
    go_standard writes the shared file. Mutant: the primary counts without files"""
    root = _write(tmp_path / "p", PY_MARKER, GO_SUB)
    assert Headrace(str(root)).languages == ("python", "go")
    code, out, err = _run(monkeypatch, capsys, root, *(("--template", template) if template else ()))
    assert code == 0 and "error" not in err and not _lines(out, "no family file") and _family_files(root) == []
    assert template is None or template in _first_line(root)


@pytest.mark.parametrize("template, family", [("rust_standard", "rust"), ("python_standard", "python")])
def test_a_marked_primary_without_files_beside_one_family_refuses_the_others_templates(tmp_path, monkeypatch, capsys,
                                                                                      template, family):
    """The ruling Q35 (a project of one family refuses another family's template; the marker decides only where no
    family has files). Mutant: a project of one family takes any template (after Q11/Q12)"""
    root = _write(tmp_path / "p", PY_MARKER, GO_SUB)
    code, out, err = _run(monkeypatch, capsys, root, "--template", template)
    assert code == 2 and err.splitlines() == [_refused(template, family, "go")]


def test_without_the_primary_every_other_family_is_written_and_named_as_before(tmp_path, monkeypatch, capsys):
    """Go and Rust beside a primary without files: no family is the primary's, so the line names both, and go_standard
    goes into its family file, as before. Mutant: the first remaining family takes the primary's place"""
    root = _write(tmp_path / "p", PY_MARKER, GO_SUB, RUST)
    assert Headrace(str(root)).languages == ("python", "go", "rust")
    code, out, _ = _run(monkeypatch, capsys, root)
    # design D: go and rust each get their family file (their size limits), so no line names them
    assert code == 0 and _lines(out, "no family file") == [] and _family_files(root) == ["rules.go.yaml",
                                                                                         "rules.rust.yaml"]
    code, out, _ = _run(monkeypatch, capsys, root, "--force", "--template", "go_standard")
    assert code == 0 and _own_files(root) == ["rules.go.yaml"] and "go_standard" not in _first_line(root)
    assert _lines(out, "no family file") == []


def test_the_walk_of_a_javascript_only_project_does_not_read_the_primary_s_family(tmp_path):
    """Unchanged by Q12 (pinned): the families read are those with files, so rules of the fallback primary's family are
    marked not read, and the rules of js are read"""
    root = _write(tmp_path / "p", JS_ONLY, {".headrace/rules.python.yaml": "size: {max_file_lines: 9}\n",
                                            ".headrace/rules.js.yaml": "size: {max_file_lines: 9}\n"})
    status = EnforcementStatusTool().execute_tool(Headrace(str(root)), {})
    assert status["family_notes"] == {"python": "not read in this project"}


# ---------- Review of Q11/Q12: R3-19 under a key or a scope, the primary's own template, the shared rules' primary ---

GO_ROOT = {"go.mod": "module example.com/app\n\ngo 1.21\n", "main.go": "package main\n\nfunc Main() {}\n"}
LEAVING_OUT = {"key": "language: rust\n", "scope": "scope: [\"core/**\"]\n"}


@pytest.mark.parametrize("rules", list(LEAVING_OUT.values()), ids=list(LEAVING_OUT))
def test_a_key_or_a_scope_that_leaves_out_the_primary_s_files_does_not_decide_q12(tmp_path, monkeypatch, capsys,
                                                                                   rules):
    """Go at the root with a Rust crate (detected go, rust): whether the primary has a file is the detection's view of
    the whole tree, as init reads it, so generate_rules (API and MCP) and init agree (R3-19, the lead's ruling H1):
    rust_standard goes into the rust family's rules, python_standard is refused alike.
    Mutants: the guard's named languages, or its scope, decide whether the primary has a file"""
    from headrace.tools.refactor_tools import GenerateRulesTool
    root = _write(tmp_path / "p", GO_ROOT, RUST, {".headrace/rules.yaml": rules})
    assert list(family_file_rules(Headrace(str(root)).generate_rules(template="rust_standard")["languages"])) == ["rust"]
    assert list(family_file_rules(GenerateRulesTool().execute_tool(Headrace(str(root)), {"template": "rust_standard"})[
        "languages"])) == ["rust"]
    message = _refused("python_standard", "python", "go, rust")[len("error: "):]
    with pytest.raises(ValueError) as raised:
        Headrace(str(root)).generate_rules(template="python_standard")
    assert str(raised.value) == message
    assert GenerateRulesTool().execute_tool(Headrace(str(root)), {"template": "python_standard"}) == {"error": message}
    code, out, err = _run(monkeypatch, capsys, root, "--force", "--template", "python_standard")
    assert code == 2 and err.splitlines() == [f"error: {message}"]
    code, out, err = _run(monkeypatch, capsys, root, "--force", "--template", "rust_standard")
    assert code == 0 and _family_files(root) == ["rules.rust.yaml"]


def test_the_template_of_a_marked_primary_without_files_beside_two_families_is_refused(tmp_path, monkeypatch, capsys):
    """The lead's ruling M1, a change against main (which wrote it into the shared file): after Q12 the primary is no
    family, so its own template has nothing to write for in a project of the two families left"""
    root = _write(tmp_path / "p", PY_MARKER, GO_SUB, RUST)
    code, out, err = _run(monkeypatch, capsys, root, "--template", "python_standard")
    message = _refused("python_standard", "python", "go, rust")
    assert code == 2 and err.splitlines() == [message] and not (root / ".headrace" / "rules.yaml").exists()
    with pytest.raises(ValueError, match=r"\(go, rust\): use go_standard or rust_standard, or name python in"):
        Headrace(str(root)).generate_rules(template="python_standard")


def test_the_families_left_are_compared_with_the_shared_rules_of_the_primary_language(tmp_path, monkeypatch, capsys):
    """A marked Python primary without files, a Go sub-project and a C++ library in snake_case: the C++ styles differ
    from what is in effect for C++ under the shared rules of the primary language (python), so the cpp family file is
    written and the line names go. Mutant: the first remaining family's language as the shared rules' primary"""
    from test_cli_init_families import CPP
    root = _write(tmp_path / "p", PY_MARKER, GO_SUB, CPP)
    code, out, _ = _run(monkeypatch, capsys, root)
    assert code == 0 and _own_files(root) == ["rules.cpp.yaml"]
    assert yaml.safe_load((root / ".headrace" / "rules.cpp.yaml").read_text(encoding="utf-8"))["naming"] == {
        "functions": "snake_case"}
    assert _lines(out, "no family file") == []  # go: its family file, its size limits (design D)


def test_the_documents_say_the_primary_s_template_is_refused_without_its_files_and_quote_no_heading():
    """The review's M1, L2 and L3: the three clauses on the project language's template state the change; GUIDE does
    not deny the project language's family; API.md names CONFIG.md's paragraph without a quote"""
    from pathlib import Path
    top = Path(__file__).resolve().parents[1]
    config, api, log, readme = ((top / name).read_text(encoding="utf-8") for name in (
        "CONFIG.md", "docs/API.md", "docs/CHANGELOG.md", "docs/GUIDE.md"))
    for text in (config, log):
        assert ("writes the rules file, as before, unless" in text or "writes the rules file as before, unless" in text)
        assert ("its template is refused like any other (a change: it wrote the rules file before)") in text
    assert "raises `ValueError` like any other, a change: it was written over the rules before" in api
    whole = ("unless the project has no file of it (the whole tree, as `headrace init` reads it: neither the language key, "
             "nor `scope`, nor `scan.gitignore` takes part)")
    assert api.count(whole) == 1 and whole in log  # the review's L1: true of generate_rules too
    for text in (api, log):  # the third review's L1
        assert "unless the project has no file of that family" in text
        assert "for a template of theirs, their files counted the same way" in text
    assert "the directory mode of `check` and `report`, the test-file check" in config  # PE1: init reads no rules file
    assert ("(Python and JavaScript/TypeScript files beside the project's languages, checked wherever they are, count "
            "as a family only for a template of theirs)") in readme
    assert '"What `headrace init` writes"' not in api


# ---------- Second review of Q11/Q12: the whole tree as init reads it (.gitignore always; Q11 too) ----------

def _three_ways(monkeypatch, capsys, root, template):
    """(the API's result or error, the MCP tool's, init --force's exit code and family files) for template"""
    from headrace.tools.refactor_tools import GenerateRulesTool
    try:
        api = sorted(family_file_rules(Headrace(str(root)).generate_rules(template=template).get("languages") or {}))
    except ValueError as error:
        api = str(error)
    mcp = GenerateRulesTool().execute_tool(Headrace(str(root)), {"template": template})
    mcp = mcp["error"] if "error" in mcp else sorted(family_file_rules(mcp.get("languages") or {}))
    code, _, err = _run(monkeypatch, capsys, root, "--force", "--template", template)
    return api, mcp, code, (err.splitlines()[-1][len("error: "):] if code == 2 else _own_files(root))


def test_scan_gitignore_off_does_not_decide_q12(tmp_path, monkeypatch, capsys):
    """The lead's ruling L2: the whole tree is read with the .gitignore index whatever scan.gitignore says, as init
    reads it. Go's only file is gitignored: go is no family, so go_standard is refused alike by the API, the MCP tool
    and init. Mutant: the guard's index (None) for the walk or the detection"""
    root = _write(tmp_path / "p", {"go.mod": GO_ROOT["go.mod"], "gen/main.go": GO_ROOT["main.go"], ".gitignore": "gen/\n",
                                   ".headrace/rules.yaml": "scan: {gitignore: false}\n"}, RUST, CSHARP)
    message = _refused("go_standard", "go", "csharp, rust")[len("error: "):]
    assert _three_ways(monkeypatch, capsys, root, "go_standard") == (message, message, 2, message)


@pytest.mark.parametrize("ignored", [{"gen/x.py": "x = 1\n", ".gitignore": "gen/\n"},
                                     {"x_gen.py": "x = 1\n", ".gitignore": "*_gen.py\n"}], ids=["directory", "file"])
def test_a_gitignored_file_does_not_keep_the_primary_a_family(tmp_path, monkeypatch, capsys, ignored):
    """The review's L3: the primary's only file is gitignored, so python_standard is refused by the API and init.
    Mutant: the Q12 walk without the .gitignore index"""
    root = _write(tmp_path / "p", PY_MARKER, GO_SUB, RUST, ignored)
    message = _refused("python_standard", "python", "go, rust")[len("error: "):]
    assert _three_ways(monkeypatch, capsys, root, "python_standard") == (message, message, 2, message)


def test_a_stray_python_file_outside_the_scope_counts_for_its_template_alike(tmp_path, monkeypatch, capsys):
    """The lead's ruling P1: Q11's files are read from the same whole-tree view, so a stray Python file counts for
    python_standard whether or not the scope covers it, and the API, the MCP tool and init agree.
    Mutant: Q11's files read through the scope"""
    root = _write(tmp_path / "p", GO_ROOT, RUST, STRAY_PY, {".headrace/rules.yaml": "scope: [\"core/**\", \"*.go\"]\n"})
    assert _three_ways(monkeypatch, capsys, root, "python_standard") == (["python"], ["python"], 0,
                                                                        ["rules.python.yaml"])


def test_scan_gitignore_off_does_not_decide_the_project_languages(tmp_path, monkeypatch, capsys):
    """The lead's ruling L2, the detection part: a gitignored Rust crate beside Python and Go is no project language for
    init, so with scan.gitignore false rust_standard is refused alike by the API, the MCP tool and init (on main the
    API wrote it). Mutant: the guard's languages, detected without the index, are taken as they are"""
    root = _write(tmp_path / "p", {"pyproject.toml": PY_MARKER["pyproject.toml"], "app.py": "x = 1\n"}, GO_SUB,
                  {"core/Cargo.toml": RUST["core/Cargo.toml"], "core/src/lib.rs": RUST["core/src/lib.rs"],
                   ".gitignore": "core/\n", ".headrace/rules.yaml": "scan: {gitignore: false}\n"})
    message = _refused("rust_standard", "rust", "python, go")[len("error: "):]
    assert _three_ways(monkeypatch, capsys, root, "rust_standard") == (message, message, 2, message)
