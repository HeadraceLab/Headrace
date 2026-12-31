"""Rework B3-2 (review of batch 3, L1-2): a parse error is never known. A file whose parse error was in the baseline
accepted any content that did not parse (nothing else is checked in such a file), so the gate opened. Now
headrace baseline records no parse_error finding and says how many it left out and why, a baseline entry of that
type matches nothing, and a file that does not parse is judged exactly as without a baseline, at every gate."""
import json
import sys

from headrace import cli
from headrace.baseline import finding_entry, render
from headrace.guard import Headrace
from headrace.tools.check_tools import CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import EnforcementCheckTool, SafeWriteTool

BROKEN = "import os\n\n\ndef badName(:\n    pass\n"
EVIL = ("import os\n\n\ndef badName():\n    return eval(input())\n\n\ndef huge():\n"
        + "".join(f"    a{i} = {i}\n" for i in range(120)) + "    return os.system('x')\n\n\ndef tail(:\n    pass\n")


def _project(tmp_path):
    (tmp_path / "broken.py").write_text(BROKEN, encoding="utf-8")
    (tmp_path / "ok.py").write_text("def fine():\n    return 1\n", encoding="utf-8")
    return tmp_path


def _write_baseline(root, entries):
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "baseline.json").write_text(render(entries, {}, "2026-11-13T00:00:00Z"), encoding="utf-8")


def _forged(root):
    """A baseline that holds the parse error of broken.py, as the earlier headrace baseline wrote it"""
    guard = Headrace(str(root), baseline=False)
    _write_baseline(root, [finding_entry(v, "broken.py") for v in guard.check_file("broken.py").violations])


def _strip(result):
    return {key: value for key, value in result.items() if key != "baseline"}


def test_unparsable_content_is_judged_as_without_a_baseline_at_every_mcp_gate(tmp_path):
    root = _project(tmp_path)
    plain = Headrace(str(root), baseline=False)
    expected = {name: tool().execute(plain, args) for name, tool, args in (
        ("check_new_code", CheckNewCodeTool, {"file_path": "broken.py", "code": EVIL}),
        ("pre_flight_check", PreFlightCheckTool, {"file_path": "broken.py", "code": EVIL}),
        ("enforcement_check", EnforcementCheckTool, {"file_path": "broken.py", "content": EVIL}))}
    _forged(root)
    guard = Headrace(str(root))
    for name, tool, args in (("check_new_code", CheckNewCodeTool, {"file_path": "broken.py", "code": EVIL}),
                             ("pre_flight_check", PreFlightCheckTool, {"file_path": "broken.py", "code": EVIL}),
                             ("enforcement_check", EnforcementCheckTool, {"file_path": "broken.py", "content": EVIL})):
        result = tool().execute(guard, args)
        assert result.get("go_ahead") is False and result["violations"], name
        assert [{k: v for k, v in item.items() if k != "baseline"} for item in result["violations"]] \
            == expected[name]["violations"], name
        assert result["risk_score"] == expected[name]["risk_score"], name
    written = SafeWriteTool().execute(guard, {"file_path": "broken.py", "content": EVIL})
    assert written["action"] == "blocked"
    assert (root / "broken.py").read_text(encoding="utf-8") == BROKEN


def test_a_file_that_does_not_parse_scores_as_without_a_baseline(tmp_path):
    root = _project(tmp_path)
    plain = Headrace(str(root), baseline=False).check_file("broken.py")
    _forged(root)
    result = Headrace(str(root)).check_file("broken.py")
    assert (result.risk_score, result.go_ahead, result.risk_level) == (plain.risk_score, plain.go_ahead,
                                                                       plain.risk_level)
    assert {v.baseline for v in result.violations} == {"new"}
    assert "known finding" not in result.summary


def test_a_parse_error_entry_matches_nothing_in_a_file_that_parses(tmp_path):
    root = _project(tmp_path)
    _write_baseline(root, [{"file": "ok.py", "type": "parse_error", "subject": "", "severity": "error"}])
    result = Headrace(str(root)).check_file("ok.py")
    assert result.baseline["fixed"] == 0 and result.baseline["known"] == 0


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_headrace_baseline_records_no_parse_error_and_says_so(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path)
    monkeypatch.chdir(root)
    code, out = _run(monkeypatch, capsys, "baseline")
    assert code == 0
    entries = json.loads((root / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["findings"]
    assert entries and not any(entry["type"] == "parse_error" for entry in entries)
    assert ("left out 1 parse error (broken.py): a file that does not parse is always judged as without a "
            "baseline") in out
