#!/usr/bin/env python3
"""Append a record of the test suite's coverage to docs/COVERAGE.md, from the JSON report of coverage.py.

Usage:
    python scripts/coverage_record.py COVERAGE_JSON [--output FILE]

scripts/test-matrix.sh --coverage runs it in its coverage lane, after the suite passed under `coverage run --branch`,
with the lane's interpreter. The record names the date (UTC), the commit of the working tree, the Python version, the
version of coverage.py, the line and branch coverage of each package of src/headrace and of the whole, and the ten
modules with the lowest line coverage."""
import argparse
import datetime
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

TREE = Path(__file__).resolve().parent.parent
END = "<!-- coverage_record: end of records -->"
LEAST = 10


def _percent(covered: int, total: int) -> str:
    return f"{100 * covered / total:.1f} %" if total else "-"


def _module(path: str) -> str:
    """src/headrace/checkers/base.py -> headrace.checkers.base (the path as coverage.py reports it, either separator)"""
    parts = Path(path.replace("\\", "/")).with_suffix("").parts
    return ".".join(parts[parts.index("headrace"):] if "headrace" in parts else parts)


def summaries(report: dict) -> dict:
    """module -> (statements, covered lines, branches, covered branches)"""
    found = {}
    for path, entry in report["files"].items():
        summary = entry["summary"]
        found[_module(path)] = (summary["num_statements"], summary["covered_lines"], summary.get("num_branches", 0),
                                summary.get("covered_branches", 0))
    return found


def packages(modules: dict) -> dict:
    """package -> the sums of its modules (a package is the directory of a module; headrace.__init__ is in headrace)"""
    sums = {}
    for module, figures in modules.items():
        package = module.rsplit(".", 1)[0] if "." in module else module
        sums[package] = tuple(a + b for a, b in zip(sums.get(package, (0, 0, 0, 0)), figures))
    return dict(sorted(sums.items()))


def _row(name: str, figures: tuple) -> str:
    statements, lines, branches, covered = figures
    return f"| `{name}` | {statements} | {_percent(lines, statements)} | {_percent(covered, branches)} |"


def record_text(report: dict, date: str, commit: str, python: str) -> str:
    modules = summaries(report)
    total = tuple(sum(column) for column in zip(*modules.values())) if modules else (0, 0, 0, 0)
    header = "| {} | Statements | Lines | Branches |\n|---|---|---|---|"
    lines = [f"### {date} UTC, Headrace `{commit}`, Python {python}, coverage.py {report['meta']['version']}", "",
             header.format("Package")]
    lines += [_row(name, figures) for name, figures in packages(modules).items()]
    lines += [_row("total", total).replace("`total`", "**total**"), "", f"The {LEAST} least covered modules:", "",
              header.format("Module")]
    least = sorted(modules.items(), key=lambda item: (item[1][1] / item[1][0] if item[1][0] else 1.0,
                                                      -(item[1][0] - item[1][1]), item[0]))[:LEAST]
    lines += [_row(name, figures) for name, figures in least]
    return "\n".join(lines) + "\n"


def commit_of(tree: Path = TREE) -> str:
    """The commit of the tree, with +changes when a tracked file differs; the records document itself does not count,
    so a record not yet committed does not mark the next one"""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    commit = subprocess.run(["git", "-C", str(tree), "rev-parse", "--short=8", "HEAD"], capture_output=True, text=True,
                            env=env).stdout.strip() or "unknown"
    changed = subprocess.run(["git", "-C", str(tree), "status", "--porcelain", "--untracked-files=no", "--", ".",
                              ":(exclude)docs/COVERAGE.md"], capture_output=True, text=True, env=env).stdout.strip()
    return commit + ("+changes" if changed else "")


def add_record(output: Path, text: str) -> None:
    document = output.read_text(encoding="utf-8")
    if document.count(END) != 1:
        raise SystemExit(f"{output}: the end marker of the records ({END}) is missing or not alone")
    output.write_text(document.replace(END, text + "\n" + END), encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("report", type=Path, help="the JSON report of coverage.py (coverage json)")
    parser.add_argument("--output", type=Path, default=TREE / "docs" / "COVERAGE.md")
    args = parser.parse_args(argv)
    report = json.loads(args.report.read_text(encoding="utf-8"))
    date = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    text = record_text(report, date, commit_of(), platform.python_version())
    add_record(args.output, text)
    total = report["totals"]
    print(f"lines {_percent(total['covered_lines'], total['num_statements'])}, branches "
          f"{_percent(total.get('covered_branches', 0), total.get('num_branches', 0))}: recorded in {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
