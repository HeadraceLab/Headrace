"""masking_lexicon: the small lexical helpers the maskers and the regex recognizers share. It is a leaf; the masking
modules import it directly and every other module reads its names through source_masking, which re-exports them.
_skip_to, the bracket-aware search of the PHP and Rust walkers, and _matching_bracket have their one definitions
here (ruling F4 of the self-compliance work). The masking in progress (_Masking), the token handlers every lexicon
shares and the helpers of the C# and Kotlin string lexers live here as well (self-compliance design D-lexers)."""
from pathlib import Path
from typing import Tuple, Union

import pytest

from _split import headrace_imports
from headrace import (masking_lexicon, php_symbols, php_syntax, php_walk, rust_symbols, rust_syntax, rust_walk,
                    source_masking)
from headrace.masking_lexicon import (_Masking, _Step, _blank, _block_comment, _block_comment_end, _char, _close_string,
                                    _crossed_line, _escaped_run, _line_comment, _matching_bracket, _quoted_end,
                                    _skip_to, _string, _unclosed)

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"


def test_blank_keeps_the_length_and_the_line_breaks():
    assert _blank("ab\ncd") == "  \n  " and _blank("abc") == "   " and _blank("") == ""


@pytest.mark.parametrize("code, start, multiline, expected", [
    ('"a\\"b" x', 1, False, 5),  # an escaped quote does not close
    ('"ab', 1, False, 3),  # unclosed: the end of the text
    ('"a\nb"', 1, False, 2),  # a single-line literal stops at the line break
    ('"a\nb"', 1, True, 4),
])
def test_quoted_end_finds_the_closing_quote(code, start, multiline, expected):
    assert _quoted_end(code, start, '"', multiline) == expected


def test_escaped_run_counts_the_backslashes_before_a_position():
    assert _escaped_run("ab\\\\c", 0, 4) == 2 and _escaped_run("ab\\\\c", 3, 4) == 1 and _escaped_run("abc", 0, 2) == 0


def test_block_comment_end_nests_only_when_asked():
    assert _block_comment_end("/* a /* b */ c */ d", 0, True) == 17
    assert _block_comment_end("/* a /* b */ c */ d", 0, False) == 12
    assert _block_comment_end("/* a", 0, False) == 4


@pytest.mark.parametrize("masked, stops, count_braces, expected", [
    ("a(b;c);d", ";", False, (6, ";")),  # a stop inside ( ) is nested
    ("a[1;2];", ";", True, (6, ";")),
    ("f(x) { y; }", "{;", False, (5, "{")),
    ("a { b; } ;", ";", True, (9, ";")),  # braces nested when counted
    ("a { b; } ;", ";", False, (5, ";")),  # and not otherwise
    ("x) ;", ";", False, (1, ")")),  # a closing bracket that closes nothing ends the search
    ("} ;", ";", True, (0, "}")),
    ("a } ;", ";", False, (2, "}")),
    ("abc", ";", True, (3, "")),  # the end of the text
])
def test_skip_to_finds_the_first_stop_at_depth_zero(masked, stops, count_braces, expected):
    """Mutant: a stop inside brackets taken, or an unmatched closing bracket skipped"""
    assert _skip_to(masked, 0, stops, count_braces) == expected


def test_the_php_and_rust_walkers_read_the_one_skip_to():
    assert (php_syntax._skip_to is php_walk._skip_to is php_symbols._skip_to is rust_walk._skip_to
            is rust_symbols._skip_to is source_masking._skip_to is masking_lexicon._skip_to)


@pytest.mark.parametrize("masked, start, expected", [
    ("(a(b)c)d", 0, 7),  # nested brackets of the same kind
    ("[a[]]x", 0, 5),
    ("a{b}", 1, 4),
    ("({)}", 0, 3),  # only the brackets of that kind count
    ("{ { } ", 0, 6),  # never closed: the end of the text
])
def test_matching_bracket_finds_the_bracket_that_closes(masked, start, expected):
    """Mutant: the first closing bracket taken, or the other kinds counted"""
    assert _matching_bracket(masked, start) == expected


def test_the_php_and_rust_walkers_read_the_one_matching_bracket():
    assert (php_syntax._matching_bracket is php_walk._matching_bracket is php_symbols._matching_bracket
            is rust_syntax._matching_bracket is rust_walk._matching_bracket is rust_symbols._matching_bracket
            is source_masking._matching_bracket is masking_lexicon._matching_bracket)


def test_masking_lexicon_imports_nothing_from_the_package():
    assert headrace_imports(PACKAGE / "masking_lexicon.py") == set()


def _masking(code: str, comments=None, **lexicon) -> _Masking:
    return _Masking(code, lexicon, comments, None)


def test_a_masking_blanks_spans_and_keeps_the_text_between_them():
    masking = _masking("ab cd\nef gh")
    masking.blank(1, 4)
    masking.blank(5, 8)
    assert masking.text() == "a   d\n   gh" and masking.last == 8


def test_a_masking_blanks_the_spans_of_a_literal_in_source_order_whatever_order_they_are_given_in():
    """blank_spans' contract: the spans are blanked in source order, whatever order the lexer found them in (the
    lead's ruling of 2026-12-18 on the second look's mutant m12: the function's promise, tested without a lexer).
    Blanking moves forward only, so a span given after a later one would otherwise be lost"""
    masking = _masking("ab cd ef gh")
    masking.blank_spans([(6, 8), (0, 2)])
    assert masking.text() == "   cd    gh" and masking.last == 8


def test_a_masking_reads_the_lexicon_once_and_shares_one_string_state():
    masking = _masking("x", multiline=1, nested=0)
    assert (masking.multiline, masking.nested, masking.state, masking.block_starts, masking.separator) == (
        True, False, {"multiline": True}, {}, [-1, 0])
    assert not hasattr(masking, "__dict__")


@pytest.mark.parametrize("handler, code, k, token, end, text", [
    (_line_comment, "a // b\nc", 2, "//", 6, "a     \nc"),
    (_line_comment, "a // b", 2, "//", 6, "a     "),
    (_block_comment, "a /* /* b */ */ c", 2, "/*", 12, "a " + " " * 10 + " */ c"),
    (_string, 'a $"b\\"c" d', 2, '$"', 9, 'a $"    " d'),
    (_string, 'a "b\nc"', 2, '"', 4, 'a " \nc"'),  # a string that does not span lines ends with its line
    (_char, "a 'b' c", 2, "'", 5, "a ' ' c"),
    (_char, "a 'b", 2, "'", 4, "a ' "),
    (_char, "a 'b\nc'", 2, "'", 4, "a ' \nc'"),
])
def test_the_common_token_handlers_blank_what_the_token_opens(handler, code, k, token, end, text):
    comments: list = []
    masking = _masking(code, comments)
    assert handler(masking, k, token) == end and masking.text() == text
    assert comments == ([(k, end)] if handler in (_line_comment, _block_comment) else [])


def test_block_comments_nest_where_the_lexicon_says_so():
    masking = _masking("/* /* */ */", nested=True)
    assert _block_comment(masking, 0, "/*") == 11


def test_strings_span_lines_where_the_lexicon_says_so():
    masking = _masking('"a\nb" c', multiline=True)
    assert _string(masking, 0, '"') == 5 and masking.text() == '" \n " c'


# The helpers carry the spans of a literal (answer 5 of 2026-12-12): a string frame keeps the start of its text run
# last, a hole frame the number of spans when it opened

def test_only_the_first_crossed_line_is_remembered_with_a_copy_of_the_stack_and_the_spans():
    stack, crossed, spans = [["str", 1, 2], ["hole", 0, 1]], [], [(2, 4)]
    _crossed_line(stack, 7, crossed, spans)
    stack[-1][1] = 5
    spans.append((8, 9))
    _crossed_line(stack, 9, crossed, spans)
    assert crossed == [7, [["str", 1, 2], ["hole", 0, 1]], 1]


def test_closing_a_string_gives_the_offset_or_with_the_literal_the_result():
    stack, spans = [["str", 1, 0], ["hole", 0, 1], ["str", 1, 3]], []
    assert _close_string(stack, spans, 4, 5) == 5 and len(stack) == 2 and spans == [(3, 4)]
    stack = [["str", 1, 1]]
    assert _close_string(stack, spans, 4, 5) == (4, 5) and stack == [] and spans == [(3, 4), (1, 4)]


def test_at_the_end_of_the_text_the_reading_goes_back_to_the_crossed_line_in_place():
    stack, state, spans = [["str", 1, 1], ["hole", 0, 1]], {"multiline": True}, [(1, 2), (4, 5)]
    crossed = [3, [["str", 1, 1]], 1]
    assert _unclosed("abcdef", stack, state, crossed, spans) == 3
    assert (stack, crossed, state, spans) == ([["str", 1, 1]], [], {"multiline": False}, [(1, 2)])


def test_at_the_end_of_the_text_an_unclosed_literal_runs_to_the_end():
    stack, state, spans = [["str", 1, 2]], {"multiline": True}, []
    assert _unclosed("abcdef", stack, state, [], spans) == (6, 6)
    assert (stack, state, spans) == ([], {"multiline": True}, [(2, 6)])


def test_at_the_end_of_the_text_an_open_hole_stays_code_and_marks_the_end():
    stack, spans = [["str", 1, 2], ["hole", 1, 1]], [(2, 3)]
    assert _unclosed("abcdef", stack, {"multiline": True}, [], spans) == (6, 6)
    assert spans == [(2, 3), (6, 6)]


def test_a_step_is_an_offset_or_the_result_pair():
    assert _Step == Union[int, Tuple[int, int]]


def test_the_docstring_names_every_table_of_a_language_s_facts_and_says_true_of_the_re_export():
    """The module's docstring names each table it holds (the module-level names in capitals: LINE_ENDS,
    HARD_KEYWORDS, TEMPLATE_KEYWORDS, IMPORT_HEAD), and of those it says source_masking re-exports, each is there,
    and of those it does not, none is (the third look at rf3, F4)"""
    import re
    from headrace import source_masking
    doc = masking_lexicon.__doc__
    tables = sorted(name for name in vars(masking_lexicon) if re.fullmatch(r"[A-Z][A-Z_]+", name))
    assert tables and all(re.search(r"\b" + name + r"\b", doc) for name in tables), tables
    said = re.search(r"source_masking re-exports ([A-Z_]+)", doc)
    assert said and said.group(1) in tables, doc
    assert [name for name in tables if hasattr(source_masking, name)] == [said.group(1)]
