"""Kotlin files the grammar cannot read in full: the unread functions, their notes and the scan warnings
(section 7 of the JVM sizes suite, split out of tests/test_jvm_sizes.py, whose docstring describes the
rules)."""
import pytest

from headrace import tree_sitter_parser
from headrace.scanning import ProjectScanning

from _jvm_sizes import JAVA, KOTLIN, _project, _entry, JAVA_FILE, KOTLIN_FILE, _sizes, _checks, _guard


@pytest.fixture
def kotlin_installed():
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_kotlin")


@pytest.fixture
def kotlin_grammar(kotlin_installed, monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    if "kotlin" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for Kotlin cannot be loaded")


@pytest.fixture
def java_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_java")
    if "java" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for Java cannot be loaded")


@pytest.fixture
def jvm_grammars(java_grammar, kotlin_grammar):
    return None


# ---------- 7. Kotlin files the grammar cannot read in full ----------

# The Kotlin grammar does not know when guards (is X if cond ->, Kotlin 2.2): the function that holds one has an
# error node inside; here the error lies on the guard's line and the node ends at the function's closing brace, so
# the function keeps its length (an error node can also run far past the function's end: GUARD_TO_THE_END)
WHEN_GUARD = """package a

class Query {
    fun where(op: Op): Query {
        when (op) {
            is Eq if op.strict -> strict(op)
            else -> other(op)
        }
        return this
    }

    fun after(x: Int): Int {
        return x + 1
    }

    fun third() {
        println(3)
    }
}
"""
# Error recovery that leaves no function node at all: every function of the file lies in one error node
ALL_IN_ERROR = """package a

fun where(op: Op): Query {
    when (op) {
        is Eq if op.strict -> strict(op)
        else -> other(op)
    }
    return this
}

fun after(x: Int): Int {
    return x + 1
}

fun third() {
    println(3)
}
"""
UNREADABLE_NOTES = {1: "function length for Kotlin (tree-sitter could not read 1 function of this file)",
                    3: "function length for Kotlin (tree-sitter could not read 3 functions of this file)"}
UNREADABLE_WARNINGS = {
    1: ("tree-sitter could not read 1 function of this file; it is not measured (a name shared with a measured "
        "function keeps that function's length in function_lines)"),
    3: ("tree-sitter could not read 3 functions of this file; they are not measured (a name shared with a measured "
        "function keeps that function's length in function_lines)")}


# A one-token error inside a long function (a doubled comma): the grammar recovers on that line and the node ends at
# the function's closing brace, so the function keeps its length
ONE_TOKEN_ERROR = ("package a\n\nfun big(x: Int): Int {\n"
                   + "".join(f"    println({i})\n" for i in range(28))
                   + "    val y = foo(1,, 2)\n"
                   + "".join(f"    println({i})\n" for i in range(28))
                   + "    return x\n}\n\nfun after(x: Int): Int {\n    return x + 1\n}\n")
# Error recovery that runs a function node past its closing brace: the error in where (a property named like the soft
# keyword where) spans several lines and takes in warn as well
RUNS_PAST_ITS_BRACE = """package a

class Query {
    fun where(predicate: Op): Query {
        where?.let {
        }
        where = predicate
        return this
    }

    fun warn(count: Int) {
        log(
            "Current size ${count} exceeds the threshold for transaction ${id} "
        )
    }
}

/**
 * Adds `andPart` to the having condition with `and` operator.
 * @return same Query instance which was provided as a receiver.
 */
fun Query.andHaving(andPart: Op): Query = this
"""
# Two errors on different lines (a string left without its call, and the where?.let of the soft keyword where): the node
# ends at the function's closing brace, but the errors are not confined to one line
TWO_ERROR_LINES = """package a

class H2 {
    fun delete(where: Op?, limit: Int?): String {
        if (limit != null) {
            fail("no limit")
        }
        val part = targets.singleOrNull()
                "no join part"
            )
        return with(QueryBuilder(true)) {
            +" WHEN MATCHED"
            where?.let {
                +" AND "
                +it
            }
            +" THEN DELETE"
            toString()
        }
    }

    fun after(x: Int): Int {
        return x + 1
    }
}
"""
# A one-line error holding an unclosed {: in the masked source the function's { is closed by a brace after the node's
# end, so the node does not end where the function does
UNCLOSED_BRACE = """package a

fun big(x: Int): Int {
    println(0)
    val y = foo({)
    println(1)
    return x
}

fun after(x: Int): Int {
    return x + 1
}

fun third() {
}
"""
# A when guard whose error recovery takes in the rest of the file: no function node is left
GUARD_TO_THE_END = WHEN_GUARD.replace("""
    fun after(x: Int): Int {
        return x + 1
    }

    fun third() {
        println(3)
    }
}
""", """
    fun warn(count: Int) {
        log("Current size ${count} exceeds the threshold")
    }
}

/**
 * Adds `andPart` to the having condition.
 */
fun Query.andHaving(andPart: Op): Query = this
""")


# An annotated local function after another statement, with the annotation on the line of fun: the grammar reads it
# without an error as an annotated expression, so no record matches the regex function local
ANNOTATED_LOCAL = """package a

fun outer(): Int {
    val y = 1
    @Suppress("UNUSED") fun local() {
        println(y)
    }
    local()
    return y
}
"""


def test_a_kotlin_function_with_an_error_on_one_line_keeps_its_record(kotlin_grammar):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("Query.kt", WHEN_GUARD)
    assert result.has_error
    assert [(f["name"], f["line"], f["length"]) for f in result.functions] == [
        ("where", 4, 7), ("after", 12, 3), ("third", 16, 3)]


def test_a_kotlin_file_without_errors_has_none(kotlin_grammar, java_grammar):
    assert not tree_sitter_parser.get_tree_sitter_parser().parse_file("Basket.kt", KOTLIN).has_error
    assert not tree_sitter_parser.get_tree_sitter_parser().parse_file("Cart.java", JAVA).has_error


@pytest.mark.parametrize("code, unread", [(ANNOTATED_LOCAL, 1), (ALL_IN_ERROR, 3)])
def test_unreadable_kotlin_functions_are_named_in_skipped_checks(tmp_path, jvm_grammars, code, unread):
    guard = _guard(tmp_path, marker="settings.gradle.kts")
    for result in _checks(guard, KOTLIN_FILE, code):
        assert UNREADABLE_NOTES[unread] in result.skipped_checks
    assert guard.skipped_checks(KOTLIN_FILE, code) == guard.check_new_code(KOTLIN_FILE, code).skipped_checks


def test_the_readable_functions_of_such_a_file_are_still_checked(tmp_path, jvm_grammars):
    rules = "size:\n  max_function_lines: 2\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules, marker="settings.gradle.kts")
    result = guard.check_new_code(KOTLIN_FILE, ANNOTATED_LOCAL)
    assert _sizes(result) == [(3, "function 'outer' exceeds 2 lines (8 lines)", "warning")]


@pytest.mark.parametrize("code, unread, lines", [
    (ANNOTATED_LOCAL, 1, {"outer": 8, "local": 0}), (ALL_IN_ERROR, 3, {"where": 0, "after": 0, "third": 0})])
def test_the_scan_entry_of_such_a_file_carries_a_warning(tmp_path, kotlin_grammar, code, unread, lines):
    root = _project(tmp_path, {"src/main/kotlin/a/Query.kt": code}, marker="settings.gradle.kts")
    for _ in range(2):  # the warning is kept in the caches: the content decides it
        for project_map in (ProjectScanning(root, "kotlin", gitignore=None).project_map,
                            ProjectScanning(root, "kotlin", gitignore=None).scan_parallel()):
            entry = _entry(project_map, "src/main/kotlin/a/Query.kt")
            assert entry["function_lines"] == lines
            assert entry["warning"] == UNREADABLE_WARNINGS[unread]
            assert f"src/main/kotlin/a/Query.kt: {UNREADABLE_WARNINGS[unread]}" in project_map["warnings"]


def test_a_one_line_error_inside_a_kotlin_function_keeps_its_length(tmp_path, jvm_grammars):
    assert ONE_TOKEN_ERROR.count("\n") == 66
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("Big.kt", ONE_TOKEN_ERROR)
    assert result.has_error
    assert [(f["name"], f["line"], f["length"]) for f in result.functions] == [("big", 3, 60), ("after", 64, 3)]
    rules = "size:\n  max_function_lines: 50\ntest_presence:\n  enabled: false\n"
    guard = _guard(tmp_path, rules=rules, marker="settings.gradle.kts")
    for result in _checks(guard, KOTLIN_FILE, ONE_TOKEN_ERROR):
        assert _sizes(result) == [(3, "function 'big' exceeds 50 lines (60 lines)", "warning")]
        assert not any("could not read" in note for note in result.skipped_checks)


@pytest.mark.parametrize("code, records, unread", [
    (RUNS_PAST_ITS_BRACE, [], 3), (GUARD_TO_THE_END, [], 3), (TWO_ERROR_LINES, [("after", 22, 3)], 1),
    (UNCLOSED_BRACE, [("after", 10, 3), ("third", 14, 2)], 1)])
def test_a_kotlin_error_that_runs_past_the_function_drops_its_record(tmp_path, jvm_grammars, code, records, unread):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("Query.kt", code)
    assert result.has_error
    assert [(f["name"], f["line"], f["length"]) for f in result.functions] == records
    guard = _guard(tmp_path, marker="settings.gradle.kts")
    for result in _checks(guard, KOTLIN_FILE, code):
        assert UNREADABLE_NOTES[unread] in result.skipped_checks


def test_a_kotlin_function_without_a_record_is_unreadable_without_an_error(tmp_path, jvm_grammars):
    assert not tree_sitter_parser.get_tree_sitter_parser().parse_file("Outer.kt", ANNOTATED_LOCAL).has_error
    details, reason = tree_sitter_parser.declared_function_details(
        "Outer.kt", ANNOTATED_LOCAL, [("outer", 3), ("local", 5)])
    assert reason == tree_sitter_parser.UNREADABLE and set(details) == {("outer", 3)}
    guard = _guard(tmp_path, marker="settings.gradle.kts")
    for result in _checks(guard, KOTLIN_FILE, ANNOTATED_LOCAL):
        assert UNREADABLE_NOTES[1] in result.skipped_checks


def test_an_unread_function_that_shares_a_name_keeps_the_measured_length(tmp_path, kotlin_grammar):
    """function_lines is keyed by name: an unread function whose name a measured function shares shows that
    function's length, while the warning still counts it"""
    code = ANNOTATED_LOCAL + "\nfun local(): Int {\n    return 1\n}\n"
    root = _project(tmp_path, {"src/main/kotlin/a/Query.kt": code}, marker="settings.gradle.kts")
    entry = _entry(ProjectScanning(root, "kotlin", gitignore=None).project_map, "src/main/kotlin/a/Query.kt")
    assert entry["function_lines"] == {"outer": 8, "local": 3}
    assert entry["warning"] == UNREADABLE_WARNINGS[1]


def test_java_and_kotlin_files_the_grammar_reads_carry_no_such_note(tmp_path, jvm_grammars):
    guard = _guard(tmp_path)
    for rel, code in ((JAVA_FILE, JAVA), (KOTLIN_FILE, KOTLIN)):
        for result in _checks(guard, rel, code):
            assert not any("could not read" in note for note in result.skipped_checks)
