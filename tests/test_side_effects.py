"""Side-effect constraints: construction and read-only operations write no files into the user's project; the cache is
written only to a self-ignoring cache directory; auto-sensing after tool calls is off by default."""
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.config import ConfigManager
from headrace.enforcement import EnforcementLayer
from headrace.incremental import IncrementalScanner
from headrace.scanning import ProjectScanning

SRC = Path(__file__).resolve().parent.parent / "src"


def snapshot(root: Path):
    return {p.relative_to(root).as_posix() for p in root.rglob("*")}


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text("import util\n\ndef run():\n    return util.helper()\n", encoding="utf-8")
    (root / "util.py").write_text("def helper():\n    return 1\n", encoding="utf-8")
    return root


@pytest.mark.parametrize("factory", [
    lambda p: Headrace(str(p)),
    lambda p: EnforcementLayer(str(p)),
    lambda p: ProjectScanning(p, "python", gitignore=None),
    lambda p: IncrementalScanner(p, gitignore=None),
    lambda p: ConfigManager(p).config,
])
def test_construction_writes_nothing(project, factory):
    before = snapshot(project)
    factory(project)
    assert snapshot(project) == before


def test_read_only_operations_only_touch_cache(project):
    before = snapshot(project)
    guard = Headrace(str(project))
    guard.scan_project()
    guard.scan_incremental()
    guard.check_file("app.py")
    guard.check_new_code("new.py", "def created():\n    return 2\n")
    guard.suggest_refactoring()
    guard.get_dependency_report()
    guard.visualize("dependencies")
    guard.generate_rules()
    ProjectScanning(project, "python", gitignore=None).scan_parallel()
    new = snapshot(project) - before
    assert all(p.startswith(".headrace/cache") or p == ".headrace" for p in new), sorted(new)
    assert not (project / ".headrace" / "rules.yaml").exists()


def test_cache_directory_ignores_itself(project):
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    guard = Headrace(str(project))
    guard.scan_project()
    ProjectScanning(project, "python", gitignore=None).scan_parallel()
    cache = project / ".headrace" / "cache"
    assert (cache / ".gitignore").read_text(encoding="utf-8") == "*\n"
    status = subprocess.run(["git", "-C", str(project), "status", "--porcelain"], capture_output=True,
                            text=True, check=True).stdout
    assert ".headrace" not in status


def test_default_config_is_not_shared(project):
    first = ConfigManager(project)
    first.config["size"]["max_file_lines"] = 1
    assert ConfigManager.DEFAULT_CONFIG["size"] == {}  # no built-in limit at the shared level (design A)
    assert ConfigManager(project).config["size"] == {}


def test_broken_config_is_reported(project, caplog):
    cfg = project / ".headrace" / "rules.yaml"
    cfg.parent.mkdir()
    cfg.write_text("layers: [unclosed\n", encoding="utf-8")
    logger = logging.getLogger("headrace")
    logger.addHandler(caplog.handler)
    try:
        config = ConfigManager(project).config
    finally:
        logger.removeHandler(caplog.handler)
    assert config["size"] == {}  # the default rules: no built-in limit at the shared level (design A)
    assert any("rules.yaml" in r.getMessage() for r in caplog.records)


class _Probe:
    def __init__(self):
        self.calls = 0

    def post_call_sensing_and_sync(self):
        self.calls += 1
        return {"status": "noop"}


@pytest.mark.parametrize("value,expected", [(None, 0), ("false", 0), ("0", 0), ("true", 1), ("1", 1)])
def test_auto_sensing_is_opt_in(monkeypatch, value, expected):
    from headrace.mcp_server import _schedule_post_call_sensing
    if value is None:
        monkeypatch.delenv("HEADRACE_AUTO_SENSING", raising=False)
    else:
        monkeypatch.setenv("HEADRACE_AUTO_SENSING", value)
    probe = _Probe()
    _schedule_post_call_sensing(probe, sync=True)
    assert probe.calls == expected


def test_mcp_read_only_session_leaves_project_clean(project):
    before = snapshot(project)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    env["HEADRACE_PROJECT"] = str(project)
    env.pop("HEADRACE_AUTO_SENSING", None)
    calls = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ] + [
        {"jsonrpc": "2.0", "id": 10 + i, "method": "tools/call", "params": {"name": name, "arguments": args}}
        for i, (name, args) in enumerate([
            ("scan_project", {}), ("analyze_architecture", {}), ("check_file", {"file_path": "app.py"}),
            ("check_new_code", {"file_path": "x.py", "code": "y = 1\n"}), ("suggest_refactoring", {}),
            ("generate_rules", {}), ("visualize_dependencies", {}), ("dependency_report", {}),
            ("sync_status", {}), ("enforcement_status", {}),
        ])
    ]
    proc = subprocess.run([sys.executable, "-m", "headrace.mcp_server"],
                          input="\n".join(json.dumps(c) for c in calls) + "\n",
                          capture_output=True, text=True, timeout=120, env=env, cwd=str(project))
    assert proc.returncode == 0, proc.stderr
    responses = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    assert all(not r.get("result", {}).get("isError") for r in responses), proc.stdout[-2000:]
    new = snapshot(project) - before
    assert all(p.startswith(".headrace/cache") or p == ".headrace" for p in new), sorted(new)
