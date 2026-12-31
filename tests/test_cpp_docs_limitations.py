"""The "Known limitations" section of GUIDE.md and the rest describe the C++ support the way the code behaves: the
scan scope, graph.json, the dependency item, the item "C++ recognition is approximate" (each limitation one
sentence), the project layout and the wrong variants (split out of tests/test_cpp_docs.py, whose module docstring
describes the whole guard)."""
import re

import pytest

from headrace import Headrace
from headrace.cpp_projects import CppProjectIndex
from headrace.cpp_symbols import cpp_gates_exclusive, cpp_symbols, is_generated_cpp
from headrace.source_walk import is_cpp_vendored_path, should_skip_dir
from _cpp_docs import (BODY, CONFIG, NO_TESTS, README, ROOT, UNREADABLE_NOTE, _cpp_project, _long, _messages,
                       _names, _readme_languages, _section, _write)
from test_cpp_docs import _export_links, _limitations, _line


@pytest.fixture
def cpp_grammar(monkeypatch):
    from headrace import tree_sitter_parser
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_cpp")
    if "cpp" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for C++ cannot be loaded")


# ---------- Known limitations and the rest ----------

def test_the_scan_scope_names_the_cpp_directories(tmp_path):
    scope = _line(README, "- **Scan scope**:")
    assert ("in a Swift project, the contents of a `.playground` are scanned. In projects of every language, a "
            "directory that holds a `CMakeCache.txt` (a CMake build tree, whatever it is called) and the `_deps`, "
            "`vcpkg_installed`, and `cmake-build-*` directories (the sources CMake's FetchContent downloads, the "
            "packages vcpkg installs, and CLion's build trees) are skipped at any depth, and so are `x64`, `x86`, "
            "`Debug`, `Release`, and `obj` next to a `*.vcxproj` (the build output of a Visual C++ project), unless "
            "the directory holds a `*.vcxproj` of its own; in a C++ project, the vendored directories (see "
            "\"Supported languages\") are scanned.") in scope
    _write(tmp_path, {"a/b/out1/CMakeCache.txt": "", "app/app.vcxproj": "", "app/Release/keep.vcxproj": "",
                      "lib/Debug/x.cc": ""})
    assert should_skip_dir(str(tmp_path / "a" / "b"), "out1", str(tmp_path), gitignore=None)
    assert should_skip_dir(str(tmp_path / "a"), "cmake-build-release", str(tmp_path), gitignore=None)
    assert should_skip_dir(str(tmp_path / "a"), "_deps", str(tmp_path), gitignore=None)
    assert should_skip_dir(str(tmp_path / "a"), "vcpkg_installed", str(tmp_path), gitignore=None)
    assert should_skip_dir(str(tmp_path / "app"), "x64", str(tmp_path), gitignore=None)
    assert not should_skip_dir(str(tmp_path / "app"), "Release", str(tmp_path), gitignore=None)
    assert not should_skip_dir(str(tmp_path / "lib"), "Debug", str(tmp_path), gitignore=None)
    # A Python project skips them too
    root = _write(tmp_path / "py", {"pyproject.toml": "\n", "out1/CMakeCache.txt": "", "out1/gen.py": "x = 1\n",
                                    "x/_deps/d.py": "x = 1\n", "cmake-build-debug/c.py": "x = 1\n",
                                    "app/app.vcxproj": "", "app/x64/o.py": "x = 1\n", "keep.py": "x = 1\n"})
    assert [entry["path"] for entry in Headrace(str(root)).project_map["files"]] == ["keep.py"]


def test_graph_json_keeps_the_recorded_form_of_unresolved_includes(tmp_path):
    export = _line(README, "- **Export**:")
    assert ("and to none when it resolves to no file. For C++, an include that resolves to a scanned file links to "
            "that file, a vendored file included, and every other include keeps the string the scan records, with its "
            "prefix (`local:config.h` for a quoted include, `system:vector` for an angle include): a standard header, "
            "a file the project does not hold, and test code included from main code.") in export
    root = _cpp_project(tmp_path, {
        "src/a.cpp": ('#include "a.h"\n#include "config.h"\n#include <vector>\n#include "third_party/x.h"\n'
                      '#include "tests/helper.h"\n'),
        "src/a.h": "", "third_party/x.h": "", "tests/helper.h": ""})
    assert [target for source, target in _export_links(Headrace(str(root))) if source == "src/a.cpp"] == [
        "local:config.h", "local:tests/helper.h", "src/a.h", "system:vector", "third_party/x.h"]


def test_the_dependency_item_states_the_cpp_lookup():
    item = _line(README, "- **Recognition of dependencies between files**:")
    assert ("Swift `import` declarations and the type names a Swift file uses from its own module, C++ `#include` "
            "lines, and imports that exactly equal") in item
    assert ("A C++ `#include` resolves to a scanned C++ file: a quoted include is looked up in the includer's "
            "directory, then under the include roots in order (the include directories of the compilation database, "
            "then `include`, `src`, `source`, `lib`, and the project root, those that exist), and then under the "
            "other directories that hold a `CMakeLists.txt`, an angle include under the include roots alone, and "
            "either, when no root holds it, by its suffix on whole path components when exactly one scanned file "
            "matches (an angle include only when its path holds a `/`); every file sees every other, a file that is "
            "not test code never links to test code, an angle include of a standard header name (`<vector>`, "
            "`<time.h>`) is external, and an include that resolves to a vendored file or to no file is external for "
            "`forbidden_packages` (see section 2 of [CONFIG.md](../CONFIG.md)).") in item


def test_the_cpp_lookup_is_real():
    model = {"include_roots": ["include", "src", "."], "cmake_roots": ["tools"], "databases": {}, "files": {}}
    paths = ["include/app/widget.h", "src/app/widget.h", "src/a.cpp", "src/local.h", "tools/gen.h", "lib/x/deep.h",
             "time/time.h", "third_party/v.h", "tests/helper.h", "tests/a_test.cpp", "a/dup.h", "b/dup.h"]
    index = CppProjectIndex(model, [{"path": path, "imports": []} for path in paths])
    assert index.targets("local:local.h", "src/a.cpp") == ["src/local.h"]
    assert index.targets("local:app/widget.h", "a/dup.h") == ["include/app/widget.h"]  # the earlier root
    assert index.targets("local:app/widget.h", "src/a.cpp") == ["src/app/widget.h"]  # the includer's directory first
    assert index.targets("local:gen.h", "src/a.cpp") == ["tools/gen.h"]
    assert index.targets("system:gen.h", "src/a.cpp") == []
    assert index.targets("system:local.h", "lib/x/deep.h") == ["src/local.h"]
    assert index.targets("local:x/deep.h", "src/a.cpp") == ["lib/x/deep.h"]  # the suffix match
    assert index.targets("system:x/deep.h", "src/a.cpp") == ["lib/x/deep.h"]
    assert index.targets("system:deep.h", "src/a.cpp") == []
    assert index.targets("local:dup.h", "src/a.cpp") == []  # two candidates give none
    assert index.targets("system:time.h", "src/a.cpp") == [] and index.is_external("system:time.h", "src/a.cpp")
    assert index.targets("local:tests/helper.h", "src/a.cpp") == []
    assert index.targets("local:helper.h", "tests/a_test.cpp") == ["tests/helper.h"]
    assert index.is_external("local:third_party/v.h", "src/a.cpp") and index.is_external("local:none.h", "src/a.cpp")
    assert not index.is_external("local:local.h", "src/a.cpp")
    assert index.sees("src/a.cpp", "tools/gen.h") and index.implicit_targets("src/a.cpp") == []


LIMITATIONS = (
    "Namespace macros such as `ABSL_NAMESPACE_BEGIN` and `FMT_BEGIN_NAMESPACE` open no namespace for the rules, so "
    "the declarations between them are recorded in the enclosing namespace.",
    "`#if` blocks nested more than 64 deep are not followed: their conditions are not recorded, a declaration inside "
    "them is never compared by name for duplicates, and an include cycle through an `#include` inside them may not be "
    "found; the result names the file with the line of the first `#if` past the limit, and so does the result of another "
    "file that declares the same name within the limit, where the limit alone kept the two from being compared; where an "
    "`#include` lies past the limit, so does every output that reads the include edges, and the result of a check that "
    "compared them for new cycles.",
    "A qualified name keeps at most the outermost 64 namespace and class segments, so a declaration nested deeper is "
    "recorded with at most those 64 and its own name; the result names the file with the line of the first namespace "
    "or class past them.",
    "`#include MACRO` and other computed includes, `#import`, `__has_include(...)`, and C++20 `import` declarations "
    "record no include.",
    "A module unit's `export module a.b;` line gives the unit's name alone, recorded as the file's namespace when the "
    "file opens none.",
    "Symbol-level references are not tracked: the dependencies between C++ files are their includes.",
    "An `#if 0` or `#if false` group is masked, while the code of every other branch is read, whatever its "
    "condition.",
    "An `#if 0` group or a raw string that is never closed masks the rest of the file.",
    "An `#if 0` masks its group when its condition is an integer literal of value zero (`0`, `00`, `0x0`, or `0b0`, "
    "with digit separators and the standard integer suffixes `u`, `l`, `ll`, `z`, and `wb`, such as `0L` or `0u`) "
    "or `false`, alone or in parentheses, while any other condition that is zero, such as `#if 1 - 1` or `#if !1`, is "
    "read as another condition, so the code under it is recorded.",
    # AZL-67, the lead's ruling: no program change; the condition's comments close on the #if line. AZL-69 (a
    # condition continued with a backslash read as another condition) was replaced by the lead's ruling on the second
    # look at rf3 (H1, 2026-12-18): the lines are joined as translation phase 2 joins them; L1 and L8 of that look
    "The comments of the condition must close on the line of the `#if`: a block comment that spans lines, "
    "such as `#if 0 /* off` closed on the next line, leaves the condition read as another condition, so "
    "the code under it is recorded.",
    "A directive continued onto the next line with a `\\` at the end of a line is read with its lines "
    "joined, as the compiler joins them, also inside its name: `#if \\` followed by `0` masks its group, "
    "`#el\\` followed by `se` ends one, and `#if 0 \\` followed by `&& FEATURE` is another condition, so "
    "the code under it is recorded.",
    "A directive whose `#` and name stand on different lines, through a block comment that spans lines or "
    "a `\\` before or inside the name (`#\\` followed by `else`), is read as that directive, but the "
    "bracket count of naming, duplicate detection, and the test-file check does not see it, so where it is "
    "an `#if`, `#else`, or `#endif` whose branches open brackets differently, those three checks are listed in "
    "`skipped_checks` as finding brackets that do not close.",
    "A directive written with the digraph `%:`, such as `%:include` or `%:if 0`, is not read as a "
    "directive, so `%:include` records no include and `%:if 0` masks nothing.",
    "Files with an upper-case extension (`.C`, `X.CPP`) are not scanned and do not mark a C++ project, since "
    "extensions are compared as written.",
    "A declaration whose parameter list starts with a type-like word is read as a function, so `Foo f(Bar);` is a "
    "prototype, as the most vexing parse has it, while `Foo f(1, 2);` records nothing.",
    "Test macros other than the listed test heads (Catch2's `METHOD_AS_TEST_CASE`, for example) are read as ordinary "
    "code, and tree-sitter may leave their functions unread.",
    "A section (`SECTION`, `SUBCASE`, `GIVEN`, `WHEN`, `THEN`, and the like) nested in another section is recorded "
    "with its test as its container.",
    "A function-like macro call whose name is not all upper case and that has no `;` after it (gflags' "
    "`DECLARE_bool(verbose)`) is read as the head of the function that follows, which is then recorded under the "
    "macro's name.",
    "CMake, Meson, Bazel, and MSBuild files are not evaluated: the include roots come from the compilation database, "
    "the conventional directories, and the directories that hold a `CMakeLists.txt`.",
    "One compilation database is read, the first one found, and the others are not.",
    "Of two scanned files that one include names below two roots, the one below the earlier root wins.",
    "An angle include of a standard header name is external, also when the project holds a file of that name.",
    "Vendored directories are recognized by their name as the first directory of a path, so a copy of a library "
    "deeper in the tree (spdlog's `include/spdlog/fmt/bundled/`) counts as the project's own code, and an "
    "`exemptions` entry leaves it out.",
    "Amalgamations are recognized by their place below a root `single_include` directory and by their names alone "
    "(`*_amalgamated.*`, `*-all.cc`, and the like).",
    "Every C++ file sees every other, since build targets are not read, and the header/source pair is no dependency "
    "of its own.",
    "Two overloads with the same number of parameters, and two type aliases of one name, are reported as duplicates, "
    "whatever their parameter types or the types they alias.",
    "Two declarations under other `#if` conditions are compared for duplicates, `&&` conditions, `__ANDROID__` "
    "(which implies `__linux__`), `__has_include`, and version tests among them, and a part whose back-include and "
    "its header's include stand under no such exclusive pair of conditions forms a cycle with its header.",
    "An include of test code from main code resolves to no file and keeps the path it is written with.",
    "`.clang-tidy` is not read, and a `NOLINT` list is matched against `readability-identifier-naming` as fnmatch "
    "patterns.",
    "The generated-file markers `Generated by` and `generated by` count only at the start of a comment's text.",
    "The test-file check reports each source file without a test of its name, while C++ test suites are grouped in "
    "many ways: on open-source repositories it reported 155 of the 578 main files of abseil-cpp, 1 of 20 of fmt, 59 "
    "of 120 of spdlog, 52 of 442 of nlohmann/json, 45 of 72 of Stockfish, and 6 of 92 of Detours, so a project "
    "narrows it with `test_presence.patterns` or `exemptions` (see section 6 of [CONFIG.md](../CONFIG.md)).",
    "A bare call of a dangerous function's name is left unreported only when the project defines a function of that "
    "name at global scope or with C linkage, so a library's own namespaced function called unqualified inside its "
    "namespace (fmt's `vsprintf`) is reported, and an `exemptions` entry for its file leaves the file out.",
)


@pytest.mark.parametrize("sentence", LIMITATIONS)
def test_each_cpp_limitation_is_one_sentence(sentence):
    assert sentence in _limitations()
    assert not re.search(r"[a-z`)]\. [A-Z`]", sentence[:-1]), sentence


# Follow-up item 25: an include of a project .inc file now resolves like a header's, and GUIDE 623 says so once
INC_SENTENCES = (
    "An `#include` of a `.inc` file (abseil's `spinlock_*.inc`) resolves through the include roots like a header's "
    "and forms an edge, while the `.inc` file itself is not scanned, so it records no symbols.",
)


def test_the_inc_sentence_is_there_once():
    """GUIDE 623 states the `.inc` lookup once (follow-up item 25)"""
    assert sum(sentence in _limitations() for sentence in INC_SENTENCES) == 1


def test_config_and_api_state_the_inc_lookup_and_it_is_real(tmp_path):
    """Follow-up item 25: CONFIG section 2 and the API model paragraph, run (an edge in graph.json and own for
    forbidden_packages)"""
    assert ("A `.inc` file of the project (outside the directories a scan skips) is a candidate as well, though it is "
            "not scanned, so an include of one (abseil's `spinlock_*.inc`) points to it as an include of a header "
            "does.") in CONFIG
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("`inc_files`, present when the project holds a `.inc` file, lists those files, sorted, the directories a "
            "scan skips left out: they are not scanned, and an include that resolves to one gives an edge as an "
            "include of a header does;") in api
    rules = "forbidden_packages:\n  - spin\n" + NO_TESTS
    root = _cpp_project(tmp_path, {"src/spin.inc": "x\n", "src/b.cc": '#include "spin.inc"\n#include <spin.h>\n',
                                   "build/x.inc": ""}, rules)
    guard = Headrace(str(root))
    assert guard.project_map["cpp_projects"]["inc_files"] == ["src/spin.inc"]
    assert sorted(target for _, target in _export_links(guard)) == ["src/spin.inc", "system:spin.h"]
    assert [line for line, _ in _messages(guard, "src/b.cc", "dependency")] == [2]


def test_the_nesting_cap_the_section_container_and_a_lower_case_macro_call():
    """Addendum 10 item 5: the three sentences above, run (R1's 64-segment cap and nested sections, behaviour-A
    round 1, low 14)"""
    deep = cpp_symbols("namespace n {\n" * 70 + "struct T {};\n" + "}\n" * 70).types[0]
    assert deep.qualified == "::".join(["n"] * 64 + ["T"])
    tests = cpp_symbols('TEST_CASE("t") {\n SECTION("a") {\n  SECTION("b") {}\n }\n}\n'
                        'SCENARIO("s") { GIVEN("g") { WHEN("w") { THEN("x") {} } } }\n').functions
    assert [(f.name, f.kind, f.container) for f in tests] == [
        ("t", "test", ""), ("a", "section", "t"), ("b", "section", "t"),
        ("s", "test", ""), ("g", "section", "s"), ("w", "section", "s"), ("x", "section", "s")]
    assert [(f.name, f.line, f.has_body) for f in cpp_symbols("DECLARE_bool(verbose)\nvoid run1() {}\n").functions] \
        == [("DECLARE_bool", 1, True)]


def test_only_a_zero_literal_masks_an_if_group():
    """behaviour-A finding 11 (low), narrowed by leftover row 27: the sentence above, run"""
    for condition, recorded in (("0", []), ("(0)", []), ("0L", []), ("0b0u", []), ("(false)", []), ("1 - 1", ["S"]),
                                ("!1", ["S"])):
        assert [t.name for t in cpp_symbols(f"#if {condition}\nstruct S {{}};\n#endif\n").types] == recorded


def test_the_cpp_item_follows_swift_and_describes_the_rules():
    section = _section(README, "## Known limitations")
    assert section.index("- **Swift recognition is approximate**:") < section.index(
        "- **C++ recognition is approximate**:") < section.index("- **Container and leaf functions**:")
    item = _limitations()
    for phrase in ("scan results, naming, duplicate detection, the test-file check, and the function length check "
                   "share the same set of regex rules, with or without tree-sitter.",
                   "the code of every other conditional branch stays, so a declaration written in several branches "
                   "is recorded once per branch, with the conditions of the `#if` blocks that hold it.",
                   "The functions are the free functions, methods, constructors, destructors, operators, and "
                   "conversion operators declared or defined at namespace and class level, each with the line of its "
                   "name, and the test heads followed by a body (`TEST`, `TEST_F`, `TEST_P`, `TEST_CASE`, `SCENARIO`, "
                   "`BOOST_AUTO_TEST_CASE`, `DOCTEST_TEST_CASE`, any upper-case name ending in `_TEST`, and the like), "
                   "`TEST(Suite, Name)` recorded as `Suite.Name` and `TEST_CASE(\"name\")` by its name; function bodies "
                   "are skipped, so lambdas and local classes are not recorded.",
                   "the constants are the `constexpr` and `const` variables at namespace scope, the `static` ones in "
                   "a class (recorded as `Class.Name`), and the enumerators (recorded as `Enum.Name`), and the macros "
                   "are the `#define` names.",
                   "The includes are recorded as `local:x` for `#include \"x\"` and `system:x` for `#include <x>`, "
                   "each with the conditions of the `#if` blocks that hold it.",
                   "When tree-sitter is installed, it supplies the function length (lines) of the functions with a "
                   "body, after export, specifier, calling-convention, and tail macro words, lines holding a single "
                   "upper-case macro name, and SAL annotations are blanked; when the grammar of the extra, "
                   f"tree-sitter-cpp, cannot read a function, that function gets no length, and the file lists "
                   f"\"{UNREADABLE_NOTE}\" in `skipped_checks`"):
        assert phrase in item, phrase
    symbols = cpp_symbols("#ifdef _WIN32\nvoid p() {}\n#else\nvoid p() {}\n#endif\n"
                          "class C { static constexpr int kMax = 1; void m() {} };\nenum E { Up };\n"
                          "void outer() { auto l = [] {}; struct Local { void inner() {} }; }\n"
                          "TEST_CASE(\"parses\") {}\nMY_TEST(Suite, Name) {}\nint proto(int);\n")
    assert [(f.name, f.gates) for f in symbols.functions if f.name == "p"] == [
        ("p", ((1, 0, "defined(_WIN32)"),)), ("p", ((1, 1, "!defined(_WIN32)"),))]
    assert [f.name for f in symbols.functions] == ["p", "p", "m", "outer", "parses", "Suite.Name", "proto"]
    assert [t.name for t in symbols.types] == ["C", "E"]
    from headrace.cpp_symbols import CPP_TEST_HEADS
    assert {"TEST", "TEST_F", "TEST_P", "TEST_CASE", "SCENARIO", "BOOST_AUTO_TEST_CASE", "DOCTEST_TEST_CASE"} \
        <= CPP_TEST_HEADS


def test_the_unread_shares_are_stated():
    """The shares are those of real-repos-20261106.md, re-measured on the R4 head with pass F1's probe: container
    recovery measures the error-free functions around an unread part, the round-1 rework reads nested sections and
    parenthesized declarators, and R4 measures the functions a macro names; re-measured with the same probe after
    follow-up items 17, 21 and 22 (tail macros blanked, conversions after a specifier named)"""
    assert ("on open-source repositories, as measured on November 6, 2026, this left 358 of the 14,835 functions "
            "of abseil-cpp, 1.9 % of fmt, 2.5 % of spdlog, 5.5 % of nlohmann/json, 0.4 % of Stockfish, 4 % of Detours, "
            "2 % of googletest, and 2.9 % of Catch2 unread.") in _limitations()
    # Wrong variants: the shares before the follow-up batch
    assert "563 of the 14,832" not in README
    # Wrong variants: the shares before F1, and those of November 5
    assert "26.1 %" not in README and "8.5 % of the functions" not in README
    assert "4.3 % of the functions" not in README and "6.4 % of nlohmann/json" not in README
    # abseil's share is given as a count: the documents name no number of the form of a Python version below
    # the floor (tests/test_docs_python_floor.py)


def test_the_functions_around_an_unread_part_are_measured(tmp_path, cpp_grammar):
    """Addendum 5 item 1 [F1]: the shares above are those of container recovery"""
    code = ("int first() {\n" + BODY + "  return 1;\n}\n#ifdef A\nvoid g() {\n#else\nvoid g(int) {\n#endif\n"
            "  x();\n}\nint second() {\n" + BODY + "  return 2;\n}\n")
    found, _ = _long(tmp_path, code)
    assert found == [(1, "function 'first'"), (17, "function 'second'")]


def test_the_test_file_rates_match_config():
    rates = ("155 of the 578 main files of abseil-cpp, 1 of 20 of fmt, 59 of 120 of spdlog, 52 of 442 of "
             "nlohmann/json, 45 of 72 of Stockfish, and 6 of 92 of Detours")
    assert rates in _limitations() and rates in CONFIG


def test_the_limitations_are_real(tmp_path):
    def functions(code):
        return [(f.qualified, f.has_body) for f in cpp_symbols(code).functions]
    assert functions("ABSL_NAMESPACE_BEGIN\nvoid f() {}\nABSL_NAMESPACE_END\nnamespace a { void g() {} }\n") == [
        ("f", True), ("a::g", True)]
    includes = cpp_symbols('#include MACRO_H\n#import <x.h>\n#if __has_include(<y.h>)\n#endif\nimport std;\n'
                           'import a.b;\n#include "a.h"\n').includes
    assert [i.path for i in includes] == ["local:a.h"]
    assert cpp_symbols("export module a.b;\nexport void f() {}\n").namespaces == ["a.b"]
    assert cpp_symbols("module a.c;\nnamespace n { }\n").namespaces == ["n"]
    assert functions("#if 0\nvoid a() {}\n#endif\n#if false\nvoid b() {}\n#endif\n#if SOMETHING\nvoid c() {}\n"
                     "#endif\n") == [("c", True)]
    assert functions("#if 0\nvoid a() {}\nvoid b() {}\n") == []
    assert functions('auto s = R"x(abc\nvoid a() {}\n') == []
    assert functions("Foo f(1, 2);\nFoo g(Bar);\nvoid after() {}\n") == [("g", False), ("after", True)]
    assert functions('METHOD_AS_TEST_CASE(X::y, "name") {}\nvoid after() {}\n') == [("after", True)]
    root = _cpp_project(tmp_path / "scan", {"src/A.C": "void f() {}\n", "src/spin.inc": "x\n",
                                            "src/b.cc": ('#include "spin.inc"\nenum class Color { Red };\n'
                                                         "struct W { static constexpr int kMax = 1; };\n")})
    guard = Headrace(str(root))
    assert [entry["path"] for entry in guard.project_map["files"]] == ["src/b.cc"]
    assert guard.project_map["files"][0]["constants"] == ["Color.Red", "W.kMax"]
    assert guard.project_map["imports"] == {"src/b.cc": ["local:spin.inc"]}
    assert guard._checker.file_import_edges(guard.project_map) == [("src/b.cc", "src/spin.inc")]
    assert not is_cpp_vendored_path("include/spdlog/fmt/bundled/format.h")
    assert is_cpp_vendored_path("third_party/fmt/format.h") and is_cpp_vendored_path("src/catch_amalgamated.cpp")
    def stack(*conditions):
        return tuple((index + 1, 0, condition) for index, condition in enumerate(conditions))
    assert not cpp_gates_exclusive(stack("A && B"), stack("A && C"))
    assert not cpp_gates_exclusive(stack("defined(__ANDROID__)"), stack("defined(__linux__)"))
    assert not cpp_gates_exclusive(stack("__has_include(<x>)"), stack("defined(Y)"))
    assert is_generated_cpp("// Generated by protoc\nint a;\n") and is_generated_cpp("// generated by hand\nint a;\n")
    assert not is_generated_cpp("// Note: Generated by hand\nint a;\n")
    # Equal counts and equal alias keys are reported
    root = _cpp_project(tmp_path / "dup", {"src/a.cpp": "using Id = int;\nint f(int a) { return a; }\n",
                                           "src/b.cpp": "using Id = long;\nint f(double a) { return 1; }\n"})
    assert sorted(m for _, m in _messages(Headrace(str(root)), "src/a.cpp", "duplication")) == [
        "class name 'Id' is already defined in other files: src/b.cpp",
        "function name 'f' is already defined in other files: src/b.cpp"]
    # A namespaced own definition silences nothing; exemptions leave the file out
    files = {"src/printf.cpp": ("namespace fmt { int vsprintf(char* b, const char* f) { return 0; }\n"
                                "void g(char* b, const char* f) { vsprintf(b, f); } }\n")}
    rules = "forbidden_patterns:\n  dangerous_calls: true\n" + NO_TESTS
    root = _cpp_project(tmp_path / "ns", files, rules)
    assert [m for _, m in _messages(Headrace(str(root)), "src/printf.cpp", "pattern")] == [
        "forbidden pattern 'unbounded write': dangerous call"]
    root = _cpp_project(tmp_path / "ex", files, rules + "exemptions:\n  - pattern: src/printf.cpp\n    reason: fmt's own\n")
    assert _messages(Headrace(str(root)), "src/printf.cpp", "pattern") == []


def test_the_clang_tidy_file_is_not_read():
    assert _names("void Bad_a(); // NOLINT(readability-identifier-*)\nvoid Bad_b(); // NOLINT(*)\n"
                  "void Bad_c(); // NOLINT(google-*)\n") == [(3, "function name 'Bad_c'")]


def test_the_tree_sitter_item_names_cpp_in_its_language_list():
    item = _line(README, "- **Regex-based parsing is approximate**:")
    assert ("and a Go, Java, Kotlin, Rust, PHP, C#, Swift, or C++ file lists the same sentences with its own "
            "language in place of JavaScript/TypeScript") in item


def test_the_project_layout_lists_the_cpp_modules():
    layout = _section(README, "## Project layout")
    assert ("cpp_projects.py        # Include roots from the compilation database and the build directories, and the "
            "file each include names") in layout
    assert "cpp_symbols.py         # Functions, types, constants, macros, includes, and namespaces, with lines" in layout


def test_more_languages_stays_last():
    section = _readme_languages().rstrip()
    assert section.endswith("More languages will be added in later versions.")


@pytest.mark.parametrize("wrong", [
    "`patterns.ignore`", "C++ files are not checked", "`.c` files", "C headers", "C sources", "tree-sitter-c ",
    "then C++ (a `Makefile`", "is identified as C++, also when a `pyproject.toml`"])
def test_wrong_variants_are_absent(wrong):
    assert wrong not in README
