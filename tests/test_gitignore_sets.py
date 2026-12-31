"""gitignore_sets: the character-set parser of a .gitignore pattern, split out of gitignore_patterns (self-compliance
design D-lexers, ruling G7), with its two member forms that have a grammar of their own: a range (_range_end) and a
POSIX class (_class_end). What _char_set_at returns is characterized in tests/test_gitignore_patterns.py; these tests
hold the move and the two helpers."""
import pytest

from _split import assert_moved
from headrace import gitignore, gitignore_patterns, gitignore_sets
from headrace.gitignore_sets import WIDE_RANGE_TOKENS, _char_set_at, _class_end, _Never, _range_end

MOVED = ("MAX_EXPANDED_RANGE", "WIDE_RANGE_TOKENS", "_POSIX_CLASSES", "_Never", "_char_set_at")


def test_the_set_parser_moved_unchanged_and_both_old_modules_offer_it():
    assert_moved(gitignore_patterns, gitignore_sets, MOVED)
    assert all(getattr(gitignore, name) is getattr(gitignore_sets, name) for name in MOVED)


@pytest.mark.parametrize("text, prev, expand, end, tokens, members, ranges", [
    ("a-c]", "a", True, 3, 1, {"a", "b", "c"}, []),
    ("a-c]", "a", False, 3, 1, set(), [("a", "c")]),
    ("a-\\c]", "a", True, 4, 1, {"a", "b", "c"}, []),
    ("z-a]", "z", True, 3, 0, set(), []),
    ("a-Ж]", "a", True, 3, WIDE_RANGE_TOKENS, set(), [("a", "Ж")]),
])
def test_a_range_adds_its_members_or_itself_and_counts_its_tokens(text, prev, expand, end, tokens, members, ranges):
    """A reversed range adds and counts nothing; a wide one stays a range test and counts WIDE_RANGE_TOKENS"""
    chars, found = set(), []
    assert _range_end(text, 1, prev, chars, found, expand) == (end, tokens)
    assert chars == members and found == ranges


def test_a_range_whose_escaped_end_is_missing_can_match_nothing():
    with pytest.raises(_Never):
        _range_end("a-\\", 1, "a", set(), [], True)


@pytest.mark.parametrize("text, end, members", [
    ("[:digit:]]", 9, set("0123456789")),
    ("[:x]", 0, set()),
    ("[:]", 0, set()),
])
def test_a_class_adds_its_members_or_leaves_the_bracket_a_member(text, end, members):
    chars = set()
    assert _class_end(text, 0, chars) == end
    assert chars == members


@pytest.mark.parametrize("text", ["[:nope:]", "[:digit"])
def test_an_unknown_or_unclosed_class_can_match_nothing(text):
    with pytest.raises(_Never):
        _class_end(text, 0, set())


def test_an_escaped_dash_or_bracket_is_a_plain_member():
    """The escape arm ends as a plain member does: the escaped character opens no range and no class"""
    charset, close, cost = _char_set_at("[\\-a]", 0)
    assert (charset.chars, close, cost) == (frozenset("-a"), 4, 1)
    charset, close, cost = _char_set_at("[\\[:digit:]]", 0)
    assert (charset.chars, close, cost) == (frozenset("[:digt"), 10, 1)


def test_the_set_parser_hands_ranges_and_classes_to_their_helpers():
    names = set(_char_set_at.__code__.co_names)
    assert {"_range_end", "_class_end"} <= names
    assert not names & {"_POSIX_CLASSES", "MAX_EXPANDED_RANGE", "WIDE_RANGE_TOKENS"}
