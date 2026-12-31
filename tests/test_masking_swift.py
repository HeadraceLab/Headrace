"""masking_swift._swift_literal, characterized: where a Swift string or regex literal ends and the spans it blanks,
called directly at a literal and inside text, with each state a masking hands it, over seeded nested literals; a hole
that crosses a line in a string that never closes; and the IndexError at a run of # that opens nothing, which
mask_source never asks for. The digest was taken from the lexer as one function, before the self-compliance cut into
one handler per frame (design D-lexers, section 6), and holds the cut to the same results."""
import types

import pytest

from headrace import masking_swift
from headrace.masking_swift import _swift_literal
from test_source_masking import Literals, _digest


def _results():
    literals = Literals(79)
    for _ in range(1500):
        code = literals.swift() + literals.words()
        for state in (None, {"multiline": True}, {"multiline": False}):
            for text, k in ((code, 0), ("x" + code, 1)):
                given = dict(state) if state else None
                try:
                    result = _swift_literal(text, k, given)
                except IndexError:
                    result = "IndexError"
                yield result, (given or {}).get("multiline")


def test_swift_literal_ends_and_spans_are_the_characterized_ones():
    assert _digest(_results()) == "2a48137dccc02451"


def test_a_hole_crossing_a_line_in_a_string_that_never_closes_ends_it_at_the_line_break():
    """The string ends at the first line break its hole crossed, and holes stop crossing lines for the file"""
    state = {"multiline": True}
    assert _swift_literal('"a \\(f(\n1 b', 0, state) == (7, [(1, 7)])
    assert state["multiline"] is False
    assert _swift_literal('"a \\(f(\n1)) b"', 0, state) == (7, [(1, 7)])
    assert _swift_literal('"a \\(f(\n1)) b"', 0) == (14, [(1, 4), (11, 13)])
    assert _swift_literal('"a \\(f(\n"""x', 0) == (7, [(1, 7)])  # the string opened in the hole is dropped with it


@pytest.mark.parametrize("code", ["#x", "##", "# /"])
def test_a_run_of_hashes_that_opens_nothing_raises_index_error(code):
    with pytest.raises(IndexError):
        _swift_literal(code, 0)


def test_the_lexer_is_a_driver_over_one_handler_per_frame():
    """Ruling D-lexers: a handler per frame kind behind a driver that defines no nested function; the opening of a
    literal and the end of the text have readers of their own"""
    assert [(kind, handler.__name__) for kind, handler in masking_swift._SW_FRAMES.items()] == [
        ("str", "_sw_in_string"), ("regex", "_sw_in_regex"), ("hole", "_sw_in_hole")]
    assert not [const for const in _swift_literal.__code__.co_consts if isinstance(const, types.CodeType)]
    stack: list = []
    assert masking_swift._swift_open('x ##"a"##', 2, stack) == 5 and stack == [["str", 2, False, 5, "##", '"##']]
