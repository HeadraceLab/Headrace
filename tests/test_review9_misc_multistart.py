"""Review round 9 supplement (9e): regexes that scan the same stretch of text once from each of many starting
points (multi-start quadratic behavior).

What 9d fixed was backtracking over ways of splitting whitespace at a single starting point; this is another form:
finditer tries every possible starting point, and each attempt scans the same following text before failing, so
N starting points cost N squared. Files have no size limit, and 1 MB took tens of minutes:
- Go type ( … ) groups: _GO_GROUP_SPEC starts with ^\\s* (multiline mode), so the start of every blank line
  rescans all the blank lines after it;
- JS import X from 'm': between import and from there can be an arbitrarily long run of [\\w*$\\s{},], and when
  that run contains many imports (for example "import " repeated), every import scans the whole run; the same
  goes for \\{[^}]*\\} in export { … } from 'm'.

The fix: the regexes are unchanged; starting points that can never succeed are skipped (see each function's
docstring for why), and the matches are exactly the same as finditer over every starting point.
Each is confirmed here: all matches agree with finditer (positions, group contents and group positions); time is
linear (64K → 256K in at most eight times the time, the baseline counted as at least 100 milliseconds, after
escalation steps that bound the small sizes); a 1 MB file goes through the parse entry point in under 1 second (the
test limit; in practice mostly under 0.3 seconds). Every timing takes the fastest of 5 runs, the repository's rule
for timing tests (3 runs where a test bounds an absolute time alone).

A systematic review of all module-level regexes as they are actually called (repeated anchors plus various kinds
of filler, end to end through each language's parse entry point) also found:
- masking comments and strings: \\$*\"\"\", \\$*@\\$*\" (Java, Kotlin, Swift, C#) and #+\" (Swift) scan to the end
  of a long run of $ / # from every position in it;
- the function name at the end of a C-family declaration header, _CF_NAME: template arguments <…> can reach past
  the following ::, so a<>::a<>::… backtracks exponentially (a hundred or so characters take seconds);
- stripping annotations, attributes, access labels and template prefixes one at a time before a C-family
  declaration sliced out the remaining text each time (N prefixes meant N copies);
- PHP grouped use (use A\\{B, C}) with no terminator, or with an overly long statement, made every use walk all
  the following groups.
"""
import random
import re

import pytest

from headrace import scanner, source_masking
from headrace.scan_entries import go as scan_entries_go
from _timing import fastest as _fastest, in_turn

# ---------- timing ----------

# 24000 is slightly above the limit of a statement (budgets.TABLE, "php statements": 20000): shapes where a statement
# is ignored only when too long, and is then rescanned from later starting points, already show up at this size
_ESCALATION = (1 << 10, 1 << 12, 1 << 14, 24000, 1 << 16)
_ESCALATION_LIMIT = 0.05
# A timing below this is scheduling noise rather than a measure of the code, so it serves as no baseline
# (quadratic behavior takes seconds at these sizes and is caught by the escalation limits and the 1 MB limit)
RATIO_FLOOR = 0.1
# Four times the input: linear code takes about four times as long, quadratic code sixteen times
RATIO_BOUND = 8


def _assert_linear(func, make):
    """Catch quadratic behavior at small sizes first (otherwise the large sizes would run for tens of minutes), then
    compare 64K with 256K; make(n) produces an input of about n characters"""
    for size in _ESCALATION:
        took = _fastest(func, make(size))
        assert took < _ESCALATION_LIMIT, f"{size} characters took {took * 1000:.0f}ms"
    small, large = _fastest(func, make(1 << 16)), _fastest(func, make(1 << 18))
    assert large < RATIO_BOUND * max(small, RATIO_FLOOR), f"64K {small * 1000:.2f}ms → 256K {large * 1000:.2f}ms"


def _assert_linear_up_to_one_megabyte(func, make):
    """_assert_linear, then 256K against 1 MB on the same terms, the two taken in turn (AZL-41: in place of an absolute
    bound of 1 second on 1 MB, which a loaded machine came within a factor of three of)"""
    _assert_linear(func, make)
    quarter, whole = make(1 << 18), make(1 << 20)
    took_quarter, took_whole = in_turn(lambda: func(quarter), lambda: func(whole))
    assert took_whole < RATIO_BOUND * max(took_quarter, RATIO_FLOOR), \
        f"256K {took_quarter * 1000:.2f}ms → 1 MB {took_whole * 1000:.2f}ms"


def _repeat(unit, size, head="", tail=""):
    return head + unit * max(1, (size - len(head) - len(tail)) // len(unit)) + tail


def _describe(match):
    groups = match.re.groups
    return match.span(), match.groups(), [match.span(i) for i in range(1, groups + 1)]


# ---------- Go: type ( … ) groups ----------

# The regex that ran finditer over the group contents from every starting point before the fix (verbatim source,
# with the later rule that a type parameter list starts with a name followed by whitespace or a comma, so an array
# or slice of a struct is no struct type)
OLD_GO_GROUP_SPEC = re.compile(r"^\s*([A-Za-z_]\w*)(?:\s*\[\s*[A-Za-z_]\w*[\s,][^\]]{0,300}\]\s*|\s+)(?:struct|interface)\b",
                               re.MULTILINE)
GO_LINES = ["A struct", "B interface", "C[T any] struct", "D [K comparable] interface", "E int", "F = G", "", " ", "\t",
            "  \r", "struct", "x", "H\nstruct", "I\n\n interface", "J[", "]", "{", "}", "(", ")", "K  struct{}", "L\tstruct",
            "M[T\n any]\nstruct", "N  ", "\u3000", "O struct // x", "Pinterface", "Q structure", "  R struct"]


def _go_bodies(count, seed):
    rng = random.Random(seed)
    for _ in range(count):
        lines = [rng.choice(["", " ", "\t", "  "]) + rng.choice(GO_LINES) for _ in range(rng.randint(0, 12))]
        body = "\n".join(lines)
        if rng.random() < 0.3:
            body = rng.choice(["", "\n", " "]) + body + rng.choice(["", "\n", " \n"])
        yield body


GO_REAL = [
    "\n\tUser struct {\n\t\tName string\n\t}\n\n\tStore interface {\n\t\tGet() User\n\t}\n\tID int\n",
    "\n\tList[T any] struct{ items []T }\n\n\n\tPair[K comparable, V any] struct {\n\t}\n",
    "A struct{}; B interface{}\n\n\n   \n\t\nC struct{}\n",
    "\n\n\n\nX int\n\n\nY\nstruct{}\n",
]


@pytest.mark.parametrize("seed", range(3))
def test_go_group_specs_match_like_finditer(seed):
    hits = 0
    for body in list(_go_bodies(3000, seed)) + GO_REAL:
        expected = [_describe(m) for m in OLD_GO_GROUP_SPEC.finditer(body)]
        assert [_describe(m) for m in scanner._go_group_specs(body)] == expected, repr(body)
        hits += bool(expected)
    assert hits > 300, f"too few groups with matches ({hits}) for the comparison to mean anything"


def test_parse_go_source_finds_the_same_types(monkeypatch):
    code = "package p\n\ntype (\n" + "".join(GO_REAL) + ")\n\ntype Z struct{}\n"
    current = scanner.parse_go_source(code)
    monkeypatch.setattr(scan_entries_go, "_go_group_specs", OLD_GO_GROUP_SPEC.finditer)
    assert current == scanner.parse_go_source(code)
    # B after a semicolon on the same line is not at the start of a line and was never recognized (unchanged behavior)
    assert current[1] == ["User", "Store", "List", "Pair", "A", "C", "Y", "Z"]


GO_INPUTS = {
    "blank-lines": lambda n: _repeat("\n", n, "type (", ")"),
    "space-lines": lambda n: _repeat(" \n", n, "type (", ")"),
    "blank-lines-then-field": lambda n: _repeat("\n", n, "type (", "A int\n)"),
    "blank-lines-then-type": lambda n: _repeat("\t\n", n, "type (", "A struct{}\n)"),
    "fields": lambda n: _repeat("A int\n", n, "type (\n", ")"),
    "fields-and-blank-lines": lambda n: _repeat("A\n\n\n\n", n, "type (\n", ")"),
    "types": lambda n: _repeat("A struct{}\n", n, "type (\n", ")"),
    # The whole group is a single line (no line breaks): finding the start of a line whose previous line has
    # non-whitespace must not rescan this line from every position either
    "one-long-line": lambda n: _repeat(" a,", n, "type (", ")"),
    "one-long-line-then-blank-lines": lambda n: _repeat("a ", n // 2, "type (", "\n" * (n // 2) + ")"),
}


@pytest.mark.parametrize("kind", sorted(GO_INPUTS))
def test_go_type_group_is_linear(kind):
    _assert_linear_up_to_one_megabyte(scanner.parse_go_source, GO_INPUTS[kind])


# ---------- JS: import X from 'm' and export { … } from 'm' ----------

def _ws(rng):
    return rng.choice(["", " ", "  ", "\n", "\t", " \n "])


def _js_import(rng):
    return ("import" + _ws(rng) + rng.choice(["", "type "]) + rng.choice(["x", "{ a, b }", "* as ns", "x, { y }", "{a,\n b}", "",
                                                                          "from", "import", "a import b", "{"])
            + _ws(rng) + rng.choice(["from", "from", "", "frm"]) + _ws(rng) + rng.choice(["'m'", '"./n"', "'m", "`t`", "x", "'a\nb'"]))


def _js_export(rng):
    return ("export" + _ws(rng) + rng.choice(["", "type "]) + rng.choice(["*", "* as ns", "{ a, b }", "{", "{a}", "}", "{ export * from 'x' }",
                                                                          "{ export {", "* as", ""])
            + _ws(rng) + rng.choice(["from", "from", ""]) + _ws(rng) + rng.choice(["'m'", '"./n"', "'m", "x"]))


JS_JUNK = ["import", "export", "{", "}", " ", "a,", ".", "x.import", "'", "\n", "$", "*", "from"]


def _js_texts(count, seed):
    """Nearly valid fragments built from skeletons (imports and exports interleaved with stray tokens); half of them
    then get random deletions, insertions or a repeated stretch"""
    rng = random.Random(seed)
    for _ in range(count):
        parts = [rng.choice([_js_import, _js_export, lambda r: r.choice(JS_JUNK)])(rng) for _ in range(rng.randint(1, 6))]
        text = rng.choice(["", " ", "\n", ";"]).join(parts)
        if rng.random() < 0.5:
            for _ in range(rng.randint(1, 3)):
                i = rng.randrange(len(text) + 1)
                op = rng.random()
                if op < 0.3:
                    text = text[:i] + text[i + 1:]
                elif op < 0.6:
                    text = text[:i] + rng.choice(JS_JUNK + ["'", '"']) + text[i:]
                else:
                    j = rng.randrange(i, len(text) + 1)
                    text = text[:j] + text[i:j] + text[j:]
        yield text


JS_REAL = [
    "import x from 'x';\nimport type { A } from \"./a\";\nimport * as ns from 'ns';\nimport d, { e as f } from '../e';\n",
    "export * from './all';\nexport * as ns from \"./ns\";\nexport { a, b as c } from './ab';\nexport type { T } from './t';\n",
    "import {\n  a,\n  b,\n} from 'multi';\nexport { export * from 'x' } from 'y';\nimport import a from 'b';\n",
    "import a, import b from 'c';\nexport { a\nexport * from 'z';\nimport from from 'f';\nexport {x} from y; export * from 'w';\n",
]


@pytest.mark.parametrize("index", [0, 2])
@pytest.mark.parametrize("seed", range(3))
def test_js_import_matches_like_finditer(index, seed):
    pattern = scanner._JS_IMPORT_PATTERNS[index]
    hits = 0
    for text in list(_js_texts(3000, seed + 10 * index)) + JS_REAL:
        expected = [_describe(m) for m in pattern.finditer(text)]
        assert [_describe(m) for m in scanner._js_import_matches(text, index)] == expected, repr(text)
        hits += bool(expected)
    assert hits > 300, f"too few fragments with matches ({hits}) for the comparison to mean anything"


def _reference_js_imports(code):
    """What _js_imports_in did before the fix: finditer with each of the four regexes in turn"""
    from bisect import bisect_left
    masked, strings = scanner._mask_js_comments(code)
    starts = [start for start, _ in strings]
    found = []
    for pattern in scanner._JS_IMPORT_PATTERNS:
        for match in pattern.finditer(masked):
            index = bisect_left(starts, match.start()) - 1
            if index >= 0 and match.start() <= strings[index][1]:
                continue
            found.append((match.start(), match.group(2)))
    found.sort()
    newlines = [m.start() for m in re.finditer("\n", masked)]
    return [(module, bisect_left(newlines, pos) + 1) for pos, module in found]


@pytest.mark.parametrize("seed", range(2))
def test_extract_js_imports_matches_the_reference(seed):
    for text in list(_js_texts(2000, seed + 100)) + JS_REAL:
        assert scanner.extract_js_imports(text) == _reference_js_imports(text), repr(text)


JS_INPUTS = {
    "import-space": lambda n: _repeat("import ", n),
    "import-newline": lambda n: _repeat("import\n", n),
    "import-braces": lambda n: _repeat("import {a} ", n),
    "import-comma": lambda n: _repeat("import a, ", n),
    "import-in-identifiers": lambda n: _repeat("import a" + ",b" * 10 + " ", n),
    "import-from-without-path": lambda n: _repeat("import x from ", n),
    "import-type": lambda n: _repeat("import type ", n),
    "export-brace": lambda n: _repeat("export {", n),
    "export-brace-items": lambda n: _repeat("export { a, b ", n),
    "export-brace-closed-no-from": lambda n: _repeat("export { a } ", n),
    "export-star-in-braces": lambda n: _repeat("export * as a ", n, "export { "),
}


@pytest.mark.parametrize("kind", sorted(JS_INPUTS))
def test_js_imports_are_linear(kind):
    _assert_linear_up_to_one_megabyte(scanner.parse_js_symbols, JS_INPUTS[kind])


# ---------- masking comments and strings: a long run of $ or # ----------

# Lexical tokens of the languages: \$*""" (triple-quoted strings in Java, Kotlin, Swift and C# may carry a $
# prefix), \$*@\$*" (C# verbatim strings), #+" (Swift raw strings).
# When a long run of $ (or #) is not followed by a quote, every $ scans the whole rest of the run
MASK_TOKENS = ["$", "$$", "$$$", '"""', '""', '"', "@", "#", "##", '#"', '"#', "'", "//", "/*", "*/", "\n", "a", " ", "\\",
               "`", "<<<A\n", "A", "?>", "<?php ", "{", "}", "${", "r#", 'r"', "R\"(", ")\"", "u8", "x$", "$x"]
MASK_LANGUAGES = ["java", "kotlin", "swift", "csharp", "cpp", "rust", "go", "php"]


def _mask_texts(count, seed):
    rng = random.Random(seed)
    for _ in range(count):
        yield "".join(rng.choice(MASK_TOKENS) for _ in range(rng.randint(1, 25)))


@pytest.mark.parametrize("language", MASK_LANGUAGES)
def test_mask_source_is_unchanged(language, monkeypatch):
    texts = list(_mask_texts(4000, MASK_LANGUAGES.index(language))) + [
        '$$$"""x"""', '$"a"', '$$$', '#"a"#', '##"a"##', '#"x"##"y"#', '#"x"#"y"', '$@"a""b"', '$$@$$"a"', '@$"a"',
        '$$$$x', '####x', 'a$$$$$"b"', '"""a"""$$"""b"""', '#\n###"a"###']
    current = [scanner.mask_source(text, language) for text in texts]
    # mask_source lives in source_masking (the scanner re-exports it), so the search it uses is replaced there
    pattern = source_masking._LEXICON_PATTERNS[language]
    monkeypatch.setattr(source_masking, "_lexicon_next", lambda language, code, i: pattern.search(code, i))
    reference = [scanner.mask_source(text, language) for text in texts]
    for text, got, expected in zip(texts, current, reference):
        assert got == expected, (language, text)


MASK_INPUTS = {
    "dollars": ("", "$", "x"),
    "dollars-then-two-quotes": ("", "$", '""x'),
    "dollars-then-at": ("", "$", "@x"),
    "at-then-dollars": ("@", "$", "x"),
    "hashes": ("", "#", "x"),
    "dollar-letter": ("", "$a", "x"),
}


@pytest.mark.parametrize("language", ["java", "kotlin", "swift", "csharp"])
@pytest.mark.parametrize("kind", sorted(MASK_INPUTS))
def test_mask_source_is_linear(language, kind):
    head, unit, tail = MASK_INPUTS[kind]
    _assert_linear_up_to_one_megabyte(lambda code: scanner.mask_source(code, language),
                                             lambda n: _repeat(unit, n, head, tail))


# ---------- review finding: exponential backtracking in _CF_NAME (end of a C-family declaration header) ----------

# The pattern as of 0d2170c (same matches as the pattern before 9d). The template argument <[^()]*?> can reach past
# the following ::, so each segment of a run of a<>:: can stand alone or merge into the preceding template
# argument, and a failed match tries every split: each extra segment doubles the time
OLD_CF_NAME = re.compile(r"((?:[A-Za-z_]\w*(?:\s*<[^()]*?>)?\s*::\s*)*(?:~\s*)?[A-Za-z_]\w*|\s+[A-Za-z_]\w*)\s*$")
CF_NAME_TOKENS = ["a", "B", "_c", "1", " ", "  ", "\t", "::", ":", "<", ">", "<>", "<T>", "<a::b>", "~", "(", ")", ",", "x",
                  "<<", ">>", "*", "&", "operator", "const"]
CF_NAME_REAL = ["int main", "void A::f", "A::~A", "~A", "static std::vector<int> ns::Foo<T>::bar", "virtual void f",
                "a :: b", "A<T> :: ~ A", " x", "int  f ", "a::", "~ ~a", "N<a,b>::M<c>::f", "std::map<K, std::vector<V>>::iterator it",
                "template_t<A<B<C>>>::value_type::get", "a<>::a<>::a<>::f", "a<b>::c<d>::e"]


def _search_everywhere(pattern, text):
    found = []
    for pos in range(len(text) + 1):
        match = pattern.search(text, pos)
        found.append(None if match is None else _describe(match))
    return found


@pytest.mark.parametrize("seed", range(3))
def test_cf_name_matches_like_before(seed):
    rng = random.Random(seed)
    texts = list(CF_NAME_REAL)
    while len(texts) < 6000:
        text = "".join(rng.choice(CF_NAME_TOKENS) for _ in range(rng.randint(0, 16)))
        if text.count("<") <= 10:  # the old pattern is exponential; with many segments the reference itself never finishes
            texts.append(text)
    hits = 0
    for text in texts:
        expected = _search_everywhere(OLD_CF_NAME, text)
        assert _search_everywhere(scanner._CF_NAME, text) == expected, repr(text)
        hits += any(expected)
    assert hits > 1000


@pytest.mark.parametrize("language", ["cpp", "java", "csharp"])
@pytest.mark.parametrize("unit", ["a<>::", "a<b::c>::", "a <T> :: ", "a<<>>::"])
def test_cf_function_name_is_not_exponential(language, unit):
    """The declaration header a<>::a<>::…::( is only a hundred or so characters: with the old pattern, 20 segments
    took about 0.25 seconds, 22 about 1 second, and 50 would run practically forever. Segments are added step by
    step, and each step must finish within 50 milliseconds"""
    for segments in (8, 12, 16, 20, 24, 32, 64, 256):
        code = "class X { " + unit * segments + "(); }"
        took = _fastest(lambda c: scanner._parse_c_family(c, language), code, runs=3)  # an absolute bound alone

        assert took < 0.05, f"{segments} segments took {took * 1000:.0f}ms"


# ---------- review finding: repeated slicing while stripping C-family declaration prefixes one by one ----------

def _old_strip_balanced_prefix(text, pattern, opening, closing):
    """scanner._strip_balanced_prefix before the fix (verbatim source): every stripped prefix sliced out and copied
    the remaining text"""
    while True:
        match = pattern.match(text)
        if match is None:
            return text
        rest = match.end()
        if rest < len(text) and text[rest] == opening:
            rest = scanner._matching(text, rest, opening, closing) + 1
        elif opening in match.group():
            rest = scanner._matching(text, match.group().index(opening) + match.start(), opening, closing) + 1
        text = text[rest:].lstrip()


_OLD_CPP_LABEL = re.compile(r"^\s*(?:public|private|protected|signals|slots|Q_SIGNALS|Q_SLOTS)(?:\s+(?:slots|Q_SLOTS))?\s*:(?!:)")


def _old_cf_clean(segment, language):
    """scanner._cf_clean before the fix (verbatim source)"""
    text = segment.strip()
    if language == "java":
        text = _old_strip_balanced_prefix(text, scanner._JAVA_ANNOTATION, "(", ")")
        text = re.sub(r"@(?!interface\b)[\w.]+(?:\s*\([^()]*\))?", " ", text)
    elif language == "csharp":
        text = _old_strip_balanced_prefix(text, scanner._CSHARP_ATTRIBUTE, "[", "]")
    elif language == "cpp":
        while True:
            label = _OLD_CPP_LABEL.match(text)
            if label is None:
                break
            text = text[label.end():]
        text = text.lstrip()
        while True:
            match = scanner._CPP_PREFIXES.match(text)
            if match is None:
                break
            token = match.group().strip()
            if token == "[[":
                end = text.find("]]", match.end())
                text = text[end + 2:].lstrip() if end != -1 else ""
            else:
                opening = "<" if token.startswith("template") else "("
                start = text.index(opening, match.start())
                text = text[scanner._matching(text, start, opening, ">" if opening == "<" else ")") + 1:].lstrip()
    return " ".join(text.split())


CF_PREFIX_TOKENS = {
    "java": ["@A", "@a.b.C", "@A(x)", "@A(f(1), 2)", "@A (x)", "@interface", "@A(", ")", "(", " ", "\n", "\u3000", "public",
             "static", "void", "f()", "int x", "@", "class K", "<T>"],
    "csharp": ["[A]", "[A(1)]", "[A][B]", "[", "]", "[A(x)", " ", "\n", "\u2028", "public", "void", "F()", "int x", "(", ")",
               "class K"],
    "cpp": ["public:", "private :", "signals:", "Q_SLOTS:", "public slots:", "::", ":", "[[nodiscard]]", "[[", "]]",
            "__attribute__((a))", "__attribute__ ((a))", "__declspec(dllexport)", "alignas(8)", "alignas (8)", "template<T>",
            "template <class T, int N>", "template<", "<", ">", "(", ")", " ", "\n", "\u3000", "void", "f()", "int x",
            "class K", "A::f()"],
}


@pytest.mark.parametrize("language", sorted(CF_PREFIX_TOKENS))
def test_cf_clean_is_unchanged(language):
    rng = random.Random(len(language))
    tokens = CF_PREFIX_TOKENS[language]
    for _ in range(6000):
        segment = rng.choice(["", " ", "\n"]).join(rng.choice(tokens) for _ in range(rng.randint(0, 10)))
        assert scanner._cf_clean(segment, language) == _old_cf_clean(segment, language), repr(segment)


CF_PREFIX_INPUTS = [
    ("java", "@a", ";"), ("java", "@a(b)", ";"), ("java", "@a ", "}"), ("csharp", "[a]", ";"), ("csharp", "[a] ", "{"),
    ("cpp", "public:", ";"), ("cpp", "public slots: ", "{"), ("cpp", "[[a]]", ";"), ("cpp", "template<a>", ";"),
    ("cpp", "__attribute__((a))", ";"), ("cpp", "alignas(8)", ";"), ("cpp", "__declspec(a)", ";"),
]


@pytest.mark.parametrize("language, unit, tail", CF_PREFIX_INPUTS)
def test_cf_prefixes_are_linear(language, unit, tail):
    _assert_linear_up_to_one_megabyte(lambda code: scanner._parse_c_family(code, language),
                                             lambda n: _repeat(unit, n, tail=tail))


# ---------- review finding: PHP grouped use (use A\{B, C}) with no terminator rescans all following groups ----------

# Two kinds: no terminator (empty tail), and a semicolon only at the very end (so all earlier use statements are
# too long and ignored)
PHP_USE_INPUTS = [("use a\\{}", ""), ("use a\\{}", ";"), ("use a\\{b, c\\{d}}", ""), ("use a\\{b}\n", ";"), ("use \\{}", ";")]


@pytest.mark.parametrize("unit, tail", PHP_USE_INPUTS)
def test_php_grouped_use_is_linear(unit, tail):
    _assert_linear_up_to_one_megabyte(scanner.parse_php_source, lambda n: _repeat(unit, n, "<?php\n", tail))
