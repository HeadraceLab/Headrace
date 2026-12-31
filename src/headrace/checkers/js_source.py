"""JS/TS declarations found with regular expressions on masked code: masking of comments and strings, and the
function, class and constant declarations with their lines. Split out of checkers/base.py, which re-exports every
name."""
import re
import sys

from ..js_masking import _NOT_NEWLINE as _JS_NOT_NEWLINE, blank_literals, blank_text, mask_js_code
from ..source_masking import line_at, newline_offsets


_NOT_NEWLINE = _JS_NOT_NEWLINE


def blank_out(text: str) -> str:
    """Replace every character in text except newlines with a space (length and newline positions unchanged; the one
    rule is js_masking.blank_text)"""
    return blank_text(text)


def mask_js(code: str) -> str:
    """Replace comments and string contents in JS/TS code with spaces (keeping quotes and newlines), so offsets and line
    numbers are unchanged. Declarations are then found with regexes, so text in comments and look-alike code in strings
    is never taken for a declaration. Comments and strings are recognized by the same linear scan as import extraction
    (scanner.extract_js_imports; the masking itself is js_masking.mask_js_code, which source_decoding reads too)."""
    return mask_js_code(code)


def blank_js_strings(masked: str, strings) -> str:
    """Result of js_masking._mask_js_comments (code with comments removed, string spans) -> string contents also replaced
    with spaces (keeping quotes and newlines). The scanner first extracts imports from the same masking result and then
    matches declarations against this result, so comments and strings are scanned only once (js_masking.blank_literals)."""
    return blank_literals(masked, strings)


def _non_space_ranges(first: int, last: int) -> str:
    """Characters in [first, last] that are not whitespace (\\s), written as ranges for a character class
    (\\uXXXX-\\uXXXX)"""
    ranges, start = [], None
    for code in range(first, last + 2):
        inside = code <= last and not chr(code).isspace()
        if inside and start is None:
            start = code
        elif not inside and start is not None:
            ranges.append("\\u%04x-\\u%04x" % (start, code - 1) if code - 1 > start else "\\u%04x" % start)
            start = None
    return "".join(ranges)


# JS/TS names start with an ASCII letter, _, $ or a character from U+00C0 up. U+00C0–U+FFFF contains a dozen or so
# whitespace characters (U+1680, U+2000–U+200A, U+2028, U+2029, U+202F, U+205F, U+3000) that must be excluded: whitespace
# is not part of a name; if it counted, then after function or const followed by a long run of such whitespace, the
# preceding \s* gives up some, the name takes some and the \s* after the name takes more, and the number of ways to split
# multiplies out to cubic (2048 of them take over 20 seconds)
_JS_NAME_EXTRA = _non_space_ranges(0x00C0, 0xFFFF)
_JS_IDENT_START = "[A-Za-z_$" + _JS_NAME_EXTRA + "]"
_JS_IDENT_CHAR = r"[\w$" + _JS_NAME_EXTRA + "]"
_JS_IDENT = _JS_IDENT_START + _JS_IDENT_CHAR + "*"


def _js_keyword(keyword: str) -> str:
    """The character before the keyword is not an identifier character, $ or . (so it is not part of a longer name, nor
    a property access). The literal comes first and is then checked with a fixed-width lookbehind (the same form as
    scanner._word): re can then locate it quickly by its literal prefix, several times faster than starting with a
    lookbehind, with identical matches"""
    return keyword + r"(?<![\w$.]" + keyword + ")"


# Parentheses nested at most two levels deep (calls in parameter defaults, such as (now = Date.now())) and angle
# brackets nested at most three levels deep (TypeScript generic parameters). Inside a generic list => is one token, the
# arrow of a function type (<F extends (...args: any[]) => any>, Flow's <F: (...Array<Args>) => mixed>), so its > does
# not end the list. An = is read in one way only (with the > after it when there is one, else alone), so every
# character of a list still has a single reading and matching stays linear
_JS_PARENS = r"\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)"
_TS_GENERIC_CHAR = r"[^<>=]|=>|=(?!>)"
_TS_GENERIC = (r"<(?:" + _TS_GENERIC_CHAR + r"|<(?:" + _TS_GENERIC_CHAR + r"|<(?:" + _TS_GENERIC_CHAR
               + r")*>)*>)*>")
# The variable's type annotation (TypeScript, such as const handler: RequestHandler = ...; on one line, without = or ;),
# the assignment operator, and a function expression or arrow function: a function expression (including function*); for
# an arrow function, => must follow the parameter list (which may carry generics), optionally with a return type
# annotation in between. Both kinds of type annotation are length-limited (_TS_ANNOTATION_MAX characters), so when no =
# or => is found the backtracking per attempt is bounded and the whole match stays linear (without the limit, repeated
# let x: on one line would make matching quadratic).
# The variable's type annotation succeeds in exactly the same cases as the form [^=;\n]{1,limit}?: that form can only
# stop and continue with \s*= right after the last non-whitespace character of the annotation (within the limit), or,
# when the annotation is all whitespace, after the first character after the colon; but when the annotation is followed
# by a long run of whitespace, it rescans the remaining whitespace from every position inside that run. Here it is
# replaced by a form that does not backtrack (or stops only at non-whitespace characters):
# - from Python 3.11 on, a possessive quantifier: the annotation consumes up to the limit or up to = ; or a newline in one
#   go without backtracking, then \s*= follows (any extra whitespace is consumed by \s*); with many repetitions of
#   `const x: ` and the like, this is several times faster than the lazy form;
# - 3.10 has no possessive quantifiers: the annotation is written as "ends with a non-whitespace character,
#   within the limit" or "a single whitespace character (other than newline)", stopping only at non-whitespace characters.
# Neither uses a lookbehind (each character tried would cost one more check, making the repetitive input above more than
# twice as slow as the lazy form)
_TS_ANNOTATION_MAX = 300
if sys.version_info >= (3, 11):
    _TS_VARIABLE_ANNOTATION = r"[^=;\n]{1,%d}+" % _TS_ANNOTATION_MAX
else:
    _TS_VARIABLE_ANNOTATION = r"(?:[^=;\n]{0,%d}[^=;\s]|[^\S\n])" % (_TS_ANNOTATION_MAX - 1)
_JS_FUNCTION_VALUE = (r"(?:[ \t]*:" + _TS_VARIABLE_ANNOTATION + r")?\s*=\s*(?:async\s+)?"
                      + r"(?:function\b|(?:" + _TS_GENERIC + r"\s*)?" + _JS_PARENS
                      + r"\s*(?::[^=;]{1,%d})?=>|" % _TS_ANNOTATION_MAX + _JS_IDENT + r"\s*=>)")
# function declarations (optionally with generic parameters); function expressions and arrow functions assigned with
# const/let/var. The name is in the first non-empty group.
# The asterisk of function* and the whitespace after it form one group (not \s*\*?\s*: when followed by a long run of
# whitespace, every split between the two quantifiers would be tried, which is quadratic). function is the keyword only
# when white space or * follows it, so a call such as functionError(...) is no function named Error
JS_FUNCTION_DECL = re.compile(
    _js_keyword("function") + r"(?:\s+(?:\*\s*)?|\*\s*)(" + _JS_IDENT + r")\s*(?:" + _TS_GENERIC + r"\s*)?\("
    + "".join("|" + _js_keyword(kw) + r"\s+(" + _JS_IDENT + ")" + _JS_FUNCTION_VALUE for kw in ("const", "let", "var"))
)
# An anonymous class (class extends Base, class implements X) has no name; extends / implements is not a class name
JS_CLASS_DECL = re.compile(_js_keyword("class") + r"\s+(?!(?:extends|implements)(?!" + _JS_IDENT_CHAR + "))(" + _JS_IDENT + r")")
JS_CONST_DECL = re.compile(_js_keyword("const") + r"\s+(" + _JS_IDENT + r")\s*=")


def _declarations_in(masked: str, pattern, cache: dict) -> list:
    """[(name, line)]: find declarations with pattern in code whose comments and strings are already masked.
    The newline offsets (newline_offsets) are computed once, when first needed, and kept in cache for reuse by other
    patterns on the same code"""
    found = []
    for match in pattern.finditer(masked):
        name = next((g for g in match.groups() if g), None)
        if name:
            newlines = cache.get("newlines")
            if newlines is None:
                newlines = cache["newlines"] = newline_offsets(masked)
            found.append((name, line_at(newlines, match.start())))
    return found


def js_declarations(code: str, pattern) -> list:
    """[(name, line)]: find declarations with pattern in the code after removing comments and string contents"""
    return _declarations_in(mask_js(code), pattern, {})


def js_function_names(code: str) -> list:
    """JS/TS function declarations: function declarations, plus function expressions and arrow functions assigned with
    const/let/var (an arrow function must contain =>)"""
    return js_declarations(code, JS_FUNCTION_DECL)


def js_symbols(code: str) -> tuple:
    """JS/TS (functions [(name, line)], classes [(name, line)]), each in source order: comments and strings are masked
    only once (mask_js), then matched against JS_FUNCTION_DECL and JS_CLASS_DECL respectively.

    The scanner (files[].functions / classes / top_level_functions) and the checkers (naming, duplication) use the same
    recognition, so both sides find the same functions and classes. Limitations: nesting is not distinguished
    (declarations inside function bodies count too); class methods have no function keyword and are not counted; regex
    literals are judged by the code before / (see js_masking._js_regex_end), so code like {} / 2 may be misjudged,
    affecting at most one line."""
    return js_symbols_in(mask_js(code))


def js_symbols_in(masked: str) -> tuple:
    """The matching part of js_symbols: masked is code whose comments and string contents are already masked (the result
    of mask_js or blank_js_strings)"""
    cache: dict = {}
    return _declarations_in(masked, JS_FUNCTION_DECL, cache), _declarations_in(masked, JS_CLASS_DECL, cache)
