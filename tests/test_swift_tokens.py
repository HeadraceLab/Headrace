"""swift_tokens: the tokens of a masked Swift source and the pairs of its brackets, moved unchanged out of swift_walk
(self-compliance design B-swift, section 3). swift_walk and swift_symbols re-export every name as the same object; the
module imports nothing from Headrace."""
from pathlib import Path

from _split import assert_moved, headrace_imports
from headrace import swift_tokens
from headrace.swift_tokens import _Token, _pairs, _tokens

MOVED = ("_TOKEN", "_DIRECTIVES", "_CONDITION_SPACE", "_Token", "_tokens", "_pairs")


def test_the_tokens_moved_out_of_the_walk_and_the_recognizer():
    assert_moved("headrace.swift_walk", "headrace.swift_tokens", MOVED)
    assert_moved("headrace.swift_symbols", "headrace.swift_tokens", MOVED)


def test_the_module_imports_nothing_from_headrace():
    assert headrace_imports(Path(swift_tokens.__file__)) == set()


def _kinds(masked):
    return [(token.kind, token.text) for token in _tokens(masked)]


def test_a_directive_is_one_token_with_its_condition():
    tokens = _tokens("  #if os( iOS ) && !DEBUG\nlet x = 1 #if\n")
    assert tokens[0] == _Token("dir", "if\0os(iOS) && !DEBUG", 2, 25, 1)
    assert tokens[1] == _Token("nl", "\n", 25, 26, 1)
    # Not at the start of its line, #if is a # word
    assert ("hash", "if") in [(token.kind, token.text) for token in tokens]
    assert tokens[-1].line == 2


def test_a_backticked_name_drops_its_backticks():
    assert _kinds("let `class` = `x y`") == [("id", "let"), ("bt", "class"), ("op", "="), ("bt", "x y")]


def test_an_operator_may_start_with_two_dots():
    assert _kinds("a..<b ...c d.e") == [("id", "a"), ("op", "..<"), ("id", "b"), ("op", "..."), ("id", "c"),
                                         ("id", "d"), ("dot", "."), ("id", "e")]


def test_attributes_names_and_dollar_names():
    assert _kinds("@objc _$id $0 1_000x") == [("at", "objc"), ("id", "_$id"), ("dollar", "$0"), ("num", "1_000x")]


def test_a_closer_of_another_kind_is_ignored():
    tokens = _tokens("( ] [ ) }")
    assert [token.text for token in tokens] == ["(", "]", "[", ")", "}"]
    # ] does not close (; ) does not close [; the [ is never closed, so ( is not either
    assert _pairs(tokens) == [-1, -1, -1, -1, -1]
    assert _pairs(_tokens("( [ ] )")) == [3, 2, -1, -1]
    # A closer of another kind leaves the innermost opener open: the ) after the ] still closes the (
    assert _pairs(_tokens("( ] )")) == [2, -1, -1]
    assert _pairs(_tokens("{ ( ] ) }")) == [4, 3, -1, -1, -1]


def test_an_opener_never_closed_is_minus_one():
    assert _pairs(_tokens("{ ( ) x")) == [-1, 2, -1, -1]
    assert _pairs(_tokens("{ { } }")) == [3, 2, -1, -1]
