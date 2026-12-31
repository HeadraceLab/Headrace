"""R3S-1 e: parse the path of include / includeIf and core.hooksPath from git config files (whether or not they are in effect, and whether or not the files exist).

The parser is used only to add protection: the syntax follows git's rules (comments, subsections, quotes, escapes, line continuations), and invalid lines are skipped.
"""
import os
import shutil
import subprocess
import time

import pytest

from headrace import enforcement as enforcement_module
from headrace.enforcement import (
    EnforcementLayer, _git_config_entries, _read_small_file, _scan_git_configs,
)

GOOD = "def good_name():\n    return 1\n"
GIT = shutil.which("git")  # looked up before the search path is emptied


def _repository(project):
    """A real repository, so that the refusals below are those of the places its configuration names, with git or without"""
    if GIT is None:
        pytest.skip("requires git")
    subprocess.run([GIT, "init", "-q", str(project)], check=True)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch, tmp_path):
    monkeypatch.setattr(enforcement_module, "_global_enforcement", None)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    empty = tmp_path / "no-git-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))  # test only the Python parser, without relying on git


def _paths(text):
    return [(s, sub, k, v) for s, sub, k, v in _git_config_entries(text) if k in ("path", "hookspath")]


@pytest.mark.parametrize("text, expected", [
    ("[include]\n\tpath = a.gitconfig\n", [("include", None, "path", "a.gitconfig")]),
    ("[include] path = same-line.cfg\n", [("include", None, "path", "same-line.cfg")]),
    ('[includeIf "gitdir:~/Work/"]\n  PATH = "quoted name.cfg" ; comment\n',
     [("includeif", "gitdir:~/Work/", "path", "quoted name.cfg")]),
    ('[IncludeIf "onbranch:feat/\\"x\\""]\npath=b.cfg#comment\n', [("includeif", 'onbranch:feat/"x"', "path", "b.cfg")]),
    ("[include]\n\tpath = long\\\nname.cfg\n", [("include", None, "path", "longname.cfg")]),
    ("[include]\r\n\tpath = crlf.cfg  \r\n", [("include", None, "path", "crlf.cfg")]),
    ("# [include]\n; path = no.cfg\n[core]\n\thooksPath = my hooks\n", [("core", None, "hookspath", "my hooks")]),
    ("[core.sub]\n\thooksPath = x\n", [("core", "sub", "hookspath", "x")]),
    ('[include]\n\tpath = "a\\tb"\n', [("include", None, "path", "a\tb")]),
    ('[include]\n\tpath = "unterminated\n\tpath = ok.cfg\n', [("include", None, "path", "ok.cfg")]),
    ("[include]\n\tpath = bad\\qescape\n\tpath = next.cfg\n", [("include", None, "path", "next.cfg")]),
    ("[broken\n\tpath = orphan.cfg\n[include]\n\tpath = after.cfg\n", [("", None, "path", "orphan.cfg"),
                                                                           ("include", None, "path", "after.cfg")]),
])
def test_entries(text, expected):
    assert _paths(text) == expected


def test_scan_follows_includes_recursively_and_tolerates_missing(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "main.cfg").write_text("[include]\n\tpath = a/first.cfg\n\tpath = missing.cfg\n", encoding="utf-8")
    (tmp_path / "a" / "first.cfg").write_text('[includeIf "onbranch:x"]\n\tpath = ../second.cfg\n', encoding="utf-8")
    (tmp_path / "second.cfg").write_text("[core]\n\thooksPath = deep-hooks\n[include]\n\tpath = main.cfg\n",
                                         encoding="utf-8")
    includes, hooks = _scan_git_configs([tmp_path / "main.cfg"])
    assert set(includes) >= {tmp_path / "a" / "first.cfg", tmp_path / "missing.cfg", tmp_path / "second.cfg",
                             tmp_path / "main.cfg"}
    assert hooks == ["deep-hooks"]


def test_home_relative_include(tmp_path, monkeypatch):
    project = tmp_path / "proj"
    _repository(project)
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (project / ".git" / "config").write_text("[include]\n\tpath = ~/tools/inc.py\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(project))
    result = EnforcementLayer(str(project)).safe_write("tools/inc.py", "[core]\n", force=True)
    assert result["action"] == "rejected" and "(Git reads or runs it)" in result["message"], result
    assert not (project / "tools").exists()


def test_hooks_path_inside_inactive_include_if_file(tmp_path):
    project = tmp_path / "proj"
    _repository(project)
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (project / ".git" / "config").write_text('[includeIf "onbranch:dev"]\n\tpath = ../tools/dev.gitconfig\n',
                                             encoding="utf-8")
    (project / "tools").mkdir()
    (project / "tools" / "dev.gitconfig").write_text("[core]\n\thooksPath = devhooks\n", encoding="utf-8")
    result = EnforcementLayer(str(project)).safe_write("devhooks/helper.py", GOOD, force=True)
    assert result["action"] == "rejected" and "(Git reads or runs it)" in result["message"], result
    assert not (project / "devhooks").exists()


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="requires named pipes")
def test_fifo_config_does_not_block(tmp_path):
    fifo = tmp_path / "pipe.gitconfig"
    os.mkfifo(str(fifo))
    (tmp_path / "main.cfg").write_text("[include]\n\tpath = pipe.gitconfig\n", encoding="utf-8")
    start = time.monotonic()
    assert _read_small_file(fifo) is None
    includes, _ = _scan_git_configs([tmp_path / "main.cfg"])
    assert includes == [fifo]
    assert time.monotonic() - start < 5


def test_oversized_config_ignored(tmp_path):
    big = tmp_path / "big.cfg"
    big.write_bytes(b"#" * (2 << 20))
    assert _read_small_file(big) is None
