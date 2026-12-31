"""docs/CHANGELOG.md: the [Unreleased] section has one Added entry per C++ check and the Changed entries of the C++
milestone, and the support, detection, scan-entry, extra, naming-key, init, naming and test-file entries describe the
code (split out of tests/test_cpp_api_docs.py, whose module docstring describes the whole guard)."""
import pytest

from headrace import Headrace
from _cpp_api_docs import PROJECT, PYPROJECT, _unreleased, _write
from test_cpp_api_docs import _entry


# ---------- docs/CHANGELOG.md ----------

ADDED_STARTS = ("- C++ support:", "- C++ naming rules:", "- C++ test-file check:", "- Generated C++ files:",
                "- C++ layer dependencies and include resolution:", "- C++ cycles and graph.json:",
                "- C++ function length:", "- C++ duplicate detection:", "- C++ forbidden patterns:",
                "- C++ files in other projects:", "- C++ modules:", "- The `cpp_standard` template of `rule_ui`")
CHANGED_STARTS = ("- Detection of C++ projects:", "- C++ scan entries take", "- C++ imports record",
                  "- Scan entries come from the rules of each language whatever is installed:",
                  "- The `tree-sitter` extra requires `tree-sitter-cpp>=0.23.4`",
                  "- A custom pattern of `forbidden_patterns.custom` without `languages` now applies to the C++ files",
                  "- Naming keys: `naming.macros` and `naming.namespaces`",
                  "- Layer inference (`generate_rules`, `headrace init`) in a C++ project",
                  # written by cluster A (language-neutral), kept as the entries of the scan scope and the styles
                  "- Build trees and dependencies of CMake, vcpkg, and Visual Studio projects in every project:",
                  "- Naming styles: `kPascalCase`")


@pytest.mark.parametrize("start", ADDED_STARTS)
def test_changelog_adds_one_entry_per_cpp_check(start):
    assert _entry("Added", start)


@pytest.mark.parametrize("start", CHANGED_STARTS)
def test_changelog_records_the_changed_behaviour(start):
    assert _entry("Changed", start)


SUPPORT_PHRASES = ("C++ joins Python, JavaScript/TypeScript, Go, Java, Kotlin, Rust, PHP, C#, and Swift, as a language "
                   "family of its own",
                   "its sources (`.cpp`, `.cc`, `.cxx`, `.c++`, `.cp`), headers (`.hpp`, `.hh`, `.hxx`, `.h++`, `.h`), "
                   "parts (`.ipp`, `.inl`, `.tpp`, `.tcc`, files a header includes), and module units (`.cppm`, "
                   "`.ixx`) are scanned and checked",
                   "with a C++ source (a file with a C++ extension other than `.h`) within three directory levels of "
                   "the root, is detected as C++, directly after Swift and before the Composer autoload rule",
                   "a root `Makefile`, `GNUmakefile`, `BUILD`, `BUILD.bazel`, `WORKSPACE`, or `MODULE.bazel` with such "
                   "a source marks a C++ project after every other language's markers",
                   "`--language cpp` (whose help now lists it), `HEADRACE_LANGUAGE=cpp`, and the `language` parameter",
                   "the directory mode of `check` and `report` cover the C++ files")


def _detected(tmp_path, name, files):
    from headrace.utils import detect_language
    return detect_language(_write(tmp_path / name, files), gitignore=None)


def test_changelog_support_entry_and_detection(tmp_path, monkeypatch, capsys):
    support = _entry("Added", "- C++ support:")
    for phrase in SUPPORT_PHRASES:
        assert phrase in support, phrase
    from headrace.languages import CPP_SUFFIXES, EXTENSION_MAP
    assert EXTENSION_MAP["cpp"] == set(CPP_SUFFIXES) == {
        ".cpp", ".cc", ".cxx", ".c++", ".cp", ".hpp", ".hh", ".hxx", ".h++", ".h", ".ipp", ".inl", ".tpp", ".tcc",
        ".cppm", ".ixx"}
    source = {"src/a.cpp": ""}
    assert _detected(tmp_path, "cmake", {"CMakeLists.txt": "", **source}) == "cpp"
    for marker in ("meson.build", "vcpkg.json", "conanfile.txt", "conanfile.py", "compile_commands.json", "App.vcxproj"):
        assert _detected(tmp_path, marker, {marker: "[]", **source}) == "cpp", marker
    assert _detected(tmp_path, "headers", {"CMakeLists.txt": "", "src/a.h": ""}) == "python"
    assert _detected(tmp_path, "deep", {"CMakeLists.txt": "", "a/b/c/d/x.cpp": ""}) == "python"
    assert _detected(tmp_path, "level3", {"CMakeLists.txt": "", "a/b/c/x.ipp": ""}) == "cpp"
    for other, language in (("package.json", "cpp"), ("go.mod", "cpp"), ("pom.xml", "cpp"), ("Cargo.toml", "cpp"),
                            ("pyproject.toml", "python")):
        assert _detected(tmp_path, "strong-" + other, {"CMakeLists.txt": "", other: "{}", **source}) == language, other
    for other, language in (("go.mod", "go"), ("Cargo.toml", "rust"), ("package.json", "javascript")):
        assert _detected(tmp_path, "make-" + other, {"Makefile": "", other: "{}", **source}) == language, other
    for marker in ("Makefile", "GNUmakefile", "BUILD", "BUILD.bazel", "WORKSPACE", "MODULE.bazel"):
        assert _detected(tmp_path, "generic-" + marker, {marker: "", **source}) == "cpp", marker
    assert _detected(tmp_path, "below", {"src/Makefile": "", "src/a.cpp": ""}) == "cpp"
    assert _detected(tmp_path, "root-files", {"a.cc": ""}) == "cpp"
    # the CLI help and the variable
    import argparse
    from headrace import cli
    sub = next(a for a in cli.create_parser()._actions if isinstance(a, argparse._SubParsersAction))
    action = next(a for a in sub.choices["check"]._actions if "--language" in a.option_strings)
    assert ", cpp" in action.help  # r follows since the R milestone (item 25)
    from headrace.mcp_server import create_guard_from_env
    root = _write(tmp_path / "env", {"pyproject.toml": "", "src/a.cpp": "int f() { return 1; }\n"})
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    monkeypatch.setenv("HEADRACE_LANGUAGE", "cpp")
    assert create_guard_from_env().language == "cpp"
    project = _write(tmp_path / "cli", {"CMakeLists.txt": "", "src/a.cpp": "int f() { return 1; }\n",
                                        "src/b.cc": "int g() { return 2; }\n"})
    assert Headrace(str(project)).project_map["languages"] == {"cpp": 2}
    from unittest.mock import patch
    with patch("sys.argv", ["headrace", "check", str(project)]):
        main_code = cli.main()
    assert main_code in (0, 1) and "src/a.cpp" in capsys.readouterr().out
    with patch("sys.argv", ["headrace", "report", str(project)]):
        cli.main()
    assert "- **Files**: 2\n" in capsys.readouterr().out


def test_changelog_detection_order_and_the_swift_marker(tmp_path):
    detection = _entry("Changed", "- Detection of C++ projects:")
    for phrase in ("now come in two places of the detection order",
                   "directly after the Swift markers, so a CMake project with a `package.json`, a `go.mod`, a Gradle or "
                   "Maven file, or a `Cargo.toml` beside it is detected as C++, and one with a `pyproject.toml` beside "
                   "it as Python",
                   "after every other language's markers, so a root `Makefile` or Bazel file beside another language's "
                   "marker leaves the project to that language",
                   "`.cpp`, `.cc`, or `.cxx` files in the root still mark a C++ project when no marker matches"):
        assert phrase in detection, phrase
    swift = _entry("Changed", "- Detection of Swift projects:")
    assert ("A root `Package.swift` counts unless a C++ source lies within three directory levels of the root and "
            "no `.swift` file other than a package manifest does, so nlohmann/json, which ships one beside its C++ "
            "sources, is detected as C++, also with no C++ build file in its root (see the entry on the detection of "
            "C++ packages of the Swift Package Manager).") in swift
    from headrace import Headrace
    from headrace.utils import detect_language
    c_only = _write(tmp_path / "c_only", {"Package.swift": "// swift-tools-version:5.9\n", "Sources/a/x.cpp": ""})
    assert detect_language(c_only, gitignore=None) == "cpp"  # behaviour round 2, L2; follow-up item 26
    assert Headrace(str(c_only), language="cpp").language == "cpp"
    json_like = {"Package.swift": "// swift-tools-version:5.3\n", "CMakeLists.txt": "", "include/nlohmann/json.hpp": ""}
    assert detect_language(_write(tmp_path / "json", json_like), gitignore=None) == "cpp"
    assert detect_language(_write(tmp_path / "swift", {**json_like, "Sources/A/A.swift": ""}), gitignore=None) == "swift"
    assert detect_language(_write(tmp_path / "bare", {"Package.swift": "// swift-tools-version:5.3\n"}), gitignore=None) == "swift"
    assert detect_language(_write(tmp_path / "bazel", {"BUILD.bazel": "", "BUILD": "", "x.cc": "",
                                                       "package.json": "{}"}), gitignore=None) == "javascript"


def test_changelog_scan_entries_imports_and_cache(tmp_path):
    entries = _entry("Changed", "- C++ scan entries take")
    for phrase in ("with or without tree-sitter, so both give the same entry, as Go, JVM, Rust, PHP, C#, and Swift "
                   "entries do",
                   "each entry records `namespace`, `exported_types` and `exported_functions` (the records that take "
                   "part in duplicate detection), `gated_types` and `gated_functions` (their `#if` frames), "
                   "`include_kinds`, `generated`, `is_header`, `part_of`, `test_macros`, and `vendored`",
                   "The scan of a C++ project now covers `.c++`, `.cp`, `.hh`, `.hxx`, `.h++`, the parts, and the "
                   "module units as well.",
                   "The scan cache formats moved on, so the first scan after the upgrade parses every file again."):
        assert phrase in entries, phrase
    assert "cache formats move to" not in entries
    # the Go scan entries of [0.1.2] say what v0.1.2 shipped (45 and 44): tests/test_changelog_dated_sections.py
    assert ("`#include \"x\"` as `local:x` and `#include <x>` as `system:x`, where they were recorded as the path alone"
            ) in _entry("Changed", "- C++ imports record")
    generic = _entry("Changed", "- Scan entries come from the rules of each language whatever is installed:")
    assert ("the generic tree-sitter path, which took the functions, types, and imports of a C++ file from the grammar "
            "when the `tree-sitter` extra was installed, is gone, so the extra only measures function lengths") in generic
    # the entry is the same with and without tree-sitter, line counts apart
    from headrace.scanner import ProjectScanner
    root = _write(tmp_path, PROJECT)
    found = []
    for use in (False, True):
        scanner = ProjectScanner(root, "cpp", gitignore=None)
        scanner._use_tree_sitter = use and scanner._use_tree_sitter
        result = scanner.scan()
        entry = dict(next(e for e in result["files"] if e["path"] == "src/order.cpp"))
        entry.pop("function_lines")
        found.append((entry, result["imports"]["src/order.cpp"]))
    assert found[0] == found[1]
    assert found[0][1] == ["local:app/order.hpp", "system:vector", "system:windows.h"]


def test_changelog_extra_patterns_and_naming_keys(tmp_path):
    assert "- The `tree-sitter` extra requires `tree-sitter-cpp>=0.23.4` (it named the package without a version " \
           "before)." in _unreleased("Changed")
    assert '"tree-sitter-cpp>=0.23.4,<0.24",' in PYPROJECT
    from headrace.checkers.patterns import PATTERN_LANGUAGES
    assert "cpp" in PATTERN_LANGUAGES
    rules = ("forbidden_patterns:\n  custom:\n    - id: no-todo\n      regex: 'TODO_X'\n      message: no todo\n"
             "    - id: cpp-only\n      regex: 'HACK_Y'\n      message: no hack\n      languages: [cpp]\n")
    root = _write(tmp_path, {"CMakeLists.txt": "", ".headrace/rules.yaml": rules,
                             "src/a.cpp": "int TODO_X = 1;\nint HACK_Y = 2;\n// TODO_X in a comment\n"})
    found = [(v.line, v.message) for v in Headrace(str(root)).check_file("src/a.cpp").violations if v.type == "pattern"]
    assert [line for line, _ in found] == [1, 2]
    keys = _entry("Changed", "- Naming keys: `naming.macros` and `naming.namespaces`")
    assert ("they set the styles of C++ macros and namespace segments (`UPPER_SNAKE_CASE` and `snake_case` by "
            "default), and `headrace rules check` lints their values as it lints the other keys") in keys
    from headrace.checkers.naming import NamingChecker
    from headrace.cli_commands import _lint_naming_styles
    from headrace.config import NAMING_STYLE_KEYS
    assert NAMING_STYLE_KEYS[:7] == ("files", "classes", "functions", "constants", "macros", "namespaces", "enum_cases")
    defaults = NamingChecker.LANGUAGE_DEFAULTS["cpp"]
    assert (defaults["macros"], defaults["namespaces"]) == ("UPPER_SNAKE_CASE", "snake_case")
    found = []
    _lint_naming_styles({"naming": {"macros": "UPPER_SNAKE_CASE|Bogus", "namespaces": "snake_case"}},
                        lambda *a: found.append(a))  # a value with no known style: the loader's (AZL-21)
    assert len(found) == 1 and found[0][1].startswith("naming.macros: 'Bogus' is not a known style")


def test_changelog_init_layers_and_naming_inference(tmp_path):
    entry = _entry("Changed", "- Layer inference (`generate_rules`, `headrace init`) in a C++ project")
    for phrase in ("also takes `gui` and `app` as presentation directories and `core` and `engine` as service "
                   "directories, and a layer directory below `include/<project>/` gives the pattern "
                   "`include/**/<dir>/**`, joined with the patterns of the same layer found outside `include/` "
                   "(`include/**/views/**, src/views/**`); projects of the other languages keep their layer names",
                   "for `functions`, `classes`, and `namespaces` the first of `camelCase`, `snake_case`, and "
                   "`PascalCase`, and for `constants` the first of `kPascalCase`, `UPPER_SNAKE_CASE`, `PascalCase`, "
                   "and `snake_case`, that accepts at least 80 % of the names",
                   "a one-word name with a capital first letter counting for `PascalCase`, given at least five such "
                   "names; a key the rules file sets keeps its value, and a key no style reaches keeps its default"):
        assert phrase in entry, phrase
    from headrace.config import ConfigManager
    root = _write(tmp_path / "cpp", {
        "CMakeLists.txt": "", "src/views/a.cpp": "int draw_all() { return 1; }\n",
        "include/proj/views/a.h": "int draw_all();\n", "src/gui/c.cpp": "int show_it() { return 1; }\n",
        "src/core/b.cpp": "namespace my_core { int run_it() { return 1; } constexpr int kMaxSize = 3; }\n",
        "src/core/d.cpp": "namespace my_core { int load_it(); int save_it(); int stop_it(); constexpr int kA1 = 1; "
                          "constexpr int kB1 = 2; constexpr int kC1 = 3; constexpr int kD1 = 4; }\n",
        "include/proj/models/m.h": "int m_x();\n", "include/gui/g.h": "int g_x();\n"})
    rules = ConfigManager(root, language="cpp").generate_rules()
    assert {layer["name"]: layer["pattern"] for layer in rules["layers"]} == {
        "presentation": "include/**/views/**, src/gui/**, src/views/**", "services": "src/core/**"}
    assert (rules["naming"]["functions"], rules["naming"]["constants"], rules["naming"]["namespaces"]) == (
        "snake_case", "kPascalCase", "snake_case")
    python = _write(tmp_path / "python", {"pyproject.toml": "", "app/a.py": "x = 1\n", "core/b.py": "y = 1\n",
                                          "views/c.py": "z = 1\n"})
    assert [layer["pattern"] for layer in ConfigManager(python, language="python").generate_rules()["layers"]] == [
        "views/**"]
    _write(root, {".headrace/rules.yaml": "naming:\n  functions: PascalCase\n"})
    assert ConfigManager(root, language="cpp").generate_rules()["naming"]["functions"] == "PascalCase"


def test_changelog_naming_entry(tmp_path):
    entry = _entry("Added", "- C++ naming rules:")
    for phrase in ("type names (classes, structs, unions, enums, aliases, and concepts) in `PascalCase`, function and "
                   "method names in `camelCase|snake_case`",
                   "constants (`constexpr` and `const` variables at namespace and class scope, and enumerators) in "
                   "`kPascalCase|UPPER_SNAKE_CASE|PascalCase`, macros in `UPPER_SNAKE_CASE`, and each segment of a "
                   "namespace in `snake_case`",
                   "the GoogleTest methods `SetUp`, `TearDown`, `SetUpTestSuite`, `TearDownTestSuite`, and `TestBody`",
                   "`// NOLINT` and `// NOLINTNEXTLINE` with no list or with a list that matches "
                   "`readability-identifier-naming` exempt the names they cover",
                   "the anonymous namespace itself (the functions, types, and constants inside it are checked)",
                   "functions whose name a function-like macro makes (recorded under the macro text, such as "
                   "`ABSL_INTERNAL_C_SYMBOL(AbslFoo)`, and measured as any function)"):
        assert phrase in entry, phrase
    from headrace.checkers.naming import NamingChecker
    assert NamingChecker.LANGUAGE_DEFAULTS["cpp"] == {
        "files": None, "classes": "PascalCase", "functions": "camelCase|snake_case",
        "constants": "kPascalCase|UPPER_SNAKE_CASE|PascalCase", "macros": "UPPER_SNAKE_CASE", "namespaces": "snake_case"}

    def names(code, path="src/a.cpp"):
        return [v.message.split(" does not")[0] for v in NamingChecker({}, "cpp").check(code, path)]
    assert names("#define bad_macro 1\nnamespace MyNs {\nclass bad_class {};\nconstexpr int maxLines = 3;\n"
                 "int BadFunc() { return 1; }\nint good_one() { return 1; }\nint goodTwo() { return 1; }\n}\n") == [
        "macro name 'bad_macro'", "namespace name 'MyNs'", "class name 'bad_class'", "constant name 'maxLines'",
        "function name 'BadFunc'"]
    exempt = ("int main() { return 0; }\nextern \"C\" int C_Api() { return 0; }\n"
              "class A : B { void Run() override; void SetUp(); };\nvoid A::Other_Name() {}\n"
              "int Bad_One(); // NOLINT(readability-identifier-naming)\nnamespace { int Hidden_X() { return 1; } }\n"
              "int __Reserved() { return 1; }\n")
    assert names(exempt) == ["function name 'Hidden_X'"]
    assert names("int Bad_One();\n", "third_party/x/a.cpp") == [] and names("int Bad_One();\n", "tests/a_test.cpp") == []


def test_changelog_test_file_entry(tmp_path):
    entry = _entry("Added", "- C++ test-file check:")
    for phrase in ("`<stem>_test`, `<stem>Test`, `<stem>_tests`, `<stem>Tests`, `test_<stem>`, `<stem>_unittest`, "
                   "`<stem>-test`, or `unit-<stem>`, with any C++ source extension",
                   "Test code is a file below a directory named `test`, `tests`, `testing`, `unittest`, `unittests`, "
                   "or `gtest`",
                   "the files below `benchmark`, `benchmarks`, `bench`, `examples`, `example`, `fuzz`, or `samples`",
                   "the suggestion names `tests/<stem>_test.cpp`, or `tests/<stem>Test.cpp` when the project's test "
                   "files ending in `Test` outnumber those ending in `_test`, with the extension most of the project's "
                   "sources use"):
        assert phrase in entry, phrase
    from headrace.checkers.coverage import CPP_TEST_NAMES
    assert CPP_TEST_NAMES == ("{stem}_test{ext}", "{stem}Test{ext}", "{stem}_tests{ext}", "{stem}Tests{ext}",
                              "test_{stem}{ext}", "{stem}_unittest{ext}", "{stem}-test{ext}", "unit-{stem}{ext}")
    root = _write(tmp_path / "a", {
        "CMakeLists.txt": "", "src/foo.cpp": "int f() { return 1; }\n", "include/app/foo.hpp": "int f();\n",
        "tests/foo_test.cc": "TEST(A, B) {}\n", "src/main.cpp": "int main() { return 0; }\n",
        "src/decl.h": "int x();\n", "examples/ex.cpp": "int e() { return 1; }\n", "src/bar.cpp": "int b() { return 1; }\n",
        "src/p.ipp": "inline int p() { return 1; }\n"})
    guard = Headrace(str(root))
    flagged = {f: [v.suggestion for v in guard.check_file(f).violations if v.type == "test_presence"]
               for f in ("src/foo.cpp", "include/app/foo.hpp", "src/main.cpp", "src/decl.h", "examples/ex.cpp",
                         "src/bar.cpp", "src/p.ipp")}
    assert flagged == {"src/foo.cpp": [], "include/app/foo.hpp": [], "src/main.cpp": [], "src/decl.h": [],
                       "examples/ex.cpp": [], "src/p.ipp": [],
                       "src/bar.cpp": ["consider adding a test file (for example tests/bar_test.cpp), or name the project's test files in test_presence.patterns"]}
    camel = _write(tmp_path / "b", {"CMakeLists.txt": "", "src/foo.cc": "int f() { return 1; }\n",
                                    "src/qux.cc": "int g() { return 1; }\n", "tests/barTest.cpp": "TEST(A, B) {}\n"})
    assert [v.suggestion for v in Headrace(str(camel)).check_file("src/foo.cc").violations
            if v.type == "test_presence"] == ["consider adding a test file (for example tests/fooTest.cc), or name the project's test files in test_presence.patterns"]
