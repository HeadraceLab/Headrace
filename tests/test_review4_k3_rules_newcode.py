"""Round 4, K3 (round-3 leftovers):

- when check_file fails to read a file, the message carries only the project-relative path and the cause (strerror), not the absolute path;
- check_new_code checks the coding declaration by simulating how safe_write stores the file: the code is written as UTF-8, and the interpreter reads it back in the declared encoding.
  When the body cannot be decoded in the declared encoding (for example, an ascii declaration with a non-ASCII body), it reports parse_error; the result matches the interpreter reading the stored file,
  and also matches check_file after the write.
"""
import ast
import errno
import os
import sys

import pytest

from headrace import Headrace
from headrace.enforcement import EnforcementLayer


def _parse_errors(result):
    return [v for v in result.violations if v.type == "parse_error"]


# ---------- Message when check_file fails to read a file ----------

def test_read_failure_message_has_no_absolute_path(tmp_path, monkeypatch):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("x = 1\n", encoding="utf-8")
    guard = Headrace(str(tmp_path), language="python")
    absolute = str(tmp_path / "pkg" / "a.py")

    real = os.open

    def broken(path, *args, **kwargs):  # the open of the one reader of repository files (line R-C)
        if os.path.basename(os.fspath(path)) == "a.py":
            raise OSError(errno.EIO, "Input/output error", absolute)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", broken)
    result = guard.check_file("pkg/a.py")
    texts = [result.summary] + [v.message for v in result.violations]
    assert not result.go_ahead
    assert all(str(tmp_path) not in text for text in texts), texts
    assert all("Errno" not in text for text in texts), texts
    assert "pkg/a.py" in result.violations[0].message
    assert "Input/output error" in result.violations[0].message


@pytest.mark.skipif(sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="requires POSIX permission bits and a non-root user")
def test_unreadable_directory_message_is_relative(tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    (locked / "a.py").write_text("x = 1\n", encoding="utf-8")
    guard = Headrace(str(tmp_path), language="python")
    locked.chmod(0)
    try:
        results = [guard.check_file("locked/a.py"), guard.check_file("locked/zz/q.py")]
    finally:
        locked.chmod(0o755)
    for result in results:
        texts = [result.summary] + [v.message for v in result.violations]
        assert not result.go_ahead
        assert all(str(tmp_path) not in text for text in texts), texts
        assert any("locked/" in text for text in texts)


# ---------- check_new_code: check the coding declaration the way the interpreter reads a file stored as UTF-8 ----------

ENCODINGS = ["ascii", "utf-7", "hz", "latin-1", "cp1252", "shift_jis", "euc-jp", "gbk", "big5", "koi8-r",
             "utf-8", "mac-roman", "iso-8859-5", "cp437"]
BODIES = [
    'x = 1\n',
    'x = "é"\n',
    'x = "a+b"\n',
    'x = "~{ok~}"\n',
    # CJK fixture: bodies with CJK identifiers, strings and comments; whether each declared encoding accepts their UTF-8 bytes must match the interpreter
    '变量 = 1\n',
    's = "日本語"\n',
    '# 注释\ny = 2\n',
    'z = "naïve"  # ünïcode\n',
]


def _interpreter_accepts(code: str) -> bool:
    """What the interpreter concludes when reading what safe_write stored (UTF-8 bytes): ast.parse decodes bytes per PEP 263"""
    try:
        ast.parse(code.encode("utf-8"))
    except (SyntaxError, ValueError, UnicodeError, LookupError):
        return False
    return True


@pytest.fixture(scope="module")
def guard(tmp_path_factory):
    return Headrace(str(tmp_path_factory.mktemp("newcode")), language="python")


@pytest.mark.parametrize("encoding", ENCODINGS)
@pytest.mark.parametrize("body", BODIES)
def test_new_code_matches_interpreter(guard, encoding, body):
    code = f"# -*- coding: {encoding} -*-\n" + body
    result = guard.check_new_code("pkg/mod.py", code)
    assert (not _parse_errors(result)) == _interpreter_accepts(code), (encoding, body, result.summary)


@pytest.mark.parametrize("code", [
    "# coding: ascii\nx = 'é'\n",
    # CJK fixture: a CJK string under an ascii declaration, after a shebang line
    "#!/usr/bin/env python\n# coding: ascii\nname = '名字'\n",
    "# vim: set fileencoding=ascii :\nx = 'ü'\n",
])
def test_body_not_in_declared_encoding_is_parse_error(guard, code):
    result = guard.check_new_code("pkg/mod.py", code)
    errors = _parse_errors(result)
    assert errors and not result.go_ahead, result.summary
    assert errors[0].line == code.count("\n", 0, code.index(next(c for c in code if ord(c) > 127))) + 1


def test_cookie_on_third_line_is_ignored(guard):
    code = "# a\n# b\n# coding: ascii\nx = 'é'\n"
    assert _interpreter_accepts(code)
    assert not _parse_errors(guard.check_new_code("pkg/mod.py", code))


def test_checks_run_on_text_the_interpreter_sees(guard):
    """With a latin-1 declaration, a Chinese identifier written as UTF-8 is read by the interpreter as other characters: the interpreter's result is authoritative"""
    # CJK fixture: a CJK identifier stored as UTF-8 under a latin-1 declaration
    code = "# coding: latin-1\n变量 = 1\n"
    assert not _interpreter_accepts(code)
    assert _parse_errors(guard.check_new_code("pkg/mod.py", code))


@pytest.mark.parametrize("code", ["# coding: ascii\nx = 'é'\n", "# coding: utf-7\nx = '+AGE-'\ny = 'a+b'\n"])
def test_safe_write_refuses_code_the_interpreter_cannot_read(tmp_path, code):
    target = tmp_path / "pkg" / "mod.py"
    layer = EnforcementLayer(str(tmp_path), guard=Headrace(str(tmp_path), language="python"))
    result = layer.safe_write("pkg/mod.py", code)
    if _interpreter_accepts(code):
        assert result["action"] == "written"
    else:
        assert result["action"] == "blocked", result
        assert not target.exists()


@pytest.mark.parametrize("encoding", ["ascii", "utf-7", "latin-1", "gbk"])
@pytest.mark.parametrize("body", BODIES[:6])
def test_new_code_agrees_with_check_file_after_write(tmp_path, encoding, body):
    code = f"# coding: {encoding}\n" + body
    guard = Headrace(str(tmp_path), language="python")
    before = bool(_parse_errors(guard.check_new_code("mod.py", code)))
    (tmp_path / "mod.py").write_bytes(code.encode("utf-8"))
    after = bool(_parse_errors(guard.check_file("mod.py")))
    assert before == after, (encoding, body)


def test_code_without_cookie_is_unchanged(guard):
    code = "def f():\n    return 'é'\n"
    result = guard.check_new_code("pkg/mod.py", code)
    assert not _parse_errors(result)
