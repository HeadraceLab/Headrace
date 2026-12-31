"""The one reader of the server's on/off environment variables (mcp_switches.switch; the lead's ruling H-A of the
stream schemas-2 and its answer on the reader): 1, true, yes and on turn a variable on, 0, false, no and off turn it
off, stripped and case-folded; unset or empty is the variable's default; any other value is the default too, and is
said once, as a start-up setting the server cannot use is said (a warning in the log, the variable, the value, what is
used instead). HEADRACE_STRUCTURED_RESULTS (default on) and HEADRACE_AUTO_SENSING (default off) are read by it."""
import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src" / "headrace"
ON, OFF = ("1", "true", "yes", "on", " ON ", "True"), ("0", "false", "no", "off", " Off ", "FALSE")


@pytest.fixture(autouse=True)
def _fresh():
    from headrace import mcp_switches
    mcp_switches.forget_said()
    yield
    mcp_switches.forget_said()


@pytest.mark.parametrize("value", ON)
@pytest.mark.parametrize("default", [True, False])
def test_the_on_words_turn_a_variable_on(value, default, monkeypatch, capsys):
    from headrace.mcp_switches import switch
    monkeypatch.setenv("HEADRACE_STRUCTURED_RESULTS", value)
    assert switch("HEADRACE_STRUCTURED_RESULTS", default) is True
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("value", OFF)
@pytest.mark.parametrize("default", [True, False])
def test_the_off_words_turn_a_variable_off(value, default, monkeypatch, capsys):
    from headrace.mcp_switches import switch
    monkeypatch.setenv("HEADRACE_STRUCTURED_RESULTS", value)
    assert switch("HEADRACE_STRUCTURED_RESULTS", default) is False
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("value", [None, "", "  "])
@pytest.mark.parametrize("default", [True, False])
def test_unset_or_empty_is_the_default_said_nowhere(value, default, monkeypatch, capsys):
    from headrace.mcp_switches import switch
    monkeypatch.delenv("HEADRACE_STRUCTURED_RESULTS", raising=False)
    if value is not None:
        monkeypatch.setenv("HEADRACE_STRUCTURED_RESULTS", value)
    assert switch("HEADRACE_STRUCTURED_RESULTS", default) is default
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("name, default, used", [("HEADRACE_STRUCTURED_RESULTS", True, "on"),
                                                 ("HEADRACE_AUTO_SENSING", False, "off")])
def test_a_value_the_reader_does_not_know_is_the_default_and_is_said_once(name, default, used, monkeypatch, capsys):
    """A person who writes fasle learns that the default is in use. Mutant: the silent reader"""
    from headrace.mcp_switches import switch
    monkeypatch.setenv(name, "fasle")
    assert switch(name, default) is default
    assert switch(name, default) is default
    err = capsys.readouterr().err
    line = (f"{name} should be one of 1, true, yes, on, 0, false, no, off; using the default ({used}): 'fasle'")
    assert err.count(line) == 1, err


def test_each_variable_is_read_by_the_one_reader():
    """No module reads HEADRACE_STRUCTURED_RESULTS or HEADRACE_AUTO_SENSING from the environment by itself"""
    found = []
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and node.value in ("HEADRACE_STRUCTURED_RESULTS", "HEADRACE_AUTO_SENSING"):
                found.append(path.name)
    assert sorted(set(found)) == ["mcp_switches.py"]


def test_auto_sensing_keeps_its_behaviour_for_the_values_it_knew(monkeypatch):
    """Today's on words turn it on; every other value it knew (unset, empty, 0, false, no, off) leaves it off"""
    from headrace import mcp_server
    calls = []

    class Guard:
        def post_call_sensing_and_sync(self):
            calls.append(1)

    for value, expected in (("1", 1), ("TRUE", 1), ("yes", 1), ("on", 1), ("", 0), ("0", 0), ("false", 0),
                            ("no", 0), ("off", 0), ("fasle", 0)):
        calls.clear()
        monkeypatch.setenv("HEADRACE_AUTO_SENSING", value)
        mcp_server._schedule_post_call_sensing(Guard(), sync=True)
        assert len(calls) == expected, value
