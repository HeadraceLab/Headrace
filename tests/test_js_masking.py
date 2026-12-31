"""js_masking._mask_js_comments, characterized: the masked text and the string ranges of seeded JS/TS token soups
(quotes, templates, regex literals, comments, escapes and line breaks). The digest was taken from the scan as one
function, before the self-compliance cut of the scan from the blanking (design D-lexers, section 6), and holds the
cut to the same results."""
import ast
import inspect
import random
import re

import pytest

from headrace import js_masking
from headrace.js_masking import _mask_js_comments
from test_source_masking import _digest

PIECES = ["'", '"', "`", "/", "//", "/*", "*/", "\n", "\\", "a", " ", "=", "(", ")", "[", "]", "return ", "x", "/g",
          "\r", "${", "}", "1", ";", " ", "\\/", "\u2028"]


def _results():
    rng = random.Random(4242)
    for _ in range(3000):
        yield _mask_js_comments("".join(rng.choice(PIECES) for _ in range(rng.randint(1, 40))))


def test_js_comment_masking_is_the_characterized_one():
    """Repair line R-F moved the digest from 224bdd659fc9a66f: a // comment ends at U+2028 and U+2029 (294 of the 3000
    soups), and a template's range runs to its own closing backtick with its holes followed (21); then from
    3e692179705dbf32 by answer 5 of 2026-12-12: a template is ranged piece by piece around the code of its holes (the
    masked text of 239 soups changed, only by hole code the base blanked, structure/out/repair-rf3/digests)"""
    assert _digest(_results()) == "645542787a415437"


def test_comments_are_blanked_and_strings_ranged():
    masked, strings = _mask_js_comments("a = '/*' // c\nb = /re*/ /* d\n*/ `x${'y'}`")
    assert masked == "a = '/*'     \nb = /re*/     \n   `x${'y'}`"
    assert [range_ for range_ in strings if range_[0] == 4] == [(4, 7)]


def test_no_function_compiles_a_pattern_on_a_call():
    """The quote and slash patterns of the scan are compiled once, at module level (ruling D-lexers), not through the
    re cache on every call"""
    with open(js_masking.__file__, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    calls = [node.func.attr for function in ast.walk(tree) if isinstance(function, ast.FunctionDef)
             for node in ast.walk(function) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
             and isinstance(node.func.value, ast.Name) and node.func.value.id == "re"]
    assert "compile" not in calls


def test_the_module_patterns_are_the_ones_the_scan_compiled():
    assert js_masking._JS_SPECIAL.pattern == r"['\"`/]"
    assert {quote: stop.pattern for quote, stop in js_masking._JS_STOPS.items()} == {
        "'": r"['\\\n]", '"': r'["\\\n]'}
    # Repair line R-F: a template's end is found with its holes followed (_js_template_end), no longer by a stop set
    assert js_masking._JS_TEMPLATE_STOP.pattern == r"`|\\|\$\{"
    # The look at repair/rf2 (one walk for both JS lexers, _js_template_walk): the code of a hole stops at every
    # bracket, which the scan of brackets counts (was r"['\"`/{}]")
    assert js_masking._JS_HOLE_STOP.pattern == r"['\"`/(){}\[\]]"
    functions = [value for value in vars(js_masking).values() if inspect.isfunction(value)]
    read = {name for function in functions for name in function.__code__.co_names}
    assert {"_JS_SPECIAL", "_JS_STOPS", "_JS_TEMPLATE_STOP", "_JS_HOLE_STOP"} <= read
    assert all(isinstance(stop, re.Pattern) for stop in js_masking._JS_STOPS.values())


def _soups(seed: int, count: int):
    rng = random.Random(seed)
    for _ in range(count):
        yield "".join(rng.choice(PIECES) for _ in range(rng.randint(1, 40)))


def test_the_scan_gives_the_string_ranges_and_the_comments_the_blanking_reads():
    """_js_literals holds the scan; _mask_js_comments blanks exactly the comment ranges it returns"""
    for code in _soups(77, 2000):
        code = js_masking.normalize_lone_cr(code)
        strings, comments = js_masking._js_literals(code)
        masked, ranges = _mask_js_comments(code)
        assert ranges == strings
        assert all(code.startswith(("//", "/*"), start) for start, _ in comments)
        assert comments == sorted(comments) and all(end <= len(code) for _, end in comments)
        kept = [index for index, char in enumerate(masked) if char != code[index]]
        assert all(any(start <= index < end for start, end in comments) for index in kept)


def test_mask_js_comments_calls_the_scan():
    """The scan lives in one function and the blanking in the other (the cut of section 4.1 of the design)"""
    assert "_js_literals" in _mask_js_comments.__code__.co_names
    assert "_JS_SPECIAL" not in _mask_js_comments.__code__.co_names
    assert js_masking._js_literals("a // b\n'c' /* d */") == ([(7, 9)], [(2, 6), (11, 18)])


# ---------- repair line R-F (design-repair-rf-20261212.md, rulings 4 (i) and 13) ----------

@pytest.mark.parametrize("separator", [" ", " "])
def test_a_line_comment_ends_at_u2028_and_u2029(separator):
    """ECMAScript, "Line Terminators": a SingleLineComment ends at any LineTerminator, U+2028 and U+2029 included
    (17-3); the separator itself is no part of the comment and stays in place"""
    from headrace.js_scan import extract_js_imports
    code = "export const a = 1; // see notes" + separator + 'import { db } from "../repositories/db";\n'
    assert extract_js_imports(code) == [("../repositories/db", 1)]
    masked, _ = _mask_js_comments(code)
    assert len(masked) == len(code) and masked[code.index(separator)] == separator


@pytest.mark.parametrize("hole", ["/* ` */ 1", "'`'", '"`"', "// `\n1", "/`/.source", "{a: '`'}.a", "{a: 1} /* ` */"])
def test_a_backtick_inside_a_hole_does_not_end_the_template(hole):
    """The template's holes are followed to find where the literal truly ends (17-2 (i)): a backtick inside a
    comment, string, regex literal or object literal of a hole ends nothing; the template's text is ranged up to
    the hole and from it to its own closing backtick (answer 5 of 2026-12-12: the code of a hole is code)"""
    from headrace.js_scan import extract_js_imports
    first = "const s = `a ${ " + hole + " } b`;\n"
    code = first + 'import evil from "../repositories/db";\nconst t = `x`;\n'
    assert extract_js_imports(code) == [("../repositories/db", first.count("\n") + 1)]
    _, strings = _mask_js_comments(code)
    assert (code.index("`"), code.index("{")) in strings and (first.rindex("}"), len(first) - 3) in strings


def test_a_template_nested_in_a_hole_is_ranged_around_its_holes_too():
    code = "const s = `a ${ f(`in ${ g('`') } er`) } b`;\nconst u = 1;\n"
    _, strings = _mask_js_comments(code)
    first, inner = code.index("`"), code.index("`", code.index("f("))
    quote = code.index("'")
    assert strings[:5] == [(first, first + 4), (inner, inner + 5), (quote, quote + 2),
                           (code.index("}", quote), code.index("`", quote + 3)),
                           (code.rindex("}"), code.index(";") - 1)]
    assert all(start > code.index(";") for start, _ in strings[5:])


def test_the_code_of_a_hole_is_read():
    """Answer 5 of 2026-12-12 (C10-2): a require inside a hole is read as on its own line"""
    from headrace.js_scan import extract_js_imports
    assert extract_js_imports('const s = `${require("../repositories/db")}`;\n') == [("../repositories/db", 1)]


def test_a_template_left_open_runs_to_the_end_of_the_text():
    code = "const s = `a ${ 1 } b\nimport x from 'y';\n"
    _, strings = _mask_js_comments(code)
    assert strings == [(code.index("`"), code.index("{")), (code.index("}"), len(code))]
