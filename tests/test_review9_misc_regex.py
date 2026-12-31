"""Review round 9 supplement (9d): quadratic (or even higher-order) backtracking in several regexes of the scanner
and the checkers.

When two variable quantifiers that can match whitespace have an optional token between them (or are directly
adjacent), and a keyword is followed by a long run of whitespace and then something unexpected, re tries every
way of splitting that run between the two quantifiers:
- \\s+&?\\s* in scanner._PHP_FUNCTION, \\s*(\\()?\\s* in _PHP_INCLUDE and \\s*(?(1)\\))\\s* after the string,
  \\s*\\*?\\s* in checkers.base.JS_FUNCTION_DECL and the type annotation [^=;\\n]{1,300}?\\s*=: quadratic in the
  whitespace length;
- \\s+(?:type\\s+)?[\\w*$\\s{},]+?\\s+from in scanner._JS_IMPORT_PATTERNS[0]: cubic;
- \\s+(?:static\\s+)?[\\w.\\s]{1,500}?(?:\\.\\s*\\*)?\\s*; in scanner._JAVA_IMPORT: quadratic times 500;
- \\s*(?:name\\s*(?:<…>)?)?\\s* in scanner._CF_CLASS["cpp"], \\s*(?:<…>)?\\s*:: and ::\\s*)*~?\\s* in _CF_NAME;
- \\s*(?:<…>\\s*)?(?:[\\w<>?,* .]{0,200}\\.)? in scanner._KOTLIN_FUN: the receiver type is capped at 200, so it is
  still linear, but when fun is followed by a long run of spaces, every split tries the receiver for 200
  characters.
PHP, JS and Java files have no size limit; 1 MB of whitespace took tens of minutes to days, and the MCP server's
time ran out of control when scanning untrusted repositories.
(The two C++ regexes apply to declaration headers whose whitespace is already collapsed and cannot actually be
triggered; they have the same form and were fixed along with the rest.)

The fix: merge the optional token with the whitespace after it into one group (such as \\s+(?:&\\s*)?), or use
assertions to restrict where the quantifiers can stop to the positions where the old pattern actually stopped.
Each is confirmed here: all matches agree with the old pattern (positions, group contents and group positions);
time is linear in the whitespace length (64K → 256K in at most eight times the time, the baseline counted as at
least 100 milliseconds, after escalation steps that bound the small sizes); a single file of 1 MB of whitespace takes
under 1 second (the test limit; in practice mostly under 0.1 seconds). Every timing takes the fastest of 5 runs, the
repository's rule for timing tests, so there are no false alarms on fully loaded or slower machines.
"""
import random
import re

import pytest

from headrace import scanner
from headrace.checkers import base
from _timing import fastest as _fastest, in_turn

# ---------- old patterns (verbatim source before the fix; unchanged parts refer to the module constants) ----------

# The name character class (Unicode whitespace excluded since 9e, see test_review9_misc_unicode_ws.py; the random
# fragments here contain no such whitespace)
_OLD_JS_IDENT = r"[A-Za-z_$\u00c0-\uffff][\w$\u00c0-\uffff]*"
_OLD_JS_FUNCTION_VALUE = (r"(?:[ \t]*:[^=;\n]{1,%d}?)?\s*=\s*(?:async\s+)?" % base._TS_ANNOTATION_MAX
                          + r"(?:function\b|(?:" + base._TS_GENERIC + r"\s*)?" + base._JS_PARENS
                          + r"\s*(?::[^=;]{1,%d})?=>|" % base._TS_ANNOTATION_MAX + _OLD_JS_IDENT + r"\s*=>)")
OLD = {
    "php_function": re.compile(scanner._word("function") + r"\s+&?\s*([A-Za-z_]\w*)\s*\("),
    "php_include": re.compile(
        r"\b(?:require|include)(?:_once)?\b\s*(\()?\s*('[^'\n]*'|\"[^\"\n]*\")\s*(?(1)\))\s*(?:;|$)", re.MULTILINE),
    "js_function": re.compile(
        # (?=[\s*]): function is the keyword only when white space or * follows it (ruling D11.5 of the designer's round)
        base._js_keyword("function") + r"(?=[\s*])\s*\*?\s*(" + _OLD_JS_IDENT + r")\s*(?:" + base._TS_GENERIC + r"\s*)?\("
        + "".join("|" + base._js_keyword(kw) + r"\s+(" + _OLD_JS_IDENT + ")" + _OLD_JS_FUNCTION_VALUE
                  for kw in ("const", "let", "var"))),
    "js_import": re.compile(
        scanner._js_keyword("import") + r"\s+(?:type\s+)?[\w*$\s{},]+?\s+from\s*(['\"])([^'\"\n]+)\1"),
    "java_import": re.compile(
        r"(?:^|(?<=[;{}]))[ \t]*import\s+(?:static\s+)?([\w.\s]{1,500}?(?:\.\s*\*)?)\s*;", re.MULTILINE),
    "cpp_class": re.compile(
        r"^(?:typedef\s+|export\s+)?(?:class|struct|union|enum(?:\s+(?:class|struct))?)\b"
        r"(?:\s+(?:alignas\s*\([^)]*\)|__declspec\s*\([^)]*\)|\[\[[^\]]*\]\]|[A-Z_][A-Z0-9_]*(?=\s+\w)))*"
        r"\s*(?:([A-Za-z_]\w*(?:\s*::\s*[A-Za-z_]\w*)*)\s*(?:<[^{]*>)?)?\s*(?:final\b\s*)?(?::[^{]*)?$"),
    "cf_name": re.compile(r"((?:[A-Za-z_]\w*\s*(?:<[^()]*?>)?\s*::\s*)*~?\s*[A-Za-z_]\w*)\s*$"),
    "kotlin_fun": re.compile(scanner._word("fun") + r"\b(?!\s+interface\b)\s*(?:<(?:[^<>]|<[^<>]{0,200}>){0,200}>\s*)?"
                             r"(?:[\w<>?,* .]{0,200}\.)?([A-Za-z_]\w*|`[^`\n]+`)\s*\("),
}
CURRENT = {
    "php_function": scanner._PHP_FUNCTION,
    "php_include": scanner._PHP_INCLUDE,
    "js_function": base.JS_FUNCTION_DECL,
    "js_import": scanner._JS_IMPORT_PATTERNS[0],
    "java_import": scanner._JAVA_IMPORT,
    "cpp_class": scanner._CF_CLASS["cpp"],
    "cf_name": scanner._CF_NAME,
    "kotlin_fun": scanner._KOTLIN_FUN,
}
# _CF_CLASS is used with match and _CF_NAME with search from a given position, so besides finditer both usages
# are compared one by one

# ---------- equivalence: real and random fragments ----------

REAL = {
    "php_function": [
        "<?php\nfunction foo($a) {}\nfunction &getRef() {}\nfunction & spaced () {}\n",
        "public static function bar(): void {}\n$f = function ($x) use ($y) {};\nfunction\n\tmulti\n(\n) {}\n",
        "class A { function __construct() {} private function &x () {} }\nfunction 1bad() {}\nfunction ok_2($a){}",
    ],
    "php_include": [
        "<?php\nrequire 'a.php';\nrequire_once \"b/c.php\";\ninclude('d.php');\ninclude_once ( 'e.php' ) ;\n",
        "require __DIR__ . '/f.php';\nrequire \"$dir/g.php\";\nrequire('h.php')\ninclude 'i.php'\r\nrequire ('j.php';\n",
        "if ($x) require 'k.php'; else include(\"l.php\");\nrequire_once('m.php')  ;  include  'n.php'  \n",
    ],
    "js_function": [
        "function foo(a, b) {}\nfunction* gen() {}\nfunction *gen2 () {}\nasync function load<T>(x: T) {}\n",
        "const f = () => 1;\nconst g = async (a) => a;\nlet h: Handler = function () {};\nvar i = x => x * 2;\n",
        "const j: (a: number) => string = (a) => String(a);\nconst k = <T,>(x: T): T => x;\nlet m: T\n= () => 1;\n",
        "export default function () {}\nobj.function f() {}\nconst n: = 1;\nconst o:  \n  = function* () {};\n",
    ],
    "js_import": [
        "import x from 'x';\nimport type { A } from \"./a\";\nimport * as ns from 'ns';\nimport d, { e as f } from '../e';\n",
        "import {\n  a,\n  b,\n} from 'multi';\nimport 'side-effect';\nimport   from 'odd';\nimport type from 'type';\n",
        "import from from 'f';\nimport a from 'm\nx';\nconst x = 1; import y\nfrom\n'y';\nimport z from `t`;\n",
    ],
    "java_import": [
        "package a.b;\nimport java.util.List;\nimport static org.junit.Assert.*;\nimport java.util .Map ;\n",
        "import a.b.C;import d.e.F;\n{ import x.y; }\nimport  ;\nimport static ;\nimport static .*;\nimport  .*;\n",
        "  import java . util . * ;\nimport\n\tcom.example\n\t.Thing;\nimport a.b.C\nclass X {}\n",
    ],
    "cpp_class": [
        "class A", "class A : public B", "struct FOO_API Bar final : Base", "class alignas(16) V", "enum class Color : int",
        "class N::M<T>", "union U", "typedef struct S", "class [[nodiscard]] R", "struct __declspec(dllexport) D",
        "export class E", "enum struct F", "class", "class final", "class A final", "class A<T> final : B<T>",
        "class A(", "struct X { int y", "class  A  :  B", "class A < T >",
    ],
    "cf_name": [
        "int main", "void A::f", "A::~A", "~A", "static std::vector<int> ns::Foo<T>::bar", "operator", "Foo",
        "virtual void f", "a :: b", "A<T> :: ~ A", " x", "int  f ", "a::", "x(", "~ ~a", "N<a,b>::M<c>::f",
    ],
    "kotlin_fun": [
        "fun main() {}\nfun <T> List<T>.second(): T = this[1]\nsuspend fun load(id: Int) {}\nfun `a test`() {}\n",
        "fun String.pad(n: Int) = this\nfun <K, V> Map<K, V>.inverse() = 1\nfun interface Runner { fun run() }\n",
        "private fun  spaced ( ) {}\nfun\n  multiline(\n) {}\nfun List<T>?.orEmpty() {}\nfun a . b . c () {}\nfun 1x() {}\n",
    ],
}


def _ws(rng, allow_empty=True):
    return rng.choice(["", " ", "  ", "\t", "\n", " \n ", "   ", " \t"] if allow_empty else
                      [" ", "  ", "\t", "\n", " \n ", "   "])


def _opt(rng, text, p=0.5):
    return text if rng.random() < p else ""


SKELETONS = {
    "php_function": lambda r: "function" + _ws(r) + _opt(r, "&" + _ws(r)) + r.choice(["foo", "_a1", "1x", ""])
    + _ws(r) + _opt(r, "(", 0.8),
    "php_include": lambda r: r.choice(["require", "include", "require_once", "include_once"]) + _ws(r)
    + _opt(r, "(" + _ws(r)) + r.choice(["'a.php'", '"b.php"', "''", '"$v.php"', "'a\nb'"]) + _ws(r)
    + _opt(r, ")" + _ws(r)) + r.choice([";", "", "\n", "x", ");"]),
    "js_function": lambda r: r.choice([
        "function" + _ws(r) + _opt(r, "*" + _ws(r)) + r.choice(["foo", "$a", "é", "", "1"]) + _ws(r)
        + _opt(r, "<T>" + _ws(r)) + _opt(r, "(", 0.8),
        r.choice(["const", "let", "var"]) + _ws(r, False) + r.choice(["f", "$g"]) + _ws(r)
        + _opt(r, ":" + r.choice(["", " ", "\t", " \n", " T", " a: b ", " T  \n ", " (a)=>b", " X<Y>", " :", ": "]))
        + _ws(r) + _opt(r, "=", 0.85) + _ws(r) + _opt(r, "async" + _ws(r, False))
        + r.choice(["function", "(a, b)" + _ws(r) + _opt(r, ": T") + "=>", "x" + _ws(r) + "=>", "<T>(x)=>", "1"])]),
    "js_import": lambda r: "import" + _ws(r) + _opt(r, "type" + _ws(r))
    + r.choice(["x", "{ a, b }", "* as ns", "x, { y }", "{a,\n b}", "", "from", "type"])
    + _ws(r) + _opt(r, "from", 0.85) + _ws(r) + r.choice(["'m'", '"./n"', "'m", "`t`", "'a\nb'", "x"]) + _opt(r, ";"),
    "java_import": lambda r: r.choice(["", "\n", ";", "{", "}"]) + _ws(r) + "import" + _ws(r) + _opt(r, "static" + _ws(r))
    + r.choice(["a.b.C", "a . b", "", ".", "x", "static", "a\n.b"])
    + _opt(r, _ws(r) + "." + _ws(r) + "*") + _ws(r) + _opt(r, ";", 0.85),
    "cpp_class": lambda r: _opt(r, r.choice(["typedef ", "export "]))
    + r.choice(["class", "struct", "union", "enum", "enum class", "enum  struct"])
    + _opt(r, _ws(r, False) + r.choice(["alignas(8)", "__declspec(dllexport)", "[[nodiscard]]", "FOO_API", "alignas (16)"]))
    + _ws(r) + _opt(r, r.choice(["A", "a::B", "N :: M", "X1", "final"])) + _ws(r) + _opt(r, "<T>") + _ws(r)
    + _opt(r, "final" + _ws(r)) + _opt(r, ": public B"),
    "cf_name": lambda r: _opt(r, r.choice(["int ", "void ", "~", " "]))
    + _opt(r, r.choice(["A", "ns", "a1"]) + _ws(r) + _opt(r, "<T>") + _ws(r) + "::" + _ws(r))
    + _opt(r, "~" + _ws(r)) + r.choice(["f", "Foo", "_g", "1", ""]) + _ws(r) + _opt(r, r.choice(["(", "x", "::"]), 0.2),
}
SKELETONS["kotlin_fun"] = lambda r: (
    r.choice(["", "private ", "suspend ", "x."]) + "fun" + r.choice(["", " ", "  ", "\t", "\n", " " * r.randint(1, 4)])
    + _opt(r, "<T>" + _ws(r)) + _opt(r, r.choice(["String.", "Map<K, V>.", "a.b.", " .", "List<T>?.", "x . ", ". "]))
    + r.choice(["foo", "`a b`", "_x", "1", "", "interface", "bar"]) + _ws(r) + _opt(r, "(", 0.8))
NOISE = [" ", "\n", "\t", ";", "(", ")", ".", "*", "'", "x", "::", "<", ">", "&"]


def _fragments(name, count, seed):
    """Nearly valid fragments built from skeletons; half of them then get random deletions, insertions or a
    repeated stretch"""
    rng = random.Random(seed)
    make = SKELETONS[name]
    for _ in range(count):
        text = rng.choice(["", " ", "\n", "x "]).join(make(rng) for _ in range(rng.randint(1, 3)))
        if rng.random() < 0.5:
            for _ in range(rng.randint(1, 2)):
                if not text:
                    break
                i = rng.randrange(len(text))
                op = rng.random()
                if op < 0.3:
                    text = text[:i] + text[i + 1:]
                elif op < 0.6:
                    text = text[:i] + rng.choice(NOISE) + text[i:]
                else:
                    j = rng.randrange(i, len(text) + 1)
                    text = text[:j] + text[i:j] + text[j:]
        yield text


def _all_matches(name, pattern, text):
    def describe(m):
        if m is not None and name == "kotlin_fun":
            # The current pattern also captures the receiver (in named groups): the match and the name are compared
            group = "name" if "name" in pattern.groupindex else 1
            return m.span(), m.group(group), m.span(group)
        return None if m is None else (m.span(), m.groups(), [m.span(i) for i in range(1, pattern.groups + 1)])
    found = [describe(m) for m in pattern.finditer(text)]
    if name == "cpp_class":
        found.append(describe(pattern.match(text)))
    if name == "cf_name":
        found += [describe(pattern.search(text, pos)) for pos in range(len(text) + 1)]
    return found


def _assert_same(name, text):
    assert _all_matches(name, CURRENT[name], text) == _all_matches(name, OLD[name], text), repr(text)


# Both sides of the length caps: the Java path (500 characters) and the JS type annotation (300 characters)
LIMITS = {
    "java_import": ["import " + body + tail + ";" for n in (498, 499, 500, 501) for body, tail in (
        ("a" * n, ""), ("a" * n, " "), ("a" + " " * (n - 1), ""), ("a" + " " * (n - 2) + "b", " "),
        ("a." * (n // 2) + "b", ""), ("a" * n, ".*"), ("a" * (n - 1), " . *"), ("static " + "a" * (n - 7), ""))]
    + ["import static " + "a" * n + ";" for n in (499, 500, 501)] + ["import " + " " * n + ";" for n in (2, 499, 500, 501)],
    "js_function": ["const f:" + body + " = () => 1" for n in (299, 300, 301) for body in (
        "a" * n, " " * n, " " + "a" * (n - 1), "a" * (n - 1) + " ", " a" + " " * (n - 2))]
    + ["let g:" + " " * n + "\n= x => x" for n in (298, 299, 300, 301)],
}


@pytest.mark.parametrize("name", sorted(LIMITS))
def test_rewritten_pattern_keeps_the_length_limits(name):
    hits = 0
    for text in LIMITS[name]:
        _assert_same(name, text)
        hits += any(OLD[name].finditer(text))
    assert 0 < hits < len(LIMITS[name]), "around the caps, some inputs should match and some should not"


@pytest.mark.parametrize("name", sorted(OLD))
def test_rewritten_pattern_matches_real_code_like_before(name):
    hits = 0
    for text in REAL[name]:
        _assert_same(name, text)
        hits += any(CURRENT[name].finditer(text))
    assert hits, "the real fragments should contain matches"


@pytest.mark.parametrize("name", sorted(OLD))
def test_rewritten_pattern_matches_random_fragments_like_before(name):
    count = 600 if name == "cf_name" else 2000
    hits = 0
    for text in _fragments(name, count, seed=sorted(OLD).index(name) + 9):
        _assert_same(name, text)
        hits += any(OLD[name].finditer(text))
    assert hits > count // 10, f"too few matches in the random fragments ({hits}) for the comparison to mean anything"


# ---------- time: linear in whitespace; 1 MB of whitespace under 1 second (test limit); best of 5 ----------

# Unicode whitespace that falls inside the JS name character class (U+00C0 and up: U+3000, U+2028), and mixed
# whitespace (including NBSP, U+2003, \r)
WHITESPACE = {"space": " ", "tab": "\t", "newline": "\n", "ideographic": "\u3000", "line-separator": "\u2028",
              "mixed": " \t\n\u3000\u2028\u00a0\u2003\r"}


def _spaces(ws, n):
    """About n characters of whitespace (mixed whitespace cycles through its characters in order)"""
    unit = WHITESPACE[ws]
    return (unit * (n // len(unit) + 1))[:n]
# (prefix, tail): the prefix is followed by N whitespace characters, and the tail makes the match fail (or succeed,
# but only at the very end)
ATTACKS = {
    "php_function": [("function", "x"), ("function &", "x"), ("function foo", "x")],
    "php_include": [("require", "x"), ("require 'a'", "x"), ("include_once(", "x")],
    "js_function": [("function", "x"), ("function*", "x"), ("const x:", "y"), ("let x: T", "y")],
    "js_import": [("import", "x"), ("import type", "x"), ("import a", "x")],
    "java_import": [("import", "x"), ("import static", "x"), ("import a", "x"), ("import a.", "*x")],
    "cpp_class": [("class", "("), ("class A", "("), ("class FOO", "(")],
    "cf_name": [("a", "("), ("a::", "("), ("a<T>", "(")],
    "kotlin_fun": [("fun", "x"), ("fun <T>", "x"), ("fun a", "x")],
}
LINEAR_CASES = [pytest.param(name, prefix, tail, ws, id=f"{name}-{prefix}-{ws}")
                for name, attacks in sorted(ATTACKS.items()) for prefix, tail in attacks for ws in WHITESPACE]
# Sizes escalate step by step: a linear pattern takes only a few milliseconds at 64K; quadratic takes tenths of a
# second at 16K to 64K, and cubic takes tenths of a second already at 1K
_ESCALATION = (1 << 10, 1 << 12, 1 << 14, 1 << 16)
_ESCALATION_LIMIT = 0.05
# A timing below this is scheduling noise rather than a measure of the pattern, so it serves as no baseline
# (quadratic behavior takes seconds at these sizes and is caught by the escalation limits and the 1 MB limit)
RATIO_FLOOR = 0.1
# Four times the input: a linear pattern takes about four times as long, a quadratic one sixteen times
RATIO_BOUND = 8


def _runner(name):
    pattern = CURRENT[name]
    if name == "cpp_class":
        return pattern.match
    if name == "cf_name":
        # In real use it searches the last _CF_NAME_WINDOW characters of the declaration header; retrying from every
        # starting point is inherently quadratic in the window length, but the window is capped and the header's
        # whitespace is already collapsed. Only backtracking over whitespace splits at a single starting point is
        # examined here
        return pattern.match
    return lambda text: list(pattern.finditer(text))


def _assert_not_superlinear(func, make):
    """Catch quadratic and cubic behavior at small sizes first (otherwise the large sizes would run for tens of
    minutes), then compare 64K with 256K"""
    for size in _ESCALATION:
        took = _fastest(func, make(size))
        assert took < _ESCALATION_LIMIT, f"{size} whitespace characters took {took * 1000:.0f}ms"
    small, large = _fastest(func, make(1 << 16)), _fastest(func, make(1 << 18))
    assert large < RATIO_BOUND * max(small, RATIO_FLOOR), f"64K {small * 1000:.2f}ms → 256K {large * 1000:.2f}ms"


@pytest.mark.parametrize("name, prefix, tail, ws", LINEAR_CASES)
def test_rewritten_pattern_is_linear_in_whitespace(name, prefix, tail, ws):
    _assert_not_superlinear(_runner(name), lambda n: prefix + _spaces(ws, n) + tail)


def _php(code):
    return scanner.parse_php_source("<?php\n" + code)


def _java(code):
    return scanner._parse_c_family(code, "java")


# Parsing a whole file (masking comments and strings, extracting symbols): a single file with 1 MB of whitespace
WHOLE_FILE = [
    pytest.param(_php, "function", "x", id="php-function"),
    pytest.param(_php, "function &", "x", id="php-function-ref"),
    pytest.param(_php, "require", "x", id="php-include-before-path"),
    pytest.param(_php, "require 'a.php'", "x", id="php-include-after-path"),
    pytest.param(scanner.parse_js_symbols, "function", "x", id="js-function"),
    pytest.param(scanner.parse_js_symbols, "const x:", "y", id="js-annotation"),
    pytest.param(base.js_function_names, "function", "x", id="js-function-names"),
    pytest.param(scanner.parse_js_symbols, "import", "x", id="js-import"),
    pytest.param(scanner.parse_js_symbols, "import a", "x", id="js-import-clause"),
    pytest.param(_java, "import", "x", id="java-import"),
    pytest.param(_java, "import static", "x", id="java-import-static"),
    pytest.param(scanner.parse_kotlin_source, "fun", "x", id="kotlin-function"),
    pytest.param(_runner("cpp_class"), "class A", "(", id="cpp-class-header"),
    pytest.param(_runner("cf_name"), "a::", "(", id="cpp-function-name"),
]


@pytest.mark.parametrize("ws", ["space", "mixed"])
@pytest.mark.parametrize("parse, prefix, tail", WHOLE_FILE)
def test_one_megabyte_of_whitespace_takes_linear_time(parse, prefix, tail, ws):
    make = lambda n: prefix + _spaces(ws, n) + tail  # noqa: E731
    """_assert_not_superlinear, then 256K against 1 MB on the same terms, taken in turn (AZL-41: in place of an absolute bound, which a matrix lane's load comes within a factor of three of)"""
    _assert_not_superlinear(parse, make)
    quarter, whole = make(1 << 18), make(1 << 20)
    took_quarter, took_whole = in_turn(lambda: parse(quarter), lambda: parse(whole))
    assert took_whole < RATIO_BOUND * max(took_quarter, RATIO_FLOOR), \
        f"256K {took_quarter * 1000:.2f}ms → 1 MB of whitespace {took_whole * 1000:.2f}ms"


@pytest.mark.parametrize("annotation", [":", ": T", ":\t(a) => b"])
@pytest.mark.parametrize("ws", ["newline", "space", "tab"])  # for Unicode whitespace see test_review9_misc_unicode_ws.py
def test_type_annotation_before_whitespace_costs_about_as_much_as_none(annotation, ws):
    """The type annotation is capped at 300 characters, so the old pattern is still linear, but every starting point
    rescans the following whitespace 300 times (about 0.6 seconds for 1 MB, 2.3 seconds for 4 MB): four times the
    whitespace with an annotation takes at most eight times as long as without one, the fastest of five runs each,
    with the baseline counted as at least 100 milliseconds (about 5 and 15 milliseconds measured for 1 MB without
    and 4 MB with)"""
    run = _runner("js_function")
    plain = _fastest(run, "const x" + WHITESPACE[ws] * (1 << 20) + "y")
    annotated = _fastest(run, "const x" + annotation + WHITESPACE[ws] * (1 << 22) + "y")
    assert annotated < RATIO_BOUND * max(plain, RATIO_FLOOR), (
        f"1 MB without annotation {plain * 1000:.2f}ms, 4 MB with annotation {annotated * 1000:.2f}ms")


@pytest.mark.parametrize("prefix", ["fun", "fun <T>", "private fun"])
def test_kotlin_receiver_after_spaces_costs_about_as_much_as_after_tabs(prefix):
    """The receiver type is capped at 200, so the old pattern is still linear: when fun is followed by a long run of
    spaces, every whitespace split tries the receiver (which may contain spaces but not tabs) for 200 characters,
    an order of magnitude slower than the same length of tabs (about 1.2 seconds for 4 MB of spaces): four times
    the length in spaces takes at most eight times as long as in tabs, the fastest of five runs each, with the
    baseline counted as at least 100 milliseconds (about 60 and 140 milliseconds measured for 1 MB of tabs and 4 MB
    of spaces)"""
    run = _runner("kotlin_fun")
    tabs = _fastest(run, prefix + "\t" * (1 << 20) + "x")
    spaces = _fastest(run, prefix + " " * (1 << 22) + "x")
    assert spaces < RATIO_BOUND * max(tabs, RATIO_FLOOR), (
        f"1 MB of tabs {tabs * 1000:.2f}ms, 4 MB of spaces {spaces * 1000:.2f}ms")


@pytest.mark.parametrize("unit", ["const x: ", "let a: T ", "var v:\t", "const f: (a: A) => B; "])
def test_repeated_type_annotations_are_not_slower_than_main(unit):
    """The type annotation is capped at 300 characters: when something like `const x: ` repeats many times, every
    starting point tries the following annotation for 300 characters (linear, with a large constant). The
    assertion (?:(?<!\\s)|(?<=:\\s)) that 9d added for long runs of whitespace costs an extra check per character
    tried, making this shape 2.3 times slower than main; the current pattern must not be more than 40% slower than
    main (OLD, with no assertion after the annotation)"""
    text = unit * ((1 << 18) // len(unit))
    current, main = in_turn(lambda: list(base.JS_FUNCTION_DECL.finditer(text)),
                            lambda: list(OLD["js_function"].finditer(text)))

    assert current <= 1.4 * main, f"main {main * 1000:.1f}ms, now {current * 1000:.1f}ms"
