"""Size ratings and exemptions that name their checks (W19, ruling D7 of 2026-11-20).

A file exempt from size is left out of everything a fully exempt file is left out of on account of its size: the
large-file and large-function suggestions, the over-limit counts of the trend and the quality rating; it is counted in
left_out under exempt. A file exempt from other checks only is rated as before.
"""
import pytest

from _size_limits import FUNCTION, limit
from headrace import Headrace
from headrace.tools.scan_tools import AnalyzeArchitectureTool
from headrace.tools.trend_tools import ScanTrendTool


def _function(name: str, lines: int) -> str:
    return f"def {name}():\n" + "    x = 1\n" * (lines - 2) + "    return x\n\n\n"


def _file(lines: int, function: str) -> str:
    head = _function(function, limit("python", FUNCTION) + 12)  # over Python's limit (design A)
    return head + "x = 1\n" * (lines - head.count("\n"))


def _guard(root, checks: str) -> Headrace:
    files = {"pyproject.toml": "", "src/app.py": "x = 1\n",
             "big/huge.py": _file(limit("python") + 200, "long_one"),  # over Python's file limit (design A)
             ".headrace/rules.yaml": f"exemptions:\n  - pattern: 'big/**'\n    reason: frozen\n    checks: {checks}\n"}
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(root))


def test_a_file_exempt_from_size_gets_no_size_suggestion_and_is_counted(tmp_path):
    guard = _guard(tmp_path, "[size]")
    assert guard.suggest_refactoring() == []
    assert guard.left_out_of_checks() == {"total": 1, "by_kind": {"exempt": 1}}
    result = AnalyzeArchitectureTool().execute(guard, {})
    assert result["issues_count"] == 0 and result["left_out"] == {"total": 1, "by_kind": {"exempt": 1}}
    guard.scan_project()
    snapshot = ScanTrendTool().execute(guard, {})["snapshots"][-1]
    assert (snapshot["files_over_limit"], snapshot["functions_over_limit"]) == (0, 0)
    assert snapshot["left_out"] == {"total": 1, "by_kind": {"exempt": 1}}
    assert not any(v.type == "size" for v in guard.check_file("big/huge.py").violations)


@pytest.mark.parametrize("checks", ["[naming]", "[test_presence, duplication]"])
def test_a_file_exempt_from_other_checks_is_rated_as_before(tmp_path, checks):
    guard = _guard(tmp_path, checks)
    assert sorted(s["type"] for s in guard.suggest_refactoring()) == ["large_file", "large_function"]
    assert guard.left_out_of_checks() == {"total": 0, "by_kind": {}}
    guard.scan_project()
    snapshot = ScanTrendTool().execute(guard, {})["snapshots"][-1]
    assert (snapshot["files_over_limit"], snapshot["functions_over_limit"]) == (1, 1)
    assert "left_out" not in snapshot


def test_the_trend_s_largest_file_leaves_out_a_file_exempt_from_size_as_section_10_says(tmp_path):
    # Rework RW11 of 2026-11-20 (review L-6): the sentence of CONFIG.md section 10 says what the trend does
    from pathlib import Path
    guard = _guard(tmp_path, "[size]")
    guard.scan_project()
    snapshot = ScanTrendTool().execute(guard, {})["snapshots"][-1]
    assert (snapshot["largest_file"], snapshot["largest_file_lines"]) == ("src/app.py", 1)
    config = (Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8")
    assert ("the file counts and the largest file of the scan include exempt files; the largest file of the trend is "
            "the largest of the files the size ratings take, so it leaves out the same files.") in config
    assert "the largest file of the scan and of the trend include exempt files" not in config
