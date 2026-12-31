"""The public documents describe the Swift support the way the code behaves.

- GUIDE.md: the "Supported languages" table gives the Swift extension and project markers (a root `Package.swift`,
  or an `*.xcodeproj` or `*.xcworkspace` directory with a `.swift` file within three directory levels, directly after
  the C# markers; a `Package.swift` one or two levels below the root as a fallback after C#'s), the parsing, family,
  detection and mixed-projects paragraphs name Swift, the overview, the install texts and the MCP paragraph name it;
  the "Features" rows give the Swift naming defaults, the test names, the dangerous calls, the duplicate rule, the
  cycle sentence and the skipped-check sentences; "Known limitations" has the Swift recognition item, each
  limitation in one sentence, and names Swift in the dependency item; the scan scope names the Apple-platform
  directories;
- CONFIG.md: section 2 (resolution through the modules of the package manifests, `.` segments for
  `forbidden_packages`), section 3 (the Swift defaults column, the exemptions and suppressions, the generated-file
  rule), section 4 (the measured kinds), section 5 (types only, access levels, `#if` conditions, the cost sentence),
  section 6 (the test names, the one test predicate, the files that need no test, the observed rates), section 10
  (the manifests in the index) and section 11 (dangerous calls, the widening of custom patterns);
- docs/API.md: the Swift scan entry, `swift_packages`, the skip sentences and the load-failure template, the
  recognizer and the module index, the template;
- docs/CHANGELOG.md: the [Unreleased] section has one entry per Swift check, the detection order, the scan entries,
  the imports and the template; docs/TESTING.md and docs/CONTRIBUTING.md name the Swift work.

Each statement is pinned literally, together with the obvious wrong variants it must not turn into, and the code it
describes is run where the code is already there (the foundation of the Swift milestone: detection, the manifests,
the scan scope, the masking and the recognizer, the scan entries, naming, the test-file check, generated files, the
outside-project note, the template).

The statements about the module model and resolution (cluster B) and about function length, duplicate detection and
dangerous calls (cluster C) are pinned in the same way, and the code they describe is run as well.

This file keeps the GUIDE "Supported languages" part, docs/TESTING.md and docs/CONTRIBUTING.md, the guard
itself, and the helpers that hold an assert; the other parts are in tests/test_swift_docs_*.py, and the shared
header is in tests/_swift_docs.py.
"""
import re

import pytest

from headrace import Headrace
from headrace.checkers.base import is_generated, language_family
from headrace.core import GENERATED_FILE_SKIPS
from headrace.languages import EXTENSION_MAP, SWIFT_SUFFIXES, is_swift_manifest
from headrace.swift_symbols import GENERATED_HEADER_LINES, GENERATED_NAME_SUFFIXES, swift_symbols
from headrace.utils import detect_language

from _swift_docs import (ROOT, README, CONFIG, API, CHANGELOG, TESTING, CONTRIBUTING, MANIFEST, _section, _cells,
                         _write, _readme_languages, _names)


def _line(text, start):
    """The line (a list item, a table row or a paragraph) that starts with the given text"""
    found = [line for line in text.splitlines() if line.startswith(start)]
    assert len(found) == 1, (start, len(found))
    return found[0]


def _feature_row(name):
    return _cells(_line(_section(README, "## Features"), f"| {name} |"))


def _limitations():
    return _line(README, "- **Swift recognition is approximate**:")


def _import_links(root):
    """The (source, target) file pairs of the imports edges of graph.json"""
    import json
    from headrace.sync import SyncManager
    guard = Headrace(str(root))
    assert SyncManager(str(root)).export(guard).success
    graph = json.loads((root / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    return {(link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports"}


# ---------- GUIDE: Supported languages ----------

def test_language_row_gives_the_extension_and_the_markers(tmp_path):
    cells = _cells(_line(_readme_languages(), "| Swift |"))
    assert set(re.findall(r"`(\.[a-z]+)`", cells[1])) == EXTENSION_MAP["swift"] == set(SWIFT_SUFFIXES) == {".swift"}
    assert cells[2] == ("`Package.swift`, or an `*.xcodeproj` or `*.xcworkspace` directory with a `.swift` file within "
                        "three directory levels (these come directly after the C# markers); a `Package.swift` one or "
                        "two directory levels below the root is a fallback after C#'s")
    assert cells[3] == _cells(_line(_readme_languages(), "| C# |"))[3]
    cases = {"package": {"Package.swift": MANIFEST, "Sources/A/a.swift": ""},
             "xcode": {"My App.xcodeproj/project.pbxproj": "{}\n", "App/Views/a/Home.swift": "struct Home {}\n"},
             "workspace": {"App.xcworkspace/contents.xcworkspacedata": "<Workspace/>\n", "App/a.swift": ""},
             "below": {"ios/Package.swift": MANIFEST},
             "two-below": {"apps/ios/Package.swift": MANIFEST}}
    for name, files in cases.items():
        assert detect_language(_write(tmp_path / name, files), gitignore=None) == "swift", name
    # Not markers: a .swift file four levels down, a manifest three levels down, an Xcode project without Swift
    assert detect_language(_write(tmp_path / "deep", {"App.xcodeproj/x": "", "A/B/C/D/x.swift": ""}), gitignore=None) != "swift"
    assert detect_language(_write(tmp_path / "too-deep", {"a/b/c/Package.swift": MANIFEST}), gitignore=None) != "swift"
    assert detect_language(_write(tmp_path / "objc", {"App.xcodeproj/x": "", "App/main.m": ""}), gitignore=None) != "swift"
    assert language_family("swift") == "swift"


def test_detection_paragraph_gives_the_order_and_the_xcode_rule(tmp_path):
    paragraph = next(p for p in _readme_languages().split("\n\n") if p.startswith("Auto-detection"))
    assert ("examines the detection basis for Python, then C# (a `*.csproj` at the project root, or a `*.sln` or "
            "`*.slnx` there that names a `.csproj`), then Swift (a `Package.swift` at the project root, or an "
            "`*.xcodeproj` or `*.xcworkspace` directory there with a `.swift` file within three directory levels of "
            "the root), then C++ (a `CMakeLists.txt`, `meson.build`, `vcpkg.json`, `conanfile.txt`, `conanfile.py`, "
            "`compile_commands.json`, or `*.vcxproj` at the project root, or a `*.sln` or `*.slnx` there that names a "
            "`.vcxproj`, with a C++ source within three directory levels of the root), then PHP when the project's "
            "`composer.json` holds an `autoload` or `autoload-dev` table, then R (a `DESCRIPTION` or `_targets.R` "
            "file at the project root with an `.R` or `.r` file within three directory levels of the root), then "
            "JavaScript") in paragraph
    for phrase in ("a project whose root holds a `Package.swift`, or an `*.xcodeproj` or `*.xcworkspace` directory "
                   "with a `.swift` file within three directory levels of the root, is identified as Swift, also when "
                   "a `package.json`, a `composer.json`, `go.mod`, a Gradle or Maven build file, or `Cargo.toml` sits "
                   "next to it",
                   # A-5 (Addendum 5): the manifests are left out of the walk (probe below)
                   "an Xcode project or workspace with no `.swift` file within those levels (a package manifest counts "
                   "as none) marks no project, and a `Package.swift` with a C++ source and no `.swift` file within "
                   "those levels marks C++ in the place of the C++ build files (so nlohmann/json, which ships a "
                   "`Package.swift` beside its C++ sources, is no Swift project)",
                   "a repository without these markers at its root is identified as Swift when a `Package.swift` lies "
                   "one or two directory levels below the root (`ios/Package.swift`) and none of the other project "
                   "marker files, a `*.csproj` below the root included, is present",
                   "`php`, `csharp`, `swift`, `cpp`, and `r`"):
        assert phrase in paragraph, phrase
    # Wrong variants: Swift before C#, or Swift first of all
    assert "then Swift (a `Package.swift` at the project root, or an `*.xcodeproj` or `*.xcworkspace` directory there " \
           "with a `.swift` file within three directory levels of the root), then C#" not in paragraph
    assert "Swift, then Python" not in paragraph
    cases = (("py", {"pyproject.toml": "\n", "Package.swift": MANIFEST, "Sources/A/a.swift": ""}, "python"),
             ("cs", {"App.csproj": "<Project />\n", "Package.swift": MANIFEST, "Sources/A/a.swift": ""}, "csharp"),
             ("php", {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}', "Package.swift": MANIFEST, "Sources/A/a.swift": ""},
              "swift"),
             ("js", {"package.json": "{}\n", "Package.swift": MANIFEST, "Sources/A/a.swift": ""}, "swift"),
             ("go", {"go.mod": "module m\n", "Package.swift": MANIFEST, "Sources/A/a.swift": ""}, "swift"),
             ("rust", {"Cargo.toml": "[package]\nname = \"a\"\n", "Package.swift": MANIFEST, "Sources/A/a.swift": ""}, "swift"),
             ("js-below", {"package.json": "{}\n", "ios/Package.swift": MANIFEST}, "javascript"),
             ("cs-below", {"src/App/App.csproj": "<Project />\n", "ios/Package.swift": MANIFEST}, "csharp"),
             ("xcode-js", {"package.json": "{}\n", "App.xcodeproj/x": "", "App/a.swift": ""}, "swift"))
    for name, files, language in cases:
        assert detect_language(_write(tmp_path / name, files), gitignore=None) == language, name
    from headrace.utils import _swift_file_within
    manifests = _write(tmp_path / "manifests", {"X.xcodeproj/project.pbxproj": "{}\n", "Sub/Package.swift": MANIFEST,
                                                "Sub/Package@swift-5.9.swift": MANIFEST})
    assert _swift_file_within(manifests, 3, gitignore=None) is False
    assert _swift_file_within(_write(tmp_path / "three", {"a/b/c/x.swift": ""}), 3, gitignore=None) is True
    assert _swift_file_within(_write(tmp_path / "four", {"a/b/c/d/x.swift": ""}), 3, gitignore=None) is False


def test_parsing_and_family_paragraphs_describe_swift(tmp_path):
    section = _readme_languages()
    parsing = next(p for p in section.split("\n\n") if p.startswith("Python is always parsed"))
    for phrase in ("Swift is parsed the same way",
                   "the text of single-line, multi-line (`\"\"\"...\"\"\"`), and raw (`#\"...\"#`) strings around their "
                   "interpolation holes (`\\(...)`, whose code stays), and regex literals (extended ones, `#/.../#`, "
                   "and bare ones, `/.../`, by the SE-0354 heuristic) are "
                   "masked first, a lone CR counting as a line break, while `#if` lines and attributes are kept",
                   "then types, functions, `let` constants, enum cases, and imports are recognized",
                   "(see \"Swift recognition is approximate\" under \"Known limitations\")",
                   "tree-sitter provides the function length (lines), the duplicate bodies, and the nesting depth of Swift functions, initializers, "
                   "deinitializers, and subscripts"):
        assert phrase in parsing, phrase
    # The masking, run: a hole's code stays, the text around it does not; #/.../# and the lone CR
    symbols = swift_symbols('let s = "func fake() { \\(make()) }"\nclass A {}\r// c\rfunc lost() {}\r'
                            'let r = #/"func gone() {}/#\n#if DEBUG\nfunc dbg() {}\n#endif\n')
    assert [(f.base, f.line) for f in symbols.functions] == [("lost", 4), ("dbg", 7)]
    assert [t.name for t in symbols.types] == ["A"]
    family = _line(section, "Swift is a language family of its own:")
    for phrase in ("a Swift project scans and checks its `.swift` files, while the package manifests "
                   "`Package.swift` and `Package@swift-*.swift` are no source files and are neither scanned nor "
                   "checked",
                   "Each file belongs to a module: the target of the nearest `Package.swift` above it whose directory "
                   "holds the file",
                   "in a repository without a `Package.swift` (an Xcode project) the top-level directory that holds "
                   "it",
                   "The scan leaves out a `Pods` directory next to a `Podfile`, a `Carthage` directory next to a "
                   "`Cartfile`, and `DerivedData` and `xcuserdata` directories and documentation catalogs (`*.docc`) "
                   "at any depth, in projects of every language",
                   "`.build` and `.swiftpm` are hidden directories and are skipped as such, and the pages of a "
                   "`.playground` are scanned"):
        assert phrase in family, phrase
    root = _write(tmp_path, {"Package.swift": MANIFEST, "Package@swift-5.9.swift": MANIFEST,
                             "Sources/App/A.swift": "struct A {}\n", "Pods/X/x.swift": "", "Podfile": "",
                             "Carthage/Checkouts/y.swift": "", "Cartfile": "", "ci/DerivedData/z.swift": "",
                             "App.xcodeproj/xcuserdata/u.swift": "", ".build/b.swift": "", ".swiftpm/c.swift": "",
                             "Demo.playground/Contents.swift": "let a = 1\n"})
    scanned = sorted(entry["path"] for entry in Headrace(str(root)).project_map["files"])
    assert scanned == ["Demo.playground/Contents.swift", "Sources/App/A.swift"]
    assert is_swift_manifest("Package.swift") and is_swift_manifest("Package@swift-6.0.swift")
    assert not is_swift_manifest("package.swift")


def test_documentation_catalogs_are_left_out_of_a_swift_scan(tmp_path):
    """Addendum 4: *.docc directories (DocC tutorial snippets) are not scanned in a Swift project, at any depth"""
    root = _write(tmp_path, {"Package.swift": MANIFEST, "Sources/App/A.swift": "struct A {}\n",
                             "Sources/App/Documentation.docc/Resources/step1.swift": "struct Step {}\n"})
    assert [entry["path"] for entry in Headrace(str(root)).project_map["files"]] == ["Sources/App/A.swift"]


def test_mixed_projects_paragraph_covers_swift_projects(tmp_path):
    paragraph = next(p for p in _readme_languages().split("\n\n") if p.startswith("A project can hold Python"))
    assert ("in a Swift project, the scan covers the `.swift` files too, and its Python and JS/TS files are scanned "
            "and checked as well") in paragraph
    root = _write(tmp_path, {"Package.swift": MANIFEST, "Sources/App/A.swift": "struct A {}\n",
                             "scripts/gen.py": "x = 1\n", "web/app.js": "export const a = 1;\n"})
    assert Headrace(str(root)).project_map["languages"] == {"javascript": 1, "python": 1, "swift": 1}


def test_readme_names_swift_in_the_overview_install_and_mcp_texts():
    assert "It supports Python, JavaScript/TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R;" in README
    assert "(Python ast / JS-TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R pattern rules)" in README
    assert ("adds function length (lines), duplicate bodies, and nesting depth for JavaScript, TypeScript, Go, Java, "
            "Kotlin, Rust, PHP, C#, Swift, and C++"
            ", and methods per class (off by default) for JavaScript, TypeScript, Java, Kotlin, PHP, C#, Swift, and C++.") in README
    paragraph = _line(README, "Five tools carry the everyday workflow:")
    assert ("its Swift files when Swift is a project language (detected from a `Package.swift`, or an "
            "`*.xcodeproj` or `*.xcworkspace` directory with a `.swift` file within three directory levels, at the "
            "project root when the project root has no Python project marker and no C# project or solution file, "
            "from a `Package.swift` one or two directory levels below the root when it has none of the other "
            "markers, or found the same way in a sub-directory, or set with `HEADRACE_LANGUAGE=swift`)") in paragraph
    assert ("no C# project or solution file, no Swift package manifest or Xcode project, no C++ build file other than a Make or "
            "Bazel file with C++ sources, no `composer.json` with "
            "autoloading, and no `package.json`") in paragraph


def test_the_extra_and_its_floor_are_stated():
    assert ("The optional `tree-sitter` extra adds function length (lines), duplicate bodies, and nesting depth for "
            "JavaScript, TypeScript, Go, Java, Kotlin, "
            "Rust, PHP, C#, Swift, and C++"
            ", and methods per class (off by default) for JavaScript, TypeScript, Java, Kotlin, PHP, C#, Swift, and C++. The extra requires `tree-sitter` 0.25 or newer.") in README
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"tree-sitter>=0.25,<0.27"' in pyproject


def test_conventions_bullet_for_swift(tmp_path):
    bullet = _line(_section(README, "## What Headrace checks"), "- **Swift**:")
    for phrase in ("functions (free functions, methods, and local functions), initializers, deinitializers, and "
                   "subscripts with a body are measured from the line of their name to the closing brace of their "
                   "body, attributes excluded",
                   "every Swift function is a leaf, so a closure counts toward the function that holds it, and so "
                   "does a local function, which is also checked on its own",
                   "computed properties, accessors, and operator functions are not measured",
                   "`<Stem>Tests.swift`, `<Stem>Test.swift`, `<Stem>Spec.swift`, or `<Stem>Specs.swift` in a test "
                   "location, in a test target that depends on the file's module, or next to the source counts as "
                   "the test of `<Stem>.swift`",
                   "`// swiftlint:disable` with `identifier_name`, `type_name`, or `all`, up to the "
                   "`// swiftlint:enable` that names the same rule, its `:next` and `:this` forms, "
                   "`// swift-format-ignore` before a declaration, and `// swift-format-ignore-file`, the last two with "
                   "no rule list or with `AlwaysUseLowerCamelCase`, exempt the names they cover",
                   f"in its first {GENERATED_HEADER_LINES} lines",
                   "a name ending in `.generated.swift`, `+Generated.swift`, `.pb.swift`, or `.grpc.swift`",
                   "skips naming, file length, function length and the test-file check"):
        assert phrase in bullet, phrase
    assert GENERATED_NAME_SUFFIXES == (".generated.swift", "+generated.swift", ".pb.swift", ".grpc.swift")
    assert GENERATED_HEADER_LINES == 20 and len(GENERATED_FILE_SKIPS) == 4
    for code, path in (("// DO NOT EDIT\nstruct a {}\n", "Sources/A/a.swift"),
                       ("// THIS FILE IS AUTO-GENERATED\nstruct a {}\n", "Sources/A/a.swift"),
                       ("// Generated using SwiftGen\nstruct a {}\n", "Sources/A/a.swift"),
                       ("struct a {}\n", "Sources/A/Model.pb.swift"), ("struct a {}\n", "Sources/A/Api+Generated.swift")):
        assert is_generated(code, "swift", path), (code, path)
    assert not is_generated("// generated using: make\nstruct a {}\n", "swift", "Sources/A/a.swift")
    assert not is_generated('let s = "DO NOT EDIT"\n', "swift", "Sources/A/a.swift")
    # The suppression forms, run
    assert _names("// swiftlint:disable identifier_name\nfunc Bad() {}\n// swiftlint:enable identifier_name\n"
                  "func Bad2() {}\n") == [(4, "function name 'Bad2'")]
    assert _names("// swiftlint:disable:next type_name\nclass bad_t {}\nclass bad_u {}\n") == [(3, "class name 'bad_u'")]
    assert _names("class bad_t {} // swiftlint:disable:this type_name\n") == []
    assert _names("// swiftlint:disable all\nfunc Bad() {}\nclass bad_t {}\n") == []
    assert _names("// swift-format-ignore\nclass bad_t { func Bad() {} }\nfunc Bad2() {}\n") == [
        (3, "function name 'Bad2'")]
    assert _names("// swift-format-ignore: AlwaysUseLowerCamelCase\nfunc Bad() {}\n// swift-format-ignore: Other\n"
                  "func Bad2() {}\n") == [(4, "function name 'Bad2'")]
    assert _names("// swift-format-ignore-file\nfunc Bad() {}\n") == []
    assert _names("// swiftlint:disable force_cast\nfunc Bad() {}\n") == [(2, "function name 'Bad'")]


def test_size_and_pattern_overview_rows_name_swift():
    assert ("every PHP function, every C# function, every Swift function, every C++ function, and every R function is a leaf"
            in _line(README, "| **Size limits** |"))
    overview = _line(_section(README, "## What Headrace checks"), "| **Forbidden patterns** |")
    assert ("`SqlCommand` with concatenated text, in Swift a shell started through `Process`, `system`, or "
            "`popen`, `NSKeyedUnarchiver` unarchiving without secure coding, `dlopen` and `dlsym`, dynamic code "
            "through `NSExpression`, JavaScriptCore, WebKit, or `NSAppleScript`, and SQLite statements built from "
            "values, and in C++") in overview
    assert "`allowed_classes`, and in C#" not in overview


# ---------- docs/TESTING.md and docs/CONTRIBUTING.md ----------

def test_testing_names_the_swift_timing_tests():
    paragraph = _line(TESTING, "The timing tests (")
    assert ("The Swift timing tests of the foundation follow the C# ones: "
            "`tests/test_swift_masking.py::test_swift_masking_is_linear`, and "
            "`tests/test_swift_symbols.py::test_recognizer_is_linear` and `test_referenced_names_are_linear` in that "
            "file, take the fastest of 5 runs and compare "
            "64K with 256K (three times both sizes for the long "
            "raw-string delimiters and the suppression runs) at a ratio of at most 8 (with the baseline "
            "counted as at least 100 milliseconds), with no absolute bound") in paragraph
    assert "(`tracemalloc`) of 4,000 unclosed blocks with 16,000 at a ratio of at most 8" in paragraph
    assert "`test_a_300_kb_realistic_file_is_read_quickly` there bounds a 300 KB file at 3 seconds" in paragraph
    assert ("`tests/test_swift_detection.py::test_the_marker_walk_stops_early_and_is_bounded` bounds the detection of "
            "a wide tree below an Xcode project at 2 seconds") in paragraph
    symbols = (ROOT / "tests" / "test_swift_symbols.py").read_text(encoding="utf-8")
    assert symbols.count("large < 8 * max(small, 0.1)") == 3 and "from _timing import" in symbols
    assert 'peak("func f() {" * 4000), peak("func f() {" * 16000)' in symbols
    assert ("`test_if_nesting_takes_memory_linear_in_its_depth` there that of 500 nested `#if` blocks with 2,000 on the "
            "same terms") in paragraph
    assert "small, large = peak(shape(500)), peak(shape(2000))" in symbols and "large < 8 * small" in symbols
    assert "_best(swift_symbols, code) < 3.0" in symbols
    masking = (ROOT / "tests" / "test_swift_masking.py").read_text(encoding="utf-8")
    assert "large < 8 * max(small, 0.1)" in masking and "from _timing import" in masking
    detection = (ROOT / "tests" / "test_swift_detection.py").read_text(encoding="utf-8")
    assert "time.perf_counter() - start < 2.0" in detection
    assert "the Kotlin, Rust, PHP, C#, Swift, and C++ grammars included" in TESTING
    # D-15: the timing tests of the module model, patterns, duplicates, and lengths, with their terms, run
    assert ('The Swift timing tests of the module model, the patterns, duplicate detection, and function length take the fastest of 5 runs and compare four times the input at a ratio of at most 8 (with the baseline counted as at least 100 milliseconds), with no absolute bound: the sixteen tests of `tests/test_swift_packages_linear.py` (the manifest reader, one large bound target named many times, hundreds of manifests, thousands of exclude paths over thousands of files, the claims of the Xcode targets over thousands of listed files and folders and with thousands of targets owning one synchronized folder, also through `owner()`, the visibility closure, the test modules over many test targets and files, the implicit links, and the links through `@_exported` re-exports, also when many modules declare one name), which take the fastest of 5 runs, `tests/test_swift_patterns.py::test_swift_dangerous_calls_take_linear_time`, `test_processes_followed_by_blank_lines_take_linear_time`, `test_a_long_case_list_takes_linear_time`, `test_thousands_of_processes_one_per_line_take_linear_time`, and `test_long_concatenations_and_deep_parentheses_take_linear_time` in that file, `tests/test_swift_duplication.py::test_a_large_group_of_one_name_across_modules_is_checked_in_linear_time` and `test_long_or_conditions_and_deep_stacks_are_linear` in that file, and, with tree-sitter, `tests/test_swift_sizes.py::test_a_file_of_thousands_of_local_functions_is_measured_in_linear_time`; `tests/test_swift_duplication.py::test_extensions_of_one_type_in_many_files_cost_nothing` bounds its check at 2 seconds.') in paragraph
    linear = (ROOT / "tests" / "test_swift_packages_linear.py").read_text(encoding="utf-8")
    assert len(re.findall(r"^def test_", linear, re.M)) == 16
    assert "large < 8 * max(small, 0.1)" in linear and "from _timing import" in linear
    patterns = (ROOT / "tests" / "test_swift_patterns.py").read_text(encoding="utf-8")
    for name in ("test_swift_dangerous_calls_take_linear_time", "test_processes_followed_by_blank_lines_take_linear_time",
                 "test_a_long_case_list_takes_linear_time", "test_thousands_of_processes_one_per_line_take_linear_time",
                 "test_long_concatenations_and_deep_parentheses_take_linear_time"):
        assert f"def {name}(" in patterns, name
    assert patterns.count("large <= 8 * max(small, 0.1)") == 5
    duplication = (ROOT / "tests" / "test_swift_duplication.py").read_text(encoding="utf-8")
    for name in ("test_a_large_group_of_one_name_across_modules_is_checked_in_linear_time",
                 "test_long_or_conditions_and_deep_stacks_are_linear", "test_extensions_of_one_type_in_many_files_cost_nothing"):
        assert f"def {name}(" in duplication, name
    assert "time.perf_counter() - start < 2.0" in duplication and duplication.count("large <= 8 * small") == 2
    sizes = (ROOT / "tests" / "test_swift_sizes.py").read_text(encoding="utf-8")
    assert "def test_a_file_of_thousands_of_local_functions_is_measured_in_linear_time(swift_grammar):" in sizes


def test_contributing_names_the_swift_modules():
    section = _section(CONTRIBUTING, "## Adding or changing language support")
    for phrase in ("`CSHARP_SUFFIXES`, `SWIFT_SUFFIXES`, and `EXTENSION_MAP`",
                   "`csharp_symbols.py`, and `swift_symbols.py` only `source_masking.py`",
                   "`csharp_symbols.py`, and `swift_symbols.py` do",
                   "`Pods` next to a `Podfile` and `Carthage` next to a `Cartfile`", "`SWIFT_OUTPUT_DIRS`",
                   "such as `Package@swift-*.swift`, as a case-sensitive glob",
                   "a manifest that shares the source extension, such as `Package.swift`, is left out of the scan by "
                   "name (`languages.is_swift_manifest`)",
                   "the Swift modules in `swift_packages.py`", "`csharp_standard`, and `swift_standard` do",
                   "`tests/test_csharp_docs.py`, and `tests/test_swift_docs.py` do"):
        assert phrase in section, phrase
    from headrace import build_file_patterns, source_walk
    assert source_walk.SWIFT_OUTPUT_DIRS == {"Pods": ("Podfile",), "Carthage": ("Cartfile",)}
    assert build_file_patterns.matches_build_file("Package@swift-5.9.swift", ("Package@swift-*.swift",))


# ---------- the guard itself ----------

@pytest.mark.parametrize("wrong", [
    "Swift constants in `UPPER_SNAKE_CASE`", "`project.pbxproj` is not read", "`contents.xcworkspacedata` is read",
    "Swift, then C#", "`.swiftinterface` files are scanned", "Objective-C", "free functions of the same name are "
    "reported in Swift", "`.swiftlint.yml` is read",
])
def test_wrong_variants_are_absent(wrong):
    for name, text in (("README", README), ("CONFIG", CONFIG), ("API", API), ("CHANGELOG", CHANGELOG)):
        assert wrong not in text, (name, wrong)


def test_the_check_help_lists_swift():
    import argparse
    from headrace import cli
    sub = next(a for a in cli.create_parser()._actions if isinstance(a, argparse._SubParsersAction))
    action = next(a for a in sub.choices["check"]._actions if "--language" in a.option_strings)
    assert action.help == "language: python, javascript, typescript, go, java, kotlin, rust, php, csharp, swift, cpp, r"
