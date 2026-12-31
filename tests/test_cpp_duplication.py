"""Duplicate detection for C++ files (checkers/duplication.py, design 2.9, D15, P16, R28-R30).

- Types by qualified name, case-sensitively (ns::Widget); a class template by its qualified name and parameter count
  (ns::Box<2>); type aliases and concepts too, their aliased text not compared (equal alias keys are duplicates, R30).
- Free functions and out-of-line methods with a body and linkage external or C, by qualified name and parameter
  count (ns::f/2, ns::Cls::method/1; an extern "C" function by its unqualified name and count): overloads with
  different counts are no duplicates. Declarations, in-class definitions, inline, constexpr, template and static
  functions, an anonymous namespace (internal linkage), specializations, nested types and entry points (main, wmain,
  WinMain, wWinMain, DllMain) take no part; neither do generated files, test code (the path rule, and the content
  rule at build time), vendored files, parts and files below CPP_UNTESTED_DIRS (samples/, examples/, ...), either
  way (cpp_symbols.takes_part_in_duplicates, the scan entries' exported_types and exported_functions).
- The same key in two files is a duplicate, reported in both with the unqualified name, unless the two #if stacks
  are exclusive (cpp_symbols.cpp_gates_exclusive: two branches of one directive, X against !X, the De Morgan pair,
  two platform atoms); the stacks of the other files come from gated_types and gated_functions.
- No common names are skipped; duplication.ignore applies to the unqualified names, case-sensitively.

C's tests run on A's entries alone (R35): no project model is needed.
"""
import os
import time

import pytest

from headrace import Headrace
from headrace.checkers.duplication import DuplicationChecker
from headrace.cpp_symbols import clear_cpp_symbols_cache
from headrace.scanner import ProjectScanner
from _timing import fastest


def _write(tmp_path, files, rules=""):
    root = tmp_path / "proj"
    root.mkdir(parents=True, exist_ok=True)
    (root / "CMakeLists.txt").write_text("project(app CXX)\n", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules + "test_presence:\n  enabled: false\n", encoding="utf-8")
    past = time.time() - 3600
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (past, past))
    return root


def _scan(tmp_path, files):
    return ProjectScanner(_write(tmp_path, files), "cpp", gitignore=None).scan()


def _dups(violations):
    return [(v.line, v.message) for v in violations if v.type == "duplication"]


def _check(project_map, files, rel, config=None):
    return _dups(DuplicationChecker("cpp", config).check(files[rel], project_map, current_file=rel))


def _class(name, others):
    return f"class name '{name}' is already defined in other files: {others}"


def _function(name, others):
    return f"function name '{name}' is already defined in other files: {others}"


def _pair(tmp_path, first, second, a="src/a.cc", b="src/b.cc"):
    """The duplicates reported in each of two files"""
    files = {a: first, b: second}
    project_map = _scan(tmp_path, files)
    return _check(project_map, files, a), _check(project_map, files, b)


def _both(guard, rel):
    code = (guard.project_path / rel).read_text(encoding="utf-8")
    return [_dups(guard.check_file(rel).violations), _dups(guard.check_new_code(rel, code).violations)]


# ---------- 1. What takes part ----------

def test_cpp_is_supported():
    assert DuplicationChecker.supports("cpp")


def test_two_files_defining_a_function_and_a_type_are_reported_in_both(tmp_path):
    """Through check_file and check_new_code, with the unqualified names in the messages"""
    root = _write(tmp_path, {"src/a.cc": "namespace app {\nclass Widget {};\nint run(int x) { return x; }\n}\n",
                             "src/b.cc": "namespace app {\n\nstruct Widget {};\nint run(int y) {\n  return y;\n}\n}\n"})
    guard = Headrace(str(root))
    assert guard.language == "cpp"
    assert _both(guard, "src/a.cc") == [[(2, _class("Widget", "src/b.cc")), (3, _function("run", "src/b.cc"))]] * 2
    assert _both(guard, "src/b.cc") == [[(3, _class("Widget", "src/a.cc")), (4, _function("run", "src/a.cc"))]] * 2


@pytest.mark.parametrize("first, second, reported", [
    # Types: every kind, by qualified name; aliases and concepts by their key alone (R30)
    ("class Widget {};", "union Widget { int a; };", True),
    ("enum class Widget { kA };", "struct Widget {};", True),
    ("using Handle = int;", "using Handle = long;", True),
    ("typedef int Handle;", "using Handle = int;", True),
    ("template <typename T> concept Small = sizeof(T) < 4;",
     "template <typename T> concept Small = sizeof(T) < 8;", True),
    ("namespace a { class Widget {}; }", "namespace b { class Widget {}; }", False),
    ("class Widget {};", "class widget {};", False),
    # A class template by its parameter count
    ("template <typename T> class Box {};", "template <typename U> class Box {};", True),
    ("template <typename T> class Box {};", "template <typename T, typename U> class Box {};", False),
    ("template <typename T> class Box {};", "template <> class Box<int> {};", False),
    # Nested types and an anonymous namespace take no part
    ("struct Outer { struct Inner {}; };", "struct Inner {};", False),
    ("namespace { class Widget {}; }", "class Widget {};", False),
    # Functions by qualified name and parameter count
    ("namespace ns { void f(int a) {} }", "namespace ns { void f(long b) {} }", True),
    ("namespace ns { void f(int a) {} }", "namespace ns { void f(int a, int b) {} }", False),
    ("namespace ns { void f(int a) {} }", "namespace other { void f(int a) {} }", False),
    ("void Widget::run(int a) {}", "void Widget::run(int b) {}", True),
    # extern "C" by the unqualified name: C linkage ignores namespaces
    ("namespace a { extern \"C\" void c_api() {} }", "namespace b { extern \"C\" void c_api() {} }", True),
    # static, inline, constexpr, template functions, declarations and in-class definitions take no part (the ODR)
    ("static void helper() {}", "static void helper() {}", False),
    ("inline void helper() {}", "inline void helper() {}", False),
    ("constexpr int helper() { return 1; }", "constexpr int helper() { return 1; }", False),
    ("template <typename T> void helper(T) {}", "template <typename T> void helper(T) {}", False),
    ("void helper();", "void helper() {}", False),
    ("namespace { void helper() {} }", "namespace { void helper() {} }", False),
    ("struct S { void run() {} };", "void S::run() {}", False),
    ("template <> void helper<int>(int) {}", "template <> void helper<int>(int) {}", False),
    # Entry points (P16, R28)
    ("int main() { return 0; }", "int main() { return 0; }", False),
    ("BOOL WINAPI DllMain(HINSTANCE h, DWORD r, LPVOID p) { return 1; }",
     "BOOL WINAPI DllMain(HINSTANCE h, DWORD r, LPVOID p) { return 1; }", False),
])
def test_what_takes_part(tmp_path, first, second, reported):
    """Mutants: comparing unqualified names reports the two namespaces; dropping the parameter count reports the
    overloads; dropping the template count reports Box<T> against Box<T, U>"""
    found = _pair(tmp_path, first + "\n", second + "\n")
    assert (found != ([], [])) is reported, found
    if reported:
        assert len(found[0]) == 1 and len(found[1]) == 1


def test_generated_vendored_part_and_test_files_take_no_part_either_way(tmp_path):
    code = "class Widget {};\nvoid run() {}\n"
    files = {"src/widget.cc": code, "src/widget.pb.cc": code, "third_party/lib/widget.cc": code,
             "src/widget-inl.h": code, "src/widget.ipp": code, "tests/widget_test.cc": code,
             "src/widget_unittest.cc": code, "src/checks.cc": "#include <gtest/gtest.h>\n" + code,
             "src/cases.cc": "TEST(A, B) {}\n" + code, "src/gen.cc": "// DO NOT EDIT\n" + code}
    project_map = _scan(tmp_path, files)
    for rel in files:
        assert _check(project_map, files, rel) == [], rel


def test_programs_under_samples_never_clash(tmp_path):
    """R28: each sample is a program of its own (Detours' 22 samples, AttachDetours in several of them)"""
    code = "BOOL AttachDetours(VOID) { return TRUE; }\nint main() { return 0; }\n"
    files = {"samples/one/one.cpp": code, "samples/two/two.cpp": code, "examples/x/x.cpp": code,
             "src/attach.cpp": "BOOL AttachDetours(VOID) { return TRUE; }\n"}
    project_map = _scan(tmp_path, files)
    for rel in files:
        assert _check(project_map, files, rel) == [], rel


def test_ignore_applies_to_the_unqualified_names_case_sensitively(tmp_path):
    files = {"src/a.cc": "namespace ns { class Widget {}; void run() {} }\n",
             "src/b.cc": "namespace ns { class Widget {}; void run() {} }\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "src/a.cc", {"ignore": ["Widget", "Run"]}) == [
        (1, _function("run", "src/b.cc"))]
    assert _check(project_map, files, "src/a.cc", {"ignore": ["W*", "run"]}) == []


def test_a_qualified_ignore_pattern_matches_no_unqualified_name(tmp_path):
    """tdd finding 8: duplication.ignore is matched against the unqualified name on both sides, so ns::* silences
    nothing. Mutant: matching the other files' records by their qualified key silences the finding"""
    files = {"src/a.cc": "namespace ns { class Widget {}; }\n", "src/b.cc": "namespace ns { class Widget {}; }\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "src/a.cc", {"ignore": ["ns::*"]}) == [(1, _class("Widget", "src/b.cc"))]
    assert _check(project_map, files, "src/a.cc", {"ignore": ["ns::Widget"]}) == [(1, _class("Widget", "src/b.cc"))]


@pytest.mark.parametrize("directory", ["third_party", "third-party", "thirdparty", "external", "extern", "deps",
                                       "vendor", "subprojects", "single_include"])
def test_every_vendored_directory_of_source_walk_takes_no_part(tmp_path, directory):
    """tdd finding 9: the duplicate rule follows source_walk.is_cpp_vendored_path for every listed directory (the
    scan's records and the check). Mutant: dropping subprojects from either list reports the copy"""
    from headrace.cpp_symbols import cpp_symbols, takes_part_in_duplicates
    from headrace.source_walk import CPP_VENDORED_DIRS
    assert directory in CPP_VENDORED_DIRS + ("single_include",)
    rel = f"{directory}/zlib/widget.cc"
    record = cpp_symbols("class Widget {};\n").types[0]
    assert not takes_part_in_duplicates(record, False, rel)
    files = {"src/widget.cc": "class Widget {};\n", rel: "class Widget {};\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "src/widget.cc") == [] and _check(project_map, files, rel) == []


def test_the_check_reads_the_vendored_rule_of_source_walk(tmp_path, monkeypatch):
    """tdd finding 9: the duplicate check reads source_walk's list, not a copy of its own, for the checked file and
    for the other files' records. Mutant: without the source_walk test the patched directory is reported"""
    from headrace import source_walk
    files = {"src/widget.cc": "class Widget {};\n", "mylibs/zlib/widget.cc": "class Widget {};\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "src/widget.cc") == [(1, _class("Widget", "mylibs/zlib/widget.cc"))]
    monkeypatch.setattr(source_walk, "CPP_VENDORED_DIRS", source_walk.CPP_VENDORED_DIRS + ("mylibs",))
    assert _check(project_map, files, "src/widget.cc") == []
    assert _check(project_map, files, "mylibs/zlib/widget.cc") == []


def test_a_name_reported_once_per_file(tmp_path):
    files = {"src/a.cc": "void run(int a) {}\nvoid run(int a, int b) {}\n",
             "src/b.cc": "void run(int x) {}\nvoid run(int x, int y) {}\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "src/a.cc") == [(1, _function("run", "src/b.cc")),
                                                      (2, _function("run", "src/b.cc"))]


def test_a_header_declaration_is_never_compared_with_its_source(tmp_path):
    files = {"include/app/widget.h": "namespace app {\nclass Widget {\n public:\n  void run();\n};\nvoid free();\n}\n",
             "src/widget.cc": "#include \"app/widget.h\"\nnamespace app {\nvoid Widget::run() {}\nvoid free() {}\n}\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "include/app/widget.h") == []
    assert _check(project_map, files, "src/widget.cc") == []


# ---------- 2. Exclusive #if stacks ----------

def test_branches_of_one_directive_in_one_file_are_never_reported(tmp_path):
    files = {"src/a.cc": "#ifdef _WIN32\nvoid sleep_ms(int ms) {}\n#else\nvoid sleep_ms(int ms) {}\n#endif\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "src/a.cc") == []


@pytest.mark.parametrize("first, second, reported", [
    ("#ifdef _WIN32\n", "#ifndef _WIN32\n", False),
    ("#if defined(X)\n", "#if !defined(X)\n", False),
    ("#if FOO\n", "#if !FOO\n", False),
    ("#ifdef _WIN32\n", "#ifdef __linux__\n", False),
    ("#if defined(__linux__)\n", "#if defined(__APPLE__) || defined(__FreeBSD__)\n", True),
    ("#ifdef _WIN32\n", "#ifdef _WIN64\n", True),
    ("#ifdef __ANDROID__\n", "#ifdef __linux__\n", True),
    ("#if FOO\n", "#if BAR\n", True),
    ("#ifdef _WIN32\n", "", True),
    # abseil's crc_memcpy pair (R29): an && chain of negated atoms against the || chain of the same atoms
    ("#if !defined(ABSL_INTERNAL_HAVE_X86_64_ACCELERATED_CRC_MEMCPY_ENGINE) && \\\n"
     "    !defined(ABSL_INTERNAL_HAVE_ARM_ACCELERATED_CRC_MEMCPY_ENGINE)\n",
     "#if defined(ABSL_INTERNAL_HAVE_X86_64_ACCELERATED_CRC_MEMCPY_ENGINE) || \\\n"
     "    defined(ABSL_INTERNAL_HAVE_ARM_ACCELERATED_CRC_MEMCPY_ENGINE)\n", False),
])
def test_conditions_across_two_files(tmp_path, first, second, reported):
    """Mutant: ignoring the stacks reports every pair"""
    def wrap(head):
        body = "namespace crc {\nclass Engine {};\nvoid copy(int n) {}\n}\n"
        return head + body + ("#endif\n" if head else "")
    found = _pair(tmp_path, wrap(first), wrap(second))
    assert (found != ([], [])) is reported, found
    if reported:
        assert [len(side) for side in found] == [2, 2]


def test_a_type_declared_in_both_branches_of_a_file_clashes_with_an_ungated_one(tmp_path):
    files = {"src/a.cc": "#ifdef _WIN32\nclass Clock {};\n#else\nclass Clock {};\n#endif\n",
             "src/b.cc": "class Clock {};\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "src/a.cc") == [(2, _class("Clock", "src/b.cc"))]
    assert _check(project_map, files, "src/b.cc") == [(1, _class("Clock", "src/a.cc"))]


def test_the_supports_tuple_of_the_go_test_names_cpp():
    """R37: the parametrize list of test_supports_names_the_languages_of_the_duplicate_check holds ("cpp", True).
    A fixture guard over another test file, not a test of a rule (tdd finding 13): the rule itself is
    test_go_duplication.py's test"""
    from pathlib import Path
    text = (Path(__file__).resolve().parent / "test_go_duplication.py").read_text(encoding="utf-8")
    assert '("cpp", True)' in text


# ---------- 3. Linear time (section 4) ----------

def _group_time(count):
    entries = [{"path": f"src/m{i}/f.cc", "language": "cpp", "exported_types": [["ns::Widget", "external"]],
                "exported_functions": [["ns::run", 1, "external"]],
                "gated_types": [["ns::Widget", 1, [[1, 0, "defined(X%d)" % i]]]],
                "gated_functions": [["ns::run", 1, 2, [[1, 0, "defined(X%d)" % i]]]]}
               for i in range(count)]
    project_map = {"files": entries}
    code = "#ifdef _WIN32\nnamespace ns {\nclass Widget {};\nvoid run(int a) {}\n}\n#endif\n"

    def setup():
        checker = DuplicationChecker("cpp")
        clear_cpp_symbols_cache()  # item 28: every run walks the code
        return checker

    def run(checker):
        for number in range(20):
            checker.check(code, project_map, current_file=f"src/m{number}/g.cc")
    return fastest(run, setup=setup)


def test_a_large_group_of_one_key_is_checked_in_linear_time():
    """A group of k same-key records costs k exclusivity tests per checked file: four times the group in at most eight
    times the time (fastest of five, the baseline at least 100 ms)"""
    small = max(_group_time(1000), 0.1)
    large = _group_time(4000)
    assert large <= 8 * small, (small, large)


def _alternatives_time(count):
    code = "".join(f"#if V == {i}\nclass Widget{i % 7} {{}};\n#endif\n" for i in range(count))
    files = {"src/a.cc": code}
    project_map = {"files": [{"path": "src/b.cc", "language": "cpp",
                              "exported_types": [[f"Widget{i}", "external"] for i in range(7)]}]}
    # item 28: every run walks the code (the setup empties the cache)
    return fastest(lambda _: DuplicationChecker("cpp").check(files["src/a.cc"], project_map, current_file="src/a.cc"),
                   setup=clear_cpp_symbols_cache)


def test_thousands_of_if_alternatives_are_linear():
    small = max(_alternatives_time(1000), 0.1)
    large = _alternatives_time(4000)
    assert large <= 8 * small, (small, large)
