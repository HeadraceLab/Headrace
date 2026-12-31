"""masking_jvm_php._kotlin_string_end, characterized: where a Kotlin string literal ends, called directly for regular
and raw strings with one or two $ signs and with each state a masking hands it, over seeded nested literals, and a
template that crosses a line in a string that never closes. The digest was taken from the lexer as one function,
before the self-compliance cut into one handler per frame (design D-lexers, section 6), and holds the cut to the same
results."""
import types

from headrace import masking_jvm_php, masking_lexicon
from headrace.masking_jvm_php import _kotlin_string_end
from test_source_masking import Literals, _digest

# (raw, dollars) of each call
CALLS = [(False, 1), (True, 1), (True, 2), (False, 2), (False, 0)]


def _results():
    literals = Literals(78)
    for _ in range(500):
        body = literals.kotlin()
        body = body[body.index('"') + 1:] + literals.words()
        for state in (None, {"multiline": True}, {"multiline": False}):
            for raw, dollars in CALLS:
                given = dict(state) if state else None
                yield _kotlin_string_end(body, 0, raw, dollars, given), given


def test_kotlin_string_ends_are_the_characterized_ones():
    """Line LH of design K13 moved the digest from 03e39fb8ba4143c2 by ledger N-81 (a string nested in a template
    opens with the run of $ before its quotes): 14 of the 7500 calls changed, each back to the base's result when that
    mend alone is undone (structure/out/repair2-k13-lh/logs/golden-compare.log and golden-attribute.log)"""
    assert _digest(_results()) == "493c4b41168878dd"


def test_a_template_crossing_a_line_in_a_string_that_never_closes_ends_it_at_the_line_break():
    """The string ends at the first line break its template crossed, and templates stop crossing lines for the file"""
    state = {"multiline": True}
    assert _kotlin_string_end('"a ${f(\n1) b', 1, False, state=state) == (7, 7)
    assert state == {"multiline": False}
    assert _kotlin_string_end('"a ${f(\n1)} b"', 1, False, state=state) == (7, 7)
    assert _kotlin_string_end('"a ${f(\n1)} b"', 1, False) == (13, 14)


def test_the_lexer_is_a_driver_over_one_handler_per_frame():
    """Ruling D-lexers: a handler per frame kind behind a driver that defines no nested function, and the end of the
    text read by the helpers the C# and Kotlin lexers share"""
    assert [(kind, handler.__name__) for kind, handler in masking_jvm_php._KOTLIN_FRAMES.items()] == [
        ("str", "_kotlin_in_string"), ("raw", "_kotlin_in_raw"), ("tpl", "_kotlin_in_template")]
    assert not [const for const in _kotlin_string_end.__code__.co_consts if isinstance(const, types.CodeType)]
    assert (masking_jvm_php._unclosed, masking_jvm_php._close_string, masking_jvm_php._crossed_line) == (
        masking_lexicon._unclosed, masking_lexicon._close_string, masking_lexicon._crossed_line)
