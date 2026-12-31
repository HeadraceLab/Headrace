"""The "Supported languages" section of README.md describes the C++ support the way the code behaves: the table row,
the parsing, family, detection and mixed-projects paragraphs (split out of tests/test_cpp_docs.py, whose module
docstring describes the whole guard)."""
import re

from headrace import Headrace, detection
from headrace.checkers.base import language_family
from headrace.checkers.patterns import ForbiddenPatternChecker
from headrace.cpp_projects import CONVENTIONAL_ROOTS, cpp_project_model, database_candidates
from headrace.cpp_symbols import cpp_symbols
from headrace.languages import (CPP_HEADER_SUFFIXES, CPP_MODULE_SUFFIXES, CPP_PART_SUFFIXES, CPP_SOURCE_SUFFIXES,
                              EXTENSION_MAP)
from headrace.source_walk import CPP_VENDORED_DIRS, is_cpp_vendored_path
from headrace.utils import DETECTION_ORDER, detect_language
from _cpp_docs import (NO_TESTS, OUTSIDE_NOTE, SLN_CSPROJ, SLN_VCXPROJ, _cells, _cpp_project, _paragraph,
                       _readme_languages, _write)
from test_cpp_docs import _line


# ---------- Supported languages ----------

def test_the_language_row_gives_the_extensions_and_the_markers(tmp_path):
    cells = _cells(_line(_readme_languages(), "| C++ |"))
    assert re.findall(r"`(\.[a-z+]+)`", cells[1]) == list(CPP_SOURCE_SUFFIXES + CPP_HEADER_SUFFIXES
                                                          + CPP_PART_SUFFIXES + CPP_MODULE_SUFFIXES)
    assert set(EXTENSION_MAP["cpp"]) == set(CPP_SOURCE_SUFFIXES + CPP_HEADER_SUFFIXES + CPP_PART_SUFFIXES
                                            + CPP_MODULE_SUFFIXES)
    assert cells[2].startswith("`CMakeLists.txt`, `meson.build`, `vcpkg.json`, `conanfile.txt`, `conanfile.py`, "
                               "`compile_commands.json`, a `*.vcxproj`, or a `*.sln` or `*.slnx` that names a "
                               "`.vcxproj`, with a C++ source within three directory levels, or a `Package.swift` "
                               "with such a source and no `.swift` file within those levels (these come directly "
                               "after the Swift markers)")
    assert cells[3] == _cells(_line(_readme_languages(), "| Swift |"))[3]
    assert language_family("cpp") == "cpp"
    for name, files in (("cmake", {"CMakeLists.txt": "", "src/a.cc": ""}), ("meson", {"meson.build": "", "a.cpp": ""}),
                        ("vcpkg", {"vcpkg.json": "{}", "src/a.cxx": ""}), ("conan", {"conanfile.py": "", "a/b/c/x.cc": ""}),
                        ("db", {"compile_commands.json": "[]", "x.ipp": ""}), ("vcx", {"App.vcxproj": "", "a.cppm": ""}),
                        ("sln", {"App.sln": SLN_VCXPROJ, "App/a.cp": ""}),
                        ("spm", {"Package.swift": "", "src/a.cc": ""})):
        assert detect_language(_write(tmp_path / name, files), gitignore=None) == "cpp", name
    # A header alone, or a source four levels down, makes no C++ marker
    assert detect_language(_write(tmp_path / "h", {"CMakeLists.txt": "", "include/a.h": ""}), gitignore=None) != "cpp"
    assert detect_language(_write(tmp_path / "deep", {"CMakeLists.txt": "", "a/b/c/d/x.cc": ""}), gitignore=None) != "cpp"


def test_the_parsing_paragraph_describes_cpp():
    parsing = _paragraph("Python is always parsed")
    for phrase in ("C++ is parsed the same way: line and block comments (a `//` comment continued by a `\\` at the end "
                   "of its line included), the text of strings, raw strings (`R\"x(...)x\"`), and character literals "
                   "(a `'` inside a number, as in `1'000'000`, is a digit separator), the text of preprocessor "
                   "directives after their name (the operand of an `#include` keeps its quotes or angle brackets), and "
                   "`#if 0` groups up to their `#else`, `#elif`, or `#endif` are masked first, a lone CR counting as a "
                   "line break",
                   "then types, functions, constants, macros, includes, namespaces, and test heads such as "
                   "`TEST(Suite, Name)` are recognized with regex-based rules (see \"C++ recognition is approximate\" "
                   "under \"Known limitations\")",
                   "with or without `tree-sitter`, the same rules give the same functions, types, and includes, and "
                   "tree-sitter provides the function length (lines), the duplicate bodies, and the nesting depth of C++ functions with a body, and the methods per class of their types (off by default), read after export, "
                   "specifier, and tail macro words and SAL annotations are blanked."):
        assert phrase in parsing, phrase
    assert parsing.index("Swift is parsed the same way") < parsing.index("C++ is parsed the same way")
    # The masking, run: what is masked hides its fake functions, the rest is read
    symbols = cpp_symbols('// a comment \\\nvoid hidden1() {}\nconst char* const s = "void hidden2() {}";\n'
                          'auto r = R"x(void hidden3() {} )" )x";\nchar c = \'{\';\nint n = 1\'000\'000;\n'
                          '#define MAC(x) { x; }\n#if 0\nvoid hidden4() {\n#else\nvoid kept() {}\n#endif\n'
                          'class Widget {};\rvoid afterCr() {}\rnamespace app::core { constexpr int kMax = 1; }\n'
                          'enum class Color { Red };\n#include "app/widget.h"\n#include <vector>\n'
                          'TEST(Suite, Name) { }\nvoid after() {}\n')
    assert [(f.name, f.kind) for f in symbols.functions] == [("kept", "function"), ("afterCr", "function"),
                                                             ("Suite.Name", "test"), ("after", "function")]
    assert [t.name for t in symbols.types] == ["Widget", "Color"]
    assert [(c.name, c.kind) for c in symbols.constants] == [("s", "const"), ("MAC", "macro"),
                                                             ("kMax", "constexpr"), ("Red", "enumerator")]
    assert [i.path for i in symbols.includes] == ["local:app/widget.h", "system:vector"]
    assert symbols.namespaces == ["app::core"]


FAMILY_PHRASES = (
    "a C++ project scans and checks its sources (`.cpp`, `.cc`, `.cxx`, `.c++`, `.cp`), headers "
    "(`.hpp`, `.hh`, `.hxx`, `.h++`, `.h`), parts (`.ipp`, `.inl`, `.tpp`, `.tcc`, which a header "
    "includes), and module units (`.cppm`, `.ixx`), and each file records its namespace, the first "
    "namespace it opens, or the name of its `export module` line.",
    "A file below `third_party`, `third-party`, `thirdparty`, `external`, `extern`, `deps`, `vendor`, "
    "or `subprojects` as the first directory of its project-relative path, and an amalgamation (a file "
    "below a root `single_include` directory, or named `*_amalgamated.*`, `*-all.cc`, `*-all.cpp`, "
    "`*-all.h`, or `*-all.hpp`), is vendored: it is scanned, its file length is checked (an amalgamation's, which is a "
    "generated file, aside), and an include "
    "of it points to it with its layer, while naming, duplicate detection, the test-file check, and the "
    "dangerous calls leave it out (the custom patterns apply to it).",
    "Includes resolve through include roots: the include directories of the first "
    "`compile_commands.json` found (at the project root, in `build/` or `out/build/`, in a directory "
    "directly below the root, or in a directory below `build/` or `out/build/`), then `include`, `src`, "
    "`source`, and `lib` where they exist, then the project root, and, for a quoted include, the other "
    "directories on the way from a scanned C++ file up to the root that hold a `CMakeLists.txt` (see "
    "section 2 of [CONFIG.md](../CONFIG.md)).",
    "Every C++ file of the project sees every other, since no build targets are read.",
    "A header and the source of its stem form a pair (the source in the header's directory, or at the "
    "header's path with its `include` directory replaced by `src`, `source`, or `lib`), which the "
    "test-file check judges through the source; the pair is a dependency through the includes the "
    "source writes.",
    "The scan leaves out, in projects of every language, a directory that holds a `CMakeCache.txt` (a "
    "CMake build tree, whatever its name), `_deps`, `vcpkg_installed`, and `cmake-build-*` directories "
    "at any depth, and `x64`, `x86`, `Debug`, `Release`, and `obj` next to a `*.vcxproj` (the build "
    "output of a Visual C++ project), unless the directory holds a `*.vcxproj` of its own.")


def test_the_family_paragraph_describes_cpp(tmp_path):
    section = _readme_languages()
    family = _line(section, "C++ is a language family of its own:")
    assert section.index("Swift is a language family of its own:") < section.index(family)
    for phrase in FAMILY_PHRASES:
        assert phrase in family, phrase
    assert CPP_VENDORED_DIRS == ("third_party", "third-party", "thirdparty", "external", "extern", "deps", "vendor",
                                 "subprojects")
    assert CONVENTIONAL_ROOTS == ("include", "src", "source", "lib", ".")
    assert database_candidates(tmp_path)[:3] == ["compile_commands.json", "build/compile_commands.json",
                                                 "out/build/compile_commands.json"]
    root = _cpp_project(tmp_path / "p", {
        "src/a.cpp": '#include "third_party/x.h"\nvoid f() {}\n', "src/a.h": "void f();\n", "src/p.ipp": "",
        "src/m.cppm": "export module app.core;\n", "src/n.cc": "namespace app::ui { void g() {} }\n",
        "third_party/x.h": "int a;\n" * 12 + "void Bad_Name() {}\n", "include/third_party/y.h": "",
        "single_include/j.hpp": "", "src/gmock-all.cc": "", "tools/CMakeLists.txt": "", "tools/t.cc": "",
        "build/CMakeCache.txt": "", "build/gen.cpp": "", "mybuild/CMakeCache.txt": "", "mybuild/g.cpp": "",
        "x/_deps/d.cpp": "", "vcpkg_installed/v.cpp": "", "cmake-build-debug/c.cpp": "",
        "app/app.vcxproj": "", "app/x64/o.cpp": "", "app/Debug/o.cpp": "", "app/Release/o.cpp": "",
        "app/obj/o.cpp": "", "app/x86/o.cpp": "", "app/main.cpp": "int main() { return 0; }\n",
        "lib/x64/keep.cpp": "", "app/obj/own.vcxproj": ""},
        "size:\n  max_file_lines: 10\n" + NO_TESTS)
    guard = Headrace(str(root))
    files = {entry["path"]: entry for entry in guard.project_map["files"]}
    assert sorted(files) == ["app/main.cpp", "app/obj/o.cpp", "include/third_party/y.h", "lib/x64/keep.cpp",
                             "single_include/j.hpp", "src/a.cpp", "src/a.h", "src/gmock-all.cc", "src/m.cppm",
                             "src/n.cc", "src/p.ipp", "third_party/x.h", "tools/t.cc"]
    assert files["src/m.cppm"]["namespace"] == "app.core" and files["src/n.cc"]["namespace"] == "app::ui"
    assert [path for path, entry in files.items() if entry.get("vendored")] == [
        "single_include/j.hpp", "src/gmock-all.cc", "third_party/x.h"]
    assert is_cpp_vendored_path("third_party/x.h") and not is_cpp_vendored_path("include/third_party/y.h")
    vendored = guard.check_file("third_party/x.h")
    assert [v.type for v in vendored.violations] == ["size"]
    assert ("src/a.cpp", "third_party/x.h") in guard._checker.file_import_edges(guard.project_map)
    model = cpp_project_model(root, sorted(files))
    assert model["include_roots"] == ["include", "src", "lib", "."] and model["cmake_roots"] == ["tools"]
    # The pair is no edge of its own
    assert ("src/a.cpp", "src/a.h") not in guard._checker.file_import_edges(guard.project_map)


def test_vendored_files_skip_the_dangerous_calls_and_keep_custom_patterns(tmp_path):
    """Addendum 5 item 4, Addendum 7 item 2 [F1]"""
    checker = ForbiddenPatternChecker({"dangerous_calls": True,
                                       "custom": [{"id": "no-goto", "regex": "\\bgoto\\b", "message": "no goto"}]})
    found = checker.check("void f(const char* c) { system(c); goto end; end: ; }\n", "cpp",
                          file_path="third_party/lib/a.cpp")
    assert [v.message for v in found] == ["forbidden pattern 'no-goto': no goto"]


DETECTION_PHRASES = (
    "an Xcode project or workspace with no `.swift` file within those levels (a package manifest counts "
    "as none) marks no project, and a `Package.swift` with a C++ source and no `.swift` file within "
    "those levels marks C++ in the place of the C++ build files (so nlohmann/json, which ships a "
    "`Package.swift` beside its C++ sources, is no Swift project)",
    "a project whose root holds a `CMakeLists.txt`, `meson.build`, `vcpkg.json`, `conanfile.txt`, "
    "`conanfile.py`, `compile_commands.json`, or `*.vcxproj`, or a `*.sln` or `*.slnx` whose project "
    "entries name a `.vcxproj`, with a C++ source (a file with a C++ extension other than `.h`) within "
    "three directory levels of the root, is identified as C++, also when a `package.json`, a "
    "`composer.json`, `go.mod`, a Gradle or Maven build file, or `Cargo.toml` sits next to it, while "
    "one beside a Python project marker stays Python (a pybind11 extension, whose C++ files get the "
    "note below) and a solution that names both a `.csproj` and a `.vcxproj` stays C#",
    "a root `Makefile`, `GNUmakefile`, `BUILD`, `BUILD.bazel`, `WORKSPACE`, or `MODULE.bazel` with such "
    "a source identifies C++ when none of the other project marker files is present, so one beside a "
    "`go.mod`, a `package.json`, a `composer.json`, a Gradle or Maven build file, or `Cargo.toml` "
    "leaves the project to that language",
    "a repository without these markers at its root is identified as C++ when a `.cpp`, `.cc`, or "
    "`.cxx` file lies at the root (tried before the C# and Swift fallbacks below the root), or when a "
    "C++ build file lies one or two directory levels below the root (`src/Makefile`, or `vc/App.sln` "
    "naming a `.vcxproj`) with a C++ source within three directory levels of the root (tried after "
    "them)",
    "`php`, `csharp`, `swift`, `cpp`, and `r`")


def test_the_detection_paragraph_gives_both_cpp_entries(tmp_path):
    paragraph = _paragraph("Auto-detection")
    assert ("then Swift (a `Package.swift` at the project root, or an `*.xcodeproj` or `*.xcworkspace` directory "
            "there with a `.swift` file within three directory levels of the root), then C++ (a `CMakeLists.txt`, "
            "`meson.build`, `vcpkg.json`, `conanfile.txt`, `conanfile.py`, `compile_commands.json`, or `*.vcxproj` "
            "at the project root, or a `*.sln` or `*.slnx` there that names a `.vcxproj`, with a C++ source within "
            "three directory levels of the root), then PHP when") in paragraph
    assert ("then Rust, then PHP for any other `composer.json`, then R for a `renv.lock` or `*.Rproj` file at the "
            "project root with such an R file, and then C++ for a `Makefile`, `GNUmakefile`, "
            "`BUILD`, `BUILD.bazel`, `WORKSPACE`, or `MODULE.bazel` at the project root with a C++ source within "
            "three directory levels of the root, in that order, and stops at the first match") in paragraph
    for phrase in DETECTION_PHRASES:
        assert phrase in paragraph, phrase
    # The order, as the table holds it and the docstring states it
    order = [language for language, _ in DETECTION_ORDER]
    assert order.index("swift") + 1 == order.index("cpp") and order.index("cpp") < order.index("php")
    assert order[-1] == "cpp" and order.count("cpp") == 2
    docstring = detection.__doc__
    assert "and C++ again (a Makefile, GNUmakefile, BUILD, BUILD.bazel, WORKSPACE or MODULE.bazel" in docstring
    # Wrong variants: C++ before Swift, C++ first, the Makefile as a strong marker
    assert "then C++ (a `CMakeLists.txt`" not in paragraph.split("then Swift (")[0]
    cases = (("js", {"package.json": "{}\n", "CMakeLists.txt": "", "src/a.cc": ""}, "cpp"),
             ("rust", {"Cargo.toml": "[package]\n", "CMakeLists.txt": "", "src/a.cc": ""}, "cpp"),
             ("gradle", {"build.gradle": "", "CMakeLists.txt": "", "src/a.cc": ""}, "cpp"),
             ("py", {"pyproject.toml": "", "CMakeLists.txt": "", "src/a.cc": ""}, "python"),
             ("sln-both", {"App.sln": SLN_VCXPROJ + SLN_CSPROJ, "App/a.cpp": "", "Lib/a.cs": ""}, "csharp"),
             ("swift", {"Package.swift": "", "Sources/A/a.swift": "", "CMakeLists.txt": "", "src/a.cc": ""}, "swift"),
             ("json", {"Package.swift": "", "CMakeLists.txt": "", "src/a.cc": ""}, "cpp"),
             ("json-alone", {"Package.swift": "", "src/a.cc": ""}, "cpp"),
             ("make", {"Makefile": "", "src/a.cc": ""}, "cpp"),
             ("bazel", {"MODULE.bazel": "", "src/a.cc": ""}, "cpp"),
             ("make-go", {"Makefile": "", "go.mod": "module m\n", "src/a.cc": ""}, "go"),
             ("make-js", {"Makefile": "", "package.json": "{}", "src/a.cc": ""}, "javascript"),
             ("make-composer", {"Makefile": "", "composer.json": "{}", "src/a.cc": ""}, "php"),
             ("make-rust", {"BUILD": "", "Cargo.toml": "[package]\n", "src/a.cc": ""}, "rust"),
             ("make-java", {"Makefile": "", "pom.xml": "", "src/a.cc": ""}, "java"),
             ("root-cc", {"a.cc": ""}, "cpp"),
             ("root-cc-cs-below", {"a.cc": "", "src/App/App.csproj": ""}, "cpp"),
             ("below-make", {"src/Makefile": "", "src/a.cc": ""}, "cpp"),
             ("below-sln", {"vc/App.sln": SLN_VCXPROJ, "src/a.cpp": ""}, "cpp"),
             ("below-cs-first", {"src/App/App.csproj": "", "x/CMakeLists.txt": "", "x/a.cc": ""}, "csharp"),
             ("below-swift-first", {"ios/Package.swift": "", "x/CMakeLists.txt": "", "x/a.cc": ""}, "swift"),
             # No fallback names C++ here; step 4 of item 24 does (a/b/c confirms C++, more files than Python)
             ("below-three", {"a/b/c/CMakeLists.txt": "", "a/b/c/x.cc": ""}, "cpp"),
             ("below-three-python", {"a/b/c/CMakeLists.txt": "", "a/b/c/x.cc": "", "a.py": "", "b.py": ""}, "python"))
    for name, files, language in cases:
        assert detect_language(_write(tmp_path / name, files), gitignore=None) == language, name


def test_the_mixed_projects_paragraph_covers_cpp(tmp_path):
    paragraph = _paragraph("A project can hold Python")
    assert ("in a Swift project, the scan covers the `.swift` files too, and its Python and JS/TS files are scanned "
            "and checked as well; in a C++ project, the scan covers the C++ files too, headers and parts included, "
            "and its Python and JS/TS files are scanned and checked as well, while a C++ file in a project of "
            f"another language lists `{OUTSIDE_NOTE}` in `skipped_checks`, except a `.h` header or a part, which a "
            "Python C extension, a Swift bridging header, or a Go cgo package may hold, and which gets no C++ note: a "
            "part lists `all checks (a <.ext> file is checked as C++ only in a C++ project)`, with its extension in "
            "place of `<.ext>`, and a `.h` header lists \"all checks (a .h file is checked as C++ only in a C++ "
            "project)\".") in paragraph
    root = _cpp_project(tmp_path / "cpp", {"src/a.cpp": "void f() {}\n", "src/a.h": "", "src/p.ipp": "",
                                           "tools/gen.py": "x = 1\n", "web/a.js": "export const a = 1;\n"})
    assert Headrace(str(root)).project_map["languages"] == {"cpp": 3, "javascript": 1, "python": 1}
    python = _write(tmp_path / "py", {"pyproject.toml": "\n", "ext/a.cpp": "int Bad_f() { return 1; }\n",
                                      "ext/a.h": "int Bad_f();\n", "ext/p.ipp": "", "ext/i.inl": "",
                                      "ext/m.cppm": "export module m;\n"})
    guard = Headrace(str(python))
    for path in ("ext/a.cpp", "ext/m.cppm"):
        assert guard.check_file(path).skipped_checks == [OUTSIDE_NOTE.replace("<language>", "python")], path
    # Decision D8 of 2026-11-12: the .h says it is checked as C++ only in a C++ project, and (D8.6) a part the same
    h_note = ["all checks (a .h file is checked as C++ only in a C++ project)"]
    ipp_note = ["all checks (a .ipp file is checked as C++ only in a C++ project)"]
    inl_note = ["all checks (a .inl file is checked as C++ only in a C++ project)"]
    for path, notes in (("ext/a.h", h_note), ("ext/p.ipp", ipp_note), ("ext/i.inl", inl_note)):
        result = guard.check_file(path)
        assert (result.skipped_checks, result.violations) == (notes, []), path
