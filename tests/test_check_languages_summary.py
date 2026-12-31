"""headrace check <dir> on a repository of several project languages says which languages and sub-projects it checked,
in the words of report (end-to-end campaign 1, P-015): one summary line with the languages, the primary marked, and
the sub-projects per family, and in its JSON output the two keys of report's summary, languages and subprojects. A
project of one language gets the output it got before, byte for byte.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import sys
from pathlib import Path

from _size_limits import FUNCTION, limit, thresholds_line
from headrace import cli, tree_sitter_parser

import _changelog

FIXTURE_B = {
    "pyproject.toml": "[project]\nname = 'shop'\n",
    "src/shop/views.py": "def show():\n    return 1\n",
    "web/app.js": "function renderCatalog(items) {\n  return items;\n}\n",
    "services/inventory/go.mod": "module example.com/inventory\n\ngo 1.21\n",
    "services/inventory/main.go": "package main\n\nfunc main() {\n}\n",
    "crates/pricing/Cargo.toml": "[package]\nname = \"pricing\"\nversion = \"0.1.0\"\n",
    "crates/pricing/src/lib.rs": "pub fn price() -> u32 {\n    1\n}\n",
    ".headrace/rules.yaml": "test_presence:\n  enabled: false\n",
}
LINE = "Languages: python (primary), go, rust, javascript; sub-projects: go services/inventory, rust crates/pricing"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _run(monkeypatch, capsys, root: Path, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_the_text_output_names_the_languages_and_sub_projects(tmp_path, monkeypatch, capsys):
    """Fixture B's shape: one line after the verdict, in the report's words. Mutant: the line left out of the text
    summary"""
    _, out = _run(monkeypatch, capsys, _write(tmp_path, FIXTURE_B), "check", ".")
    lines = out.splitlines()
    assert lines[1:4] == ["Check result: .", "Risk score: 0/100", "Verdict: ✅ pass"]
    assert lines[4] == LINE


def test_the_json_output_carries_the_report_keys(tmp_path, monkeypatch, capsys):
    """check --format json carries languages and subprojects with the values of report's summary. Mutant: the
    sub-projects counted per root instead of per family"""
    root = _write(tmp_path, FIXTURE_B)
    _, out = _run(monkeypatch, capsys, root, "check", ".", "--format", "json")
    checked = json.loads(out)
    _, out = _run(monkeypatch, capsys, root, "report", ".", "--format", "json")
    summary = json.loads(out)["summary"]
    assert checked["languages"] == summary["languages"] == {"go": 1, "javascript": 1, "python": 1, "rust": 1}
    assert checked["subprojects"] == summary["subprojects"] == {"go": 1, "rust": 1}


def test_the_markdown_output_names_them_too(tmp_path, monkeypatch, capsys):
    """check --format markdown writes the same line in bold. Mutant: the markdown line left out"""
    _, out = _run(monkeypatch, capsys, _write(tmp_path, FIXTURE_B), "check", ".", "--format", "markdown")
    assert "**Languages**: python (primary), go, rust, javascript; sub-projects: go services/inventory, rust " \
           "crates/pricing\n" in out


def test_several_languages_without_sub_projects_name_the_languages(tmp_path, monkeypatch, capsys):
    """Languages set by the rules file, with no sub-project root of the other family: the line names the languages
    alone. Mutant: an empty "; sub-projects: " tail"""
    root = _write(tmp_path, {"pyproject.toml": "", "src/a.py": "A = 1\n", "tools/x.go": "package x\n",
                             ".headrace/rules.yaml": "language: [python, go]\n"})
    _, out = _run(monkeypatch, capsys, root, "check", ".")
    assert "Languages: python (primary), go" in out.splitlines()


def test_one_language_is_byte_identical(tmp_path, monkeypatch, capsys):
    """A Python project with JavaScript files: the text output is the one before the change, line for line, and the
    JSON output has the keys it had (the regression rule). Mutant: the line written for one project language"""
    root = _write(tmp_path, {"pyproject.toml": "", "src/a.py": "def one():\n    return 1\n",
                             "web/app.js": "var a = 1;\n", ".headrace/rules.yaml": "test_presence:\n  enabled: false\n"})
    _, out = _run(monkeypatch, capsys, root, "check", ".")
    assert out == ("\nCheck result: .\nRisk score: 0/100\nVerdict: ✅ pass\n\n✅ no violations found\n\n"
                   "Skipped: layer dependencies (no layers configured)\n"
                   # methods per class off by default for JavaScript (the stream class-methods-check), and the
                   # checks not made for it, one line per language (ruling Q10 (a))
                   "Skipped: methods per class: off by default for JavaScript (set size.max_class_methods) (1 file)\n"
                   "Skipped: unused imports: not made for JavaScript (1 file)\n"
                   + thresholds_line(".headrace/rules.yaml") + "\n"
                   # the line of js, whose built-in limits differ from the project's (design A, ruling 13)
                   + f"Thresholds of js = JavaScript + TypeScript: file {limit('js')} lines, function "
                   f"{limit('js', FUNCTION)} lines, range 10 % (file, function, range: built-in defaults)\n"
                   # step 5b (answer 7 A): the files per analysis mode where the JavaScript file is read without
                   # tree-sitter
                   + ("" if tree_sitter_parser.get_tree_sitter_parser().is_available()
                      else "Analysis: ast 1 file, own reader 1 file\n"))
    _, out = _run(monkeypatch, capsys, root, "check", ".", "--format", "json")
    assert list(json.loads(out)) == ["file", "risk_score", "go_ahead", "summary", "violations", "skipped_checks",
                                     "skips",  # design K3
                                     "thresholds", "risk_level", "files", "unread_sources",  # ruling S1
                                     "files_checked", "files_not_checked", "analysis_modes"]  # RV2, step 5b


def test_a_subdirectory_names_what_the_check_read(tmp_path, monkeypatch, capsys):
    """Final check K2: check <subdir> names the languages of the files it checked and the sub-projects that hold one,
    in the text line and in the JSON keys; the primary is marked when the check read its files. Mutant: the line and
    the keys built from the whole project's scan"""
    root = _write(tmp_path, FIXTURE_B)
    _, out = _run(monkeypatch, capsys, root, "check", "src/shop")
    assert out.splitlines()[4] == "Languages: python (primary)"
    _, out = _run(monkeypatch, capsys, root, "check", "src/shop", "--format", "json")
    checked = json.loads(out)
    assert (checked["languages"], checked["subprojects"]) == ({"python": 1}, {})
    _, out = _run(monkeypatch, capsys, root, "check", "services/inventory")
    assert out.splitlines()[4] == "Languages: go; sub-projects: go services/inventory"
    _, out = _run(monkeypatch, capsys, root, "check", "services/inventory", "--format", "json")
    checked = json.loads(out)
    assert (checked["languages"], checked["subprojects"]) == ({"go": 1}, {"go": 1})


def test_a_scope_that_leaves_go_and_rust_out_names_the_languages_it_checked(tmp_path, monkeypatch, capsys):
    """Final check K2: with scope [src/**, web/**], check . reads no Go or Rust file, so its line and keys name Python
    and JavaScript alone. Mutant: the languages of the line taken from the project languages, as before"""
    root = _write(tmp_path, {**FIXTURE_B, ".headrace/rules.yaml": "test_presence:\n  enabled: false\n"
                                                                 "scope:\n  - src/**\n  - web/**\n"})
    _, out = _run(monkeypatch, capsys, root, "check", ".")
    assert [line for line in out.splitlines() if line.startswith("Languages:")] == [
        "Languages: python (primary), javascript"]
    _, out = _run(monkeypatch, capsys, root, "check", ".", "--format", "json")
    checked = json.loads(out)
    assert (checked["languages"], checked["subprojects"]) == ({"javascript": 1, "python": 1}, {})


def test_a_check_that_reads_no_file_of_a_language_writes_no_line(tmp_path, monkeypatch, capsys):
    """Last S5: check docs on fixture B with a docs/ of Markdown only reads no file of any language: the text and
    Markdown outputs have no Languages line, and the JSON output still carries both keys of the report's summary, empty.
    Mutants K2b: `if names:` changed to `if True:` (an empty Languages line); K2e: the JSON keys written under
    `if counts:`"""
    root = _write(tmp_path, {**FIXTURE_B, "docs/guide.md": "# Guide\n", "docs/api/index.md": "# API\n"})
    _, out = _run(monkeypatch, capsys, root, "check", "docs")
    assert not [line for line in out.splitlines() if line.startswith("Languages:")]
    _, out = _run(monkeypatch, capsys, root, "check", "docs", "--format", "markdown")
    assert not [line for line in out.splitlines() if line.startswith("**Languages**:")]
    _, out = _run(monkeypatch, capsys, root, "check", "docs", "--format", "json")
    checked = json.loads(out)
    assert (checked["languages"], checked["subprojects"]) == ({}, {})


def test_a_workspace_root_holds_the_files_of_its_members(tmp_path, monkeypatch, capsys):
    """Last S1: a sub-project root holds a checked file that lies inside its directory, so a Cargo workspace root with
    no [package], whose files all belong to the member crate, is named by check . as by report, in the JSON keys and
    in the text line. Mutant: each checked file held by its nearest sub-project root alone, as the ownership rule of
    25e9a6e3 (subproject_of) held it"""
    fixture_a = {rel: text for rel, text in FIXTURE_B.items() if not rel.startswith(("services/", "crates/"))}
    root = _write(tmp_path, {**fixture_a, "rust/Cargo.toml": "[workspace]\nmembers = [\"core\"]\n",
                             "rust/core/Cargo.toml": "[package]\nname = \"core\"\nversion = \"0.1.0\"\n",
                             "rust/core/src/lib.rs": "pub fn core() -> u32 {\n    1\n}\n"})
    _, out = _run(monkeypatch, capsys, root, "check", ".", "--format", "json")
    checked = json.loads(out)
    _, out = _run(monkeypatch, capsys, root, "report", ".", "--format", "json")
    summary = json.loads(out)["summary"]
    assert checked["subprojects"] == summary["subprojects"] != {}
    _, out = _run(monkeypatch, capsys, root, "report", ".", "--format", "markdown")
    rows = [line.split(" | ")[:2] for line in out.splitlines() if line.startswith("| rust | ")]
    _, out = _run(monkeypatch, capsys, root, "check", ".")
    named = ", ".join(f"rust {row[1]}" for row in rows)
    assert out.splitlines()[4] == f"Languages: python (primary), rust, javascript; sub-projects: {named}"
    assert "rust" in [row[1] for row in rows]


def test_the_typescript_files_of_a_javascript_primary_are_the_primary_s(tmp_path, monkeypatch, capsys):
    """Final check L3: the GUIDE's layout, a TypeScript application without tsconfig.json (project language
    javascript, the JS/TS family) and a Go module in services/api/: the scan counts the .ts files as typescript, which
    are the primary's own, so the Languages lines of report and check name javascript (primary) and go, and list
    typescript as no extra language (the JavaScript files beside a TypeScript primary stay one: P-016's test in
    test_report_languages_line.py). The GUIDE and the CHANGELOG's [Unreleased] section say so (last T3). Mutants:
    _checked_languages lists every other language of the scan; the CHANGELOG's sentence on these TypeScript files
    removed"""
    root = _write(tmp_path, {"package.json": "{\"name\": \"app\"}\n", "src/views/page.ts": "export const p = 1;\n",
                             "services/api/go.mod": "module example.com/api\n\ngo 1.21\n",
                             "services/api/main.go": "package main\n\nfunc main() {\n}\n",
                             ".headrace/rules.yaml": "test_presence:\n  enabled: false\n"})
    _, out = _run(monkeypatch, capsys, root, "report", ".", "--format", "markdown")
    assert "- **Languages**: javascript (primary), go" in out.splitlines()
    _, out = _run(monkeypatch, capsys, root, "check", ".")
    assert out.splitlines()[4] == "Languages: javascript (primary), go; sub-projects: go services/api"
    _, out = _run(monkeypatch, capsys, root, "check", ".", "--format", "json")
    assert json.loads(out)["languages"] == {"go": 1, "typescript": 1}
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "(a JS/TS project without `tsconfig.json`) count as the primary's: such a TypeScript application with a Go " \
           "module reads `- **Languages**: javascript (primary), go`." in readme
    unreleased = _changelog.since("internal 0.1.1")
    assert "the TypeScript files of a project whose language is `javascript` (a JS/TS project without `tsconfig.json`) " \
           "count as the primary's, so such a TypeScript application with a Go module reads `- **Languages**: " \
           "javascript (primary), go`;" in unreleased


def test_the_documents_describe_the_line():
    """The GUIDE and the CHANGELOG quote the line as the code writes it, for the project and for a subdirectory (final
    check K2). Mutant: the line's wording changed in the code alone"""
    from headrace.cli_check_summary import LANGUAGES_LINE
    root = Path(__file__).resolve().parents[1]
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert LANGUAGES_LINE.format(languages="python (primary), go, rust, javascript",
                                 subprojects="go services/inventory, rust crates/pricing") == LINE
    assert f"`headrace check .` writes the same languages and the sub-projects per family in one line, `{LINE}`, and " \
           "its JSON output adds the `languages` and `subprojects` keys of the report's summary." in readme
    unreleased = _changelog.since("internal 0.1.1")
    assert "- `headrace check <dir>` on a repository of several project languages names the languages it checked and " \
           "the sub-projects per family" in unreleased
    subdirectory = LANGUAGES_LINE.format(languages="go", subprojects="go services/inventory")
    assert f"they name the languages of those files and the sub-projects that hold one of them, `{subdirectory}` for " \
           "`headrace check services/inventory`." in readme
    assert f"names the languages of its own files and the sub-projects that hold one of them (`{subdirectory}` for " \
           "`headrace check services/inventory`)" in unreleased


def test_the_readme_layout_names_the_three_parts_of_the_summary_module():
    """Final check L7: the GUIDE's project layout names what the summary of check <dir> holds (core_directory_summary.py
    since the directory result moved below both front ends, stream dir-move): the project findings, the languages line
    and the no-layer note; the data of the languages line, which cli_check_summary writes (review L5 of dir-move).
    Mutant: the comment names the project findings alone, as before"""
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "│   ├── core_directory_summary.py  # What the summary of check <dir> holds: the project findings, the " \
           "data of the languages line, and the no-layer note\n" in readme
