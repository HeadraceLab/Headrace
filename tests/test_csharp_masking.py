"""The masking of C# sources (source_masking.mask_source with "csharp").

A lone CR is a line break, as in Java, Kotlin, Rust and PHP, so a // comment ends there and the masked text numbers
lines as count_lines does. Interpolation holes are followed in $"...", $@"...", @$"..." and raw $$"...". strings
(three quotes; a hole opens with as many braces as the string has $ signs; {{ and }} are escaped braces in a $"..."
string, and a run of fewer braces than $ signs is text in a raw string): the strings, character literals, comments
and braces inside a hole, a format clause after : and an alignment after , are read, so a quote or brace inside a
hole neither closes the hole nor the string, and the whole literal is blanked between its quotes. A raw string closes
with as many quotes as it opened with, so three quotes inside a four-quote raw string are text. Preprocessor
directives (a # with only whitespace
before it on its line) are blanked after the directive name (#region text, #pragma ..., #if DEBUG, #error, #warning,
#line, #nullable, #define); the code of every #if branch stays; and the directive lines are appended as (start, end)
offsets to the directives list when one is given, so csharp_symbols reads the #pragma warning lines for suppressions.
"""

import pytest

from headrace.scanner import count_lines
from headrace.source_masking import mask_source
from _timing import fastest as _best


def _mask(code: str) -> str:
    return mask_source(code, "csharp")


def _blank(code: str) -> str:
    """code with every character but the line breaks replaced by a space: what a literal body masks to"""
    return "".join(ch if ch in "\r\n" else " " for ch in code)


# ---------- lone CR ----------

def test_a_lone_cr_is_a_line_break():
    code = "class A {}\r// x\rclass B { void M() {} }\r"
    masked = _mask(code)
    assert masked == "class A {}\n    \nclass B { void M() {} }\n"
    assert masked.count("\n") == count_lines(code) == 3


def test_crlf_is_kept():
    # The \r of a line that ends a comment is blanked with the comment (as for every language); the offsets stay
    code = "class A {}\r\n// x\r\nclass B {}\r\n"
    assert _mask(code) == "class A {}\r\n     \nclass B {}\r\n"


# ---------- interpolation holes ----------

# The masked text of each literal: the string's text, its escaped braces, a format clause and the strings, comments
# and character literals inside a hole are blanked; the code of a hole stays with one { and one } (its alignment
# included), so where the string ends is where it ended before (answer 5 of 2026-12-12: before, the whole body
# was blanked, holes included)
@pytest.mark.parametrize("literal, masked", [
    ('$"{(x ? "}" : "{")}"',
     '$"{(x ? " " : " ")}"'),
    ('$"{x:N2} and {y,10} and {z,-5:D}"',
     '$"{x   }     {y,10}     {z,-5  }"'),
    ('$"{$"{x}"} nested"',
     '$"{$"{x}"}       "'),
    ('$"{\'{\'} and {\'}\'}"',
     '$"{\' \'}     {\' \'}"'),
    ('$"{new { a = 1 }.a}"',
     '$"{new { a = 1 }.a}"'),
    ('$"{xs.Select(x => { return x; })}"',
     '$"{xs.Select(x => { return x; })}"'),
    ('$"{(a ? b : c)} {global::System.Math.PI}"',
     '$"{(a ? b : c)} {global::System.Math.PI}"'),
    ('$"{x /* } */} {y // }\n}"',
     '$"{x        } {y     \n}"'),
    ('$"{{literal}} {x}"',
     '$"            {x}"'),
    ('$@"{x} ""quoted"" {y}"',
     '$@"{x}            {y}"'),
    ('@$"{x} ""quoted"" {y}"',
     '@$"{x}            {y}"'),
    ('$@"{"\\n"} spans\nlines"',
     '$@"{"  "}      \n     "'),
    ('$$"""{{x}} {literal} {{{y}}}"""',
     '$$""" {x}              {y}  """'),
    ('$$$"""{{{x:N2}}} {{text}}"""',
     '$$$"""  {x   }           """'),
    ('$"{$$"""{{x}}"""}"',
     '$"{$$""" {x} """}"'),
    ('$"{"""raw " inside"""}"',
     '$"{"""            """}"'),
])
def test_a_hole_holding_quotes_or_braces_does_not_close_the_string(literal, masked):
    code = "class A { string s = " + literal + "; void M() {} }"
    assert _mask(code) == "class A { string s = " + masked + "; void M() {} }"


def test_a_four_quote_raw_string_keeps_three_quotes_as_text():
    literal = '""""a """ b""""'
    code = "var s = " + literal + "; void M() {}"
    assert _mask(code) == 'var s = """"' + " " * 7 + '""""; void M() {}'


def test_an_interpolated_four_quote_raw_string_keeps_three_quotes_as_text():
    """The code of the hole stays (answer 5 of 2026-12-12); the three quotes are text"""
    literal = '$$""""a """ {{x}} b""""'
    assert _mask("var s = " + literal + "; void M() {}") == 'var s = $$""""' + " " * 7 + "{x}" + " " * 3 + '""""; void M() {}'
    nested = '$"{""""a """ b""""}"'
    assert _mask("var s = " + nested + "; void M() {}") == 'var s = $"{""""' + " " * 7 + '""""}"; void M() {}'


def test_an_escaped_brace_opens_no_hole():
    assert _mask('var s = $"{{"; void M() {}') == 'var s = $"  "; void M() {}'
    assert _mask('var s = $"}}"; int x;') == 'var s = $"  "; int x;'


def test_a_single_brace_in_a_two_dollar_raw_string_is_text():
    assert _mask('var s = $$"""{"""; int x;') == 'var s = $$""" """; int x;'


def test_a_bom_and_crlf_keep_their_offsets():
    code = '﻿class A {\r\n    string s = $"{x}";\r\n}\r\n'
    assert _mask(code) == '﻿class A {\r\n    string s = $"{x}";\r\n}\r\n'  # the hole is code (answer 5)


def test_an_unclosed_interpolated_string_ends_at_its_line():
    assert _mask('var s = $"{x\nint y;') == 'var s = $"  \nint y;'


def test_a_verbatim_string_without_dollars_is_unchanged():
    assert _mask('var s = @"a""b{c}"; int x;') == 'var s = @"       "; int x;'


# ---------- preprocessor directives ----------

@pytest.mark.parametrize("line, kept", [
    ("#region class Fake", "#region"),
    ("  #endregion // class Fake", "  #endregion"),
    ("#pragma warning disable IDE1006", "#pragma"),
    ("#if DEBUG && !TRACE", "#if"),
    ("#elif NET", "#elif"),
    ("#else", "#else"),
    ("#endif", "#endif"),
    ("#error class Fake", "#error"),
    ("#warning class Fake", "#warning"),
    ("#line 200 \"x.cs\"", "#line"),
    ("#nullable enable", "#nullable"),
    ("#define class", "#define"),
    ("#undef class", "#undef"),
    ("# region spaced", "# region"),
])
def test_a_directive_is_blanked_after_its_name(line, kept):
    code = line + "\nclass A {}\n"
    assert _mask(code) == kept + " " * (len(line) - len(kept)) + "\nclass A {}\n"


def test_the_code_of_every_branch_stays():
    code = "#if NET\nclass A { void M() {} }\n#else\nclass A { void N() {} }\n#endif\n"
    assert _mask(code) == "#if    \nclass A { void M() {} }\n#else\nclass A { void N() {} }\n#endif\n"


def test_a_hash_that_starts_no_line_is_no_directive():
    assert _mask("int x = 1; #region kept\n") == "int x = 1; #region kept\n"


def test_a_hash_in_a_string_or_comment_is_no_directive():
    assert _mask('string s = "#region";\n// #region\n') == 'string s = "       ";\n          \n'


def test_directive_lines_are_appended_to_the_directives_list():
    code = 'using A;\n#pragma warning disable IDE1006\nclass a {}\n  #pragma warning restore IDE1006\n// #pragma\n'
    comments, directives = [], []
    mask_source(code, "csharp", comments, directives)
    assert [code[start:end] for start, end in directives] == ["#pragma warning disable IDE1006",
                                                              "#pragma warning restore IDE1006"]
    assert [code[start:end] for start, end in comments] == ["// #pragma"]


def test_a_directive_ends_at_a_lone_cr():
    code = "#region x\rclass A {}\r"
    directives = []
    masked = mask_source(code, "csharp", None, directives)
    assert masked == "#region  \nclass A {}\n"
    assert [code[start:end] for start, end in directives] == ["#region x"]


def test_the_directives_list_is_for_the_languages_with_directives_only():
    directives = []
    mask_source("# comment\n", "php", None, directives)
    assert directives == []


# ---------- linear time ----------


LARGE = {
    "holes-on-one-line": lambda n: 'var s = $"' + "{a}" * (n // 3) + '";',
    "nested-holes": lambda n: 'var s = ' + '$"{' * (n // 3),
    "nested-raw-holes": lambda n: 'var s = ' + '$$"""{{' * (n // 7),
    "escaped-braces": lambda n: 'var s = $"' + "{{" * (n // 2),
    "format-clauses": lambda n: 'var s = $"' + "{a:N2}" * (n // 6) + '";',
    "open-raw-strings": lambda n: '$$"""' * (n // 5),
    "quote-runs-in-raw": lambda n: 'var s = """"' + '"""' * (n // 3),
    "directives": lambda n: "#region x\n" * (n // 10),
    "pragmas": lambda n: "#pragma warning disable IDE1006\n" * (n // 32),
    "lone-crs": lambda n: "// x\rint y;" * (n // 11),
    "verbatim-holes": lambda n: 'var s = $@"' + '{"""" ""}' * (n // 9),
}


@pytest.mark.parametrize("kind", sorted(LARGE))
def test_csharp_masking_is_linear(kind):
    """Four times the input takes at most eight times as long, the fastest of five runs each, with the baseline
    counted as at least 100 milliseconds"""
    small, large = _best(_mask, LARGE[kind](1 << 16)), _best(_mask, LARGE[kind](1 << 18))
    assert large < 8 * max(small, 0.1), f"{kind}: 64K took {small:.4f}s, 256K took {large:.4f}s"
