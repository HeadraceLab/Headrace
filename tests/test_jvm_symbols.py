"""The Java and Kotlin symbol recognizer (headrace.jvm_symbols) and the scan entries built from it.

One regex recognizer serves the scan and the single-file checks, with or without tree-sitter (as go_symbols does
for Go): packages, imports as written (static and aliases dropped, wildcards kept), types (top-level and nested),
functions with the line of their name (never the line of an annotation before them), Kotlin package-level
functions, constants (Java static final fields, Kotlin const val) and the annotations written before each
declaration. Everything is matched on the masked source, so look-alike text in comments, strings, text blocks, raw
strings and Kotlin templates is never a symbol.
"""
import ast
from pathlib import Path

import pytest

from headrace import jvm_symbols as jvm
from headrace.jvm_symbols import jvm_symbols
from _timing import fastest as _fastest, in_turn
from _jvm_symbols import line_of, JAVA, _scan


# ---------- the module ----------

def test_module_imports_no_scanner_internals():
    tree = ast.parse(Path(jvm.__file__).read_text(encoding="utf-8"))
    imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert "scanner" not in imported and "headrace.scanner" not in imported, imported


# ---------- Java ----------

def test_java_package_and_imports():
    symbols = jvm_symbols(JAVA, "java")
    assert symbols.package == "com.example.guard"
    assert [(i.name, i.line) for i in symbols.imports] == [
        ("java.util.List", 3), ("java.util.*", 4), ("java.util.Collections.emptyList", 5)]


def test_java_types():
    found = jvm_symbols(JAVA, "java").types
    assert [(t.name, t.line, t.kind, t.top_level) for t in found] == [
        ("ArchitectureManager", line_of(JAVA, "class ArchitectureManager"), "class", True),
        ("Mode", line_of(JAVA, "enum Mode"), "enum", False),
        ("Point", line_of(JAVA, "record Point"), "record", False),
        ("Auditor", line_of(JAVA, "interface Auditor"), "interface", True),
        ("Audit", line_of(JAVA, "@interface Audit"), "annotation", True),
    ]
    assert found[0].annotations == ("Service", "SuppressWarnings")


def test_java_functions_have_the_line_of_their_name():
    found = jvm_symbols(JAVA, "java").functions
    assert [(f.name, f.line, f.constructor, f.top_level) for f in found] == [
        ("ArchitectureManager", line_of(JAVA, "public ArchitectureManager()"), True, False),
        ("run", line_of(JAVA, "void run()"), False, False),
        ("collect", line_of(JAVA, "collect(R seed)"), False, False),
        ("names", line_of(JAVA, "names();"), False, False),
        ("nativeCall", line_of(JAVA, "nativeCall();"), False, False),
        ("Point", line_of(JAVA, "        Point {"), True, False),
        ("audit", line_of(JAVA, "void audit();"), False, False),
        ("enabled", line_of(JAVA, "boolean enabled()"), False, False),
        ("value", line_of(JAVA, "String value()"), False, False),
    ]
    by_name = {f.name: f for f in found}
    assert by_name["run"].annotations == ("Override",)
    assert by_name["collect"].annotations == ("SuppressWarnings",)
    assert by_name["names"].annotations == ()


def test_java_constants_are_static_final_fields_and_interface_fields():
    found = jvm_symbols(JAVA, "java").constants
    assert [(c.name, c.line) for c in found] == [
        ("NAME", line_of(JAVA, "NAME =")), ("MAX_SIZE", line_of(JAVA, "MAX_SIZE")), ("MIN_SIZE", line_of(JAVA, "MAX_SIZE")),
        ("PRIMES", line_of(JAVA, "PRIMES")), ("serialVersionUID", line_of(JAVA, "serialVersionUID")),
        ("lookup", line_of(JAVA, "lookup")), ("LIMIT", line_of(JAVA, "LIMIT")),
    ]


def test_java_without_package():
    symbols = jvm_symbols("class A { void f() {} }\n", "java")
    assert symbols.package == "" and [t.name for t in symbols.types] == ["A"]


@pytest.mark.parametrize("code, package", [
    ("package a.b.c;\nclass A {}\n", "a.b.c"),
    ("/* license */\n@Deprecated package a.b;\n", "a.b"),
    ("package a . b ;\n", "a.b"),
    ("// package fake.one;\npackage real.one;\n", "real.one"),
])
def test_java_package_forms(code, package):
    assert jvm_symbols(code, "java").package == package


def test_java_annotation_arguments_with_braces_hide_no_declaration():
    """A { inside the parentheses of an annotation (an array argument) is not a body: the class and the method after
    it are still recognized"""
    code = ('@SuppressWarnings({"a", "b"}) public class A {\n'
            '    @Ann(values = {1, 2}) void f(@Named({"x"}) int x) {}\n'
            '    static final Runnable R = run(() -> { go(); });\n'
            '    void g() {}\n}\n')
    symbols = jvm_symbols(code, "java")
    assert [t.name for t in symbols.types] == ["A"]
    assert [(f.name, f.line) for f in symbols.functions] == [("f", 2), ("g", 4)]
    assert [c.name for c in symbols.constants] == ["R"]


def test_java_lone_cr_and_crlf_lines():
    code = "package a;\r// c\rclass A {\r    void f() {}\r}\r"
    symbols = jvm_symbols(code, "java")
    assert symbols.package == "a" and [(f.name, f.line) for f in symbols.functions] == [("f", 4)]
    code = code.replace("\r", "\r\n")
    assert [(f.name, f.line) for f in jvm_symbols(code, "java").functions] == [("f", 4)]


# ---------- the scan entries ----------

BACKTICKED = """package a

class JobTest {
    @Test
    fun `doesn't crash on an empty job`() {
        check(true)
    }

    @Test
    fun `returns "ok" for a valid job`() {
        check(true)
    }

    fun helper() {}

    class Nested
}

fun topLevel() {}
"""


def test_kotlin_backticked_names_with_quotes_keep_the_nesting():
    found = jvm_symbols(BACKTICKED, "kotlin")
    assert [(f.name, f.line, f.top_level) for f in found.functions] == [
        ("doesn't crash on an empty job", line_of(BACKTICKED, "`doesn't"), False),
        ('returns "ok" for a valid job', line_of(BACKTICKED, "`returns"), False),
        ("helper", line_of(BACKTICKED, "fun helper"), False),
        ("topLevel", line_of(BACKTICKED, "fun topLevel"), True),
    ]
    assert [(t.name, t.top_level) for t in found.types] == [("JobTest", True), ("Nested", False)]
    assert [f.annotations for f in found.functions[:2]] == [("Test",), ("Test",)]


def test_scan_entry_of_backticked_names_with_quotes(tmp_path):
    (tmp_path / "JobTest.kt").write_text(BACKTICKED, encoding="utf-8")
    entry = _scan(tmp_path, "kotlin", use_tree_sitter=False)["files"][0]
    assert entry["functions"] == ["doesn't crash on an empty job", 'returns "ok" for a valid job', "helper",
                                  "topLevel"]
    assert entry["top_level_functions"] == ["topLevel"]
    assert entry["top_level_types"] == ["JobTest"]


def test_kotlin_keywords_inside_backticked_names_declare_nothing():
    code = ("package a\n\nclass TableTest {\n    @Test\n    fun `ignore non object Table`() {}\n"
            "    fun `val x = class Y`() {}\n}\n")
    found = jvm_symbols(code, "kotlin")
    assert [t.name for t in found.types] == ["TableTest"]
    assert [f.name for f in found.functions] == ["ignore non object Table", "val x = class Y"]
    assert found.properties == [] and found.constants == []


def test_kotlin_backticked_type_names_and_import_segments():
    code = ("package com.squareup.moshi\n\nimport com.squareup.moshi.`-JsonUtf8Writer`.Companion.string\n"
            "import a.`b c`.D as E\n\ninternal class `-JsonUtf8Reader` {\n    object `-Companion`\n}\n")
    found = jvm_symbols(code, "kotlin")
    assert [i.name for i in found.imports] == ["com.squareup.moshi.-JsonUtf8Writer.Companion.string", "a.b c.D"]
    assert [(t.name, t.top_level) for t in found.types] == [("-JsonUtf8Reader", True), ("-Companion", False)]


CSHARP_AND_CPP_WORDS = ("lock", "delete", "object", "when", "using", "base", "checked", "fixed", "foreach", "await",
                        "typeof", "sizeof", "nameof", "dynamic", "operator", "event", "delegate", "unsigned", "auto")


def test_java_methods_may_be_named_like_csharp_and_cpp_keywords():
    body = "".join(f"    void {name}(Object o) {{}}\n" for name in CSHARP_AND_CPP_WORDS)
    code = "package a;\n\npublic interface Repository {\n" + body.replace(" {}", ";") + "}\n" \
           "class Impl {\n" + body + "    object value() { return null; }\n}\n"
    names = [f.name for f in jvm_symbols(code, "java").functions]
    assert names == list(CSHARP_AND_CPP_WORDS) * 2 + ["value"]


@pytest.mark.parametrize("statement", ["if (x) {", "for (int i = 0; i < 1; i++) {", "synchronized (lock) {",
                                       "switch (x) {", "while (x) {", "try (var r = open()) {",
                                       "catch (Exception e) {"])
def test_java_keywords_are_still_no_methods(statement):
    code = "class A {\n    " + statement + "\n    }\n    void real() {}\n}\n"
    assert [f.name for f in jvm_symbols(code, "java").functions] == ["real"]


def test_java_constant_initializers_with_explicit_type_arguments():
    code = ("class A {\n"
            "    private static final ImmutableMap<String, Message> MESSAGES = ImmutableMap.<String, Message>builder()\n"
            "        .put(\"a\", m).buildOrThrow();\n"
            "    static final List<Map<String, X>> NESTED = Lists.<Map<String, X>>of(), OTHER = make();\n"
            "    static final boolean LESS = a < b, MORE = c > d;\n"
            "}\n")
    assert [c.name for c in jvm_symbols(code, "java").constants] == ["MESSAGES", "NESTED", "OTHER", "LESS", "MORE"]


def test_kotlin_functions_with_deep_generics_and_function_type_receivers():
    code = ("package a\n\n"
            "fun <T : Map<String, List<Int>>> T.deep(): Int = 0\n"
            "fun (() -> Unit).twice() {\n    this(); this()\n}\n"
            "fun ((Int) -> String)?.orEmpty(x: Int) = this?.invoke(x) ?: \"\"\n"
            "fun <K, V : Comparable<V>> Map<K, V>.maxValue(): V? = null\n"
            "class C {\n    fun <A : List<Map<String, A>>> A.member() {}\n}\n")
    found = jvm_symbols(code, "kotlin").functions
    assert [(f.name, f.line, f.top_level) for f in found] == [
        ("deep", 3, True), ("twice", 4, True), ("orEmpty", 7, True), ("maxValue", 8, True), ("member", 10, False)]


def test_kotlin_receivers_whose_type_arguments_hold_a_function_type():
    code = ("package a\n\n"
            "fun Map<String, (Int) -> Unit>.call() {}\n"
            "fun <T> List<suspend (T) -> Unit>?.runAll(x: T) {}\n"
            "val Map<String, (Int) -> Unit>.handlers: Int get() = size\n")
    symbols = jvm_symbols(code, "kotlin")
    assert [(f.name, f.line, f.receiver) for f in symbols.functions] == [("call", 3, "Map"), ("runAll", 4, "List")]
    assert [(p.name, p.line, p.top_level) for p in symbols.properties] == [("handlers", 5, True)]


# ---------- linear time ----------


def _repeat(unit, size, head="", tail=""):
    return head + unit * max(1, (size - len(head) - len(tail)) // len(unit)) + tail


LARGE = {
    "java": {
        "methods": lambda n: _repeat("    void f() {}\n", n, "class A {\n", "}\n"),
        "open-annotation-arguments": lambda n: _repeat("@A(", n),
        "annotation-arrays": lambda n: _repeat("@A({1}) ", n, "", "class B {}"),
        "constants": lambda n: _repeat("static final int A = 1, ", n, "class A {\n", "B = 2;\n}\n"),
        "nested-types": lambda n: _repeat("class A { ", n),
        "open-parentheses-and-blocks": lambda n: _repeat("({}", n, "class A { ", "}"),
        "imports": lambda n: _repeat("import a.b.*;\n", n),
        "package-whitespace": lambda n: _repeat(" ", n, "package", "x"),
    },
    "kotlin": {
        "functions": lambda n: _repeat("fun f() {}\n", n),
        "open-functions": lambda n: _repeat("fun ", n),
        "open-function-generics": lambda n: _repeat("fun <a<b<c, ", n),
        "open-function-type-receivers": lambda n: _repeat("fun ((x) -> (", n),
        "function-type-receivers": lambda n: _repeat("fun (() -> Unit).f() {}\n", n),
        "function-types-in-receivers": lambda n: _repeat("fun Map<String, (Int) -> Unit>.f() {}\n", n),
        "open-function-types-in-receivers": lambda n: _repeat("fun a (b) -> c (", n),
        "open-function-types-in-property-receivers": lambda n: _repeat("val a (b) -> c (", n),
        "backticked-names": lambda n: _repeat("fun `doesn't object x`() {}\n", n),
        "open-properties": lambda n: _repeat("val ", n),
        "properties": lambda n: _repeat("val x = 1\n", n),
        "constructor-properties": lambda n: _repeat("(val x: Int, ", n, "class A", ")"),
        "annotations": lambda n: _repeat("@A ", n),
        "suppressions": lambda n: _repeat('@Suppress("FunctionName") ', n, "", "fun F() {}"),
        "open-suppressions": lambda n: _repeat('@Suppress(', n),
        "open-annotation-arguments": lambda n: _repeat("@A(", n),
        "annotation-chains": lambda n: _repeat("@A(1) @B ", n, "", "fun f() {}"),
        "companions": lambda n: _repeat("companion ", n),
        "constants": lambda n: _repeat("const ", n),
        "objects": lambda n: _repeat("object ", n),
        "open-typealiases": lambda n: _repeat("typealias ", n),
        "braces": lambda n: _repeat("{", n),
        "package-whitespace": lambda n: _repeat(" ", n, "package", "x"),
    },
}
CASES = [(language, kind) for language in sorted(LARGE) for kind in sorted(LARGE[language])]


@pytest.mark.parametrize("language, kind", CASES, ids=[f"{language}-{kind}" for language, kind in CASES])
def test_recognizer_is_linear(language, kind):
    """Four times the input takes at most eight times as long (a quadratic recognizer takes sixteen), the fastest of
    five runs each, with the baseline counted as at least 100 milliseconds: 64K against 256K, and 128K against 512K
    taken in turn (AZL-41: in place of an absolute bound of 2 seconds on 512 KB, which a loaded machine came within a
    factor of three of)"""
    make = LARGE[language][kind]
    func = lambda code: jvm_symbols(code, language)  # noqa: E731
    small, large = _fastest(func, make(1 << 16)), _fastest(func, make(1 << 18))
    assert large < 8 * max(small, 0.1), f"{kind}: 64K took {small:.4f}s, 256K took {large:.4f}s"
    quarter, whole = make(1 << 17), make(1 << 19)
    took_quarter, took_whole = in_turn(lambda: func(quarter), lambda: func(whole))
    assert took_whole < 8 * max(took_quarter, 0.1), f"{kind}: 128K took {took_quarter:.4f}s, 512K took {took_whole:.4f}s"


SUPPRESSION_RUNS = {
    "declaration": LARGE["kotlin"]["suppressions"],
    "file": lambda n: _repeat('@file:Suppress("FunctionName")\n', n, "", "fun F() {}"),
}


@pytest.mark.parametrize("kind", sorted(SUPPRESSION_RUNS))
def test_suppressions_of_one_declaration_are_linear(kind):
    """Many @Suppress annotations in one run before one declaration, or many @file:Suppress annotations: their names
    are gathered in time linear in the number of annotations (AZL-55: they were appended to one tuple, copied at every
    annotation, so 1 MB took twelve times as long as 256K; the 100-millisecond baseline floor of
    test_recognizer_is_linear hid that at 512K). 256K against 1 MB, the fastest of 5 runs each taken in turn, at a
    ratio of at most 8 with the baseline counted as at least 100 ms"""
    make = SUPPRESSION_RUNS[kind]
    quarter, whole = make(1 << 18), make(1 << 20)
    took_quarter, took_whole = in_turn(lambda: jvm_symbols(quarter, "kotlin"), lambda: jvm_symbols(whole, "kotlin"))
    assert took_whole < 8 * max(took_quarter, 0.1), f"{kind}: 256K took {took_quarter:.4f}s, 1 MB took {took_whole:.4f}s"
