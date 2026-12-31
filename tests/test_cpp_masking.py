"""The masking of C++ sources (source_masking.mask_source with "cpp", design 2.2, D4, R9, R34, RB-1).

A lone CR is a line break. A // comment whose line ends in a backslash directly before the line break continues on
the next line (translation phase 2), repeatedly. At a ' the start of the token it stands in decides: a pp-number (a
digit, or . and a digit, followed by letters, digits, ', _ and exponent signs) makes it a digit separator
(1'000'000, 0xFF'FF), anything else (u8, u, U, L included) opens a character literal closed by the next unescaped '
on the line, an unclosed one masked to the line end; the token start is remembered from one separator to the next,
so 1'1'1'... is linear. Raw strings R"delim(...)delim" with up to 16 delimiter characters; an unclosed one masks to
the end of the file. A # that is the first non-blank character of its line opens a directive, ending at the first
line break not preceded by a backslash (block comments inside it are part of it); it is blanked after its name,
except the delimiters of an #include operand ("..." or <...>, one token), and its (start, end) is appended to the
directives list. #if 0 and #if false blank their own group as a comment up to the matching #else, #elif or #endif
(nested conditionals counted); the #else branch is code; an #if 0 left open blanks to the end of the file. Every
rule keeps the length.
"""
import random
import time

import pytest

from headrace.scanner import count_lines
from headrace.source_masking import mask_source
from _timing import fastest as _best


def _mask(code: str, directives=None, comments=None) -> str:
    return mask_source(code, "cpp", comments, directives)


def _visible(masked: str) -> str:
    return "".join(ch for ch in masked if not ch.isspace())


@pytest.mark.parametrize("code,expected", [
    ('int x = 1\'000\'000; int y;', "intx=1'000'000;inty;"),
    ("int x = 0xFF'FF; int y;", "intx=0xFF'FF;inty;"),
    ("int x = 0b1010'1010; int y;", "intx=0b1010'1010;inty;"),
    ("double d = 1'000.5e1'0; int y;", "doubled=1'000.5e1'0;inty;"),
    ("double d = .5'5; int y;", "doubled=.5'5;inty;"),
    ("char c = 'a'; int y;", "charc='';inty;"),
    ("char c = '\\''; int y;", "charc='';inty;"),
    ("char c = u8'{'; int y;", "charc=u8'';inty;"),
    ("wchar_t c = L'x'; int y;", "wchar_tc=L'';inty;"),
    ("char32_t c = U'}'; int y;", "char32_tc=U'';inty;"),
    ("int a1 = f(x1'{'); int y;", "inta1=f(x1'');inty;"),
    ('auto s = R"x(a "b" { // c)x"; int y;', 'autos=R"x()x";inty;'),
    ('auto s = u8R"(})"; int y;', 'autos=u8R"()";inty;'),
    ('auto s = "a\\"b{"; int y;', 'autos="";inty;'),
    ('extern "C" { int f(); }', 'extern""{intf();}'),
    ("auto d = 12_km; [[nodiscard]] int f();", "autod=12_km;[[nodiscard]]intf();"),
])
def test_literals(code, expected):
    assert _visible(_mask(code)) == expected


def test_an_unclosed_char_literal_masks_to_the_line_end():
    assert _mask("char c = '{ int x;\nint y;\n") == "char c = '        \nint y;\n"


def test_a_continued_line_comment_continues_on_the_next_line():
    """Mutant: a // comment ending at the first line break leaves { unmasked"""
    code = "// a comment \\\n{ still a comment \\\r\n} and this\nint after;\n"
    masked = _mask(code)
    assert _visible(masked) == "intafter;"
    assert masked.count("\n") == code.count("\n")


def test_a_lone_cr_is_a_line_break():
    code = "int a; // comment\r{ int b;\r\nint c;"
    masked = _mask(code)
    assert _visible(masked) == "inta;{intb;intc;" and len(masked) == len(code)
    assert count_lines(code) == masked.count("\n") + 1


def test_crlf_and_bom():
    code = "﻿#include <a.h>\r\nint f() { return 0; }\r\n"
    directives = []
    masked = _mask(code, directives)
    assert "int f() { return 0; }" in masked and len(directives) == 1


# ---------- directives ----------

def test_a_directive_is_blanked_after_its_name_with_its_continuation_lines():
    code = '#define M(x) { "a" \\\n  x; } \\\n  more\nint after() {}\n'
    directives = []
    masked = _mask(code, directives)
    assert _visible(masked) == "#defineintafter(){}"
    assert directives == [(0, code.index("\nint after"))]


def test_include_operands_keep_their_delimiters():
    code = '#include "app/widget.h"\n#include <vector>\n#  include <a"b.h> // c\nint x;\n'
    directives = []
    masked = _mask(code, directives)
    lines = masked.split("\n")
    assert lines[0] == '#include "            "' and lines[1] == "#include <      >"
    assert lines[2] == '#  include <     >     ' and lines[3] == "int x;"
    assert [code[a:b] for a, b in directives] == ['#include "app/widget.h"', "#include <vector>",
                                                 '#  include <a"b.h> // c']


def test_a_hash_elsewhere_is_text_and_an_error_directive_with_an_apostrophe_is_closed_at_its_line():
    code = "#error don't do this\nint a = b # c;\nint f() {}\n"
    masked = _mask(code)
    assert masked.split("\n")[1:] == ["int a = b # c;", "int f() {}", ""]


def test_a_directive_after_closed_block_comments_on_its_line():
    """behaviour-A 9: a # preceded only by whitespace and closed block comments starts a directive (a comment is one
    space to the preprocessor, also one spanning lines). Mutant: only whitespace may precede the #"""
    code = ('/* c */ #include "after_comment.h"\n/* license */ /* x */ #define OPEN {\nint a;\n'
            "/* a\n b */ #define B {\nint b; /* c */ # c\n")
    directives = []
    masked = _mask(code, directives)
    assert [code[a:b] for a, b in directives] == ['#include "after_comment.h"', "#define OPEN {",
                                                 "#define B {"]
    assert _visible(masked) == '#include""#defineinta;#defineintb;#c'


def test_a_block_comment_inside_a_directive_continues_it():
    code = "#define X 1 /* a\n { */ + 2\nint f() {}\n"
    comments = []
    masked = _mask(code, comments=comments)
    assert _visible(masked) == "#defineintf(){}"
    assert [code[a:b] for a, b in comments] == ["/* a\n { */"]


def test_comments_inside_directives_are_recorded():
    code = "#define kX 1 // NOLINT\nint y; // NOLINT(readability-*)\n"
    comments = []
    _mask(code, comments=comments)
    assert [code[a:b] for a, b in comments] == ["// NOLINT", "// NOLINT(readability-*)"]


# ---------- #if 0 (D4, R9) ----------

def test_if_0_blanks_its_group_and_keeps_the_else_branch():
    """R9: the #else branch of an #if 0 is ordinary code; mutant: blanking to #endif drops it"""
    code = ("#if 0\nvoid old() { system(cmd); }\n#else\nvoid f() { system(cmd); }\n#endif\n"
            "#if false\n{\n#endif\nint after;\n")
    directives = []
    masked = _mask(code, directives)
    assert "old" not in masked and "void f() { system(cmd); }" in masked and "int after;" in masked
    assert [code[a:b].split()[0] for a, b in directives] == ["#if", "#else", "#endif", "#if", "#endif"]


def test_nested_conditionals_inside_if_0_are_counted():
    code = "#if 0\n#ifdef A\n#else\n{\n#endif\n#elif B\nint b;\n#endif\nint c;\n"
    directives = []
    masked = _mask(code, directives)
    assert _visible(masked) == "#if#elifintb;#endifintc;"
    assert [code[a:b].split()[0] for a, b in directives] == ["#if", "#elif", "#endif"]


def test_if_0_with_a_comment_and_if_00_is_ordinary():
    assert _visible(_mask("#if 0 // off\nint a;\n#endif\n")) == "#if#endif"
    assert _visible(_mask("#if 0 && X\nint a;\n#endif\n")) == "#ifinta;#endif"
    assert _visible(_mask("#if 1\nint a;\n#endif\n")) == "#ifinta;#endif"


def test_if_false_blanks_its_group_as_if_0_does():
    """tdd 11: pinned here as well as in the docs guard. Mutant: only #if 0 is read as dead code"""
    assert _visible(_mask("#if false\nint a;\n#endif\n")) == "#if#endif"
    assert _visible(_mask("#if false // off\nint a;\n#else\nint b;\n#endif\n")) == "#if#elseintb;#endif"


def test_an_open_if_0_blanks_to_the_end_of_the_file():
    code = "int a;\n#if 0\nint b;\nvoid f() {\n"
    masked = _mask(code)
    assert _visible(masked) == "inta;#if" and len(masked) == len(code)


def test_a_directive_like_line_in_a_block_comment_inside_if_0_does_not_end_it():
    code = "#if 0\n/*\n#endif\n*/\nint b;\n#endif\nint c;\n"
    assert _visible(_mask(code)) == "#if#endifintc;"


# ---------- length (RB-1) ----------

@pytest.mark.parametrize("code", [
    'auto s = R"x(never closed\n{\n',
    "#error don't\nint a;\n",
    "#if 0\nint b;\n",
    "int a; // continued \\",
    "int a; // continued \\\r\n",
    "char c = u8'",
    "#define A \\",
    '#include "a.h',
    "#include <a.h",
])
def test_unclosed_constructs_keep_the_length(code):
    assert len(_mask(code)) == len(code)


def test_every_masking_keeps_the_length():
    """A seeded fuzz of 200,000 short inputs made of the characters that change the masking's state"""
    generator = random.Random(11)
    atoms = ['R"x(', ')x"', '//', '\\\n', "'", "u8'", '0x', '#if 0\n', '#else\n', '#endif\n', '#define ', '"', '(',
             '{', '<', '\n', '\r', '1', 'a', ' ', '/*', '*/', '#include ', '\\']
    mismatches = []
    for _ in range(200000):
        code = "".join(generator.choice(atoms) for _ in range(generator.randint(1, 30)))
        if len(_mask(code)) != len(code):
            mismatches.append(code)
    assert mismatches[:5] == []


# ---------- linear time (R34) ----------


LARGE = {
    "raw-16": lambda n: 'auto s = R"0123456789abcdef(x)0123456789abcdef";\n' * (n // 50),
    "raw-open-per-line": lambda n: 'R"(' * (n // 3),
    "raw-never-closed": lambda n: 'R"(' + "x" * n,
    "digit-separators": lambda n: "int x = 1" + "'1" * (n // 2) + ";\n",
    "hex-separators": lambda n: "int x = 0xF" + "'F" * (n // 2) + ";\n",
    "u8-runs": lambda n: "u8'" * (n // 3),
    "continued-comment": lambda n: "// a \\\n" * (n // 7) + "int f() {}\n",
    "if-0-nested-open": lambda n: "#if 0\n" + "#if X\n" * (n // 6),
    "if-0-else-groups": lambda n: "#if 0\nint a;\n#else\nint b;\n#endif\n" * (n // 36),
    "define-continued": lambda n: "#define M \\\n" + "  x \\\n" * (n // 6) + "\n",
    "directive-line": lambda n: "#define M " + "x" * n + "\n",
    "includes": lambda n: '#include "a/b.h"\n' * (n // 17),
    "comments-before-hashes": lambda n: "/**/ " * (n // 10) + "/**/ # " * (n // 14),
}


@pytest.mark.parametrize("kind", sorted(LARGE))
def test_cpp_masking_is_linear(kind):
    """Four times the input takes at most eight times as long, the fastest of five runs each, with the baseline
    counted as at least 100 milliseconds"""
    small, large = _best(_mask, LARGE[kind](1 << 16)), _best(_mask, LARGE[kind](1 << 18))
    assert large < 8 * max(small, 0.1), f"{kind}: 64K took {small:.4f}s, 256K took {large:.4f}s"


def test_a_one_megabyte_directive_line_is_masked():
    code = "#define M " + "x" * (1 << 20) + "\nint f() {}\n"
    start = time.perf_counter()
    assert _mask(code).endswith("\nint f() {}\n")
    assert time.perf_counter() - start < 2.0
