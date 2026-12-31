"""C++ dependencies (design 2.4 and 2.5: the layer check, forbidden_packages, scoped mode and the disk index).

Layer dependencies: the includes of a C++ file, read from its content with their lines, resolve through the project
index (test_cpp_resolution.py); an include's layer is the layer of the first target in path order, reported on the
include's line in the form it is written ("app/x.h", <app/x.h>); includes under #if are judged like any other.
forbidden_packages compares the external includes only (unresolved, or resolved to a vendored file) by their first
/ component or, for a bare header, its name without extension, exactly and case-sensitively, shown as written.
Without scan results the index is read from disk, and with a scope from every C++ file and build file on disk;
scoped and unscoped results agree."""
import os
from pathlib import Path

from headrace import Headrace
from headrace.checker import DependencyChecker
from headrace.checkers.dependency import DISK_INDEX_FAMILIES
from headrace.config import _valid_package_name
from headrace.cpp_projects import CppProjectIndex
from headrace.sync import FAMILY_INDEXES, ImportResolver, ResolutionContext

LAYER_RULES = """layers:
  - name: domain
    pattern: "include/app/domain/**, src/domain/**"
    forbidden_dependencies: [infrastructure]
  - name: infrastructure
    pattern: "include/app/infra/**, src/infra/**"
  - name: app
    pattern: "src/app/**"
"""

ORDER = "src/domain/order.cpp"
ORDER_CODE = (
    '#include "app/domain/order.h"\n'
    "#include <vector>\n"
    '#include "app/infra/repo.h"\n'
    "#ifdef USE_CACHE\n"
    "#include <app/infra/cache.h>\n"
    "#endif\n"
    "\n"
    "int order_total() { return 0; }\n"
)

LAYERED = {
    "CMakeLists.txt": "project(shop CXX)\n",
    ".headrace/rules.yaml": LAYER_RULES,
    ORDER: ORDER_CODE,
    "include/app/domain/order.h": "#pragma once\nint order_total();\n",
    "include/app/infra/repo.h": "#pragma once\nint repo_load();\n",
    "include/app/infra/cache.h": "#pragma once\nint cache_get();\n",
    "src/infra/repo.cpp": '#include "app/infra/repo.h"\nint repo_load() { return 1; }\n',
    "src/app/main.cpp": '#include "app/domain/order.h"\n#include "app/infra/repo.h"\nint main() { return 0; }\n',
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files) -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language="cpp")


def _dependency(result):
    return [(v.line, v.message) for v in result.violations if v.type == "dependency"]


def _forbidden(shown: str, source: str = "domain", target: str = "infrastructure") -> str:
    return f"dependency from the '{source}' layer on the '{target}' layer is forbidden ({shown})"


# ---------- the wiring ----------

def test_the_layer_check_supports_cpp_and_the_index_is_a_disk_index_family():
    assert DependencyChecker.supports("cpp") and "cpp" in DISK_INDEX_FAMILIES
    index = FAMILY_INDEXES["cpp"]
    assert index.field == "cpp_projects" and "compile_commands.json" in index.manifests
    assert "CMakeLists.txt" in index.manifests and "*.vcxproj" in index.manifests
    assert isinstance(ResolutionContext().cpp_projects, CppProjectIndex)


def test_scan_results_carry_the_project_model(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    model = guard.project_map["cpp_projects"]
    assert model["include_roots"] == ["include", "src", "."] and model["cmake_roots"] == []
    other = Headrace(str(_write(tmp_path / "py", {"a.py": "x = 1\n"})), language="python")
    assert other.project_map["cpp_projects"] == {"include_roots": [], "cmake_roots": [], "databases": {},
                                                 "files": {}}


def test_the_import_resolver_has_a_cpp_branch(tmp_path):
    """Mutant: the JS relative rule for a C++ importer (local:./b.h would not resolve)"""
    files = ["src/a.cpp", "src/b.h", "include/c.hpp"]
    context = ResolutionContext(cpp_projects=CppProjectIndex(
        {"include_roots": ["include", "."], "cmake_roots": [], "databases": {}, "files": {}},
        [{"path": path} for path in files]))
    resolver = ImportResolver(files, context=context)
    assert resolver.resolve_targets("src/a.cpp", "local:./b.h") == ["src/b.h"]
    assert resolver.resolve_targets("src/a.cpp", "system:c.hpp") == ["include/c.hpp"]
    assert resolver.resolve("src/a.cpp", "local:b.h") == "src/b.h"
    assert resolver.resolve("src/a.cpp", "system:vector") == "system:vector"
    assert resolver.keeps_unresolved("src/a.cpp", "local:config.h")
    assert resolver.keeps_unresolved("src/a.cpp", "system:vector")
    assert resolver.implicit_targets("src/a.cpp") == []


# ---------- layer dependencies ----------

def test_an_include_of_a_forbidden_layer_is_reported_on_its_line_as_written(tmp_path):
    """Mutant: no C++ branch in check (nothing reported); includes under #if are judged like any other"""
    assert _dependency(_guard(tmp_path, LAYERED).check_file(ORDER)) == [
        (3, _forbidden('"app/infra/repo.h"')), (5, _forbidden("<app/infra/cache.h>"))]


def test_a_header_is_checked_too(tmp_path):
    files = {**LAYERED, "include/app/domain/order.h": '#pragma once\n#include "../infra/repo.h"\n'}
    assert _dependency(_guard(tmp_path, files).check_file("include/app/domain/order.h")) == [
        (2, _forbidden('"../infra/repo.h"'))]


def test_a_file_being_written_is_checked_by_what_it_says(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard._checker.check_new_code(ORDER, '#include "app/domain/order.h"\n',
                                                     guard.project_map)) == []
    assert _dependency(guard._checker.check_new_code(ORDER, '\n\n#include <app/infra/repo.h>\n',
                                                     guard.project_map)) == [(3, _forbidden("<app/infra/repo.h>"))]


def test_an_unresolved_or_standard_include_is_judged_by_no_layer(tmp_path):
    files = {**LAYERED, ORDER: '#include "app/infra/missing.h"\n#include <string>\n'}
    assert _dependency(_guard(tmp_path, files).check_file(ORDER)) == []


def test_layer_edges_and_layer_of_import(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    dep = guard._checker.dep_checker
    assert dep.layer_of_import(ORDER, "local:app/infra/repo.h", guard.project_map) == "infrastructure"
    assert dep.layer_of_import(ORDER, "system:vector", guard.project_map) == "unknown"
    assert ("domain", "infrastructure") in dep.layer_edges(guard.project_map)
    assert ("app", "domain") in dep.layer_edges(guard.project_map)


# ---------- forbidden_packages ----------

PACKAGES = {
    **LAYERED,
    ".headrace/rules.yaml": LAYER_RULES + "forbidden_packages: [boost, QtCore, Qt, windows, sqlite3, third_party, cstdio]\n",
    ORDER: ('#include <boost/asio.hpp>\n#include <QtWidgets/QWidget>\n#include <windows.h>\n'
            '#include "sqlite3.h"\n#include "third_party/catch.hpp"\n#include <cstdio>\n'
            '#include "app/domain/order.h"\n#include <QtCore>\n'),
    "third_party/catch.hpp": "#pragma once\n",
}


def _packages(result):
    return [(v.line, v.message) for v in result.violations
            if v.type == "dependency" and "package" in v.message]


def test_forbidden_packages_compare_the_first_component_or_the_bare_header_name(tmp_path):
    """D13: <boost/asio.hpp> -> boost, <windows.h> -> windows, "sqlite3.h" -> sqlite3, "third_party/catch.hpp" ->
    third_party (a vendored target is external), <cstdio> -> cstdio; exact comparison, so neither QtCore nor Qt
    matches QtWidgets (mutant: the prefix rule)"""
    assert _packages(_guard(tmp_path, PACKAGES).check_file(ORDER)) == [
        (1, "no file may import the package 'boost' (imported as '<boost/asio.hpp>')"),
        (3, "no file may import the package 'windows' (imported as '<windows.h>')"),
        (4, "no file may import the package 'sqlite3' (imported as '\"sqlite3.h\"')"),
        (5, "no file may import the package 'third_party' (imported as '\"third_party/catch.hpp\"')"),
        (6, "no file may import the package 'cstdio' (imported as '<cstdio>')"),
        (8, "no file may import the package 'QtCore' (imported as '<QtCore>')"),
    ]


def test_an_own_include_is_never_a_forbidden_package(tmp_path):
    """The own rule: app resolves to a scanned file that is not vendored (mutant: every include compared)"""
    files = {**PACKAGES, ".headrace/rules.yaml": LAYER_RULES + "forbidden_packages: [app, include]\n"}
    assert _packages(_guard(tmp_path, files).check_file(ORDER)) == []


def test_layer_forbidden_packages_are_shown_as_written(tmp_path):
    rules = LAYER_RULES.replace("    forbidden_dependencies: [infrastructure]\n",
                                "    forbidden_dependencies: [infrastructure]\n    forbidden_packages: [boost]\n")
    files = {**PACKAGES, ".headrace/rules.yaml": rules}
    assert _packages(_guard(tmp_path, files).check_file(ORDER)) == [
        (1, "layer 'domain' must not import the package 'boost' (imported as '<boost/asio.hpp>')")]


def test_forbidden_package_takes_the_recorded_form(tmp_path):
    guard = _guard(tmp_path, PACKAGES)
    found = guard._checker.dep_checker.forbidden_package(ORDER, "system:boost/asio.hpp", guard.project_map)
    assert found is not None and found.message.endswith("(imported as 'system:boost/asio.hpp')")
    assert guard._checker.dep_checker.forbidden_package(ORDER, "local:app/domain/order.h", guard.project_map) is None


def test_check_dependency_tool_accepts_includes_as_recorded_and_as_written(tmp_path):
    from headrace.tools import get_all_tools
    tool = next(t for t in get_all_tools() if t.get_name() == "check_dependency")
    guard = _guard(tmp_path, PACKAGES)
    for target, layer, forbidden in (("local:app/infra/repo.h", "infrastructure", True),
                                     ('"app/infra/repo.h"', "infrastructure", True),
                                     ("<app/domain/order.h>", "domain", False),
                                     ("system:boost/asio.hpp", "unknown", True), ("<boost/asio.hpp>", "unknown", True),
                                     ("<vector>", "unknown", False), ('"missing.h"', "unknown", False)):
        result = tool.execute_tool(guard, {"source": ORDER, "target": target})
        assert (result["target_layer"], result["is_forbidden"]) == (layer, forbidden), target


def test_a_bare_target_is_shown_as_written(tmp_path):
    """Follow-up item 27 (behaviour-B round 2, finding 5; review round 1, docs H1): forbidden_package shows a C++
    include as it is given in every form, bare, delimited, or as the scan records it, with no invented quotes
    (mutant: include_text for the recorded forms)"""
    guard = _guard(tmp_path, PACKAGES)
    checker = guard._checker.dep_checker
    for module, shown in (("boost/asio.hpp", "boost/asio.hpp"), ("sqlite3.h", "sqlite3.h"),
                          ("system:boost/asio.hpp", "system:boost/asio.hpp"), ("local:sqlite3.h", "local:sqlite3.h"),
                          ("<boost/asio.hpp>", "<boost/asio.hpp>"), ('"sqlite3.h"', '"sqlite3.h"')):
        found = checker.forbidden_package(ORDER, module, guard.project_map)
        assert found is not None and found.message.endswith(f"(imported as '{shown}')"), module


def test_check_dependency_reads_a_bare_target_from_a_cpp_source_as_an_include(tmp_path):
    """Follow-up item 27: from a C++ source, a bare target with a header suffix or a / is an include, resolved through
    the include roots (app/infra/repo.h names include/app/infra/repo.h), and shown as written; a target with a
    backslash stays a path (mutant: the path branch for a bare target)"""
    from headrace.tools import get_all_tools
    tool = next(t for t in get_all_tools() if t.get_name() == "check_dependency")
    guard = _guard(tmp_path, PACKAGES)
    for target, layer, forbidden, shown in (
            ("app/infra/repo.h", "infrastructure", True, None),
            ("app/domain/order.h", "domain", False, None),
            ("boost/asio.hpp", "unknown", True, "no file may import the package 'boost' (imported as 'boost/asio.hpp')"),
            ("sqlite3.h", "unknown", True, "no file may import the package 'sqlite3' (imported as 'sqlite3.h')"),
            ("local:sqlite3.h", "unknown", True,
             "no file may import the package 'sqlite3' (imported as 'local:sqlite3.h')"),
            ("include/app/infra/repo.h", "infrastructure", True, None)):
        result = tool.execute_tool(guard, {"source": ORDER, "target": target})
        assert (result["target_layer"], result["is_forbidden"]) == (layer, forbidden), target
        assert result["target"] == target
        if shown:
            assert result["recommendation"] == shown, target
    result = tool.execute_tool(guard, {"source": ORDER, "target": "include\\app\\infra\\repo.h"})
    assert (result["target"], result["target_layer"]) == ("include/app/infra/repo.h", "infrastructure")


def test_check_dependency_reads_a_bare_part_or_inc_target_as_an_include(tmp_path):
    """Follow-up item 27 extension: a bare target with a part suffix (.ipp, .inl, .tpp, .tcc) or .inc from a C++ source
    is an include too, resolved through the include roots (the part or .inc file below include/ takes its layer); a
    bare x stays a module name (mutant: header suffixes alone)"""
    from headrace.tools import get_all_tools
    tool = next(t for t in get_all_tools() if t.get_name() == "check_dependency")
    files = {**PACKAGES, "include/repo.ipp": "", "include/repo.inl": "", "include/repo.tpp": "",
             "include/repo.tcc": "", "include/spin.inc": "",
             ".headrace/rules.yaml": LAYER_RULES.replace("include/app/infra/**", "include/**")}
    guard = _guard(tmp_path, files)
    assert guard._checker.dep_checker.layer_of("include/repo.ipp") == "infrastructure"
    for target in ("repo.ipp", "repo.inl", "repo.tpp", "repo.tcc", "spin.inc"):
        result = tool.execute_tool(guard, {"source": ORDER, "target": target})
        assert (result["target"], result["target_layer"], result["is_forbidden"]) == (
            target, "infrastructure", True), target
    from headrace.tools.check_tools import _is_cpp_include
    assert _is_cpp_include("x.ipp") and _is_cpp_include("x.inc") and not _is_cpp_include("x")
    # review round 1, tdd L9: the suffix is read without regard to case
    assert _is_cpp_include("FOO.H") and _is_cpp_include("Detail.IPP") and _is_cpp_include("SPIN.INC")


def test_forbidden_packages_read_includes_written_with_dot_segments(tmp_path):
    """behaviour-B round 1, finding 4: an include written with ./ or ../ is compared by its path normalized, leading
    .. components dropped, as its plain form is (mutant: the first written component, . or .., matches nothing)"""
    files = {"CMakeLists.txt": "project(p CXX)\n",
             ".headrace/rules.yaml": "forbidden_packages: [third_party, sqlite3, legacy]\n",
             "src/o.cpp": ('#include "../third_party/zlib/zlib.h"\n#include "./sqlite3.h"\n'
                           '#include "../../legacy/old.h"\n#include "third_party/zlib/zlib.h"\nint f() { return 0; }\n'),
             "third_party/zlib/zlib.h": "int z();\n"}
    guard = _guard(tmp_path, files)
    assert _packages(guard.check_file("src/o.cpp")) == [
        (1, "no file may import the package 'third_party' (imported as '\"../third_party/zlib/zlib.h\"')"),
        (2, "no file may import the package 'sqlite3' (imported as '\"./sqlite3.h\"')"),
        (3, "no file may import the package 'legacy' (imported as '\"../../legacy/old.h\"')"),
        (4, "no file may import the package 'third_party' (imported as '\"third_party/zlib/zlib.h\"')"),
    ]
    checker = guard._checker.dep_checker
    assert checker.forbidden_package("src/o.cpp", "local:./sqlite3.h", guard.project_map) is not None


def test_the_check_dependency_schema_names_the_cpp_include_forms():
    """behaviour-B round 1, finding 5: a client learns that a C++ target is an include, as written or as recorded
    (mutant: the old description, a bare boost/asio.hpp takes the path branch)"""
    from headrace.tools import get_all_tools
    tool = next(t for t in get_all_tools() if t.get_name() == "check_dependency")
    described = tool.get_tool_schema()["inputSchema"]["properties"]["target"]["description"]
    for form in ('"x.h"', "<x>", "local:x.h", "system:x"):
        assert form in described


def test_package_names_of_cpp_includes_are_valid_entries():
    assert _valid_package_name("windows") and _valid_package_name("boost") and _valid_package_name("QtCore")


# ---------- without scan results, with a scope ----------

def test_without_scan_results_the_index_is_read_from_disk(tmp_path):
    """The disk index without a scan (mutant: no cpp entry in FAMILY_INDEXES, nothing resolves)"""
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard._checker.check_new_code(ORDER, ORDER_CODE, {})) == [
        (3, _forbidden('"app/infra/repo.h"')), (5, _forbidden("<app/infra/cache.h>"))]


SCOPED = {**LAYERED, ".headrace/rules.yaml": LAYER_RULES + 'scope: ["src/domain/**"]\n'}


def _touch(path: Path) -> None:
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))


def test_scoped_and_unscoped_results_agree(tmp_path):
    """The C# 5.28 shape: a scope leaves the headers out of the scan, and the includes of the checked files resolve
    against every C++ file and build file on disk all the same"""
    scoped = _guard(tmp_path / "scoped", SCOPED)
    unscoped = _guard(tmp_path / "unscoped", LAYERED)
    assert {entry["path"] for entry in scoped.project_map["files"]} == {ORDER}
    assert _dependency(scoped.check_file(ORDER)) == _dependency(unscoped.check_file(ORDER))
    assert _dependency(scoped.check_file(ORDER)) == [
        (3, _forbidden('"app/infra/repo.h"')), (5, _forbidden("<app/infra/cache.h>"))]


def test_a_new_cmakelists_outside_the_scope_is_read_again(tmp_path):
    """R18: with a scope, the disk index follows the CMakeLists.txt files: a new src/infra/CMakeLists.txt makes
    src/infra a CMake-directory root, so "repo2.h", two suffix matches before, resolves to src/infra/repo2.h
    (mutant: the CMakeLists.txt files left out of the watched build files)"""
    files = {**SCOPED, ORDER: '#include "repo2.h"\n', "src/infra/repo2.h": "#pragma once\n",
             "other/repo2.h": "#pragma once\n"}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file(ORDER)) == []
    cmake = tmp_path / "src/infra/CMakeLists.txt"
    cmake.write_text("add_library(infra repo.cpp)\n", encoding="utf-8")
    _touch(cmake)
    assert _dependency(guard.check_file(ORDER)) == [(1, _forbidden('"repo2.h"'))]
