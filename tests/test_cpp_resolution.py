"""#include resolution through the C++ project index (design 2.4, D12, R16, P10; cpp_projects.CppProjectIndex).

local:x (#include "x"): the includer's directory joined with x, then each root of roots(importer, "local") (the
database's per-file roots followed by the conventional roots, or the include roots, then the CMake-directory roots);
the first candidate that is a scanned file wins; else the suffix match (the scanned files whose path ends in /x on
whole components, a unique one wins). system:x (#include <x>): a standard header name is external without lookup;
otherwise the roots of roots(importer, "system") (no CMake-directory roots), then the suffix match only when x holds a
/; never the includer's directory. A file that is not test code never links to test code, in every clause. An include
is own exactly when it resolves to a scanned file that is not vendored."""
import posixpath

import pytest

from headrace.cpp_projects import CPP_STANDARD_HEADERS, CppProjectIndex

MODEL = {"include_roots": ["include", "src", "."], "cmake_roots": ["absl/time", "tools"], "databases": {},
         "files": {}}


def _index(paths, model=None, entries=None):
    entries = entries if entries is not None else [{"path": path, "imports": []} for path in paths]
    return CppProjectIndex(model if model is not None else MODEL, entries)


# ---------- quoted includes ----------

def test_the_includers_directory_comes_before_the_first_root():
    """Mutant: the roots before the includer's directory"""
    index = _index(["src/app/widget.h", "include/widget.h", "src/app/main.cpp"])
    assert index.targets("local:widget.h", "src/app/main.cpp") == ["src/app/widget.h"]
    assert index.targets("local:widget.h", "src/other.cpp") == ["include/widget.h"]


def test_the_roots_are_tried_in_order_and_the_first_wins():
    """Ambiguity: the first in root order (mutant: the last root wins)"""
    index = _index(["include/app/a.h", "src/app/a.h", "app/a.h", "main.cpp"])
    assert index.targets("local:app/a.h", "x/main.cpp") == ["include/app/a.h"]
    index = _index(["src/app/a.h", "app/a.h"])
    assert index.targets("local:app/a.h", "x/main.cpp") == ["src/app/a.h"]


def test_relative_segments_follow_the_path_and_never_go_above_the_root():
    index = _index(["include/c.hpp", "src/b.h", "src/a.cpp", "c.hpp"])
    assert index.targets("local:./b.h", "src/a.cpp") == ["src/b.h"]
    assert index.targets("local:../include/c.hpp", "src/a.cpp") == ["include/c.hpp"]
    assert index.targets("local:../../../c.hpp", "src/a.cpp") == []


def test_dotted_includes_through_roots_resolve_as_joined_with_each_root_in_order():
    """robustness round 1, finding 6: a ./ or ../ include is normalized once and looked up through the directories
    above each root; the result is the root-by-root join's: the first root (own database roots first) whose join is a
    scanned file, never above the project root, and no suffix match for such an include. Mutant: the last
    root in order wins"""
    model = {"include_roots": ["include/app", "src", "."], "cmake_roots": ["tools/gen"], "databases": {},
             "files": {"x/own.cpp": ["deep/a/b"]}}
    paths = ["include/common/c.h", "common/c.h", "deep/a/c.h", "tools/t.h", "lib/only/z.h", "x/own.cpp", "y/z/m.cpp"]
    index = _index(paths, model)
    assert index.targets("local:../common/c.h", "y/z/m.cpp") == ["include/common/c.h"]
    assert index.targets("local:./../common/./c.h", "y/z/m.cpp") == ["include/common/c.h"]
    assert index.targets("system:../common/c.h", "y/z/m.cpp") == ["include/common/c.h"]
    assert index.targets("local:../t.h", "y/z/m.cpp") == ["tools/t.h"]
    assert index.targets("system:../t.h", "y/z/m.cpp") == []
    assert index.targets("local:../c.h", "x/own.cpp") == ["deep/a/c.h"]
    assert index.targets("local:../../../common/c.h", "x/own.cpp") == ["common/c.h"]
    assert index.targets("local:../../../../c.h", "x/own.cpp") == []
    assert index.targets("local:./only/z.h", "y/z/m.cpp") == []
    assert index.targets("local:only/z.h", "y/z/m.cpp") == ["lib/only/z.h"]


def test_cmake_directory_roots_serve_quoted_includes_only():
    """R16 (mutant: the CMake-directory roots for <...> too)"""
    index = _index(["tools/gen.h", "a.cpp"])
    assert index.targets("local:gen.h", "a.cpp") == ["tools/gen.h"]
    assert index.targets("system:gen.h", "a.cpp") == []
    assert index.roots("a.cpp", "local") == ["include", "src", ".", "absl/time", "tools"]
    assert index.roots("a.cpp", "system") == ["include", "src", "."]


def test_the_suffix_match_takes_a_unique_whole_component_match():
    """Mutant: a plain string suffix (myapp/widget.h would match app/widget.h)"""
    index = _index(["lib/x/app/widget.h", "lib/x/myapp/other.h", "a.cpp"])
    assert index.targets("local:app/widget.h", "a.cpp") == ["lib/x/app/widget.h"]
    assert index.targets("local:p/other.h", "a.cpp") == []
    assert index.targets("local:widget.h", "a.cpp") == ["lib/x/app/widget.h"]


def test_several_suffix_matches_give_nothing():
    index = _index(["one/app/widget.h", "two/app/widget.h", "a.cpp"])
    assert index.targets("local:app/widget.h", "a.cpp") == []
    assert index.is_external("local:app/widget.h", "a.cpp")


# ---------- angle-bracket includes ----------

def test_a_standard_header_name_is_external_without_lookup():
    """R16, abseil's shape: <time.h> beside an own time.h reachable through a root and a CMake directory (mutant: no
    standard-header list, so the root finds include/time.h)"""
    index = _index(["include/time.h", "absl/time/time.h", "absl/time/clock.cc"])
    assert "time.h" in CPP_STANDARD_HEADERS and "vector" in CPP_STANDARD_HEADERS and "cstdio" in CPP_STANDARD_HEADERS
    assert index.targets("system:time.h", "absl/time/clock.cc") == []
    assert index.is_external("system:time.h", "absl/time/clock.cc")
    assert index.targets("local:time.h", "absl/time/clock.cc") == ["absl/time/time.h"]


def test_angle_includes_never_use_the_includers_directory():
    """Mutant: the includer's directory tried for <...>"""
    index = _index(["deep/dir/b.h", "deep/dir/a.cpp"])
    assert index.targets("system:b.h", "deep/dir/a.cpp") == []
    assert index.targets("local:b.h", "deep/dir/a.cpp") == ["deep/dir/b.h"]


def test_angle_includes_use_the_suffix_match_only_with_a_slash():
    index = _index(["lib/x/fmt/core.h", "lib/x/core2.h", "a.cpp"])
    assert index.targets("system:fmt/core.h", "a.cpp") == ["lib/x/fmt/core.h"]
    assert index.targets("system:core2.h", "a.cpp") == []
    assert index.targets("system:app/widget.h", "a.cpp") == []


def test_angle_includes_resolve_through_the_roots():
    index = _index(["include/fmt/format.h", "src/format.cc"])
    assert index.targets("system:fmt/format.h", "src/format.cc") == ["include/fmt/format.h"]


# ---------- per-file roots ----------

def test_the_conventional_roots_follow_a_files_own_database_roots():
    """Addendum 6 item 6: a file's own database roots come first and the conventional roots that exist (include, src,
    source, lib, the root) follow them, then the CMake-directory roots for a quoted include; they are not replaced.
    Mutant: the per-file roots alone leave <y.h> unresolved for src/a.cpp"""
    model = dict(MODEL, files={"src/a.cpp": ["gen"]})
    index = _index(["gen/x.h", "include/x.h", "include/y.h", "src/a.cpp", "src/b.cpp"], model)
    assert index.roots("src/a.cpp", "system") == ["gen", "include", "src", "."]
    assert index.roots("src/a.cpp", "local") == ["gen", "include", "src", ".", "absl/time", "tools"]
    assert index.targets("system:x.h", "src/a.cpp") == ["gen/x.h"]
    assert index.targets("system:x.h", "src/b.cpp") == ["include/x.h"]
    assert index.targets("system:y.h", "src/a.cpp") == ["include/y.h"]


def test_a_database_root_of_other_files_does_not_follow_a_files_own_roots():
    """Only the conventional roots follow: build/gen, a root of the database's other entries, is not one of them, and
    a conventional root among the file's own keeps its place"""
    model = dict(MODEL, include_roots=["build/gen", "src", "include", "."],
                 databases={"compile_commands.json": {"entries": 2, "roots": ["build/gen", "src"], "too_large": False}},
                 files={"src/a.cpp": ["src", "gen"]})
    index = _index(["build/gen/z.h", "gen/x.h", "src/a.cpp"], model)
    assert index.roots("src/a.cpp", "system") == ["src", "gen", "include", "."]
    assert index.targets("system:z.h", "src/a.cpp") == []


# ---------- the main-only view in every clause ----------

@pytest.mark.parametrize("include,importer,target", [
    ("local:util_test.h", "lib/main.cpp", "lib/util_test.h"),     # the includer's directory
    ("local:tests/x.h", "a.cpp", "src/tests/x.h"),                # a root
    ("local:fixture_test.h", "a.cpp", "tools/fixture_test.h"),    # a CMake-directory root
    ("system:mocks/m.h", "a.cpp", "x/test/mocks/m.h"),            # the suffix match
])
def test_a_main_file_never_links_to_test_code_in_any_clause(include, importer, target):
    """Each clause on its own; a test file links to the same file (mutant: the view applied in one clause only)"""
    index = _index([target, importer, "tests/t.cpp"])
    assert index.targets(include, importer) == []
    tester = posixpath.join(posixpath.dirname(importer), "main_test.cpp")
    assert CppProjectIndex(MODEL, [{"path": target}, {"path": tester}]).targets(include, tester) == [target]


def test_a_main_file_skips_test_code_and_takes_the_next_candidate():
    index = _index(["src/tests/x.h", "include/tests/x.h", "src/a.cpp"])
    assert index.targets("local:tests/x.h", "src/a.cpp") == []
    index = _index(["include/x.h", "src/x_test.h", "src/a.cpp"])
    assert index.targets("local:x_test.h", "src/a.cpp") == []
    index = _index(["include/a.h", "src/a.h", "src/a.cpp"], entries=[
        {"path": "include/a.h", "test_macros": 1, "imports": []}, {"path": "src/a.h", "imports": []},
        {"path": "src/a.cpp", "imports": []}])
    assert index.targets("system:a.h", "src/a.cpp") == ["src/a.h"]


# ---------- the own rule, the other questions ----------

def test_an_include_is_own_only_when_it_resolves_to_a_file_that_is_not_vendored():
    """P10, D12: a vendored target is still a target, but external (mutant: vendored targets own)"""
    index = _index(["third_party/catch.hpp", "include/app.h", "src/a.cpp"])
    assert index.targets("local:third_party/catch.hpp", "src/a.cpp") == ["third_party/catch.hpp"]
    assert index.is_external("local:third_party/catch.hpp", "src/a.cpp")
    assert not index.is_external("local:app.h", "src/a.cpp")
    assert index.is_external("local:config.h", "src/a.cpp") and index.targets("local:config.h", "src/a.cpp") == []
    assert index.is_external("system:boost/asio.hpp", "src/a.cpp")


def test_the_written_forms_are_accepted_too():
    index = _index(["include/app.h", "src/a.cpp"])
    assert index.targets('"app.h"', "src/a.cpp") == ["include/app.h"]
    assert index.targets("<app.h>", "src/a.cpp") == ["include/app.h"]
    assert index.locate("local:app.h", "src/a.cpp") == ["include/app.h"]


def test_a_file_never_targets_itself():
    index = _index(["include/app.h"])
    assert index.targets("local:app.h", "include/app.h") == []


def test_no_implicit_targets_and_every_file_sees_every_other():
    index = _index(["include/app.h", "src/a.cpp"])
    assert index.implicit_targets("src/a.cpp") == [] and index.sees("src/a.cpp", "include/app.h")


def test_is_test_reads_the_path_and_the_content_rule():
    entries = [{"path": "src/a.cpp", "imports": ["system:gtest/gtest.h"]}, {"path": "src/b.cpp", "test_macros": 2},
               {"path": "tests/c.cpp"}, {"path": "src/d.cpp", "imports": ["local:d.h"]}]
    index = CppProjectIndex(MODEL, entries)
    assert [index.is_test(entry["path"]) for entry in entries] == [True, True, True, False]
    imports = {"src/d.cpp": ["system:catch2/catch_test_macros.hpp"]}
    assert CppProjectIndex(MODEL, [{"path": "src/d.cpp"}], imports).is_test("src/d.cpp")


def test_is_vendored_and_pair_of():
    index = _index(["third_party/x.h", "include/fmt/format.h", "src/format.cc"])
    assert index.is_vendored("third_party/x.h") and not index.is_vendored("src/format.cc")
    assert index.pair_of("include/fmt/format.h") == "src/format.cc"
    assert index.pair_of("src/format.cc") == "include/fmt/format.h"


def test_an_empty_or_malformed_model_still_resolves_against_the_root_and_the_includers_directory():
    index = CppProjectIndex(None, [{"path": "a/b.h"}, {"path": "a/c.cpp"}])
    assert index.targets("local:b.h", "a/c.cpp") == ["a/b.h"]
    assert index.targets("system:a/b.h", "a/c.cpp") == ["a/b.h"]
    index = CppProjectIndex({"include_roots": "x", "cmake_roots": [3], "files": []}, [{"path": "a/b.h"}])
    assert index.targets("local:a/b.h", "z.cpp") == ["a/b.h"]


# ---------- .inc files (follow-up item 25) ----------

def test_an_include_of_a_known_inc_file_resolves_like_a_header():
    """Follow-up item 25, option (b): the model's inc_files are known to the index, so an include that resolves to one
    is the project's own and gives the edge a header would (mutant: inc_files left out of the index)"""
    model = dict(MODEL, inc_files=["absl/debugging/symbolize_elf.inc", "src/spin.inc", "third_party/v.inc"])
    index = _index(["absl/debugging/symbolize.cc", "src/a.cpp"], model)
    assert index.targets("local:absl/debugging/symbolize_elf.inc", "absl/debugging/symbolize.cc") == [
        "absl/debugging/symbolize_elf.inc"]
    assert not index.is_external("local:absl/debugging/symbolize_elf.inc", "absl/debugging/symbolize.cc")
    assert index.targets("local:spin.inc", "src/a.cpp") == ["src/spin.inc"]
    assert index.targets("system:spin.inc", "x/b.cpp") == ["src/spin.inc"]
    # A vendored .inc is a target, but external; an unknown one stays external with no target
    assert index.targets("local:third_party/v.inc", "src/a.cpp") == ["third_party/v.inc"]
    assert index.is_external("local:third_party/v.inc", "src/a.cpp")
    assert index.targets("local:missing.inc", "src/a.cpp") == [] and index.is_external("local:missing.inc", "src/a.cpp")
    # Without inc_files (an older model) the include stays external
    assert _index(["src/a.cpp"]).is_external("local:spin.inc", "src/a.cpp")


def test_inc_files_are_no_scanned_files_and_pair_with_nothing():
    """A .inc file is not a source: it is no member of files and never a header/source pair"""
    model = dict(MODEL, inc_files=["src/format.inc", "bad", 3, "../out.inc"])
    index = _index(["include/format.h", "src/format.cc"], model)
    assert index.files == frozenset({"include/format.h", "src/format.cc"})
    assert index.pair_of("include/format.h") == "src/format.cc"
    assert index.pair_of("src/format.inc") is None
    assert index.targets("local:bad", "src/format.cc") == []


def test_a_main_file_never_links_to_a_test_inc_file():
    model = dict(MODEL, inc_files=["tests/check_impl.inc"])
    index = _index(["src/a.cpp", "tests/a_test.cc"], model)
    assert index.targets("local:tests/check_impl.inc", "src/a.cpp") == []
    assert index.targets("local:tests/check_impl.inc", "tests/a_test.cc") == ["tests/check_impl.inc"]
