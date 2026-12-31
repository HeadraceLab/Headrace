"""AZL-32: a child interpreter writes no bytecode when its parent writes none. Every child is started with -I, which
ignores PYTHONDONTWRITEBYTECODE, so -B is passed when sys.dont_write_bytecode is set: the check that sys.executable
runs Python and the trial parse (parse_isolation), the custom pattern probe (checkers.regex_probe) and the
tree-sitter worker (ts_worker). Nothing else about the children changes."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import parse_isolation, ts_worker
from headrace import repository_regex
from headrace.checkers import regex_probe

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"


def _capture(monkeypatch, module, name):
    """Make module's subprocess.<name> record the command it is given and fail to start"""
    seen = []

    def start(command, *args, **kwargs):
        seen.append(list(command))
        raise OSError("not started")
    monkeypatch.setattr(module.subprocess, name, start)
    return seen


def _commands(monkeypatch):
    """The command line of each place that starts a child interpreter"""
    monkeypatch.setattr(parse_isolation, "_child_check", None)
    monkeypatch.setattr(parse_isolation, "_warn_once", lambda key, message: None)
    run = _capture(monkeypatch, parse_isolation, "Popen")  # the check runs through children.run_once (K8 L1)
    parse_isolation.python_child_check()
    popen = _capture(monkeypatch, parse_isolation, "Popen")
    monkeypatch.setattr(parse_isolation, "_python_child_works", lambda: True)
    parse_isolation.trial_parse("x = 1\n")
    monkeypatch.setattr(parse_isolation, "python_child_check", lambda: (True, ""))
    probe = _capture(monkeypatch, repository_regex, "Popen")  # the one exchange with a limited child
    regex_probe._probe(["azl32-probe+"])
    return {"child check": run[0], "trial parse": popen[0], "pattern probe": probe[0],
            "tree-sitter worker": ts_worker.worker_command()}


@pytest.mark.parametrize("quiet", [True, False])
def test_every_child_gets_minus_b_exactly_when_the_parent_writes_no_bytecode(quiet, monkeypatch):
    monkeypatch.setattr(sys, "dont_write_bytecode", quiet)
    for place, command in _commands(monkeypatch).items():
        assert command[:2] == [sys.executable, "-I"], place
        assert ("-B" in command[:3]) is quiet, place
        assert command[2 if not quiet else 3] == "-c", place  # the rest of the command is as before


def test_a_run_without_bytecode_leaves_no_pycache_in_a_copy_of_the_package(tmp_path):
    copy = tmp_path / "src" / "headrace"
    shutil.copytree(PACKAGE, copy, ignore=shutil.ignore_patterns("__pycache__"))
    script = ("from headrace.checkers.duplication import measured_function_report\n"
              "measured_function_report('a.js', 'function f() {\\n  return 1;\\n}\\n', 'javascript')\n"
              "from headrace import parse_isolation\n"
              "assert parse_isolation.python_child_check()[0]\n"
              "parse_isolation.trial_parse('x = 1\\n')\n"
              "from headrace.checkers import regex_probe\n"
              "regex_probe._probe(['azl32+copy'])\n")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(tmp_path / "src"),
           "HEADRACE_KEY_DIR": str(tmp_path / "keys")}
    done = subprocess.run([sys.executable, "-c", script], env=env, cwd=tmp_path, capture_output=True, text=True,
                          timeout=120)
    assert done.returncode == 0, done.stderr
    assert sorted(str(path.relative_to(tmp_path)) for path in tmp_path.rglob("__pycache__")) == []
