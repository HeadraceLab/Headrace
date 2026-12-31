"""Scanner per-file entries (review round 2, W4-3, W4-5, W4-6, W4-9).

- Files that cannot be read or parsed are still listed, with parse_error, instead of being silently dropped; files
  with a BOM parse normally;
- line count = len(content.splitlines());
- files entries carry top_level_functions and function_lines;
- Python relative imports keep their leading dots.
"""
import os
import sys

import pytest

from headrace.scanner import ProjectScanner

SRC = "from src.repositories.repo import load\n\ndef BadName():\n    return load()\n"


def _scan(root, language="python", use_tree_sitter=None):
    scanner = ProjectScanner(root, language, gitignore=None)
    if use_tree_sitter is not None:
        scanner._use_tree_sitter = use_tree_sitter and scanner._use_tree_sitter
    return scanner.scan()


def _entries(result):
    return {f["path"]: f for f in result["files"]}


# ---------- W4-3: encoding and parse failures ----------

def test_bom_crlf_and_latin1_files_are_parsed(tmp_path):
    views = tmp_path / "views"
    views.mkdir()
    (views / "bom.py").write_bytes(b"\xef\xbb\xbf" + SRC.encode("utf-8"))
    (views / "crlf.py").write_bytes(SRC.replace("\n", "\r\n").encode("utf-8"))
    (views / "latin1.py").write_bytes(("# -*- coding: latin-1 -*-\n# caf\xe9\n" + SRC).encode("latin-1"))
    result = _scan(tmp_path)
    entries = _entries(result)
    for name in ("bom.py", "crlf.py", "latin1.py"):
        path = "views/" + name
        assert entries[path]["functions"] == ["BadName"], path
        assert "parse_error" not in entries[path], path
        assert result["imports"][path] == ["src.repositories.repo"], path
    assert entries["views/bom.py"]["lines"] == 4
    assert entries["views/crlf.py"]["lines"] == 4


UNPARSEABLE = {
    "binary.py": b"\x00\x01\x02" * 100,
    "utf16.py": SRC.encode("utf-16"),
    "nul_byte.py": b"x = 1\x00\ndef f():\n    return 1\n",
    "syntax.py": b"def BadName():\n    return 1\ndef broken(:\n    pass\n",
    "too_deep.py": ("x = " + "+".join(["1"] * 100000) + "\n").encode("ascii"),
    "parens.py": ("x = " + "(" * 300 + "1" + ")" * 300 + "\n").encode("ascii"),
}


@pytest.mark.parametrize("name", sorted(UNPARSEABLE))
def test_unparseable_python_file_is_listed_with_parse_error(tmp_path, name):
    payload = UNPARSEABLE[name]
    (tmp_path / "ok.py").write_text("def fine():\n    return 1\n", encoding="utf-8")
    (tmp_path / name).write_bytes(payload)
    result = _scan(tmp_path)
    entries = _entries(result)
    assert set(entries) == {"ok.py", name}
    assert "parse_error" not in entries["ok.py"]
    if name == "too_deep.py" and sys.version_info < (3, 11):
        # The 3.10 parser handles this long expression, so no error is also a correct result
        return
    error = entries[name].get("parse_error")
    assert isinstance(error, str) and error, entries[name]
    assert entries[name]["functions"] == [] and entries[name]["classes"] == []
    assert result["imports"][name] == []
    assert "fine" in result["functions"]


@pytest.mark.skipif(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="needs a non-root environment where read permission can be revoked")
def test_unreadable_file_is_listed_with_parse_error(tmp_path):
    target = tmp_path / "secret.py"
    target.write_text("def hidden():\n    return 1\n", encoding="utf-8")
    target.chmod(0)
    try:
        entries = _entries(_scan(tmp_path))
    finally:
        target.chmod(0o644)
    assert "secret.py" in entries
    assert "PermissionError" in entries["secret.py"].get("parse_error", "")


def test_parse_errors_are_logged(tmp_path, caplog):
    import logging
    (tmp_path / "broken.py").write_text("def broken(:\n    pass\n", encoding="utf-8")
    logger = logging.getLogger("headrace")
    logger.addHandler(caplog.handler)
    caplog.handler.setLevel(logging.DEBUG)
    try:
        _scan(tmp_path)
    finally:
        logger.removeHandler(caplog.handler)
    assert any("broken.py" in r.getMessage() for r in caplog.records)


def test_vanished_file_is_not_listed(tmp_path, monkeypatch):
    """A file deleted after the walk but before the read is not listed (it no longer exists)."""
    (tmp_path / "a.py").write_text("def a():\n    return 1\n", encoding="utf-8")
    (tmp_path / "gone.py").write_text("def gone():\n    return 1\n", encoding="utf-8")
    scanner = ProjectScanner(tmp_path, "python", gitignore=None)
    original = scanner._parse_file

    def parse_after_delete(file_path, rel_path):
        if rel_path == "gone.py" and file_path.exists():
            file_path.unlink()
        return original(file_path, rel_path)

    monkeypatch.setattr(scanner, "_parse_file", parse_after_delete)
    result = scanner.scan()
    assert [f["path"] for f in result["files"]] == ["a.py"]
    assert "gone" not in result["functions"]


# ---------- W4-9: line counts ----------

@pytest.mark.parametrize("content,expected", [
    ("".join(f"x{i} = {i}\n" for i in range(500)), 500),
    ("", 0),
    ("x = 1", 1),
    ("x = 1\n\n", 2),
    ("a = 1\r\nb = 2\r\n", 2),
], ids=["500_lines", "empty", "no_trailing_newline", "blank_last_line", "crlf"])
def test_line_count_is_splitlines(tmp_path, content, expected):
    (tmp_path / "m.py").write_bytes(content.encode("utf-8"))
    assert _scan(tmp_path)["files"][0]["lines"] == expected


# ---------- W4-5: top_level_functions and function_lines ----------

PY_MODULE = '''\
import os


def top():
    def inner():
        return 1
    return inner


async def atop():
    return 2


class Service:
    def method(self):
        return 3

    async def amethod(self):
        return 4


if os.name == "nt":
    def platform_helper():
        return 5
else:
    def platform_helper():
        return 6
'''


def test_python_entry_has_top_level_functions_and_function_lines(tmp_path):
    (tmp_path / "mod.py").write_text(PY_MODULE, encoding="utf-8")
    entry = _scan(tmp_path)["files"][0]
    assert entry["top_level_functions"] == ["top", "atop", "platform_helper", "platform_helper"]
    assert set(entry["functions"]) == {"top", "inner", "atop", "method", "amethod", "platform_helper"}
    assert entry["classes"] == ["Service"]
    assert entry["function_lines"] == {"top": 4, "inner": 2, "atop": 2, "method": 2, "amethod": 2,
                                       "platform_helper": 2}


def test_regex_language_entry_has_same_keys(tmp_path, fake_language):
    # A language without a recognizer of its own (the .zig stand-in of tests/conftest.py since every language value
    # has one: Rust, Swift and C++ entries carry their own fields)
    (tmp_path / "lib.zig").write_text("fn alpha() void {}\n", encoding="utf-8")
    entry = _scan(tmp_path, fake_language, use_tree_sitter=False)["files"][0]
    assert entry["functions"] == [] and entry["top_level_functions"] == entry["functions"]
    assert entry["function_lines"] == {}  # 0 would mean unknown
    assert entry["nested_functions"] == {}  # functions of other languages are leaves
    assert entry["own_function_lines"] == {}
    assert entry["language"] == fake_language
    assert set(entry) == {"path", "language", "lines", "functions", "classes", "top_level_functions", "function_lines",
                          "nested_functions", "own_function_lines"}


def test_python_entry_has_exactly_the_contract_keys(tmp_path):
    (tmp_path / "a.py").write_text("def a():\n    return 1\n", encoding="utf-8")
    entry = _scan(tmp_path)["files"][0]
    assert entry["language"] == "python"
    assert set(entry) == {"path", "language", "lines", "functions", "classes", "top_level_functions", "function_lines",
                          "nested_functions", "own_function_lines"}


# ---------- W4-6: relative imports keep their dots ----------

def test_python_relative_imports_keep_leading_dots(tmp_path):
    pkg = tmp_path / "shop"
    pkg.mkdir()
    (pkg / "views.py").write_text(
        "import logging\n"
        "import os.path, json as j\n"
        "from .models import Order\n"
        "from . import utils\n"
        "from . import a, b\n"
        "from .. import helpers\n"
        "from ..core.db import connect\n"
        "from . import *\n"
        "from pkg import name\n"
        "from pkg.sub import other as alias\n", encoding="utf-8")
    for name in ("shop/utils.py", "shop/a.py", "helpers.py"):
        (tmp_path / name).write_text("", encoding="utf-8")
    imports = _scan(tmp_path)["imports"]["shop/views.py"]
    # b is no module of the project: the package itself (.)
    assert imports == ["logging", "os.path", "json", ".models", ".utils", ".a", ".", "..helpers",
                       "..core.db", ".", "pkg", "pkg.sub"]
