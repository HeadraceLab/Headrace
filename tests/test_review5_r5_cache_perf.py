"""Round 5, A-3 / A-5: scan performance.

- A-3: excluding if TYPE_CHECKING imports no longer costs an extra walk over the whole AST: parsing a file walks the syntax tree only once
  (apart from the small subtrees of the TYPE_CHECKING branches themselves), with results identical item by item to before (in the same order).
- A-5: the implementation that masks comments and strings is faster, with unchanged results.
"""
import ast
import hashlib
import random

import pytest

from headrace.scanner import (
    _parse_c_family, mask_source, parse_go_source, parse_kotlin_source, parse_php_source, parse_python_source,
    parse_rust_source, parse_swift_source,
)

PLAIN = '''import os
from .models import Model
from .. import utils


class Service:
    def run(self):
        import json
        return json.dumps({"a": 1})


def helper(x):
    def inner():
        return x
    return inner
'''

TYPED = '''from __future__ import annotations
import typing
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import Model
    import pandas as pd

if typing.TYPE_CHECKING:
    from .views import View
else:
    from .fallback import View

if not TYPE_CHECKING:
    import runtime_only
else:
    from .stubs import Stub


def build() -> "Model":
    if TYPE_CHECKING:
        from .late import Late
    from .real import real
    return real()
'''


def _count_walked(monkeypatch):
    walked = []
    original = ast.walk

    def counting(node):
        for child in original(node):
            walked.append(child)
            yield child

    monkeypatch.setattr(ast, "walk", counting)
    return walked


def _nodes(source):
    return sum(1 for _ in ast.walk(ast.parse(source)))


def test_python_parse_walks_the_tree_once_without_type_checking(monkeypatch):
    total = _nodes(PLAIN)
    walked = _count_walked(monkeypatch)
    parse_python_source(PLAIN)
    assert len(walked) == total, f"walked {len(walked)} nodes; the syntax tree has only {total} nodes"


def test_python_parse_walks_the_tree_once_with_type_checking(monkeypatch):
    tree = ast.parse(TYPED)
    total = sum(1 for _ in ast.walk(tree))
    branches = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.If):
            for statement in node.body + node.orelse:
                branches += sum(1 for _ in ast.walk(statement))
    walked = _count_walked(monkeypatch)
    parse_python_source(TYPED)
    assert len(walked) <= total + branches, (len(walked), total, branches)
    assert len(walked) < 2 * total


def test_type_checking_semantics_and_order_are_unchanged():
    functions, classes, imports, top_level, function_lines = parse_python_source(TYPED)
    assert imports == ["__future__", "typing", "typing", ".fallback", "runtime_only", ".real"]
    assert functions == ["build"] and classes == [] and top_level == ["build"]
    assert parse_python_source(PLAIN)[2] == ["os", ".models", "..utils", "json"]
    assert parse_python_source(PLAIN)[0] == ["helper", "run", "inner"]  # breadth-first order


@pytest.mark.parametrize("source, expected", [
    ("if TYPE_CHECKING:\n    import a\nimport b\n", ["b"]),
    ("if t.TYPE_CHECKING:\n    import a\nimport b\n", ["b"]),
    ("if TYPE_CHECKING and flag:\n    import a\n", ["a"]),
    ("if flag:\n    pass\nelif TYPE_CHECKING:\n    import a\nelse:\n    import b\n", ["b"]),
    ("def f():\n    if TYPE_CHECKING:\n        import a\n    import b\n", ["b"]),
    ("if TYPE_CHECKING:\n    def f():\n        import a\n    class Klass:\n        import b\nimport c\n", ["c"]),
    ("TYPE_CHECKING = False\nimport a\n", ["a"]),
    ("x = 'TYPE_CHECKING'\nif x:\n    import a\n", ["a"]),
])
def test_type_checking_variants(source, expected):
    assert parse_python_source(source)[2] == expected


# ---------- A-5: faster masking of comments and strings, with byte-for-byte identical results ----------
# The corpus is random concatenations (fixed seed) of edge-case comment and literal forms in each language; the digests come from the output before the speed-up (the implementation verified in the round-4 re-review).

FRAGMENTS = [
    '// line comment "q" \'x\'\n', '/* block "x" */', '/* nested /* inner */ still */', '"str \\" esc"', "'c'",
    "'\\''", "`raw\nmulti`", 'r#"raw "quoted" "#', 'b"bytes"', 'br"x"', 'R"d(raw ) " )d"', 'u8R"(x)"',
    "1'000'000", '@"verb ""q"" "', '$"interp {x}"', '$@"v"', '"""triple " """', '""""quad""""',
    '#"swift "raw""#', '#"""multi\n"""#', "<<<EOT\nheredoc 'x'\nEOT;\n", "<<<'NOW'\nnowdoc\nNOW;\n",
    "# hash comment\n", "#[Attr]", "?> html <?php ", "<?php ", '"unclosed\n', "'unclosed\n", "/* unclosed", "'a",
    "'static", "fn f() {}\n", "func g() {}\n", "class K {}\n", 'import "x"\n', "use a::b;\n", '#include "h.h"\n',
    "x = 1;\n", "\\", "\n", "  ", "\t", "\r\n", "{", "}", "(", ")", ";", "fun h() {}\n", "public void m() {}\n",
    "namespace N {\n", "struct S;\n", "\\(foo(\"x\"))", '"${map["key"]}"', "'\"'", "/** doc */", "///doc\n",
    "#!shebang\n", "'\\x41'", "'\\u{1F600}'", "\"\\\\\"", "\"a\\\nb\"", "r\"plain\"", "<<< EOT\nx\n  EOT\n",
    "function p() {}\n", "type T struct{}\n", "func (r *R) M() {}\n", 'import (\n\t"a"\n)\n',
    "use App\\Models\\User;\n", "import Foundation\n", "import java.util.List;\n", "using System.Text;\n",
]
LANGUAGES = ["rust", "go", "java", "swift", "kotlin", "csharp", "cpp", "php"]
PARSERS = {
    "rust": parse_rust_source, "go": parse_go_source, "swift": parse_swift_source, "kotlin": parse_kotlin_source,
    "php": parse_php_source, "java": lambda c: _parse_c_family(c, "java"),
    "csharp": lambda c: _parse_c_family(c, "csharp"), "cpp": lambda c: _parse_c_family(c, "cpp"),
}


def _corpus(seed=20261022, count=300):
    rng = random.Random(seed)
    return ["".join(rng.choice(FRAGMENTS) for _ in range(rng.randint(1, 14))) for _ in range(count)]


def _digest(parts):
    h = hashlib.sha256()
    for part in parts:
        h.update(repr(part).encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:16]


GOLDEN = {
    # language: (digest of the masked output, digest of the parse result)
    # Rust symbols come from rust_symbols since the Rust milestone (imports keep ::, associated types and items in
    # skipped bodies are no classes, use statements need their ;): the parse results changed, the masked output did not
    "rust": ("011100147b5eab5a", "05f88fc8598cd701"),
    # Go struct and interface types are the package-level ones since the real-repository follow-ups (a type keyword
    # at the start of a line, by the gofmt layout): the parse results of the 21 corpus entries whose type T struct{}
    # follows other text on its line or is indented changed, the masked output did not
    "go": ("b1cbf17d393b6e69", "f9a18665e90b6a5c"),
    "java": ("e50515c74882acc0", "8723d229576f2543"),
    # Swift masking follows interpolation holes (kept as code, the text around them blanked), reads extended regex
    # literals #/.../# and a lone CR as a line break since the Swift milestone: the masked output of the corpus
    # entries holding \( changed, the parse results did not. The names come from swift_symbols since then (imports with
    # the testable:, exported: and declaration prefixes, typealias among the types, init, deinit and subscript among
    # the functions, heads only at a statement start): the parse results changed
    "swift": ("be474d71f885d9fc", "0c71da91b1786846"),
    # Kotlin masking follows string templates since the JVM milestone (a string nested in ${...} stays masked): the
    # masked output of the 23 corpus entries holding "${" changed, the parse results did not. An import after a
    # semicolon on the same line is recorded since then too: the parse results of the 2 corpus entries holding
    # ";import" changed
    # The code of a template is code since answer 5 of 2026-12-12 (1876d2b4dbcecb25 before): the masked output of the
    # entries holding a template changed, the parse results did not
    # Kotlin's imports are read in the file's header alone since N-49 (2560532159f6e864 before): the parse results of
    # the 5 corpus entries with an import line after a declaration (fun h() {} first) changed, the masked output did not
    "kotlin": ("3fdc238f7b0ec5cd", "1ba05f2b56065da1"),
    # C# masking follows interpolation holes, blanks preprocessor directives after their name and reads a lone CR as
    # a line break since the C# milestone: the masked output of the corpus entries holding a # at the start of a
    # line, an interpolated string or a lone CR changed, and the parse results with them
    # The code of a hole is code since answer 5 of 2026-12-12 (31a428833c3734f7, 51dc5567658aca22 before): the masked
    # output of the entries holding an interpolated string changed, and the parse result of one (its hole's braces
    # now count in a soup that is no C#: `($"interp {x}"fn f() {}` gives the function f)
    "csharp": ("aed98eac35fe69b3", "a61eda0fc770be5e"),
    # C++ masking reads directives (blanked after their name, #include operands keeping their delimiters, #if 0
    # groups blanked), continued // comments, a lone CR as a line break and digit separators by the pp-number they
    # stand in since the C++ milestone: the masked output of the corpus entries holding a # at the start of a line
    # or a lone CR changed, the parse results (the c_family walker's names) did not. A # after closed block comments
    # on its line starts a directive since the C++ rework (behaviour-A 9): the masked output of the 4 corpus entries
    # holding such a # changed, the parse results did not
    "cpp": ("d709ba65cd7befb1", "406a0f27dd7aea9f"),
    # PHP masking reads a file without an open tag as a template since the PHP milestone (all of it masked), follows
    # {$...} interpolations and reads a lone CR as a line break: the masked output of the 231 corpus entries without
    # an open tag and of the 3 holding an interpolation with a quote changed, and the parse results with them. The
    # PHP symbols come from php_symbols since then too (imports keep \, the kind of use function and use const as a
    # prefix, includes relative to the file, no trait use): the parse results changed again, the masked output did not
    # The code of an interpolation is code since answer 5 of 2026-12-12 (69c6490b72c27e11 before): the masked output
    # changed, the parse results did not
    "php": ("515d1678977a5ec0", "110940f69b8b1df2"),
}


@pytest.mark.parametrize("language", LANGUAGES)
def test_mask_source_keeps_length_and_line_breaks(language):
    for code in _corpus():
        masked = mask_source(code, language)
        assert len(masked) == len(code)
        assert [i for i, ch in enumerate(masked) if ch == "\n"] == [i for i, ch in enumerate(code) if ch == "\n"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_mask_and_parse_results_are_unchanged(language):
    corpus = _corpus()
    masked = _digest(mask_source(code, language) for code in corpus)
    parsed = _digest(PARSERS[language](code) for code in corpus)
    assert (masked, parsed) == GOLDEN[language]


@pytest.mark.parametrize("keyword", ["fn", "use", "extern", "func", "type", "import", "fun", "function"])
def test_literal_first_keyword_pattern_is_equivalent_to_word_boundary(keyword):
    import re
    from headrace.scanner import _word
    texts = [f"{keyword} x", f"x{keyword} y", f"_{keyword} y", f"é{keyword} y", f"1{keyword} y", f"${keyword} y",
             f"\n{keyword}\n", f".{keyword}(", f"{keyword}{keyword} {keyword}", f"a {keyword}", f"·{keyword} z",
             f"{keyword}_x {keyword}9 {keyword}"]
    for tail in (r"\s+(\w+)", r"\b", r"\s*\("):
        boundary = re.compile(r"\b" + keyword + tail)
        literal_first = re.compile(_word(keyword) + tail)
        for text in texts:
            for pos in range(len(text)):
                assert [m.span() for m in boundary.finditer(text, pos)] == \
                    [m.span() for m in literal_first.finditer(text, pos)], (text, pos, tail)
