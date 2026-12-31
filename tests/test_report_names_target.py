"""The reports name their target (the lead's rulings S1 and S2 of 2026-11-28 on step 7 of the design of the result of a
check; the designer's direction (d): the file first, in every output for a person).

- S1: a one-file report names its file in its overview, at the place a directory report has its Files line: the
  Markdown line `- **File**: <path>`, the HTML paragraph `<p><strong>File</strong>: <path></p>`, with the path the
  result's `file` gives; whether or not the file has findings, and for a file nothing checked.
- S2: a report of a directory that is not the project's root names it after the Project path line: `- **Directory**:
  <path>` and its paragraph, the result's `file` for that target. A report of the project's root is unchanged.
Each docstring names the mutant run against the implementation."""
import json

import pytest
import yaml

from headrace import cli

RULES = {"exemptions": [{"pattern": "src/old.py", "reason": "kept"}]}
FILES = {"src/fine.py": "def fine_value():\n    return 1\n", "src/BadName.py": "def BadName():\n    return 1\n",
         "src/old.py": "X = 1\n", "tests/test_fine.py": "def test_fine():\n    assert True\n"}


@pytest.fixture
def project(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(RULES), encoding="utf-8")
    for rel, text in FILES.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    return tmp_path


def _report(monkeypatch, capsys, root, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr("sys.argv", ["headrace", "report", *argv])
    cli.main()
    return capsys.readouterr().out


def _lines(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


@pytest.mark.parametrize("rel", ["src/fine.py", "src/BadName.py", "src/old.py"])
def test_a_one_file_report_names_its_file_where_a_directory_report_has_its_files_line(project, monkeypatch, capsys,
                                                                                    rel):
    """S1, Markdown: after the Language line, before the Functions line, whether the file has findings (BadName.py),
    none (fine.py) or nothing checked it (old.py). Mutant: the line printed only for a file with findings"""
    lines = _lines(_report(monkeypatch, capsys, project, rel))
    language = next(i for i, line in enumerate(lines) if line.startswith("- **Language**"))
    assert lines[language + 1] == f"- **File**: {rel}"
    assert lines[language + 2].startswith("- **Functions**")


@pytest.mark.parametrize("rel", ["src/fine.py", "src/old.py"])
def test_the_html_report_of_one_file_names_it_in_a_paragraph_of_its_overview(project, monkeypatch, capsys, rel):
    """S1, HTML: the paragraph after the Language paragraph. Mutant: the paragraph left out of the HTML report"""
    lines = _lines(_report(monkeypatch, capsys, project, rel, "--format", "html"))
    language = next(i for i, line in enumerate(lines) if line.startswith("<p><strong>Language</strong>"))
    assert lines[language + 1] == f"<p><strong>File</strong>: {rel}</p>"


def test_the_file_line_gives_the_path_of_the_result(project, monkeypatch, capsys):
    """S1: the result's file for the same target (a path given as ./src/fine.py is src/fine.py there). Mutant: the
    argument as given"""
    answer = json.loads(_report(monkeypatch, capsys, project, "./src/fine.py", "--format", "json"))
    assert f"- **File**: {answer['file']}" in _report(monkeypatch, capsys, project, "./src/fine.py")


@pytest.mark.parametrize("fmt,line", [("markdown", "- **Directory**: src"),
                                      ("html", "<p><strong>Directory</strong>: src</p>")])
def test_a_report_of_a_subdirectory_names_it_after_the_project_path(project, monkeypatch, capsys, fmt, line):
    """S2: the line right after the Project path line, the result's file for the target. Mutant: no line"""
    lines = _lines(_report(monkeypatch, capsys, project, "src", "--format", fmt))
    project_line = next(i for i, text in enumerate(lines) if "Project path" in text)
    assert lines[project_line + 1] == line
    answer = json.loads(_report(monkeypatch, capsys, project, "src", "--format", "json"))
    assert answer["file"] == "src"


@pytest.mark.parametrize("fmt", ["markdown", "html"])
@pytest.mark.parametrize("target", [".", "ROOT"])
def test_a_report_of_the_project_root_has_no_directory_line(project, monkeypatch, capsys, fmt, target):
    """S2: the root, given as . or as its absolute path, is named by the Project path line alone; a directory report
    has no File line. Mutant: the Directory line printed for every directory"""
    out = _report(monkeypatch, capsys, project, str(project) if target == "ROOT" else target, "--format", fmt)
    assert "Directory" not in out and "<strong>File</strong>" not in out and "**File**" not in out
