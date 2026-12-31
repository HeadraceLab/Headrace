"""Naming for Java and Kotlin (the jvm family).

Defaults: PascalCase file names (package-info.java and module-info.java exempt), PascalCase classes (every type
kind), camelCase functions and UPPER_SNAKE_CASE constants (Java static final fields and interface fields, Kotlin
const val). Constructors are not reported; in test files, @Test methods and backticked Kotlin test names are exempt;
naming.ignore applies. Violations read "class name '...'", "function name '...'", "constant name '...'", "file name
'...'", as for the other languages. The project language's defaults come through the rules (ConfigManager,
generate_rules, headrace init) as for Go.
"""
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.checkers.naming import NamingChecker
from headrace.config import ConfigManager

JVM_DEFAULTS = {"files": "PascalCase", "classes": "PascalCase", "functions": "camelCase",
                "constants": "UPPER_SNAKE_CASE"}


def _naming(language: str, code: str, path: str, config=None):
    return [(v.line, v.severity, v.message) for v in NamingChecker(config or {}, language).check(code, path)]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- defaults ----------

@pytest.mark.parametrize("language", ["java", "kotlin"])
def test_jvm_defaults(language):
    assert NamingChecker.has_rules(language)
    assert NamingChecker.default_naming(language) == JVM_DEFAULTS


@pytest.mark.parametrize("language", ["java", "kotlin"])
def test_rules_carry_the_jvm_defaults(tmp_path, language):
    assert ConfigManager(tmp_path, language=language).config["naming"] == JVM_DEFAULTS
    assert ConfigManager(tmp_path, language=language).generate_rules()["naming"] == JVM_DEFAULTS


def test_generate_rules_of_a_java_project(tmp_path):
    _write(tmp_path, {"pom.xml": "", "src/main/java/a/App.java": "package a;\npublic class App {}\n"})
    guard = Headrace(str(tmp_path))
    assert guard.language == "java"
    assert guard.generate_rules()["naming"] == JVM_DEFAULTS


def test_init_writes_the_jvm_defaults(tmp_path, monkeypatch, capsys):
    import yaml
    _write(tmp_path, {"build.gradle.kts": "", "src/main/kotlin/a/App.kt": "package a\nclass App\n"})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "init"])
    cli.main()
    capsys.readouterr()
    rules = yaml.safe_load((tmp_path / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert rules["naming"] == JVM_DEFAULTS


# ---------- Java ----------

JAVA = '''package a;

public class user_service {
    static final int max = 1;
    public static final String DEFAULT_NAME = "x";
    private static final long serialVersionUID = 1L;
    private int count_value;

    user_service() {}

    public void Do_Work() {}

    public void doWork() {}

    interface listener {
        int limit = 2;
        void on_event();
    }

    enum Mode { fast, slow }

    record point(int x) {}

    @interface marker {}
}
'''


def test_java_violations():
    assert _naming("java", JAVA, "src/main/java/a/user_service.java") == [
        (0, "info", "file name 'user_service.java' does not follow the naming convention"),
        (3, "warning", "class name 'user_service' does not follow the naming convention"),
        (4, "info", "constant name 'max' does not follow the naming convention"),
        (11, "warning", "function name 'Do_Work' does not follow the naming convention"),
        (15, "warning", "class name 'listener' does not follow the naming convention"),
        (16, "info", "constant name 'limit' does not follow the naming convention"),
        (17, "warning", "function name 'on_event' does not follow the naming convention"),
        (22, "warning", "class name 'point' does not follow the naming convention"),
        (24, "warning", "class name 'marker' does not follow the naming convention"),
    ]


def test_java_suggestions():
    found = {v.message.split(" '")[0]: v.suggestion for v in NamingChecker({}, "java").check(JAVA, "a/user_service.java")}
    assert found == {
        "file name": "use PascalCase naming",
        "class name": "use PascalCase naming",
        "constant name": "use UPPER_SNAKE_CASE naming for constants (static final fields and const val)",
        "function name": "use camelCase naming",
    }


def test_java_constructors_and_methods_named_like_the_class_are_not_reported():
    code = "class Box {\n    Box() {}\n    public Box(int x) {}\n    public Box Box() { return null; }\n}\n"
    assert _naming("java", code, "Box.java") == []


@pytest.mark.parametrize("name", ["package-info.java", "module-info.java"])
def test_java_info_files_are_exempt(name):
    assert _naming("java", "package a;\n", f"src/main/java/a/{name}") == []


def test_java_upper_case_runs_are_accepted():
    code = "class URLParser {\n    String getURL() { return null; }\n    static final int HTTP_PORT = 80;\n}\n"
    assert _naming("java", code, "URLParser.java") == []


def test_naming_ignore_applies():
    code = "class legacy_box {\n    void legacy_call() {}\n    static final int legacy_max = 1;\n}\n"
    assert _naming("java", code, "legacy_box.java", {"ignore": ["legacy_*"]}) == []


# ---------- Kotlin ----------

KOTLIN = '''package a

const val max = 3
const val MAX_RETRIES = 3
val notAConstant = 1

class my_class {
    fun Do_Work() {}
    fun doWork() {}
    companion object {
        const val limit = 1
    }
}

object my_object

fun `has a space`() {}

fun String.Shout(): String = this
'''


def test_kotlin_violations():
    assert _naming("kotlin", KOTLIN, "src/main/kotlin/a/my_file.kt") == [
        (0, "info", "file name 'my_file.kt' does not follow the naming convention"),
        (3, "info", "constant name 'max' does not follow the naming convention"),
        (7, "warning", "class name 'my_class' does not follow the naming convention"),
        (8, "warning", "function name 'Do_Work' does not follow the naming convention"),
        (11, "info", "constant name 'limit' does not follow the naming convention"),
        (15, "warning", "class name 'my_object' does not follow the naming convention"),
        (17, "warning", "function name 'has a space' does not follow the naming convention"),
        (19, "warning", "function name 'Shout' does not follow the naming convention"),
    ]


def test_kotlin_composable_functions_may_use_pascal_case():
    code = "@Composable\nfun Greeting(name: String) {}\n@Preview @Composable fun GreetingPreview() {}\nfun Other() {}\n"
    assert _naming("kotlin", code, "Ui.kt") == [
        (4, "warning", "function name 'Other' does not follow the naming convention")]


# ---------- test files ----------

JAVA_TEST = '''package a;

import org.junit.jupiter.api.Test;

class AppTest {
    @Test
    void adds_two_numbers() {}

    @org.junit.Test public void Legacy_Style() {}

    @ParameterizedTest
    @ValueSource(ints = {1, 2})
    void with_values(int x) {}

    void Helper_method() {}
}
'''

KOTLIN_TEST = '''package a

class AppTest {
    @Test
    fun `adds two numbers`() {}

    @Test
    fun adds_numbers() {}

    fun Helper_method() {}

    fun `handles empty input`() = check()
}
'''


def test_java_test_methods_are_exempt_in_test_files():
    assert _naming("java", JAVA_TEST, "src/test/java/a/AppTest.java") == [
        (15, "warning", "function name 'Helper_method' does not follow the naming convention")]


def test_kotlin_backticked_and_test_functions_are_exempt_in_test_files():
    assert _naming("kotlin", KOTLIN_TEST, "src/test/kotlin/a/AppTest.kt") == [
        (10, "warning", "function name 'Helper_method' does not follow the naming convention")]


def test_a_test_named_file_is_a_test_file_outside_the_main_source_sets():
    assert _naming("kotlin", KOTLIN_TEST, "lib/a/AppTest.kt") == [
        (10, "warning", "function name 'Helper_method' does not follow the naming convention")]


def test_a_test_named_file_below_a_main_source_set_is_main_code():
    found = [message for _, _, message in _naming("kotlin", KOTLIN_TEST, "src/main/kotlin/a/AppTest.kt")]
    assert found == ["function name 'adds two numbers' does not follow the naming convention",
                     "function name 'adds_numbers' does not follow the naming convention",
                     "function name 'Helper_method' does not follow the naming convention",
                     "function name 'handles empty input' does not follow the naming convention"]


def test_test_exemptions_hold_only_in_test_files():
    found = [message for _, _, message in _naming("kotlin", KOTLIN_TEST, "src/main/kotlin/a/AppChecks.kt")]
    assert found == ["function name 'adds two numbers' does not follow the naming convention",
                     "function name 'adds_numbers' does not follow the naming convention",
                     "function name 'Helper_method' does not follow the naming convention",
                     "function name 'handles empty input' does not follow the naming convention"]


def test_a_parameter_annotation_does_not_make_a_java_test_method():
    code = ("package a;\n\nclass FooTest {\n    void Helper_one(@TestParameter boolean flag) {}\n"
            "    void Helper_two(boolean flag) {}\n    @Test void Real_test(@TestParameter boolean flag) {}\n}\n")
    assert _naming("java", code, "src/test/java/a/FooTest.java") == [
        (4, "warning", "function name 'Helper_one' does not follow the naming convention"),
        (5, "warning", "function name 'Helper_two' does not follow the naming convention")]


def test_java_method_annotations_come_from_before_the_parameters():
    from headrace.jvm_symbols import jvm_symbols
    code = "class A {\n    @Nullable public <T> T bounded(@NonNull T x, @Size(max = 3) int y) { return x; }\n}\n"
    assert [f.annotations for f in jvm_symbols(code, "java").functions] == [("Nullable",)]


# ---------- fixed serialization names ----------

def test_java_serialization_fields_are_exempt_from_the_constant_rule():
    code = ("package a;\n\npublic class Ticket implements java.io.Serializable {\n"
            "    private static final long serialVersionUID = 1L;\n"
            "    private static final java.io.ObjectStreamField[] serialPersistentFields = {};\n"
            "    private static final int otherField = 1;\n}\n")
    assert _naming("java", code, "src/main/java/a/Ticket.java") == [
        (6, "info", "constant name 'otherField' does not follow the naming convention")]


def test_kotlin_serial_version_uid_is_exempt_from_the_constant_rule():
    code = "package a\n\nclass Ticket : java.io.Serializable {\n    companion object {\n" \
           "        private const val serialVersionUID = 1L\n        const val otherField = 1\n    }\n}\n"
    assert _naming("kotlin", code, "src/main/kotlin/a/Ticket.kt") == [
        (6, "info", "constant name 'otherField' does not follow the naming convention")]


def test_kotlin_backticked_type_names_are_exempt_from_the_class_rule():
    """A backticked name is chosen to step outside identifier rules (moshi's -JsonUtf8Writer, hidden from Java;
    Exposed's test tables named as phrases), in main code as in tests"""
    code = ("package a\n\ninternal class `-JsonUtf8Writer` {\n    object `users table` {\n    }\n}\n"
            "class bad_name\ninterface `my api`\n")
    for path in ("src/main/kotlin/a/Writer.kt", "src/test/kotlin/a/WriterTest.kt"):
        assert _naming("kotlin", code, path) == [
            (7, "warning", "class name 'bad_name' does not follow the naming convention")]


# ---------- Kotlin suppressions ----------

@pytest.mark.parametrize("inspection", ["FunctionName", "FunctionNaming"])
def test_kotlin_suppress_function_name_exempts_that_function(inspection):
    code = (f'package a\n\n@Suppress("{inspection}")\nfun Year(value: Int) = value\n\n'
            f'@Suppress("unused", "{inspection}")\n@JvmStatic\nfun Month(value: Int) = value\n\n'
            '@Suppress("unused")\nfun Day(value: Int) = value\n\nfun Week(value: Int) = value\n')
    assert _naming("kotlin", code, "src/main/kotlin/a/Dates.kt") == [
        (11, "warning", "function name 'Day' does not follow the naming convention"),
        (13, "warning", "function name 'Week' does not follow the naming convention")]


@pytest.mark.parametrize("annotation", ['@file:Suppress("FunctionName")', '@file : Suppress("unused", "FunctionNaming")',
                                        '@file:kotlin.Suppress(names = ["FunctionName"])'])
def test_kotlin_file_suppress_function_name_exempts_the_file(annotation):
    code = f'{annotation}\n\npackage a\n\nfun Year(value: Int) = value\nclass my_class\n'
    assert _naming("kotlin", code, "src/main/kotlin/a/Dates.kt") == [
        (6, "warning", "class name 'my_class' does not follow the naming convention")]


def test_kotlin_suppress_names_in_comments_or_other_strings_do_not_count():
    code = ('package a\n\n// @file:Suppress("FunctionName")\nval s = "@Suppress(\\"FunctionName\\")"\n'
            '@Suppress("Function" + "Name")\nfun Year(value: Int) = value\n')
    assert [m for _, _, m in _naming("kotlin", code, "src/main/kotlin/a/Dates.kt")] == [
        "function name 'Year' does not follow the naming convention"]


@pytest.mark.parametrize("inspection", ["FunctionName", "FunctionNaming"])
@pytest.mark.parametrize("keyword", ["class Builder", "object Builder", "interface Builder"])
def test_kotlin_suppress_on_a_type_covers_its_functions_and_nested_types(inspection, keyword):
    code = (f'package a\n\n@Suppress("{inspection}")\n{keyword} {{\n    fun When(x: Int) = x\n'
            '    class Inner {\n        fun Else(x: Int) = x\n    }\n}\n\n'
            'fun After(x: Int) = x\n\n@Suppress("unused")\nclass Other {\n    fun Then(x: Int) = x\n}\n')
    assert _naming("kotlin", code, "src/main/kotlin/a/Builder.kt") == [
        (11, "warning", "function name 'After' does not follow the naming convention"),
        (15, "warning", "function name 'Then' does not follow the naming convention")]


def test_kotlin_suppress_on_a_nested_type_covers_only_that_type():
    code = ('package a\n\nclass Outer {\n    fun First(x: Int) = x\n    @Suppress("FunctionName")\n'
            '    object Inner {\n        fun Second(x: Int) = x\n    }\n    fun Third(x: Int) = x\n}\n')
    assert _naming("kotlin", code, "src/main/kotlin/a/Outer.kt") == [
        (4, "warning", "function name 'First' does not follow the naming convention"),
        (9, "warning", "function name 'Third' does not follow the naming convention")]


def test_kotlin_suppress_of_nested_types_adds_to_that_of_the_enclosing_type():
    code = ('package a\n\n@Suppress("FunctionName")\nclass Outer {\n    @Suppress("unused")\n'
            '    object Inner {\n        fun Second(x: Int) = x\n    }\n}\n')
    assert _naming("kotlin", code, "src/main/kotlin/a/Outer.kt") == []


def test_kotlin_suppress_on_a_type_without_a_body_covers_nothing_after_it():
    code = ('package a\n\n@Suppress("FunctionName")\nclass Empty(val x: Int)\n'
            'fun After(x: Int) {\n}\n@Suppress("FunctionName")\nobject Marker\nclass Next {\n    fun Later() {}\n}\n')
    assert _naming("kotlin", code, "src/main/kotlin/a/Empty.kt") == [
        (5, "warning", "function name 'After' does not follow the naming convention"),
        (10, "warning", "function name 'Later' does not follow the naming convention")]


# ---------- through the checks ----------

def test_check_file_reports_jvm_naming_and_lists_no_naming_skip(tmp_path):
    root = _write(tmp_path, {"pom.xml": "", "src/main/java/a/Bad.java": "package a;\nclass Bad {\n    void Do_It() {}\n}\n",
                             "src/main/kotlin/a/Worse.kt": "package a\nfun Do_It() {}\n"})
    guard = Headrace(str(root))
    for rel in ("src/main/java/a/Bad.java", "src/main/kotlin/a/Worse.kt"):
        result = guard.check_file(rel)
        assert [v.message for v in result.violations if v.type == "naming"] == [
            "function name 'Do_It' does not follow the naming convention"], rel
        assert not any(note.startswith("naming") for note in result.skipped_checks), result.skipped_checks


def test_the_other_jvm_language_follows_the_configured_naming(tmp_path):
    root = _write(tmp_path, {"pom.xml": "", ".headrace/rules.yaml": "naming:\n  functions: snake_case\n",
                             "src/main/kotlin/a/Tool.kt": "package a\nfun do_work() {}\nfun doWork() {}\n"})
    result = Headrace(str(root)).check_file("src/main/kotlin/a/Tool.kt")
    assert [v.message for v in result.violations if v.type == "naming"] == [
        "function name 'doWork' does not follow the naming convention"]


def test_check_naming_tool_path(tmp_path):
    root = _write(tmp_path, {"build.gradle.kts": ""})
    guard = Headrace(str(root))
    messages = [v.message for v in guard.check_naming("class bad_name\n", "src/main/kotlin/A.kt")]
    assert messages == ["class name 'bad_name' does not follow the naming convention"]
