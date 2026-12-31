"""Names taken from the project as Headrace writes them for a person (CTRL, 2026-11-17): the one character rule of
headrace.visible. A control character (categories Cc, Zl, Zp and Cs, and U+FFFE and U+FFFF) is written as a visible
escape (\\n, \\r, \\t, \\xNN, \\uNNNN), with every backslash doubled in such a text so that an escape is never part of
a name; a text without such a character is returned as it is. cli_init's comments use the same character rule."""
import re
import sys
import unicodedata

import pytest

from headrace import cli_init
from headrace.visible import CONTROL_CLASS, visible, visible_char


def _hidden_by_category(character: str) -> bool:
    # Cf, the format characters (U+200B, U+FEFF, the bidirectional controls): the lead's ruling on the review of
    # small-2, N1 (2026-12-01)
    return unicodedata.category(character) in ("Cc", "Zl", "Zp", "Cs", "Cf") or character in "\ufffe\uffff"


@pytest.mark.parametrize("text", ["app/models.py", "a\\b.py", "a\\nb.py", "\u6570\u636e/\u6a21\u5757.py", "caf\xe9/\xf1.py", "",
                                  "it's \"quoted\" | piped", "emoji \U0001f600.py", "no\xa0break.py"])
def test_a_text_without_a_control_character_is_returned_as_it_is(text):
    assert visible(text) is text or visible(text) == text
    assert visible(text) == text


@pytest.mark.parametrize("text, shown", [
    ("bad\x1b[31mred\nFAKE: line.py", "bad\\x1b[31mred\\nFAKE: line.py"),
    ("a\rb\tc", "a\\rb\\tc"),
    ("a\\b\x07", "a\\\\b\\x07"),
    ("x\x00\x7f\x85\x9by", "x\\x00\\x7f\\x85\\x9by"),
    ("l\u2028p\u2029", "l\\u2028p\\u2029"),
    ("s" + chr(0xD800) + "x" + chr(0xDFFF), "s\\ud800x\\udfff"),
    ("n\ufffe\uffff", "n\\ufffe\\uffff"),
    ("zero\u200bwidth\ufeff.py", "zero\\u200bwidth\\ufeff.py"),
    ("soft\xadhyphen", "soft\\xadhyphen"),
    ("\u6570\u636e\n\u6a21\u5757", "\u6570\u636e\\n\u6a21\u5757"),
])
def test_a_text_with_a_control_character_shows_it_as_an_escape(text, shown):
    assert visible(text) == shown


def test_a_shown_text_has_no_control_character_and_is_shown_again_as_it_is():
    text = "bad\x1b[31mred\nFAKE\\: line.py"
    once = visible(text)
    assert not any(_hidden_by_category(c) for c in once)
    assert visible(once) == once


def test_a_value_that_is_not_a_text_is_written_as_str_writes_it():
    assert visible(12) == "12"
    assert visible(None) == "None"


def test_the_rule_covers_exactly_the_characters_of_the_categories():
    hidden = [code for code in range(sys.maxunicode + 1) if visible_char(chr(code)) != chr(code)]
    # and the bidirectional controls (the lead's ruling on the second opinion's review, 2026-11-30)
    bidi = {0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)}
    expected = [code for code in range(sys.maxunicode + 1) if _hidden_by_category(chr(code)) or code in bidi]
    assert hidden == expected


@pytest.mark.parametrize("character, escape", [("\n", "\\n"), ("\r", "\\r"), ("\t", "\\t"), ("\x1b", "\\x1b"),
                                               ("\x85", "\\x85"), ("\u2028", "\\u2028"), ("\ud800", "\\ud800"),
                                               ("\uffff", "\\uffff"), ("a", "a"), ("\\", "\\")])
def test_visible_char(character, escape):
    assert visible_char(character) == escape


def test_init_comments_use_the_same_character_rule():
    """cli_init keeps its own ruling of 2026-11-13 (a backslash is always doubled in a comment) and takes every other
    character from the shared rule"""
    assert not hasattr(cli_init, "unicodedata")
    for code in list(range(0x2030)) + [0xd800, 0xdfff, 0xfffe, 0xffff, 0x10ffff]:
        character = chr(code)
        expected = "\\\\" if character == "\\" else visible_char(character)
        assert cli_init.shown_name(character) == expected


def test_the_mermaid_rules_take_the_characters_of_the_same_rule():
    """visualization.mermaid_text (entity codes) and graph_json._one_line (spaces) write the characters of visible's
    rule their own way, the C1 characters U+0080 to U+009F included, and no other character"""
    from headrace.graph_json import _one_line
    from headrace.visualization import mermaid_text
    assert mermaid_text("a\x9bb\x80") == "a#155;b#128;"
    assert _one_line("a\x9b\x9fb") == "a b"
    for code in range(sys.maxunicode + 1):
        character = chr(code)
        hidden = re.fullmatch(CONTROL_CLASS, character) is not None  # the control characters (not the bidi controls)
        assert (mermaid_text(character) != character) == hidden, hex(code)
        assert (_one_line(character) != character) == hidden, hex(code)
