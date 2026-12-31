"""Round-3 leftover fix R3R-2: when the coding declaration names a non-text encoding (base64, rot13, etc.), the utf-16/utf-32 family, EBCDIC, or another
encoding incompatible with ASCII, the interpreter cannot compile the file as source: both check_new_code and check_file report parse_error,
and for every encoding the interpreter knows, both agree with compile() (no more exceptions)."""
import codecs
import encodings
import encodings.aliases
import pkgutil

import pytest

from headrace import Headrace
from headrace.tools.check_tools import PreFlightCheckTool


def _codec_names():
    names = set(encodings.aliases.aliases) | set(encodings.aliases.aliases.values())
    names |= {m.name for m in pkgutil.iter_modules(encodings.__path__)} - {"aliases"}
    found = []
    for name in sorted(names):
        try:
            codecs.lookup(name)
        except LookupError:
            continue  # encodings that exist only on some platforms (mbcs, oem, etc.)
        found.append(name)
    return found


ALL_CODECS = _codec_names()
UNUSABLE = ["base64", "rot13", "rot_13", "hex", "zlib", "bz2", "quopri", "uu",
            "utf-16", "utf-16-le", "utf_16_be", "UTF-16", "utf-32", "utf-32-be", "u16", "u32",
            "cp037", "ebcdic-cp-us", "punycode", "undefined"]
USABLE = ["latin-1", "utf-8", "utf-8-sig", "cp1252", "ascii", "euc-jp", "utf-7", "unicode_escape", "idna"]
FORMS = [
    "# coding: {}\nx = 1\n",
    "# -*- coding: {} -*-\nx = 1\n",
    "#!/usr/bin/env python\n# vim: set fileencoding={} :\nx = 1\n",
    "# this module has decoding: {} inside\nx = 1\n",
]


def _compiles(data: bytes) -> bool:
    try:
        compile(data, "probe.py", "exec")
    except (SyntaxError, ValueError):
        return False
    return True


def _has_parse_error(result) -> bool:
    return "parse_error" in [v.type for v in result.violations]


@pytest.fixture
def checker(tmp_path):
    return Headrace(str(tmp_path))._checker


def test_the_codec_list_is_not_trivial():
    assert len(ALL_CODECS) > 100
    assert all(name in ALL_CODECS for name in ("base64", "utf_16", "cp037", "latin_1", "punycode", "undefined"))


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("cookie", UNUSABLE)
def test_new_code_with_an_unusable_declared_encoding_is_blocked(tmp_path, cookie, form):
    code = form.format(cookie)
    assert not _compiles(code.encode("utf-8"))
    result = Headrace(str(tmp_path)).check_new_code("pkg/m.py", code)
    error = next(v for v in result.violations if v.type == "parse_error")
    assert error.severity == "error" and error.file == "pkg/m.py"
    assert result.go_ahead is False and result.risk_level == "high"


@pytest.mark.parametrize("cookie", UNUSABLE)
def test_check_file_blocks_an_unusable_declared_encoding_without_raising(tmp_path, cookie):
    (tmp_path / "m.py").write_bytes(f"# coding: {cookie}\nx = 1\n".encode("ascii"))
    result = Headrace(str(tmp_path)).check_file("m.py")
    assert _has_parse_error(result)
    assert result.go_ahead is False


@pytest.mark.parametrize("cookie", USABLE)
def test_usable_declared_encodings_still_pass(tmp_path, cookie):
    code = f"# -*- coding: {cookie} -*-\nx = 1\n"
    assert _compiles(code.encode("ascii"))
    guard = Headrace(str(tmp_path))
    assert not _has_parse_error(guard.check_new_code("pkg/m.py", code))
    (tmp_path / "m.py").write_bytes(code.encode("ascii"))
    assert not _has_parse_error(guard.check_file("m.py"))


def test_pre_flight_check_blocks_a_base64_cookie(tmp_path):
    guard = Headrace(str(tmp_path))
    result = PreFlightCheckTool().execute_tool(guard, {"file_path": "pkg/m.py",
                                                       "code": "# -*- coding: base64 -*-\nx = 1\n"})
    assert result["go_ahead"] is False
    assert "parse_error" in [v["type"] for v in result["violations"]]


def test_check_new_code_agrees_with_the_interpreter_for_every_codec(checker):
    mismatches = []
    for name in ALL_CODECS:
        code = f"# coding: {name}\nx = 1\n"
        expected = _compiles(code.encode("ascii"))
        if _has_parse_error(checker.check_new_code("pkg/m.py", code, {})) == expected:
            mismatches.append((name, expected))
    assert mismatches == []


def test_check_file_agrees_with_the_interpreter_for_every_codec(tmp_path, checker):
    """The file written as ASCII, and written in the declared encoding itself (for encodings whose output differs from ASCII)"""
    mismatches = []
    target = tmp_path / "m.py"
    for name in ALL_CODECS:
        text = f"# coding: {name}\nx = 1\n"
        variants = [text.encode("ascii")]
        try:
            encoded = text.encode(name)
        except Exception:
            encoded = None
        if isinstance(encoded, bytes) and encoded != variants[0]:
            variants.append(encoded)
        for data in variants:
            target.write_bytes(data)
            expected = _compiles(data)
            if _has_parse_error(checker.check_file("m.py", {})) == expected:
                mismatches.append((name, data[:24], expected))
    assert mismatches == []


_STRICT_CODEC = "lag_r3_strict_ascii"


def _strict_decode(data, errors="strict"):
    data = bytes(data)
    if any(b > 127 for b in data):
        raise UnicodeError("ASCII only")  # not a UnicodeDecodeError
    return data.decode("ascii"), len(data)


def _search(name):
    if name.replace("-", "_") == _STRICT_CODEC:
        return codecs.CodecInfo(name=_STRICT_CODEC, encode=codecs.lookup("ascii").encode, decode=_strict_decode)
    return None


codecs.register(_search)  # recognizes only this dedicated name; no effect on other encodings


@pytest.mark.parametrize("body, ok", [(b"x = 1\n", True), (b"x = '\xc3\xa9'\n", False)])
def test_a_codec_raising_a_plain_unicode_error_is_a_parse_error(tmp_path, body, ok):
    data = f"# coding: {_STRICT_CODEC}\n".encode("ascii") + body
    assert _compiles(data) is ok
    (tmp_path / "m.py").write_bytes(data)
    result = Headrace(str(tmp_path)).check_file("m.py")
    assert _has_parse_error(result) is (not ok)
    assert result.go_ahead is ok
