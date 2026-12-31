"""Review round 10: the remaining wording polish in program messages, asserted verbatim.

- protected locations "can only be changed by hand"; Git is capitalized when it means the version control system;
- "nested too deeply to be written as YAML"; nesting advice says "deeply nested"; the syntax advice is plural;
- serial commas in lists of three; independent clauses are joined with a semicolon, not a comma;
- JSON-RPC error messages start in lowercase, and the unexpanded-variable hint names what to do;
- the rule threshold messages read "risk N/100 reaches the threshold T of rule R";
- counts agree with their nouns ("1 line", "1 node"), function names are quoted, and zero files read "no files to check";
- a warning that falls back to defaults says "should".
"""
import io
import json
import os
import stat
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import headrace
import headrace.sync
from headrace import core_directory, mcp_server, parse_isolation, rule_ui, scanner
from headrace.checkers import base
from headrace.checkers.base import parse_python
from headrace.config import ConfigManager
from headrace.core import CoreChecker
from headrace.enforcement import GIT_AREA, EnforcementLayer
from headrace.hooks import POST_COMMIT_SCRIPT
from headrace.rule_ui import RuleUI
from headrace.tools.explain_tools import ExplainViolationTool


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]


def _layer(root, rules=None):
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {"rules": rules}}),
                                                           encoding="utf-8")
    return EnforcementLayer(str(root))


def _code(warnings):
    """`warnings` naming warnings (10 points each) in __main__.py, which needs no test file"""
    return "".join(f"def BadName{i}():\n    pass\n\n\n" for i in range(warnings))


# ---------- protected locations and Git ----------

def test_hidden_path_can_only_be_changed_by_hand(tmp_path):
    message = _layer(tmp_path / "p").safe_write(".hidden/x.py", "x = 1\n")["message"]
    assert message.endswith("(files or directories whose names start with ., such as .git, .headrace, .github, and "
                            ".husky, can only be changed by hand)"), message


@pytest.mark.skipif(sys.platform == "win32", reason="execute bits are POSIX")
def test_executable_message_names_git_hooks(tmp_path):
    layer = _layer(tmp_path / "p")
    target = tmp_path / "p" / "run.py"
    target.write_text("x = 1\n", encoding="utf-8")
    target.chmod(target.stat().st_mode | stat.S_IXUSR)
    message = layer.safe_write("run.py", "x = 2\n")["message"]
    assert message.endswith("refusing to overwrite an executable file: run.py (a file with an execute bit may be run "
                            "directly by Git hooks and the like, and can only be changed by hand)"), message


def test_git_locations_capitalize_git(tmp_path):
    assert EnforcementLayer._area_message(GIT_AREA, "a/hooks/pre-commit") == (
        "refusing to write to a Git repository directory, hook, or Git config file: a/hooks/pre-commit "
        "(Git reads or runs it)")
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    root_abs, root_real = Path(os.path.abspath(root)), root.resolve()
    reason = EnforcementLayer(str(root))._protected_reason(root_abs, root_real, root_real / ".git" / "x.py",
                                                           (".git", "x.py"), None, ".git/x.py")
    assert reason == "refusing to write to a Git repository directory: .git/x.py (Git runs the configuration and hooks in it)"


# ---------- rule configuration that cannot be written as YAML ----------

def test_rule_ui_save_nested_too_deeply(tmp_path, monkeypatch, caplog):
    import yaml

    def deep(*_args, **_kwargs):
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(yaml, "dump", deep)  # the writer of rule_ui.dump_rules_yaml (rework R2-1)
    with caplog.at_level("WARNING", logger="headrace"):
        assert RuleUI(str(tmp_path)).save_config({"a": 1}) is False
    assert "rule configuration save failed: nested too deeply to be written as YAML" in _warnings(caplog)


def test_rule_ui_update_nested_too_deeply(tmp_path, monkeypatch, caplog):
    def deep(*_args, **_kwargs):
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(rule_ui, "_deep_merge", deep)
    with caplog.at_level("WARNING", logger="headrace"):
        assert RuleUI(str(tmp_path)).update_config({"a": 1}) is False
    assert "rule configuration save failed: nested too deeply to be written as YAML" in _warnings(caplog)


# ---------- parse_error advice ----------

def test_nesting_fixes_say_deeply_nested():
    fixes = ExplainViolationTool.VIOLATION_EXPLANATIONS["parse_error"]["common_fixes"]
    assert not [f for f in fixes if "overly nested" in f]
    assert len([f for f in fixes if "split up the deeply nested expression or statement" in f]) == 2


def test_syntax_advice_is_plural():
    _, violation = parse_python("def f(:\n", "pkg/a.py")
    assert violation.suggestion.startswith("fix the syntax errors, then check again; ")


def test_limits_advice_uses_a_serial_comma():
    assert base._ADVICE["limits"].startswith(
        "the trial parse did not finish within the limits (timeout, memory limit exceeded, or abnormal subprocess exit), ")


def test_isolation_mode_warning_uses_a_serial_comma(monkeypatch, caplog):
    monkeypatch.setattr(parse_isolation, "_warned", set())
    monkeypatch.setenv(parse_isolation.MODE_ENV, "bogus")
    with caplog.at_level("WARNING", logger="headrace"):
        assert parse_isolation.current_mode() == "suspicious"
    assert ("HEADRACE_PARSE_ISOLATION should be off, suspicious, or all; treating it as suspicious: 'bogus'"
            in _warnings(caplog))


# ---------- MCP server ----------

def _run_server(capsys, monkeypatch, tmp_path, messages):
    monkeypatch.setenv("HEADRACE_PROJECT", str(tmp_path))
    monkeypatch.delenv("HEADRACE_AUTO_SENSING", raising=False)
    data = b"".join(json.dumps(m).encode() + b"\n" for m in messages)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", newline="\n"))
    saved_stdout = sys.stdout
    try:
        mcp_server.main()
    finally:
        sys.stdout = saved_stdout
        mcp_server.real_stdout = None
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.strip()]


def test_json_rpc_errors_start_in_lowercase(capsys, monkeypatch, tmp_path):
    responses = _run_server(capsys, monkeypatch, tmp_path, [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "no_such_tool", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"cursor": "x"}},
    ])
    assert [r["error"]["message"] for r in responses] == [
        "unknown tool: no_such_tool", "invalid cursor: all tools are returned in a single page"]


def test_unexpanded_variable_hint(tmp_path):
    with pytest.raises(mcp_server.ProjectPathError) as info:
        mcp_server._checked_project_path(str(tmp_path / "${workspaceFolder}"))
    assert str(info.value).endswith(
        " (this looks like an unexpanded environment variable; if the MCP client leaves variables unexpanded, write "
        "the project's absolute path in the configuration)")


# ---------- clauses joined with a semicolon ----------

def test_unreadable_directories_warning(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        scanner._report_unreadable(tmp_path / "one", [("a", PermissionError(13, "Permission denied"))])
        scanner._report_unreadable(tmp_path / "two", [("a", PermissionError(13, "Permission denied")),
                                                      ("b", PermissionError(13, "Permission denied"))])
    assert _warnings(caplog) == [
        "1 directory cannot be read; the files in it were not scanned: a (Permission denied)",
        "2 directories cannot be read; the files in them were not scanned: a (Permission denied), b (Permission denied)",
    ]


def test_blocking_rule_message():
    rule = SimpleNamespace(name="pre_write_check", threshold=60, blocking=True, description="risk too high")
    result = SimpleNamespace(risk_score=65, go_ahead=True, violations=[])
    assert EnforcementLayer._block_reason(result, [rule]) == (
        "pre_write_check", "code quality below standard: risk 65/100 reaches the threshold 60 of rule pre_write_check "
                           "(risk too high)")


def test_warning_rule_messages(tmp_path):
    rules = [{"name": "soft_gate", "description": "reminder", "check_type": "pre-write", "threshold": 10,
              "blocking": False},
             {"name": "after_gate", "description": "reminder", "check_type": "post-write", "threshold": 10}]
    layer = _layer(tmp_path / "p", rules)
    warned = layer.check_before_write("pkg/__main__.py", _code(1))
    assert warned.message == (f"code quality warning: risk {warned.risk_score}/100 reaches the warning threshold 10 "
                              "of rule soft_gate")
    written = layer.safe_write("pkg/__main__.py", _code(1))
    assert written["post_check"] == (f"post-write recheck warning: risk {warned.risk_score}/100 reaches the threshold "
                                     "10 of rule after_gate")


# ---------- counts, quoted names and the empty case ----------

def test_refactoring_suggestions_agree_in_number(tmp_path):
    config = dict(ConfigManager.DEFAULT_CONFIG, size={"max_file_lines": 1, "max_function_lines": 1})
    project_map = {"files": [{"path": "a.py", "lines": 2}], "functions": {"f": {"file": "a.py", "lines": 2}}}
    texts = {s["type"]: s["suggestion"] for s in CoreChecker(tmp_path, "python", config, gitignore=None).suggest_refactoring(project_map)}
    assert texts["large_file"] == ("file exceeds 1 line (2 lines), look at whether the file holds more than one responsibility; if it "
                                  "is one unit, say so in overrides with a reason")
    assert texts["large_function"] == "function 'f' exceeds 1 line (2 lines), look at whether the function does more than one thing; if it is one unit, say so in overrides with a reason"


def test_no_files_to_check():
    assert core_directory._all_files_pass(0) == "no files to check"
    assert core_directory._all_files_pass(1) == "1 file passes"
    assert core_directory._all_files_pass(3) == "all 3 files pass"


@pytest.mark.parametrize("nodes, edges, expected", [
    (1, 1, "✅ exported graph.json: 1 node, 1 edge"),
    (2, 0, "✅ exported graph.json: 2 nodes, 0 edges"),
])
def test_post_commit_hook_counts(monkeypatch, capsys, nodes, edges, expected):
    class FakeGuard:
        def __init__(self, _path):
            pass

        def scan_project(self):
            return {}

    class FakeSync:
        def __init__(self, _path):
            pass

        def export_graph_json(self, _project_map):
            return SimpleNamespace(success=True, nodes_synced=nodes, edges_synced=edges)

    monkeypatch.setattr(headrace, "Headrace", FakeGuard)
    monkeypatch.setattr(headrace.sync, "DataSync", FakeSync)
    namespace = {"__name__": "post_commit_hook"}
    exec(compile(POST_COMMIT_SCRIPT, "post-commit", "exec"), namespace)
    assert namespace["main"]() == 0
    assert capsys.readouterr().out.strip() == expected
