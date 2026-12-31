"""cpp_commands._split_posix, characterized: the arguments of seeded command lines (quotes of both kinds, escapes,
whitespace and line breaks), and equal to shlex.split, its errors included. The digest was taken from the
splitter as one function, before the self-compliance cut of its double-quoted part (design D-lexers, section
6), and holds the cut to the same results."""
import random
import shlex

import pytest

from headrace import cpp_commands
from headrace.cpp_commands import _split_posix
from test_source_masking import _digest

PIECES = ["a", " ", "'", '"', "\\", "-I", "x y", "\t", "\n", "\\\"", "''", '""', "=", "/p", "\u00e9", "\\\\", "$"]


def _lines():
    rng = random.Random(4343)
    for _ in range(3000):
        yield "".join(rng.choice(PIECES) for _ in range(rng.randint(1, 30)))


def _split(split, line: str):
    """The arguments, or the error an unclosed quote or a trailing escape raises"""
    try:
        return split(line)
    except ValueError as error:
        return "ValueError", str(error)


def test_command_splitting_is_the_characterized_one():
    assert _digest(_split(_split_posix, line) for line in _lines()) == "47b9899b0bef556d"


def test_command_splitting_agrees_with_shlex():
    for line in _lines():
        assert _split(_split_posix, line) == _split(shlex.split, line), line


@pytest.mark.parametrize("text, at, pieces, end", [
    ('"a b" c', 1, ["a b"], 5),
    ('x"\\"y\\z\\$"', 2, ['"', "y", "\\z", "\\$"], 10),
    ('""', 1, [], 2),
    ('"\\\\"', 1, ["\\"], 4),
])
def test_the_double_quoted_part_adds_its_pieces_and_ends_after_its_quote(text, at, pieces, end):
    """A backslash escapes only a double quote or a backslash; any other pair is kept as written"""
    current = ["head"]
    assert cpp_commands._posix_double_quoted(text, at, current) == end
    assert current == ["head"] + pieces


@pytest.mark.parametrize("text, message", [('"abc', "No closing quotation"), ('"ab\\', "No escaped character")])
def test_an_unclosed_double_quoted_part_raises_as_shlex_does(text, message):
    with pytest.raises(ValueError, match=message):
        cpp_commands._posix_double_quoted(text, 1, [])


def test_the_splitter_hands_the_double_quoted_part_to_its_own_function():
    """The cut of section 4.5 of the design: _split_posix reads _posix_double_quoted, and the quoted run pattern only
    there"""
    assert "_posix_double_quoted" in _split_posix.__code__.co_names
    assert "_POSIX_QUOTED" not in _split_posix.__code__.co_names
