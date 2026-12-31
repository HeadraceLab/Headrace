"""The documents describe the tree-sitter worker pool the way the code behaves.

- GUIDE.md: the environment variable table has HEADRACE_TREE_SITTER_WORKERS (a positive whole number, by default the
  number of scan workers, used by parallel scans), and the "Regex-based parsing is approximate" limitation no longer
  says one worker per process;
- docs/API.md: the tree-sitter section names the variable, the pool and the shared circuit breaker, and the caching
  section says that ParallelScanner.scan_files opens the pool;
- docs/CHANGELOG.md: the Unreleased section records the variable and the measured scan times.
"""
from pathlib import Path

from headrace import ts_worker

import _changelog

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
VARIABLE = f"`{ts_worker.WORKERS_ENV}`"


def _row(name):
    return next(line for line in README.splitlines() if line.startswith(f"| `{name}` |"))


def test_the_readme_lists_the_variable():
    row = _row(ts_worker.WORKERS_ENV)
    assert "positive whole number" in row and "`ProjectScanning.scan_parallel`" in row
    assert "circuit breaker" in row and "shared" in row
    assert row.rstrip().endswith("| The number of scan workers (4) |")


def test_the_readme_limitation_describes_the_pool():
    bullet = next(line for line in README.splitlines() if line.startswith("- **Regex-based parsing is approximate**"))
    assert "one per process" not in bullet
    assert VARIABLE in bullet


def test_the_api_describes_the_pool():
    section = API[API.index("Tree-sitter runs in a worker process"):API.index("The first exchange with a new worker")]
    assert "one resident subprocess per process" not in section
    assert VARIABLE in section and "`ts_worker.pool_workers(" in section and "shared" in section
    caching = API[API.index("### Caching (`headrace.incremental`, `headrace.parallel`)"):API.index("## Size trend")]
    assert VARIABLE in caching


def test_the_changelog_records_the_pool():
    unreleased = _changelog.since("internal 0.1.1")
    assert VARIABLE in unreleased
    entry = next(line for line in unreleased.splitlines() if VARIABLE in line)
    assert "400" in entry and "1.14 s" in entry and "0.49 s" in entry
