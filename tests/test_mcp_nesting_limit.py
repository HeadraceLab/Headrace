"""The MCP server holds its own limit on how deep a message may nest (mcp_input.MAX_NESTING, 500 levels, arrays and
objects together): a deeper line is a parse error (JSON-RPC -32700, "nesting too deep") on every interpreter version.
The depth is decided on the text of the line, before json.loads sees it, so the interpreter's parser is never handed a
deeper line. Most cases lower the limit to a small number, so that no input here is deep."""
import io
import json
import sys

import pytest
from _timing import in_turn

from headrace import mcp_input, mcp_server
from headrace.mcp_input import Parsed, parse_line

LIMIT = 20


@pytest.fixture
def low_limit(monkeypatch):
    monkeypatch.setattr(mcp_input, "MAX_NESTING", LIMIT)


@pytest.fixture
def parser_calls(monkeypatch):
    """The lines json.loads is handed by parse_line"""
    calls = []
    real = json.loads

    def spy(text, *args, **kwargs):
        calls.append(text)
        return real(text, *args, **kwargs)

    monkeypatch.setattr(mcp_input.json, "loads", spy)
    return calls


def arrays(depth):
    return "[" * depth + "]" * depth


def objects(depth):
    return '{"a":' * depth + "1" + "}" * depth


def ping(id_, params=None):
    message = {"jsonrpc": "2.0", "id": id_, "method": "ping"}
    if params is not None:
        message["params"] = params
    return json.dumps(message)


def main_answer(line):
    """What parse_line answered before the limit existed (main eed2732d), for a line that is not too deep"""
    try:
        return Parsed(json.loads(line.strip(), parse_constant=mcp_input._reject_constant))
    except json.JSONDecodeError as e:
        return Parsed(error=e.msg)
    except ValueError as e:
        return Parsed(error=str(e))


def run_main(capsys, lines):
    data = "".join(line + "\n" for line in lines).encode("utf-8")
    fake_stdin = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", errors="strict", newline="\n")
    saved_stdin, saved_stdout = sys.stdin, sys.stdout
    sys.stdin = fake_stdin
    try:
        mcp_server.main()
    finally:
        sys.stdin, sys.stdout = saved_stdin, saved_stdout
        mcp_server.real_stdout = None
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.strip()]


def test_the_limit_is_five_hundred_levels():
    assert mcp_input.MAX_NESTING == 500


DEEPER = [
    arrays(LIMIT + 1),
    objects(LIMIT + 1),
    arrays(LIMIT + 30),
    "[" * 11 + objects(10) + "]" * 11,
    '{"a":' * 11 + arrays(10) + "}" * 11,
    "[1, [2, " + arrays(LIMIT - 1) + ", 3], 4]",
    ping(1, {"deep": json.loads(arrays(LIMIT - 1))}),
    '[{"jsonrpc":"2.0","id":1,"method":"ping"}, ' + arrays(LIMIT) + "]",
    json.dumps({"[[[[": [{"]]]]": "\\\"[[[[", "k": json.loads(arrays(LIMIT - 2))}]}),
]


@pytest.mark.parametrize("line", DEEPER)
def test_a_line_nested_deeper_than_the_limit_is_a_parse_error(low_limit, line):
    assert parse_line(line) == Parsed(error="nesting too deep")
    assert parse_line(line.encode("utf-8")) == Parsed(error="nesting too deep")


@pytest.mark.parametrize("line", DEEPER + [
    "[" * (LIMIT + 1),                          # no closing bracket: also unexpected end of input
    arrays(LIMIT + 1) + " x",                   # also extra data
    "[" * (LIMIT + 1) + "1,]" + "]" * LIMIT,    # also a trailing comma
    "[" * (LIMIT + 1) + "NaN" + "]" * (LIMIT + 1),
])
def test_a_deeper_line_never_reaches_the_parser(low_limit, parser_calls, line):
    assert parse_line(line) == Parsed(error="nesting too deep")
    assert parser_calls == []


def test_one_level_over_the_real_limit_never_reaches_the_parser(parser_calls):
    """Older interpreters refuse 501 levels only far deeper, the newest not at all: the answer is the same on every
    version, and the interpreter's parser never sees the line"""
    assert parse_line(arrays(501)) == Parsed(error="nesting too deep")
    assert parse_line(objects(501)) == Parsed(error="nesting too deep")
    assert parser_calls == []
    assert parse_line(arrays(500)) == Parsed(json.loads(arrays(500)))
    assert parse_line(objects(500)) == Parsed(json.loads(objects(500)))


WITHIN = [
    arrays(LIMIT),
    objects(LIMIT),
    "[" * 10 + objects(10) + "]" * 10,
    "[1, [2, " + arrays(LIMIT - 2) + ", 3], 4]",
    ping(1, {"deep": json.loads(arrays(LIMIT - 2))}),
    "[" + ", ".join([arrays(LIMIT - 1)] * 40) + "]",                     # many brackets, none too deep
    json.dumps({"text": "[" * 500 + "{" * 500}),                         # brackets inside a string do not nest
    json.dumps({"[" * 30: "{" * 30}),                                    # nor inside a key
    json.dumps(["\"" + "[" * 30, "\\", "\\\"[[[[" * 10, "]" * 5]),       # an escaped quote does not end a string
    json.dumps({"text": "\\" * 7 + "\"" + "[{" * 40}),
    json.dumps(json.loads(arrays(LIMIT - 1)) + ["[" * 40]),
    json.dumps([{"k" + str(i): [i, {"v": [i]}]} for i in range(200)]),   # wide, five levels
    "1", '"[[[[[[[[[[[[[[[[[[[[[[[[[[[[[["', "null", "[]", "{}",
]


@pytest.mark.parametrize("line", WITHIN)
def test_a_line_within_the_limit_is_read(low_limit, line):
    assert parse_line(line) == Parsed(json.loads(line))
    assert parse_line(line.encode("utf-8")) == Parsed(json.loads(line))


@pytest.mark.parametrize("line", [
    "[1,]", '{"a" 1}', "[[[[1]]]", "]]]]", "[1] x", "{", '"' + "[" * 40, '"\\' + "[" * 40, '["\\x"]', "NaN",
    "[" * LIMIT + "Infinity" + "]" * LIMIT, '{"id": -Infinity}', "[" * 10 + '"' + "[" * 40,
    "[" * LIMIT + "]" * (LIMIT + 5) + "[" * 3, "]" + "[" * LIMIT + "]" * LIMIT, '"\\"' + "[" * 40 + '"',
    "[" * 10 + "\x01" + "]" * 10, '["a\x01' + "[" * 40 + '"]', "tru", "[1 2]",
])
def test_a_line_within_the_limit_that_is_not_json_gets_the_answer_of_before(low_limit, line):
    assert parse_line(line) == main_answer(line)


def test_a_usual_message_is_settled_without_the_scan(low_limit, monkeypatch):
    """A value cannot nest deeper than the line has opening brackets: a line with at most LIMIT of them is read
    without looking at its structure"""
    def no_scan(*args, **kwargs):
        raise AssertionError("scanned")

    monkeypatch.setattr(mcp_input, "_deepest_nesting", no_scan)
    line = ping(1, {"code": "[" * (LIMIT // 2 - 1) + "{" * (LIMIT // 2 - 1)})   # 18 in the string, LIMIT with the message
    assert line.count("[") + line.count("{") == LIMIT
    assert parse_line(line) == Parsed(json.loads(line))


def test_the_server_answers_a_deeper_line_with_a_parse_error_and_goes_on(low_limit, capsys):
    responses = run_main(capsys, [arrays(LIMIT + 1), objects(LIMIT + 1), arrays(LIMIT), ping(2)])
    assert responses[0] == {"jsonrpc": "2.0", "id": None,
                            "error": {"code": -32700, "message": "Parse error: nesting too deep"}}
    assert responses[1] == responses[0]
    assert isinstance(responses[2], list) and responses[2][0]["error"]["code"] == -32600   # read, not a request
    assert responses[3] == {"jsonrpc": "2.0", "id": 2, "result": {}}


def test_a_request_within_the_limit_is_answered(low_limit, capsys):
    responses = run_main(capsys, [ping(1, {"deep": json.loads(arrays(LIMIT - 2))}),
                                  ping(2, {"deep": json.loads(arrays(LIMIT - 1))})])
    assert responses[0] == {"jsonrpc": "2.0", "id": 1, "result": {}}
    assert responses[1] == {"jsonrpc": "2.0", "id": None,
                            "error": {"code": -32700, "message": "Parse error: nesting too deep"}}


def test_a_recursion_error_of_the_parser_is_still_a_parse_error(monkeypatch):
    """The net under the limit stays"""
    def deep(*args, **kwargs):
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(mcp_input.json, "loads", deep)
    assert parse_line("[1]") == Parsed(error="nesting too deep")


# -- cost: no recursion, time linear in the length of the line (the timing rule: the fastest run through
# tests/_timing.py, ratio at most 8 at four times the input, floor 100 ms) ------------------------------------------


def _safe_write_line(n):
    """A tools/call whose one string holds very many brackets and escapes, the content of a safe_write call"""
    content = ('x = ["a\\"b", {"k": [1, [2, [3]]]}]  # \\[{' + "\n") * n
    return json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": "safe_write", "arguments": {"file_path": "m.py", "content": content}}})


def _wide_line(n):
    """A wide, shallow line of many small arrays"""
    return "[" + ",".join(["[1,[2],{\"a\":[3]}]"] * n) + "]"


def _escaped_quotes_line(n):
    """Many escaped quotes and brackets after one opening quote that never closes"""
    return "[" * (LIMIT + 1) + '"' + '\\"[{' * n


@pytest.mark.parametrize("shape, unit", [(_safe_write_line, 9000), (_wide_line, 40000), (_escaped_quotes_line, 150000)])
def test_the_scan_takes_time_linear_in_the_length_of_the_line(low_limit, shape, unit):
    small, large = shape(unit), shape(unit * 4)
    assert len(large) <= 4 * 1024 * 1024
    took_small, took_large = in_turn(lambda: mcp_input._deepest_nesting(small),
                                     lambda: mcp_input._deepest_nesting(large))
    assert took_large < 8 * max(took_small, 0.1)


def test_the_scan_has_no_recursion():
    """No function of the scan calls itself, so the depth of a line costs no stack"""
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(mcp_input))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in ("_deepest_nesting", "_nests_deeper_than", "parse_line"):
            called = {call.func.id for call in ast.walk(node)
                      if isinstance(call, ast.Call) and isinstance(call.func, ast.Name)}
            assert node.name not in called
