"""The points of a check result (headrace.core_score). Feature wish W2 (rulings A1 and A2 of 2026-11-20): every check result carries score_points, the points each violation
type adds to the risk score after the rules that lower points (duplicate bodies at info and findings the baseline
knows add none, the duplicate-name findings together at most duplication.max_score); types with no points are left
out. Its sum, capped at 100, is the risk score of every result (a file that cannot be read scores 100 through the
100 points of its `file` violation, queue row AZL-13).

It is in the Python API, the CLI JSON of one file, the MCP answers of check_file, check_new_code, pre_flight_check,
enforcement_check and safe_write (where it carries the check), and in a directory result's files entries when not
empty (tests/test_cli_check_output.py holds the text output)."""
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.checkers.base import Violation
from headrace.core import score_points
from headrace.tools import get_all_tools

SIX_BAD_NAMES = "".join(f"def Bad{c}():\n    return 1\n\n\n" for c in "ABCDEF")


def tool(name):
    return next(t for t in get_all_tools() if t.get_tool_name() == name)


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    write(root / "pyproject.toml", "")
    return root


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def v(kind, severity):
    return Violation(type=kind, severity=severity, message=f"{kind} {severity}")


# ---------- A1: the mapping ----------

def test_points_per_type_after_the_rules_that_lower_points():
    violations = ([v("size", "warning")] * 6 + [v("duplication", "warning")] * 6
                  + [v("duplicate_content", "info")] * 3 + [v("test_presence", "info")])
    assert score_points(violations) == {"size": 60, "duplication": 20, "test_presence": 5}
    assert score_points(violations, duplication_max_score=100) == {"size": 60, "duplication": 60, "test_presence": 5}


def test_types_with_no_points_are_left_out_and_nothing_gives_an_empty_mapping():
    assert score_points([v("duplicate_content", "info")]) == {}
    assert score_points([]) == {}
    assert score_points([v("duplication", "warning")], duplication_max_score=0) == {}


def test_a_finding_the_baseline_knows_adds_nothing():
    known = v("size", "warning")
    known.baseline = "known"
    assert score_points([known, v("size", "warning")]) == {"size": 10}


def test_duplicate_bodies_above_info_score_normally():
    assert score_points([v("duplicate_content", "warning")]) == {"duplicate_content": 10}


def test_the_mapping_is_ordered_highest_first_then_by_name():
    violations = [v("test_presence", "info"), v("naming", "warning"), v("size", "warning"), v("size", "warning")]
    assert list(score_points(violations).items()) == [("size", 20), ("naming", 10), ("test_presence", 5)]


def test_the_sum_capped_at_100_is_the_risk_score(project):
    write(project / "pkg" / "other.py", SIX_BAD_NAMES)
    guard = Headrace(str(project))
    result = guard.check_new_code("pkg/mod.py", SIX_BAD_NAMES)
    assert result.score_points == {"naming": 60, "duplication": 20, "test_presence": 5}
    assert result.risk_score == 85 == min(sum(result.score_points.values()), 100)


def test_a_file_that_cannot_be_read_has_score_100_and_the_points_of_its_violation(project):
    result = Headrace(str(project)).check_file("pkg/missing.py")
    assert result.risk_score == 100
    assert result.score_points == {"file": 100}


def test_a_passing_result_without_points_has_an_empty_mapping(project):
    result = Headrace(str(project)).check_new_code("pkg/__main__.py", "def fine():\n    return 1\n")
    assert result.go_ahead and result.score_points == {}


# ---------- A2: every entry point ----------

def test_cli_json_of_one_file(project, monkeypatch, capsys):
    write(project / "pkg" / "mod.py", SIX_BAD_NAMES)
    code, out = run(["check", "pkg/mod.py", "--format", "json"], monkeypatch, capsys, project)
    data = json.loads(out)
    assert code == 1 and data["score_points"] == {"naming": 60, "test_presence": 5}


def test_cli_json_of_a_passing_file_carries_an_empty_mapping(project, monkeypatch, capsys):
    write(project / "pkg" / "__main__.py", "def fine():\n    return 1\n")
    code, out = run(["check", "pkg/__main__.py", "--format", "json"], monkeypatch, capsys, project)
    assert code == 0 and json.loads(out)["score_points"] == {}


def test_cli_json_of_a_directory(project, monkeypatch, capsys):
    write(project / "pkg" / "mod.py", SIX_BAD_NAMES)
    write(project / "pkg" / "__main__.py", "def fine():\n    return 1\n")
    code, out = run(["check", "pkg", "--format", "json"], monkeypatch, capsys, project)
    data = json.loads(out)
    assert "score_points" not in data
    files = {entry["file"]: entry for entry in data["files"]}
    assert files["pkg/mod.py"]["score_points"] == {"naming": 60, "test_presence": 5}
    assert "score_points" not in files["pkg/__main__.py"]


@pytest.mark.parametrize("name, args", [
    ("check_new_code", {"file_path": "pkg/mod.py", "code": SIX_BAD_NAMES}),
    ("pre_flight_check", {"file_path": "pkg/mod.py", "code": SIX_BAD_NAMES}),
    ("enforcement_check", {"file_path": "pkg/mod.py", "content": SIX_BAD_NAMES}),
])
def test_the_mcp_tools_that_check_code(project, name, args):
    answer = tool(name).execute(Headrace(str(project)), args)
    assert answer["score_points"] == {"naming": 60, "test_presence": 5}, answer


def test_check_file_over_mcp(project):
    write(project / "pkg" / "mod.py", SIX_BAD_NAMES)
    answer = tool("check_file").execute(Headrace(str(project)), {"file_path": "pkg/mod.py"})
    assert answer["score_points"] == {"naming": 60, "test_presence": 5}


def test_safe_write_blocked_carries_the_points_of_its_check(project):
    answer = tool("safe_write").execute(Headrace(str(project)), {"file_path": "pkg/mod.py", "content": SIX_BAD_NAMES})
    assert answer["action"] == "blocked"
    assert answer["score_points"] == {"naming": 60, "test_presence": 5}


def test_safe_write_written_carries_the_points_of_the_score_it_reports(project):
    answer = tool("safe_write").execute(Headrace(str(project)),
                                        {"file_path": "pkg/mod.py", "content": "def BadA():\n    return 1\n"})
    assert answer["action"] == "written"
    assert answer["score_points"] == {"naming": 10, "test_presence": 5}
    assert answer["risk_score"] == 15


# ---------- W1 (A5, A7): the reason on a failure by score ----------

from headrace.core import block_reason  # noqa: E402


def test_the_reason_gives_the_sum_of_the_points():
    violations = [v("size", "warning")] * 6 + [v("test_presence", "info")]
    assert block_reason(violations, 60) == "risk score reached threshold 60: size 60 + test_presence 5 = 65"


def test_one_type_reads_without_the_sum():
    assert block_reason([v("size", "warning")] * 6, 60) == "risk score reached threshold 60: size 60"


def test_a_type_the_duplicate_name_cap_lowered_is_marked():
    violations = [v("size", "warning")] * 6 + [v("duplication", "warning")] * 6 + [v("test_presence", "info")]
    assert block_reason(violations, 60) == ("risk score reached threshold 60: "
                                            "size 60 + duplication 20 (capped) + test_presence 5 = 85")
    assert block_reason(violations, 60, duplication_max_score=100) == (
        "risk score reached threshold 60: duplication 60 + size 60 + test_presence 5 = 125, counted as 100")


def test_a_duplicate_name_total_at_the_cap_is_not_marked():
    violations = [v("size", "warning")] * 6 + [v("duplication", "warning")] * 2
    assert block_reason(violations, 60) == "risk score reached threshold 60: size 60 + duplication 20 = 80"


def test_a_sum_above_100_is_counted_as_100():
    violations = [v("size", "warning")] * 11 + [v("naming", "warning")] * 3
    assert block_reason(violations, 60) == "risk score reached threshold 60: size 110 + naming 30 = 140, counted as 100"


def test_one_type_above_100_reads_without_the_sum():
    """Rework RW15 (review finding L3-F4): the single type is shortened above 100 too"""
    assert block_reason([v("size", "warning")] * 23, 60) == "risk score reached threshold 60: size 230, counted as 100"


def test_the_threshold_is_written_as_the_instructions_write_it():
    assert block_reason([v("size", "warning")] * 5, 45.0) == "risk score reached threshold 45: size 50"
    assert block_reason([v("size", "warning")] * 4, 37.5) == "risk score reached threshold 37.5: size 40"


def test_the_reason_for_an_error_level_violation_stays():
    assert block_reason([v("size", "error"), v("size", "warning")], 60) == "error-level violations exist"


def test_a_result_that_does_not_pass_carries_its_reason(project):
    result = Headrace(str(project)).check_new_code("pkg/mod.py", SIX_BAD_NAMES)
    assert result.block_reason == "risk score reached threshold 60: naming 60 + test_presence 5 = 65"
    assert result.summary == ("❌ high risk (65/100, risk score reached threshold 60: naming 60 + test_presence 5 = 65, "
                              "does not pass): 0 errors, 6 warnings, 1 info")


def test_a_result_that_passes_has_no_reason(project):
    result = Headrace(str(project)).check_new_code("pkg/__main__.py", "def fine():\n    return 1\n")
    assert result.go_ahead and result.block_reason is None


def test_an_error_result_carries_the_error_text(project):
    result = Headrace(str(project)).check_file("pkg/missing.py")
    assert result.block_reason == "error-level violations exist"


def test_cli_json_carries_the_reason_of_a_file_that_does_not_pass(project, monkeypatch, capsys):
    write(project / "pkg" / "mod.py", SIX_BAD_NAMES)
    write(project / "pkg" / "__main__.py", "def fine():\n    return 1\n")
    _, out = run(["check", "pkg/mod.py", "--format", "json"], monkeypatch, capsys, project)
    assert json.loads(out)["block_reason"] == "risk score reached threshold 60: naming 60 + test_presence 5 = 65"
    _, out = run(["check", "pkg/__main__.py", "--format", "json"], monkeypatch, capsys, project)
    assert "block_reason" not in json.loads(out)
    _, out = run(["check", "pkg", "--format", "json"], monkeypatch, capsys, project)
    data = json.loads(out)
    files = {entry["file"]: entry for entry in data["files"]}
    assert files["pkg/mod.py"]["block_reason"] == "risk score reached threshold 60: naming 60 + test_presence 5 = 65"
    assert "block_reason" not in files["pkg/__main__.py"] and "block_reason" not in data


@pytest.mark.parametrize("name, args", [
    ("check_new_code", {"file_path": "pkg/mod.py", "code": SIX_BAD_NAMES}),
    ("pre_flight_check", {"file_path": "pkg/mod.py", "code": SIX_BAD_NAMES}),
    ("enforcement_check", {"file_path": "pkg/mod.py", "content": SIX_BAD_NAMES}),
    ("safe_write", {"file_path": "pkg/mod.py", "content": SIX_BAD_NAMES}),
])
def test_the_mcp_answers_carry_the_reason(project, name, args):
    answer = tool(name).execute(Headrace(str(project)), args)
    assert answer["block_reason"] == "risk score reached threshold 60: naming 60 + test_presence 5 = 65", answer


def test_check_file_over_mcp_carries_the_reason_only_when_the_file_does_not_pass(project):
    write(project / "pkg" / "mod.py", SIX_BAD_NAMES)
    write(project / "pkg" / "__main__.py", "def fine():\n    return 1\n")
    guard = Headrace(str(project))
    assert tool("check_file").execute(guard, {"file_path": "pkg/mod.py"})["block_reason"].startswith("risk score")
    assert "block_reason" not in tool("check_file").execute(guard, {"file_path": "pkg/__main__.py"})
    assert "block_reason" not in tool("pre_flight_check").execute(
        guard, {"file_path": "pkg/__main__.py", "code": "def fine():\n    return 1\n"})


# ---------- W1 (A6): the enforcement layer and pre-commit say it too ----------

def test_safe_write_names_the_sum_with_the_rule(project):
    answer = tool("safe_write").execute(Headrace(str(project)), {"file_path": "pkg/mod.py", "content": SIX_BAD_NAMES})
    assert answer["message"] == ("code quality below standard: risk 65/100 reaches the threshold 60 of rule "
                                 "pre_write_check (check code quality before writing): naming 60 + test_presence 5 = 65")


def test_the_pass_threshold_text_names_the_sum_too():
    from headrace.core import CheckResult
    from headrace.enforcement import EnforcementLayer
    violations = [v("size", "warning")] * 6
    result = CheckResult(file="a.py", violations=violations, risk_score=60, go_ahead=False,
                         score_points={"size": 60})
    assert EnforcementLayer._block_reason(result, []) == (
        "go_ahead", "check does not pass (risk score not below the pass threshold): risk 60/100: size 60")


def test_pre_commit_names_the_sum(project, monkeypatch, capsys):
    import os
    import subprocess
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": str(project / "empty.gitconfig"), "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    write(project / "empty.gitconfig", "")
    write(project / "pkg" / "mod.py", SIX_BAD_NAMES)
    subprocess.run(["git", "-C", str(project), "init", "-q"], env=env, check=True)
    subprocess.run(["git", "-C", str(project), "add", "pkg/mod.py"], env=env, check=True)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(project / "empty.gitconfig"))
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, project)
    assert code == 1
    assert ("   ⛔ pkg/mod.py does not pass (65/100, risk score reached threshold 60: naming 60 + test_presence 5 = 65): "
            "0 errors, 6 warnings, 1 info") in out.splitlines()


# ---------- Rework RW2 (review finding F5), queue row AZL-13: one score of a file that cannot be read ----------

README_UNREADABLE = "their sum, capped at 100, is the risk score of every result;"
API_UNREADABLE = ("Its sum, capped at 100, is `risk_score`, in every result and at every entry point; a file that cannot "
                  "be read (missing, not a file, unreadable) or a path error gives `{\"file\": 100}` or "
                  "`{\"path\": 100}`.")


@pytest.mark.skipif(not hasattr(__import__("os"), "geteuid") or __import__("os").geteuid() == 0,
                    reason="needs a file the user cannot read")
def test_each_entry_point_scores_an_unreadable_file_as_the_documents_say(project, monkeypatch, capsys):
    root = Path(__file__).resolve().parents[1]
    readme = " ".join((root / "docs/GUIDE.md").read_text(encoding="utf-8").split())
    api = " ".join((root / "docs" / "API.md").read_text(encoding="utf-8").split())
    assert README_UNREADABLE in readme and API_UNREADABLE in api
    locked = project / "pkg" / "locked.py"
    write(locked, "x = 1\n")
    locked.chmod(0)
    try:
        guard = Headrace(str(project))
        result = guard.check_file("pkg/locked.py")
        assert (result.risk_score, result.score_points) == (100, {"file": 100})
        answer = tool("check_file").execute(guard, {"file_path": "pkg/locked.py"})
        assert (answer["risk_score"], answer["score_points"]) == (100, {"file": 100})
        _, out = run(["check", "pkg/locked.py", "--format", "json"], monkeypatch, capsys, project)
        data = json.loads(out)
        assert (data["risk_score"], data["score_points"]) == (100, {"file": 100})
    finally:
        locked.chmod(0o644)
