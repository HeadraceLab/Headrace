"""headrace graph validate <file>: the plain mode (the designer's answer A4), the paths the person may give (outside any
project, a directory, a link, an unreadable file) and the usage errors (exit code 2, the usage line)."""
import json
import os
import sys

import pytest

from _graph_validate import EXPORTS, run, run_all, sample, write
from headrace.cli_plain import PLAIN_ENV
from headrace.visible import visible

VALID = EXPORTS / "python.json"


@pytest.fixture(autouse=True)
def _no_plain_variable(monkeypatch):
    monkeypatch.delenv(PLAIN_ENV, raising=False)


def _invalid(tmp_path):
    data = sample("python")
    data["multigraph"] = True
    return write(tmp_path / "bad.json", data)


@pytest.mark.parametrize("how", ["option", "variable"])
def test_the_text_follows_the_plain_mode(how, tmp_path, monkeypatch):
    extra = ["--plain"] if how == "option" else []
    if how == "variable":
        monkeypatch.setenv(PLAIN_ENV, "1")
    bad = _invalid(tmp_path)
    assert run("graph", "validate", str(VALID), *extra) == (
        0, f"[OK] {VALID} is graph.json format 1: 6 nodes, 5 links\n")
    assert run("graph", "validate", str(bad), *extra) == (
        1, f"[FAIL] {bad} is not graph.json format 1: 1 problem\n  multigraph: is true, not false\n")
    assert run("graph", "validate", str(tmp_path / "none.json"), *extra) == (
        1, f"[FAIL] graph.json does not exist: {tmp_path / 'none.json'}\n")


def test_no_plain_beats_the_variable_and_the_option_goes_before_the_command_too(monkeypatch):
    monkeypatch.setenv(PLAIN_ENV, "1")
    assert run("graph", "validate", str(VALID), "--no-plain")[1].startswith("✅ ")
    monkeypatch.delenv(PLAIN_ENV)
    assert run("--plain", "graph", "validate", str(VALID))[1].startswith("[OK] ")


def test_the_json_never_changes_with_the_mode(tmp_path, monkeypatch):
    for path in (VALID, _invalid(tmp_path), tmp_path / "none.json"):
        normal = run("graph", "validate", str(path), "--format", "json")
        assert run("graph", "validate", str(path), "--format", "json", "--plain") == normal
        monkeypatch.setenv(PLAIN_ENV, "1")
        assert run("graph", "validate", str(path), "--format", "json") == normal
        monkeypatch.delenv(PLAIN_ENV)
        assert normal[1].isascii()


def test_a_path_outside_any_project_and_a_relative_one(tmp_path, monkeypatch):
    outside = tmp_path / "elsewhere" / "deep"
    outside.mkdir(parents=True)
    path = write(outside / "graph.json", sample("python"))
    here = tmp_path / "here"
    here.mkdir()
    monkeypatch.chdir(here)
    assert run("graph", "validate", str(path))[0] == 0
    assert run("graph", "validate", os.path.join("..", "elsewhere", "deep", "graph.json")) == (
        0, f"✅ {os.path.join('..', 'elsewhere', 'deep', 'graph.json')} is graph.json format 1: 6 nodes, 5 links\n")
    assert sorted(os.listdir(here)) == []  # no .headrace/, no log, no cache


def test_a_directory_is_answered_as_visualize_answers_it(tmp_path):
    assert run("graph", "validate", str(tmp_path)) == (1, f"❌ graph.json does not exist: {tmp_path}\n")


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need a privilege on Windows")
def test_a_link_is_followed_and_a_dangling_one_does_not_exist(tmp_path):
    link = tmp_path / "link.json"
    link.symlink_to(VALID)
    assert run("graph", "validate", str(link)) == (0, f"✅ {link} is graph.json format 1: 6 nodes, 5 links\n")
    dangling = tmp_path / "dangling.json"
    dangling.symlink_to(tmp_path / "gone.json")
    assert run("graph", "validate", str(dangling)) == (1, f"❌ graph.json does not exist: {dangling}\n")


@pytest.mark.skipif(sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="a mode that refuses reading needs a POSIX system and a user other than root")
def test_an_unreadable_file_cannot_be_parsed(tmp_path):
    path = write(tmp_path / "g.json", sample("python"))
    path.chmod(0)
    try:
        assert run("graph", "validate", str(path)) == (
            1, f"❌ graph.json cannot be parsed: {path} (Permission denied)\n")
    finally:
        path.chmod(0o600)


def test_a_name_with_a_control_character_is_shown_visible(tmp_path):
    path = tmp_path / "a\x1bb.json"
    out = run("graph", "validate", str(path))[1]
    assert out == f"❌ graph.json does not exist: {visible(str(path))}\n" and "\x1b" not in out and "a\\x1bb" in out
    write(path, sample("python"))
    out = run("graph", "validate", str(path))[1]
    assert out == f"✅ {visible(str(path))} is graph.json format 1: 6 nodes, 5 links\n" and "\x1b" not in out
    assert json.loads(run("graph", "validate", str(path), "--format", "json")[1])["file"] == str(path)


@pytest.mark.parametrize("argv", [["graph"], ["graph", "validate"], ["graph", "check", "g.json"],
                                  ["graph", "validate", "a.json", "b.json"],
                                  ["graph", "validate", "g.json", "--format", "sarif"],
                                  ["graph", "validate", "g.json", "--plain", "--no-plain"]],
                         ids=["no-action", "no-file", "other-action", "two-files", "format", "both-plain"])
def test_a_usage_error_prints_the_usage_line_and_exits_2(argv):
    code, out, err = run_all(*argv)
    assert code == 2 and out == "" and err.startswith("usage: headrace ")  # a second file: the program's usage line
    assert "error: " in err


def test_the_help_names_the_command_and_its_options():
    code, out, _ = run_all("graph", "--help")
    assert code == 0 and "{validate}" in out and "--format {text,json}" in out
    top = run_all("--help")[1]
    assert "graph" in top and "check a graph.json file against format 1" in top
