"""The summary of headrace check <dir> counts and lists the project findings apart from the source files, as report does
(end-to-end campaign 1, P-017): "Files that do not pass" names source files only, a line of its own names the files
of the project findings (a missing one written as missing, "renv.lock (missing)"), and the JSON output carries
report's project_findings count. A project without project findings gets the output it got before.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import sys
from pathlib import Path

from headrace import cli

import _changelog

RULES = ("r:\n  entry_points: [run.R]\n  artifacts: {allowed: ['data/**', 'output/**']}\n"
         "  require: {renv_lock: true, gitignored: ['output/']}\ntest_presence:\n  enabled: false\n")
BROKEN = {
    ".headrace/rules.yaml": RULES,
    "run.R": "source('scripts/load.R')\n",
    "R/helpers.R": "clean_data <- function(df) {\n  df\n}\n",
    "scripts/load.R": "source('R/helpers.R')\nload_raw <- function() {\n  1\n}\n",
    "data/raw.csv": "x\n1\n",
    "results.rds": "rds\n",
}
PROJECTS = "renv.lock (missing), .gitignore (missing), results.rds"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_the_text_summary_lists_the_project_findings_apart(tmp_path, monkeypatch, capsys):
    """Files that do not pass names the source file only, and the project findings have a line of their own, the
    missing files written as missing. Mutant: the project results left among the blocked files"""
    root = _write(tmp_path, BROKEN)
    code, out = _run(monkeypatch, capsys, "check", str(root))
    assert code == 1
    lines = out.splitlines()
    assert "Files that do not pass (1): scripts/load.R" in lines
    assert f"Project findings (3): {PROJECTS}" in lines
    assert lines.index("Files that do not pass (1): scripts/load.R") + 1 == lines.index(f"Project findings (3): {PROJECTS}")


def test_a_file_that_exists_is_not_called_missing(tmp_path, monkeypatch, capsys):
    """With a .gitignore that does not ignore output/, the finding stays on .gitignore, which exists. Mutant: every
    project file written as missing"""
    root = _write(tmp_path, {**BROKEN, ".gitignore": "*.tmp\n"})
    _, out = _run(monkeypatch, capsys, "check", str(root))
    assert "Project findings (3): renv.lock (missing), .gitignore, results.rds" in out.splitlines()


def test_only_project_findings_give_no_files_line(tmp_path, monkeypatch, capsys):
    """When every source file passes, only the project line names what does not pass. Mutant: an empty "Files that do
    not pass (0)" line"""
    files = {**BROKEN, "scripts/load.R": "load_raw <- function() {\n  1\n}\n"}
    _, out = _run(monkeypatch, capsys, "check", str(_write(tmp_path, files)))
    assert "Files that do not pass" not in out
    assert f"Project findings (3): {PROJECTS}" in out.splitlines()


def test_the_json_output_carries_the_report_count(tmp_path, monkeypatch, capsys):
    """check --format json carries project_findings, the count report's summary has, and its summary counts the source
    files apart. Mutant: project_findings left out of the JSON output"""
    root = _write(tmp_path, BROKEN)
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    checked = json.loads(out)
    _, out = _run(monkeypatch, capsys, "report", str(root), "--format", "json")
    assert checked["project_findings"] == json.loads(out)["summary"]["project_findings"] == 3
    assert f"1 of 3 files does not pass; 3 project findings ({PROJECTS})" in checked["summary"]


def test_the_combined_summary_counts_the_source_files(tmp_path, monkeypatch, capsys):
    """The summary sentence counts the three R sources, not the three project files beside them. Mutant: the project
    results counted among the files"""
    root = _write(tmp_path, BROKEN)
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    assert ": 1 of 3 files does not pass;" in json.loads(out)["summary"]


def test_the_markdown_output_lists_them_apart(tmp_path, monkeypatch, capsys):
    """check --format markdown lists the source file under "Files that do not pass" and the project files under
    "Project findings". Mutant: the markdown output without the project section"""
    root = _write(tmp_path, BROKEN)
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "markdown")
    blocked = out[out.index("## Files that do not pass"):out.index("## Project findings")]
    assert "scripts/load.R" in blocked and "renv.lock" not in blocked
    assert "## Project findings (3)\n\n- renv.lock (missing)\n- .gitignore (missing)\n- results.rds\n" in out


def test_a_project_without_project_findings_is_unchanged(tmp_path, monkeypatch, capsys):
    """A Python project: the text output keeps its lines and the JSON output its keys (the regression rule).
    Mutant: the project line written with an empty list"""
    root = _write(tmp_path, {"pyproject.toml": "", "src/bad_Module.py": "def BadName():\n    return 1\n",
                             ".headrace/rules.yaml": "naming:\n  functions: snake_case\n"})
    _, out = _run(monkeypatch, capsys, "check", str(root))
    assert "Project findings" not in out
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    assert set(json.loads(out)) == {"file", "risk_score", "go_ahead", "summary", "violations", "skipped_checks",
                                    "skips",  # design K3
                                    "thresholds", "risk_level", "files", "unread_sources",  # ruling S1
                                    "files_checked", "files_not_checked", "analysis_modes"}  # RV2, step 5b


def test_the_documents_describe_the_check_summary():
    """CONFIG.md section 14 and the CHANGELOG describe the summary of check <dir>, with the line as the code writes
    it. Mutant: the line's wording changed in the code alone"""
    from headrace.cli_check_summary import PROJECT_FINDINGS_LINE
    from headrace.core_directory_summary import MISSING_FILE
    root = Path(__file__).resolve().parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    line = PROJECT_FINDINGS_LINE.format(count=3, files=", ".join(
        [MISSING_FILE.format(file="renv.lock"), ".gitignore", "results.rds"]))
    assert line == "Project findings (3): renv.lock (missing), .gitignore, results.rds"
    assert "The summary of `check <dir>` counts and lists them the same way: `Files that do not pass` names the " \
           f"source files, and a line of its own the files of the project findings, a missing file written as " \
           f"missing (`{line}`)" in config
    unreleased = _changelog.since("internal 0.1.1")
    assert "- The summary of `headrace check <dir>` counts and lists the R project findings apart from the source " \
           "files, as `report` does" in unreleased
