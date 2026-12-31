"""Queue row AZL-62: a write that closes a cycle (the dependency_cycle finding, which only a check of code about to be
written makes and the baseline never records) marked every finding of the file new, the known ones included, since
the matching judged a file with a finding of a kind the baseline never knows as without a baseline. Now only the
cycle finding is new; the file's other findings keep the marks the baseline gives them and the counts carry it, as
the commit check joins its finding to a result (its choice 8). A file that does not parse is still judged as without
a baseline (test_baseline_parse_errors)."""
import json

import pytest

from cycle_projects import project, source
from headrace.baseline import finding_entry, render, text_digest
from headrace.guard import Headrace
from headrace.tools.check_tools import CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import EnforcementCheckTool, SafeWriteTool

BAD_NAME = "\n\ndef badName():\n    return 1\n"
CLOSING = source("python", "alpha", ["beta"], BAD_NAME)
COUNTS = {"file": ".headrace/baseline.json", "known": 2, "new": 1, "worsened": 0, "fixed": 0}


@pytest.fixture
def root(tmp_path):
    """beta depends on alpha; alpha (one naming and one test_presence finding) is in the baseline; writing CLOSING
    to alpha closes the cycle alpha -> beta -> alpha"""
    root = project(tmp_path, "python", {"beta": ["alpha"]})
    (root / "app" / "alpha.py").write_text(source("python", "alpha", [], BAD_NAME), encoding="utf-8")
    guard = Headrace(str(root), baseline=False)
    entries = [finding_entry(v, "app/alpha.py") for v in guard.check_file("app/alpha.py").violations]
    assert sorted(entry["type"] for entry in entries) == ["naming", "test_presence"]
    (root / ".headrace" / "baseline.json").write_text(render(entries, {}, "2026-11-27T00:00:00Z"), encoding="utf-8")
    return root


def test_the_api_check_keeps_the_known_marks_and_marks_the_cycle_new(root):
    result = Headrace(str(root)).check_new_code("app/alpha.py", CLOSING)
    assert sorted((v.type, v.baseline) for v in result.violations) == [
        ("dependency_cycle", "new"), ("naming", "known"), ("test_presence", "known")]
    assert result.baseline == COUNTS
    assert result.risk_score == 30 and not result.go_ahead  # the cycle's error alone
    assert "2 known findings" in result.summary


def test_a_closing_write_without_the_naming_finding_counts_one_fixed(root):
    result = Headrace(str(root)).check_new_code("app/alpha.py", source("python", "alpha", ["beta"]))
    assert result.baseline == {**COUNTS, "known": 1, "fixed": 1}


def test_a_closing_write_is_judged_against_the_entries_of_a_moved_file(root):
    """The baseline holds alpha's findings under a path that no longer exists, with the digest of the closing text:
    the write at the new path is recognised as the moved file, so its findings are known and the cycle alone is new"""
    baseline = root / ".headrace" / "baseline.json"
    held = json.loads(baseline.read_text(encoding="utf-8"))["findings"]
    entries = [dict(entry, file="lib/alpha.py") for entry in held]
    baseline.write_text(render(entries, {}, "2026-11-27T00:00:00Z", digests={"lib/alpha.py": text_digest(CLOSING)}),
                        encoding="utf-8")
    result = Headrace(str(root)).check_new_code("app/alpha.py", CLOSING)
    assert result.baseline == {**COUNTS, "moved_from": "lib/alpha.py"}
    assert sorted((v.type, v.baseline) for v in result.violations) == [
        ("dependency_cycle", "new"), ("naming", "known"), ("test_presence", "known")]

@pytest.mark.parametrize("tool, args", [
    (CheckNewCodeTool, {"file_path": "app/alpha.py", "code": CLOSING}),
    (PreFlightCheckTool, {"file_path": "app/alpha.py", "code": CLOSING}),
    (EnforcementCheckTool, {"file_path": "app/alpha.py", "content": CLOSING})])
def test_the_mcp_pre_write_checks_list_only_the_cycle(root, tool, args):
    result = tool().execute(Headrace(str(root)), args)
    assert [(v["type"], v.get("baseline")) for v in result["violations"]] == [("dependency_cycle", "new")]
    assert result["baseline"] == COUNTS and result["risk_score"] == 30
    json.dumps(result)


def test_safe_write_is_blocked_by_the_cycle_alone(root):
    before = (root / "app" / "alpha.py").read_text(encoding="utf-8")
    result = SafeWriteTool().execute(Headrace(str(root)), {"file_path": "app/alpha.py", "content": CLOSING})
    assert result["action"] == "blocked"
    assert [(v["type"], v.get("baseline")) for v in result["violations"]] == [("dependency_cycle", "new")]
    assert result["baseline"] == COUNTS
    assert (root / "app" / "alpha.py").read_text(encoding="utf-8") == before


def test_a_write_that_goes_through_scores_the_counted_findings_alone(tmp_path):
    """Step 2 of the result design: the enforcement results list every finding with its mark, and the answer of a
    write that carries a write-time cycle finding still scores the counted ones only (a known finding adds no points):
    the known naming and test_presence findings of alpha add nothing, the cycle at warning its 10"""
    from headrace.enforcement import EnforcementLayer
    root = project(tmp_path, "python", {"beta": ["alpha"]}, "dependency_cycles:\n  severity: warning\n")
    (root / "app" / "alpha.py").write_text(source("python", "alpha", [], BAD_NAME), encoding="utf-8")
    entries = [finding_entry(v, "app/alpha.py")
               for v in Headrace(str(root), baseline=False).check_file("app/alpha.py").violations]
    (root / ".headrace" / "baseline.json").write_text(render(entries, {}, "2026-11-27T00:00:00Z"), encoding="utf-8")
    answer = EnforcementLayer(str(root)).safe_write("app/alpha.py", CLOSING)
    assert answer["action"] == "written"
    assert "known" in [v.get("baseline") for v in answer["violations"]]
    assert (answer["risk_score"], answer["score_points"]) == (10, {"dependency_cycle": 10})
