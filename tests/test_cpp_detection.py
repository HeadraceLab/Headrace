"""C++ project detection, the C++ extensions, the outside-project note and the scan scope (design 2.1).

The walks detection shares: _source_file_within(project_path, suffixes, levels) finds a source of the given suffixes
within so many directory levels of the root (the root is level 0), skipping what a scan skips and stopping at the
first hit (the Swift marker's walk is a call of it, its manifests left out); _build_file_below(project_path,
build_files, accept=None) finds a build file one or two levels below the root that accept(path) admits.
"""
import time
from pathlib import Path

import pytest

from headrace.languages import SWIFT_SUFFIXES
from headrace import detection
from headrace.utils import _build_file_below, _source_file_within, _swift_file_within, detect_language


def _write(root: Path, files) -> Path:
    for rel in files:
        text = files[rel] if isinstance(files, dict) else ""
        path = root / rel
        if rel.endswith("/"):
            path.mkdir(parents=True, exist_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- the shared walks (design 2.14, item 2) ----------

def test_source_file_within_counts_levels_and_suffixes(tmp_path):
    """Mutant: a walk one level too deep or too shallow, or one that ignores the suffixes, fails a line"""
    assert _source_file_within(_write(tmp_path / "a", ["x/y/z/a.cc"]), (".cc",), 3, gitignore=None) is True
    assert _source_file_within(_write(tmp_path / "b", ["w/x/y/z/a.cc"]), (".cc",), 3, gitignore=None) is False
    assert _source_file_within(_write(tmp_path / "c", ["x/a.cc"]), (".cpp",), 3, gitignore=None) is False
    assert _source_file_within(_write(tmp_path / "d", ["node_modules/a.cc"]), (".cc",), 3, gitignore=None) is False
    assert _source_file_within(_write(tmp_path / "e", ["a.cc/"]), (".cc",), 3, gitignore=None) is False


def test_the_swift_walk_is_a_call_of_the_shared_walk(tmp_path):
    """Manifests stay out of the Swift walk (A-5)"""
    assert _swift_file_within(_write(tmp_path / "a", ["A/Package.swift"]), 3, gitignore=None) is False
    assert _source_file_within(_write(tmp_path / "b", ["A/Package.swift"]), SWIFT_SUFFIXES, 3, gitignore=None) is True
    assert _swift_file_within(_write(tmp_path / "c", ["A/B/C/x.swift"]), 3, gitignore=None) is True


def test_build_file_below_takes_an_accept_predicate(tmp_path):
    """Mutant: an accept predicate that is ignored lets the rejected solution count"""
    root = _write(tmp_path, {"vc/A.sln": "no", "vc/B/C.sln": "yes"})
    assert _build_file_below(root, ("*.sln",), gitignore=None) is True
    # accept is handed the path relative to the project's root (brief w75, ruling 1), never one joined to it
    assert _build_file_below(root, ("*.sln",), accept=lambda path: (root / path).read_text() == "yes",
                             gitignore=None) is True
    assert _build_file_below(root, ("*.sln",), accept=lambda path: False, gitignore=None) is False


# ---------- extensions, family, predicates (design 2.1) ----------

from headrace import Headrace  # noqa: E402
from headrace.checkers.base import is_code_file, language_for_path  # noqa: E402
from headrace.languages import (CPP_HEADER_SUFFIXES, CPP_MARKER_SUFFIXES, CPP_MODULE_SUFFIXES,  # noqa: E402
                              CPP_PART_SUFFIXES, CPP_SHARED_SUFFIXES, CPP_SOURCE_SUFFIXES, CPP_SUFFIXES, EXTENSION_MAP,
                              family_suffixes, is_cpp_header, is_cpp_module_unit, is_cpp_part, language_family,
                              note_suffixes)

CPP_NOTE = "all checks (the project language is {language}; set --language cpp to check C++ files)"


def test_the_cpp_suffixes_and_family():
    assert CPP_SOURCE_SUFFIXES == (".cpp", ".cc", ".cxx", ".c++", ".cp")
    assert CPP_HEADER_SUFFIXES == (".hpp", ".hh", ".hxx", ".h++", ".h")
    assert CPP_PART_SUFFIXES == (".ipp", ".inl", ".tpp", ".tcc")
    assert CPP_MODULE_SUFFIXES == (".cppm", ".ixx")
    assert CPP_SUFFIXES == CPP_SOURCE_SUFFIXES + CPP_HEADER_SUFFIXES + CPP_PART_SUFFIXES + CPP_MODULE_SUFFIXES
    assert EXTENSION_MAP["cpp"] == set(CPP_SUFFIXES)
    assert CPP_MARKER_SUFFIXES == tuple(s for s in CPP_SUFFIXES if s != ".h")
    assert CPP_SHARED_SUFFIXES == (".h", ".ipp", ".inl", ".tpp", ".tcc")
    assert language_family("cpp") == "cpp" and family_suffixes("cpp") == set(CPP_SUFFIXES)
    assert note_suffixes("cpp") == set(CPP_SUFFIXES) - set(CPP_SHARED_SUFFIXES)
    assert note_suffixes("go") == {".go"} and note_suffixes("swift") == {".swift"}
    assert ".c" not in CPP_SUFFIXES and ".cu" not in CPP_SUFFIXES and ".mm" not in CPP_SUFFIXES


@pytest.mark.parametrize("path,header,part,module", [
    ("a.h", True, False, False), ("a.hpp", True, False, False), ("x/a.HH", True, False, False),
    ("a.ipp", False, True, False), ("a.tcc", False, True, False), ("a-inl.h", True, False, False),
    ("a.cppm", False, False, True), ("a.ixx", False, False, True), ("a.cpp", False, False, False),
])
def test_the_predicates(path, header, part, module):
    assert is_cpp_header(path) is header and is_cpp_part(path) is part and is_cpp_module_unit(path) is module


@pytest.mark.parametrize("rel", ["a.cpp", "a.cc", "a.cxx", "a.c++", "a.cp", "a.hpp", "a.hh", "a.hxx", "a.h++", "a.h",
                                 "a.ipp", "a.inl", "a.tpp", "a.tcc", "a.cppm", "a.ixx"])
def test_every_cpp_suffix_is_a_code_file_of_a_cpp_project(rel):
    assert language_for_path(rel, "cpp") == "cpp" and is_code_file(rel, "cpp")
    assert language_for_path(rel, "python") is None


@pytest.mark.parametrize("rel", ["a.c", "a.cu", "a.cuh", "a.mm", "a.m", "a.mpp"])
def test_no_cpp_source(rel):
    assert language_for_path(rel, "cpp") is None


@pytest.mark.parametrize("marker,language", [("pyproject.toml", "python"), ("Package.swift", "swift"),
                                             ("go.mod", "go")])
def test_a_cpp_file_in_another_project_lists_the_cpp_note_but_h_and_parts_do_not(tmp_path, marker, language):
    """D19: a .h in a Python C extension, a Swift bridging header or a cgo package, and a part anywhere, get no C++
    note; a module unit does. Mutant: the note keyed on family_suffixes gives .h the note. Since decision D8 of
    2026-11-12 the .h lists that it is checked as C++ only in a C++ project, and since D8.6 a part says the same of its
    own extension"""
    root = _write(tmp_path, {marker: "", "ext/a.cpp": "int f() {}\n", "ext/a.h": "int f();\n",
                             "ext/a.ipp": "", "ext/m.cppm": "export module m;\n", "Sources/A/x.swift": "",
                             "x.go": "package x\n"})
    guard = Headrace(str(root))
    assert guard.language == language
    for rel in ("ext/a.cpp", "ext/m.cppm"):
        assert guard.check_file(rel).skipped_checks == [CPP_NOTE.format(language=language)]
        assert guard.skipped_checks(rel, "") == [CPP_NOTE.format(language=language)]
    h_note = "all checks (a .h file is checked as C++ only in a C++ project)"
    part_note = "all checks (a .ipp file is checked as C++ only in a C++ project)"
    for rel, expected in (("ext/a.h", [h_note]), ("ext/a.ipp", [part_note])):
        assert guard.check_file(rel).skipped_checks == expected
        assert guard.skipped_checks(rel, "") == expected


# ---------- markers and order (design 2.1: D1, P1, P2, R12, R13) ----------

from headrace.source_walk import CPP_BUILD_FILES, CPP_GENERIC_BUILD_FILES, CPP_STRONG_BUILD_FILES  # noqa: E402
from headrace.utils import DETECTION_ORDER, _names_vcxproj  # noqa: E402

VCXPROJ_SLN = ('Microsoft Visual Studio Solution File, Format Version 12.00\r\n'
               'Project("{8BC9CEB8-8B4A-11D0-8D11-00A0C91BC942}") = "detours", "detours.vcxproj", "{37489709}"\r\n'
               'EndProject\r\n')
CSPROJ_SLN = ('Project("{FAE04EC0-301F-11D3-BF4B-00C04F79EFBC}") = "App", "App\\App.csproj", "{1}"\n'
              'EndProject\n')


def test_the_build_file_lists():
    assert CPP_STRONG_BUILD_FILES == ("CMakeLists.txt", "meson.build", "vcpkg.json", "conanfile.txt", "conanfile.py",
                                      "compile_commands.json", "*.vcxproj", "*.sln", "*.slnx")
    assert CPP_GENERIC_BUILD_FILES == ("Makefile", "GNUmakefile", "BUILD", "BUILD.bazel", "WORKSPACE", "MODULE.bazel")
    assert CPP_BUILD_FILES == CPP_STRONG_BUILD_FILES + CPP_GENERIC_BUILD_FILES


@pytest.mark.parametrize("marker", ["CMakeLists.txt", "meson.build", "vcpkg.json", "conanfile.txt", "conanfile.py",
                                    "compile_commands.json", "App.vcxproj", "Makefile", "GNUmakefile", "BUILD",
                                    "BUILD.bazel", "WORKSPACE", "MODULE.bazel"])
@pytest.mark.parametrize("source", ["src/a.cpp", "a/b/c/x.cc", "lib/a.hpp", "a.cp", "a/x.ipp", "m/a.cppm",
                                    "include/a.hh"])
def test_cpp_markers(tmp_path, marker, source):
    """P1: every CPP_SUFFIXES suffix but .h counts as a marker source, parts included"""
    assert detect_language(_write(tmp_path, [marker, source]), gitignore=None) == "cpp"


@pytest.mark.parametrize("files", [
    ["CMakeLists.txt", "a/b/c/d/x.cc"],          # deeper than three levels
    ["CMakeLists.txt", "include/a.h"],            # .h alone is no C++ source
    ["CMakeLists.txt", "src/a.c"],                # a C project
    ["CMakeLists.txt", "node_modules/a/x.cc"],    # a directory a scan skips
    ["Makefile", "src/main.c"],
    ["CMakeLists.txt/", "src/a.cpp/"],            # directories, no files
])
def test_no_cpp_marker(tmp_path, files):
    assert detect_language(_write(tmp_path, files), gitignore=None) == "python"


@pytest.mark.parametrize("files, expected", [
    (["CMakeLists.txt", "src/X.CPP"], "python"),                       # an upper-case suffix is not scanned: no marker
    (["Makefile", "lib/Widget.HPP"], "python"),
    (["CMakeLists.txt", "go.mod", "src/X.CPP"], "go"),
    (["CMakeLists.txt", "main.c", "third_party/gtest/x.cc"], "python"),  # vendored C++ only: a C project
    (["CMakeLists.txt", "main.c", "external/a/b.cpp"], "python"),
    (["CMakeLists.txt", "x/third_party/a.cc"], "cpp"),                 # third_party below the root is no vendored dir
    (["CMakeLists.txt", "third_party/gtest/x.cc", "src/a.cc"], "cpp"),
    (["Package.swift", "CMakeLists.txt", "third_party/a.cpp"], "swift"),
])
def test_the_cpp_marker_walk_reads_the_scanned_suffixes_and_passes_vendored_code_over(tmp_path, files, expected):
    """behaviour-A round 1, low 13, and Addendum 11 item 3: the marker walk counts only the suffixes the scan
    collects, compared as written (the scan leaves X.CPP out, so it marks nothing); a C library that vendors
    googletest under third_party/ holds no C++ source of its own (mutants: a case-folding comparison; vendored paths
    counted)"""
    assert detect_language(_write(tmp_path, files), gitignore=None) == expected
    from headrace.source_walk import walk_source_files
    from headrace.languages import CPP_SUFFIXES
    scanned = set(walk_source_files(tmp_path, set(CPP_SUFFIXES), gitignore=None))
    assert not any(path.endswith((".CPP", ".HPP")) for path in scanned)


def test_a_solution_marks_cpp_only_when_it_names_a_vcxproj(tmp_path):
    """P2: the project path's extension decides; no GUID is read. Mutant: _names_vcxproj reading .csproj fails"""
    assert detect_language(_write(tmp_path / "a", {"App.sln": VCXPROJ_SLN, "src/a.cpp": ""}), gitignore=None) == "cpp"
    assert detect_language(_write(tmp_path / "b", {"App.sln": "Project(\"{X}\") = \"a\", \"a.vcxitems\", \"{1}\"\n",
                                                   "src/a.cpp": ""}), gitignore=None) == "python"
    assert detect_language(_write(tmp_path / "c", {"App.slnx": '<Solution><Project Path="d/d.vcxproj" /></Solution>',
                                                   "src/a.cpp": ""}), gitignore=None) == "cpp"
    # A solution naming both a .csproj and a .vcxproj stays C# (C# comes first)
    assert detect_language(_write(tmp_path / "d", {"App.sln": CSPROJ_SLN + VCXPROJ_SLN, "src/a.cpp": ""}), gitignore=None) == "csharp"
    assert _names_vcxproj(tmp_path / "a", str(tmp_path / "a" / "App.sln")) \
        and not _names_vcxproj(tmp_path / "d", str(tmp_path / "d" / "missing.sln"))


def test_the_order_puts_the_strong_cpp_markers_after_swift_and_the_generic_ones_last():
    assert [language for language, _ in DETECTION_ORDER] == [
        "python", "csharp", "swift", "cpp", "php", "r", "javascript", "go", "kotlin", "java", "rust", "php", "r",
        "cpp"]


@pytest.mark.parametrize("other,expected", [
    ("pyproject.toml", "python"), ("App.csproj", "csharp"), ("package.json", "cpp"), ("go.mod", "cpp"),
    ("Cargo.toml", "cpp"), ("pom.xml", "cpp"), ("build.gradle.kts", "cpp"), ("composer.json", "cpp"),
])
def test_cmake_against_the_other_markers(tmp_path, other, expected):
    """R12: CMakeLists.txt with C++ sources beats package.json, go.mod, the Gradle and Maven files and Cargo.toml; a
    Python marker beside it stays Python (pybind11)"""
    assert detect_language(_write(tmp_path, ["CMakeLists.txt", "src/a.cpp", other]), gitignore=None) == expected


@pytest.mark.parametrize("other,expected", [
    ("package.json", "javascript"), ("go.mod", "go"), ("pom.xml", "java"), ("Cargo.toml", "rust"),
    ("build.gradle", "java"), ("composer.json", "php"),
])
@pytest.mark.parametrize("generic", ["Makefile", "BUILD.bazel", "WORKSPACE"])
def test_a_generic_marker_leaves_the_project_to_another_language(tmp_path, other, expected, generic):
    """R12: a root Makefile or Bazel file beside another language's marker leaves the project to that language,
    with or without a C++ source. Mutant: the generic entry placed with the strong one fails"""
    files = {generic: "", other: "{}" if other == "composer.json" else ""}
    assert detect_language(_write(tmp_path / "plain", files), gitignore=None) == expected
    assert detect_language(_write(tmp_path / "mixed", dict(files, **{"src/a.cc": ""})), gitignore=None) == expected


def test_detours_shape_is_detected_by_its_root_makefile(tmp_path):
    """R13: a root nmake Makefile with src/*.cpp"""
    assert detect_language(_write(tmp_path, {"Makefile": "", "src/detours.cpp": "", "vc/Detours.sln": VCXPROJ_SLN}), gitignore=None) \
        == "cpp"


# ---------- Swift's Package.swift change (D1) ----------

def test_package_swift_counts_unless_cpp_sources_lie_within_three_levels_and_no_swift_source_does(tmp_path):
    """nlohmann/json: a root Package.swift beside C++ sources only, with a CMakeLists.txt, is C++; every other root
    Package.swift keeps its meaning on main (regression round 1, finding 1: a package whose .swift files lie deeper,
    a fresh package with none). Mutant: the manifest needs a .swift source within three levels"""
    def detect(name, files):
        return detect_language(_write(tmp_path / name, files), gitignore=None)

    assert detect("json", ["Package.swift", "CMakeLists.txt", "include/nlohmann/json.hpp"]) == "cpp"
    assert detect("json-deep-swift", ["Package.swift", "CMakeLists.txt", "src/a.cpp", "A/B/C/D/x.swift"]) == "cpp"
    assert detect("bare", ["Package.swift"]) == "swift"
    assert detect("swift", ["Package.swift", "Sources/A/a.swift"]) == "swift"
    assert detect("manifests", ["Package.swift", "Package@swift-5.9.swift"]) == "swift"
    assert detect("deep", ["Package.swift", "Sources/App/Feature/Sub/x.swift"]) == "swift"
    assert detect("both", ["Package.swift", "CMakeLists.txt", "src/a.cpp", "Sources/A/a.swift"]) == "swift"
    assert detect("deep-cpp", ["Package.swift", "CMakeLists.txt", "a/b/c/d/x.cpp"]) == "swift"
    assert detect("c-only", ["Package.swift", "CMakeLists.txt", "src/a.c", "include/a.h"]) == "swift"


def test_a_package_swift_of_cpp_sources_alone_marks_cpp_as_a_strong_marker(tmp_path):
    """Follow-up item 26: a root Package.swift with a C++ source and no .swift file within three directory levels
    (the case the Swift marker passes over) is a strong C++ marker, with no C++ build file in the root; a Python
    marker still comes first, and a C source alone (.c, .h) marks nothing. Mutant: the Package.swift case left out of
    the strong markers"""
    def detect(name, files):
        return detect_language(_write(tmp_path / name, files), gitignore=None)

    assert detect("json-alone", ["Package.swift", "src/a.cc"]) == "cpp"
    assert detect("spm-cpp", ["Package.swift", "Sources/a/x.cpp", "Sources/a/include/x.h"]) == "cpp"
    assert detect("beside-js", ["Package.swift", "package.json", "src/a.cc"]) == "cpp"
    assert detect("beside-py", ["Package.swift", "pyproject.toml", "src/a.cc"]) == "python"
    assert detect("c-alone", ["Package.swift", "src/a.c", "include/a.h"]) == "swift"
    assert detect("vendored", ["Package.swift", "third_party/x/a.cc"]) == "swift"
    assert detect("with-swift", ["Package.swift", "src/a.cc", "Sources/A/a.swift"]) == "swift"
    # review round 1, tdd L8: .swift files deeper than three levels beside a C++ source within them mark C++
    assert detect("deeper-swift", ["Package.swift", "Sources/App/Core/Deep/x.swift", "src/a.cpp"]) == "cpp"


# ---------- fallbacks ----------

@pytest.mark.parametrize("files,expected", [
    (["main.cpp"], "cpp"), (["main.cc"], "cpp"), (["main.cxx"], "cpp"), (["main.hpp"], "python"),
    (["src/Makefile", "src/main.cpp"], "cpp"),            # Stockfish
    (["vc/Detours.sln", "src/a.cpp"], "cpp"),             # the solution fallback (fixture only)
    (["a/b/CMakeLists.txt", "a/b/x.cc"], "cpp"),
    (["src/Makefile", "src/main.c"], "python"),           # no C++ source
    (["a/b/c/Makefile", "a/x.cc"], "python"),             # three levels down
    (["src/App/App.csproj", "src/Makefile", "src/a.cpp"], "csharp"),
    (["ios/Package.swift", "ios/Sources/a.swift", "src/Makefile", "src/a.cpp"], "swift"),
])
def test_the_fallbacks(tmp_path, files, expected):
    content = {rel: VCXPROJ_SLN if rel.endswith(".sln") else "" for rel in files}
    assert detect_language(_write(tmp_path, content), gitignore=None) == expected


def test_a_solution_below_the_root_counts_only_when_it_names_a_vcxproj(tmp_path):
    assert detect_language(_write(tmp_path, {"vc/A.sln": CSPROJ_SLN.replace(".csproj", ".vbproj"),
                                             "src/a.cpp": ""}), gitignore=None) == "python"


def test_the_docstring_names_both_cpp_entries_and_the_fallbacks():
    doc = " ".join(detection.__doc__.split())
    assert "C++ (CMakeLists.txt, meson.build, vcpkg.json, conanfile.txt, conanfile.py, compile_commands.json, a " \
           "*.vcxproj, or a *.sln or *.slnx that names a .vcxproj" in doc
    assert "a Makefile, GNUmakefile, BUILD, BUILD.bazel, WORKSPACE or MODULE.bazel" in doc
    assert ".cpp, .cc or .cxx files in the root mean C++" in doc


@pytest.mark.parametrize("marker", ["CMakeLists.txt", "Makefile"])
def test_the_marker_walk_stops_early_and_is_bounded(tmp_path, marker):
    root = _write(tmp_path, [marker] + [f"d{i}/e/f/g/h.txt" for i in range(300)] + ["z/a.cc"])
    start = time.perf_counter()
    assert detect_language(root, gitignore=None) == "cpp"
    assert time.perf_counter() - start < 2.0


def test_a_large_solution_is_read_bounded(tmp_path):
    root = _write(tmp_path, {"src/a.cpp": ""})
    (root / "Big.sln").write_text("x" * (1 << 20) + "\n" + VCXPROJ_SLN, encoding="utf-8")
    start = time.perf_counter()
    assert detect_language(root, gitignore=None) == "python"   # larger than 1 MB: not read
    assert time.perf_counter() - start < 2.0
    (root / "Big.sln").write_text("Project(\"{X}\") = \"a\", \"" + "a" * 900_000, encoding="utf-8")
    start = time.perf_counter()
    assert detect_language(root, gitignore=None) == "python"
    assert time.perf_counter() - start < 2.0


# ---------- the CHANGELOG entry on projects of other languages (regression round 1, low 3) ----------

@pytest.mark.parametrize("other, expected", [
    ("package.json", "cpp"), ("go.mod", "cpp"), ("build.gradle.kts", "cpp"), ("pom.xml", "cpp"), ("Cargo.toml", "cpp"),
    ("composer.json", "cpp"), ("pyproject.toml", "python")])
def test_the_changelog_cases_of_other_languages_beside_a_root_cmakelists(tmp_path, other, expected):
    text = '{"autoload": {"psr-4": {"A\\\\": "src/"}}}' if other == "composer.json" else ""
    root = _write(tmp_path, {"CMakeLists.txt": "", "native/addon.cc": "", other: text})
    assert detect_language(root, gitignore=None) == expected
    from headrace import Headrace
    assert Headrace(str(root), language="go").language == "go"  # --language sets the project language as before


def test_the_changelog_names_the_detection_cases():
    from pathlib import Path
    changelog = (Path(__file__).resolve().parent.parent / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    entry = next(line for line in changelog.splitlines()
                 if line.startswith("- Projects of other languages beside a C++ build file:"))
    for phrase in ("`package.json`, `go.mod`, a Gradle or Maven build file, `Cargo.toml`, or a `composer.json` with an "
                   "`autoload` or `autoload-dev` table", "is now detected as C++",
                   "a project whose root holds a `Makefile` or Bazel file and a C++ source but no other language's "
                   "marker", "a C++ source counts by its extension as written (`X.CPP` is not scanned and marks nothing)",
                   "`--language` or `HEADRACE_LANGUAGE` sets the project language as before"):
        assert phrase in entry, phrase
