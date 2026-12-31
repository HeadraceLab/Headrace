"""docs/API.md describes the C++ project model, the index, the skipped-check notes, the scan scope, the
`cpp_standard` template and the tree-sitter names the way the code behaves (split out of tests/test_cpp_api_docs.py,
whose module docstring describes the whole guard)."""
import json

import pytest

import headrace.cpp_projects
from headrace import Headrace
from headrace.core import CPP_FILE_OUTSIDE_CPP_PROJECT
from headrace.rule_ui import RuleUI
from headrace.source_walk import should_skip_dir
from _cpp_api_docs import (API, CPP_SKIPS, OUTSIDE_NOTE, PROJECT, PYPROJECT, _database_project, _measures_cpp, _section,
                           _write)
from test_cpp_api_docs import _line


# ---------- docs/API.md: the project model and the index ----------

def test_api_project_model_example_is_the_model_of_its_fixture(tmp_path):
    start = API.index('"cpp_projects": {"include_roots"') + len('"cpp_projects": ')
    end = API.index("   # C++: the project model", start)
    example = json.loads(API[start:end].rstrip().rstrip(","))
    assert example == Headrace(str(_database_project(tmp_path))).project_map["cpp_projects"]
    assert ("# C++: the project model (see headrace.cpp_projects below); its four parts are empty when the scan holds "
            "no C++ file") in API


def test_api_project_model_paragraph(tmp_path):
    paragraph = _line(API, "`cpp_projects` is the project model of the scanned C++ files")
    for phrase in (
            "as `headrace.cpp_projects.cpp_project_model` builds it",
            "`include_roots` lists the include roots in search order, project-relative with `.` for the root: the "
            "include directories of the first compilation database found, in the order of their flags (`-I`, "
            "`-isystem`, `-iquote`, and `/I`, each joined to its flag or as the next argument), those outside the "
            "project or in a directory a scan skips left out, followed by `include`, `src`, `source`, `lib`, and the "
            "root, each when it exists",
            "the database (`compile_commands.json`) is looked for in the root, `build/`, and `out/build/`, then in "
            "each directory directly below the root, then in `build/*/` and `out/build/*/`, each in sorted order",
            "`cmake_roots` lists the other directories on the way from a scanned C++ file up to the root that hold a "
            "`CMakeLists.txt`, sorted, which serve quoted includes only (section 2 of CONFIG.md)",
            "`databases` maps each database read to its `entries` (the number of entries read), `roots`, and "
            "`too_large` (true for a database larger than 16 MB, which is not read)",
            "`files` maps each file to which a database gives include directories that differ from the first "
            "database's roots to its own",
            "every scan result carries it, built again on every scan, and its four parts are empty when the scan "
            "holds no C++ file",
            "`headrace.cpp_projects.CppProjectIndex` reads it (see below)."):
        assert phrase in paragraph, phrase
    from headrace.cpp_projects import database_candidates, read_compile_database
    _write(tmp_path / "order", {"build/x/compile_commands.json": "[]", "a/compile_commands.json": "[]",
                                "out/build/y/compile_commands.json": "[]", "compile_commands.json": "[]",
                                "build/compile_commands.json": "[]", "out/build/compile_commands.json": "[]"})
    found = [c for c in database_candidates(tmp_path / "order") if (tmp_path / "order" / c).is_file()]
    assert found == ["compile_commands.json", "build/compile_commands.json", "out/build/compile_commands.json",
                     "a/compile_commands.json", "build/x/compile_commands.json", "out/build/y/compile_commands.json"]
    big = tmp_path / "big"
    big.mkdir()
    (big / "compile_commands.json").write_bytes(b" " * ((16 << 20) + 1))
    assert read_compile_database(big, "compile_commands.json")["too_large"] is True
    flags = _write(tmp_path / "flags", {"inc/a.h": "", "node_modules/x/b.h": ""}).resolve()
    (flags / "compile_commands.json").write_text(json.dumps([{
        "directory": str(flags), "file": "a.cpp",
        "arguments": ["c++", "-Iinc", "-isystem", "/usr/include", "-iquote", "inc", "/I", "node_modules/x", "-I", "."]}]))
    assert read_compile_database(flags, "compile_commands.json")["roots"] == ["inc", "."]
    python = _write(tmp_path / "python", {"pyproject.toml": "", "a.py": "x = 1\n"})
    assert Headrace(str(python)).project_map["cpp_projects"] == {"include_roots": [], "cmake_roots": [],
                                                               "databases": {}, "files": {}}


def test_api_documents_the_cpp_modules():
    recognizer = _line(API, "`headrace.cpp_symbols` holds the C++ recognizer.")
    for phrase in (
            "`cpp_symbols(code)` returns a `CppSymbols` with `types`, `functions`, `constants`, `includes`, "
            "`namespaces`, `comments` (the `NOLINT` comments), and `directives`, each in source order",
            "`CppType` (name, qualified name, line, kind: `class`, `struct`, `union`, `enum`, `enum class`, "
            "`typealias`, or `concept`",
            "`CppFunction` (name, qualified name, line, kind: `function`, `method`, `constructor`, `destructor`, "
            "`operator`, `conversion`, `test`, or `section`",
            "linkage: `C`, `internal`, `inline`, or `external`",
            "`CppConstant` (name, kind: `macro`, `constexpr`, `const`, or `enumerator`",
            "`CppInclude` (the path as the scan entry records it, the operand as written, kind, line, and gates)",
            "`is_cpp_test_path(path)` applies the C++ path rule of section 6 of CONFIG.md",
            "`is_generated_cpp(code, path=\"\")` the generated-file rule of section 3",
            "`takes_part_in_duplicates(record, generated=False, path=\"\")` the duplicate rule of section 5",
            "`cpp_gates_exclusive(first, second)` says whether two `#if` stacks exclude each other"):
        assert phrase in recognizer, phrase
    from headrace import cpp_symbols as module
    import inspect
    assert list(inspect.signature(module.cpp_gates_exclusive).parameters) == ["first", "second"]
    assert set(module.CppSymbols._fields) == {"types", "functions", "constants", "includes", "namespaces", "comments",
                                              "directives", "cuts"}
    # line K16 Qt: the records of where the walk reached a limit of the table, documented in their own sentence
    assert "`CppSymbols.cuts` holds the records of where the walk reached a limit of `headrace.budgets.TABLE`" in recognizer
    assert {"name", "qualified", "line", "kind", "linkage", "template", "gates"} <= set(module.CppType._fields)
    assert set(module.CppInclude._fields) == {"path", "written", "kind", "line", "gates"}
    for name in ("is_cpp_test_path", "is_generated_cpp", "takes_part_in_duplicates", "cpp_gates_exclusive"):
        assert callable(getattr(module, name)), name
    index = _line(API, "`headrace.cpp_projects` holds the C++ project model and index.")
    for phrase in ("`cpp_project_model(root, files)`", "`project_cpp_projects(project_map, root)`",
                   "`CppProjectIndex(model, entries=(), imports=None)`", "`roots(importer, kind)`",
                   "`targets(include, importer)`", "`locate(include, importer=\"\")`",
                   "`is_external(include, importer=\"\")`", "`is_test(path)`", "`is_vendored(path)`",
                   "`pair_of(path)`", "`sees(a, b)`", "`implicit_targets(importer)`", "`parse_include(include)`",
                   "`include_text(include)`", "`CPP_STANDARD_HEADERS`", "`exclusive_include_pairs(project_map, targets)`"):
        assert phrase in index, phrase
    from headrace.cpp_projects import CppProjectIndex
    for name in ("roots", "targets", "locate", "is_external", "is_test", "is_vendored", "pair_of", "sees",
                 "implicit_targets"):
        assert callable(getattr(CppProjectIndex, name)), name
    for name in ("cpp_project_model", "project_cpp_projects", "parse_include", "include_text",
                 "exclusive_include_pairs", "CPP_STANDARD_HEADERS"):
        assert hasattr(headrace.cpp_projects, name), name


def test_api_recognizer_example_runs():
    block = API[API.index("from headrace.cpp_symbols import cpp_symbols, is_cpp_test_path"):]
    block = block[:block.index("```")]
    namespace = {}
    lines = [line.split("#")[0].rstrip() if not line.startswith("symbols =") else line for line in block.splitlines()]
    exec("\n".join(line for line in lines if line.startswith(("from ", "symbols ="))), namespace)
    symbols = namespace["symbols"]
    assert [i.path for i in symbols.includes] == ["local:app/order.hpp"]
    assert [(f.name, f.kind, f.has_body) for f in symbols.functions] == [
        ("total", "method", False), ("total", "method", True), ("Order.Total", "test", True)]
    assert symbols.namespaces == ["app"]
    for comment in ('# ["local:app/order.hpp"]',
                    '# [("total", "method", False), ("total", "method", True), ("Order.Total", "test", True)]',
                    '# ["app"]'):
        assert comment in block, comment


def test_api_index_resolves_as_documented(tmp_path):
    index = _line(API, "`headrace.cpp_projects` holds the C++ project model and index.")
    for phrase in (
            "`targets(include, importer)` gives the scanned file (or the `.inc` file of `inc_files`) an include of "
            "the importer resolves to, as a list of at most one (the include as the scan entry records it, `local:x` or `system:x`, or as it is written, "
            "`\"x\"` or `<x>`)",
            "`is_external(include, importer=\"\")` says whether an include is external: it resolves to no scanned "
            "file, or to a vendored one (section 2 of CONFIG.md)",
            "`is_test(path)` whether a file is test code, by its path or by the content its scan entry records",
            "`pair_of(path)` gives the header of a source or the source of a header",
            "`sees(a, b)` holds for every two files and `implicit_targets(importer)` is empty: a file reaches others "
            "through its includes alone",
            "`parse_include(include)` gives `(kind, path)` and `include_text(include)` the include as it is written",
            "`CPP_STANDARD_HEADERS` holds the standard header names, which stay external whatever the project holds",
            "`exclusive_include_pairs(project_map, targets)` gives the file edges whose includes in both directions "
            "lie under exclusive `#if` stacks, which form no cycle"):
        assert phrase in index, phrase
    from headrace.cpp_projects import (CPP_STANDARD_HEADERS, CppProjectIndex, include_text, parse_include,
                                     project_cpp_projects)
    root = _write(tmp_path, dict(PROJECT, **{"include/time.h": "", "third_party/z/z.h": "",
                                             "src/order_test.cpp": "TEST(A, B) {}\n"}))
    project_map = Headrace(str(root)).project_map
    ix = CppProjectIndex(project_map["cpp_projects"], project_map["files"], project_map["imports"])
    assert ix.targets("local:app/order.hpp", "src/order.cpp") == ["include/app/order.hpp"]
    assert ix.targets('"app/order.hpp"', "src/order.cpp") == ix.targets("<app/order.hpp>", "src/order.cpp")
    assert ix.targets("system:time.h", "src/order.cpp") == [] and "time.h" in CPP_STANDARD_HEADERS
    assert ix.is_external("system:time.h", "src/order.cpp") and not ix.is_external("local:app/order.hpp", "src/order.cpp")
    assert ix.is_external("local:third_party/z/z.h", "src/order.cpp") and ix.targets("local:third_party/z/z.h", "src/order.cpp")
    assert ix.is_test("src/order_test.cpp") and not ix.is_test("src/order.cpp")
    assert ix.is_vendored("third_party/z/z.h") and ix.is_vendored("lib/sqlite_amalgamated.h")
    assert not ix.is_vendored("src/third_party/z.h")
    assert ix.pair_of("src/order.cpp") == "include/app/order.hpp" and ix.pair_of("include/app/order.hpp") == "src/order.cpp"
    assert ix.sees("src/order.cpp", "include/time.h") and ix.implicit_targets("src/order.cpp") == []
    assert parse_include("system:vector") == ("system", "vector") and include_text("local:a.h") == '"a.h"'
    assert project_cpp_projects({"files": project_map["files"]}, root) == project_map["cpp_projects"]


def test_api_roots_follow_the_database_roots_with_the_conventional_ones(tmp_path):
    """[F1] a file with database roots of its own looks up includes under them, then under the conventional roots that
    exist (Addendum 6 item 6), then the CMake-directory roots for a quoted include"""
    index = _line(API, "`headrace.cpp_projects` holds the C++ project model and index.")
    assert ("`roots(importer, kind)` gives the roots an include of the importer is looked up under, in order: the "
            "importer's own database roots followed by the conventional roots that exist, when the model gives it "
            "roots of its own, and the include roots otherwise;") in index
    assert "with the CMake-directory roots after them for a quoted include (`kind` `local`)" in index
    project_map = Headrace(str(_database_project(tmp_path))).project_map
    from headrace.cpp_projects import CppProjectIndex
    ix = CppProjectIndex(project_map["cpp_projects"], project_map["files"], project_map["imports"])
    assert ix.roots("src/order.cpp", "system") == ["include", "src", "."]
    assert ix.roots("src/order.cpp", "local") == ["include", "src", ".", "tools/gen"]
    assert ix.roots("modules/net/socket.cpp", "local") == ["include", "modules/net", "src", ".", "tools/gen"]


# ---------- docs/API.md: notes, the scan scope, templates, tree-sitter ----------

def test_api_check_naming_and_refactoring_name_cpp(tmp_path):
    assert ("get no naming violations, as from `check_file`; a name in it too heavy to walk is the one `parse_error` "
            "`check_file` gives (docs/GUIDE.md, \"Parse error\"). A generated C++ file (section 3 of CONFIG.md) gets none "
            "either.") in _line(API, "- `check_naming(")
    guard = Headrace(str(_write(tmp_path, {"CMakeLists.txt": "", "src/a.cpp": "int f() { return 1; }\n"})))
    assert guard.check_naming("// DO NOT EDIT\nint BadFunc() { return 1; }\n", "src/c.cpp") == []
    assert guard.check_naming("int BadFunc() { return 1; }\n", "src/c.cpp")
    assert ("C++ files are covered in the same way, and every C++ function is a leaf: a lambda, a local class, or a "
            "Catch2 or doctest section counts toward the function that holds it.") in _line(
        API, "| `suggest_refactoring() -> List[Dict]` |")
    assert ("or when tree-sitter could not read some functions of a Go, Java, Kotlin, Rust, PHP, C#, or Swift file "
            "(the functions in or after the part it could not read; see \"function length for Kotlin\" below), or some functions of "
            "a C++ or JS/TS file") in API  # JS/TS since ruling D11.2 of the designer's round


def test_api_cpp_functions_are_leaves_measured_from_their_name(tmp_path):
    for phrase in (
            "For C++ with the `tree-sitter` extra, every function the C++ rules recognize that has a body has a line "
            "count on the same terms, from the line of its name to the end of its body (a test from the line of its "
            "head, such as `TEST(Suite, Name)`), lambdas, local classes, and Catch2 or doctest sections counting "
            "toward the function that holds them; declarations without a body have none, and the functions of a "
            "generated C++ file keep 0 as well.",
            "Every C++ function is a leaf as well, since lambdas, local classes, and sections count toward the "
            "function that holds them."):
        assert phrase in _line(API, "In `function_lines`, 0 means the line count is unknown"), phrase
    pytest.importorskip("tree_sitter_cpp", reason="needs the tree-sitter extra (tree-sitter-cpp)")
    if not _measures_cpp():
        pytest.skip("needs the tree-sitter extra (tree-sitter-cpp) in the worker process")
    code = ("int run() {\n  auto f = [](int a) {\n    return a;\n  };\n  struct Local {\n    int m() { return 1; }\n"
            "  };\n  return f(1);\n}\nTEST(Order, Total) {\n  SECTION(\"a\") {\n  }\n}\nint declared();\n")
    root = _write(tmp_path, {"CMakeLists.txt": "", "src/b.cpp": code, "src/c.pb.cc": "int gen() {\n  return 1;\n}\n"})
    guard = Headrace(str(root))
    entries = {e["path"]: e for e in guard.project_map["files"]}
    assert entries["src/b.cpp"]["function_lines"] == {"run": 9, "Order.Total": 4}
    assert entries["src/b.cpp"]["functions"] == ["run", "Order.Total", "declared"]
    assert entries["src/b.cpp"]["nested_functions"] == {} and entries["src/c.pb.cc"]["function_lines"] == {"gen": 0}
    suggestions = [s for s in Headrace(str(_write(tmp_path / "long", {
        "CMakeLists.txt": "", "src/long.cpp": "int big() {\n" + "  int x = 1;\n" * 60 + "  return 0;\n}\n"})))
        .suggest_refactoring() if s["type"] == "large_function"]
    assert [(s["function_kind"], s["nested_functions"]) for s in suggestions] == [("leaf", 0)]


def test_api_skipped_checks_quote_the_cpp_sentences(tmp_path):
    block = _section(API, "### CheckResult")
    assert (f"- `{OUTSIDE_NOTE}`: the file is a C++ source or module unit (a `.cpp`, `.cc`, `.cxx`, `.c++`, `.cp`, "
            "`.cppm`, or `.ixx` file) or a C++ header with an extension of its own (`.hpp`, `.hh`, `.hxx`, or `.h++`) "
            "of a project whose language is not `cpp`, so no check ran, on the same terms as the Go sentence above; a "
            "`.h` file lists the `.h` sentence below and a part (`.ipp`, `.inl`, `.tpp`, or `.tcc`) the part sentence "
            "after it; "
            "the file is checked once the project language is `cpp`;") in block
    items = [line for line in block.splitlines() if line.startswith(("- \"", "- `"))]
    assert items[9].startswith(f"- `{OUTSIDE_NOTE}`")
    assert ("Likewise, a C++ file of a project whose language is not `cpp` lists the tenth, unless it is a `.h` file "
            "or a part.") in block
    from headrace import tree_sitter_parser as ts
    install = CPP_SKIPS[ts.NOT_INSTALLED]
    assert (f"- `{install}`: a C++ file with functions that have a body, on the same terms as the Go sentences; the "
            "other seven Go sentences have a C++ form as well, with `C++` in place of `Go`: ") in block
    for reason in (ts.TOO_LARGE, ts.TIMED_OUT, ts.OVER_MEMORY, ts.ANSWER_TOO_LARGE, ts.WORKER_FAILED, ts.GRAMMAR_MISSING,
                   ts.WORKER_DISABLED):  # answer_too_large: line K8 L1
        assert f"\"{CPP_SKIPS[reason]}\"" in block, reason
    unreadable = CPP_SKIPS[ts.UNREADABLE].replace("{count} functions", "N functions")
    assert (f"- \"{unreadable}\": a C++ file with syntax the grammar of the extra does not read, such as a macro it "
            "takes for code: N is the number of its functions tree-sitter could not read, which are checked without "
            "a length, while the other functions are measured, and the scan entry carries the same warning as for "
            "Kotlin;") in block
    assert len(CPP_SKIPS) == 9  # answer_too_large since line K8 L1
    # the notes are real
    python = _write(tmp_path, {"pyproject.toml": "", "a.py": "x = 1\n", "x.cpp": "int f() { return 1; }\n",
                               "x.hpp": "", "x.h": "", "x.ipp": "", "x.ixx": ""})
    guard = Headrace(str(python))
    note = CPP_FILE_OUTSIDE_CPP_PROJECT.format(language="python")
    assert [guard.check_file(f).skipped_checks for f in ("x.cpp", "x.hpp", "x.ixx", "x.h", "x.ipp")] == [
        [note], [note], [note], ["all checks (a .h file is checked as C++ only in a C++ project)"],
        ["all checks (a .ipp file is checked as C++ only in a C++ project)"]]
    code = ("class Logger {\n public:\n  void now() MyNoexcept {\n    int x = 1;\n  }\n  void fine() {\n"
            "    int y = 2;\n  }\n};\n")
    guard = Headrace(str(_write(tmp_path / "cpp", {"CMakeLists.txt": "", "src/a.cpp": code})))
    if _measures_cpp():
        # The duplicate body check's note follows the function length note (CONFIG section 5)
        # (the note of the checks not made for C++ comes last, ruling Q10 (a); methods per class, off by default, says
        # so after the size step's notes: class-methods-check)
        assert guard.check_file("src/a.cpp").skipped_checks[-4:] == [
            "function length for C++ (tree-sitter could not read 1 function of this file)",
            "methods per class: off by default for this language (set size.max_class_methods)",
            "duplicate bodies for C++ (tree-sitter could not read 1 function of this file)",
            "unused imports: not made for this language"]
        assert guard.project_map["files"][0]["function_lines"] == {"now": 0, "fine": 3}
    else:
        assert install in guard.check_file("src/a.cpp").skipped_checks


def test_api_generated_cpp_files_list_the_three_sentences(tmp_path):
    block = _section(API, "### CheckResult")
    assert ("a generated C++ file lists the same three sentences, one whose name ends in `.pb.h`, `.pb.cc`, "
            "`.grpc.pb.h`, `.grpc.pb.cc`, `.generated.h`, `.generated.cpp`, `.tab.cc`, or another suffix of a "
            "generator, an amalgamation, or one with a generated-code comment, such as `DO NOT EDIT` or "
            "`Generated by`, in its first 20 lines (see section 3 of CONFIG.md), and it takes no part in duplicate "
            "detection either;") in block
    root = _write(tmp_path, {"CMakeLists.txt": "", "src/a.pb.cc": "int BadFunc() { return 1; }\n",
                             "src/b.cpp": "// DO NOT EDIT\nint BadFunc() { return 1; }\n",
                             "single_include/x/x.hpp": "int BadFunc() { return 1; }\n",
                             "src/c.cpp": "int BadFunc() { return 1; }\n"})
    guard = Headrace(str(root))
    three = ["naming (generated file)", "function length (generated file)", "test file check (generated file)"]
    for path in ("src/a.pb.cc", "src/b.cpp", "single_include/x/x.hpp"):
        notes = guard.check_file(path).skipped_checks
        assert [n for n in notes if n in three] == three, path
        assert not [v for v in guard.check_file(path).violations if v.type == "duplication"], path
    assert [v.type for v in guard.check_file("src/c.cpp").violations if v.type == "duplication"] == []


def test_api_scan_scope_names_the_cpp_build_trees(tmp_path):
    assert ("The build trees and dependencies of C++ projects are skipped at any depth with or without `root` as well: "
            "a directory that holds a `CMakeCache.txt`, `_deps`, `vcpkg_installed`, and the directories named "
            "`cmake-build-*` by their name, and `x64`, `x86`, `Debug`, `Release`, and `obj` next to a `*.vcxproj`, "
            "unless the directory holds a `*.vcxproj` of its own.") in API
    root = _write(tmp_path, {"a/out/CMakeCache.txt": "", "a/App.vcxproj": "", "a/x64/x.cpp": "",
                             "b/Release/Lib.vcxproj": "", "c/Release/x.cpp": ""})
    for parent, name, skipped in (("a", "out", True), ("a", "_deps", True), ("a", "vcpkg_installed", True),
                                  ("a", "cmake-build-debug", True), ("a", "x64", True), ("a", "Debug", True),
                                  ("b", "Release", False), ("c", "Release", False)):
        assert should_skip_dir(str(root / parent), name, root=str(root), gitignore=None) is skipped, (parent, name)
        assert should_skip_dir(str(root / parent), name, gitignore=None) is skipped, (parent, name)


def test_api_template_and_tree_sitter_names():
    template = next(t for t in RuleUI.TEMPLATES if t.name == "cpp_standard")
    assert (f"The template `cpp_standard` (\"{template.description}\") reads the C++ naming defaults on the same "
            "terms.") in API
    assert template.naming_language == "cpp" and template.config == {}
    ts_section = _section(API, "### Tree-sitter")
    assert ("For a C++ file, `declared` holds the functions with a body as `cpp_symbols.measured_functions` keys "
            "them, a test by the macro of its head and its line (`(\"TEST\", 12)`; a second or later head on the same "
            "line by the name the pre-parse gives it, `cpp_symbols.later_head_name`, such as `(\"_T01\", 12)`), and "
            "the scanner records a test's "
            "length under its name (`Suite.Name`).") in ts_section
    assert ("The C++ grammar comes from `tree-sitter-cpp`, which the `tree-sitter` extra requires in version "
            "0.23.4 or newer, below 0.24; before tree-sitter parses a C++ file, the export, specifier, "
            "calling-convention, and "
            "tail macro words (such as `FMT_API`, `WINAPI`, `ABSL_LOCKS_EXCLUDED(mu_)` after a parameter list, and "
            "SAL annotations such as `_In_`) are blanked and the "
            "arguments of the test heads are turned into spaces, every byte offset kept, so the grammar reads such "
            "declarations and tests as functions.") in ts_section
    assert '"tree-sitter-cpp>=0.23.4,<0.24",' in PYPROJECT
    assert ("For a Go, Java, Kotlin, Rust, PHP, C#, or Swift file, when some declarations match no tree-sitter record because "
            "the grammar could not read the part of the file that holds them") in ts_section
    assert ("The skipped-check notes of C++ files are `core.FUNCTION_LENGTH_SKIPS[\"C++\"]`, by reason, "
            "`UNREADABLE` included, and C++ declarations that match no tree-sitter record count as unread in the "
            "same way.") in ts_section
    from headrace.cpp_symbols import blank_macro_words, cpp_symbols, measured_functions, rewrite_test_heads
    assert measured_functions(cpp_symbols("TEST(Order, Total) {\n}\nint f() { return 1; }\n").functions) == [
        ("TEST", 1, "Order.Total"), ("f", 3, "f")]
    source = b"FMT_API int f(_In_ int x);\nBOOL WINAPI g();\n"
    blanked = blank_macro_words(source)
    assert len(blanked) == len(source) and b"FMT_API" not in blanked and b"WINAPI" not in blanked
    assert b"_In_" not in blanked and b"BOOL" in blanked
    tail = b"int f() const ABSL_LOCKS_EXCLUDED(mu_) {\n}\n"
    assert blank_macro_words(tail) == b"int f() const " + b" " * 24 + b" {\n}\n"
    assert [key for key, _, _ in measured_functions(cpp_symbols("TEST(A, x) {} TEST(A, y) {}\n").functions)] == [
        "TEST", "_T01"]
    test = b'TEST_CASE("a b", "[tag]") {\n}\n'
    assert rewrite_test_heads(test) == b"TEST_CASE(" + b" " * 14 + b") {\n}\n"
