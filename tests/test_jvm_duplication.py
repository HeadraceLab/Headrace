"""Duplicate detection for Java and Kotlin (the jvm family).

Two rules, both about names, not code:
- top-level type names (class, interface, enum, record, annotation, object) declared in files of different packages
  are reported in both directions, as "class name '...' is already defined in other files: ...": the analogue of Go's
  exported package-level functions;
- Kotlin top-level (package-level) functions of the same name in files of different packages are reported as for the
  other languages, as "function name '...' ...".

Files are compared by the package they declare, not by their directory (Kotlin files need not sit in their package's
directory): two files of one package are never compared (a type cannot be declared twice in one package, and two
top-level functions of one name there are overloads). Nested types, methods and member functions, test files and
generated files take no part. While skip_common_names is on, the built-in common type names (Main, Application, App,
Config, Constants, Utils, Util, Helper, Helpers, Module, Factory, Builder, Result, Request, Response, Model, Dto,
Entity, Package) and the Kotlin entry point main are skipped; duplication.ignore applies to both kinds. JVM files are
compared with JVM files only, Java and Kotlin with each other.
"""
import pytest

from headrace.checkers.duplication import DuplicationChecker

from _jvm_duplication import (RULES, _project, _duplicates, _class_defined_in, _function_defined_in, MODEL_USER,
                              DTO_USER, FILES, GENERATED_USER)


# ---------- Top-level types ----------

def test_top_level_types_of_the_same_name_in_two_packages_are_reported_both_ways(tmp_path):
    guard = _project(tmp_path, FILES)
    assert guard.language == "java"
    assert _duplicates(guard, MODEL_USER) == [(3, _class_defined_in("User", DTO_USER))]
    assert _duplicates(guard, DTO_USER) == [(4, _class_defined_in("User", MODEL_USER))]


def test_the_type_duplicate_carries_its_suggestion(tmp_path):
    guard = _project(tmp_path, FILES)
    [violation] = [v for v in guard.check_file(MODEL_USER).violations if v.type == "duplication"]
    assert (violation.severity, violation.suggestion) == ("warning", "consider renaming it or reusing the existing class")


def test_check_new_code_reports_a_type_duplicate(tmp_path):
    guard = _project(tmp_path, {MODEL_USER: FILES[MODEL_USER]})
    result = guard.check_new_code(DTO_USER, FILES[DTO_USER])
    assert [(v.line, v.message) for v in result.violations if v.type == "duplication"] == [
        (4, _class_defined_in("User", MODEL_USER))]


@pytest.mark.parametrize("declaration", ["public interface User {}", "public enum User { A }",
                                         "public @interface User {}", "public record User(int id) {}",
                                         "public final class User {}", "@Entity public class User {}"])
def test_every_kind_of_java_type_takes_part(tmp_path, declaration):
    guard = _project(tmp_path, {MODEL_USER: FILES[MODEL_USER],
                                DTO_USER: f"package com.acme.dto;\n\n{declaration}\n"})
    assert _duplicates(guard, DTO_USER) == [(3, _class_defined_in("User", MODEL_USER))]


@pytest.mark.parametrize("declaration", ["class User", "data class User(val name: String)", "interface User",
                                         "object User", "enum class User { A }", "sealed interface User",
                                         "annotation class User"])
def test_kotlin_types_are_compared_with_java_types(tmp_path, declaration):
    kotlin = "src/main/kotlin/com/acme/api/User.kt"
    guard = _project(tmp_path, {MODEL_USER: FILES[MODEL_USER], kotlin: f"package com.acme.api\n\n{declaration}\n"})
    assert _duplicates(guard, kotlin) == [(3, _class_defined_in("User", MODEL_USER))]
    assert _duplicates(guard, MODEL_USER) == [(3, _class_defined_in("User", kotlin))]


def test_nested_types_take_no_part(tmp_path):
    guard = _project(tmp_path, {
        "src/main/java/a/Tree.java": "package a;\n\npublic class Tree {\n    static class Node {}\n}\n",
        "src/main/java/b/Graph.java": "package b;\n\npublic class Graph {\n    class Node {}\n}\n",
        "src/main/kotlin/c/List.kt": "package c\n\nclass Chain {\n    class Node\n    companion object\n}\n",
        "src/main/java/d/Node.java": "package d;\n\npublic class Node {}\n",
    })
    for rel in ("src/main/java/a/Tree.java", "src/main/java/b/Graph.java", "src/main/kotlin/c/List.kt",
                "src/main/java/d/Node.java"):
        assert _duplicates(guard, rel) == [], rel


def test_methods_and_member_functions_take_no_part(tmp_path):
    guard = _project(tmp_path, {
        "src/main/java/a/A.java": "package a;\n\npublic class A {\n    void run() {}\n}\n",
        "src/main/java/b/B.java": "package b;\n\npublic class B {\n    void run() {}\n}\n",
        "src/main/kotlin/c/C.kt": "package c\n\nclass C {\n    fun run() {}\n}\n",
        "src/main/kotlin/d/D.kt": "package d\n\nfun run() {}\n",
    })
    for rel in ("src/main/java/a/A.java", "src/main/java/b/B.java", "src/main/kotlin/c/C.kt",
                "src/main/kotlin/d/D.kt"):
        assert _duplicates(guard, rel) == [], rel


# ---------- Packages, not directories ----------

def test_files_are_compared_by_their_package_and_not_their_directory(tmp_path):
    """Two files in one directory that declare different packages are compared; two files in different directories
    of one package are not (a type cannot be declared twice in one package)"""
    guard = _project(tmp_path, {
        "src/main/kotlin/flat/User.kt": "package com.acme.model\n\nclass User\n",
        "src/main/kotlin/flat/UserDto.kt": "package com.acme.dto\n\nclass User\n",
        "src/main/kotlin/one/Ext.kt": "package com.acme.text\n\nfun slugify(s: String) = s\n",
        "src/main/kotlin/two/Ext.kt": "package com.acme.text\n\nfun slugify(s: String, max: Int) = s\n",
    })
    assert _duplicates(guard, "src/main/kotlin/flat/User.kt") == [
        (3, _class_defined_in("User", "src/main/kotlin/flat/UserDto.kt"))]
    assert _duplicates(guard, "src/main/kotlin/one/Ext.kt") == []
    assert _duplicates(guard, "src/main/kotlin/two/Ext.kt") == []


def test_files_without_a_package_are_one_package(tmp_path):
    guard = _project(tmp_path, {"A.java": "public class Shape {}\n", "tools/B.kt": "class Shape\n",
                                "src/main/java/c/Shape.java": "package c;\n\npublic class Shape {}\n"})
    assert _duplicates(guard, "A.java") == [(1, _class_defined_in("Shape", "src/main/java/c/Shape.java"))]
    assert _duplicates(guard, "src/main/java/c/Shape.java") == [
        (3, _class_defined_in("Shape", "A.java", "tools/B.kt"))]


# ---------- Kotlin top-level functions ----------

def test_kotlin_top_level_functions_of_the_same_name_in_two_packages_are_reported_both_ways(tmp_path):
    guard = _project(tmp_path, {
        "src/main/kotlin/a/Text.kt": "package com.acme.a\n\nfun slugify(s: String) = s\n",
        "src/main/kotlin/b/Strings.kt": "package com.acme.b\n\n/** Slugs. */\nfun String.slugify(): String {\n"
                                        "    return this\n}\n",
    }, marker="settings.gradle.kts")
    assert guard.language == "kotlin"
    assert _duplicates(guard, "src/main/kotlin/a/Text.kt") == [
        (3, _function_defined_in("slugify", "src/main/kotlin/b/Strings.kt"))]
    assert _duplicates(guard, "src/main/kotlin/b/Strings.kt") == [
        (4, _function_defined_in("slugify", "src/main/kotlin/a/Text.kt"))]


def test_type_and_function_duplicates_of_one_file_come_out_in_line_order(tmp_path):
    guard = _project(tmp_path, {
        "src/main/kotlin/a/Mixed.kt": "package a\n\nfun slugify() = 1\n\nclass User\n",
        "src/main/kotlin/b/Other.kt": "package b\n\nclass User\n\nfun slugify() = 2\n",
    })
    assert _duplicates(guard, "src/main/kotlin/a/Mixed.kt") == [
        (3, _function_defined_in("slugify", "src/main/kotlin/b/Other.kt")),
        (5, _class_defined_in("User", "src/main/kotlin/b/Other.kt"))]

def test_a_function_and_a_type_of_the_same_name_are_not_duplicates(tmp_path):
    guard = _project(tmp_path, {"src/main/kotlin/a/User.kt": "package a\n\nclass Account\n",
                                "src/main/kotlin/b/Make.kt": "package b\n\nfun Account(): Any = 1\n"})
    assert _duplicates(guard, "src/main/kotlin/a/User.kt") == []
    assert _duplicates(guard, "src/main/kotlin/b/Make.kt") == []


def test_kotlin_main_is_skipped_while_skip_common_names_is_on(tmp_path):
    files = {"src/main/kotlin/a/App.kt": "package a\n\nfun main() {}\n",
             "src/main/kotlin/b/Tool.kt": "package b\n\nfun main(args: Array<String>) {}\n"}
    assert _duplicates(_project(tmp_path / "on", files), "src/main/kotlin/a/App.kt") == []
    guard = _project(tmp_path / "off", files, rules=RULES + "duplication:\n  skip_common_names: false\n")
    assert _duplicates(guard, "src/main/kotlin/a/App.kt") == [
        (3, _function_defined_in("main", "src/main/kotlin/b/Tool.kt"))]


# ---------- Common names, ignore ----------

COMMON_TYPE_NAMES = ["Main", "Application", "App", "Config", "Constants", "Utils", "Util", "Helper", "Helpers", "Module",
                     "Factory", "Builder", "Result", "Request", "Response", "Model", "Dto", "Entity", "Package"]


def test_the_common_type_names_are_the_documented_list():
    assert DuplicationChecker.JVM_COMMON_TYPE_NAMES == set(COMMON_TYPE_NAMES)
    assert DuplicationChecker.JVM_COMMON_FUNCTION_NAMES == {"main"}


@pytest.mark.parametrize("name", COMMON_TYPE_NAMES)
def test_common_type_names_are_skipped(tmp_path, name):
    guard = _project(tmp_path, {"src/main/java/a/X.java": f"package a;\n\npublic class {name} {{}}\n",
                                "src/main/kotlin/b/Y.kt": f"package b\n\nobject {name}\n"})
    assert _duplicates(guard, "src/main/java/a/X.java") == []
    assert _duplicates(guard, "src/main/kotlin/b/Y.kt") == []


def test_common_type_names_are_reported_when_skip_common_names_is_off(tmp_path):
    rules = RULES + "duplication:\n  skip_common_names: false\n"
    guard = _project(tmp_path, {"src/main/java/a/Config.java": "package a;\n\npublic class Config {}\n",
                                "src/main/java/b/Config.java": "package b;\n\npublic class Config {}\n"}, rules=rules)
    assert _duplicates(guard, "src/main/java/a/Config.java") == [
        (3, _class_defined_in("Config", "src/main/java/b/Config.java"))]


def test_duplication_ignore_applies_to_types_and_functions(tmp_path):
    rules = RULES + "duplication:\n  ignore: [\"User\", \"slug*\"]\n"
    guard = _project(tmp_path, {**FILES, "src/main/kotlin/a/T.kt": "package a\n\nfun slugify() = 1\n",
                                "src/main/kotlin/b/T.kt": "package b\n\nfun slugify() = 2\n"}, rules=rules)
    for rel in (MODEL_USER, DTO_USER, "src/main/kotlin/a/T.kt", "src/main/kotlin/b/T.kt"):
        assert _duplicates(guard, rel) == [], rel


def test_duplicate_detection_can_be_switched_off_for_jvm_files(tmp_path):
    guard = _project(tmp_path, FILES, rules=RULES + "duplication:\n  enabled: false\n")
    assert _duplicates(guard, MODEL_USER) == []


# ---------- Test files and generated files ----------

def test_test_files_take_no_part(tmp_path):
    guard = _project(tmp_path, {
        MODEL_USER: FILES[MODEL_USER],
        "src/test/java/com/acme/fixtures/User.java": "package com.acme.fixtures;\n\nclass User {}\n",
        "src/test/kotlin/com/acme/util/Slugs.kt": "package com.acme.util\n\nfun slugify() = 1\n",
        "src/main/kotlin/com/acme/text/Slugs.kt": "package com.acme.text\n\nfun slugify() = 2\n",
    })
    assert _duplicates(guard, MODEL_USER) == []
    assert _duplicates(guard, "src/test/java/com/acme/fixtures/User.java") == []
    assert _duplicates(guard, "src/main/kotlin/com/acme/text/Slugs.kt") == []
    assert _duplicates(guard, "src/test/kotlin/com/acme/util/Slugs.kt") == []


def test_generated_files_take_no_part(tmp_path):
    generated = "gen/com/acme/proto/User.java"
    annotated = "src/main/kotlin/com/acme/gen/Slugs.kt"
    guard = _project(tmp_path, {
        MODEL_USER: FILES[MODEL_USER], generated: GENERATED_USER,
        annotated: "package com.acme.gen\n\n@Generated(\"kapt\")\nclass User\n",
    })
    assert _duplicates(guard, MODEL_USER) == []
    assert _duplicates(guard, generated) == []
    assert _duplicates(guard, annotated) == []
    result = guard.check_new_code("src/main/java/com/acme/other/User.java", GENERATED_USER.replace("proto", "other"))
    assert [v for v in result.violations if v.type == "duplication"] == []


# ---------- Other languages, masking, notes ----------

def test_jvm_files_are_not_compared_with_other_languages(tmp_path):
    guard = _project(tmp_path, {
        "src/main/kotlin/a/Slugs.kt": "package a\n\nfun slugify() = 1\n\nclass Parser\n",
        "tools/slugs.py": "def slugify():\n    return 1\n\nclass Parser:\n    pass\n",
        "web/slugs.js": "function slugify() { return 1; }\nclass Parser {}\nmodule.exports = {slugify, Parser};\n",
    })
    for rel in ("src/main/kotlin/a/Slugs.kt", "tools/slugs.py", "web/slugs.js"):
        assert _duplicates(guard, rel) == [], rel


def test_declarations_in_comments_and_strings_are_not_duplicates(tmp_path):
    guard = _project(tmp_path, {
        MODEL_USER: FILES[MODEL_USER],
        "src/main/java/com/acme/dto/Doc.java": ("package com.acme.dto;\n\n// class User {}\n/* class User {} */\n"
                                                "class Doc {\n    String s = \"class User {}\";\n"
                                                "    String t = \"\"\"\n        class User {}\n        \"\"\";\n}\n"),
        "src/main/kotlin/com/acme/api/Doc.kt": ("package com.acme.api\n\n// class User\nval s = \"class User\"\n"
                                                "val t = \"\"\"\nclass User\nfun slugify()\n\"\"\"\n"),
    })
    assert _duplicates(guard, MODEL_USER) == []


def test_the_duplicate_check_is_not_listed_as_skipped_for_jvm_files(tmp_path):
    guard = _project(tmp_path, FILES)
    for rel, language in ((MODEL_USER, "java"), ("src/main/kotlin/a/B.kt", "kotlin")):
        code = FILES.get(rel, "package a\n\nclass B\n")
        for notes in (guard.check_new_code(rel, code).skipped_checks, guard.skipped_checks(rel, code)):
            assert f"duplicate detection (not checked for {language})" not in notes


@pytest.mark.parametrize("language", ["java", "kotlin"])
def test_duplicate_detection_supports_java_and_kotlin(language):
    assert DuplicationChecker.supports(language) is True


def test_more_than_three_other_files_are_summarized(tmp_path):
    files = {f"src/main/java/p{i}/User.java": f"package p{i};\n\npublic class User {{}}\n" for i in range(5)}
    guard = _project(tmp_path, files)
    assert _duplicates(guard, "src/main/java/p0/User.java") == [(3, _class_defined_in(
        "User", "src/main/java/p1/User.java, src/main/java/p2/User.java, src/main/java/p3/User.java and others "
                "(4 files in all)"))]
