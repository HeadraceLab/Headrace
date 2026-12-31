"""CONFIG.md sections 2 to 6 and 11 describe the Java and Kotlin resolution, naming defaults and exemptions,
generated files, function length, duplicates, test-file check and dangerous calls the way the code behaves (split out
of tests/test_jvm_docs.py, which keeps the GUIDE parts and docs/TESTING.md)."""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers import naming
from headrace.checkers.patterns import _JVM_SUGGESTIONS, ForbiddenPatternChecker
from headrace.checkers.base import is_test_path
from headrace.checkers.family_test_rules import in_jvm_test_source_set
from headrace.checkers.naming import NamingChecker
from headrace.checkers.coverage import EXEMPT_NAMES, JVM_TEST_NAMES, TestCoverageChecker
from headrace.core import GENERATED_FILE_SKIPS, JVM_FILE_OUTSIDE_JVM_PROJECT
from headrace.language_table import FAMILY_ROW
from headrace.jvm_symbols import GENERATED_HEADER_LINES, is_generated_jvm, is_test_annotation
from headrace.languages import JVM_LANGUAGES
from headrace.sync import JvmPackageIndex

from _jvm_docs import CONFIG, JAVA_INSTALL_NOTE, KOTLIN_INSTALL_NOTE, JVM_COMMON_NAMES, _section, _cells
from test_jvm_docs import _line


# ---------- CONFIG.md section 2 ----------

def test_config_layers_section_covers_java_and_kotlin():
    block = _section(CONFIG, "## 2. Layers (`layers`)")
    assert "The layer dependency check applies to Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files." in block
    target = _line(_section(block, "### Determining the target layer"), "   - Java and Kotlin imports name a type")
    for phrase in ("the packages that the project's `.java` and `.kt` files declare in their `package` clause",
                   "`import com.acme.repositories.UserRepository` points to the files of package "
                   "`com.acme.repositories` that declare the top-level type `UserRepository`",
                   "the Kotlin top-level function or property `findUser`",
                   "found through the longest prefix that is a project package",
                   "`import com.acme.repositories.*` points to every file of the package that declares a top-level type",
                   "so a `package-info.java` that declares no type is not among them",
                   "A type of the importing file's own package needs no import",
                   "a file without a `package` clause (the default package) is not among them",
                   "a Kotlin type alias counts as a type", "`<FileName>Kt` or the name `@file:JvmName` gives",
                   "points, when no top-level type of that name matches, to the files of that package",
                   "The importing file itself is left out", "never points to test files",
                   "the layer of the first of these files, in path order, that belongs to a layer",
                   "An import that lies under a project package but names nothing found there points to no file"):
        assert phrase in target, phrase
    packages = _section(block, "### Forbidden packages")
    assert "applies to every Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R file" in packages
    entry = _line(packages, "- Java and Kotlin: ")
    assert "matched on `.` segments" in entry and "`org.hibernate` matches `import org.hibernate.Session`" in entry
    assert "and leaves `org.hibernatex` to other entries" in entry
    assert "`java.sql`" in entry and "`import java.sql.*`" in entry
    own = packages[packages.index("in Java and Kotlin, an import counts as the project's own"):]
    assert "whatever its first segment (a library whose own packages lie under `kotlinx`" in own
    assert "under the package of the importing file itself, whatever its first segment" in own
    index = JvmPackageIndex([{"path": "src/W.kt", "package": "kotlinx.widgets", "top_level_types": ["W"]}])
    assert not index.is_external("kotlinx.widgets.W") and index.is_external("kotlinx.coroutines.Job")
    assert not index.is_external("com.acme.fresh.Helper", own_package="com.acme.fresh")
    assert not index.is_external("kotlinx.fresh.Helper", own_package="kotlinx.fresh")
    assert "a package that only test files declare counts as the project's own only for test files" in own


def test_the_jvm_resolution_rules_of_section_2_are_the_index_s():
    """The examples of "Determining the target layer" against the package index (sync.JvmPackageIndex)"""
    repositories = "src/repositories/"
    index = JvmPackageIndex([
        {"path": repositories + "UserRepository.java", "package": "com.acme.repositories",
         "top_level_types": ["UserRepository"]},
        {"path": repositories + "Queries.kt", "package": "com.acme.repositories", "top_level_types": ["UserId"],
         "top_level_functions": ["findUser", "UserRepository"], "file_facade": "QueriesKt"},
        {"path": "src/test/repositories/UserRepositoryTest.java", "package": "com.acme.repositories",
         "top_level_types": ["UserRepositoryTest"]},
        {"path": "src/Default.java", "package": "", "top_level_types": ["Default"]},
    ])
    view = "src/views/UserView.java"
    assert index.targets("com.acme.repositories.UserRepository", view) == [repositories + "UserRepository.java"]
    assert index.targets("com.acme.repositories.UserId", view) == [repositories + "Queries.kt"]
    assert index.targets("com.acme.repositories.QueriesKt.findUser", view) == [repositories + "Queries.kt"]
    assert index.targets("com.acme.repositories.findUser", view) == [repositories + "Queries.kt"]
    assert index.targets("com.acme.repositories.UserRepository.Query", view) == [repositories + "UserRepository.java"]
    assert index.targets("com.acme.repositories.*", view) == [repositories + "Queries.kt",
                                                              repositories + "UserRepository.java"]
    assert index.targets("com.acme.repositories.UserRepository", repositories + "UserRepository.java") == []
    assert index.targets("com.acme.repositories.UserRepositoryTest", view) == []
    assert index.targets("com.acme.repositories.Missing", view) == []
    assert not index.is_external("com.acme.repositories.Missing")
    assert index.packages == {"com.acme.repositories": [repositories + "Queries.kt",
                                                        repositories + "UserRepository.java",
                                                        "src/test/repositories/UserRepositoryTest.java"]}


# ---------- CONFIG.md section 3 ----------

def _table(block, header_start):
    lines = block[block.index(header_start):].splitlines()
    header = _cells(lines[0])
    rows = []
    for line in lines[2:]:
        if not line.startswith("|"):
            break
        rows.append(_cells(line))
    return header, rows


@pytest.mark.parametrize("language", JVM_LANGUAGES)
def test_config_defaults_table_has_the_jvm_column(language):
    header, rows = _table(_section(CONFIG, "## 3. Naming (`naming`)"), "| Item |")
    column = header.index("Java and Kotlin projects")
    by_item = {row[0].strip("`"): row[column] for row in rows}
    for item, style in NamingChecker.LANGUAGE_DEFAULTS[language].items():
        assert by_item[item].startswith(f"`{style}`"), (item, by_item[item])


def test_config_naming_section_gives_the_jvm_exemptions():
    block = _section(CONFIG, "## 3. Naming (`naming`)")
    assert "The naming check applies to Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files." in block
    rules = _line(block, "- Java and Kotlin names are taken from the source")
    for name in ("serialVersionUID", "serialPersistentFields"):
        assert f"`{name}`" in rules, name
    for annotation in ("Test", "ParameterizedTest", "RepeatedTest", "TestFactory", "TestTemplate", "org.junit.Test"):
        assert f"`@{annotation}`" in rules and is_test_annotation(annotation), annotation
    assert "`@Composable`" in rules and "``fun `adds two numbers`()``" in rules
    assert '`@Suppress("FunctionName")`' in rules and '`@Suppress("FunctionNaming")`' in rules
    assert "`@file:Suppress`" in rules
    assert ("written on the function or on a class, interface, or object that holds it (which covers every function "
            "in its body, nested types included)") in rules
    assert naming._JVM_FUNCTION_NAME_SUPPRESSIONS == {"FunctionName", "FunctionNaming"}
    assert "reported as `class name '...'`" in rules and "Constructors carry the name of their class" in rules
    assert ("except a Kotlin type whose name is written in backticks (``class `-JsonUtf8Writer` ``, "
            "``object `users table` ``), which steps outside identifier rules on purpose") in rules
    exempt = _line(block, "- Exempt: files whose stem is")
    assert all(f"`{stem}.java`" in exempt for stem in FAMILY_ROW["jvm"].exempt_file_stems)


def test_config_describes_generated_java_and_kotlin_files():
    block = _section(CONFIG, "### Generated Java and Kotlin files")
    assert f"a comment within its first {GENERATED_HEADER_LINES} lines contains `DO NOT EDIT`, in any case" in block
    assert "`Generated by` followed by the name of the tool (case-sensitive)" in block
    for annotation in ("@Generated", "@javax.annotation.Generated", "@javax.annotation.processing.Generated",
                       "@jakarta.annotation.Generated"):
        assert f"`{annotation}`" in block, annotation
        assert is_generated_jvm(f"{annotation}(\"x\")\npublic class A {{}}\n", "java"), annotation
    for note in GENERATED_FILE_SKIPS:
        assert f'"{note}"' in block, note
    assert is_generated_jvm("// Generated by the protocol buffer compiler.  DO NOT EDIT!\npackage a;\n", "java")
    assert not is_generated_jvm('package a;\n\nclass A { String s = "DO NOT EDIT"; }\n', "java")
    assert not is_generated_jvm("// generated by hand\npackage a\n", "kotlin")


# ---------- CONFIG.md section 4 ----------

def test_config_size_section_covers_java_and_kotlin():
    block = _section(CONFIG, "## 4. Size limits (`size`)")
    assert "| `max_file_lines` | the file's language family's (Built-in limits by language below) | Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R (the file's lines) |" in block
    assert "| `max_function_lines` | the file's language family's (Built-in limits by language below) | Python (Python's `ast`) and R (Headrace's own reader); JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra |" in block
    lengths = _line(block, "- **Function length (lines)**:")
    assert ("For Java, the methods and constructors (the compact constructors of records included) recognized by the "
            "JVM rules") in lengths
    assert "from the line of the method or constructor name to the closing brace" in lengths
    assert "For Kotlin, the `fun` declarations at every level" in lengths
    assert f'`{JAVA_INSTALL_NOTE}`' in lengths and f'`{KOTLIN_INSTALL_NOTE}`' in lengths
    containers = _line(block, "- **Container and leaf functions**:")
    assert "Every Java method and constructor is a leaf as well" in containers
    assert "A Kotlin function that defines named local functions" in containers


# ---------- CONFIG.md section 5 ----------

def test_config_duplicates_section_covers_java_and_kotlin():
    block = _section(CONFIG, "## 5. Duplicate detection (`duplication`)")
    rule = _line(block, "- Java and Kotlin: ")
    assert "the check compares top-level type names" in rule and "in files of different packages" in rule
    assert "Kotlin top-level functions" in rule and "Nested types, methods, constructors, and local functions" in rule
    assert "annotation types, and objects declared at the top level of a file" in rule
    assert "Kotlin type aliases are left out, since an alias re-exports a type" in rule
    assert ("Kotlin declarations marked `private` or `internal` and Java types that are not `public` take no part"
            in rule)
    assert "types annotated `@Deprecated`" in rule
    assert ("A Kotlin extension function is compared with the extension functions on the same receiver type and with "
            "the plain top-level functions of its name") in rule
    skipped = _line(block, "- Skipped: ")
    assert skipped.startswith("- Skipped: in Python and JS/TS, names starting with an underscore, dunders, and "
                              "`test_*` functions")
    assert "Java and Kotlin skip what other packages cannot see" in skipped
    assert "library modules that mirror one API on purpose" in block
    assert "`duplication.ignore`" in block and "`exemptions` (section 10)" in block
    assert "(Python, JS/TS, Go, Java and Kotlin, Rust, PHP, C#, or Swift)" in block
    common = _line(block, "| `skip_common_names` |")
    assert f"for Java and Kotlin: {JVM_COMMON_NAMES}" in common
    assert "and the Kotlin entry point `main` among the top-level functions" in common


def _mirrored_modules(root: Path, rules: str) -> list:
    """Two modules that mirror one API (CONFIG.md section 5's example), with the rules given: the duplication
    findings of the blocking module's Query"""
    for module in ("blocking", "reactive"):
        path = root / module / "src/main/java/a" / module / "Query.java"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"package a.{module};\npublic class Query {{}}\n", encoding="utf-8")
    (root / "settings.gradle.kts").write_text('rootProject.name="x"\ninclude("blocking","reactive")\n',
                                              encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    result = Headrace(str(root)).check_file(str(root / "blocking/src/main/java/a/blocking/Query.java"))
    return [v.message for v in result.violations if v.type == "duplication"]


def test_the_mirrored_api_advice_is_what_a_run_confirms(tmp_path):
    """Wave 4 ruling P2b (row F5): duplication.ignore silences a mirrored-API duplicate; exempting the other module
    silences it too, since an exempt file is no partner in the comparison (W19, ruling D5 of 2026-11-20). Mutant:
    exempt files kept in the name index, or ignore not applied to type names"""
    assert _mirrored_modules(tmp_path / "ignore", "duplication:\n  ignore: [Query, Transaction]\n") == []
    exempt = "exemptions:\n  - pattern: 'reactive/**'\n    reason: mirrors the blocking API\n"
    assert _mirrored_modules(tmp_path / "exempt", exempt) == []


def test_the_mirrored_api_advice_names_only_what_silences_the_duplicate():
    """Wave 4 ruling P2b (row F5): section 5 advises duplication.ignore for mirrored modules and says what an
    exemption does (W19, ruling D5: an exempt module is no partner of the module that mirrors it)"""
    block = _section(CONFIG, "## 5. Duplicate detection (`duplication`)")
    assert "or exempt one module's files with `exemptions`" not in block
    assert ("List those names in `duplication.ignore` (`ignore: [Query, Transaction]`) to keep the check on for the "
            "rest of the project. Exempting one module from `duplication` with `exemptions` (section 10) leaves it "
            "out of the comparison on both sides, so the module that mirrors it is not reported for those names "
            "either, while every other check runs as usual when the exemption names `duplication` in "
            "`checks`.") in block


# ---------- CONFIG.md section 6 ----------

def test_config_test_file_section_covers_java_and_kotlin():
    block = _section(CONFIG, "## 6. Test-file check (`test_presence`)")
    assert "`.java` and `.kt` for Java and Kotlin" in _line(block, "- **Which files are checked**")
    exempt = _line(block, "- **Files that do not require tests**")
    for name in ("package-info.java", "module-info.java"):
        assert f"`{name}`" in exempt and name in EXEMPT_NAMES
    test_files = _line(block, "- **What counts as a test file**")
    for directory in ("src/test", "src/androidTest", "src/integrationTest", "src/functionalTest"):
        assert f"`{directory}`" in test_files
        assert in_jvm_test_source_set(tuple(directory.split("/")))
    assert is_test_path("app/src/test/java/a/AT.java") and not is_test_path("app/src/main/java/a/A.java")
    names = _line(block, "  - Java and Kotlin: ")
    for name in JVM_TEST_NAMES:
        assert f"`{name.format(stem='<Stem>')}`" in names, name
    assert "`UserServiceTest.java` for `UserService.java`" in _line(block, "- **Suggested test file**")
    assert TestCoverageChecker.example_test_name("UserService.java") == "UserServiceTest.java"
    looks = _line(block, "- **Where the tool looks**")
    assert "`src/test/kotlin/com/acme/UserServiceTest.kt`" in looks
    assert ("a file of the source's own directory counts when it is a test file, and a package directory named "
            "`test`, `tests`, or `spec` below a main source set holds main code, so below `src/main` the main class "
            "`CacheBuilderSpec.java` is no test of `CacheBuilder.java`") in looks


def test_the_mirrored_test_of_the_maven_layout_is_found(tmp_path):
    for rel, text in (("pom.xml", "<project/>\n"),
                      ("src/main/java/com/acme/UserService.java", "package com.acme;\n\npublic class UserService {}\n"),
                      ("src/test/kotlin/com/acme/UserServiceTest.kt", "package com.acme\n\nclass UserServiceTest\n")):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    result = Headrace(str(tmp_path)).check_file("src/main/java/com/acme/UserService.java")
    assert [v for v in result.violations if v.type == "test_presence"] == []


# ---------- CONFIG.md section 11 ----------

def test_config_patterns_section_covers_java_and_kotlin():
    block = _section(CONFIG, "## 11. Forbidden patterns (`forbidden_patterns`)")
    assert "It covers Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files" in block
    assert f'`{JVM_FILE_OUTSIDE_JVM_PROJECT.format(language="<language>")}`' in block
    assert "| `languages` | `python`, `javascript`, `typescript`, `go`, `java`, `kotlin`, `rust`, `php`, `csharp`, `swift`, `cpp`, `r`, or a list of them |" in block
    for start in ("- `Runtime.getRuntime().exec(...)`:", "- a `ProcessBuilder` whose first two arguments are a shell",
                  "- `readObject()` of an `ObjectInputStream` or an `XMLDecoder`", "- `eval(` of a `ScriptEngine`:"):
        _line(block, start)
    # Each built-in call under the name the checker reports, with the checker's suggestion
    for name, suggestion in _JVM_SUGGESTIONS.items():
        assert f'as `{name}`, with the suggestion "{suggestion}"' in block, name
    found = ForbiddenPatternChecker({"dangerous_calls": True}).check(
        "class A {\n    void run(String c) throws Exception { Runtime.getRuntime().exec(c); }\n}\n", "java")
    assert [(v.message, v.suggestion) for v in found] == [
        ("forbidden pattern 'Runtime.exec': dangerous call", _JVM_SUGGESTIONS["Runtime.exec"])]
    assert f"`{found[0].message}`" in block
    assert ("A custom pattern without `languages` applies to every language the section covers, the `.go` files of a "
            "Go project, the `.java` and `.kt` files of a Java or Kotlin project, the `.rs` files of a Rust project, "
            "the `.php` files of a PHP project, the `.cs` files of a C# project, and the `.swift` files of a Swift project "
            "included") in block
