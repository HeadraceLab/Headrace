"""Review round 8, E2-4 (continued): matching declarations on masked code does not make the scanner
noticeably slower.

The declaration and import regexes used to start with the lookbehind (?<![\\w$.]), so re could not locate
candidates by a literal prefix and tried every position; they now start with the keyword literal and then
check the preceding character with a fixed-width lookbehind (the same form as scanner._word).
The matches must be exactly the same as with the original form (compared against each original regex), and
noticeably faster. Comments and strings are scanned only once (parse_js_symbols).
"""
import random
import re

import pytest

from headrace import scanner
from headrace.checkers import base
from _timing import fastest as _best, in_turn

_IDENT = r"[A-Za-z_$\u00c0-\uffff][\w$\u00c0-\uffff]*"
# Declaration regexes before the fix: this round extends them (generics, type annotations, parentheses in
# parameters), and not a single declaration they used to find may be lost
ORIGINAL = {
    "JS_FUNCTION_DECL": re.compile(
        r"(?<![\w$.])function\s*\*?\s*(" + _IDENT + r")\s*\("
        r"|(?<![\w$.])(?:const|let|var)\s+(" + _IDENT + r")\s*=\s*(?:async\s+)?"
        r"(?:function\b|\([^()]*\)\s*(?::[^=;]+)?=>|" + _IDENT + r"\s*=>)"),
    "JS_CLASS_DECL": re.compile(r"(?<![\w$.])class\s+(" + _IDENT + r")"),
    "JS_CONST_DECL": re.compile(r"(?<![\w$.])const\s+(" + _IDENT + r")\s*="),
}
_KEYWORD_FIRST = re.compile(r"(\w+)\(\?<!\[\\w\$\.\]\1\)")


def _lookbehind_first(pattern):
    """The "lookbehind first" form of the same regex (its form before the rewrite): same semantics, used to
    compare results and speed"""
    return re.compile(_KEYWORD_FIRST.sub(lambda m: r"(?<![\w$.])" + m.group(1), pattern.pattern))


# Import regexes before the fix (the original form of scanner._JS_IMPORT_PATTERNS)
REFERENCE_IMPORTS = [
    re.compile(r"(?<![.\w$])import\s+(?:type\s+)?[\w*$\s{},]+?\s+from\s*(['\"])([^'\"\n]+)\1"),
    re.compile(r"(?<![.\w$])import\s*(['\"])([^'\"\n]+)\1"),
    re.compile(r"(?<![.\w$])export\s+(?:type\s+)?(?:\*(?:\s+as\s+[\w$]+)?|\{[^}]*\})\s*from\s*(['\"])([^'\"\n]+)\1"),
    re.compile(r"(?<![.\w$])(?:import|require)\s*\(\s*(['\"`])([^'\"`\n]+)\1\s*\)"),
]

TOKENS = ["function", "function*", "function ", " f", "(", ")", "() => 1", "=>", "=", " = ", "const", "let", "var",
          "class", " K", " ", "\n", "\t", ".", "$", "_", "a", "x1", "é", "async ", ":", ": T", ";", "{", "}",
          "obj.function f(", "$class A", "_const b = 1", "classy B", "const c = d => d", "let e = (f, g) => h",
          "var i = function () {}", "const J = (1 + 2)", "const k: Foo = () => 1", "functionén(", "éconst x = 1"]


def _corpus(seed):
    rng = random.Random(seed)
    for _ in range(400):
        yield "".join(rng.choice(TOKENS) for _ in range(rng.randint(1, 50)))


def _matches(pattern, text):
    return [(next((g for g in m.groups() if g), None), m.start()) for m in pattern.finditer(text)]


@pytest.mark.parametrize("name", sorted(ORIGINAL))
def test_keyword_first_rewrite_matches_exactly_like_the_lookbehind_first_form(name):
    pattern = getattr(base, name)
    slow = _lookbehind_first(pattern)
    assert slow.pattern != pattern.pattern
    for seed in range(3):
        for text in _corpus(seed):
            assert _matches(pattern, text) == _matches(slow, text), text


STATEMENTS = ["function plain(a) {}", "function* gen() {}", "export function exported(x) { return x }",
              "const arrow = (a, b) => a + b", "let single = x => x", "var expr = function () {}",
              "const asyncArrow = async (a) => a", "const typed = (a: number): string => String(a)",
              "const value = (1 + 2)", "let pair = (a, b)", "const NAME = 'x'", "class Thing {}",
              "const obj = { method() {} }", "const call = run(() => 1)", "let count: number",
              "const handler: Handler = (req) => req", "const later = async <T>(v: T) => v",
              "function generic<T>(v: T) {}", "const deep = (a = f(g(1))) => a", "x = (y) => y",
              "// const commented = () => 1", "const s = 'function inString() {}'"]


def _statements(seed):
    """Code made of complete statements (separated by semicolons or newlines), used to confirm that
    everything found before is still found"""
    rng = random.Random(seed)
    for _ in range(300):
        parts = [rng.choice(STATEMENTS) + rng.choice([";", "", ";\n", "\n"]) for _ in range(rng.randint(1, 12))]
        yield "\n".join(parts)


@pytest.mark.parametrize("name", sorted(ORIGINAL))
def test_extended_patterns_keep_every_original_match(name):
    """The extension only adds matches: every declaration found before the fix (name and position) is still
    found; the class and constant regexes keep their semantics"""
    pattern = getattr(base, name)
    for seed in range(3):
        for text in _statements(seed):
            new, old = _matches(pattern, text), _matches(ORIGINAL[name], text)
            if name == "JS_FUNCTION_DECL":
                assert set(old) <= set(new), text
            else:
                assert new == old, text


@pytest.mark.parametrize("seed", range(3))
def test_rewritten_import_patterns_match_exactly_like_the_originals(seed):
    assert len(scanner._JS_IMPORT_PATTERNS) == len(REFERENCE_IMPORTS)
    for text in _corpus(seed):
        for new, old in zip(scanner._JS_IMPORT_PATTERNS, REFERENCE_IMPORTS):
            assert [(m.start(), m.group(2)) for m in new.finditer(text)] == \
                [(m.start(), m.group(2)) for m in old.finditer(text)], text


def _sample_code(size=600_000):
    unit = ("export function handler{i}(req, res) {{\n  const value{i} = (req.a + {i});\n"
            "  return res.send(value{i});\n}}\nconst helper{i} = (a, b) => a + b;\n"
            "class Model{i} extends Base {{\n  method() {{ return this.x; }}\n}}\n"
            "module.exports.item{i} = item{i};\nconst dep{i} = require('./dep{i}');\n"
            "import thing{i} from './thing{i}';\nexport {{ handler{i} }} from './h{i}';\n")
    parts, total, i = [], 0, 0
    while total < size:
        part = unit.format(i=i)
        parts.append(part)
        total += len(part)
        i += 1
    return "".join(parts)


def test_declaration_matching_is_much_faster_than_the_lookbehind_first_form():
    masked = base.mask_js(_sample_code())
    patterns = [getattr(base, name) for name in sorted(ORIGINAL)]
    slow = [_lookbehind_first(p) for p in patterns]
    new, old = in_turn(lambda: [list(p.finditer(masked)) for p in patterns],
                       lambda: [list(p.finditer(masked)) for p in slow])
    assert [len(list(p.finditer(masked))) for p in patterns] == [len(list(p.finditer(masked))) for p in slow]
    assert new < old * 0.5, f"new form {new * 1000:.1f}ms, original form {old * 1000:.1f}ms"


def test_import_matching_is_much_faster_than_the_original_patterns():
    masked = scanner._mask_js_comments(_sample_code())[0]
    new, old = in_turn(lambda: [list(p.finditer(masked)) for p in scanner._JS_IMPORT_PATTERNS],
                       lambda: [list(p.finditer(masked)) for p in REFERENCE_IMPORTS])
    assert [len(list(p.finditer(masked))) for p in scanner._JS_IMPORT_PATTERNS] == \
        [len(list(p.finditer(masked))) for p in REFERENCE_IMPORTS]
    assert new < old * 0.5, f"new form {new * 1000:.1f}ms, original form {old * 1000:.1f}ms"


def test_one_pass_parse_matches_the_separate_functions():
    """parse_js_symbols scans comments and strings only once, with the same results as calling js_symbols
    and extract_js_imports separately"""
    code = _sample_code(20_000) + "// function fake() {}\nconst s = 'import x from \"no\"';\n"
    functions, classes, imports = scanner.parse_js_symbols(code)
    assert (functions, classes) == base.js_symbols(code)
    assert imports == scanner.extract_js_imports(code)


# ---------- Pathological inputs: time grows linearly with input length ----------

# The small inputs; the large ones are four times as long (the same length as the large inputs had before the
# repository rule for timing tests)
PATHOLOGICAL = {
    "annotation-without-assignment": "let x: " * 2000,
    "return-annotation-without-arrow": "const f = (a): " * 2000,
    "many-functions-on-one-line": "function a(){}" * 10000,
    "unbalanced-parens": "const a = (" * 10000,
    "unbalanced-generics": "function f<" * 10000,
}


@pytest.mark.parametrize("kind", sorted(PATHOLOGICAL))
def test_pathological_inputs_stay_linear(kind):
    """Four times the input in at most eight times the time (fastest of five, the baseline at least 100 ms;
    quadratic would be sixteen times); the large input stays under 1 second"""
    small = PATHOLOGICAL[kind]
    large = small * 4

    def run(code):
        return _best(lambda: (scanner.parse_js_symbols(code), base.js_declarations(code, base.JS_CONST_DECL)))

    t_small, t_large = run(small), run(large)
    assert t_large < 1.0, f"{t_large:.2f}s"
    assert t_large < 8 * max(t_small, 0.1), f"{t_small * 1000:.1f}ms -> {t_large * 1000:.1f}ms"

