"""Step 4 of the accepted design of the result of a check, in the outputs for a person: a one-file report covers that
file only (the design's (e) and section 5.5; the designer's answer 9 B). Its Markdown overview has no Files line, its
Functions line counts the file's functions, its Circular dependencies line is dropped, and its Refactoring
Suggestions list only those that name the file; its HTML overview has no Files paragraph and no Circular dependencies
paragraph, and its list of cycles holds only those that name the file. A directory report keeps every line."""
import pytest

from conformance.entry_calls import cli

FILES = {
    "pkg/a.py": "from pkg import b\n\n\ndef first():\n    return b.second()\n\n\ndef third():\n    return 3\n",
    "pkg/b.py": "from pkg import a\n\n\ndef second():\n    return a.first()\n",
    "pkg/long.py": "".join(f"# note {n}\n" for n in range(12)) + "VALUE = 1\n",
    "pkg/solo.py": "def solo():\n    return 1\n",
}
RULES = "size:\n  max_file_lines: 10\n"


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("cycles")
    for rel, text in {".headrace/rules.yaml": RULES, **FILES}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _report(root, target, fmt):
    code, out = cli(root, "report", target, "--format", fmt)
    assert code == 0
    return out


def _overview(markdown: str):
    return markdown.split("## Overview\n", 1)[1].split("\n## ", 1)[0].splitlines()


def test_a_directory_s_markdown_overview_keeps_the_files_functions_and_cycles_lines(project):
    overview = _overview(_report(project, ".", "markdown"))
    assert "- **Files**: 4" in overview and "- **Functions**: 4" in overview
    assert "- **Circular dependencies**: 1" in overview


def test_a_one_file_markdown_overview_has_no_files_or_cycles_line_and_the_file_s_functions(project):
    overview = _overview(_report(project, "pkg/a.py", "markdown"))
    assert [line for line in overview if line.startswith(("- **Files**", "- **Circular dependencies**"))] == []
    assert "- **Functions**: 2" in overview
    assert "- **Functions**: 0" in _overview(_report(project, "pkg/long.py", "markdown"))


def _suggestions(markdown: str):
    if "## Refactoring Suggestions\n" not in markdown:
        return []
    section = markdown.split("## Refactoring Suggestions\n", 1)[1].split("\n## ", 1)[0]
    return [line for line in section.splitlines() if line.startswith("- ")]


def test_a_one_file_markdown_report_lists_only_the_suggestions_that_name_the_file(project):
    whole = _suggestions(_report(project, ".", "markdown"))
    assert len(whole) == 2 and any("file exceeds 10 lines" in line for line in whole)
    cycle = [line for line in whole if "circular dependency" in line]
    assert _suggestions(_report(project, "pkg/a.py", "markdown")) == cycle
    assert _suggestions(_report(project, "pkg/b.py", "markdown")) == cycle
    assert _suggestions(_report(project, "pkg/long.py", "markdown")) == [line for line in whole if line not in cycle]
    assert _suggestions(_report(project, "pkg/solo.py", "markdown")) == []


def test_a_directory_s_html_overview_keeps_the_files_and_cycles_paragraphs(project):
    page = _report(project, ".", "html")
    assert "<p><strong>Files</strong>: 4</p>" in page
    assert "<p><strong>Circular dependencies</strong>: 1</p>" in page and '<li class="cycle">' in page


def test_a_one_file_html_overview_has_no_files_or_cycles_paragraph(project):
    page = _report(project, "pkg/a.py", "html")
    assert "<strong>Files</strong>" not in page and "<strong>Circular dependencies</strong>: " not in page
    assert '<li class="cycle">' in page  # the cycle names pkg/a.py
    solo = _report(project, "pkg/solo.py", "html")
    assert '<li class="cycle">' not in solo and "<h2>Circular dependencies</h2>" not in solo
