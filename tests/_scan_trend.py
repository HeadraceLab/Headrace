"""Helpers and fixtures shared by tests/test_scan_trend.py and tests/test_scan_trend_report.py: the history path, a
project with long functions, history entries and the captured log records."""
import logging
from pathlib import Path

import pytest

from headrace import trend

HISTORY = Path(".headrace") / "cache" / "history.jsonl"


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _long_function(name: str, body_lines: int) -> str:
    return f"def {name}():\n" + "".join(f"    x{i} = {i}\n" for i in range(body_lines)) + "    return 0\n"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    _write(root, "pyproject.toml", "[project]\nname = 'demo'\n")
    _write(root, "a.py", "import b\n\n\ndef run():\n    return b.helper()\n")
    _write(root, "b.py", "import a\n\n\ndef helper():\n    return 1\n")
    _write(root, "big.py", _long_function("long_one", 80) + "\n\n" + _long_function("short_one", 1))
    _write(root, "web/app.js", "function start() {\n  return 1;\n}\n")
    return root


def _entry(minute: int, **fields):
    snapshot = trend.build_snapshot({"files": [], "functions": {}}, now=minute * 60.0)
    snapshot.update(fields)
    return snapshot


@pytest.fixture
def log_records():
    records = []

    class _Collect(logging.Handler):
        def emit(self, record):
            records.append(record)

    handler = _Collect(level=logging.DEBUG)
    logger = logging.getLogger("headrace")
    logger.addHandler(handler)
    try:
        yield records
    finally:
        logger.removeHandler(handler)
