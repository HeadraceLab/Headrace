"""Design tests B-9 and B-10: explain_violation knows duplicate_content, and the MCP scan_project leaves the body
hashes out of its entries while the live scan results keep them"""
import pytest

from headrace import Headrace
from headrace.tools.check_tools import CheckFileTool
from headrace.tools.explain_tools import ExplainViolationTool
from headrace.tools.scan_tools import ScanProjectTool

PY = '''def {name}(items, limit):
    total = 0
    seen = set()
    for item in items:
        if item.key in seen:
            continue
        seen.add(item.key)
        total += item.size * 2
        if total > limit:
            return total
    return total
'''
RECORD = ["copy", 1, 11, 52, "0123456789abcdef" * 2]


@pytest.fixture
def guard(tmp_path):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text(PY.format(name="summed"), encoding="utf-8")
    (tmp_path / "src" / "b.py").write_text(PY.format(name="copy"), encoding="utf-8")
    return Headrace(str(tmp_path))


# ---------- B-9 ----------

def test_explain_violation_knows_duplicate_bodies(guard):
    result = ExplainViolationTool().execute(guard, {"violation_type": "duplicate_content", "message": "m"})
    assert "same body" in result["explanation"] and "0 points" in result["explanation"]
    assert any("duplication.content.ignore" in fix for fix in result["fixes"])
    assert any("duplication.content.severity" in fix for fix in result["fixes"])


# ---------- B-10 ----------

def test_scan_project_leaves_the_body_hashes_out(guard, monkeypatch):
    scanned = guard.scan_project()
    entry = next(item for item in scanned["files"] if item["path"] == "src/a.py")
    entry["content_hashes"] = [list(RECORD)]
    entry["content_hashes_truncated"] = True
    entry["test_code"] = False
    out = ScanProjectTool().execute_tool(guard, {"detail": "full"})
    shown = next(item for item in out["files"] if item["path"] == "src/a.py")
    assert "content_hashes" not in shown and "content_hashes_truncated" not in shown and "test_code" not in shown
    assert {key: value for key, value in entry.items()
            if not key.startswith("content_hashes") and key != "test_code"} == shown
    # The live scan results keep both fields
    assert guard.scan_project()["files"] is scanned["files"]
    assert entry["content_hashes"] == [RECORD] and entry["content_hashes_truncated"] is True
    assert out["files"] is not scanned["files"]


def test_scan_project_keeps_every_other_key(guard):
    out = ScanProjectTool().execute_tool(guard, {"detail": "full"})
    scanned = guard.scan_project()
    assert set(out) == set(scanned) | {"unread_sources", "warnings_count"}  # follow-up ruling S1; line N of K6
    assert [item["path"] for item in out["files"]] == [item["path"] for item in scanned["files"]]


def test_after_scan_project_check_file_still_reports_a_copy(guard):
    out = ScanProjectTool().execute_tool(guard, {"detail": "full"})
    assert all("content_hashes" not in item for item in out["files"])
    assert any("content_hashes" in item for item in guard.scan_project()["files"])
    result = CheckFileTool().execute_tool(guard, {"file_path": "src/a.py"})
    assert [v["message"] for v in result["violations"] if v["type"] == "duplicate_content"] == [
        "function 'summed' (lines 1-11, 11 lines) has the same body as 'copy' in src/b.py:1"]
