"""Review round 8, E2-4 (continued): JS/TS comment and string masking recognises regex literals.

Once the scanner matched declarations on masked code, axios's lib/core/AxiosHeaders.js lost the AxiosHeaders
class and 8 functions: the masking did not know about regex literals, so the backtick in
/^[-_a-zA-Z0-9^`|~,!#$%&'*+.]+$/ was taken for the start of a template string that "continued" up to the
next backtick, and all the code in between was treated as string content (the checker side already had this
problem, and import extraction missed imports the same way).

After the fix, scanner._mask_js_comments treats a regex literal as a string span (the span is the indices of
the opening and closing /). A / is treated as a regex literal when what precedes it (skipping whitespace and
comments) is no code at all, one of ( , = : [ ! & | ? { } ; + - * % < > ~ ^, or one of the keywords
return typeof instanceof in of new delete void throw case do else yield await. Inside the regex body, \\
escapes the next character and a / inside [...] does not end the regex; when no closing / is found on the
same line, the / is treated as division (regex literals cannot span lines).
"""
import pytest

from headrace.checkers.base import js_function_names, js_symbols, mask_js
from headrace.checkers.naming import NamingChecker
from headrace.scanner import ProjectScanner, _mask_js_comments, extract_js_imports
from _timing import fastest

AXIOS_HEADERS = r'''const $internals = Symbol('internals');
const parameterNameRE = /^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$/;

const isValidHeaderName = (str) => /^[-_a-zA-Z0-9^`|~,!#$%&'*+.]+$/.test(str.trim());

const headerSlot = (name) => (name === '__proto__' ? PROTO : name);

function matchHeaderValue(context, value, header, filter) {
  return filter.test(value);
}

function formatHeader(header) {
  return header.trim().toLowerCase().replace(/([a-z\d])(\w*)/g, (w, char, str) => char.toUpperCase() + str);
}

class AxiosHeaders {
  constructor(headers) {
    headers && this.set(headers);
  }
}

export default AxiosHeaders;
'''


def _scan(tmp_path, code, filename="mod.js"):
    (tmp_path / filename).write_text(code, encoding="utf-8")
    scanner = ProjectScanner(tmp_path, "javascript", gitignore=None)
    scanner._use_tree_sitter = False
    return scanner.scan()["files"][0]


def test_axios_headers_declarations_survive_regex_literals(tmp_path):
    entry = _scan(tmp_path, AXIOS_HEADERS)
    assert entry["functions"] == ["isValidHeaderName", "headerSlot", "matchHeaderValue", "formatHeader"]
    assert entry["classes"] == ["AxiosHeaders"]


def test_checker_sees_declarations_after_regex_literals():
    code = "const re = /[`'\"]/g;\nfunction bad_name() {}\nclass lower_class {}\n"
    found = NamingChecker({}, "javascript").check(code, "src/mod.js")
    assert [(v.line, v.message) for v in found] == [(2, "function name 'bad_name' does not follow the naming convention"),
                                                    (3, "class name 'lower_class' does not follow the naming convention")]


def test_imports_after_regex_literal_with_backtick_are_found():
    code = "const re = /`/;\nimport after from './after';\nconst dep = require('./dep');\nconst t = `x`;\n"
    assert extract_js_imports(code) == [("./after", 2), ("./dep", 3)]


def test_regex_literal_contents_are_masked():
    code = "const re = /function fake() {}/;\nconst other = /class Fake {}/g;\nfunction real() {}\n"
    assert [name for name, _ in js_function_names(code)] == ["real"]
    assert js_symbols(code)[1] == []
    masked = mask_js(code)
    assert len(masked) == len(code) and masked.count("\n") == code.count("\n")
    assert "fake" not in masked and "Fake" not in masked


@pytest.mark.parametrize("before", ["(", ",", "=", ":", "[", "!", "&", "|", "?", "{", "}", ";", "+", "-", "*", "%",
                                    "<", ">", "~", "^", "return ", "typeof ", "case ", "yield ", "await ", "in ",
                                    "of ", "new ", "delete ", "void ", "throw ", "else ", "do ", "instanceof ", ""])
def test_regex_literal_contexts(before):
    code = f"x {before} /'/g;\nfunction after() {{}}\n" if before else "/'/.test(s);\nfunction after() {}\n"
    _, strings = _mask_js_comments(code)
    start = code.index("/'/")
    assert (start, start + 2) in strings, (before, strings)
    assert [name for name, _ in js_function_names(code)] == ["after"]


@pytest.mark.parametrize("code", [
    "const half = total / 2; const s = 'a/b'; function after() {}\n",
    "const r = (a) / 2 / 3; function after() {}\n",
    "const r = arr[0] / 2 / x; function after() {}\n",
    "const r = 'a' / 2 / 'b'; function after() {}\n",
    "const r = value /2/ 1; function after() {}\n",
    "const r = returned / 2 / 1; function after() {}\n",
    "const r = obj.return / 2 / 1; function after() {}\n",
])
def test_division_is_not_a_regex_literal(code):
    masked, strings = _mask_js_comments(code)
    assert masked == code
    quoted = [code[s:e + 1] for s, e in strings]
    assert all(q[0] in "'\"`" for q in quoted), quoted
    assert [name for name, _ in js_function_names(code)] == ["after"]


@pytest.mark.parametrize("code", [
    "let i = 0;\nconst k = i++ / 2; function hidden() { return 1; } const m = 4 / 2;\n",
    "const k = i-- / 2 / 1; function hidden() {}\n",
    "const k = a[i]++ / 2 / 1; function hidden() {}\n",
    "const k = (x)-- /* note */ / 2 / 1; function hidden() {}\n",
    "const k = $i ++ / 2 / 1; function hidden() {}\n",
    "const k = i /*c*/ ++ / 2 / 1; function hidden() {}\n",
    "const k = x.return ++ / 2 / 1; function hidden() {}\n",
])
def test_slash_after_postfix_increment_is_division(code):
    """Leftover row 5: a / after ++ or -- that follows a name, ) or ] is division (postfix), so the function
    on the same line is not hidden in a regex literal"""
    masked, strings = _mask_js_comments(code)
    assert all(code[s] in "'\"`" for s, _ in strings), strings
    assert [name for name, _ in js_function_names(code)] == ["hidden"]


@pytest.mark.parametrize("code,regex", [
    ("x = y+++/'/.source;\n", "/'/"),
    ("x = + +/'/.source;\n", "/'/"),
    ("x = -- /'/;\n", "/'/"),
    ("x = a -+/'/.source;\n", "/'/"),
    ("function g() { return ++/'/.lastIndex; }\n", "/'/"),
    ("x = typeof ++/'/.lastIndex;\n", "/'/"),
    ("a\n++/'/.lastIndex;\n", "/'/"),
    ("a\r++/'/.lastIndex;\n", "/'/"),
    ("a\u2028++/'/.lastIndex;\n", "/'/"),
])
def test_slash_after_other_plus_and_minus_is_a_regex(code, regex):
    """A prefix ++ or -- (after a keyword or a line break) or a mixed pair: the / starts a regex. A property
    named like a keyword is an operand (see the division cases)"""
    _, strings = _mask_js_comments(code)
    start = code.index(regex)
    assert strings == [(start, start + len(regex) - 1)]


def test_unterminated_regex_on_the_line_is_a_division():
    """Regex literals cannot span lines: with no closing / on the same line, the / is division and does not
    swallow the code that follows"""
    code = "x = /abc\nconst s = 'q';\nfunction after() {}\n"
    _, strings = _mask_js_comments(code)
    assert strings == [(code.index("'q'"), code.index("'q'") + 2)]
    assert [name for name, _ in js_function_names(code)] == ["after"]


@pytest.mark.parametrize("code,regex", [
    ("x = /[/]'/;\n", "/[/]'/"),
    ("x = /\\//;\n", "/\\//"),
    ("x = /[\\]/']/;\n", "/[\\]/']/"),
    ("x = /a\\/b'/i;\n", "/a\\/b'/"),
])
def test_regex_body_escapes_and_classes(code, regex):
    _, strings = _mask_js_comments(code)
    start = code.index(regex)
    assert strings == [(start, start + len(regex) - 1)]


def test_comment_between_operator_and_regex():
    code = "x = /* note */ /'/;\nfunction after() {}\n"
    _, strings = _mask_js_comments(code)
    start = code.index("/'/")
    assert strings == [(start, start + 2)]
    assert [name for name, _ in js_function_names(code)] == ["after"]


def test_line_comment_before_regex_on_next_line():
    code = "x = // note\n  /'/;\nfunction after() {}\n"
    _, strings = _mask_js_comments(code)
    start = code.index("/'/")
    assert strings == [(start, start + 2)]


def test_regex_in_minified_code_does_not_swallow_the_rest():
    code = "var a=/`/g,b=function(){return 1};function c(d){return d/2}import'./side';function e(){}"
    assert [name for name, _ in js_function_names(code)] == ["c", "e"]
    assert extract_js_imports(code) == [("./side", 1)]


# ---------- Pathological inputs: time grows linearly with input length ----------

@pytest.mark.parametrize("unit", ["x=/[", "x=/[\\]", "x=/\\a", "(/a[", "=/" + "a" * 50])
def test_unterminated_regex_attempts_stay_linear(unit):
    """A line full of regex literals that never get started (no closing /, no closing [): four times the input
    takes at most eight times the time (fastest of five, the baseline at least 100 ms), and the large input stays
    under 1 second"""
    def run(code):
        return fastest(_mask_js_comments, code)

    small = unit * (30000 // len(unit))
    t_small, t_large = run(small), run(small * 4)
    assert t_large < 1.0, f"{t_large:.2f}s"
    assert t_large < 8 * max(t_small, 0.1), f"{t_small * 1000:.1f}ms -> {t_large * 1000:.1f}ms"



def test_overlong_regex_literal_is_treated_as_division():
    """Regex literals are recognised up to _JS_REGEX_MAX characters (real code has no regex that long);
    anything longer is treated as division"""
    from headrace.scanner import _JS_REGEX_MAX
    fits = "x = /" + "a" * (_JS_REGEX_MAX - 1) + "/;\n"
    too_long = "x = /" + "a" * _JS_REGEX_MAX + "/;\n"
    assert _mask_js_comments(fits)[1] == [(4, 4 + _JS_REGEX_MAX)]
    assert _mask_js_comments(too_long)[1] == []


REGEX_TOKENS = ["/", "/", "[", "]", "\\", "=", "(", ")", "x", "1", "'", '"', "`", "\n", " ", "*", "+", "return ",
                "a.return ", "//", "/*", "*/", "/[", "]/", "\\/", "\\]", "\\[", ";", "{", "}", ",", "g", "i++"]


# Unterminated regex openings repeated on one line (few ] and newlines): later attempts often land inside a
# range an earlier attempt already matched, exercising the path that reuses match results
UNTERMINATED_TOKENS = {"=/": 5, "(/": 5, "[": 3, "\\": 1, "\\[": 1, "\\/": 2, "\\]": 1, "x": 4, " ": 2, "'": 1,
                       "=/x": 3, "]": 1}


@pytest.mark.parametrize("kind", ["mixed", "unterminated"])
@pytest.mark.parametrize("seed", range(4))
def test_masking_matches_the_character_by_character_reference(seed, kind):
    """The linear implementation (segmented matching, match results reused across attempts) gives exactly
    the same results as the character-by-character reference implementation"""
    import random
    from test_review2_r2_rules_perf import _reference_mask_js, _reference_mask_js_comments
    if kind == "mixed":
        tokens, weights, length = REGEX_TOKENS, None, 80
    else:
        tokens, weights, length = list(UNTERMINATED_TOKENS), list(UNTERMINATED_TOKENS.values()), 200
    rng = random.Random(2000 + seed)
    for _ in range(400):
        code = "".join(rng.choices(tokens, weights, k=rng.randint(1, length)))
        assert _mask_js_comments(code) == _reference_mask_js_comments(code), code
        assert mask_js(code) == _reference_mask_js(code), code
