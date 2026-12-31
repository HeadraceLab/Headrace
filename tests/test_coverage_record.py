"""scripts/coverage_record.py (G-19): the JSON report of coverage.py as a record in docs/COVERAGE.md.

A made-up report: the record names the date, the commit, the Python version and the version of coverage.py, gives
the line and branch coverage of each package of src/headrace and of the whole, lists the ten modules with the lowest line
coverage, and lands before the end marker of the records, after the records already there. The committed
docs/COVERAGE.md has the frame the script writes into."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("coverage_record", ROOT / "scripts" / "coverage_record.py")
coverage_record = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(coverage_record)


def _summary(statements, lines, branches, covered):
    return {"summary": {"num_statements": statements, "covered_lines": lines, "num_branches": branches,
                        "covered_branches": covered, "percent_covered": 0.0}}


def _report() -> dict:
    files = {"src/headrace/__init__.py": _summary(10, 10, 0, 0), "src/headrace/core.py": _summary(200, 150, 40, 20),
             "src/headrace/checkers/base.py": _summary(100, 90, 20, 15),
             "src/headrace/checkers/size.py": _summary(50, 10, 10, 2)}
    files.update({f"src/headrace/tools/tool_{n:02d}.py": _summary(20, 20 - n, 4, 4) for n in range(10)})
    totals = {"num_statements": sum(f["summary"]["num_statements"] for f in files.values()),
              "covered_lines": sum(f["summary"]["covered_lines"] for f in files.values()),
              "num_branches": sum(f["summary"]["num_branches"] for f in files.values()),
              "covered_branches": sum(f["summary"]["covered_branches"] for f in files.values())}
    return {"meta": {"version": "7.6.1", "branch_coverage": True}, "files": files, "totals": totals}


EXPECTED = """### 2026-11-24 08:00 UTC, Headrace `abcdef12`, Python 3.12.16, coverage.py 7.6.1

| Package | Statements | Lines | Branches |
|---|---|---|---|
| `headrace` | 210 | 76.2 % | 50.0 % |
| `headrace.checkers` | 150 | 66.7 % | 56.7 % |
| `headrace.tools` | 200 | 77.5 % | 100.0 % |
| **total** | 560 | 74.1 % | 70.0 % |

The 10 least covered modules:

| Module | Statements | Lines | Branches |
|---|---|---|---|
| `headrace.checkers.size` | 50 | 20.0 % | 20.0 % |
| `headrace.tools.tool_09` | 20 | 55.0 % | 100.0 % |
| `headrace.tools.tool_08` | 20 | 60.0 % | 100.0 % |
| `headrace.tools.tool_07` | 20 | 65.0 % | 100.0 % |
| `headrace.tools.tool_06` | 20 | 70.0 % | 100.0 % |
| `headrace.core` | 200 | 75.0 % | 50.0 % |
| `headrace.tools.tool_05` | 20 | 75.0 % | 100.0 % |
| `headrace.tools.tool_04` | 20 | 80.0 % | 100.0 % |
| `headrace.tools.tool_03` | 20 | 85.0 % | 100.0 % |
| `headrace.checkers.base` | 100 | 90.0 % | 75.0 % |
"""


def test_the_record_gives_each_package_the_total_and_the_least_covered_modules():
    assert coverage_record.record_text(_report(), "2026-11-24 08:00", "abcdef12", "3.12.16") == EXPECTED


def test_a_module_without_statements_or_branches_is_shown_without_a_figure():
    report = {"meta": {"version": "7.6.1"}, "files": {"src/headrace/empty.py": _summary(0, 0, 0, 0)}}
    assert "| `headrace.empty` | 0 | - | - |" in coverage_record.record_text(report, "d", "c", "3.12").splitlines()


def test_main_appends_each_record_before_the_end_marker(tmp_path, capsys):
    report = tmp_path / "coverage.json"
    report.write_text(json.dumps(_report()), encoding="utf-8")
    document = tmp_path / "COVERAGE.md"
    document.write_text(f"# Records\n\n{coverage_record.END}\n", encoding="utf-8")
    assert coverage_record.main([str(report), "--output", str(document)]) == 0
    assert coverage_record.main([str(report), "--output", str(document)]) == 0
    text = document.read_text(encoding="utf-8")
    assert text.count("### ") == 2 and text.endswith(f"\n{coverage_record.END}\n")
    assert text.index("The 10 least covered modules") < text.rindex("### ")
    assert capsys.readouterr().out.splitlines() == [f"lines 74.1 %, branches 70.0 %: recorded in {document}"] * 2


def test_a_document_without_its_end_marker_is_refused(tmp_path):
    document = tmp_path / "COVERAGE.md"
    document.write_text("# Records\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="end marker"):
        coverage_record.add_record(document, "### a record\n")


def test_the_committed_document_has_the_frame_of_the_records():
    text = (ROOT / "docs" / "COVERAGE.md").read_text(encoding="utf-8")
    assert text.count(coverage_record.END) == 1 and text.rstrip().endswith(coverage_record.END)
    assert "scripts/test-matrix.sh --coverage" in text


def test_a_record_not_yet_committed_does_not_mark_the_next_one(tmp_path):
    import subprocess

    def git(*args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=tmp_path,
                              capture_output=True, text=True, check=True).stdout.strip()
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "COVERAGE.md").write_text(f"{coverage_record.END}\n", encoding="utf-8")
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    git("init", "-q")
    git("add", ".")
    git("commit", "-q", "-m", "c")
    head = git("rev-parse", "--short=8", "HEAD")
    (tmp_path / "docs" / "COVERAGE.md").write_text(f"### a record\n{coverage_record.END}\n", encoding="utf-8")
    assert coverage_record.commit_of(tmp_path) == head
    (tmp_path / "a.py").write_text("x = 2\n", encoding="utf-8")
    assert coverage_record.commit_of(tmp_path) == head + "+changes"
