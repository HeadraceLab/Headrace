"""The scope cell (the lead's reading 5, `answers-small` meeting `three-files`): a file outside the scope stays outside
the rules while a FAMILY's rules file cannot be loaded (the scope is the shared rules file's statement, which loaded),
and while the shared rules file cannot be loaded there is no scope and nothing passes. Both halves at `check <file>`,
`check <dir>`, `pre_flight_check`, `safe_write` and the Python API."""
import json
import sys

import pytest

from conformance.entry_calls import cli, inside, quiet, tool
from headrace import Headrace

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX")

RULES = "language: [python, go]\nscope:\n  - \"src/**\"\n"
GO = "package main\n\nfunc main() {\n\tprintln(1)\n}\n"
BROKEN = "size: [\n"
FAMILY = "the rules file .headrace/rules.go.yaml cannot be loaded ("
SHARED = "the rules file .headrace/rules.yaml cannot be loaded ("


def make(root, broken):
    """src/app.go inside the scope, tools/gen.go outside it; broken: "family" (rules.go.yaml) or "shared" (rules.yaml)"""
    (root / ".headrace").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "tools").mkdir()
    (root / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
    (root / "src" / "app.go").write_text(GO, encoding="utf-8")
    (root / "tools" / "gen.go").write_text(GO, encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(BROKEN if broken == "shared" else RULES, encoding="utf-8")
    (root / ".headrace" / "rules.go.yaml").write_text(BROKEN if broken == "family" else "size:\n  max_file_lines: 300\n",
                                                    encoding="utf-8")
    return root


def _found(violations):
    return [v["message"] for v in violations if v["type"] == "rules_file"]


# ---------- a family's file cannot be loaded: outside the scope stays outside ----------

def test_check_file_outside_the_scope_passes_beside_a_broken_family_file(tmp_path):
    root = make(tmp_path / "p", "family")
    code, out = cli(root, "check", "tools/gen.go", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], _found(answer["violations"])) == (0, True, []), out
    code, out = cli(root, "check", "src/app.go", "--format", "json")  # inside the scope: held back
    assert code == 1 and [m for m in _found(json.loads(out)["violations"]) if m.startswith(FAMILY)], out


def test_check_dir_leaves_the_file_outside_the_scope_without_the_finding(tmp_path):
    root = make(tmp_path / "p", "family")
    code, out = cli(root, "check", ".", "--format", "json")
    answer = json.loads(out)
    assert code == 1, out
    by_file = {entry["file"]: entry for entry in answer["files"]}
    assert _found(by_file["tools/gen.go"].get("violations", [])) == [] and by_file["tools/gen.go"]["go_ahead"], by_file
    assert by_file["src/app.go"]["go_ahead"] is False, by_file


def test_the_mcp_tools_leave_the_file_outside_the_scope_alone(tmp_path):
    root = make(tmp_path / "p", "family")
    checked = tool(root, "pre_flight_check", {"file_path": "tools/new.go", "code": GO})
    assert checked["go_ahead"] is True and FAMILY not in json.dumps(checked), checked
    written = tool(root, "safe_write", {"file_path": "tools/new.go", "content": GO})
    assert written.get("success") is True and (root / "tools" / "new.go").exists(), written
    refused = tool(root, "safe_write", {"file_path": "src/new.go", "content": GO})
    assert refused.get("success") is not True and not (root / "src" / "new.go").exists(), refused


def test_the_api_leaves_the_file_outside_the_scope_alone(tmp_path):
    root = make(tmp_path / "p", "family")
    with inside(root):
        result = quiet(Headrace(str(root)).check_file, "tools/gen.go")
    assert result.go_ahead and not [v for v in result.violations if v.type == "rules_file"], result.violations


# ---------- the shared rules file cannot be loaded: there is no scope, nothing passes ----------

def test_check_file_outside_the_written_scope_does_not_pass_without_the_shared_file(tmp_path):
    root = make(tmp_path / "p", "shared")
    code, out = cli(root, "check", "tools/gen.go", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"]) == (1, False), out
    assert [m for m in _found(answer["violations"]) if m.startswith(SHARED)], out


def test_check_dir_passes_no_file_without_the_shared_file(tmp_path):
    root = make(tmp_path / "p", "shared")
    code, out = cli(root, "check", ".", "--format", "json")
    answer = json.loads(out)
    assert code == 1 and all(not entry["go_ahead"] for entry in answer["files"]), out


def test_the_mcp_tools_pass_nothing_without_the_shared_file(tmp_path):
    root = make(tmp_path / "p", "shared")
    checked = tool(root, "pre_flight_check", {"file_path": "tools/new.go", "code": GO})
    assert checked["go_ahead"] is False and SHARED in json.dumps(checked), checked
    written = tool(root, "safe_write", {"file_path": "tools/new.go", "content": GO})
    assert written.get("success") is not True and not (root / "tools" / "new.go").exists(), written


def test_the_api_passes_nothing_without_the_shared_file(tmp_path):
    root = make(tmp_path / "p", "shared")
    with inside(root):
        result = quiet(Headrace(str(root)).check_file, "tools/gen.go")
    assert not result.go_ahead and [v for v in result.violations if v.type == "rules_file"], result.violations


# ---------- the enforcement file cannot be loaded: every file is held back, outside the scope too (ruling 1) ----------

def test_a_file_outside_the_scope_is_held_back_while_the_enforcement_file_cannot_be_loaded(tmp_path):
    """The lead's ruling 1 of 2026-12-01 (the second look's L3): the enforcement file is the gate's own settings, so
    its state reaches every file; the scope is a check's and does not take a file out of it"""
    root = make(tmp_path / "p", "family")
    (root / ".headrace" / "rules.go.yaml").write_text("size:\n  max_file_lines: 300\n", encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text("[1]", encoding="utf-8")
    code, out = cli(root, "check", "tools/gen.go", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"]) == (1, False), out
    assert [m for m in _found(answer["violations"]) if m.startswith("the enforcement file .headrace/enforcement.json")], out
    written = tool(root, "safe_write", {"file_path": "tools/new.go", "content": GO})
    assert written.get("success") is not True and not (root / "tools" / "new.go").exists(), written


def test_sarif_lists_an_exempt_file_among_the_files_not_checked_and_with_the_enforcement_finding(tmp_path):
    """The lead's ruling of 2026-12-02 02:15 on _E1 (class A, one rule for every file that cannot be loaded): an exempt
    file that carries the finding stays not checked in its risk level and the counts, never passes, and the SARIF log
    lists it among the files not checked AND with its finding"""
    root = make(tmp_path / "p", "family")
    (root / ".headrace" / "rules.yaml").write_text(RULES + "exemptions:\n  - {pattern: src/app.go, reason: kept}\n",
                                                 encoding="utf-8")
    (root / ".headrace" / "rules.go.yaml").write_text("size:\n  max_file_lines: 300\n", encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text("[1]", encoding="utf-8")
    code, out = cli(root, "check", ".", "--format", "json")
    entry = {item["file"]: item for item in json.loads(out)["files"]}["src/app.go"]
    assert entry["risk_level"] == "not_checked" and entry["go_ahead"] is False, entry
    code, out = cli(root, "check", ".", "--format", "sarif")
    run = json.loads(out)["runs"][0]
    located = [item["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
               for item in run["invocations"][0]["toolExecutionNotifications"] if "locations" in item]
    assert "src/app.go" in located, located
    assert [r for r in run["results"] if r["ruleId"] == "rules_file" and
            r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "src/app.go"], run["results"]


def test_the_reason_of_a_file_not_checked_is_read_also_when_the_finding_holds_it_back():
    """The second half of _E1 (class A): the summary of a not-checked file that carries the finding starts with the
    failing words (core_rules_file.failing_summary); the reason the outputs read from it is the same as without them"""
    from types import SimpleNamespace
    from headrace.core_not_checked import not_checked_reason
    plain = SimpleNamespace(file="src/a.py", summary="⏭️ exempt from checks: src/a.py (kept)", risk_score=0)
    held = SimpleNamespace(file="src/a.py", summary="❌ high risk (100/100): " + plain.summary, risk_score=100)
    assert not_checked_reason(held) == not_checked_reason(plain) == "exempt from checks (kept)"
