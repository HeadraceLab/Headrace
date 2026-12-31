"""Round 9 follow-up (9e): the character classes for JS/TS names also matched Unicode whitespace.

checkers.base._JS_IDENT used to be [A-Za-z_$\\u00c0-\\uffff][\\w$\\u00c0-\\uffff]*: a dozen or so characters in
U+00C0–U+FFFF are also \\s (U+1680, U+2000–U+200A, U+2028, U+2029, U+202F, U+205F, U+3000). When function or const is
followed by a long run of such whitespace, the preceding \\s* / \\s+ gives some up, the name takes some, and the \\s*
after the name takes more; the ways to split among three quantifiers multiply, which is cubic: 2048 U+3000
characters took over 20 seconds, and 1 MB never finished. Whitespace is not a valid name character either: class
followed by U+2028 and then ( used to yield a class named U+2028.

Fix: both name character classes drop \\s (excluding each \\s character of the running interpreter), and so does the
character class JS_CLASS_DECL uses to tell whether extends/implements is a whole word. Code without such whitespace
yields exactly the same functions and classes as before; with it, the whitespace no longer counts as part of a name
(a behavior change, see test_names_no_longer_contain_unicode_whitespace).
"""
import random
import re

import pytest

from headrace import scanner
from headrace.checkers import base
from _timing import fastest as _fastest

# The original name character classes (verbatim from the source)
OLD_IDENT = r"[A-Za-z_$\u00c0-\uffff][\w$\u00c0-\uffff]*"
_OLD_VALUE = (r"(?:[ \t]*:[^=;\n]{1,%d}?(?:(?<!\s)|(?<=:\s)))?\s*=\s*(?:async\s+)?" % base._TS_ANNOTATION_MAX
              + r"(?:function\b|(?:" + base._TS_GENERIC + r"\s*)?" + base._JS_PARENS
              + r"\s*(?::[^=;]{1,%d})?=>|" % base._TS_ANNOTATION_MAX + OLD_IDENT + r"\s*=>)")
OLD = {
    "JS_FUNCTION_DECL": re.compile(
        # (?=[\s*]): function is the keyword only when white space or * follows it (ruling D11.5 of the designer's round)
        base._js_keyword("function") + r"(?=[\s*])\s*(?:\*\s*)?(" + OLD_IDENT + r")\s*(?:" + base._TS_GENERIC + r"\s*)?\("
        + "".join("|" + base._js_keyword(kw) + r"\s+(" + OLD_IDENT + ")" + _OLD_VALUE for kw in ("const", "let", "var"))),
    "JS_CLASS_DECL": re.compile(base._js_keyword("class") + r"\s+(?!(?:extends|implements)(?![\w$\u00c0-\uffff]))(" + OLD_IDENT + r")"),
    "JS_CONST_DECL": re.compile(base._js_keyword("const") + r"\s+(" + OLD_IDENT + r")\s*="),
}
UNICODE_SPACES = [chr(c) for c in range(0xC0, 0x10000) if chr(c).isspace()]
SAMPLE_SPACES = ["\u3000", "\u2028", "\u2029", "\u1680", "\u2003", "\u202f", "\u205f"]


def test_unicode_spaces_in_the_old_class_are_known():
    """These are exactly the whitespace characters the old classes let in (depends on the interpreter's Unicode version; computed for the running interpreter)"""
    assert set(SAMPLE_SPACES) <= set(UNICODE_SPACES)
    assert all(re.fullmatch(OLD_IDENT, ch) for ch in UNICODE_SPACES)


def test_names_exclude_exactly_the_whitespace():
    start = re.compile(base._JS_IDENT_START)
    rest = re.compile(base._JS_IDENT_CHAR)
    for code in range(0x10000):
        ch = chr(code)
        old_start = re.fullmatch(r"[A-Za-z_$\u00c0-\uffff]", ch) is not None
        old_rest = re.fullmatch(r"[\w$\u00c0-\uffff]", ch) is not None
        space = re.fullmatch(r"\s", ch) is not None
        assert (start.fullmatch(ch) is not None) == (old_start and not space), hex(code)
        assert (rest.fullmatch(ch) is not None) == (old_rest and not space), hex(code)


# CJK fixture: CJK letters and CJK punctuation are among the non-ASCII tokens the old and new patterns must treat alike
JS_TOKENS = ["function", "function*", "function ", " f", "(", ")", "() => 1", "=>", "=", " = ", "const", "let", "var", "class",
             " K", " ", "\n", "\t", ".", "$", "_", "a", "x1", "é", "中文", "\u00c0", "\uffff", "‧", "‰", "、",
             "async ", ":", ": T", ";", "{", "}", "extends", " extends ", "implements", "<T>", "obj.function f(", "$class A",
             "const c = d => d", "let e = (f, g) => h", "var i = function () {}", "const k: Foo = () => 1", "functionén(",
             "class K", "class A extends B {", "class extends", "class implements X", "class Ünï", "const x =", "class\tC"]


@pytest.mark.parametrize("name", sorted(OLD))
def test_names_without_unicode_whitespace_are_unchanged(name):
    rng = random.Random(len(name))
    current = getattr(base, name)
    hits = 0
    for _ in range(4000):
        text = "".join(rng.choice(JS_TOKENS) for _ in range(rng.randint(1, 30)))
        expected = [(m.span(), m.groups()) for m in OLD[name].finditer(text)]
        assert [(m.span(), m.groups()) for m in current.finditer(text)] == expected, repr(text)
        hits += bool(expected)
    assert hits > 300


@pytest.mark.parametrize("space", SAMPLE_SPACES)
def test_names_no_longer_contain_unicode_whitespace(space):
    """Behavior change: whitespace no longer counts as part of a name. Such whitespace between a keyword and a name is still skipped"""
    assert base.js_symbols("function" + space + "foo() {}") == ([("foo", 1)], [])
    assert base.js_symbols("const" + space + "f = () => 1") == ([("f", 1)], [])
    assert base.js_symbols("class" + space + "K {}") == ([], [("K", 1)])
    # Formerly yielded a class named <whitespace> and a function named foo<whitespace>bar
    assert [m.group(1) for m in OLD["JS_CLASS_DECL"].finditer("class" + space * 3 + "(")] == [space]
    assert base.js_symbols("class" + space * 3 + "(") == ([], [])
    assert [m.group(1) for m in OLD["JS_FUNCTION_DECL"].finditer("function foo" + space + "bar(")] == ["foo" + space + "bar"]
    assert base.js_symbols("function foo" + space + "bar(") == ([], [])
    # extends followed by such whitespace is a whole word, not a class name
    assert base.js_symbols("class extends" + space + "Base {}") == ([], [])


# ---------- Timing ----------


def _assert_linear_and_fast(func, make):
    for size in (1 << 8, 1 << 10, 1 << 12, 1 << 14):   # the old pattern took 0.05 s for 256 characters and 3 s for 1024
        took = _fastest(func, make(size))
        assert took < 0.05, f"{size} characters took {took * 1000:.0f}ms"
    # Four times the input in at most eight times the time, the baseline counted as at least 100 milliseconds (a
    # timing below that is scheduling noise); the steps above already bound the small sizes
    small, large = _fastest(func, make(1 << 16)), _fastest(func, make(1 << 18))
    assert large < 8 * max(small, 0.1), f"64K {small * 1000:.2f}ms → 256K {large * 1000:.2f}ms"
    took = _fastest(func, make(1 << 20))

    assert took < 1.0, f"1 MB took {took:.2f}s"


PATHS = {
    "parse_js_symbols": scanner.parse_js_symbols,
    "js_function_names": base.js_function_names,
    "JS_CONST_DECL": lambda code: list(base.JS_CONST_DECL.finditer(code)),
    "JS_CLASS_DECL": lambda code: list(base.JS_CLASS_DECL.finditer(code)),
}
SHAPES = [("function", "x"), ("function", "("), ("const", "x"), ("const", "("), ("let x:", "y"), ("class", "(")]


@pytest.mark.parametrize("path", sorted(PATHS))
@pytest.mark.parametrize("keyword, tail", SHAPES)
@pytest.mark.parametrize("space", ["\u3000", "\u2028", "mixed"])
def test_unicode_whitespace_after_keyword_is_linear(path, keyword, tail, space):
    unit = " \t\n\u3000\u2028\u00a0\u2003" if space == "mixed" else space
    _assert_linear_and_fast(PATHS[path], lambda n: keyword + unit * max(1, n // len(unit)) + tail)
