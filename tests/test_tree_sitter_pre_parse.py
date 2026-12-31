"""The per-language pre-parse hook of tree_sitter_parser (design 2.14 item 6): _PRE_PARSE maps a tree-sitter
language to a function over the source bytes, applied before the grammar parses them, in this process and in the
worker process alike (both run parse_in_process). It is empty for every language until the C++ wiring adds cpp.
"""
import pytest

from headrace import tree_sitter_parser


def test_the_hook_is_empty_for_every_language_but_cpp():
    assert set(tree_sitter_parser._PRE_PARSE) <= {"cpp"}


def test_the_hook_rewrites_the_bytes_before_the_parse(monkeypatch):
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.TreeSitterParser()
    if "javascript" not in parser.get_supported_languages():
        pytest.skip("no JavaScript grammar")
    code = "function original() {\n  return 1;\n}\n"
    assert [f["name"] for f in parser.parse_in_process("a.js", code).functions] == ["original"]
    monkeypatch.setitem(tree_sitter_parser._PRE_PARSE, "javascript",
                        lambda source: source.replace(b"original", b"rewritte"))
    assert [f["name"] for f in parser.parse_in_process("a.js", code).functions] == ["rewritte"]
