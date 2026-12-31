"""gitignore_patterns._char_set_at and _parse_pattern, characterized: the parsed character sets and patterns of
seeded .gitignore lines (ranges, POSIX classes, negation, escapes, stars, slashes), with ranges expanded and not, as
structural dumps. The digests were taken from the two functions in one piece each, before the self-compliance cut of
ranges, classes, components and kind into helpers (design D-lexers, section 6), and hold the cut to the same
results."""
import random

import pytest

from headrace import gitignore_patterns
from headrace.gitignore_patterns import _STAR, Pattern, _char_set_at, _component_tokens, _Never, _parse_pattern
from test_source_masking import _digest

PIECES = ["a", "*", "**", "/", "?", "[", "]", "!", "^", "-", "\\", "[:alpha:]", "[:x:]", "[:", ":]", "z", "0",
          "\u00e9", " ", "#", "a-z", "\u0416", "\uffff", "\\ ", "]-a"]


def _dump(value, depth: int = 0):
    """A structural dump of a parse result: plain values as they are, sets sorted, objects by their slots or fields;
    no memory address"""
    if depth > 8:
        return "<deep>"
    if isinstance(value, (str, int, bool, float, type(None))):
        return value
    if isinstance(value, (list, tuple)):
        return [_dump(item, depth + 1) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted(_dump(item, depth + 1) for item in value)
    if isinstance(value, dict):
        return sorted((repr(key), _dump(item, depth + 1)) for key, item in value.items())
    slots = [name for klass in type(value).__mro__ for name in getattr(klass, "__slots__", ())]
    names = slots or sorted(getattr(value, "__dict__", {}))
    return [type(value).__name__] + [(name, _dump(getattr(value, name, "<unset>"), depth + 1)) for name in names]


def _lines():
    rng = random.Random(4545)
    for _ in range(2500):
        yield "".join(rng.choice(PIECES) for _ in range(rng.randint(1, 14)))


def _call(function, *args):
    try:
        return _dump(function(*args))
    except Exception as error:  # the error a malformed line raises is part of the result
        return type(error).__name__


@pytest.mark.parametrize("expand, expected", [(True, "5e1648365330339f"), (False, "59179036583c5913")])
def test_character_sets_are_the_characterized_ones(expand, expected):
    assert _digest(_call(_char_set_at, "[" + line, 0, expand) for line in _lines()) == expected


@pytest.mark.parametrize("expand, expected", [(True, "e753af7d4cc3346f"), (False, "aa676ddd8913ad89")])
def test_patterns_are_the_characterized_ones(expand, expected):
    assert _digest(_call(_parse_pattern, 1, line, expand) for line in _lines()) == expected


def _tokens(text: str) -> list:
    return _component_tokens(text, True)[0]


def test_the_components_of_a_pattern_collapse_runs_of_double_stars_and_count_set_tokens():
    raw = ["**", "**", "a", "**", "[a-c]?"]
    components, token_lists, set_tokens = gitignore_patterns._pattern_components(raw, True)
    assert [component is None for component in components] == [True, False, True, False]
    assert _dump(token_lists) == _dump([None, _tokens("a"), None, _tokens("[a-c]?")])
    assert set_tokens == 2
    assert gitignore_patterns._pattern_components(["**"], False)[1:] == ([None], 0)


@pytest.mark.parametrize("raw", [["a", ""], ["", "a"], ["a\\"], ["[b"]])
def test_an_empty_component_or_one_that_can_match_nothing_raises(raw):
    with pytest.raises(_Never):
        gitignore_patterns._pattern_components(raw, True)


@pytest.mark.parametrize("anchored, texts, wild, fields", [
    (False, ["ab"], False, {"kind": "name", "name": "ab"}),
    (False, ["*.py"], True, {"kind": "suffix", "suffix": ".py"}),
    (False, ["ab*"], True, {"kind": "prefix", "prefix": "ab"}),
    (False, ["a?b"], True, {"kind": "glob", "first": "a", "name": None}),
    (True, ["a", "b"], False, {"kind": "path", "path": "a/b"}),
    (True, ["a?", "b"], True, {"kind": "glob", "first": "a", "path": None}),
    (True, [None, "b"], True, {"kind": "glob", "first": None}),
])
def test_the_kind_and_the_fast_path_of_a_parsed_pattern(anchored, texts, wild, fields):
    pattern = Pattern(1, "line", False, False, anchored)
    token_lists = [None if text is None else _tokens(text) for text in texts]
    assert gitignore_patterns._set_kind(pattern, token_lists, wild) is None
    assert {name: getattr(pattern, name) for name in fields} == fields


def test_the_pattern_parser_hands_components_and_kind_to_their_helpers():
    names = set(_parse_pattern.__code__.co_names)
    assert {"_pattern_components", "_set_kind"} <= names
    assert not names & {"_component_tokens", "_literal", "_STAR"}
    assert _parse_pattern(1, "*.py").suffix == ".py" and _STAR is gitignore_patterns._STAR
