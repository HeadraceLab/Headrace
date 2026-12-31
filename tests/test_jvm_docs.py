"""The public documents describe the Java and Kotlin support the way the code behaves.

- GUIDE.md: the "Supported languages" table gives the Java and Kotlin extensions and project markers (each marker
  detects its language, and the extensions are the ones a Java or Kotlin project scans), the detection paragraph gives
  the order, the Kotlin DSL rule and the `.kts` build scripts; the overview's conventions bullet, the install texts and
  the MCP paragraph name both languages; the "Features" rows name them where they apply, with the JVM naming defaults,
  test names, dangerous calls and skipped-check sentences; "Known limitations" has the JVM recognition item and names
  Java and Kotlin in the tree-sitter, container and dependency items, and the scan scope names the JVM build output;
- CONFIG.md: section 2 (resolution through the declared packages, dotted `forbidden_packages` prefixes), section 3 (the
  JVM defaults column, the exemptions, the generated-file rule), section 4 (Java leaves from the name line, Kotlin
  containers, the skip sentences), section 5 (type names across packages, the common names), section 6 (test names,
  test source sets, the mirrored path) and section 11 (dangerous calls, `languages`, the widening of custom patterns);
- docs/API.md: the language values, the Java and Kotlin scan entry (`package`, `top_level_functions`), the
  `skipped_checks` sentences, the checkers, the import resolver, `should_skip_dir` and the tree-sitter helpers;
- docs/CHANGELOG.md: the [Unreleased] section has one entry per Java and Kotlin feature, in the style of the Go entries,
  the new modules (which exist, and source_masking imports nothing from the package), and the changed scan entries,
  `.kts` scripts and Gradle detection.

The install sentences, the common names and the dangerous calls are read from the code (core, duplication, patterns),
so the documents quote what the checks say.

This file keeps the GUIDE parts, docs/TESTING.md and the helpers that hold an assert; the CONFIG.md part is in
tests/test_jvm_docs_config.py, the docs/API.md and CHANGELOG part in tests/test_jvm_docs_api.py, and the shared
header in tests/_jvm_docs.py.
"""
import re

import pytest

from headrace import tree_sitter_parser
from headrace.checkers.duplication import DuplicationChecker
from headrace.checkers.base import is_code_file
from headrace.checkers.naming import NamingChecker
from headrace.checkers.coverage import JVM_TEST_NAMES
from headrace.core import GENERATED_FILE_SKIPS, JVM_FILE_OUTSIDE_JVM_PROJECT, KOTLIN_FUNCTION_LENGTH_SKIPS
from headrace.jvm_symbols import GENERATED_HEADER_LINES
from headrace.languages import EXTENSION_MAP, JVM_LANGUAGES
from headrace.source_walk import JVM_OUTPUT_DIRS
from headrace.sync import JvmPackageIndex, ResolutionContext
from headrace.utils import detect_language

from _jvm_docs import (ROOT, README, CONFIG, API, TESTING, MATRIX, JVM_LANGUAGE_NAMES, ALL_PUBLIC, JAVA_INSTALL_NOTE,
                       JVM_COMMON_NAMES, _section, _cells, _mark, _unreleased)


def test_the_listed_common_names_are_the_checker_s():
    assert set(re.findall(r"`(\w+)`", JVM_COMMON_NAMES)) == DuplicationChecker.JVM_COMMON_TYPE_NAMES
    assert DuplicationChecker.JVM_COMMON_FUNCTION_NAMES == {"main"}


def _line(text, start):
    """The line (a list item, a table row or a paragraph) that starts with the given text"""
    found = [line for line in text.splitlines() if line.startswith(start)]
    assert len(found) == 1, (start, len(found))
    return found[0]


def _language_row(name):
    return _cells(_line(_section(README, "## Supported languages"), f"| {name} |"))


def _feature_row(name):
    return _cells(_line(_section(README, "## Features"), f"| {name} |"))


# ---------- GUIDE: Supported languages ----------

@pytest.mark.parametrize("language", JVM_LANGUAGES)
def test_language_row_extensions_are_the_ones_the_project_scans(language):
    cells = _language_row(JVM_LANGUAGE_NAMES[language])
    assert set(re.findall(r"`(\.[a-z]+)`", cells[1])) == EXTENSION_MAP[language] == {".java", ".kt"}
    own = {"java": ".java", "kotlin": ".kt"}[language]
    assert cells[1].startswith(f"`{own}`, plus "), "each row names its own extension first"


@pytest.mark.parametrize("language", JVM_LANGUAGES)
def test_every_marker_of_the_language_row_detects_that_language(language, tmp_path):
    markers = re.findall(r"`([^`]+)`", _language_row(JVM_LANGUAGE_NAMES[language])[2])
    assert markers
    for index, marker in enumerate(markers):
        assert detect_language(_mark(tmp_path / str(index), marker), gitignore=None) == language, marker


def test_the_markers_of_both_rows_are_all_the_jvm_markers():
    markers = {m for name in JVM_LANGUAGE_NAMES.values() for m in re.findall(r"`([^`]+)`", _language_row(name)[2])}
    assert markers == {"pom.xml", "build.gradle", "settings.gradle", "build.gradle.kts", "settings.gradle.kts",
                       "src/main/kotlin"}


def _detection_paragraph():
    return next(p for p in _section(README, "## Supported languages").split("\n\n") if p.startswith("Auto-detection"))


def test_detection_paragraph_gives_the_order_and_the_kotlin_dsl_rule(tmp_path):
    paragraph = _detection_paragraph()
    assert "then Go, then Kotlin, then Java, then Rust, then PHP for any other `composer.json`, then R for a `renv.lock` or `*.Rproj` file at the project root with such an R file, and then C++ for a `Makefile`" in paragraph
    assert ("a project with `build.gradle.kts` or `settings.gradle.kts` is identified as Kotlin, also when a `pom.xml` "
            "or `build.gradle` sits next to it, unless its application sources are Java files only") in paragraph
    assert detect_language(_mark(_mark(tmp_path / "both", "build.gradle.kts"), "pom.xml"), gitignore=None) == "kotlin"
    java_only = _mark(tmp_path / "dsl", "build.gradle.kts")
    (java_only / "src/main/java/a").mkdir(parents=True)
    (java_only / "src/main/java/a/A.java").write_text("package a;\n\nclass A {}\n", encoding="utf-8")
    assert detect_language(java_only, gitignore=None) == "java"
    assert detect_language(_mark(_mark(tmp_path / "py", "pyproject.toml"), "pom.xml"), gitignore=None) == "python"


def test_kotlin_scripts_are_stated_as_not_scanned():
    section = _section(README, "## Supported languages")
    assert ("Kotlin script files (`.kts`), such as `build.gradle.kts` and `settings.gradle.kts`, are build scripts and "
            "configuration, and are not scanned or checked") in section
    assert not is_code_file("build.gradle.kts", "kotlin") and not is_code_file("tools/x.kts", "java")


def test_mixed_projects_paragraph_covers_jvm_projects():
    paragraph = _line(README, "A project can hold Python and JavaScript/TypeScript side by side.")
    assert ("in a Java or Kotlin project, the scan covers the `.java` and `.kt` files too, a Java project's `.kt` files and "
            "a Kotlin project's `.java` files included") in paragraph


# ---------- GUIDE: overview, install, MCP ----------

def test_conventions_bullet_for_java_and_kotlin():
    bullet = _line(_section(README, "## What Headrace checks"), "- **Java and Kotlin**:")
    for phrase in ("`.java` and `.kt` files alike", "from the line of their name to the closing brace",
                   "from the line of `fun` to the end of the body or expression", "`skipped_checks`",
                   "`DO NOT EDIT`", "`Generated by`", f"first {GENERATED_HEADER_LINES} lines", "`@Generated`",
                   "skips naming, file length, function length and the test-file check",
                   "one family, as JavaScript and TypeScript are"):
        assert phrase in bullet, phrase
    assert len(GENERATED_FILE_SKIPS) == 4


def test_install_texts_name_java_and_kotlin():
    assert ('python3 -m pip install ".[tree-sitter]"       # to use Headrace with function length (lines) for JS/TS, Go, '
            'Java, Kotlin, Rust, PHP, C#, Swift, and C++ as well') in README
    assert ("The optional `tree-sitter` extra adds function length (lines), duplicate bodies, and nesting depth for "
            "JavaScript, TypeScript, Go, Java, Kotlin, "
            "Rust, PHP, C#, Swift, and C++"
            ", and methods per class (off by default) for JavaScript, TypeScript, Java, Kotlin, PHP, C#, Swift, and C++.") in README


def test_mcp_paragraph_covers_java_and_kotlin_files():
    paragraph = _line(README, "Five tools carry the everyday workflow:")
    assert "its Java and Kotlin files when Java or Kotlin is a project language" in paragraph
    assert "`HEADRACE_LANGUAGE=java`" in paragraph and "`HEADRACE_LANGUAGE=kotlin`" in paragraph


# ---------- GUIDE: Features ----------

@pytest.mark.parametrize("name", ["Layer dependencies", "Naming", "Duplicate detection", "Test-file check",
                                  "Forbidden patterns", "Circular dependencies", "Skipped checks"])
def test_feature_rows_apply_to_java_and_kotlin(name):
    assert _feature_row(name)[-1] == ALL_PUBLIC


def test_size_row_gives_java_and_kotlin_function_length():
    cells = _feature_row("Size limits")
    assert cells[-1] == ("File length (lines): Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R; function length (lines): Python "
                         "and R, and JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra; "
        "methods per class: Python, and JS/TS, Java, Kotlin, PHP, C#, Swift, and C++ with the `tree-sitter` extra (off by default: set `size.max_class_methods`; test code left out)"
                         "; nesting depth: Python and R, and JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra")
    assert ("for Java methods and constructors from the line of their name to the closing brace, each a leaf, and for "
            "Kotlin functions from the line of `fun` to the end of the body or expression") in cells[1]


def test_layer_row_gives_the_dotted_forbidden_packages_rule():
    assert ("by package prefix on `.` segments in Java and Kotlin, for example `org.hibernate` or `java.sql`"
            in _feature_row("Layer dependencies")[1])


@pytest.mark.parametrize("language", JVM_LANGUAGES)
def test_naming_row_gives_the_jvm_defaults(language):
    defaults = NamingChecker.LANGUAGE_DEFAULTS[language]
    row = _feature_row("Naming")[1]
    assert (f"for Java and Kotlin, file names and class names in `{defaults['files']}`, function and method names in "
            f"`{defaults['functions']}`, and constants (`static final` fields and `const val`) in "
            f"`{defaults['constants']}` by default") in row
    assert defaults["classes"] == defaults["files"]


def test_duplicate_row_gives_the_jvm_rules():
    row = _feature_row("Duplicate detection")[1]
    assert ("In Java and Kotlin, the check compares top-level type names (classes, interfaces, enums, records, "
            "annotation types, and objects) in files of different packages, and Kotlin top-level functions in "
            "different packages, an extension function with those on the same receiver and with the plain functions "
            "of its name;") in row
    assert ("type aliases are left out, since an alias re-exports a type, and so are Kotlin `private` and `internal` "
            "declarations, Java types that are not `public`, and types annotated `@Deprecated`") in row
    assert ("In Python and JS/TS, private names (a leading underscore), dunders, and `test_*` functions do not "
            "participate") in row


def test_test_file_row_gives_the_jvm_test_names():
    row = _feature_row("Test-file check")[1]
    for name in JVM_TEST_NAMES:
        assert f"`{name.format(stem='<Stem>')}`" in row, name
    assert "`src/test/java`" in row and "`src/test/kotlin`" in row


def test_forbidden_patterns_row_gives_the_jvm_dangerous_calls():
    row = _feature_row("Forbidden patterns")[1]
    for call in ("`Runtime.getRuntime().exec(...)`", "`ProcessBuilder`", "`ObjectInputStream`", "`XMLDecoder`",
                 "`ScriptEngine`"):
        assert call in row, call


def test_skipped_checks_row_quotes_the_jvm_sentences():
    row = _feature_row("Skipped checks")[1]
    assert f'`{JVM_FILE_OUTSIDE_JVM_PROJECT.format(language="<language>")}`' in row
    assert f'`{JAVA_INSTALL_NOTE}`' in row
    assert "a generated Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, or R file" in row


# ---------- GUIDE: known limitations, scan scope ----------

def test_known_limitations_give_the_jvm_rules():
    item = _line(_section(README, "## Known limitations"), "- **JVM recognition is approximate**:")
    for phrase in ("Kotlin block comments nest", "a lone CR counts as a line break",
                   "the methods and constructors of every type in the file, nested types included",
                   "an unnamed companion object is `Companion`", "with `static` and aliases dropped and wildcards kept",
                   "each file records its `package`", "a type of the same package needs no import",
                   "Kotlin script files (`.kts`)", "every Java method is a leaf",
                   "a Kotlin function that defines named local functions is a container"):
        assert phrase in item, phrase


def test_tree_sitter_item_names_every_measured_language():
    item = _line(_section(README, "## Known limitations"), "- **Regex-based parsing is approximate**:")
    assert ("a Go, Java, Kotlin, Rust, PHP, C#, Swift, or C++ file lists the same sentences with its own language in place of "
            "JavaScript/TypeScript") in item
    assert "the function length (lines) of JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ functions is likewise recorded as 0" in item


def test_container_and_dependency_items_cover_java_and_kotlin():
    limitations = _section(README, "## Known limitations")
    containers = _line(limitations, "- **Container and leaf functions**:")
    assert "JS/TS and Kotlin functions are classified with tree-sitter" in containers
    assert "every Go function, Java method, Rust function, PHP function, C# function, Swift function, and R function is a leaf" in containers
    dependencies = _line(limitations, "- **Recognition of dependencies between files**:")
    for phrase in ("Java and Kotlin imports", "`import a.b.C` links to the files of package `a.b` that declare the "
                   "top-level type `C`", "the Kotlin top-level function or property `f`",
                   "`import a.b.*` to every file of the package that declares a top-level type, function, or property"):
        assert phrase in dependencies, phrase


def test_scan_scope_names_the_jvm_build_output():
    scope = _line(README, "- **Scan scope**:")
    assert ("a `build` directory next to a `build.gradle` or `build.gradle.kts`, and a `target` directory next to a "
            "`pom.xml`") in scope
    assert JVM_OUTPUT_DIRS == {"build": ("build.gradle", "build.gradle.kts"), "target": ("pom.xml",)}


# ---------- docs/TESTING.md ----------

def test_testing_matrix_line_names_the_kotlin_grammar_the_script_installs():
    found = [line for line in TESTING.splitlines() if re.match(r"scripts/test-matrix\.sh --tree-sitter +#", line)]
    assert len(found) == 1, found
    line = found[0]
    assert "the Kotlin, Rust, PHP, C#, Swift, and C++ grammars included" in line
    deps = re.search(r"^TS_DEPS=\((.*?)\)", MATRIX, re.S | re.M)
    names = {re.split(r"[<>=!~,;\s]", item.strip('"'), maxsplit=1)[0] for item in deps.group(1).split()} if deps else set()
    assert deps and {"tree-sitter-kotlin", "tree-sitter-rust"} <= names


def _test_source(name):
    return (ROOT / "tests" / name).read_text(encoding="utf-8")


def test_testing_timing_paragraph_gives_the_jvm_rules():
    """The Kotlin floor of the recognizer timing test rises to 100 ms, the fastest of 5 runs (Swift review,
    Addendum 5); the paragraph and the test's source are checked together"""
    paragraph = _line(TESTING, "The timing tests (")
    symbols = paragraph[paragraph.index("`tests/test_jvm_symbols.py::test_recognizer_is_linear`"):]
    assert symbols.startswith("`tests/test_jvm_symbols.py::test_recognizer_is_linear` takes the fastest of 5 "
                              "runs, compares 64K with 256K at a ratio of at most 8 (with the baseline counted as at "
                              "least 100 milliseconds), and 128K with 512K on the same terms, the two taken in turn")
    source = _test_source("test_jvm_symbols.py")
    assert "from _timing import fastest as _fastest" in source and "large < 8 * max(small, 0.1)" in source
    assert "in_turn(lambda: func(quarter), lambda: func(whole))" in source and "make(1 << 17), make(1 << 19)" in source
    assert ("`tests/test_jvm_symbols.py::test_suppressions_of_one_declaration_are_linear` compares 256K of `@Suppress` "
            "annotations before one declaration with 1 MB on the same terms, the two taken in turn") in paragraph
    assert "make(1 << 18), make(1 << 20)" in source and "took_whole < 8 * max(took_quarter, 0.1)" in source
    assert 'in_turn(lambda: jvm_symbols(quarter, "kotlin"), lambda: jvm_symbols(whole, "kotlin"))' in source
    assert ("`tests/test_jvm_masking.py::test_kotlin_template_masking_is_linear` takes the fastest of 5 runs, "
            "compares 64K with 256K at a ratio of at most 8 (with the baseline counted as at "
            "least 100 milliseconds, since the 64K input runs in a few milliseconds and a loaded machine would otherwise "
            "fail the ratio), and 128K with 512K on the same terms, the two taken in turn") in paragraph
    source = _test_source("test_jvm_masking.py")
    assert "from _timing import fastest as _best" in source and "large_time < 8 * max(small_time, 0.1)" in source
    assert "took_whole < 8 * max(took_quarter, 0.1)" in source
    assert ("`tests/test_jvm_patterns.py::test_jvm_dangerous_calls_take_linear_time` takes the fastest and bounds each "
            "crafted input at 1 second, with no ratio") in paragraph
    source = _test_source("test_jvm_patterns.py")
    assert "def _fastest(code, language, runs=3):" in source and "assert took < 1.0" in source
    assert "The Java and Kotlin timing tests: " in paragraph


def test_api_md_documents_the_resolution_of_the_dependency_checker():
    """DependencyChecker(..., resolution=...) with ResolutionContext and JvmPackageIndex, the example it gives, and
    what project_files does for Java and Kotlin"""
    from headrace.checker import DependencyChecker
    item = _line(API, '- `DependencyChecker(layers, language="java", resolution=...)`')
    for phrase in ("`headrace.sync.ResolutionContext`", "or a callable that returns one", "`jvm_packages`",
                   "`headrace.sync.JvmPackageIndex`", "when `project_map` holds no files",
                   "`ResolutionContext.from_project_map(project_map, root)`",
                   "`Headrace` passes a `resolution` read from disk"):
        assert phrase in item, phrase
    go = _line(API, '- `DependencyChecker(layers, language="go", go_modules=...)`')
    assert "`Headrace` supplies the module of the `go.mod` at the project root through `resolution`" in go
    files = _line(API, "- `DependencyChecker` resolves imports against the files of `project_map`.")
    assert "paths alone do not extend the package index" in files
    assert "otherwise it stays the index of `project_map`" in files
    # The example of the item
    layers = [{"name": "web", "pattern": "src/web/**"},
              {"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["web"]}]
    entries = [{"path": "src/web/C.java", "language": "java", "package": "com.acme.web", "top_level_types": ["C"]}]
    checker = DependencyChecker(layers, "java", resolution=ResolutionContext(jvm_packages=JvmPackageIndex(entries)))
    assert [v.line for v in checker.check("src/views/V.java", "import com.acme.web.C;\n", {})] == [1]
    assert DependencyChecker(layers, "java").check("src/views/V.java", "import com.acme.web.C;\n", {}) == []


def test_the_documents_say_only_import_declarations_are_jvm_dependencies(tmp_path):
    """GUIDE "Known limitations" and CONFIG.md section 2: a fully qualified name without an import is not checked;
    and what forbidden_packages sees for Java and Kotlin when the project's files are unknown"""
    from headrace.checker import DependencyChecker
    item = _line(_section(README, "## Known limitations"), "- **JVM recognition is approximate**:")
    assert "only import declarations are dependencies" in item
    assert "a fully qualified name written without an import (`new com.acme.repositories.UserRepository()`" in item
    block = _section(CONFIG, "## 2.")
    assert block.count("only import declarations are dependencies") == 2
    unknown = _line(block, "The check covers imports that resolve outside the project")
    assert ("in Java and Kotlin, an import under the importing file's own package still counts as the project's own"
            in unknown)
    assert "and `Headrace` reads the packages of the project's `.java` and `.kt` files from disk" in unknown
    # Behaviour: a qualified name without an import is no dependency; the own package counts with no files known
    layers = [{"name": "repositories", "pattern": "src/repositories/**"},
              {"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["repositories"]}]
    entries = [{"path": "src/repositories/UserRepository.java", "language": "java",
                "package": "com.acme.repositories", "top_level_types": ["UserRepository"]}]
    checker = DependencyChecker(layers, "java", forbidden_packages=["org.hibernate"],
                                resolution=ResolutionContext(jvm_packages=JvmPackageIndex(entries)))
    code = ("package com.acme.views;\n\nclass V {\n    org.hibernate.Session s;\n"
            "    Object r = new com.acme.repositories.UserRepository();\n}\n")
    assert checker.check("src/views/V.java", code, {}) == []
    own = DependencyChecker([], "java", forbidden_packages=["com.acme"])
    code = "package com.acme.app;\n\nimport com.acme.app.Sibling;\nimport com.acme.other.Lib;\n"
    assert [v.line for v in own.check("src/app/X.java", code, {})] == [4]


def test_the_documents_name_what_the_kotlin_grammar_cannot_read():
    """GUIDE "JVM recognition is approximate" and CONFIG.md section 4 quote the note of unreadable Kotlin functions
    with its placeholder, and name the grammar version of the extra"""
    note = KOTLIN_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.UNREADABLE].replace("{count}", "N")
    item = _line(_section(README, "## Known limitations"), "- **JVM recognition is approximate**:")
    lengths = _line(_section(CONFIG, "## 4. Size limits (`size`)"), "- **Function length (lines)**:")
    # The GUIDE names no version other than Headrace's own (tests/test_packaging.py); CONFIG.md names the grammar's
    assert "tree-sitter-kotlin (see section 4 of [CONFIG.md](../CONFIG.md) for the version tested)" in item
    # The extra does not pin a version: CONFIG.md names the one the tests run with
    assert "The Kotlin grammar the tests run with, tree-sitter-kotlin 1.1.0, cannot read" in lengths
    after = ("the functions in or after the part of the file the grammar could not read get no length (its error "
             "recovery often reaches the end of the file), the functions before it are measured, a function whose "
             "unread part stays on one line of its body keeps its length")
    changelog = _line(_unreleased("Added"), "- Java and Kotlin function length:")
    assert ("the functions in or after the part the grammar could not read get no length (its error recovery often "
            "reaches the end of the file), the functions before it are measured, and a function whose unread part "
            "stays on one line of its body keeps its length") in changelog
    assert "measures its other functions" not in changelog
    api = _line(API, '- "function length for Kotlin (tree-sitter could not read N functions of this file)"')
    assert ("its functions that lie in or after the part it could not read, which its error recovery often runs to "
            "the end of the file") in api and "the functions before that part are measured" in api
    for text in (item, lengths):
        assert after in text and "lie in or hold" not in text
        assert f'"{note}"' in text and "`when` guards of Kotlin 2.2" in text
        assert "a one-line object expression with a member" in text
