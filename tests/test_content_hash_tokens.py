"""content_hash.normalised_tokens, characterized: the normalised tokens of seeded function bodies in the twelve
languages content_hash reads (literals, calls, generics, directives, multi-line strings), the path through
content_hash._normalise. The digest was taken from _normalise in one piece, before the self-compliance cut of its
tokenizing, own-name search, family rules and string literals (design D-lexers, section 6), and holds the cut to the
same results."""
import random

import pytest

from headrace import content_hash
from headrace.content_hash import normalised_tokens
from test_source_masking import _digest

LANGUAGES = ["csharp", "kotlin", "swift", "java", "go", "rust", "php", "cpp", "javascript", "typescript", "python", "r"]
LINES = ["x = a.b(c, 'k')", 'y = "long string here"', "z = f<T>(1, 2.5)", "#pragma once", 'w = """\nmulti\n"""',
         "if (a == 'x') { return name(b); }", "$v = Foo::bar($a['k']);", "let q = vec![1, 2]", "s := m[k]",
         "t = {key: 1, other: \"v\"}", "self.name = name", "val r = `raw ${x}`", "return name\n", "u <- c(1L, 0x1F)",
         "@decorator\n", "s = r'''a\nb'''", "n = 1_000 + .5e3"]


def _results():
    rng = random.Random(5)
    for _ in range(1500):
        language = rng.choice(LANGUAGES)
        body = "fn name(a, b) {\n" + "\n".join(rng.choice(LINES) for _ in range(rng.randint(1, 9))) + "\n}"
        yield language, normalised_tokens(body, language, "name")


def test_normalised_tokens_are_the_characterized_ones():
    """a00f7c89c81c1fb1 before answer 5 of 2026-12-12: the code of a hole is code, so the body line
    "val r = `raw ${x}`" gives the tokens of x in JavaScript and TypeScript"""
    assert _digest(_results()) == "cab9c2aa757a1d53"


@pytest.mark.parametrize("language, family, folds, chars, members", [
    ("php", "php", True, False, content_hash._MEMBER_OPERATORS),
    ("cpp", "cpp", False, True, content_hash._MEMBER_OPERATORS),
    ("python", "python", False, False, content_hash._MEMBER_OPERATORS),
    ("r", "r", False, False, content_hash._R_MEMBER_OPERATORS),
])
def test_the_family_rules_of_a_language(language, family, folds, chars, members):
    rules = content_hash._family_rules(language)
    assert rules == (family, content_hash.KEYWORDS[family], folds, chars, members)
    assert content_hash._family_rules("cobol")[1] == frozenset()


def test_the_token_spans_of_a_masked_body():
    """(kind, text, offset) per token; the tail of blanked whitespace ends the list"""
    spans = content_hash._token_spans("x = '  ' + 12  ", "go")
    assert spans == [("i", "x", 0), ("o", "=", 2), ("s", "'  '", 4), ("o", "+", 9), ("n", "12", 11)]


def test_the_strings_a_language_s_own_reader_gives_are_the_strings_of_the_body():
    """Python (design K13, line L1): the pieces its one lexer gives stand as they are, no string is recognized
    between them, and a piece that was blanked since (a docstring) is none"""
    given = content_hash._token_spans("x = '  ' '  '  ", "python", [(4, 8, ""), (9, 13, "")])
    assert given == [("i", "x", 0), ("o", "=", 2), ("s", "'  '", 4), ("s", "'  '", 9)]
    assert content_hash._token_spans("x = ''  ", "python", []) == [("i", "x", 0), ("o", "=", 2), ("o", "'", 4),
                                                                    ("o", "'", 5)]
    assert content_hash._token_spans("    \n  y ", "python", [(0, 4, "")]) == [("i", "y", 7)]


def test_the_body_starts_after_the_first_identifier_that_spells_the_own_name():
    spans = [("i", "def", 0), ("s", "name", 4), ("i", "name", 10), ("o", "(", 14), ("i", "name", 15)]
    assert content_hash._body_start(spans, "name") == 3
    assert content_hash._body_start(spans, None) == 0
    assert content_hash._body_start(spans, "other") == 0


def test_a_string_literal_becomes_its_kind_with_its_short_text_or_its_hash():
    """A one-line literal is S, or C for a character, with its text when it is short; a literal over lines is the
    hash of its original text. The line starts are worked out on first need only"""
    original = ["a = 'x'", 'b = "long text"', "c = `p", "q`"]
    masked = "\n".join(original)
    starts = []
    assert content_hash._string_token('"long text"', 12, masked, original, "python", False, starts) == "S"
    assert starts == []
    assert content_hash._string_token("'x'", 4, masked, original, "cpp", True, starts) == 'C"x"'
    assert starts == [0, 8, 24, 31]
    assert content_hash._string_token("'x'", 4, masked, original, "python", False, starts) == 'S"x"'
    token = content_hash._string_token("`p\nq`", 28, masked, original, "javascript", False, starts)
    assert token.startswith("S:") and len(token) == 18


def test_the_normalisation_hands_its_tokens_name_rules_and_strings_to_helpers():
    """The cut of section 4.2 of the design: the identifier, operator and number arms stay in _normalise"""
    names = set(content_hash._normalise.__code__.co_names)
    assert {"_family_rules", "_token_spans", "_body_start", "_string_token"} <= names
    assert not names & {"_tokens_for", "language_family", "_original_text", "hashlib"}
