"""GUIDE.md describes the C++ support the way the code behaves (design 2.13, the "GUIDE" and "Known limitations"
bullets; decisions Addenda 3-7; the follow-up pass F1).

- "What Headrace checks": the size and pattern overview rows and the C++ conventions bullet (the measured kinds, the
  macro blanking, the test names, the NOLINT suppressions, the generated files).
- "Installation" and "MCP server": the grammar of the extra, and the C++ clause of the MCP paragraph with the
  detection clauses of the other languages that C++'s place in the order changes.
- "Supported languages": the C++ row of the table, the parsing paragraph (the masking and the rules), the C++
  family paragraph (extensions, namespace, vendored files and amalgamations, include roots and the database search,
  every file seeing every other, the pair rule, the scan scope), the detection paragraph (both C++ entries, the
  fallbacks, Python and C# beside C++, the Swift manifest rule) and the mixed-projects paragraph (the outside-project
  note, `.h` and parts excepted).
- "Features": the layer, naming, duplicate, test-file, pattern, cycle and skipped-check cells; the directory mode and
  `HEADRACE_LANGUAGE`.
- "Known limitations" and the rest: the scan scope, graph.json, the dependency item, the item "C++ recognition is
  approximate" (each limitation one sentence), and the layout lines of `cpp_symbols.py` and `cpp_projects.py`.

Each statement is pinned literally, together with the wrong variants it must not turn into, and the code it describes
is run. The statements marked [F1] describe the behavior after the follow-up pass F1, merged on the integration
branch.

"Supported languages", "Features" and "Known limitations" are pinned in the parts split out of this file,
tests/test_cpp_docs_languages.py, tests/test_cpp_docs_features.py and tests/test_cpp_docs_limitations.py; their
shared header is tests/_cpp_docs.py.
"""
import json

import pytest

from headrace import Headrace
from headrace.checkers.base import is_generated
from headrace.checkers.coverage import CPP_TEST_NAMES
from headrace.core import GENERATED_FILE_SKIPS
from headrace.sync import SyncManager
from headrace.utils import detect_language
from _cpp_docs import BODY, NO_TESTS, README, ROOT, _cells, _cpp_project, _kinds, _long, _names, _section, _write

# The note of the checks not made for a file's language, last among its notes (ruling Q10 (a))
# unused imports alone for JS/TS and C++, whose methods per class runs off by default and says so (class-methods-check)
NOT_MADE = "unused imports: not made for this language"
OFF = "methods per class: off by default for this language (set size.max_class_methods)"


def _line(text, start):
    """The line (a list item, a table row or a paragraph) that starts with the given text"""
    found = [line for line in text.splitlines() if line.startswith(start)]
    assert len(found) == 1, (start, len(found))
    return found[0]


def _feature_row(name):
    return _cells(_line(_section(README, "## Features"), f"| {name} |"))


def _export_links(guard):
    result = SyncManager(str(guard.project_path)).export(guard)
    assert result.success, result.message
    graph = json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    return sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports")


def _limitations():
    return _line(README, "- **C++ recognition is approximate**:")


@pytest.fixture
def cpp_grammar(monkeypatch):
    from headrace import tree_sitter_parser
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_cpp")
    if "cpp" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for C++ cannot be loaded")


# ---------- What Headrace checks ----------

def test_the_size_overview_row_names_cpp_functions_as_leaves(tmp_path, cpp_grammar):
    row = _line(README, "| **Size limits** |")
    assert ("every PHP function, every C# function, every Swift function, every C++ function, and every R function is a leaf"
            in row)
    # Wrong variant: C++ functions as containers
    assert "in Python, and in JS/TS, Kotlin, and C++ with the `tree-sitter` extra, a long factory" not in row
    # A lambda counts toward its holder, which is measured as a whole and gets no container note
    code = "int f() {\n  auto l = [](int y) {\n" + BODY + "    return y;\n  };\n  return l(1);\n}\n"
    found, _ = _long(tmp_path, code)
    assert found == [(1, "function 'f'")]


def test_the_pattern_overview_row_names_the_cpp_calls():
    overview = _line(_section(README, "## What Headrace checks"), "| **Forbidden patterns** |")
    assert ("`SqlCommand` with concatenated text, in Swift a shell started through `Process`, `system`, or `popen`"
            in overview)
    assert ("and SQLite statements built from values, and in C++ a shell started through `system`, `popen`, "
            "`ShellExecute`, `CreateProcess` with `cmd.exe`, or an `exec` call that runs a shell with `-c`, `dlopen` "
            "and `LoadLibrary`, `dlsym` and `GetProcAddress` with a symbol that is not a literal, SQL statements "
            "built from values, unbounded writes such as `gets`, `strcpy`, and `sprintf`, and format strings that "
            "are not literals, each reported with a safer form") in overview
    calls = ('void f(const char* cmd, void* h, const char* name, const char* msg, char* buf) {\n'
             '  system(cmd);\n  popen(cmd, "r");\n  ShellExecuteA(nullptr, "open", cmd, nullptr, nullptr, 1);\n'
             '  CreateProcessA(nullptr, "cmd.exe /c dir", nullptr, nullptr, 0, 0, nullptr, nullptr, nullptr, nullptr);\n'
             '  execl("/bin/sh", "sh", "-c", cmd, nullptr);\n  dlopen(name, 1);\n  LoadLibraryW(name);\n'
             '  dlsym(h, name);\n  GetProcAddress(h, name);\n'
             '  sqlite3_exec(h, (std::string("SELECT ") + name).c_str(), nullptr, nullptr, nullptr);\n'
             '  gets(buf);\n  strcpy(buf, msg);\n  sprintf(buf, "%d", 1);\n  printf(msg);\n}\n')
    assert _kinds(calls) == ["shell command"] * 5 + ["dlopen"] * 4 + ["sql with built text"] + \
        ["unbounded write"] * 3 + ["format string from values"]
    # The safe forms stay silent
    assert _kinds('void f(void* h) { dlsym(h, "f"); GetProcAddress(h, "GetVersion"); printf("%s", "x"); '
                  'execv("/usr/bin/ls", argv); }\n') == []


# The layer note of a file when no file of the project is in a built-in default layer (claims op-06, wo-17)
NO_DEFAULT_LAYER = ("layer dependencies (the file matches no layer, and the built-in default layers match no file of "
                    "this project; run headrace init to write layers for it)")


def test_the_conventions_bullet_for_cpp(tmp_path):
    bullets = _section(README, "## What Headrace checks")
    bullet = _line(bullets, "- **C++**:")
    assert bullets.index("- **Swift**:") < bullets.index("- **C++**:") < bullets.index("- **Scope and exemptions**:")
    for phrase in ("with the `tree-sitter` extra, free functions, methods defined in their class or outside it, "
                   "constructors, destructors, operators, and conversion operators with a body, and test heads such "
                   "as `TEST(Suite, Name) { ... }`, are measured from the line of their name to the closing brace of "
                   "their body, attributes and a `template <...>` line excluded, in the same worker process",
                   "every C++ function is a leaf, so a lambda or a local class counts toward the function that holds "
                   "it, and so do the sections of a test (`SECTION`, `SUBCASE`, and the like)",
                   "before tree-sitter reads a file, export, specifier, calling-convention, and tail macro words "
                   "(`FMT_API`, `WINAPI`, `ABSL_LOCKS_EXCLUDED(mu_)` after a parameter list) and SAL annotations "
                   "(`_In_`) are blanked and the arguments of test heads turned into "
                   "spaces, every byte offset kept",
                   "without the extra the result lists the C++ function length check in `skipped_checks`",
                   "`<stem>_test`, `<stem>Test`, `<stem>_tests`, `<stem>Tests`, `test_<stem>`, `<stem>_unittest`, "
                   "`<stem>-test`, or `unit-<stem>` with a C++ source extension, next to the file, in a test location, "
                   "or next to the file's pair (a header and the source of its stem), counts as the test of `<stem>`",
                   "as clang-tidy reads them, `// NOLINT`, `// NOLINTNEXTLINE`, and a `// NOLINTBEGIN` ... "
                   "`// NOLINTEND` range, each with no list of checks or with one that matches "
                   "`readability-identifier-naming`, exempt the names they cover from the naming check",
                   "a generated file (a `DO NOT EDIT`, `@generated`, `auto-generated`, `autogenerated`, or "
                   "`automatically generated` comment, in any case in its first 5 lines and in capitals in its first "
                   "20, a comment starting with `Generated by` or holding `This file was generated` in its first 20 "
                   "lines, a name ending in `.pb.h`, `.pb.cc`, `.generated.h`, or `.generated.cpp`, among others, or "
                   "an amalgamation such as a file below a root `single_include` directory) skips naming, file "
                   "length, function length and the test-file check and says so in `skipped_checks`"):
        assert phrase in bullet, phrase
    assert CPP_TEST_NAMES == ("{stem}_test{ext}", "{stem}Test{ext}", "{stem}_tests{ext}", "{stem}Tests{ext}",
                              "test_{stem}{ext}", "{stem}_unittest{ext}", "{stem}-test{ext}", "unit-{stem}{ext}")
    # The suppressions, run
    assert _names("void Bad_one(); // NOLINT\nvoid Bad_two(); // NOLINT(readability-identifier-naming)\n"
                  "void Bad_three(); // NOLINT(runtime/int)\n// NOLINTNEXTLINE\nvoid Bad_four();\n"
                  "// NOLINTBEGIN(readability-*)\nvoid Bad_five();\n// NOLINTEND(readability-*)\nvoid Bad_six();\n") \
        == [(3, "function name 'Bad_three'"), (9, "function name 'Bad_six'")]
    # The generated markers, run
    for code, path in (("// DO NOT EDIT\nint a;\n", "src/a.cc"), ("// THIS FILE IS AUTO-GENERATED\nint a;\n", "src/a.cc"),
                       ("// Generated by the protocol buffer compiler.\nint a;\n", "src/a.cc"),
                       ("/* This file was generated by a tool */\nint a;\n", "src/a.cc"),
                       ("int a;\n", "src/m.pb.h"), ("int a;\n", "src/m.generated.cpp"), ("int a;\n", "single_include/j.hpp")):
        assert is_generated(code, "cpp", path), (code, path)
    for code, path in (("// generated using: make\nint a;\n", "src/a.cc"), ('const char* s = "DO NOT EDIT";\n', "src/a.cc"),
                       ("int a;\n", "include/single_include/j.hpp")):
        assert not is_generated(code, "cpp", path), (code, path)
    assert len(GENERATED_FILE_SKIPS) == 4
    root = _write(tmp_path, {"CMakeLists.txt": "", "src/m.pb.cc": "void Bad_F() {}\n"})
    assert Headrace(str(root)).check_file("src/m.pb.cc").skipped_checks == [
        "naming (generated file)", NO_DEFAULT_LAYER, "file length (generated file)",
        "function length (generated file)", "test file check (generated file)", OFF, NOT_MADE]


def test_the_measured_kinds_of_the_bullet_are_real(tmp_path, cpp_grammar):
    code = ("#include <gtest/gtest.h>\nTEST(Suite, Name) {\n" + BODY + "}\n"
            "TEST_CASE(\"parses input\") {\n  SECTION(\"a\") {\n" + BODY + "  }\n}\n"
            "template <typename T>\nT f(T x) {\n  struct Local { int g() {\n" + BODY + "  return 1; } };\n"
            "  return x;\n}\n"
            "struct S {\n  S() {\n" + BODY + "  }\n  ~S() {\n" + BODY + "  }\n"
            "  bool operator==(const S&) const {\n" + BODY + "  return true; }\n"
            "  operator bool() const {\n" + BODY + "  return true; }\n"
            "  int get() const;\n};\n"
            "int S::get() const {\n" + BODY + "  return 1;\n}\n"
            "FMT_API int exported(int x) {\n" + BODY + "  return x;\n}\n"
            "DWORD WINAPI worker(_In_ LPVOID p) {\n" + BODY + "  return 0;\n}\n")
    found, skipped = _long(tmp_path, code)
    assert [name for _, name in found] == [
        "function 'Suite.Name'", "function 'parses input'", "function 'f'", "function 'S'", "function '~S'",
        "function 'operator=='", "function 'operator bool'", "function 'get'", "function 'exported'",
        "function 'worker'"]
    assert found[2][0] == 21  # the name line, not the template line
    assert not [note for note in skipped if "could not read" in note]


def test_the_extra_names_the_cpp_grammar():
    assert ("adds function length (lines), duplicate bodies, and nesting depth for JavaScript, TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++, and methods per class (off by default) for JavaScript, TypeScript, Java, Kotlin, PHP, C#, Swift, and C++. "
            "The extra requires `tree-sitter` 0.25 or newer. Its C++ grammar is `tree-sitter-cpp`, in the version the "
            "extra requires."
            in README)
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"tree-sitter-cpp>=0.23.4,<0.24"' in pyproject
    assert "0.23" not in README  # the GUIDE names no version but the tool's (test_packaging)


# ---------- MCP server ----------

def test_the_mcp_paragraph_names_cpp_files(tmp_path):
    paragraph = _line(README, "Five tools carry the everyday workflow:")
    assert ("its Swift files when Swift is a project language (detected from a `Package.swift`, or an "
            "`*.xcodeproj` or `*.xcworkspace` directory with a `.swift` file within three directory levels, at the "
            "project root when the project root has no Python project marker and no C# project or solution file, "
            "from a `Package.swift` one or two directory levels below the root when it has none of the other "
            "markers, or found the same way in a sub-directory, or set with `HEADRACE_LANGUAGE=swift`), and its C++ files when C++ is a project language "
            "(detected from a `CMakeLists.txt`, `meson.build`, `vcpkg.json`, `conanfile.txt`, `conanfile.py`, "
            "`compile_commands.json`, or `*.vcxproj`, or a `*.sln` or `*.slnx` that names a `.vcxproj`, with a C++ "
            "source within three directory levels, at the project root when the project root has no Python project "
            "marker, no C# project or solution file, and no Swift package manifest or Xcode project, from a "
            "`Makefile`, `GNUmakefile`, or Bazel file there when it has none of the other markers, from a `.cpp`, "
            "`.cc`, or `.cxx` file at the root or a C++ build file one or two directory levels below the root when "
            "it has none of the markers, or found the same way in a sub-directory, or set with `HEADRACE_LANGUAGE=cpp`); see \"Supported languages\"") \
        in paragraph
    assert ("no C# project or solution file, no Swift package manifest or Xcode project, no C++ build file other "
            "than a Make or Bazel file with C++ sources, no `composer.json` with autoloading, and no `package.json`"
            in paragraph)
    assert ("when the project root has no Python project marker, no C# project or solution file, no Swift package "
            "manifest or Xcode project, and no C++ build file other than a Make or Bazel file with C++ sources, from "
            "any other `composer.json`") in paragraph
    # The clauses, run: CMake beats go.mod and an autoloading composer.json, a Makefile does not
    cases = (("go", {"go.mod": "module m\n", "CMakeLists.txt": "", "src/a.cc": ""}, "cpp"),
             ("go-make", {"go.mod": "module m\n", "Makefile": "", "src/a.cc": ""}, "go"),
             ("php", {"composer.json": '{"autoload": {"psr-4": {}}}', "CMakeLists.txt": "", "src/a.cc": ""}, "cpp"),
             ("php-make", {"composer.json": '{"autoload": {"psr-4": {}}}', "GNUmakefile": "", "src/a.cc": ""}, "php"))
    for name, files, language in cases:
        assert detect_language(_write(tmp_path / name, files), gitignore=None) == language, name


# ---------- round-1 rework (R3): graph.json cycles and check_dependency ----------

GATED_PART = {
    "src/main.cpp": "#include <app/logger.h>\n",
    "include/app/logger.h": ('#pragma once\nclass logger { void log(); };\n#ifdef APP_HEADER_ONLY\n'
                             '#include "logger-inl.h"\n#endif\n'),
    "include/app/logger-inl.h": ("#pragma once\n#ifndef APP_HEADER_ONLY\n#include <app/logger.h>\n#endif\n"
                                 "inline void logger::log() {}\n")}


def test_graph_json_cycles_count_every_include(tmp_path):
    """docs finding 1 and ruling F22: graph.json holds every include as an edge, and in Headrace's own export the two
    links of a gated pair carry the cycles mark, so the graph.json tools apply the #if rule as dependency_report and
    the scan's cycle diagram do (Addendum 6)"""
    sentence = ("graph.json holds every C++ include as an edge, `#if` conditions included; in a file Headrace exported, "
                "the links that count for no cycle carry a `cycles` mark, so `graph_json_cycles` and `headrace visualize "
                "--source graph-json` report the file cycles `visualize_cycles` reports, and in any other file every "
                "link counts.")
    assert sentence in _line(README, "- **Visualization**:")
    assert ("in a file Headrace exported, a link with a `cycles` mark is left out as `visualize_cycles` leaves it out") \
        in _line(README, "| `graph_json_cycles` |")
    from headrace.dep_graph import build_dep_graph
    from headrace.tools.visualization_tools import GraphJsonCycleTool, CycleVisualizationTool
    guard = Headrace(str(_cpp_project(tmp_path, GATED_PART)))
    assert SyncManager(str(guard.project_path)).export(guard).success
    result = GraphJsonCycleTool().execute_tool(guard, {"graph_json_path": ".headrace/graph.json"})
    assert result["cycles"] == []
    assert build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None).to_json()["cycles"] == []
    assert ":::cyclic" not in CycleVisualizationTool().execute_tool(guard, {})["mermaid"]


def test_check_dependency_names_the_cpp_include_forms(tmp_path):
    """docs finding 5 and behaviour-B finding 5: the GUIDE row and the tool schema name the C++ target forms"""
    row = _line(README, "| `check_dependency` |")
    phrase = ("from a C++ source, a target written as an include (`\"config.h\"`, `<boost/asio.hpp>`, or bare with a "
              "`/` or a header, part, or `.inc` extension, `boost/asio.hpp`, `config.h`, `spin.inc`) or as the scan "
              "records it (`local:config.h`, `system:boost/asio.hpp`) is an include, resolved as the check resolves it and shown as it is given")
    assert phrase in row
    from headrace.tools.check_tools import CheckDependencyTool
    schema = CheckDependencyTool().get_tool_schema()["inputSchema"]["properties"]["target"]["description"]
    assert schema == ("Target: a module name, a relative import, or a file path inside the project; from a C++ source, "
                      "an include as written (\"x.h\", <x>, or bare: x/y.h, y.h) or as the scan records it "
                      "(local:x.h, system:x); from an R source, a package (DBI), pkg::name, or a file as source() "
                      "names it (ui.R)")
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("a C++ include is shown in the message as it is given, in every form (`local:x`, `system:x`, `\"x\"`, "
            "`<x>`, and a bare `boost/asio.hpp`)") in api
    root = _cpp_project(tmp_path, {"src/a.cpp": "", ".headrace/rules.yaml": NO_TESTS + "forbidden_packages: [boost]\n"})
    guard = Headrace(str(root))
    for target in ("<boost/asio.hpp>", "system:boost/asio.hpp", "boost/asio.hpp"):
        assert CheckDependencyTool().execute_tool(guard, {"source": "src/a.cpp", "target": target})["is_forbidden"]


def test_review_round_1_cpp_sentences():
    """Review round 1, docs L4 and L6: the tail-macro entry names the words holding `_`; API.md names the memo of
    cpp_symbols and clear_cpp_symbols_cache"""
    from headrace.cpp_symbols import clear_cpp_symbols_cache  # noqa: F401 (the name API.md gives exists)
    changelog = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "the upper-case macro words holding `_` after a parameter list" in changelog
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("`cpp_symbols(code)` keeps its last four results keyed by the code (callers must not change them), and "
            "`clear_cpp_symbols_cache()` forgets them and the memoized test-head walks of the pre-parse.") in api


def test_review_round_2_name_map_sentences():
    """Review round 2, H1 (decisions Addendum 5): the CHANGELOG and API.md sentences on the name maps name the
    languages whose scan entries record `generated`, the only ones where a file that is not generated wins a clash
    (Go since the second follow-ups batch, item 11)"""
    languages = "(Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++)"
    changelog = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert ("- Scan name maps: on a name clash, in the languages whose scan entries record `generated` "
            f"{languages}, the `functions` and `classes` maps of a scan result name a file that is not generated "
            "before a generated one (an amalgamation such as `extras/catch_amalgamated.hpp`), so they point at the "
            "hand-written declaration; a name only a generated file declares still maps to it.") in changelog
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("# on a name clash, attributed to the file whose path sorts first; in the languages whose entries record "
            f"`generated` {languages}, a file with `\"generated\": true` only when no other file declares the name "
            "(classes too)") in api
    # Follow-up item 11: Go entries record generated too
    assert ("# Go entries also record generated (true for a file with the header line of generated code, "
            "`// Code generated ... DO NOT EDIT.`)") in api
