"""Design tests B-6 (gate by gate) and the guard-level parts of B-3: the duplicate body check through the entry points

At the default info level a duplicate_content finding carries 0 points, so twenty of them leave the risk score, the
go-ahead and the risk level of a file as they are without the check, through check_new_code, check_file, the CLI
check (which scores again after --severity), pre_flight_check and the enforcement layer; at warning each scores 10.
A size finding at info (a soft threshold) still scores 5.
"""
import json
import sys


from headrace import Headrace, cli
from headrace.enforcement import EnforcementLayer
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool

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
LAYERS = 'layers:\n  - name: app\n    pattern: "src/**"\n    forbidden_dependencies: []\n'


def twenty():
    return "\n".join(PY.format(name=f"copy_{index:02d}") for index in range(20))


def project(tmp_path, content="", extra="", files=None):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    rules = LAYERS + "test_presence:\n  enabled: false\n" + extra
    if content:
        rules += "duplication:\n  content:\n" + "".join(f"    {line}\n" for line in content.splitlines())
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for rel, text in (files or {}).items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(tmp_path))


def verdict(result):
    return result.risk_score, result.go_ahead, result.risk_level


def bodies(result):
    return [v for v in result.violations if v.type == "duplicate_content"]


def test_twenty_info_findings_leave_check_new_code_unchanged(tmp_path):
    guard = project(tmp_path, "max_findings: 25")
    result = guard.check_new_code("src/a.py", twenty())
    assert len(bodies(result)) == 20 and {v.severity for v in bodies(result)} == {"info"}
    assert verdict(result) == (0, True, "low")
    off = project(tmp_path, "enabled: false").check_new_code("src/a.py", twenty())
    assert bodies(off) == [] and verdict(off) == verdict(result)


def test_check_file_and_the_mcp_tools_agree(tmp_path):
    guard = project(tmp_path, "max_findings: 25", files={"src/a.py": twenty()})
    result = guard.check_file("src/a.py")
    assert len(bodies(result)) == 20 and verdict(result) == (0, True, "low")
    for tool, args in ((CheckFileTool(), {"file_path": "src/a.py"}),
                       (CheckNewCodeTool(), {"file_path": "src/a.py", "code": twenty()})):
        out = tool.execute_tool(guard, args)
        assert (out["risk_score"], out["go_ahead"], out["risk_level"]) == (0, True, "low")
        assert sum(1 for v in out["violations"] if v["type"] == "duplicate_content") == 20
    gate = PreFlightCheckTool().execute_tool(guard, {"file_path": "src/a.py", "code": twenty()})
    assert gate["go_ahead"] is True and gate["risk_score"] == 0 and gate["risk_level"] == "low"


def test_the_enforcement_layer_passes(tmp_path):
    guard = project(tmp_path, "max_findings: 25")
    layer = EnforcementLayer(str(tmp_path), guard=guard)
    result = layer.check_before_write("src/a.py", twenty())
    assert result.passed and result.risk_score == 0 and result.action_taken == "passed"


def _cli(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_the_cli_scores_again_after_the_severity_filter(tmp_path, monkeypatch, capsys):
    project(tmp_path, "max_findings: 25", files={"src/a.py": twenty()})
    code, out = _cli(["check", "src/a.py", "--severity", "info", "--format", "json"], monkeypatch, capsys, tmp_path)
    data = json.loads(out)
    assert code == 0 and data["risk_score"] == 0 and data["go_ahead"] is True
    assert sum(1 for v in data["violations"] if v["type"] == "duplicate_content") == 20
    code, out = _cli(["check", "src", "--severity", "info", "--format", "json"], monkeypatch, capsys, tmp_path)
    assert code == 0 and json.loads(out)["risk_score"] == 0


def test_at_warning_each_finding_scores_ten(tmp_path):
    code = "\n".join(PY.format(name=name) for name in ("one", "two", "three"))
    result = project(tmp_path, "severity: warning").check_new_code("src/a.py", code)
    assert [v.severity for v in bodies(result)] == ["warning"] * 3
    assert result.risk_score == 30
    result = project(tmp_path, "severity: error").check_new_code("src/a.py", code)
    assert result.risk_score == 90 and result.go_ahead is False


def test_twenty_findings_at_warning_withhold_the_go_ahead(tmp_path):
    result = project(tmp_path, "max_findings: 25\nseverity: warning").check_new_code("src/a.py", twenty())
    assert len(bodies(result)) == 20 and verdict(result) == (100, False, "high")


def test_a_size_soft_threshold_still_scores_five(tmp_path):
    guard = project(tmp_path, extra="size:\n  warn_function_lines: 5\n")
    result = guard.check_new_code("src/a.py", PY.format(name="only"))
    assert [(v.type, v.severity) for v in result.violations] == [("size", "info")]
    assert result.risk_score == 5


# ---------- B-3 wiring through the guard ----------

def test_the_scan_results_supply_the_partners(tmp_path):
    guard = project(tmp_path, files={"src/b.py": PY.format(name="copy")})
    result = guard.check_new_code("src/a.py", PY.format(name="summed"))
    assert [v.message for v in bodies(result)] == [
        "function 'summed' (lines 1-11, 11 lines) has the same body as 'copy' in src/b.py:1"]
    assert verdict(result) == (0, True, "low")


def test_duplication_off_with_content_on_still_reports(tmp_path):
    files = {"src/b.py": PY.format(name="copy")}
    guard = project(tmp_path, extra="duplication:\n  enabled: false\n  content:\n    enabled: true\n", files=files)
    assert len(bodies(guard.check_new_code("src/a.py", PY.format(name="summed")))) == 1
    guard = project(tmp_path, extra="duplication:\n  enabled: false\n", files=files)
    assert bodies(guard.check_new_code("src/a.py", PY.format(name="summed"))) == []


def test_an_exempt_partner_leaves_and_an_exempt_checked_file_reports_nothing(tmp_path):
    # W19, ruling D5 of 2026-11-20: a file exempt from every check is no partner of another file
    extra = "exemptions:\n  - pattern: src/legacy/**\n    reason: kept for reference\n"
    guard = project(tmp_path, extra=extra, files={"src/legacy/old.py": PY.format(name="copy")})
    assert bodies(guard.check_new_code("src/a.py", PY.format(name="summed"))) == []
    (tmp_path / "src" / "a.py").write_text(PY.format(name="summed"), encoding="utf-8")
    guard = project(tmp_path, extra=extra)
    assert guard.check_file("src/legacy/old.py").violations == []
