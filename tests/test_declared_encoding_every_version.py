"""A declared source encoding gets one verdict and one reason on every interpreter version.

Headrace reads the coding declaration itself (PEP 263: the first two lines, the BOM) and does not ask the running
interpreter's tokenize module, whose detect_encoding changed in Python 3.14 (it decodes the declaration line with the
declared codec and lets that codec's own errors out). Every expectation below is a fixed text: the same on 3.10 and
on the newest interpreter.
"""
import sys
import tokenize

import pytest

from headrace import Headrace
from headrace.checkers.base import declared_encoding
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import SafeWriteTool

PREFIX = "cannot parse Python code (current interpreter Python %d.%d): " % sys.version_info[:2]
NOT_TEXT = ["base64", "rot13", "rot_13", "hex", "zlib", "bz2", "quopri", "uu"]
NOT_ASCII = ["utf-16", "utf-16-le", "utf_16_be", "UTF-16", "utf-32", "utf-32-be", "u16", "u32",
             "cp037", "ebcdic-cp-us", "punycode", "undefined"]
REASONS = [(name, f"{name} is not a text encoding") for name in NOT_TEXT] + [
    (name, f"{name} is not ASCII-compatible and cannot be used as the encoding of a Python source file")
    for name in NOT_ASCII]
FORMS = [
    "# coding: {}\nx = 1\n",
    "# -*- coding: {} -*-\nx = 1\n",
    "#!/usr/bin/env python\n# vim: set fileencoding={} :\nx = 1\n",
    "#  a declaration of even or odd length, coding: {}\nx = 1\n",
    "#   a declaration of even or odd length, coding: {}\nx = 1\n",
]


def _parse_errors(result):
    return [(v.line, v.message) for v in result.violations if v.type == "parse_error"]


@pytest.fixture
def guard(tmp_path):
    return Headrace(str(tmp_path))


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("name, reason", REASONS)
def test_new_code_declaring_an_unusable_encoding_gets_one_reason(guard, name, reason, form):
    result = guard.check_new_code("pkg/m.py", form.format(name))
    assert _parse_errors(result) == [(0, PREFIX + "invalid coding declaration: " + reason)]
    assert result.go_ahead is False and result.risk_level == "high"


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("name, reason", REASONS)
def test_a_file_declaring_an_unusable_encoding_gets_one_reason(tmp_path, guard, name, reason, form):
    (tmp_path / "m.py").write_bytes(form.format(name).encode("ascii"))
    result = guard.check_file("m.py")
    assert _parse_errors(result) == [(0, PREFIX + "invalid source file encoding: " + reason)]
    assert result.go_ahead is False and result.risk_level == "high"


@pytest.mark.parametrize("name", ["base64", "undefined", "utf-16"])
def test_the_tools_answer_an_unusable_declaration_with_a_verdict(tmp_path, guard, name):
    code = f"# -*- coding: {name} -*-\nx = 1\n"
    for tool in (PreFlightCheckTool(), CheckNewCodeTool()):
        answer = tool.execute(guard, {"file_path": "pkg/m.py", "code": code})
        assert "error" not in answer
        assert answer["go_ahead"] is False and answer["risk_level"] == "high"
        assert "parse_error" in [v["type"] for v in answer["violations"]]
    written = SafeWriteTool().execute(guard, {"file_path": "pkg/w.py", "content": code})
    assert "error" not in written
    assert (written["success"], written["action"]) == (False, "blocked")
    assert not (tmp_path / "pkg" / "w.py").exists()
    (tmp_path / "m.py").write_bytes(code.encode("ascii"))
    on_disk = CheckFileTool().execute(guard, {"file_path": "m.py"})
    assert "error" not in on_disk and on_disk["go_ahead"] is False


# The declared codec cannot decode a character of its own declaration line: the reason names the content and line 1
@pytest.mark.parametrize("data, reason", [
    (b"# coding: ascii \xc3\xa9\nx = 1\n", "content is not valid ascii (ordinal not in range(128))"),
    (b"# coding: unicode_escape \\x\nx = 1\n", "content is not valid unicodeescape (truncated \\xXX escape)"),
    (b"# coding: utf-7 +\nx = 1\n", "content is not valid utf7 (ill-formed sequence)"),
])
def test_a_declaration_line_its_own_codec_cannot_decode(tmp_path, guard, data, reason):
    expected = [(1, PREFIX + "invalid source file encoding: " + reason)]
    (tmp_path / "m.py").write_bytes(data)
    assert _parse_errors(guard.check_file("m.py")) == expected
    assert _parse_errors(guard.check_new_code("pkg/m.py", data.decode("utf-8"))) == expected


@pytest.mark.parametrize("data", [b"# a\x00b\nx = 1\n", b"# coding: utf-8\n# \x00\nx = 1\n", b"x = 1\ny = 2\n# \x00\n"])
def test_a_null_byte_gets_the_same_reason_wherever_it_stands(tmp_path, guard, data):
    expected = [(0, PREFIX + "source code string cannot contain null bytes")]
    (tmp_path / "m.py").write_bytes(data)
    assert _parse_errors(guard.check_file("m.py")) == expected
    assert _parse_errors(guard.check_new_code("pkg/m.py", data.decode("utf-8"))) == expected


# A line read for the declaration that declares nothing must be UTF-8 (ruling E2), also when the next line declares an
# encoding that could decode it; a byte on the declaration line itself is read with it (ruling E1,
# tests/test_declaration_line_bytes.py)
@pytest.mark.parametrize("data", [
    b"#!/usr/bin/env python \xe9\n# coding: latin-1\nx = 1\n",
    b"# \xe9\n# coding: utf-8\nx = 1\n",
    b"# \xe9\nx = 1\n",
    b"x = 1  # \xe9\n",
])
def test_a_non_utf8_byte_in_the_lines_read_for_the_declaration(tmp_path, guard, data):
    (tmp_path / "m.py").write_bytes(data)
    result = guard.check_file("m.py")
    assert _parse_errors(result) == [
        (0, PREFIX + "invalid source file encoding: invalid or missing encoding declaration")]
    assert result.go_ahead is False


@pytest.mark.parametrize("data, text", [
    (b"# coding: latin-1\nx = '\xe9'\n", "# coding: latin-1\nx = '\u00e9'\n"),
    (b"x = 1\n# coding: latin-1\ny = '\xc3\xa9'\n", "x = 1\n# coding: latin-1\ny = '\u00e9'\n"),
])
def test_a_usable_declaration_decodes_the_file(tmp_path, guard, data, text):
    from headrace.checkers.base import decode_python_source
    assert decode_python_source(data, "m.py") == (text, None)
    (tmp_path / "m.py").write_bytes(data)
    assert _parse_errors(guard.check_file("m.py")) == []


@pytest.mark.parametrize("data, encoding", [
    (b"", "utf-8"),
    (b"x = 1\n", "utf-8"),
    (b"\xef\xbb\xbf", "utf-8-sig"),
    (b"\xef\xbb\xbfx = 1\n", "utf-8-sig"),
    (b"\xef\xbb\xbf# coding: utf-8\n", "utf-8-sig"),
    (b"\xef\xbb\xbf\n# coding: UTF_8\n", "utf-8-sig"),
    (b"# coding: latin-1\n", "iso-8859-1"),
    (b"# coding=Latin_1\n", "iso-8859-1"),
    (b"# -*- coding: ISO-8859-1-unix -*-\n", "iso-8859-1"),
    (b"# coding: utf-8-emacs\n", "utf-8"),
    (b"# coding: utf_8\n", "utf-8"),
    (b"# coding: UTF-16\n", "UTF-16"),
    (b"# coding: cp1252", "cp1252"),
    (b" \t\x0c# vim: set fileencoding=euc-jp :\n", "euc-jp"),
    (b"#!/usr/bin/env python\n# coding: cp1252\n", "cp1252"),
    (b"\n# coding: cp1252\n", "cp1252"),
    (b"\r\n# coding: cp1252\r\n", "cp1252"),
    (b"x = 1\n# coding: cp1252\n", "utf-8"),              # the first line is code: the second is not read
    (b"#\n#\n# coding: cp1252\n", "utf-8"),               # the third line is never read
    (b"# coding : cp1252\n", "utf-8"),                    # a blank before the colon: not a declaration
    (b"# coding: cp1252\n# coding: latin-1\n", "cp1252"),  # the first declaration counts
    (b"# encoding: ascii\n", "ascii"),
    (b"x = '# coding: cp1252'\n", "utf-8"),               # not a comment line
])
def test_the_declared_encoding_of_a_source(data, encoding):
    assert declared_encoding(data) == encoding


@pytest.mark.parametrize("data, message", [
    (b"# coding: nosuchcodec\n", "unknown encoding: nosuchcodec"),
    (b"#\n# coding: nosuchcodec\n", "unknown encoding: nosuchcodec"),
    (b"\xef\xbb\xbf# coding: latin-1\n", "encoding problem: utf-8"),
    (b"\xef\xbb\xbf\n# coding: cp1252\n", "encoding problem: utf-8"),
    (b"# \xe9\n# coding: latin-1\n", "invalid or missing encoding declaration"),
    (b"x = '\xe9'\n", "invalid or missing encoding declaration"),
    (b"\n\xe9 = 1\n", "invalid or missing encoding declaration"),
])
def test_a_declaration_that_cannot_be_read_is_a_syntax_error(data, message):
    with pytest.raises(SyntaxError) as raised:
        declared_encoding(data)
    assert raised.value.msg == message


def test_a_non_utf8_byte_after_the_lines_read_is_left_to_the_decoding():
    assert declared_encoding(b"x = 1\n\xe9 = 2\n") == "utf-8"
    assert declared_encoding(b"#\n#\n\xe9\n") == "utf-8"


def test_the_interpreters_own_tokenize_is_not_asked(tmp_path, guard, monkeypatch):
    """The calls are recorded and passed on (pytest and the warnings module read source lines through tokenize)"""
    real, callers = tokenize.detect_encoding, []

    def recording(readline):
        callers.append(sys._getframe(1).f_globals.get("__name__", ""))
        return real(readline)

    monkeypatch.setattr(tokenize, "detect_encoding", recording)
    code = "# coding: latin-1\nx = 1\n"
    assert _parse_errors(guard.check_new_code("pkg/m.py", code)) == []
    (tmp_path / "m.py").write_bytes(code.encode("ascii"))
    assert _parse_errors(guard.check_file("m.py")) == []
    monkeypatch.undo()
    assert [name for name in callers if name.startswith("headrace")] == []
