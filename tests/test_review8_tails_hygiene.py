"""Review round 8, wrap-up, continued: safe_write's return value when the enforcement layer is disabled, an
enforcement.json or rules.yaml whose top level is not a mapping, the release gate without git, the severity names of
the JSON output, logs to the current sys.stderr, and the hygiene check of exit calls that run at import time.

Split out of tests/test_review8_tails.py, whose module docstring describes the whole round.
"""
import json
import logging
from pathlib import Path

import pytest

import sys

from headrace import Headrace

from _review8_tails import write, run
from _review8_tails import project  # noqa: F401  (a pytest fixture)


# ---------- safe_write's return value when the enforcement layer is disabled ----------

def _enforcement_project(root, section):
    write(root / "pyproject.toml")
    write(root / ".headrace" / "enforcement.json", json.dumps({"enforcement": section}))
    return root


def _safe_write(root, content):
    from headrace.enforcement import EnforcementLayer
    layer = EnforcementLayer(str(root), guard=Headrace(str(root), language="python"))
    return layer.safe_write("src/a.py", content)


BLOCK_ALL = [{"name": "pre_write_check", "check_type": "pre-write", "threshold": 0, "blocking": True}]
WARN_ALL = [{"name": "pre_write_hint", "check_type": "pre-write", "threshold": 0, "blocking": False}]


def test_disabled_enforcement_safe_write_says_it_would_have_blocked(tmp_path):
    root = _enforcement_project(tmp_path / "proj", {"enabled": False, "rules": BLOCK_ALL})
    outcome = _safe_write(root, "def broken(:\n    pass\n")
    assert outcome["success"] is True and outcome["action"] == "written", outcome
    assert outcome["pre_check"].startswith("enforcement layer disabled (enforcement.enabled is false), not blocking: "), outcome
    assert "error-level violations exist" in outcome["pre_check"]


def test_non_blocking_rule_warning_is_returned(tmp_path):
    root = _enforcement_project(tmp_path / "proj", {"rules": WARN_ALL})
    outcome = _safe_write(root, "def ok():\n    return 1\n")
    assert outcome["action"] == "written" and outcome["pre_check"], outcome


def test_clean_write_has_no_pre_check(tmp_path):
    root = _enforcement_project(tmp_path / "proj", {"rules": []})
    outcome = _safe_write(root, "def ok():\n    return 1\n")
    assert outcome["action"] == "written" and "pre_check" not in outcome, outcome


# ---------- enforcement.json top level is not a mapping ----------

@pytest.mark.parametrize("text", ["[1, 2]", "null", '"pre_write_check"', "60"])
def test_enforcement_json_top_level_not_mapping_warns(tmp_path, caplog, text):
    from headrace.config import ConfigManager
    root = tmp_path / "proj"
    write(root / "pyproject.toml")
    write(root / ".headrace" / "enforcement.json", text)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        manager = ConfigManager(root)
        assert manager.get_go_ahead_threshold() == 60 and manager.get_ignore_patterns() == []
    messages = [r.getMessage() for r in caplog.records]
    assert any("enforcement layer configuration enforcement.json: top level should be a mapping, using the default rules "
               "and exempting no files" in m for m in messages), messages


def test_rules_yaml_top_level_not_mapping_warns_for_enforcement_with_custom_rules(tmp_path, caplog):
    from headrace.enforcement import EnforcementLayer
    root = tmp_path / "proj"
    write(root / "pyproject.toml")
    write(root / ".headrace" / "rules.yaml", "- enforcement:\n    enabled: false\n")
    write(root / "custom.yaml", "layers: []\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        guard = Headrace(str(root), config_path=str(root / "custom.yaml"))
        guard.config
        layer = EnforcementLayer(str(root), guard=guard)
    assert layer.enabled is True
    messages = [r.getMessage() for r in caplog.records]
    assert any("enforcement layer configuration rules.yaml: top level should be a mapping, using the default rules "
               "and exempting no files" in m for m in messages), messages


def test_empty_rules_yaml_enforcement_is_silent(tmp_path, caplog):
    from headrace.config import ConfigManager
    root = tmp_path / "proj"
    write(root / "pyproject.toml")
    write(root / ".headrace" / "rules.yaml", "")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        ConfigManager(root).get_ignore_patterns()
    assert not any("enforcement layer configuration" in r.getMessage() for r in caplog.records)


def test_safe_write_tool_description_mentions_disabled_enforcement():
    from headrace.tools.enforcement_tools import SafeWriteTool
    description = SafeWriteTool().get_tool_schema()["description"]
    assert "enforcement layer is disabled" in description and "pre_check" in description, description


# ---------- Release gate: without git, the repository hygiene checks must not be skipped silently ----------

def _hygiene_module():
    import importlib.util
    path = Path(__file__).resolve().parent / "test_release_hygiene.py"
    spec = importlib.util.spec_from_file_location("_hygiene_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _no_git(*args, **kwargs):
    raise FileNotFoundError("git")


def test_missing_git_fails_when_release_gate_is_on(monkeypatch, tmp_path):
    hygiene = _hygiene_module()
    terms = tmp_path / "terms.txt"
    terms.write_text("x\n", encoding="utf-8")
    monkeypatch.setenv("HEADRACE_PRIVATE_TERMS", str(terms))
    monkeypatch.setattr(hygiene.subprocess, "run", _no_git)
    try:
        hygiene._repo_files()
    except pytest.fail.Exception as e:
        assert "git" in str(e)
    except pytest.skip.Exception:
        pytest.fail("with the private term list set (release gate), missing git must fail, not skip the "
                    "repository hygiene checks")
    else:
        pytest.fail("_repo_files must fail when git is missing")


def test_missing_git_still_skips_without_release_gate(monkeypatch):
    hygiene = _hygiene_module()
    monkeypatch.delenv("HEADRACE_PRIVATE_TERMS", raising=False)
    monkeypatch.setattr(hygiene.subprocess, "run", _no_git)
    with pytest.raises(pytest.skip.Exception):
        hygiene._repo_files()


# ---------- JSON output uses the severity names error, warning and info (for programs to read) ----------

def _severities(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "severity":
                yield value
            else:
                yield from _severities(value)
    elif isinstance(node, list):
        for item in node:
            yield from _severities(item)


@pytest.mark.parametrize("argv", [["check", "pkg", "--format", "json"], ["report", "--format", "json"]])
def test_json_output_uses_plain_severity_names(project, monkeypatch, capsys, argv):  # noqa: F811  (the fixture)
    write(project / "pkg" / "a.py", "def a(:\n")
    write(project / "pkg" / "__main__.py", "def BadName():\n    return 1\n")
    code, out = run(argv, monkeypatch, capsys, project)
    found = list(_severities(json.loads(out)))
    assert "error" in found and "warning" in found, found
    assert set(found) <= {"error", "warning", "info"}, found


# ---------- Logs go to the "current" sys.stderr ----------
# The log handler used to bind whatever sys.stderr was when the logger was first fetched; when a caller
# (Jupyter, redirect_stderr, a test framework) later replaced or closed that stream, warnings were either
# written to the old stream and lost, or printed a "Logging error" traceback because the stream was closed.

@pytest.fixture
def fresh_logger():
    logger = logging.getLogger("headrace")
    saved = list(logger.handlers)
    for handler in saved:
        logger.removeHandler(handler)
    yield logger
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
    for handler in saved:
        logger.addHandler(handler)


def test_log_follows_redirected_stderr(fresh_logger):
    import contextlib
    import io
    from headrace.utils import get_logger, write_log
    get_logger()
    buffer = io.StringIO()
    with contextlib.redirect_stderr(buffer):
        write_log("warning after redirect", "warning")
    assert "warning after redirect" in buffer.getvalue()


def test_log_survives_a_closed_earlier_stderr(fresh_logger, capsys):
    import contextlib
    import io
    from headrace.utils import get_logger, write_log
    earlier = io.StringIO()
    with contextlib.redirect_stderr(earlier):
        get_logger()          # the handler is created at this point
    earlier.close()           # the earlier stream is now closed
    write_log("warning after close", "warning")
    err = capsys.readouterr().err
    assert "Logging error" not in err, err
    assert "warning after close" in err


# ---------- Hygiene check: only catch exit calls that run at import time ----------
# A function definition used to skip only that node itself; ast.walk still entered the function body, so an
# os._exit inside a function (for example, a forked child exiting) was a false positive.

@pytest.mark.parametrize("source, expected", [
    ("import sys\nsys.exit(1)\n", [2]),
    ("import os\nif True:\n    os._exit(0)\n", [3]),
    ("def f():\n    import os\n    os._exit(0)\n", []),
    ("class C:\n    def m(self):\n        exit()\n", []),
    ("g = lambda: quit()\n", []),
    ("if __name__ == '__main__':\n    import sys\n    sys.exit(0)\n", []),
    ("async def f():\n    exit()\nexit()\n", [3]),
    # Places that run at import time: class bodies, decorators, default arguments, base classes
    ("import sys\nclass TestA:\n    sys.exit(1)\n", [3]),
    ("import sys\n@deco(sys.exit(1))\ndef f():\n    pass\n", [2]),
    ("import sys\ndef helper(x=sys.exit(2)):\n    pass\n", [2]),
    ("import sys\nclass C(sys.exit(3) or object):\n    pass\n", [2]),
    ("import sys\nclass C:\n    def m(self):\n        sys.exit(4)\n", []),
    ("g = lambda x=exit(): 1\n", [1]),
    ("import sys\nif __name__ != '__main__':\n    sys.exit(5)\n", [3]),
])
def test_module_level_exit_detection(tmp_path, source, expected):
    hygiene = _hygiene_module()
    path = tmp_path / "test_x.py"
    path.write_text(source, encoding="utf-8")
    assert hygiene._module_level_exit_calls(path) == expected



@pytest.mark.parametrize("stream", ["closed", "no-write"])
def test_log_to_a_broken_current_stderr_does_not_raise(fresh_logger, monkeypatch, stream):
    """F7: when the current sys.stderr is closed or not writable, logging must not raise to the caller"""
    import io
    from headrace.utils import get_logger, write_log
    get_logger()
    if stream == "closed":
        broken = io.StringIO()
        broken.close()
    else:
        broken = object()
    monkeypatch.setattr(sys, "stderr", broken)
    write_log("broken stderr", "warning")
