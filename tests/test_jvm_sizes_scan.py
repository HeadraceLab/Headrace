"""Java and Kotlin function length with tree-sitter: the JVM entries of the scan results, the suggestions and
the trend, and the wording of the notes (sections 3, 5 and 6 of the JVM sizes suite, split out of
tests/test_jvm_sizes.py, whose docstring describes the rules)."""
import pytest

from headrace import trend, tree_sitter_parser
from headrace.scanner import FileInfo, ProjectScanner, build_project_map, function_sizes_by_file
from headrace.scanning import ProjectScanning

from _jvm_sizes import (JAVA, JAVA_SYMBOLS, JAVA_MEASURED, KOTLIN, KOTLIN_SYMBOLS, KOTLIN_MEASURED, 
                        _project, _entry, INSTALL_NOTES, TOO_LARGE_NOTES, JAVA_FILE, KOTLIN_FILE, _java, _java_method,
                        _kotlin, _kotlin_container)
from _jvm_sizes import no_tree_sitter  # noqa: F401  (a pytest fixture)
import _cache_tokens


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


FUNCTION_ADVICE = "look at whether the function does more than one thing; if it is one unit, say so in overrides with a reason"
SOURCES = {"src/main/java/com/acme/shop/Cart.java": JAVA, "src/main/kotlin/com/acme/shop/Basket.kt": KOTLIN}
CART, BASKET = SOURCES


def _symbols(entry, keys):
    return {key: entry[key] for key in keys}


@pytest.mark.parametrize("marker, language", [("pom.xml", "java"), ("settings.gradle.kts", "kotlin")])
def test_scan_without_tree_sitter_gives_the_jvm_symbols_and_no_lengths(tmp_path, no_tree_sitter, marker, language):  # noqa: F811  (the fixture)
    root = _project(tmp_path, SOURCES, marker=marker)
    project_map = ProjectScanner(root, language, gitignore=None).scan()
    for path, symbols in ((CART, JAVA_SYMBOLS), (BASKET, KOTLIN_SYMBOLS)):
        entry = _entry(project_map, path)
        assert _symbols(entry, ("functions", "classes", "top_level_functions")) == {
            key: symbols[key] for key in ("functions", "classes", "top_level_functions")}
        assert entry["function_lines"] == {name: 0 for name in entry["functions"]}
        assert entry["nested_functions"] == {} and entry["own_function_lines"] == {}


@pytest.mark.parametrize("marker, language", [("pom.xml", "java"), ("settings.gradle.kts", "kotlin")])
def test_scan_with_tree_sitter_measures_java_and_kotlin_functions(tmp_path, java_grammar, kotlin_grammar, marker,
                                                                  language):
    root = _project(tmp_path, SOURCES, marker=marker)
    project_map = ProjectScanner(root, language, gitignore=None).scan()
    java, kotlin = _entry(project_map, CART), _entry(project_map, BASKET)
    assert _symbols(java, JAVA_SYMBOLS) == JAVA_SYMBOLS and java["function_lines"] == JAVA_MEASURED
    assert _symbols(kotlin, KOTLIN_SYMBOLS) == KOTLIN_SYMBOLS and kotlin["function_lines"] == KOTLIN_MEASURED
    assert "warning" not in java and "warning" not in kotlin


def test_the_functions_table_records_kotlin_containers_and_java_leaves(tmp_path, java_grammar, kotlin_grammar):
    root = _project(tmp_path, SOURCES)
    functions = ProjectScanner(root, "java", gitignore=None).scan()["functions"]
    assert functions["total"] == {"file": BASKET, "lines": 7, "function_kind": "container"}
    assert functions["clamp"]["function_kind"] == "leaf"
    assert functions["toString"] == {"file": CART, "lines": 10, "function_kind": "leaf"}


def test_java_overloads_are_judged_by_the_longest(tmp_path, java_grammar):
    code = ("class A {\n"
            "    void run() {\n    }\n"
            "    void run(int x) {\n        x++;\n        x++;\n    }\n"
            "    void run(String s) {\n    }\n"
            "}\n")
    root = _project(tmp_path, {"src/main/java/A.java": code})
    entry = _entry(ProjectScanner(root, "java", gitignore=None).scan(), "src/main/java/A.java")
    assert entry["functions"] == ["run", "run", "run"] and entry["function_lines"] == {"run": 4}


@pytest.mark.parametrize("member_lines, lines, nested, own", [
    (3, 5, {"build": 1}, {"build": 3}),  # the container is the longer one
    (6, 6, {}, {}),  # the member function is the longer one, and a leaf
])
def test_a_kotlin_name_declared_twice_keeps_the_nesting_of_the_longest(tmp_path, kotlin_grammar, member_lines, lines,
                                                                        nested, own):
    code = ("fun build() {\n    fun part() {\n    }\n    part()\n}\n\n"
            "class B {\n    fun build() {\n" + "        println(1)\n" * (member_lines - 2) + "    }\n}\n")
    root = _project(tmp_path, {"src/main/kotlin/A.kt": code}, marker="settings.gradle.kts")
    entry = _entry(ProjectScanner(root, "kotlin", gitignore=None).scan(), "src/main/kotlin/A.kt")
    assert entry["function_lines"] == {"build": lines, "part": 2}
    assert entry["nested_functions"] == nested and entry["own_function_lines"] == own
    # The entry records the lines each definition is judged by, the container by its 3 own lines, in source order
    assert entry["function_definition_lines"] == {"build": [3, member_lines]}


GENERATED_JAVA = "// Generated by the protocol buffer compiler.  DO NOT EDIT!\n" + JAVA
GENERATED_KOTLIN = "@file:Suppress(\"x\")\n// Generated by KotlinPoet. DO NOT EDIT.\n" + KOTLIN


def test_the_functions_of_a_generated_jvm_file_are_not_measured(tmp_path, java_grammar, kotlin_grammar):
    root = _project(tmp_path, {"gen/CartProto.java": GENERATED_JAVA, "gen/BasketGen.kt": GENERATED_KOTLIN})
    project_map = ProjectScanner(root, "java", gitignore=None).scan()
    for path in ("gen/CartProto.java", "gen/BasketGen.kt"):
        entry = _entry(project_map, path)
        assert entry["functions"] and set(entry["function_lines"].values()) == {0}, entry
        assert entry["nested_functions"] == {} and entry["own_function_lines"] == {}


def test_entries_written_before_jvm_functions_were_measured_are_parsed_again(tmp_path, java_grammar,
                                                                             kotlin_grammar):
    root = _project(tmp_path, SOURCES)
    original = FileInfo.to_entry

    def unmeasured(self):
        # Before, the scan gave every JVM function a line count of 0, with or without tree-sitter
        entry = original(self)
        entry["function_lines"] = {name: 0 for name in entry["function_lines"]}
        entry["nested_functions"], entry["own_function_lines"] = {}, {}
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", unmeasured)
        ProjectScanning(root, "java", gitignore=None).project_map
        ProjectScanning(root, "java", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "java", gitignore=None).project_map, ProjectScanning(root, "java", gitignore=None).scan_parallel()):
        assert _entry(project_map, CART)["function_lines"] == JAVA_MEASURED
        assert _entry(project_map, BASKET)["own_function_lines"] == {"total": 4}


def test_scan_caches_keep_the_jvm_entries(tmp_path, java_grammar, kotlin_grammar):
    root = _project(tmp_path, SOURCES)
    for _ in range(2):  # the second scan of each kind reads the cache the first one wrote
        for project_map in (ProjectScanning(root, "java", gitignore=None).project_map, ProjectScanning(root, "java", gitignore=None).scan_parallel()):
            java, kotlin = _entry(project_map, CART), _entry(project_map, BASKET)
            assert _symbols(java, JAVA_SYMBOLS) == JAVA_SYMBOLS and java["function_lines"] == JAVA_MEASURED
            assert _symbols(kotlin, KOTLIN_SYMBOLS) == KOTLIN_SYMBOLS and kotlin["function_lines"] == KOTLIN_MEASURED


@pytest.fixture
def jvm_grammars(java_grammar, kotlin_grammar):
    return None


# ---------- 5. Suggestions and the trend ----------

def test_suggest_refactoring_lists_java_leaves_and_kotlin_containers(tmp_path, jvm_grammars):
    from headrace import Headrace
    root = _project(tmp_path, {JAVA_FILE: _java(_java_method("run", 60)),
                               KOTLIN_FILE: _kotlin(_kotlin_container("build", 80, 20), _kotlin_container("wrap", 70, 30))})
    large = [s for s in Headrace(str(root)).suggest_refactoring() if s["type"] == "large_function"]
    assert [(s["function"], s["file"], s["lines"], s["function_kind"], s["nested_functions"], s["own_lines"])
            for s in large] == [("run", JAVA_FILE, 60, "leaf", 0, 60), ("build", KOTLIN_FILE, 80, "container", 1, 60),
                                ("wrap", KOTLIN_FILE, 70, "container", 1, 40)]
    assert [s["suggestion"] for s in large] == [
        "function 'run' exceeds 50 lines (60 lines), " + FUNCTION_ADVICE,
        "function 'build' has 60 lines of its own (80 lines in all, 1 nested function) and exceeds 50 lines, "
        + FUNCTION_ADVICE,
        "container function 'wrap' spans 70 lines and defines 1 nested function, " + FUNCTION_ADVICE]


def test_function_sizes_cover_jvm_entries():
    project_map = build_project_map([
        FileInfo(path="src/A.java", language="java", lines=100, functions=["run"], function_lines={"run": 80}),
        FileInfo(path="src/B.kt", language="kotlin", lines=100, functions=["build", "local"],
                 function_lines={"build": 80, "local": 20}, nested_functions={"build": 1},
                 own_function_lines={"build": 60})])
    assert function_sizes_by_file(project_map) == [("src/A.java", "run", 80, 0, 80), ("src/B.kt", "build", 80, 1, 60),
                                                   ("src/B.kt", "local", 20, 0, 20)]


def test_old_format_results_take_the_jvm_language_from_the_extension():
    project_map = {"files": [{"path": "src/A.java", "lines": 100}, {"path": "src/B.kt", "lines": 100}],
                   "functions": {"run": {"file": "src/A.java", "lines": 80}, "build": {"file": "src/B.kt", "lines": 70},
                                 "script": {"file": "build.gradle.kts", "lines": 90}},
                   "imports": {}}
    assert function_sizes_by_file(project_map) == [("src/A.java", "run", 80, 0, 80), ("src/B.kt", "build", 70, 0, 70)]


def test_trend_counts_long_jvm_functions_by_their_own_lines():
    project_map = {"files": [
        {"path": "src/A.java", "language": "java", "lines": 120, "functions": ["run", "stop"],
         "function_lines": {"run": 80, "stop": 5}},
        {"path": "src/B.kt", "language": "kotlin", "lines": 120, "functions": ["build", "wrap"],
         "function_lines": {"build": 80, "wrap": 70}, "nested_functions": {"build": 1, "wrap": 1},
         "own_function_lines": {"build": 60, "wrap": 40}},
    ]}
    snapshot = trend.build_snapshot(project_map, max_file_lines=500, max_function_lines=50, now=0.0)
    assert snapshot["functions_over_limit"] == 2


# ---------- 6. The wording of the notes ----------

def test_java_and_kotlin_notes_read_as_the_js_ts_notes_with_the_language_changed():
    from headrace.core import (FUNCTION_LENGTH_LABELS, JAVA_FUNCTION_LENGTH_SKIPS, JS_FUNCTION_LENGTH_SKIPS,
                             KOTLIN_FUNCTION_LENGTH_SKIPS, function_length_skip)
    assert FUNCTION_LENGTH_LABELS["java"] == "Java" and FUNCTION_LENGTH_LABELS["kotlin"] == "Kotlin"
    # JS/TS counts the functions tree-sitter could not read as Kotlin and Java do (ruling D11.2; the designer's rule 3)
    assert set(JAVA_FUNCTION_LENGTH_SKIPS) == set(JS_FUNCTION_LENGTH_SKIPS)
    assert set(KOTLIN_FUNCTION_LENGTH_SKIPS) == set(JS_FUNCTION_LENGTH_SKIPS)
    for label in ("Kotlin", "Java"):
        assert function_length_skip(label, tree_sitter_parser.UNREADABLE, 2) == (
            f"function length for {label} (tree-sitter could not read 2 functions of this file)")
    for label, notes in (("Java", JAVA_FUNCTION_LENGTH_SKIPS), ("Kotlin", KOTLIN_FUNCTION_LENGTH_SKIPS)):
        for reason, note in JS_FUNCTION_LENGTH_SKIPS.items():
            if reason not in notes or reason == tree_sitter_parser.UNREADABLE:  # formatted with a count: above
                continue
            expected = note.replace("function length for JavaScript/TypeScript (", f"function length for {label} (", 1)
            assert notes[reason] == expected
            assert function_length_skip(label, reason) == expected
    assert JAVA_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.NOT_INSTALLED] == INSTALL_NOTES["java"]
    assert KOTLIN_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.NOT_INSTALLED] == INSTALL_NOTES["kotlin"]
    assert JAVA_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.TOO_LARGE] == TOO_LARGE_NOTES["java"]
    assert KOTLIN_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.TOO_LARGE] == TOO_LARGE_NOTES["kotlin"]
