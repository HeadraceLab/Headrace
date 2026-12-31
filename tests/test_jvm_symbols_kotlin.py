"""The Java and Kotlin recognizer (headrace.jvm_symbols): Kotlin (split out of tests/test_jvm_symbols.py,
whose docstring describes the rules)."""
import pytest

from headrace.jvm_symbols import jvm_functions, jvm_symbols

from _jvm_symbols import line_of, JAVA, KOTLIN, PROPERTIES, _scan


# ---------- Kotlin ----------

def test_kotlin_package_and_imports():
    symbols = jvm_symbols(KOTLIN, "kotlin")
    assert symbols.package == "org.example.pipeline"
    assert [(i.name, i.line) for i in symbols.imports] == [
        ("kotlin.math.sqrt", 4), ("kotlinx.coroutines.flow.*", 5), ("org.example.util.Helper", 6)]


@pytest.mark.parametrize("code, imports", [
    ("import a.B; import c.D\n", [("a.B", 1), ("c.D", 1)]),
    ("import a.B as X; import c.D as Y;\n", [("a.B", 1), ("c.D", 1)]),
    ("package p; import c.D\n", [("c.D", 1)]),
    ("import a.B;import c.D\nimport e.F\n", [("a.B", 1), ("c.D", 1), ("e.F", 2)]),
    # inside a string the text stays masked
    ('val s = "x; import q.Q"\n', []),
])
def test_kotlin_imports_separated_by_semicolons_are_all_recorded(code, imports):
    assert [(i.name, i.line) for i in jvm_symbols(code, "kotlin").imports] == imports


def test_a_declaration_after_an_import_on_the_same_line_is_recorded():
    symbols = jvm_symbols("import a.B; class C\nimport c.D; fun g() = 1\n", "kotlin")
    # Kotlin has imports in the file's header alone: the class ends it, so "import c.D" after it is none (N-49)
    assert [i.name for i in symbols.imports] == ["a.B"]
    assert [t.name for t in symbols.types] == ["C"]
    assert [f.name for f in symbols.functions] == ["g"]


def test_kotlin_types():
    found = jvm_symbols(KOTLIN, "kotlin").types
    assert [(t.name, t.line, t.kind, t.top_level) for t in found] == [
        ("AnomalyRecord", line_of(KOTLIN, "data class"), "class", True),
        ("Callback", line_of(KOTLIN, "fun interface"), "interface", True),
        ("Singleton", line_of(KOTLIN, "object Singleton"), "object", True),
        ("Mode", line_of(KOTLIN, "enum class"), "class", True),
        ("Shape", line_of(KOTLIN, "sealed interface"), "interface", True),
        ("Audit", line_of(KOTLIN, "annotation class"), "class", True),
        ("Pipeline", line_of(KOTLIN, "class Pipeline"), "class", True),
        ("Companion", line_of(KOTLIN, "companion object {"), "object", False),
        ("Factory", line_of(KOTLIN, "class Factory"), "class", True),
        ("Builder", line_of(KOTLIN, "companion object Builder"), "object", False),
    ]


def test_kotlin_functions():
    found = jvm_symbols(KOTLIN, "kotlin").functions
    assert [(f.name, f.line, f.top_level) for f in found] == [
        ("call", line_of(KOTLIN, "fun call()"), False),
        ("f", line_of(KOTLIN, "fun f()"), False),
        ("create", line_of(KOTLIN, "fun create()"), False),
        ("processEvents", line_of(KOTLIN, "suspend fun processEvents"), False),
        ("localHelper", line_of(KOTLIN, "fun localHelper"), False),
        ("build", line_of(KOTLIN, "fun build"), False),
        ("shout", line_of(KOTLIN, "fun String.shout"), True),
        ("second", line_of(KOTLIN, "List<T>.second"), True),
        ("rf", line_of(KOTLIN, "rf()"), True),
        ("adds two numbers", line_of(KOTLIN, "`adds two numbers`"), True),
        ("main", line_of(KOTLIN, "fun main"), True),
        ("run", line_of(KOTLIN, "override fun run"), False),
    ]
    by_name = {f.name: f for f in found}
    assert by_name["processEvents"].annotations == ("Deprecated", "Suppress")
    assert by_name["adds two numbers"].backticked and not by_name["main"].backticked
    assert not any(f.constructor for f in found)


def test_kotlin_constants_are_const_val():
    found = jvm_symbols(KOTLIN, "kotlin").constants
    assert [(c.name, c.line) for c in found] == [
        ("MAX_RETRIES", line_of(KOTLIN, "MAX_RETRIES")), ("defaultName", line_of(KOTLIN, "defaultName")),
        ("LIMIT", line_of(KOTLIN, "LIMIT")),
    ]


def test_kotlin_properties():
    found = jvm_symbols(PROPERTIES, "kotlin").properties
    assert [(p.name, p.line, p.top_level) for p in found] == [
        ("MAX", 3, True), ("defaultName", 4, True), ("counter", 5, True), ("lazyValue", 6, True),
        ("lastChar", 7, True), ("second", 8, True), ("shared", 9, True), ("late", 10, True), ("odd name", 11, True),
        ("id", 13, False), ("label", 13, False), ("size", 14, False), ("LIMIT", 16, False),
        ("local", 21, False), ("other", 22, False), ("url", 27, False),
    ]


def test_kotlin_property_line_is_the_name_line():
    code = "@Deprecated(\"x\")\nval\n    old = 1\n"
    assert [(p.name, p.line) for p in jvm_symbols(code, "kotlin").properties] == [("old", 3)]


def test_java_records_no_properties():
    assert jvm_symbols(JAVA, "java").properties == []


def test_kotlin_function_line_is_the_name_line_not_the_annotation_line():
    code = "class T {\n    @Test\n    @DisplayName(\"x\")\n    fun addsNumbers() {}\n}\n"
    assert [(f.name, f.line, f.annotations) for f in jvm_functions(code, "kotlin")] == [
        ("addsNumbers", 4, ("Test", "DisplayName"))]


@pytest.mark.parametrize("code, classes", [
    ('val s = "${ "class X" }"\n', []),
    ("class A {\n    companion object\n    fun f() {}\n}\n", ["A", "Companion"]),
    ("val anon = object : Runnable {}\nobject Named\n", ["Named"]),
    ("val k = A::class\nval j = A::class.java\n", []),
    ("typealias Name = String\n", ["Name"]),
    ("@Generated(\"x\") class G\n", ["G"]),
])
def test_kotlin_types_edge_cases(code, classes):
    assert [t.name for t in jvm_symbols(code, "kotlin").types] == classes


TYPEALIASES = '''package a

typealias UserId = String
class Box
typealias Predicate<T> = (T) -> Boolean
@Deprecated("old") typealias LegacyId = Int
private typealias Handler = (Event) -> Unit
val notAnAlias = "typealias Fake = Int"
'''


def test_kotlin_typealiases_are_top_level_types():
    found = jvm_symbols(TYPEALIASES, "kotlin").types
    assert [(t.name, t.line, t.kind, t.top_level, t.annotations) for t in found] == [
        ("UserId", 3, "typealias", True, ()),
        ("Box", 4, "class", True, ()),
        ("Predicate", 5, "typealias", True, ()),
        ("LegacyId", 6, "typealias", True, ("Deprecated",)),
        ("Handler", 7, "typealias", True, ()),
    ]


def test_scan_entry_lists_typealiases_among_the_classes(tmp_path):
    (tmp_path / "Aliases.kt").write_text(TYPEALIASES, encoding="utf-8")
    entry = _scan(tmp_path, "kotlin", False)["files"][0]
    assert entry["classes"] == ["UserId", "Box", "Predicate", "LegacyId", "Handler"]


def test_kotlin_annotations_reach_the_declaration_through_modifiers():
    code = '@Generated("gen")\npublic data class G(val x: Int)\n@Composable @Preview(widthDp = 3) private fun Greeting() {}\n'
    symbols = jvm_symbols(code, "kotlin")
    assert symbols.types[0].annotations == ("Generated",)
    assert symbols.functions[0].annotations == ("Composable", "Preview")


def test_kotlin_modifiers_are_collected_across_annotations():
    code = ('package a\n\nprivate @JvmName("helperName") fun helper() = 1\n'
            'internal @JvmInline value class Id(val v: Int)\n'
            'public @Deprecated("x", level = DeprecationLevel.HIDDEN) @kotlin.jvm.JvmStatic suspend fun f() {}\n'
            'private @get:JvmName("n") @Volatile internal fun g() {}\n'
            'val x = run { 1 }\n@JvmName("h") fun h() {}\n'
            'fun k() { return@k }\nfun m() {}\n')
    symbols = jvm_symbols(code, "kotlin")
    assert [(f.name, f.modifiers) for f in symbols.functions] == [
        ("helper", ("private",)), ("f", ("public", "suspend")), ("g", ("private", "internal")), ("h", ()),
        ("k", ()), ("m", ())]
    assert [(t.name, t.modifiers) for t in symbols.types] == [("Id", ("internal", "value"))]
    assert symbols.functions[1].annotations == ("Deprecated", "kotlin.jvm.JvmStatic")


def test_kotlin_annotations_do_not_leak_past_a_statement():
    code = "@Suppress(\"x\") val a = 1\nfun f() {}\nclass C(@Named(\"n\") val x: Int)\nfun g() {}\n"
    symbols = jvm_symbols(code, "kotlin")
    assert [(f.name, f.annotations) for f in symbols.functions] == [("f", ()), ("g", ())]


def test_kotlin_label_references_are_not_annotations():
    code = "fun outer() {\n    run {\n        if (x) return@run\n        fun local() {}\n    }\n}\n"
    assert [(f.name, f.annotations) for f in jvm_functions(code, "kotlin")] == [("outer", ()), ("local", ())]
