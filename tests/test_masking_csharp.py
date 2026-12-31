"""masking_csharp._csharp_string_end, characterized: where a C# string literal ends, called directly for every kind
of literal and with each state a masking hands it, over seeded nested literals, its format clauses and a hole that
crosses a line in a string that never closes. The digest was taken from the lexer as one function, before the
self-compliance cut into one handler per frame (design D-lexers, section 6), and holds the cut to the same results."""
import types

import pytest

from headrace import masking_csharp, masking_lexicon
from headrace.masking_csharp import _csharp_string_end
from test_source_masking import Literals, _digest

# (dollars, kind, quotes) of each call: the forms mask_source makes and the plain ones without holes
CALLS = [(1, "regular", 3), (2, "raw", 3), (1, "raw", 4), (1, "verbatim", 3), (0, "regular", 3), (0, "verbatim", 3),
         (0, "raw", 3)]


def _results():
    literals = Literals(77)
    for _ in range(500):
        body = literals.csharp()[1:] + literals.words()
        for state in (None, {"multiline": True}, {"multiline": False}):
            for dollars, kind, quotes in CALLS:
                given = dict(state) if state else None
                yield _csharp_string_end(body, 0, dollars, kind, quotes, given), given


def test_csharp_string_ends_are_the_characterized_ones():
    assert _digest(_results()) == "018a7d4996586d34"


@pytest.mark.parametrize("code, end", [
    ('$"{x:a"b}" + "c"', (9, 10)),  # a quote in a format clause is text
    ('$"{a ? b : "}"} z" + 1', (13, 14)),  # a : at the hole's own level opens the clause
    ('$"{A::"}"}" z"', (10, 11)),  # a :: does not: the quote after it opens a string in the hole
    ('$"{x:a\nb}" z', (9, 10)),  # a line break ends the clause, and the hole of a regular string spans it
    ('$@"{x:"\n}" z"', (9, 10)),
])
def test_a_format_clause_is_text_up_to_the_closing_brace(code, end):
    assert _csharp_string_end(code, code.index('"') + 1, 1, "verbatim" if "@" in code else "regular") == end


def test_a_brace_run_shorter_than_the_dollars_is_text_in_the_format_clause_of_a_raw_string():
    assert _csharp_string_end('$$"""{{x:} """ y}}""" z', 5, 2, "raw", 3) == (18, 21)


def test_a_hole_crossing_a_line_in_a_string_that_never_closes_ends_it_at_the_line_break():
    """The string ends at the first line break its hole crossed, and holes stop crossing lines for the file"""
    state = {"multiline": True}
    assert _csharp_string_end('$"a {f(\n1) b', 2, 1, "regular", state=state) == (7, 7)
    assert state == {"multiline": False}
    assert _csharp_string_end('$"a {f(\n1)} b', 2, 1, "regular", state=state) == (7, 7)


def test_the_lexer_is_a_driver_over_one_handler_per_frame():
    """Ruling D-lexers: a handler per frame kind behind a driver that defines no nested function, and the end of the
    text read by the helpers the C# and Kotlin lexers share"""
    assert sorted(masking_csharp._CS_FRAMES) == ["fmt", "hole", "raw", "str"]
    assert [handler.__name__ for handler in masking_csharp._CS_FRAMES.values()] == [
        "_cs_in_string", "_cs_in_raw", "_cs_in_hole", "_cs_in_format"]
    assert not [const for const in _csharp_string_end.__code__.co_consts if isinstance(const, types.CodeType)]
    assert (masking_csharp._unclosed, masking_csharp._close_string, masking_csharp._crossed_line) == (
        masking_lexicon._unclosed, masking_lexicon._close_string, masking_lexicon._crossed_line)


# ---------- repair line R-F (design-repair-rf-20261212.md, ruling 13) ----------

@pytest.mark.parametrize("separator", ["\u0085", " ", " "])
def test_a_line_comment_ends_at_every_csharp_new_line(separator):
    """C# specification, "Line terminators": the new-line characters are CR, LF, CR LF, U+0085, U+2028 and U+2029, and
    a single-line comment ends at any of them (17-3, the C# half); the separator stays in place"""
    from headrace.source_masking import mask_source
    code = "class A { void Run() { // note" + separator + ' Process.Start("cmd"); } }\n'
    masked = mask_source(code, "csharp")
    assert "Process.Start(" in masked and len(masked) == len(code)
    assert masked[code.index(separator)] == separator


@pytest.mark.parametrize("separator", ["\u0085", " ", " "])
def test_a_directive_ends_at_every_csharp_new_line(separator):
    from headrace.source_masking import mask_source
    code = "#region a" + separator + "using A.B;\nclass C {}\n"
    assert "using A.B;" in mask_source(code, "csharp")
    code = "#region a" + separator + "#pragma warning disable X\nclass C {}\n"
    directives = []
    mask_source(code, "csharp", None, directives)
    assert len(directives) == 2
