"""`headrace report` carries the skipped checks as `check <dir>` gives them (queue row AZL-20, ruling U2): every note,
merged and counted as in directory mode (for a single file, that file's own); the Markdown section of
`check --format markdown`, built by the same function; the JSON keys of `check --format json` at the same places (the
whole and each file), present exactly when check has them (skipped_checks always, unmeasured_functions by check's rule:
the coordinator's follow-up to U2, one schema for the two commands); in HTML a section with the same lines, escaped as
the neighbouring sections are. Without a note, Markdown and HTML add nothing.

The JS files lie over a size limit of 10 bytes (HEADRACE_TREE_SITTER_MAX_KB=0.01), so that every environment has a file
whose functions it does not measure: without the tree-sitter extra the notes name the extra, with it the limit. Each
docstring names the mutant run against the implementation (killed, then restored byte for byte)."""
import html
import json
import sys
from pathlib import Path

import pytest

from headrace import cli

ADD = "function add(a, b) {\n  return a + b;\n}\nmodule.exports = { add };\n"
SECTION = "## Skipped checks"


@pytest.fixture(autouse=True)
def _over_the_limit(monkeypatch):
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "0.01")


def _project(tmp_path, files: dict) -> Path:
    root = tmp_path / "proj"
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _run(monkeypatch, capsys, root: Path, *argv) -> str:
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    cli.main()
    return capsys.readouterr().out


def _js_project(tmp_path) -> Path:
    """Two JS files whose functions are not measured, one of them matching no layer: an unmeasured note and a note of
    the configuration, the second merged as the directory merges it"""
    return _project(tmp_path, {"package.json": "{}\n", ".headrace/rules.yaml": "layers:\n  - name: app\n    pattern: "
                               "'src/**'\n", "src/app.js": ADD, "lib/a&b.js": ADD})


def _clean_project(tmp_path) -> Path:
    """A Python project every check covers: no file of it has a skipped check"""
    return _project(tmp_path, {".headrace/rules.yaml": "layers:\n  - name: app\n    pattern: 'src/**'\n",
                               "src/app.py": "def add(a, b):\n    return a + b\n",
                               "src/test_app.py": "from src.app import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n"})


def _md_section(text: str) -> str:
    """The Skipped checks section of a Markdown document: from its heading to the next heading, check's Thresholds
    line after it (step 5 of the result design) or the end"""
    start = text.index("\n" + SECTION + "\n")
    ends = [end for end in (text.find("\n## ", start + 1), text.find("\n**Thresholds", start + 1)) if end != -1]
    return text[start:min(ends) if ends else len(text)].strip("\n")


def test_the_markdown_report_has_the_section_check_markdown_has(tmp_path, monkeypatch, capsys):
    """The section of check --format markdown, the same lines (the layer note counted for the directory, the unmeasured
    notes each once). Mutant: the report without the section"""
    root = _js_project(tmp_path)
    checked = _run(monkeypatch, capsys, root, "check", ".", "--format", "markdown")
    reported = _run(monkeypatch, capsys, root, "report", ".")
    assert _md_section(reported) == _md_section(checked)
    assert "- layer dependencies: 1 file matches no layer (lib/a&b.js)" in _md_section(reported)
    assert sum(line.startswith("- function length for JavaScript/TypeScript") for line in reported.splitlines()) == 1


def test_the_json_report_has_the_keys_check_json_has_at_the_same_places(tmp_path, monkeypatch, capsys):
    """skipped_checks of the whole and of each file, and unmeasured_functions when check has it, equal to those of
    check --format json, each file's key present for a file without a note too. Mutants: the whole's key left out; the
    files' keys left out; a file's key left out when empty"""
    root = _js_project(tmp_path)
    (root / "src/tool.py").write_text("def tool():\n    return 1\n", encoding="utf-8")
    checked = json.loads(_run(monkeypatch, capsys, root, "check", ".", "--format", "json"))
    reported = json.loads(_run(monkeypatch, capsys, root, "report", ".", "--format", "json"))
    assert reported["skipped_checks"] == checked["skipped_checks"] != []
    files = {f["file"]: f["skipped_checks"] for f in reported["files"]}
    assert files == {f["file"]: f["skipped_checks"] for f in checked["files"]} and [] in files.values()
    assert reported.get("unmeasured_functions") == checked.get("unmeasured_functions")


def test_the_json_report_counts_unreadable_functions_as_check_does(tmp_path, monkeypatch, capsys):
    """With the extra and its PHP grammar, the notes of the functions tree-sitter could not read are counted in one
    note, and unmeasured_functions is there as in check's output; without it, the notes name the extra. Mutant: each
    file's notes listed without the directory's merge"""
    from test_check_unmeasured_functions import ONE, TWO
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB")
    root = _project(tmp_path, {"composer.json": "{}\n", "src/Two.php": TWO, "src/One.php": ONE})
    checked = json.loads(_run(monkeypatch, capsys, root, "check", ".", "--format", "json"))
    reported = json.loads(_run(monkeypatch, capsys, root, "report", ".", "--format", "json"))
    assert reported["skipped_checks"] == checked["skipped_checks"]
    assert reported.get("unmeasured_functions") == checked.get("unmeasured_functions")
    assert len([n for n in reported["skipped_checks"] if n.startswith("function length for PHP")]) == 1


def test_the_html_report_has_a_section_with_the_same_lines_escaped(tmp_path, monkeypatch, capsys):
    """A Skipped checks section holding each note of check <dir>, escaped as the neighbouring sections are (the & of a
    file name as &amp;). Mutants: the section left out; a note not escaped"""
    root = _js_project(tmp_path)
    notes = json.loads(_run(monkeypatch, capsys, root, "check", ".", "--format", "json"))["skipped_checks"]
    page = _run(monkeypatch, capsys, root, "report", ".", "--format", "html")
    items = "".join(f"<li>{html.escape(note, quote=True)}</li>" for note in notes)
    assert f"    <h2>Skipped checks</h2>\n    <ul>{items}</ul>\n" in page
    assert "lib/a&amp;b.js" in page and "lib/a&b.js" not in page


def test_a_single_file_report_carries_that_files_notes(tmp_path, monkeypatch, capsys):
    """For a single file, the file's own notes, as check <file> gives them (the layer note not counted as a directory's
    note). Mutant: the directory's merge used for a single file"""
    root = _js_project(tmp_path)
    checked = json.loads(_run(monkeypatch, capsys, root, "check", "lib/a&b.js", "--format", "json"))
    reported = json.loads(_run(monkeypatch, capsys, root, "report", "lib/a&b.js", "--format", "json"))
    assert reported["skipped_checks"] == checked["skipped_checks"]
    assert reported["skipped_checks"][0].startswith("layer dependencies (the file matches no layer")
    markdown = _run(monkeypatch, capsys, root, "check", "lib/a&b.js", "--format", "markdown")
    assert _md_section(_run(monkeypatch, capsys, root, "report", "lib/a&b.js")) == _md_section(markdown)


@pytest.mark.parametrize("fmt", ["markdown", "html"])
def test_without_a_note_markdown_and_html_add_nothing(tmp_path, monkeypatch, capsys, fmt):
    """A project every check covers: no section. Mutant: the section written when empty"""
    root = _clean_project(tmp_path)
    assert json.loads(_run(monkeypatch, capsys, root, "check", ".", "--format", "json"))["skipped_checks"] == []
    out = _run(monkeypatch, capsys, root, "report", ".", "--format", fmt)
    assert "Skipped checks" not in out


@pytest.mark.parametrize("target", [".", "src/app.py"])
def test_without_a_note_the_json_keys_are_those_of_check(tmp_path, monkeypatch, capsys, target):
    """One schema: skipped_checks an empty list for the whole and each file, no unmeasured_functions, as check has it
    (directory and single file). Mutants: the key left out when empty; unmeasured_functions written when empty"""
    root = _clean_project(tmp_path)
    checked = json.loads(_run(monkeypatch, capsys, root, "check", target, "--format", "json"))
    reported = json.loads(_run(monkeypatch, capsys, root, "report", target, "--format", "json"))
    assert reported["skipped_checks"] == checked["skipped_checks"] == []
    assert all(f["skipped_checks"] == [] for f in reported["files"]) and reported["files"]
    assert "unmeasured_functions" not in reported and "unmeasured_functions" not in checked
