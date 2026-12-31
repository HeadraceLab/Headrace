"""The normaliser of duplicate function bodies (content_hash; tests A-1 to A-5 of section 11 of the content-level
duplicates design): tokens per family, the identifier rule, the own name, literals with Addendum 5 (d), and the
keyword tables.

Split out of tests/test_content_hash.py, which keeps eligibility and bounds, the golden hashes and the time bounds.
"""
import ast

import pytest

from headrace.content_hash import KEYWORD_NOT_TYPE, KEYWORDS, PRIMITIVE_TYPES, python_ranges

from _content_hash import toks, whole, py_hashes


# ---------- A-1 tokens ----------

def test_strings_chars_and_numbers_per_family():
    assert toks('x = "abcd"', "python") == ["$1", "=", "S"]
    assert toks("x = 'abcd'", "python") == ["$1", "=", "S"]
    assert toks("x = 'abcd'", "javascript") == ["$1", "=", "S"]
    assert toks("$x = 'abcd';", "php") == ["$1", "=", "S", ";"]
    for language in ("java", "kotlin", "csharp", "rust", "go", "cpp"):
        # Java reads '\\u0041' as 'A' (its Unicode escapes are translated first, JLS "Unicode Escapes"; the look at repair/rf2): a
        # literal of one character stays literal (was ["C", ";"] while the escape was counted as written); its octal
        # escape '\\377' is four characters and gives C
        char = "'\\u{41}'" if language == "rust" else "'\\377'" if language == "java" else "'\\u0041'"
        assert toks(f"x = {char};", language)[-2:] == ["C", ";"], language
        assert toks('x = "abcd";', language)[-2:] == ["S", ";"], language
    assert toks("x = '\\u0041';", "java")[-2:] == ['C"A"', ";"]  # was ["C", ";"]: Java reads 'A'
    # an f-string's field is code (design K13, line L1): its text on one line is blank, and its quotes with their
    # prefix and the braces of its field are its own syntax, as Python's one lexer gives them
    assert toks('x = f"a{bc}"', "python", "g") == ["$1", "=", 'f"', "f{", "$2", "f}", 'f"']
    assert toks("x = Rf'''a{bc!r:>4}'''", "python", "g") == ["$1", "=", 'f"', "f{", "$2", "f!r", "f:", "f}", 'f"']
    assert toks('x = f"abcd"', "python", "g") == ["$1", "=", "S"]
    assert toks('x = @"ab\\cd";', "csharp") == ["$1", "=", "S", ";"]
    assert toks("x = 0x1F + 1.5e3 + 1'000'000;", "cpp") == ["$1", "=", "N", "+", "N", "+", "N", ";"]


def test_cpp_raw_strings_are_strings():
    assert toks('x = R"(abcd)";', "cpp") == ["$1", "=", "S", ";"]
    assert toks('x = u8R"tag(a)bc)tag";', "cpp") == ["$1", "=", "S", ";"]
    assert toks('x = R"(a\nb)";', "cpp")[2].startswith("S:")


def test_a_range_keeps_its_dots():
    assert toks("for i in 0..len {", "rust") == ["for", "$1", "in", "N", "..", "$2", "{"]


def test_directives_and_the_fixed_operator_list():
    assert toks("#if FOO\nx;\n#  endif", "cpp") == ["#if", "$1", ";", "#endif"]
    assert toks("a->b; c::d; e?.g; h!!.i; j => k; l...; m..n", "kotlin") == [
        "$1", "->", "b", ";", "$2", "::", "d", ";", "$3", "?.", "g", ";", "$4", "!!.", "i", ";",
        "$5", "=>", "$6", ";", "$7", "...", ";", "$8", "..", "$9"]


def test_spacing_never_changes_the_tokens():
    assert toks("x=-1;", "java") == toks("x = - 1 ;", "java")
    assert toks("List<List<T>> a;", "java") == toks("List<List<T> > a;", "java")


@pytest.mark.parametrize("language,plain,commented", [
    ("python", "x = 1\n", "x = 1  # note\n"),
    ("javascript", "x = 1;\n", "x = /* a */ 1; // b\n"),
    ("go", "x := 1\n", "x := 1 // b\n/* c */\n"),
    ("java", "x = 1;\n", "x = /** a */ 1; // b\n"),
    ("rust", "x = 1;\n", "x = /* a /* b */ */ 1; // c\n"),
    ("php", "$x = 1;\n", "$x = 1; # a\n// b\n"),
    ("csharp", "x = 1;\n", "x = 1; /// a\n"),
    ("swift", "x = 1\n", "x = 1 /* a /* b */ */\n"),
    ("cpp", "x = 1;\n", "x = 1; // a\n/* b */\n"),
])
def test_comments_vanish(language, plain, commented):
    assert toks(commented, language) == toks(plain, language)


BODY = "    total = 0\n    for item in items:\n        total += item.price * item.count\n    return total\n"


def test_python_docstrings_vanish_nested_ones_too():
    with_docs = ('def outer(items):\n    """Sum.\n\n    More text.\n    """\n'
                 '    def inner(items):\n        "Inner doc."\n' + BODY.replace("    ", "        ") +
                 BODY)
    without = ('def outer(items):\n\n\n\n\n'
               '    def inner(items):\n\n' + BODY.replace("    ", "        ") + BODY)
    first, second = py_hashes(with_docs).records, py_hashes(without).records
    assert [record[:2] for record in first] == [["outer", 1], ["inner", 6]]
    assert [record[3:5] for record in first] == [record[3:5] for record in second]


def test_a_docstring_after_a_non_ascii_name_blanks_the_right_columns():
    tail = '"""Doc\nmore\nlines\n"""; return [' + ", ".join(str(i) for i in range(20)) + "]\n"
    accented, plain = py_hashes("def größe(): " + tail).records, py_hashes("def grosse(): " + tail).records
    assert accented and plain
    assert accented[0][3:5] == plain[0][3:5]


def test_python_ranges_come_in_source_order():
    code = ("def outer():\n    def inner():\n        return 1\n    return inner\n\n\n"
            "async def later():\n    pass\n")
    ranges, docstrings = python_ranges(ast.parse(code))
    assert ranges == [("outer", 1, 4), ("inner", 2, 2), ("later", 7, 2)]
    assert docstrings == []


# ---------- A-2 identifier rule ----------

def test_renamed_locals_and_parameters_hash_alike():
    first = "def f(a, b):\n    c = a + b\n    return c * a\n"
    second = "def f(x, y):\n    z = x + y\n    return z * x\n"
    assert toks(first, "python") == toks(second, "python")
    assert toks("function f(a: number, b: string) { return a; }", "typescript") == \
        toks("function f(x: number, y: string) { return x; }", "typescript")


@pytest.mark.parametrize("language,first,second", [
    ("python", "return node.left", "return node.right"),
    ("csharp", "return ToDoubleSeconds(t);", "return ToDoubleHours(t);"),
    ("rust", "assert_eq!(a, b);", "assert_ne!(a, b);"),
    ("typescript", "const [a] = useState<number>(0);", "const [a] = useRef<number>(0);"),
    ("java", "List<Foo> a = new ArrayList<>();", "List<Foo> a = new HashSet<>();"),
    ("kotlin", "val a = listOf<Foo>()", "val a = mutableListOf<Foo>()"),
    ("cpp", "auto p = make_unique<Foo>(a);", "auto p = make_shared<Foo>(a);"),
    ("python", "return get(url, timeout=5)", "return get(url, retries=5)"),
    ("javascript", "return { id: a };", "return { userId: a };"),
    ("go", "return User{Name: n}", "return Order{ID: n}"),
])
def test_members_calls_arguments_and_keys_stay_literal(language, first, second):
    assert toks(first, language) != toks(second, language)


def test_a_go_short_variable_declaration_is_no_key():
    assert toks("{\n\ttext := a\n\tb, more := c, d\n}", "go") == \
        toks("{\n\tbody := a\n\tb, rest := c, d\n}", "go")
    assert toks("{\n\ttext := a\n}", "go")[1] == "$1"


def test_type_names_and_primitive_types_renumber():
    assert toks("int a = (int) b;", "java") == toks("long a = (long) b;", "java")
    assert toks("Foo a = b;", "csharp") == toks("Bar a = b;", "csharp")
    assert toks("let a: number = b", "typescript") == toks("let a: string = b", "typescript")


def test_a_comparison_never_looks_far():
    filler = " + ".join(f"v{i}" for i in range(60))
    code = f"if (a < b) {{ x = {filler}; }} y = c > (d);"
    tokens = toks(code, "java")
    assert tokens[:5] == ["if", "(", "$1", "<", "$2"]
    assert "c" not in tokens and "d" not in tokens


def test_the_generic_look_ahead_stops_after_256_characters():
    long_args = ", ".join(f"Type{i}" for i in range(60))
    assert len(long_args) > 256
    assert toks(f"x = make<{long_args}>(y);", "cpp")[2] == "$2"
    assert toks("x = make<Type1, Type2>(y);", "cpp")[2] == "make"


# ---------- A-3 own name ----------

def test_a_renamed_function_hashes_alike_and_recursion_is_f():
    first = "def fib(n):\n    return fib(n - 1) + fib(n - 2)\n"
    second = "def gib(n):\n    return gib(n - 1) + gib(n - 2)\n"
    assert toks(first, "python", "fib") == toks(second, "python", "gib")
    assert "$F" in toks(first, "python", "fib")
    assert toks(first, "python", "fib")[0] == "("


def test_a_member_of_the_same_name_is_no_recursion():
    tokens = toks("static int Min(int a, int b) { return Math.Min(a, b); }", "csharp", "Min")
    assert "Min" in tokens and "$F" not in tokens


def test_receivers_and_qualifiers_are_dropped():
    assert toks("func (s *Server) Handle(w int) {\n\treturn\n}", "go", "Handle") == \
        toks("func (c *Client) Handle(w int) {\n\treturn\n}", "go", "Handle")
    assert toks("fun String.shout(): Int { return 1 }", "kotlin", "shout") == \
        toks("fun Int.shout(): Int { return 1 }", "kotlin", "shout")
    assert toks("void app::Widget::draw() { paint(); }", "cpp", "app::Widget::draw") == \
        toks("void Other::draw() { paint(); }", "cpp", "Other::draw")


def test_a_macro_made_cpp_name_keeps_the_whole_range():
    tokens = toks("void ABSL_INTERNAL_C_SYMBOL(AbslFoo)() { run(); }", "cpp", "ABSL_INTERNAL_C_SYMBOL(AbslFoo)")
    assert tokens[:2] == ["$1", "ABSL_INTERNAL_C_SYMBOL"]


# ---------- A-4 literals ----------

def test_one_line_strings_and_numbers_hash_alike():
    assert toks('x = "abcd" + 1', "python") == toks('x = "a longer text" + 2.5', "python")


def test_multi_line_templates_differ_and_line_breaks_do_not_matter():
    first = 'func f() string {\n\treturn `line one\nline two`\n}\n'
    second = 'func f() string {\n\treturn `line one\nline three`\n}\n'
    assert toks(first, "go") != toks(second, "go")
    assert [token[:2] for token in toks(first, "go") if token.startswith("S")] == ["S:"]
    padding = "".join(f"\tx{i} := {i}\n" for i in range(8))
    lf = "func f() string {\n" + padding + "\treturn `line one\nline two`\n}\n"
    assert whole(lf, "go").records[0][4] == whole(lf.replace("\n", "\r\n"), "go").records[0][4]


def test_chars_and_strings_by_family():
    assert toks("c = '\\377';", "java")[-2] == "C"
    assert toks("c = '\\u0041';", "java")[-2] == 'C"A"'  # was "C": Java reads 'A' (JLS "Unicode Escapes"; the look at repair/rf2)
    assert toks("c = '\\x41';", "cpp")[-2] == "C"
    assert toks("c = 'abcd'", "python")[-1] == "S"
    assert toks("c = 'abcd';", "javascript")[-2] == "S"
    assert toks("$c = 'abcd';", "php")[-2] == "S"


# ---------- Addendum 5 (d): a string literal of at most three characters stays literal ----------

@pytest.mark.parametrize("language, code, literal", [
    ("python", "op = '<='", 'S"<="'),
    ("python", 'key = "id"', 'S"id"'),
    ("python", "empty = ''", 'S""'),
    ("python", "s = b'ab'", 'S"ab"'),
    ("python", 'doc = """abc"""', 'S"abc"'),
    ("javascript", "op = `<=`;", 'S"<="'),
    ("typescript", "op = '<=';", 'S"<="'),
    ("php", "$op = '<=';", 'S"<="'),
    ("go", 'op := "<="', 'S"<="'),
    ("java", 'op = "<=";', 'S"<="'),
    ("kotlin", 'val op = "<="', 'S"<="'),
    ("rust", 'let op = "<=";', 'S"<="'),
    ("csharp", 'op = @"<=";', 'S"<="'),
    ("swift", 'let op = "<="', 'S"<="'),
    ("cpp", 'op = "<=";', 'S"<="'),
    ("cpp", 'op = R"(<=)";', 'S"<="'),
    ("cpp", 'op = u8R"x(<=)x";', 'S"<="'),
    ("java", "c = 'a';", 'C"a"'),
    ("cpp", "c = '\\n';", 'C"\\\\n"'),
    ("rust", "c = 'a';", 'C"a"'),
])
def test_a_short_string_stays_literal(language, code, literal):
    assert literal in toks(code, language), toks(code, language)


def test_strings_of_four_characters_and_numbers_stay_placeholders():
    assert toks("op = '<==>'", "python") == ["$1", "=", "S"]
    assert toks("n = 7", "python") == toks("n = 1.5e3", "python") == ["$1", "=", "N"]
    assert toks("c = '\\377';", "java")[-2] == "C"
    assert toks("c = '\\u0041';", "java")[-2] == 'C"A"'  # was "C": one character, as Java reads it (JLS "Unicode Escapes")


def test_a_java_body_with_an_escaped_character_hashes_as_the_plain_one():
    """The look at repair/rf2: the literals of a Java body are read from the text javac lexes
    (masking_translation.readers_text), so a body whose only difference from another is '\\u0041' against 'A' hashes
    alike and the two are duplicates (they were not: the escape counted as a literal of six characters)"""
    def body(char):
        return ("void f() {\n    char c = " + char + ";\n    int n = run(c, 1);\n    store(n, c);\n"
                "    log(n + 2, c);\n}\n")

    escaped, plain = whole(body("'\\u0041'"), "java"), whole(body("'A'"), "java")
    assert escaped.records and escaped.records[0][4] == plain.records[0][4]
    assert whole(body("'B'"), "java").records[0][4] != plain.records[0][4]


def test_the_operator_in_a_query_tells_two_bodies_apart():
    pending = ("<?php function pendingSize($queue) {\n"
               "    return $this->database->table($this->table)\n"
               "        ->where('queue', $this->getQueue($queue))\n"
               "        ->whereNull('reserved_at')\n"
               "        ->where('available_at', '<=', $this->currentTime())\n"
               "        ->count();\n}\n")
    delayed = pending.replace("pendingSize", "delayedSize").replace("'<='", "'>'")
    assert whole(pending, "php", "pendingSize").records[0][4] != whole(delayed, "php", "delayedSize").records[0][4]
    renamed = pending.replace("$queue", "$name")
    assert whole(pending, "php", "pendingSize").records[0][4] == whole(renamed, "php", "pendingSize").records[0][4]


def test_short_and_long_strings_mix_on_one_line():
    assert toks("f('<=', 'a longer one', '>')", "python", "g") == ["f", "(", 'S"<="', ",", "S", ",", 'S">"', ")"]


def test_a_comparison_inside_a_call_is_no_keyword_argument():
    """A name before == inside parentheses is renumbered: the keyword argument rule takes name= only when no second
    = follows directly"""
    assert toks("def g(p, q):\n    return check(p == q)\n", "python", "g") == \
        toks("def g(x, y):\n    return check(x == y)\n", "python", "g")
    assert toks("if (check(a == b)) { return a; }", "javascript", "g") == \
        toks("if (check(c == d)) { return c; }", "javascript", "g")


def test_a_closed_call_ends_its_brackets_so_the_next_key_stays_literal():
    """After f(a) closes, the innermost bracket is the brace again, so name: is an object key"""
    assert toks("return {id: f(a), name: b};", "javascript", "g") != \
        toks("return {id: f(a), title: b};", "javascript", "g")
    assert "name" in toks("return {id: f(a), name: b};", "javascript", "g")
    assert "Name" in toks("return User{ID: f(a), Name: b}", "go", "g")


def test_a_generic_type_without_a_call_renumbers():
    """name<...> stays literal only when ( follows the closing >: a declared type renumbers like any type name"""
    assert toks("Map<A, B> m = x;", "java", "g") == toks("Set<A, B> m = x;", "java", "g")
    assert toks("vector<A, B> m = x;", "cpp", "g") == toks("deque<A, B> m = x;", "cpp", "g")
    assert toks("Map<A, B> m = make<A, B>();", "java", "g") != toks("Map<A, B> m = build<A, B>();", "java", "g")


# ---------- A-5 keyword tables ----------

def test_keyword_tables_hold_the_recognizers_sets():
    from headrace.csharp_symbols import _STATEMENT_KEYWORDS
    from headrace.go_symbols import _KEYWORDS
    from headrace.swift_symbols import _LOWER_KEYWORDS
    assert _KEYWORDS <= KEYWORDS["go"]
    assert (_LOWER_KEYWORDS - {"any", "some"}) <= KEYWORDS["swift"]
    assert not {"any", "some"} & KEYWORDS["swift"]
    assert _STATEMENT_KEYWORDS <= KEYWORDS["csharp"]
    import keyword
    assert set(keyword.kwlist) <= KEYWORDS["python"]
    assert not set(keyword.softkwlist) & KEYWORDS["python"]
    assert set(KEYWORDS) == {"python", "js", "go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r"}
    from headrace.r_records import KEYWORDS as R_KEYWORDS
    assert KEYWORDS["r"] is R_KEYWORDS


def test_no_primitive_type_is_a_keyword():
    for family, table in KEYWORDS.items():
        assert table & PRIMITIVE_TYPES == KEYWORD_NOT_TYPE.get(family, frozenset()), family
    assert toks("int a = b;", "cpp") == toks("double a = b;", "cpp")
    assert toks("object A {}", "kotlin") != toks("class A {}", "kotlin")


@pytest.mark.parametrize("language", ["python", "javascript", "java", "kotlin", "rust", "php", "csharp", "swift",
                                      "cpp"])
def test_for_and_while_never_renumber_into_each_other(language):
    assert toks("for (x) {}", language) != toks("while (x) {}", language)
    assert "for" in toks("for (x) {}", language) and "while" in toks("while (x) {}", language)


def test_keywords_without_a_parenthesis_after_them_stay_literal():
    """The keyword tables, not the call rule, keep these keywords: no ( follows them"""
    js = toks("for await (const x of items) { total += x; }", "javascript", "g")
    assert js[:2] == ["for", "await"]
    rust = toks("for x in items { total += x; }\nwhile total > 0 { total -= 1; }\nreturn total;", "rust", "g")
    assert [rust[0], rust[rust.index("while")], rust[rust.index("return")]] == ["for", "while", "return"]
    assert toks("for x in items { total += x; }", "rust", "g") != toks("while x in items { total += x; }", "rust", "g")
    # PHP keywords are read without regard to case, from the table: FOREACH is foreach
    assert toks("FOREACH ($items as $x) { $t += $x; }", "php", "g") == \
        toks("foreach ($items as $x) { $t += $x; }", "php", "g")
