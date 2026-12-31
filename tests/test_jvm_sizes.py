"""Java and Kotlin function length with tree-sitter, and the JVM entries of the scan results.

- The tree-sitter extra and the test matrix install the Kotlin grammar (tree-sitter-kotlin), which is loaded as
  `kotlin` for .kt files; Kotlin scripts (.kts) are not handed to tree-sitter. A worker process without the Kotlin
  grammar reports it at the handshake, and a .kt file then gets ts_worker.GRAMMAR_MISSING, as a .go file does for a
  worker without the Go grammar.
- Tree-sitter records of Java methods, constructors and compact constructors and of Kotlin fun declarations (every
  level) are keyed on the line of their name, the line the regex rules of jvm_symbols record, and run from there to
  the end of the function: annotations are not part of a function, as decorators are not for Python. Java methods are
  leaves (lambdas and anonymous classes count towards them); a Kotlin fun holding named local functions is a
  container with its nested functions and own lines.
- The scan takes the JVM symbols from jvm_symbols with or without tree-sitter, and tree-sitter only measures
  function_lines (not for a generated file); entries an earlier program cached are parsed again.
- check_file / check_new_code apply max_function_lines, warn_function_lines and the container rule to Java and Kotlin
  with tree-sitter; without it, for a file larger than HEADRACE_TREE_SITTER_MAX_KB, or when the worker cannot parse
  it, the check is listed in skipped_checks with the Go note's wording and the file's own language label (Java or
  Kotlin). suggest_refactoring and the scan trend cover JVM files.
"""
import sys

import pytest

from headrace import tree_sitter_parser, ts_worker
from headrace.tree_sitter_parser import LANGUAGE_MAP, TS_LANGUAGE_PACKS, TreeSitterParser
from headrace.ts_worker import TreeSitterWorker

from _jvm_sizes import SRC, _pyproject_extra, _matrix_tree_sitter_deps, HIDE_KOTLIN, JAVA, KOTLIN


@pytest.fixture
def kotlin_installed():
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_kotlin")


@pytest.fixture
def kotlin_grammar(kotlin_installed, monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    if "kotlin" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for Kotlin cannot be loaded")


# ---------- 1. The Kotlin grammar ----------

def test_the_tree_sitter_extra_installs_the_kotlin_grammar():
    assert any(item.startswith("tree-sitter-kotlin>=") for item in _pyproject_extra())
    assert any(item.startswith("tree-sitter-java>=") for item in _pyproject_extra())


def test_the_test_matrix_installs_the_kotlin_grammar():
    assert any(item.startswith('"tree-sitter-kotlin>=') for item in _matrix_tree_sitter_deps())
    assert any(item.startswith('"tree-sitter-java>=') for item in _matrix_tree_sitter_deps())


def test_the_kotlin_grammar_is_loaded_from_its_language_package():
    assert TS_LANGUAGE_PACKS["kotlin"] == ("tree_sitter_kotlin", ("language",))
    assert TS_LANGUAGE_PACKS["java"] == ("tree_sitter_java", ("language",))


def test_kotlin_scripts_are_not_handed_to_tree_sitter():
    assert LANGUAGE_MAP[".kt"] == "kotlin" and LANGUAGE_MAP[".java"] == "java"
    assert ".kts" not in LANGUAGE_MAP
    parser = TreeSitterParser()
    assert parser.supports_file("build.gradle.kts") is False
    assert tree_sitter_parser.function_lengths_unavailable("build.gradle.kts", "fun f() {}\n", parser) == (
        tree_sitter_parser.NOT_INSTALLED)


def test_an_installed_kotlin_grammar_is_loaded_and_parses_in_the_worker_process(kotlin_installed):
    parser = tree_sitter_parser.get_tree_sitter_parser()
    assert "kotlin" in parser.get_supported_languages()
    assert parser.supports_file("src/main/kotlin/A.kt")
    result = parser.parse_file("src/main/kotlin/A.kt", "package a\n\nfun run() {\n    println(1)\n}\n")
    assert result is not None and result.language == "kotlin"


@pytest.fixture
def worker_without_kotlin(kotlin_installed):
    pytest.importorskip("tree_sitter_java")
    worker = TreeSitterWorker(command=[sys.executable, "-I", "-c", HIDE_KOTLIN + ts_worker.WORKER_SCRIPT, SRC,
                                       str(ts_worker.memory_limit_bytes())])
    parser = TreeSitterParser()
    parser._worker = worker
    yield parser
    worker.shutdown()


def test_a_worker_without_the_kotlin_grammar_reports_grammar_missing_for_kotlin_files(worker_without_kotlin):
    parser = worker_without_kotlin
    assert "kotlin" in parser._parsers  # this process has the grammar
    assert "kotlin" not in parser._worker.languages() and "java" in parser._worker.languages()
    assert parser.supports_file("A.kt") is False and parser.supports_file("A.java") is True
    code = "fun run() {\n    println(1)\n}\n"
    assert tree_sitter_parser.function_lengths_unavailable("A.kt", code, parser) == ts_worker.GRAMMAR_MISSING
    assert tree_sitter_parser.declared_function_lengths("A.kt", code, [("run", 1)], parser) == (
        {}, ts_worker.GRAMMAR_MISSING)
    assert tree_sitter_parser.function_lengths_unavailable("A.java", "class A {}\n", parser) is None


@pytest.fixture
def java_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_java")
    if "java" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for Java cannot be loaded")


def _records(path, code):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file(path, code)
    return [(f["name"], f["line"], f["length"]) for f in result.functions]


def test_samples_have_the_sizes_they_claim():
    assert len(JAVA.splitlines()) == 37 and len(KOTLIN.splitlines()) == 28


def test_java_records_are_keyed_on_the_line_of_the_name(java_grammar):
    """Methods and constructors (the compact constructor of a record included) start at the line of their name,
    after the annotations before them, as the regex rules record them; the method of the anonymous class inside
    toString is no record of its own"""
    assert _records("Cart.java", JAVA) == [("Cart", 9, 3), ("toString", 15, 10), ("Line", 27, 5), ("changed", 35, 1)]


def test_java_records_carry_no_nesting(java_grammar):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("Cart.java", JAVA)
    assert all("nested_functions" not in f and "own_lines" not in f for f in result.functions)


def test_a_java_name_on_its_own_line_after_the_modifiers_is_the_key(java_grammar):
    code = "class A {\n    @Override\n    public\n    String\n    run() {\n        return \"\";\n    }\n}\n"
    assert _records("A.java", code) == [("run", 5, 3)]


def test_kotlin_records_are_keyed_on_the_line_of_the_name_at_every_level(kotlin_grammar):
    """fun declarations at every level (top-level, local, extension, member, in a companion object), each from the
    line of its name to the end of its body or expression; a backticked name loses its backticks, as in the regex
    rules; the secondary constructor is not a fun declaration"""
    assert _records("Basket.kt", KOTLIN) == [("total", 6, 7), ("clamp", 7, 3), ("shout", 14, 1),
                                             ("adds two numbers", 20, 3), ("empty", 25, 2)]


def test_kotlin_records_carry_their_nesting(kotlin_grammar):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("Basket.kt", KOTLIN)
    nesting = {f["name"]: (f["nested_functions"], f["own_lines"]) for f in result.functions}
    assert nesting == {"total": (1, 4), "clamp": (0, 3), "shout": (0, 1), "adds two numbers": (0, 3),
                       "empty": (0, 2)}


def test_the_annotations_of_a_local_function_count_towards_it(kotlin_grammar):
    """As the decorators of a nested Python function: the annotation lines of a local function are not the outer
    function's own lines"""
    code = ("fun outer() {\n"                    # 1
            "    @Suppress(\"UNUSED\")\n"        # 2
            "    fun helper() {\n"               # 3
            "    }\n"                            # 4
            "    println(1)\n"                   # 5
            "    println(2)\n"                   # 6
            "}\n")                               # 7
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("A.kt", code)
    assert [(f["name"], f["line"], f["length"], f["nested_functions"], f["own_lines"]) for f in result.functions] == [
        ("outer", 1, 7, 1, 4), ("helper", 3, 2, 0, 2)]


def test_a_method_of_an_object_expression_counts_towards_the_function_that_holds_it(kotlin_grammar):
    """A fun inside an object expression is measured on its own (the regex rules list it), and counts towards the
    lines of the function that holds it, as the methods of a Java anonymous class count towards their method: it does
    not make that function a container"""
    code = ("fun start() {\n"                                # 1
            "    val task = object : Runnable {\n"           # 2
            "        override fun run() {\n"                 # 3
            "            println(1)\n"                       # 4
            "        }\n"                                    # 5
            "    }\n"                                        # 6
            "    task.run()\n"                               # 7
            "}\n")                                           # 8
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("A.kt", code)
    assert [(f["name"], f["line"], f["length"], f["nested_functions"], f["own_lines"]) for f in result.functions] == [
        ("start", 1, 8, 0, 8), ("run", 3, 3, 0, 3)]


def test_local_functions_inside_and_outside_an_object_expression(kotlin_grammar):
    """Each function counts the named functions defined in it up to the next object expression: a local fun of the
    outer function is nested in it, a local fun of an object member is nested in that member only"""
    code = ("fun start() {\n"                                # 1
            "    fun local() {\n"                            # 2
            "    }\n"                                        # 3
            "    val task = object : Runnable {\n"           # 4
            "        override fun run() {\n"                 # 5
            "            fun inner() = 1\n"                  # 6
            "            println(inner())\n"                 # 7
            "        }\n"                                    # 8
            "    }\n"                                        # 9
            "}\n")                                           # 10
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("A.kt", code)
    assert [(f["name"], f["line"], f["length"], f["nested_functions"], f["own_lines"]) for f in result.functions] == [
        ("start", 1, 10, 1, 8), ("local", 2, 2, 0, 2), ("run", 5, 4, 1, 3), ("inner", 6, 1, 0, 1)]


def test_the_annotations_of_a_local_function_after_a_statement_count_towards_it(kotlin_grammar):
    """After another statement, the grammar reads the annotation line as an expression of its own: it still belongs
    to the local function, not to the outer function's own lines"""
    code = ("fun container() {\n"          # 1
            "    val a = 1\n"              # 2
            "    fun local1() {\n"         # 3
            "        println(a)\n"         # 4
            "    }\n"                      # 5
            "    @Suppress(\"y\")\n"       # 6
            "    @JvmName(\"z\")\n"        # 7
            "    fun local2() = 2\n"       # 8
            "    local1()\n"               # 9
            "}\n")                         # 10
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("A.kt", code)
    assert [(f["name"], f["line"], f["length"], f["nested_functions"], f["own_lines"]) for f in result.functions] == [
        ("container", 1, 10, 2, 4), ("local1", 3, 3, 0, 3), ("local2", 8, 1, 0, 1)]


def test_a_method_of_a_java_enum_constant_body_is_measured(java_grammar):
    """The body of an enum constant is a class body: its methods are measured as the methods of any type are, and
    the regex rules list them at the same lines"""
    from headrace.jvm_symbols import jvm_functions
    code = ("enum Op {\n"                                   # 1
            "    ADD {\n"                                   # 2
            "        @Override\n"                           # 3
            "        int apply(int a, int b) {\n"           # 4
            "            return a + b;\n"                   # 5
            "        }\n"                                   # 6
            "    },\n"                                      # 7
            "    @Deprecated SUB(\"-\") {\n"                # 8
            "        int apply(int a, int b) { return a - b; }\n"  # 9
            "    },\n"                                      # 10
            "    NONE;\n"                                   # 11
            "    Op() {}\n"                                 # 12
            "    Op(String s) {}\n"                         # 13
            "    abstract int apply(int a, int b);\n"       # 14
            "    int twice(int a) {\n"                      # 15
            "        return apply(a, a);\n"                 # 16
            "    }\n"                                       # 17
            "}\n")                                          # 18
    assert _records("Op.java", code) == [("apply", 4, 3), ("apply", 9, 1), ("Op", 12, 1), ("Op", 13, 1),
                                         ("apply", 14, 1), ("twice", 15, 3)]
    assert [(f.name, f.line) for f in jvm_functions(code, "java")] == [
        ("apply", 4), ("apply", 9), ("Op", 12), ("Op", 13), ("apply", 14), ("twice", 15)]


def test_kotlin_lambdas_and_anonymous_functions_are_no_records(kotlin_grammar):
    code = "fun run() {\n    val f = fun(x: Int) = x\n    listOf(1).forEach { println(it) }\n}\n"
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("A.kt", code)
    assert [(f["name"], f["line"], f["length"], f["nested_functions"]) for f in result.functions] == [
        ("run", 1, 4, 0)]


def test_every_jvm_record_matches_a_function_of_the_regex_rules(java_grammar, kotlin_grammar):
    from headrace.jvm_symbols import jvm_functions
    for path, code, language in (("Cart.java", JAVA, "java"), ("Basket.kt", KOTLIN, "kotlin")):
        declared = [(f.name, f.line) for f in jvm_functions(code, language)]
        assert [(name, line) for name, line, _ in _records(path, code)] == declared
