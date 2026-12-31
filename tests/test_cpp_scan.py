"""C++ scan entries (scanner._extract_cpp, design 2.3, D7): always from cpp_symbols, with or without tree-sitter; the
generic tree-sitter branch is gone (D6), and entries an earlier program cached are parsed again.
"""
from pathlib import Path

import pytest

from headrace import scanning
from headrace.scanner import ProjectScanner

import _cache_tokens

CODE = '''#include "app/widget.h"
#include <vector>
#ifdef _WIN32
#include <windows.h>
#endif
#define MAX_SIZE 10
namespace app {
class Widget {
 public:
  Widget();
  ~Widget();
  bool operator==(const Widget& o) const;
  static constexpr int kMax = 3;
  enum Color { kRed };
};
Widget::Widget() {}
Widget::~Widget() {}
void free_fn(int a, int b) {}
static void hidden() {}
template <typename T, int N> struct Box {};
#ifdef _WIN32
void win_only() {}
#endif
}
extern "C" void c_api(int x) {}
'''


def _entry(tmp_path, rel, code, use_tree_sitter=False):
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code, encoding="utf-8")
    scanner = ProjectScanner(tmp_path, "cpp", gitignore=None)
    scanner._use_tree_sitter = use_tree_sitter and scanner._use_tree_sitter
    return next(entry for entry in scanner.scan()["files"] if entry["path"] == rel)


def test_the_entry(tmp_path):
    entry = _entry(tmp_path, "src/widget.cc", CODE)
    assert entry["functions"] == ["Widget", "~Widget", "operator==", "Widget", "~Widget", "free_fn", "hidden",
                                  "win_only", "c_api"]
    assert entry["top_level_functions"] == ["free_fn", "hidden", "win_only", "c_api"]
    assert entry["classes"] == ["Widget", "Color", "Box"]
    assert entry["constants"] == ["MAX_SIZE", "Widget.kMax", "Color.kRed"]
    assert entry["namespace"] == "app"
    assert entry["include_kinds"] == [["local", 1, []], ["system", 2, []], ["system", 4, [[3, 0, "defined(_WIN32)"]]]]
    assert entry["exported_types"] == [["app::Widget", "external"], ["app::Box<2>", "external"]]
    assert entry["exported_functions"] == [["app::Widget::Widget", 0, "external"], ["app::Widget::~Widget", 0,
                                                                                    "external"],
                                           ["app::free_fn", 2, "external"], ["app::win_only", 0, "external"],
                                           ["c_api", 1, "C"]]
    assert entry["gated_functions"] == [["app::win_only", 0, 22, [[21, 0, "defined(_WIN32)"]]]]
    assert "gated_types" not in entry
    assert (entry["generated"], entry["is_header"], entry["part_of"], entry["test_macros"], entry["vendored"]) == (
        False, False, "", 0, False)
    assert entry["function_lines"] == {"Widget": 0, "~Widget": 0, "free_fn": 0, "hidden": 0, "win_only": 0,
                                       "c_api": 0}


def test_the_imports_carry_their_kind(tmp_path):
    root = tmp_path
    (root / "a.cpp").write_text('#include "b.h"\n#include <vector>\n', encoding="utf-8")
    assert ProjectScanner(root, "cpp", gitignore=None).scan()["imports"]["a.cpp"] == ["local:b.h", "system:vector"]


@pytest.mark.parametrize("rel,is_header,part_of,vendored", [
    ("src/foo.h", True, "", False), ("src/foo-inl.h", True, "foo", False), ("src/foo.ipp", False, "foo", False),
    ("third_party/x/a.cc", False, "", True), ("single_include/n/json.hpp", True, "", True),
])
def test_the_file_fields(tmp_path, rel, is_header, part_of, vendored):
    entry = _entry(tmp_path, rel, "int f();\n")
    assert (entry["is_header"], entry["part_of"], entry["vendored"]) == (is_header, part_of, vendored)


def test_test_macros_and_the_test_exports(tmp_path):
    entry = _entry(tmp_path, "src/foo_test.cc", 'TEST(A, B) { SECTION("s") {} }\nTEST_CASE("x") {}\nvoid f() {}\n')
    assert entry["test_macros"] == 2 and entry["functions"] == ["A.B", "x", "f"]
    assert entry["exported_functions"] == []  # test code by the path rule


def test_entries_are_identical_with_and_without_tree_sitter(tmp_path):
    with_ts = _entry(tmp_path / "a", "src/widget.cc", CODE, use_tree_sitter=True)
    without = _entry(tmp_path / "b", "src/widget.cc", CODE)
    with_ts.pop("function_lines"), without.pop("function_lines")
    assert with_ts == without


def test_a_cached_entry_round_trips(tmp_path):
    (tmp_path / "w.cc").write_text(CODE, encoding="utf-8")
    first = scanning.ProjectScanning(tmp_path, "cpp", gitignore=None).project_map
    second = scanning.ProjectScanning(tmp_path, "cpp", gitignore=None).project_map
    assert first["files"] == second["files"]


def test_the_exports_of_test_code_by_content_are_dropped(tmp_path):
    """R35: _drop_cpp_test_exports clears the exported records of an entry that is test code by the content rule (a
    test head, or an include of a test framework); the cached entry keeps them. Mutant: no drop keeps them"""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "checks.cc").write_text('#include <gtest/gtest.h>\nvoid helper() {}\nstruct Fixture {};\n',
                                              encoding="utf-8")
    (tmp_path / "src" / "cases.cc").write_text('TEST_CASE("x") {}\nvoid helper2() {}\n', encoding="utf-8")
    (tmp_path / "src" / "main.cc").write_text('void real() {}\nstruct Real {};\n', encoding="utf-8")
    files = {entry["path"]: entry for entry in ProjectScanner(tmp_path, "cpp", gitignore=None).scan()["files"]}
    assert files["src/checks.cc"]["exported_functions"] == [] and files["src/checks.cc"]["exported_types"] == []
    assert files["src/cases.cc"]["exported_functions"] == []
    assert files["src/main.cc"]["exported_functions"] == [["real", 0, "external"]]
    assert files["src/main.cc"]["exported_types"] == [["Real", "external"]]


# ---------- follow-up items 17, 18, 19, 21 and 22: entries of the earlier extraction are parsed again ----------

FOLLOWUP_CODE = ("namespace n {\nABSL_NAMESPACE_BEGIN\n#if A\nclass W {};\n#elif B\nclass W {};\n#endif\n"
                 "ABSL_NAMESPACE_END\n}\n")


def _old_file(path: Path, text: str) -> None:
    import os
    import time
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    past = time.time() - 3600
    os.utime(path, (past, past))


def test_entries_of_the_earlier_cpp_extraction_are_parsed_again(tmp_path):
    """Items 17 and 18 change the types and gates of an entry (21 and 22 its lengths, 19 its test lengths): an entry
    cached by an earlier program is parsed again"""
    from headrace.scanner import FileInfo
    (tmp_path / "CMakeLists.txt").write_text("", encoding="utf-8")
    _old_file(tmp_path / "src" / "w.cc", FOLLOWUP_CODE)
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry["classes"] = []
        entry.pop("gated_types", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        scanning.ProjectScanning(tmp_path, "cpp", gitignore=None).project_map
        scanning.ProjectScanning(tmp_path, "cpp", gitignore=None).scan_parallel()
    for project_map in (scanning.ProjectScanning(tmp_path, "cpp", gitignore=None).project_map,
                        scanning.ProjectScanning(tmp_path, "cpp", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert entry["classes"] == ["W", "W"]
        assert [frames for _, _, frames in entry["gated_types"]] == [[[3, 0, "A"]], [[3, 1, "!(A) && B"]]]


def test_the_name_maps_prefer_a_declarer_that_is_not_generated(tmp_path):
    """Review round 1, behaviour low 1 (Catch2): the project-level classes and functions maps name the first file in
    path order that declares a name, a generated file (an amalgamation) only when no other file declares it, so
    Benchmark maps to src/catch2/benchmark.hpp, not to extras/catch_amalgamated.hpp; a name only the amalgamation
    declares still maps to it. Mutant: path order alone"""
    files = {"CMakeLists.txt": "project(p CXX)\n",
             "extras/catch_amalgamated.hpp": "class Benchmark {};\nclass OnlyHere {};\nvoid run() {}\n",
             "src/catch2/benchmark.hpp": "class Benchmark {};\nvoid run() {}\n"}
    for rel, code in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(code, encoding="utf-8")
    for project_map in (ProjectScanner(tmp_path, "cpp", gitignore=None).scan(), scanning.ProjectScanning(tmp_path, "cpp", gitignore=None).scan_parallel()):
        assert [e["generated"] for e in project_map["files"] if e["path"].endswith(".hpp")] == [True, False]
        assert project_map["classes"]["Benchmark"]["file"] == "src/catch2/benchmark.hpp"
        assert project_map["functions"]["run"]["file"] == "src/catch2/benchmark.hpp"
        assert project_map["classes"]["OnlyHere"]["file"] == "extras/catch_amalgamated.hpp"


def _write_files(root: Path, files: dict) -> None:
    for rel, code in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(code, encoding="utf-8")


def test_the_name_maps_prefer_a_csharp_declarer_that_is_not_generated(tmp_path):
    """Review round 2, L3 (decisions Addendum 5; eShopOnWeb): a migration class declared in a generated
    `*.Designer.cs` and in its hand-written partial maps to the partial, though the Designer path sorts first; a
    class only the generated file declares still maps to it. Mutant: path order alone"""
    _write_files(tmp_path, {
        "App.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>\n',
        "Migrations/Init.Designer.cs": "namespace App.Migrations {\npartial class Init {}\nclass Snapshot {}\n}\n",
        "Migrations/Init.cs": "namespace App.Migrations {\npartial class Init {}\n}\n"})
    for project_map in (ProjectScanner(tmp_path, "csharp", gitignore=None).scan(),
                        scanning.ProjectScanning(tmp_path, "csharp", gitignore=None).scan_parallel()):
        generated = {e["path"]: e["generated"] for e in project_map["files"] if e["path"].endswith(".cs")}
        assert generated == {"Migrations/Init.Designer.cs": True, "Migrations/Init.cs": False}
        assert project_map["classes"]["Init"]["file"] == "Migrations/Init.cs"
        assert project_map["classes"]["Snapshot"]["file"] == "Migrations/Init.Designer.cs"


def test_the_name_maps_read_back_from_the_cache_prefer_a_declarer_that_is_not_generated(tmp_path):
    """Review round 2, L3 (decisions Addendum 5): a second scan in a new process state reads the entries back from
    the incremental cache without parsing, and `generated` comes back with them, so the name maps still skip the
    amalgamation. Mutant: `generated` not read back from the cache entry"""
    from headrace.scanner import ProjectScanner as Scanner
    _write_files(tmp_path, {"CMakeLists.txt": "project(p CXX)\n"})
    _old_file(tmp_path / "extras" / "catch_amalgamated.hpp", "class Benchmark {};\nvoid run() {}\n")
    _old_file(tmp_path / "src" / "catch2" / "benchmark.hpp", "class Benchmark {};\nvoid run() {}\n")
    scanning.ProjectScanning(tmp_path, "cpp", gitignore=None).project_map
    parsed = []
    original = Scanner._extract_cpp

    def counting(self, info, content):
        parsed.append(info.path)
        return original(self, info, content)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(Scanner, "_extract_cpp", counting)
        project_map = scanning.ProjectScanning(tmp_path, "cpp", gitignore=None).project_map
    assert parsed == []
    assert [e["generated"] for e in project_map["files"] if e["path"].endswith(".hpp")] == [True, False]
    assert project_map["classes"]["Benchmark"]["file"] == "src/catch2/benchmark.hpp"
    assert project_map["functions"]["run"]["file"] == "src/catch2/benchmark.hpp"


KEYED = '''namespace app {
template <class T, class U> class Pair {};
class Plain {};
extern "C" int c_entry(int a) { return a; }
int helper(int a) { return a; }
}
'''


def test_a_type_takes_part_under_its_qualified_name_with_its_template_count():
    """_type_key, lifted out of _extract_cpp (self-compliance design E-rest, section 5). Planted change: the template
    count left out"""
    from headrace.cpp_symbols import cpp_symbols
    from headrace.scan_entries import cpp
    assert [cpp._type_key(declared) for declared in cpp_symbols(KEYED).types] == ["app::Pair<2>", "app::Plain"]


def test_a_function_takes_part_under_its_name_for_c_linkage_and_its_qualified_name_otherwise():
    """_function_key, lifted out of _extract_cpp. Planted change: the qualified name for C linkage too"""
    from headrace.cpp_symbols import cpp_symbols
    from headrace.scan_entries import cpp
    assert [cpp._function_key(function) for function in cpp_symbols(KEYED).functions] == ["c_entry", "app::helper"]
