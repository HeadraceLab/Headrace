"""The order of the violations in the text and Markdown output (feature wishes of 2026-11-20, ruling A10).

Errors first, then warnings, then info; inside one severity the order of today (file by path, then the order the
checks give), so a known finding of the baseline keeps its place inside its severity. The JSON output keeps the order
of the data.

Ruling A10a to A10c (the lead's addition of 2026-11-21): every listing of violations meant for a person uses the one
ordering function, cli_check_output.by_severity; LISTINGS names them all and one test reads the same violations
through each."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import cli

RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [repositories]
  - name: repositories
    pattern: "src/repositories/**"
    forbidden_dependencies: []
"""
# The naming checker runs before the layer checker: a warning, then an error, then the test-file check's info
PAGE = "def BadName():\n    return 1\n\n\nfrom src.repositories import store\n"


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    write(root / "pyproject.toml", "")
    write(root / ".headrace" / "rules.yaml", RULES)
    write(root / "src" / "repositories" / "store.py", "def helper():\n    return 1\n")
    write(root / "src" / "views" / "page.py", PAGE)
    write(root / "src" / "views" / "a_first.py", "def AlsoBad():\n    return 1\n")
    return root


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def text_rows(out: str) -> list:
    """(mark, type, location) of each violation line of the text output"""
    return re.findall(r"^  (❌|⚠️|ℹ️) \[(\w+)\](?: \[baseline\])?(?: \(([^)]*)\))?", out, re.M)


def markdown_rows(out: str) -> list:
    """(type, severity, location) of each row of the Markdown violations table (its last column is the rule)"""
    rows = re.findall(r"^\| (\w+) \| (error|warning|info) \| .* \| ([^|]*) \| [^|]* \|$", out, re.M)
    return [(kind, severity, location.strip()) for kind, severity, location in rows]


def test_one_file_lists_errors_first_in_the_text_output(project, monkeypatch, capsys):
    _, out = run(["check", "src/views/page.py"], monkeypatch, capsys, project)
    assert text_rows(out) == [("❌", "dependency", "line 5"), ("⚠️", "naming", "line 1"), ("ℹ️", "test_presence", "")]


def test_a_directory_lists_errors_first_then_files_by_path_in_the_text_output(project, monkeypatch, capsys):
    _, out = run(["check", "src"], monkeypatch, capsys, project)
    assert text_rows(out) == [
        ("❌", "dependency", "src/views/page.py:5"),
        ("⚠️", "naming", "src/views/a_first.py:1"),
        ("⚠️", "naming", "src/views/page.py:1"),
        ("ℹ️", "test_presence", "src/repositories/store.py"),
        ("ℹ️", "test_presence", "src/views/a_first.py"),
        ("ℹ️", "test_presence", "src/views/page.py"),
    ]


def test_one_file_lists_errors_first_in_the_markdown_output(project, monkeypatch, capsys):
    _, out = run(["check", "src/views/page.py", "--format", "markdown"], monkeypatch, capsys, project)
    assert [row[:2] for row in markdown_rows(out)] == [("dependency", "error"), ("naming", "warning"),
                                                       ("test_presence", "info")]


def test_a_directory_lists_errors_first_in_the_markdown_output(project, monkeypatch, capsys):
    _, out = run(["check", "src", "--format", "markdown"], monkeypatch, capsys, project)
    assert markdown_rows(out) == [
        ("dependency", "error", "src/views/page.py:5"),
        ("naming", "warning", "src/views/a_first.py:1"),
        ("naming", "warning", "src/views/page.py:1"),
        ("test_presence", "info", "src/repositories/store.py"),
        ("test_presence", "info", "src/views/a_first.py"),
        ("test_presence", "info", "src/views/page.py"),
    ]


def test_the_json_output_keeps_the_order_of_the_checks(project, monkeypatch, capsys):
    _, out = run(["check", "src/views/page.py", "--format", "json"], monkeypatch, capsys, project)
    assert [v["type"] for v in json.loads(out)["violations"]] == ["naming", "dependency", "test_presence"]


def test_a_known_finding_keeps_its_place_inside_its_severity(project, monkeypatch, capsys):
    run(["baseline"], monkeypatch, capsys, project)
    write(project / "src" / "views" / "a_first.py", "def AlsoBad():\n    return 1\n\n\ndef ZNew():\n    return 2\n")
    _, out = run(["check", "src"], monkeypatch, capsys, project)
    warnings = [line.strip() for line in out.splitlines() if line.startswith("  ⚠️")]
    assert [re.sub(r" does not follow.*", "", line) for line in warnings] == [
        "⚠️ [naming] [baseline] (src/views/a_first.py:1) function name 'AlsoBad'",
        "⚠️ [naming] (src/views/a_first.py:5) function name 'ZNew'",
        "⚠️ [naming] [baseline] (src/views/page.py:1) function name 'BadName'",
    ]
    assert text_rows(out)[0] == ("❌", "dependency", "src/views/page.py:5")


def test_the_per_file_blocks_of_the_markdown_report_list_errors_first(project, monkeypatch, capsys):
    _, out = run(["report", "src", "--format", "markdown"], monkeypatch, capsys, project)
    block = out.split("### src/views/page.py", 1)[1].split("\n\n", 2)[1]
    assert [line.split()[1] for line in block.splitlines()] == ["❌", "⚠️", "ℹ️"]


# ---------- A10a to A10c: one order in every listing meant for a person ----------

SEVERITY_OF_MARK = {"❌": "error", "⚠️": "warning", "ℹ️": "info"}


def marks_in(text: str) -> list:
    """The severities of the marked lines of a listing, in order"""
    return [SEVERITY_OF_MARK[m] for m in re.findall(r"^\s*-? ?(❌|⚠️|ℹ️) (?!src/views/page\.py:)", text, re.M)]


def check_text(out):
    return marks_in(out.split("Found ", 1)[1])


def check_markdown(out):
    return [severity for _, severity, _ in markdown_rows(out)]


def pre_commit_lines(out):
    """pre-commit prints a header per severity group (errors, then warnings; info is not printed)"""
    return [SEVERITY_OF_MARK[m] for m in re.findall(r"^(❌|⚠️) +src/views/page\.py", out, re.M)]


def report_markdown(out):
    return marks_in(out.split("### src/views/page.py", 1)[1].split("\n\n", 2)[1])


def report_html(out):
    return re.findall(r'<td class="(error|warning|info)">', out)


# (name, argv, reader); the severities each listing shows
LISTINGS = [
    ("check text, one file", ["check", "src/views/page.py"], check_text),
    ("check text, a directory", ["check", "src/views"], check_text),
    ("check Markdown, one file", ["check", "src/views/page.py", "--format", "markdown"], check_markdown),
    ("check Markdown, a directory", ["check", "src/views", "--format", "markdown"], check_markdown),
    ("pre-commit, the lines per file", ["pre-commit", "--staged"], pre_commit_lines),
    ("report Markdown, the section per file", ["report", "src/views", "--format", "markdown"], report_markdown),
    ("report HTML", ["report", "src/views", "--format", "html"], report_html),
]


def test_every_listing_for_a_person_gives_the_same_order(project, monkeypatch, capsys):
    (project / "src" / "views" / "a_first.py").unlink()
    empty = project.parent / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1"}.items():
        monkeypatch.setenv(key, value)
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    subprocess.run(["git", "add", "src/views/page.py"], cwd=project, check=True)
    order = ["error", "warning", "info"]
    seen = {}
    for name, argv, reader in LISTINGS:
        _, out = run(argv, monkeypatch, capsys, project)
        seen[name] = reader(out)
    assert seen == {name: order if name != "pre-commit, the lines per file" else order[:2] for name, _, _ in LISTINGS}


def test_the_listings_call_the_one_ordering_function(project, monkeypatch, capsys):
    """by_severity, through LISTING_ORDER, is the one place the order is decided: reversed, every listing reverses"""
    from headrace import cli_check_output
    monkeypatch.setattr(cli_check_output, "LISTING_ORDER", ("info", "warning", "error"))
    (project / "src" / "views" / "a_first.py").unlink()
    empty = project.parent / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1"}.items():
        monkeypatch.setenv(key, value)
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    subprocess.run(["git", "add", "src/views/page.py"], cwd=project, check=True)
    seen = {}
    for name, argv, reader in LISTINGS:
        _, out = run(argv, monkeypatch, capsys, project)
        seen[name] = reader(out)
    reverse = ["info", "warning", "error"]
    assert seen == {name: reverse if name != "pre-commit, the lines per file" else reverse[1:] for name, _, _ in LISTINGS}


# The GUIDE's sentence on the order says what pre-commit prints per file: its errors and warnings, errors first
# (review of the R0 batch, finding A10-L1: it printed no info line, and the sentence said it listed info)
README_ORDER = ("and the lines `pre-commit` prints per file, which hold the errors and warnings, list the errors "
                "first;")


def test_the_readme_says_what_pre_commit_prints_per_file(project, monkeypatch, capsys):
    (project / "src" / "views" / "a_first.py").unlink()
    empty = project.parent / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1"}.items():
        monkeypatch.setenv(key, value)
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    subprocess.run(["git", "add", "src/views/page.py"], cwd=project, check=True)
    _, out = run(["pre-commit", "--staged"], monkeypatch, capsys, project)
    assert pre_commit_lines(out) == ["error", "warning"] and "test_presence" not in out
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    bullet = next(line for line in readme.splitlines() if line.startswith("- **Order**: "))
    assert README_ORDER in bullet and "the lines `pre-commit` prints per file, and" not in bullet
