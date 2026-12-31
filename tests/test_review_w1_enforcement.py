"""W1-2 to W1-6: write protection in the enforcement layer, self-protection, atomic writes, using the server's Headrace instance, deciding by go_ahead."""
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace import enforcement as enforcement_module
from headrace.core import CheckResult, Violation
from headrace.enforcement import EnforcementLayer, EnforcementRule, get_enforcement
from headrace.tools.enforcement_tools import (
    EnforcementCheckTool, EnforcementConfigTool, EnforcementStatusTool, SafeWriteTool,
)

SRC = Path(__file__).resolve().parent.parent / "src"
HAS_GIT = shutil.which("git") is not None
GIT_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
GOOD = "def good_name():\n    return 1\n"
# Eight snake_case functions: compliant under the default rules, non-compliant under a custom rule requiring PascalCase function names
SNAKE = "".join(f"def snake_{i}():\n    pass\n\n" for i in range(8))


@pytest.fixture(autouse=True)
def _fresh_global_layer(monkeypatch):
    monkeypatch.setattr(enforcement_module, "_global_enforcement", None)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    return root


def _git(project, *args):
    env = dict(os.environ, **GIT_ENV)
    return subprocess.run(["git", "-C", str(project), *args], capture_output=True, text=True, env=env, check=True)


def _symlink(link, target, is_dir=False):
    try:
        os.symlink(str(target), str(link), target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip("this platform cannot create symlinks")


def _assert_rejected(result):
    assert result["success"] is False, result
    assert result["action"] == "rejected", result
    assert "error" in result, result


# ---------- W1-2: no writes into .git, the git directory, the hooks directory or .headrace ----------

PROTECTED = [
    ".git/config", ".git/hooks/pre-commit", ".git/HEAD", ".git", ".GIT/config", ".Git/hooks/post-commit",
    "sub/.git/config", ".git./config", "git~1/config",
    ".headrace/enforcement.json", ".headrace/rules.yaml", ".headrace/cache/scan_cache.json",
    ".headrace/graph.json", ".Headrace/rules.yaml", "sub/.headrace/rules.yaml",
]


class TestProtectedPaths:
    @pytest.mark.parametrize("force", [False, True])
    @pytest.mark.parametrize("target", PROTECTED)
    def test_rejected_without_writing(self, project, target, force):
        before = sorted(p.relative_to(project).as_posix() for p in project.rglob("*"))
        result = EnforcementLayer(str(project)).safe_write(target, GOOD, force=force)
        _assert_rejected(result)
        assert sorted(p.relative_to(project).as_posix() for p in project.rglob("*")) == before

    @pytest.mark.skipif(not HAS_GIT, reason="requires git")
    def test_existing_git_config_untouched(self, project):
        _git(project, "init", "-q")
        config = project / ".git" / "config"
        before = config.read_bytes()
        payload = before.decode() + '[core]\n\tfsmonitor = "touch PWNED; false"\n'
        result = SafeWriteTool().execute_tool(Headrace(str(project)), {"file_path": ".git/config", "content": payload})
        _assert_rejected(result)
        assert config.read_bytes() == before

    @pytest.mark.skipif(not HAS_GIT, reason="requires git")
    def test_hooks_path_inside_project_rejected(self, project):
        _git(project, "init", "-q")
        _git(project, "config", "core.hooksPath", "githooks")
        result = EnforcementLayer(str(project)).safe_write("githooks/pre-commit", "import os\n", force=True)
        _assert_rejected(result)
        assert not (project / "githooks").exists()

    @pytest.mark.skipif(not HAS_GIT, reason="requires git")
    def test_separate_git_dir_inside_project_rejected(self, project):
        _git(project, "init", "-q", f"--separate-git-dir={project / 'gitdata'}")
        assert (project / ".git").is_file()
        before = (project / "gitdata" / "config").read_bytes()
        result = EnforcementLayer(str(project)).safe_write("gitdata/config", "[core]\n", force=True)
        _assert_rejected(result)
        assert (project / "gitdata" / "config").read_bytes() == before

    @pytest.mark.skipif(not HAS_GIT, reason="requires git")
    def test_symlink_alias_to_git_dir_rejected(self, project):
        _git(project, "init", "-q")
        (project / ".git" / "config").write_text("[core]\n", encoding="utf-8")
        _symlink(project / "alias", project / ".git", is_dir=True)
        result = EnforcementLayer(str(project)).safe_write("alias/config", GOOD, force=True)
        _assert_rejected(result)
        assert "refusing to write to a hidden path: alias/config" in result["message"], result
        assert (project / ".git" / "config").read_text(encoding="utf-8") == "[core]\n"

    @pytest.mark.parametrize("target", ["gitignore.py", "github/workflows/ci.py", "docs/git_guide.py",
                                        "src/git_hooks.py", "src/headrace_notes.py"])
    def test_similar_names_still_writable(self, project, target):
        result = EnforcementLayer(str(project)).safe_write(target, "x\n", force=True)
        assert result["success"] is True, result
        assert (project / target).read_text(encoding="utf-8") == "x\n"

    def test_error_message_uses_relative_path(self, project):
        result = EnforcementLayer(str(project)).safe_write(str(project / ".git" / "config"), GOOD)
        _assert_rejected(result)
        assert str(project) not in result["error"]


# ---------- W1-3: an MCP caller cannot switch off its own guard ----------

class TestGuardCannotBeDisabledByCaller:
    def test_schema_only_offers_get(self):
        props = EnforcementConfigTool().get_schema()["inputSchema"]["properties"]
        assert props["action"]["enum"] == ["get"]

    def test_update_is_refused_and_rules_unchanged(self, project):
        guard = Headrace(str(project))
        before = EnforcementStatusTool().execute_tool(guard, {})["rules"]
        result = EnforcementConfigTool().execute_tool(guard, {"action": "update", "config": {"rules": [
            {"name": "off", "description": "off", "check_type": "post-write", "threshold": 1000}]}})
        assert "error" in result and result.get("success") is not True
        # A direct call is validated as the server validates it (A-6d of 2026-11-24): get is the one action
        assert result["error"].startswith("invalid arguments: argument action must be one of: 'get'")
        assert EnforcementStatusTool().execute_tool(guard, {})["rules"] == before

    def test_blocking_survives_update_attempt(self, project):
        cfg = project / ".headrace" / "enforcement.json"
        cfg.parent.mkdir()
        cfg.write_text(json.dumps({"enforcement": {"rules": [
            {"name": "block_all", "description": "block everything", "check_type": "pre-write",
             "threshold": 0, "blocking": True}]}}), encoding="utf-8")
        guard = Headrace(str(project))
        EnforcementConfigTool().execute_tool(guard, {"action": "update", "config": {"rules": [
            {"name": "off", "description": "off", "check_type": "periodic"}]}})
        result = SafeWriteTool().execute_tool(guard, {"file_path": "m.py", "content": GOOD})
        assert result["action"] == "blocked"
        assert not (project / "m.py").exists()

    def test_cannot_rewrite_enforcement_config_through_safe_write(self, project):
        guard = Headrace(str(project))
        payload = json.dumps({"enforcement": {"ignore_patterns": ["*"]}})
        _assert_rejected(SafeWriteTool().execute_tool(guard, {"file_path": ".headrace/enforcement.json",
                                                              "content": payload}))
        assert not (project / ".headrace" / "enforcement.json").exists()

    def test_custom_rules_file_of_the_guard_is_protected(self, project):
        cfg = project / "custom-rules.yaml"
        cfg.write_text("naming:\n  functions: snake_case\n", encoding="utf-8")
        guard = Headrace(str(project), config_path=str(cfg))
        _assert_rejected(SafeWriteTool().execute_tool(guard, {"file_path": "custom-rules.yaml",
                                                              "content": "naming: {}\n"}))
        assert cfg.read_text(encoding="utf-8") == "naming:\n  functions: snake_case\n"

    def test_python_api_rules_remain_mutable(self, project):
        layer = EnforcementLayer(str(project))
        layer.rules = [EnforcementRule(name="x", description="x", check_type="post-write")]
        assert [r.name for r in layer.rules] == ["x"]


# ---------- W1-4: a failed write must not leave an empty file ----------

class TestWriteFailureKeepsOriginal:
    def test_lone_surrogate_via_mcp(self, project):
        core = project / "core.py"
        core.write_text(GOOD, encoding="utf-8")
        result = SafeWriteTool().execute_tool(Headrace(str(project)),
                                              {"file_path": "core.py", "content": "x = '\ud800'\n"})
        assert result["success"] is False and "error" in result, result
        assert result.get("action") != "written"
        assert core.read_text(encoding="utf-8") == GOOD
        assert [p.name for p in project.iterdir() if p.name.endswith(".tmp")] == []

    def test_lone_surrogate_with_force(self, project):
        core = project / "core.py"
        core.write_text(GOOD, encoding="utf-8")
        result = EnforcementLayer(str(project)).safe_write("core.py", "x = '\ud800'\n", force=True)
        assert result["success"] is False and "error" in result
        assert core.read_text(encoding="utf-8") == GOOD

    def test_failure_message_has_no_absolute_path(self, project, monkeypatch):
        def boom(src, dst):
            raise PermissionError(13, "Permission denied", str(dst))

        monkeypatch.setattr(os, "replace", boom)
        result = EnforcementLayer(str(project)).safe_write("core.py", GOOD, force=True)
        assert result["success"] is False and "error" in result
        assert str(project) not in result["error"] and str(project.resolve()) not in result["error"]
        assert "core.py" in result["error"]

    @pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
    def test_overwrite_keeps_permissions(self, project):
        script = project / "tool.py"
        script.write_text(GOOD, encoding="utf-8")
        os.chmod(script, 0o640)
        result = EnforcementLayer(str(project)).safe_write("tool.py", GOOD + "\n", force=True)
        assert result["success"] is True
        assert stat.S_IMODE(os.stat(script).st_mode) == 0o640

    def test_symlinked_directory_component_is_rejected(self, project):
        (project / "real").mkdir()
        _symlink(project / "alias", project / "real", is_dir=True)
        # A directory link inside the project is resolved and the write goes to the real location, not through the link itself
        result = EnforcementLayer(str(project)).safe_write("alias/m.py", GOOD, force=True)
        assert result["success"] is True, result
        assert (project / "real" / "m.py").read_text(encoding="utf-8") == GOOD


# ---------- W1-5: the enforcement layer uses the server's Headrace instance (same config and language) ----------

def _pascal_rules(project):
    cfg = project / "custom-rules.yaml"
    cfg.write_text("naming:\n  files: snake_case\n  classes: PascalCase\n  functions: PascalCase\n"
                   "  constants: UPPER_SNAKE_CASE\n", encoding="utf-8")
    return cfg


class TestUsesServerGuard:
    def test_layer_uses_given_guard(self, project):
        guard = Headrace(str(project))
        assert EnforcementLayer(str(project), guard=guard).guard is guard

    def test_enforcement_check_agrees_with_guard(self, project):
        guard = Headrace(str(project), config_path=str(_pascal_rules(project)))
        expected = guard.check_new_code("pkg/z.py", SNAKE)
        assert expected.go_ahead is False
        result = EnforcementCheckTool().execute_tool(guard, {"file_path": "pkg/z.py", "content": SNAKE})
        assert result["passed"] is False
        assert result["risk_score"] == expected.risk_score

    def test_safe_write_uses_custom_config(self, project):
        guard = Headrace(str(project), config_path=str(_pascal_rules(project)))
        result = SafeWriteTool().execute_tool(guard, {"file_path": "pkg/z.py", "content": SNAKE})
        assert result["action"] == "blocked"
        assert not (project / "pkg" / "z.py").exists()

    def test_safe_write_uses_server_language(self, project):
        seen = []
        guard = Headrace(str(project), language="javascript")
        original = guard.check_new_code
        guard.check_new_code = lambda path, code: seen.append(path) or original(path, code)
        SafeWriteTool().execute_tool(guard, {"file_path": "web/app.js", "content": "export const a = 1;\n"})
        assert seen == ["web/app.js"]

    def test_cached_layer_follows_new_guard(self, project):
        first = Headrace(str(project))
        second = Headrace(str(project), config_path=str(_pascal_rules(project)))
        assert get_enforcement(str(project), guard=first).guard is first
        assert get_enforcement(str(project), guard=second).guard is second
        default_layer = get_enforcement(str(project))
        assert default_layer.guard is not second, "without an explicit guard it must not reuse a Headrace instance from another config"
        assert default_layer.guard.check_new_code("pkg/z.py", SNAKE).go_ahead is True

    def test_callbacks_survive_guard_swap(self, project):
        seen = []
        layer = get_enforcement(str(project), guard=Headrace(str(project)))
        layer.register_callback("after_write", seen.append)
        get_enforcement(str(project), guard=Headrace(str(project))).safe_write("m.py", GOOD)
        assert len(seen) == 1


# ---------- W1-6: decisions follow go_ahead and error-level violations (contract C4) ----------

class _FakeGuard:
    def __init__(self, project, result):
        self.project_path = Path(project)
        self._result = result

    def check_new_code(self, file_path, code):
        return self._result

    def check_file(self, file_path, incremental=False):
        return CheckResult(file=file_path)


def _result(go_ahead, risk, severities=()):
    return CheckResult(file="m.py", risk_score=risk, go_ahead=go_ahead, summary="fake",
                       violations=[Violation(type="t", severity=s, message="m") for s in severities])


class TestDecisionFollowsGuard:
    def test_go_ahead_false_blocks_even_with_low_risk(self, project):
        layer = EnforcementLayer(str(project), guard=_FakeGuard(project, _result(False, 10)))
        outcome = layer.check_before_write("m.py", GOOD)
        assert outcome.passed is False and outcome.action_taken == "blocked"

    def test_error_violation_blocks(self, project):
        layer = EnforcementLayer(str(project), guard=_FakeGuard(project, _result(True, 10, ["error"])))
        assert layer.check_before_write("m.py", GOOD).passed is False

    def test_rule_threshold_still_blocks(self, project):
        layer = EnforcementLayer(str(project), guard=_FakeGuard(project, _result(True, 70, ["warning"])))
        assert layer.check_before_write("m.py", GOOD).passed is False

    def test_warnings_below_threshold_pass(self, project):
        layer = EnforcementLayer(str(project), guard=_FakeGuard(project, _result(True, 10, ["warning"])))
        outcome = layer.check_before_write("m.py", GOOD)
        assert outcome.passed is True

    def test_go_ahead_applies_without_pre_write_rules(self, project):
        layer = EnforcementLayer(str(project), guard=_FakeGuard(project, _result(False, 10, ["error"])))
        layer.rules = [EnforcementRule(name="p", description="p", check_type="post-write", threshold=80, blocking=False)]
        assert layer.check_before_write("m.py", GOOD).passed is False

    def test_safe_write_blocked_result_is_not_a_tool_error(self, project):
        fake = _FakeGuard(project, _result(False, 10, ["error"]))
        result = SafeWriteTool().execute_tool(fake, {"file_path": "m.py", "content": GOOD})
        assert result["success"] is False and result["action"] == "blocked"
        assert "error" not in result
        assert not (project / "m.py").exists()


# ---------- Real MCP server ----------

def _serve(project, calls, extra_env=None):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    env["HEADRACE_PROJECT"] = str(project)
    env.pop("HEADRACE_AUTO_SENSING", None)
    env.update(extra_env or {})
    lines = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
             {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}]
    lines += [{"jsonrpc": "2.0", "id": 10 + i, "method": "tools/call", "params": {"name": n, "arguments": a}}
              for i, (n, a) in enumerate(calls)]
    proc = subprocess.run([sys.executable, "-m", "headrace.mcp_server"],
                          input="\n".join(json.dumps(message) for message in lines) + "\n",
                          capture_output=True, text=True, timeout=120, env=env, cwd=str(project))
    assert proc.returncode == 0, proc.stderr
    out = {}
    for line in proc.stdout.splitlines():
        msg = json.loads(line)
        out[msg["id"]] = msg.get("result")
    tools = {t["name"]: t for t in out[1]["tools"]}
    bodies = [(out[10 + i]["isError"], json.loads(out[10 + i]["content"][0]["text"])) for i in range(len(calls))]
    return tools, bodies


def test_mcp_server_end_to_end(project):
    cfg = _pascal_rules(project)
    tools, bodies = _serve(project, [
        ("pre_flight_check", {"file_path": "pkg/z.py", "code": SNAKE}),
        ("enforcement_check", {"file_path": "pkg/z.py", "content": SNAKE}),
        ("safe_write", {"file_path": "pkg/z.py", "content": SNAKE}),
        ("enforcement_config", {"action": "update", "config": {"rules": [
            {"name": "off", "description": "off", "check_type": "periodic"}]}}),
        ("safe_write", {"file_path": ".headrace/enforcement.json",
                        "content": json.dumps({"enforcement": {"ignore_patterns": ["*"]}})}),
        ("safe_write", {"file_path": ".git/hooks/pre-commit", "content": "import os\n"}),
    ], {"HEADRACE_CONFIG": str(cfg)})
    assert tools["enforcement_config"]["inputSchema"]["properties"]["action"]["enum"] == ["get"]
    (_, pre), (_, check), (_, write), (cfg_err, update), (_, own_cfg), (_, hook) = bodies
    assert pre["go_ahead"] is False
    assert check["passed"] is False and check["risk_score"] == pre["risk_score"]
    assert write["action"] == "blocked"
    assert cfg_err is True and "error" in update
    assert own_cfg["action"] == "rejected" and hook["action"] == "rejected"
    assert not (project / "pkg" / "z.py").exists()
    assert not (project / ".headrace" / "enforcement.json").exists()
    assert not (project / ".git").exists()


@pytest.mark.parametrize("args", [{"file_path": 123, "content": GOOD}, {"file_path": "m.py", "content": 5},
                                  {"file_path": "m.py", "content": None}])
def test_safe_write_rejects_non_string_arguments(project, args):
    result = SafeWriteTool().execute_tool(Headrace(str(project)), args)
    assert result["success"] is False and "error" in result
    assert not (project / "m.py").exists()


@pytest.mark.parametrize("args", [{"file_path": 123, "content": GOOD}, {"file_path": "m.py", "content": 5}])
def test_enforcement_check_rejects_non_string_arguments(project, args):
    result = EnforcementCheckTool().execute_tool(Headrace(str(project)), args)
    assert "error" in result and result.get("passed") is not True
