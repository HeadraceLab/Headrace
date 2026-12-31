"""docs/API.md, docs/CHANGELOG.md, docs/TESTING.md and docs/CONTRIBUTING.md describe the C++ support the way the code
behaves.

- docs/API.md: the C++ scan entry (`namespace`, `include_kinds`, `gated_functions`, `is_header`, `part_of`,
  `test_macros`, `vendored`), `cpp_projects` in the scan results (`include_roots`, `cmake_roots`, `databases`,
  `files`), the recognizer and the project index (`CppProjectIndex` and its names, `project_cpp_projects`), the C++
  skipped-check sentences (the outside-project note and the nine `core.FUNCTION_LENGTH_SKIPS["C++"]` sentences,
  quoted as the source holds them), the generated-file and naming notes, the scan scope, the `cpp_standard` template
  and the tree-sitter names (`tree-sitter-cpp` and its floor);
- docs/CHANGELOG.md: the [Unreleased] section has one Added entry per C++ check and the Changed entries of the
  milestone (the detection order, the Swift marker, the scan entries and the cache formats, the extra's floor, custom
  patterns, the naming keys, `init`, the generic tree-sitter path);
- docs/TESTING.md names the C++ timing tests, and docs/CONTRIBUTING.md the C++ modules of the checklist.

Each statement is pinned literally, together with a wrong variant where one is likely, and the behavior it states is
run on a fixture. The statements marked [F1] describe the follow-up pass F1, merged on the integration branch.

The project model, the notes, and the CHANGELOG are pinned in the parts split out of this file,
tests/test_cpp_api_docs_model.py, tests/test_cpp_api_docs_changelog.py and tests/test_cpp_api_docs_changelog_checks.py;
their shared header is tests/_cpp_api_docs.py.
"""
import json
import re

import headrace.cpp_projects
from headrace import Headrace
from _cpp_api_docs import (API, CONTRIBUTING, ORDER, PROJECT, ROOT, TESTING, _measures_cpp, _section, _unreleased,
                           _write)


def _line(text, start):
    """The line (a list item, a table row or a paragraph) that starts with the given text"""
    found = [line for line in text.splitlines() if line.startswith(start)]
    assert len(found) == 1, (start, len(found))
    return found[0]


def _entry(kind, start):
    return _line(_unreleased(kind), start)


# ---------- docs/API.md: the scan entry ----------

def test_api_example_entry_is_the_scan_of_its_file(tmp_path):
    """The C++ example entry is the entry a scan gives src/order.cpp of the fixture, field by field (the line counts
    with tree-sitter, 0 without)"""
    start = API.index('{"path": "src/order.cpp", "language": "cpp"')
    example = API[start:API.index(",   # C++ entries also record", start)]
    documented = json.loads(example)
    entry = next(e for e in Headrace(str(_write(tmp_path, PROJECT))).project_map["files"] if e["path"] == "src/order.cpp")
    lengths = documented.pop("function_lines")
    assert {key: entry[key] for key in documented} == documented
    assert entry["function_lines"] == (lengths if _measures_cpp() else {name: 0 for name in lengths})
    assert "gated_types" not in entry  # present only for a file with such a type
    assert ("# C++ entries also record constants, namespace, exported_types, exported_functions, include_kinds, "
            "generated, is_header, part_of, test_macros, and vendored, and, when the file has one, gated_types and "
            "gated_functions") in API


CPP_ENTRY_PHRASES = (
    "In a C++ project it covers the C++ files as well (the sources, headers, parts, and module units "
    "docs/GUIDE.md lists), and `language` records `cpp` for them.",
    "C++ entries record `namespace` (the first namespace path the file opens, such as `app` or `a::b`, or the "
    "name of its `export module` declaration when it opens none; empty for a file in the global namespace)",
    "`constants` (the `constexpr` and `const` variables at namespace scope by their name, the `static` ones of "
    "a class as `Class.Name`, the enumerators as `Enum.Name`, and the macros a `#define` names)",
    "`exported_types` (the types that take part in duplicate detection, section 5 of CONFIG.md, each as "
    "`[qualified name, linkage]`, a class template with its parameter count, such as `ns::Box<2>`)",
    "`exported_functions` (the free functions and out-of-line methods with a body that take part in duplicate "
    "detection, each as `[qualified name, parameter count, linkage]`, with the linkage `external`, or `C` for "
    "an `extern \"C\"` function, which is named without its namespace)",
    "`gated_types` and `gated_functions` (present only for a file with such a record: each record of "
    "`exported_types` or `exported_functions` that lies inside `#if` blocks, as "
    "`[name, line, [[if_line, branch, condition], ...]]` and "
    "`[name, parameter count, line, [[if_line, branch, condition], ...]]`",
    "the condition `defined(X)` for `#ifdef X`, `!defined(X)` for `#ifndef X`, and as written for `#if`, "
    "whitespace collapsed; an `#elif` holds the negation of each earlier condition of its `#if` followed by its "
    "own, joined with `&&` (`!(A) && B` for `#elif B` after `#if A`, an own condition with `||` in "
    "parentheses), and its own condition alone when more than eight conditions come before it in its chain; "
    "an `#else` holds the negation of the `#if`, `!defined(X)` after `#ifdef X` and `!(A)` after "
    "`#if A`, and `!(A) && !(B)` after `#if A` and `#elif B`)",
    "`include_kinds` (for each include of `imports`, in the same order, `[kind, line, [[if_line, branch, "
    "condition], ...]]` with the kind `local` or `system`)",
    "`is_header` (whether the file is a header by its extension)",
    "`part_of` (for a part, a `.ipp`, `.inl`, `.tpp`, or `.tcc` file or one whose stem ends in `-inl`, the stem "
    "it belongs to, `foo` for `foo-inl.h` and for `foo.ipp`; empty for any other file)",
    "`test_macros` (the number of test heads the file holds, such as `TEST(Suite, Name)` and "
    "`TEST_CASE(\"name\")`)",
    "`vendored` (whether the file lies in a vendored directory or is an amalgamation, section 2 of CONFIG.md)",
    "`functions` lists every function kind but sections, a constructor by its class name, a destructor as "
    "`~Name`, an operator as `operator==` and the like, and a test as `Suite.Name` or by its name",
    "`top_level_functions` lists the free functions, and `classes` lists every type, aliases and concepts "
    "included",
    "C++ imports are the `#include` lines as `local:x` for `#include \"x\"` and `system:x` for "
    "`#include <x>`.")


CPP_ENTRY_PROJECT = {
    "CMakeLists.txt": "",
    "src/box.cpp": ("#define LIMIT 3\nnamespace a::b {\ntemplate <int N> class Box {};\nconstexpr int kSize = 2;\n"
                    "struct S { static const int kMax = 1; };\nextern \"C\" int c_api(int x) { return x; }\n"
                    "#if !defined(_WIN32)\nint posix_only() { return 1; }\n#else\nint posix_only() { return 2; }\n"
                    "#endif\nclass Widget { public: ~Widget(); bool operator==(const Widget&) const; };\n"
                    "Widget::~Widget() {}\n}\n"),
    "src/box-inl.h": "inline int f() { return 1; }\n",
    "src/box.ipp": "inline int g() { return 1; }\n",
    "tests/box_test.cpp": "TEST(Box, Size) {}\nTEST_CASE(\"box grows\") {\n  SECTION(\"twice\") {}\n}\n",
    "third_party/z/z.cc": "int z() { return 0; }\n",
    "src/mod.cppm": "export module shop.core;\nint f();\n",
    "src/helper.cpp": "#include <gtest/gtest.h>\nint helper_fn() { return 1; }\nclass Fixture {};\n"}


def test_api_describes_the_cpp_entry_fields(tmp_path):
    paragraph = _line(API, "The scan covers the Python and JS/TS files of every project")
    for phrase in CPP_ENTRY_PHRASES:
        assert phrase in paragraph, phrase
    from headrace.cpp_symbols import cpp_symbols
    root = _write(tmp_path, CPP_ENTRY_PROJECT)
    entries = {e["path"]: e for e in Headrace(str(root)).project_map["files"]}
    box = entries["src/box.cpp"]
    assert box["namespace"] == "a::b" and entries["src/mod.cppm"]["namespace"] == "shop.core"
    assert box["constants"] == ["LIMIT", "kSize", "S.kMax"]
    assert ["a::b::Box<1>", "external"] in box["exported_types"]
    assert ["c_api", 1, "C"] in box["exported_functions"] and ["a::b::posix_only", 0, "external"] in box["exported_functions"]
    assert [frame for _, _, _, frames in box["gated_functions"] for frame in frames] == [
        [7, 0, "!defined(_WIN32)"], [7, 1, "defined(_WIN32)"]]
    assert [f.gates for f in cpp_symbols("#if A\nint a() {}\n#elif B\nint b() {}\n#else\nint c() {}\n#endif\n"
                                         "#if A\nint d() {}\n#else\nint e() {}\n#endif\n").functions] == [
        ((1, 0, "A"),), ((1, 1, "!(A) && B"),), ((1, 2, "!(A) && !(B)"),), ((8, 0, "A"),), ((8, 1, "!(A)"),)]
    assert "~Widget" in box["functions"] and "operator==" in box["functions"]
    assert box["is_header"] is False and entries["src/box-inl.h"]["is_header"] is True
    assert (entries["src/box-inl.h"]["part_of"], entries["src/box.ipp"]["part_of"], box["part_of"]) == ("box", "box", "")
    assert entries["tests/box_test.cpp"]["test_macros"] == 2
    assert entries["tests/box_test.cpp"]["functions"] == ["Box.Size", "box grows"]
    assert entries["third_party/z/z.cc"]["vendored"] is True and box["vendored"] is False
    assert (entries["src/helper.cpp"]["exported_types"], entries["src/helper.cpp"]["exported_functions"]) == ([], [])
    assert "the records of a file that is test code by its content (a test head, or an include of a test framework) " \
           "are left out of `exported_types` and `exported_functions`" in paragraph
    assert [t.kind for t in cpp_symbols("template <class T> concept C = true;\nusing A = int;\n").types] == [
        "concept", "typealias"]
    # the #ifdef form, the include kinds, and the imports in the same order
    order = cpp_symbols(ORDER)
    assert [(i.path, i.kind, i.line) for i in order.includes] == [
        ("local:app/order.hpp", "local", 1), ("system:vector", "system", 2), ("system:windows.h", "system", 4)]
    # wrong variants
    assert "`exported_types` (the top-level types that are candidates for duplicate detection, each as " \
           "`[qualified name" not in API


# ---------- docs/TESTING.md and docs/CONTRIBUTING.md ----------

CPP_TIMING = (
    "The C++ timing tests take the fastest of 5 runs and compare four times the input at a ratio of at most 8 (with "
    "the baseline counted as at least 100 milliseconds), with no absolute bound: "
    "`tests/test_cpp_masking.py::test_cpp_masking_is_linear` (64K with 256K: raw strings, digit separators, continued "
    "comments, `#if 0` groups, long directives, and includes), `tests/test_cpp_symbols.py::test_recognizer_is_linear` "
    "(32K with 128K: unclosed brackets and template lists, runs of attributes and macro words, deep nesting, "
    "directives inside a head, `#if` restores, and macro lines and heads before an `#if`), "
    "`test_cpp_gates_exclusive_is_linear` in that file (32K with "
    "128K of `#if` stacks: outer parentheses, many frames, and long chains of atoms) and "
    "`test_qualifier_chains_are_linear` there (128K with 512K: out-of-line qualifier chains of a function and a "
    "constant), `tests/test_cpp_pre_parse.py::test_the_rewrites_are_linear`, "
    "the ten linear tests of the project model and its resolution in `tests/test_cpp_projects_linear.py` (the "
    "database reader on thousands of entries, thousands of include flags, and long command lines, a root per "
    "directory with thousands of includes, one base name in thousands of directories, a thousand `../` segments, the "
    "header and source pairs, the model over thousands of files, and the cycle rule over thousands of gated parts), "
    "the five linear tests of `tests/test_cpp_projects_robustness.py` (one long command-line token, plain, quoted, "
    "escaped, and unclosed, deep `-I` paths, includes resolved through many roots, plain, missing, and written with "
    "`./`, database roots of each file beside many CMake directory roots, and many includes of one gated pair), "
    "`tests/test_cpp_naming.py::test_the_inference_is_linear`, `tests/test_cpp_test_coverage.py::test_pair_of_is_linear`, "
    "`tests/test_cpp_duplication.py::test_a_large_group_of_one_key_is_checked_in_linear_time` and "
    "`test_thousands_of_if_alternatives_are_linear` in that file, "
    "`tests/test_cpp_patterns.py::test_dangerous_calls_take_linear_time` and "
    "`test_an_own_definition_set_of_thousands_of_names_is_linear` in that file, and, with tree-sitter, "
    "`tests/test_cpp_sizes.py::test_a_file_of_thousands_of_functions_is_measured_in_linear_time`; "
    "`test_a_deep_frame_stack_with_if_else_restores_takes_memory_linear_in_its_size`, "
    "`test_deep_braces_and_deep_ifs_take_memory_linear_in_their_depth`, and "
    "`test_deep_type_and_namespace_nesting_takes_memory_linear_in_its_depth` in `tests/test_cpp_symbols.py` compare "
    "the memory peak (`tracemalloc`) of four times the depth at a ratio of at most 8, and "
    "`tests/test_cpp_projects.py::test_a_small_database_is_read_without_a_buffer_of_the_cap` bounds the memory peak "
    "of reading a small database at 1 MB, and `test_a_database_just_over_the_cap_is_refused_without_a_buffer` there "
    "that of refusing a sparse database one byte over the cap; and "
    "`tests/test_cpp_masking.py::test_a_one_megabyte_directive_line_is_masked`, "
    "`tests/test_cpp_detection.py::test_the_marker_walk_stops_early_and_is_bounded` and "
    "`test_a_large_solution_is_read_bounded` in that file, and "
    "`tests/test_cpp_projects_linear.py::test_a_database_above_the_cap_is_refused_without_reading_it` bound their run "
    "at 2 seconds.")


def _source(name):
    return (ROOT / "tests" / name).read_text(encoding="utf-8")


def test_testing_names_the_cpp_timing_tests():
    paragraph = _line(TESTING, "The timing tests (")
    assert CPP_TIMING in paragraph
    assert paragraph.index(CPP_TIMING) > paragraph.index("The Swift timing tests of the module model")
    ratio = "< 8 * max(small, 0.1)"
    floor = "small = max("
    for name, tests, form in (
            ("test_cpp_masking.py", ("test_cpp_masking_is_linear",), ratio),
            ("test_cpp_symbols.py", ("test_recognizer_is_linear", "test_cpp_gates_exclusive_is_linear",
                                     "test_qualifier_chains_are_linear",
                                     "test_deep_type_and_namespace_nesting_takes_memory_linear_in_its_depth"), ratio),
            ("test_cpp_pre_parse.py", ("test_the_rewrites_are_linear",), ratio),
            ("test_cpp_naming.py", ("test_the_inference_is_linear",), ratio),
            ("test_cpp_test_coverage.py", ("test_pair_of_is_linear",), ratio),
            ("test_cpp_sizes.py", ("test_a_file_of_thousands_of_functions_is_measured_in_linear_time",), ratio),
            ("test_cpp_duplication.py", ("test_a_large_group_of_one_key_is_checked_in_linear_time",
                                         "test_thousands_of_if_alternatives_are_linear"), floor),
            ("test_cpp_patterns.py", ("test_dangerous_calls_take_linear_time",
                                      "test_an_own_definition_set_of_thousands_of_names_is_linear"), floor)):
        text = _source(name)
        assert form in text and "from _timing import" in text and "8 * " in text, name
        for test in tests:
            assert f"def {test}(" in text, test
    masking, symbols = _source("test_cpp_masking.py"), _source("test_cpp_symbols.py")
    assert "LARGE[kind](1 << 16)), _best(_mask, LARGE[kind](1 << 18))" in masking
    # cpp_symbols read through _read, a refusal as too heavy to walk taken as the end of the read (repair line R-E)
    assert "LARGE[kind](1 << 15)), _best(_read, LARGE[kind](1 << 17))" in symbols
    assert "_peak(shape(500)), _peak(shape(2000))" in symbols and "_peak(shape(1000)), _peak(shape(4000))" in symbols
    linear = _source("test_cpp_projects_linear.py")
    tests = re.findall(r"^def (test_\w+)", linear, re.M)
    assert len(tests) == 11 and "test_a_database_above_the_cap_is_refused_without_reading_it" in tests
    assert "large < 8 * max(small, 0.1)" in linear and "from _timing import" in linear
    assert "time.perf_counter() - started < 2" in linear
    robustness = _source("test_cpp_projects_robustness.py")
    assert len(re.findall(r"^def (test_\w+)", robustness, re.M)) == 5
    assert "large < 8 * max(small, 0.1)" in robustness and "from _timing import" in robustness
    assert "small, large = run(1 << 15), run(1 << 17)" in symbols
    assert "QUALIFIER_CHAINS[kind](1 << 17)), _best(_read, QUALIFIER_CHAINS[kind](1 << 19))" in symbols
    projects = _source("test_cpp_projects.py")
    assert "def test_a_small_database_is_read_without_a_buffer_of_the_cap(" in projects
    assert "def test_a_database_just_over_the_cap_is_refused_without_a_buffer(" in projects
    assert "assert peak < 1 << 20" in projects
    detection = _source("test_cpp_detection.py")
    assert detection.count("time.perf_counter() - start < 2.0") == 3
    assert "assert time.perf_counter() - start < 2.0" in masking


def test_contributing_names_the_cpp_modules():
    section = _section(CONTRIBUTING, "## Adding or changing language support")
    for phrase in (
            "C++ adds `CPP_SOURCE_SUFFIXES`, `CPP_HEADER_SUFFIXES`, `CPP_PART_SUFFIXES`, and `CPP_MODULE_SUFFIXES`, "
            "joined in `CPP_SUFFIXES`, and `note_suffixes()` leaves the extensions other languages share (`.h` and "
            "the parts) out of the note of files in other projects",
            "`cpp_symbols.py` imports only `source_masking.py` and the glob matchers of `globs.py` as well (and the "
            "table of languages, through `cpp_files.py`, and `budgets.py`, through `cpp_walk_state.py`, for the weight "
            "of the qualified names it builds, through `cpp_gates.py` and `cpp_walk_directives.py`, for the depth "
            "of `#if` nesting, and through `cpp_walk_types.py`, for the segments of a qualified name), and `cpp_projects.py` imports `gitignore.py`, "
            "`languages.py`, `log.py`, `project_paths.py`, `project_place.py`, `repository_files.py`, and "
            "`source_walk.py` at module "
            "level, each per family outside its own modules",
            "a language whose build files mark other languages' projects too (Make and Bazel for C++) gets a second "
            "entry at the end of `DETECTION_ORDER`, and a language whose build trees have no fixed name is skipped by "
            "a marker file inside them or a name pattern (`SKIP_DIR_MARKERS_ANYWHERE` for `CMakeCache.txt`, "
            "`SKIP_DIR_GLOBS_ANYWHERE` for `cmake-build-*`), with `CPP_OUTPUT_DIRS` for the Visual C++ output",
            "A language whose files need rewriting before tree-sitter reads them registers a rewrite in "
            "`tree_sitter_parser._PRE_PARSE` that keeps every byte offset, as C++ does for its macro words and test "
            "heads",
            "the C++ include resolution in `cpp_projects.py`",
            "split into `tests/test_<language>_docs_*.py` parts by document when it holds the statements of more than "
            "one document",
            "`tests/test_cpp_api_docs.py` and its parts `tests/test_cpp_api_docs_*.py` pin the C++ statements of "
            "docs/API.md, the CHANGELOG, docs/TESTING.md, and this file"):
        assert phrase in section, phrase
    from headrace import languages, source_walk, tree_sitter_parser
    assert languages.note_suffixes("cpp") == set(languages.CPP_SUFFIXES) - {".h", ".ipp", ".inl", ".tpp", ".tcc"}
    assert source_walk.SKIP_DIR_MARKERS_ANYWHERE == ("CMakeCache.txt", "packrat.lock")  # packrat.lock: item 25
    assert source_walk.SKIP_DIR_GLOBS_ANYWHERE == ("cmake-build-*",)
    assert set(source_walk.CPP_OUTPUT_DIRS) == {"x64", "x86", "Debug", "Release", "obj"}
    assert set(tree_sitter_parser._PRE_PARSE) == {"cpp"}
    from headrace.utils import DETECTION_ORDER
    assert [language for language, _ in DETECTION_ORDER].count("cpp") == 2 and DETECTION_ORDER[-1][0] == "cpp"
    # The recognizer and the project model were split into smaller modules (size-debt split): outside its own
    # modules, the recognizer's family imports only source_masking (and globs, whose name matcher reads NOLINT lists:
    # line R-D, ruling C8) and the project model's only gitignore (ruling O2),
    # languages, log, project_paths (self-compliance F4) and source_walk (with build_file_patterns, split out of it by
    # stream size-headroom: CONTRIBUTING counts per family); each hub imports every module of its family and what its
    # family imports, but the modules only one member of the family reads: the table of languages, which only
    # cpp_files reads (CPP_TEST_DIRS, which it re-exports; lang-guard-family cluster C9: CONTRIBUTING's "and the table
    # of languages, through `cpp_files.py`"), and globs, which only cpp_declarators reads (the NOLINT name matcher)
    for hub, family, outside, through in (
            ("cpp_symbols", CPP_SYMBOLS_FAMILY, {"source_masking", "language_table", "globs", "budgets"},
             # budgets: the weight of the qualified names (cpp_walk_state) and the row "#if depth" (cpp_gates,
             # cpp_walk_directives; line K16 Qt, N-89)
             {"language_table": {"cpp_files"}, "globs": {"cpp_declarators"},
              "budgets": {"cpp_walk_state", "cpp_gates", "cpp_walk_directives", "cpp_walk_types"}}),
            ("cpp_projects", CPP_PROJECTS_FAMILY,
             {"gitignore", "languages", "log", "project_paths", "project_place", "repository_files", "source_walk",
               "build_file_patterns"}, {})):
        imports = {name: set(re.findall(r"^from \.(\w+) import", (ROOT / "src" / "headrace" / f"{name}.py").read_text(
            encoding="utf-8"), re.M)) for name in (hub,) + family}
        assert set().union(*imports.values()) - set(family) == outside, hub
        assert imports[hub] == (outside - set(through)) | set(family), hub
        assert all({name for name in family if module in imports[name]} == by for module, by in through.items()), hub


# The modules split out of cpp_symbols.py and cpp_projects.py (size-debt split, cluster A)
CPP_SYMBOLS_FAMILY = ("cpp_records", "cpp_gates", "cpp_declarators", "cpp_measure", "cpp_files", "cpp_walk",
                      "cpp_walk_state", "cpp_walk_directives", "cpp_walk_scan", "cpp_walk_types", "cpp_walk_functions",
                      "cpp_walk_heads")
CPP_PROJECTS_FAMILY = ("cpp_commands", "cpp_index", "cpp_cycles")


# ---------- the multi-language milestone (rework R1, review M3): the sub-project keys and the search order ----------

def _subproject_project(tmp_path):
    """A repository without a root build file and two C++ sub-projects, the second with its own database"""
    root = _write(tmp_path, {"engine/CMakeLists.txt": "project(e CXX)\n", "engine/include/e.h": "int e();\n",
                             "engine/src/e.cc": '#include "e.h"\nint e() { return 1; }\n',
                             "tools/meson.build": "project('t', 'cpp')\n", "tools/t.cc": "int t() { return 2; }\n"})
    base = root.resolve()
    (root / "tools" / "build").mkdir()
    (root / "tools" / "build" / "compile_commands.json").write_text(json.dumps([
        {"directory": str(base / "tools"), "file": str(base / "tools" / "t.cc"),
         "arguments": ["c++", "-I" + str(base / "engine" / "include"), "-c", str(base / "tools" / "t.cc")]}]))
    return root


def test_api_names_the_sub_project_databases_roots_and_unchecked_headers(tmp_path):
    paragraph = _line(API, "`cpp_projects` is the project model of the scanned C++ files")
    for phrase in (
            "and the first found is read; when the scanned C++ files have a C++ sub-project root other than the "
            "repository root (the outermost directory on the way up from a file that holds a strong C++ build file, "
            "section 13 of CONFIG.md), the first database found at the same places below each such root is read as "
            "well, the shallowest root first, at most 8 databases and 64 MB in all",
            "`databases` maps each database read to its `entries` (the number of entries read), `roots`, and "
            "`too_large` (true for a database larger than 16 MB, which is not read), and each one read for a "
            "sub-project root also to that `root`",
            "`files` maps each file to which a database gives include directories that differ from the first "
            "database's roots to its own (a file below a sub-project root takes them from that root's database when "
            "it lists the file)",
            '`roots`, present only when a C++ sub-project root other than the repository root exists, lists each such '
            'root as `{"root", "manifest", "kind": "project", "include_roots"}` (the strong build file that makes it '
            "one, and its `include`, `src`, `source`, and `lib` directories that exist followed by the root itself), "
            'sorted by root, followed by the directory of each database read as `{"root", "manifest", "kind": '
            '"database"}`',
            "`unchecked_headers`, present only when the `.h` rule (section 13 of CONFIG.md) left a header out of the "
            "scan, lists those headers, sorted; an include of one still resolves"):
        assert phrase in paragraph, phrase
    assert "`databases` maps the database read to" not in paragraph
    model = headrace.cpp_projects.cpp_project_model(_subproject_project(tmp_path), ["engine/include/e.h",
                                                                                  "engine/src/e.cc", "tools/t.cc"],
                                                  unchecked_headers=["objc/z.h"])
    assert model["roots"] == [
        {"root": "engine", "manifest": "engine/CMakeLists.txt", "kind": "project",
         "include_roots": ["engine/include", "engine/src", "engine"]},
        {"root": "tools", "manifest": "tools/meson.build", "kind": "project", "include_roots": ["tools"]},
        {"root": "tools/build", "manifest": "tools/build/compile_commands.json", "kind": "database"}]
    assert model["databases"]["tools/build/compile_commands.json"]["root"] == "tools"
    assert model["files"] == {"tools/t.cc": ["engine/include"]}
    assert model["unchecked_headers"] == ["objc/z.h"]
    assert headrace.cpp_projects._MAX_DATABASES == 8 and headrace.cpp_projects._MAX_DATABASES_BYTES == 64 << 20


def test_api_gives_the_search_order_of_a_sub_project_file(tmp_path):
    index = _line(API, "`headrace.cpp_projects` holds the C++ project model and index.")
    assert ("`roots(importer, kind)` gives the roots an include of the importer is looked up under, in order: the "
            "importer's own database roots followed by the conventional roots that exist, when the model gives it "
            "roots of its own, and the include roots otherwise; for a file below a C++ sub-project root other than "
            "the repository root, its own database roots (without them, those of the repository root's database), "
            "then that root's `include_roots` from `roots`, then the rest of that list, each once; with the "
            "CMake-directory roots after them for a quoted include (`kind` `local`)") in index
    root = _subproject_project(tmp_path)
    paths = ["engine/include/e.h", "engine/src/e.cc", "tools/t.cc"]
    cpp_index = headrace.cpp_projects.CppProjectIndex(headrace.cpp_projects.cpp_project_model(root, paths),
                                                    [{"path": path} for path in paths])
    assert cpp_index.roots("tools/t.cc", "system") == ["engine/include", "tools", "."]
    assert cpp_index.roots("engine/src/e.cc", "system") == ["engine/include", "engine/src", "engine", "."]
