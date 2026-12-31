"""The public documents describe the C# support the way the code behaves.

- GUIDE.md: the "Supported languages" table gives the C# extension and project markers (a root `*.csproj`, or a
  `*.sln` or `*.slnx` that names one, directly after the Python markers; a `*.csproj` one or two levels below the
  root as the last fallback), the parsing, family, detection and mixed-projects paragraphs name C#, the overview, the
  install texts and the MCP paragraph name it; the "Features" rows give the C# naming defaults, the test names, the
  dangerous calls, the duplicate rule and the skipped-check sentences; "Known limitations" has the C# recognition item
  and names C# in the dependency item (the same-namespace edges and the project's-own namespaces of the design
  review's findings 18 and 19), the scan scope names the .NET build output, and the project layout lists the C#
  modules;
- CONFIG.md: section 2 (resolution through the namespaces the project declares, `.` prefixes for
  `forbidden_packages`), section 3 (the C# defaults column, the exemptions and suppressions, the generated-file rule),
  section 4 (the measured kinds), section 5 (fully qualified names and arity, the cross-project rule, the exclusions),
  section 6 (the test names, the one test predicate, the files that need no test) and section 11 (dangerous calls,
  the widening of custom patterns);
- docs/API.md: the C# scan entry, `csharp_projects`, the skip sentences, the recognizer and the project index;
- docs/CHANGELOG.md: the [Unreleased] section has one entry per C# check, the detection order, the scan scope and
  the template; docs/TESTING.md and docs/CONTRIBUTING.md name the C# work.

Each statement is pinned literally, together with the obvious wrong variants it must not turn into, and the code it
describes is run: detection, scan scope, the recognizer, the scan entries, naming, the test-file check, generated
files, the outside-project note, the template, the project index and resolution, function length, duplicate
detection, and dangerous calls.

This file keeps the GUIDE "Supported languages" part, docs/TESTING.md and docs/CONTRIBUTING.md, the guard
itself, and the helpers that hold an assert; the other parts are in tests/test_csharp_docs_*.py, and the shared
header is in tests/_csharp_docs.py.
"""
import re

import pytest

from headrace.checkers.base import is_generated, language_family
from headrace.checkers.naming import NamingChecker
from headrace.checkers.patterns import ForbiddenPatternChecker
from headrace.core import GENERATED_FILE_SKIPS
from headrace.csharp_symbols import (GENERATED_HEADER_LINES, GENERATED_NAME_SUFFIXES, NAMING_SUPPRESSION_IDS,
                                   csharp_symbols)
from headrace.languages import CSHARP_SUFFIXES, CSPROJ_SUFFIX, EXTENSION_MAP
from headrace.source_walk import should_skip_dir
from headrace.utils import detect_language

from _csharp_docs import (ROOT, README, CONFIG, API, CHANGELOG, TESTING, CONTRIBUTING, CSPROJ, SLN, _section, _cells,
                          _write, _readme_languages)


def _line(text, start):
    """The line (a list item, a table row or a paragraph) that starts with the given text"""
    found = [line for line in text.splitlines() if line.startswith(start)]
    assert len(found) == 1, (start, len(found))
    return found[0]


def _feature_row(name):
    return _cells(_line(_section(README, "## Features"), f"| {name} |"))


# ---------- GUIDE: Supported languages ----------

def test_language_row_gives_the_extension_and_the_markers(tmp_path):
    cells = _cells(_line(_readme_languages(), "| C# |"))
    assert set(re.findall(r"`(\.[a-z]+)`", cells[1])) == EXTENSION_MAP["csharp"] == set(CSHARP_SUFFIXES) == {".cs"}
    assert cells[2] == ("a `*.csproj`, or a `*.sln` or `*.slnx` that names a `.csproj` (these come directly after the "
                        "Python markers); a `*.csproj` one or two directory levels below the root is the last fallback")
    assert cells[3] == _cells(_line(_readme_languages(), "| PHP |"))[3]
    _write(tmp_path / "project", {"App.csproj": CSPROJ})
    _write(tmp_path / "solution", {"App.sln": SLN, "src/App/App.csproj": CSPROJ})
    _write(tmp_path / "slnx", {"App.slnx": '<Solution>\n  <Project Path="src/App/App.csproj" />\n</Solution>\n'})
    _write(tmp_path / "below", {"src/App/App.csproj": CSPROJ})
    _write(tmp_path / "too-deep", {"a/b/c/App.csproj": CSPROJ})
    _write(tmp_path / "other-solution", {"Native.sln": 'Project("{8BC9CEB8}") = "N", "N\\N.vcxproj", "{1}"\r\n'})
    for name in ("project", "solution", "slnx", "below"):
        assert detect_language(tmp_path / name, gitignore=None) == "csharp", name
    assert detect_language(tmp_path / "too-deep", gitignore=None) != "csharp"
    assert detect_language(tmp_path / "other-solution", gitignore=None) != "csharp"
    assert language_family("csharp") == "csharp" and CSPROJ_SUFFIX == ".csproj"


def test_detection_paragraph_gives_the_order_and_the_solution_rule(tmp_path):
    paragraph = next(p for p in _readme_languages().split("\n\n") if p.startswith("Auto-detection"))
    assert ("examines the detection basis for Python, then C# (a `*.csproj` at the project root, or a `*.sln` or "
            "`*.slnx` there that names a `.csproj`), then Swift (a `Package.swift` at the project root, or an `*.xcodeproj` or `*.xcworkspace` directory there with a `.swift` file within three directory levels of the root), "
            "then C++ (a `CMakeLists.txt`, `meson.build`, `vcpkg.json`, `conanfile.txt`, `conanfile.py`, "
            "`compile_commands.json`, or `*.vcxproj` at the project root, or a `*.sln` or `*.slnx` there that names a "
            "`.vcxproj`, with a C++ source within three directory levels of the root), then PHP when the project's `composer.json` holds an `autoload` "
            "or `autoload-dev` table, then R (a `DESCRIPTION` or `_targets.R` file at the "
            "project root with an `.R` or `.r` file within three directory levels of the root), then JavaScript (TypeScript when `tsconfig.json` is also present), then Go, then "
            "Kotlin, then Java, then Rust, then PHP for any other `composer.json`, then R for a `renv.lock` or "
            "`*.Rproj` file at the project root with such an R file, and then C++ for a `Makefile`") in paragraph
    for phrase in ("a project whose root holds a `*.csproj`, or a `*.sln` or `*.slnx` whose project entries name a "
                   "`.csproj`, is identified as C#, also when a `package.json` (the assets of an ASP.NET application), a "
                   "`composer.json`, `go.mod`, a Gradle or Maven build file, or `Cargo.toml` sits next to it",
                   "a solution whose projects are of other kinds only, `global.json`, and `Directory.Build.props` mark "
                   "no project",
                   "a repository without a project or solution file at its root is identified as C# when a `*.csproj` "
                   "lies one or two directory levels below the root (`src/App/App.csproj`) and none of the other "
                   "project marker files is present",
                   "`rust`, `php`, `csharp`, `swift`, `cpp`, and `r`"):
        assert phrase in paragraph, phrase
    # Wrong variants: C# after PHP, or C# first of all
    assert "then PHP when the project's `composer.json` holds an `autoload` or `autoload-dev` table, then C#" \
           not in paragraph
    assert "C#, then Python" not in paragraph
    cases = (("py", {"pyproject.toml": "\n", "App.csproj": CSPROJ}, "python"),
             ("php", {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}', "App.csproj": CSPROJ}, "csharp"),
             ("js", {"package.json": "{}\n", "App.csproj": CSPROJ}, "csharp"),
             ("go", {"go.mod": "module m\n", "App.sln": SLN}, "csharp"),
             ("rust", {"Cargo.toml": "[package]\nname = \"a\"\n", "App.csproj": CSPROJ}, "csharp"),
             ("js-below", {"package.json": "{}\n", "src/App/App.csproj": CSPROJ}, "javascript"),
             ("global-json", {"global.json": "{}\n"}, "python"),
             ("build-props", {"Directory.Build.props": "<Project />\n"}, "python"))
    for name, files, language in cases:
        assert detect_language(_write(tmp_path / name, files), gitignore=None) == language, name


def test_parsing_and_family_paragraphs_describe_csharp():
    section = _readme_languages()
    parsing = next(p for p in section.split("\n\n") if p.startswith("Python is always parsed"))
    for phrase in ("C# is parsed the same way",
                   # answer 5 of 2026-12-12: the code of a hole is read (it was "the interpolation holes included")
                   "the contents of regular, verbatim, and raw strings, the text of interpolated strings around their "
                   "holes (`{...}`, whose code stays; a format clause after a `:` is text) and the contents of "
                   "character "
                   "literals",
                   "the text of preprocessor directives after their name (`#region`, `#pragma`, `#if`, and the others; "
                   "the code of every `#if` branch stays)",
                   "then namespaces, types, functions, `const` fields, and `using` directives are recognized",
                   "(see \"C# recognition is approximate\" under \"Known limitations\")",
                   "tree-sitter provides the function length (lines), the duplicate bodies, and the nesting depth of C# methods, constructors, destructors, and local "
                   "functions"):
        assert phrase in parsing, phrase
    family = _line(section, "C# is a language family of its own:")
    for phrase in ("a C# project scans and checks its `.cs` files",
                   "each file records its namespace, the first namespace it declares (a block-scoped `namespace A.B { }` "
                   "or a file-scoped `namespace A.B;`)",
                   "a `bin` or `obj` directory next to a `*.csproj`, at any depth",
                   "a `TestResults` directory next to a `*.sln`, `*.slnx`, or `*.csproj`",
                   "`artifacts/bin` and `artifacts/obj` next to a `Directory.Build.props`, `*.sln`, or `*.slnx`"):
        assert phrase in family, phrase
    masked_holes = csharp_symbols('namespace A.B;\nclass C { string M() => $"{N()} class D {{ }}"; }\n')
    assert masked_holes.namespace == "A.B" and [t.name for t in masked_holes.types] == ["C"]
    branches = csharp_symbols("class C {\n#if DEBUG\n  void M() { }\n#else\n  void M() { }\n#endif\n}\n")
    assert [f.name for f in branches.functions] == ["M", "M"]


def test_family_paragraph_scan_scope_is_real(tmp_path):
    _write(tmp_path, {"App.sln": SLN, "src/App/App.csproj": CSPROJ, "Directory.Build.props": "<Project />\n"})
    for directory in ("src/App/bin", "src/App/obj", "TestResults", "artifacts/bin", "artifacts/obj"):
        (tmp_path / directory).mkdir(parents=True, exist_ok=True)
    assert should_skip_dir(str(tmp_path / "src" / "App"), "bin", str(tmp_path), gitignore=None)
    assert should_skip_dir(str(tmp_path / "src" / "App"), "obj", str(tmp_path), gitignore=None)
    assert should_skip_dir(str(tmp_path), "TestResults", str(tmp_path), gitignore=None)
    assert should_skip_dir(str(tmp_path / "artifacts"), "bin", str(tmp_path), gitignore=None)
    assert not should_skip_dir(str(tmp_path / "src"), "bin", str(tmp_path), gitignore=None)  # no .csproj next to it
    (tmp_path / "packages").mkdir()
    assert not should_skip_dir(str(tmp_path), "packages", str(tmp_path), gitignore=None)


def test_mixed_projects_paragraph_covers_csharp_projects():
    paragraph = _line(README, "A project can hold Python and JavaScript/TypeScript side by side.")
    assert ("in a C# project, the scan covers the `.cs` files too, and its Python and JS/TS files are scanned and "
            "checked as well") in paragraph
    assert "judge each Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ file on its own" in paragraph


def test_readme_names_csharp_in_the_overview_install_and_mcp_texts():
    assert "It supports Python, JavaScript/TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R;" in README
    assert "(Python ast / JS-TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R pattern rules)" in README
    assert ("JavaScript/TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ function lengths come from a tree-sitter worker"
            in README)
    assert "adds function length (lines), duplicate bodies, and nesting depth for JavaScript, TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++, and methods per class (off by default) for JavaScript, TypeScript, Java, Kotlin, PHP, C#, Swift, and C++." in README
    assert "function length (lines) for JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ as well" in README
    paragraph = _line(README, "Five tools carry the everyday workflow:")
    assert ("its C# files when C# is a project language (detected from a `*.csproj` at the project root, or a "
            "`*.sln` or `*.slnx` there that names one, when the project root has no Python project marker, from a "
            "`*.csproj` one or two directory levels below the root when it has none of the other markers, or found the same way in a sub-directory, or set with "
            "`HEADRACE_LANGUAGE=csharp`)") in paragraph
    assert ("(detected from `go.mod` or `go.work` when the project root has no Python project marker, no C# project or "
            "solution file, no Swift package manifest or Xcode project, no C++ build file other than a Make or Bazel file with "
            "C++ sources, no `composer.json` with autoloading, and no "
            "`package.json`") in paragraph
    assert ("its PHP files when PHP is a project language (detected from a `composer.json` with an `autoload` or "
            "`autoload-dev` table when the project root has no Python project marker, no C# project or solution file, "
            "no Swift package manifest or Xcode project, and no C++ build file other than a Make or Bazel file with C++ "
            "sources,") in paragraph


def test_conventions_bullet_for_csharp():
    bullet = _line(_section(README, "## What Headrace checks"), "- **C#**:")
    for phrase in ("methods, constructors, destructors, and local functions are measured from the line of their name to "
                   "the end of their body, the closing brace or the end of the expression of an `=>` member, attributes "
                   "and doc comments excluded",
                   "every C# function is a leaf, so a lambda counts toward the function that holds it, and so does a "
                   "local function, which is also checked on its own",
                   "`skipped_checks`", "`<Stem>Tests.cs` or `<Stem>Test.cs` in a test location counts as the test of "
                   "`<Stem>.cs`",
                   "`#pragma warning disable` with no id or with `IDE1006`, `CA1707`, or `CA1715`, up to the "
                   "`#pragma warning restore` that ends it, and `[SuppressMessage]` with one of those ids on an item or "
                   "on a type that holds it exempt the names they cover",
                   f"an `<auto-generated>` comment in its first {GENERATED_HEADER_LINES} lines",
                   "`[GeneratedCode]` on a top-level type",
                   "a name ending in `.g.cs`, `.g.i.cs`, `.Designer.cs`, or `.AssemblyInfo.cs`",
                   "skips naming, file length, function length and the test-file check"):
        assert phrase in bullet, phrase
    assert NAMING_SUPPRESSION_IDS == ("IDE1006", "CA1707", "CA1715")
    assert GENERATED_NAME_SUFFIXES == (".g.cs", ".g.i.cs", ".Designer.cs", ".AssemblyInfo.cs")
    assert GENERATED_HEADER_LINES == 20 and len(GENERATED_FILE_SKIPS) == 4
    assert is_generated("// <auto-generated/>\nclass c {}\n", "csharp", "src/A.cs")
    assert is_generated("class c {}\n", "csharp", "src/Form1.Designer.cs")
    assert is_generated("[GeneratedCode(\"t\", \"1\")]\nclass c {}\n", "csharp", "src/A.cs")
    assert not is_generated("class C { string S = `<auto-generated>`; }\n", "csharp", "src/A.cs")
    # The suppression forms, run
    pragma = ("#pragma warning disable CA1822, IDE1006\nclass lower { }\n#pragma warning restore IDE1006\n"
              "class lower2 { }\n")
    assert [v.line for v in NamingChecker({}, "csharp").check(pragma, "src/A.cs")] == [4]
    attribute = '[SuppressMessage("Style", "IDE1006:Naming Styles")]\nclass lower { void bad() { } }\nclass lower2 { }\n'
    assert [v.line for v in NamingChecker({}, "csharp").check(attribute, "src/A.cs")] == [3]
    other_id = "#pragma warning disable CA1710\nclass lower { }\n"
    assert len(NamingChecker({}, "csharp").check(other_id, "src/A.cs")) == 1


def test_size_and_pattern_overview_rows_name_csharp():
    assert ("every Go function, every Java method, every Rust function, every PHP function, every C# function, every Swift function, every "
            "C++ function, and every R function is a leaf") in _line(README, "| **Size limits** |")
    overview = _line(_section(README, "## What Headrace checks"), "| **Forbidden patterns** |")
    assert ("in PHP `eval`, `exec`, `shell_exec`, `system`, the backtick operator, and `unserialize` without "
            "`allowed_classes`, in C# `Process.Start` with a shell, `BinaryFormatter` deserialization, "
            "`Assembly.Load`, `CSharpScript` evaluation, and `SqlCommand` with concatenated text, in Swift") in overview


# ---------- docs/TESTING.md and docs/CONTRIBUTING.md ----------

def test_testing_names_csharp_grammar_and_timing_tests():
    assert "the Kotlin, Rust, PHP, C#, Swift, and C++ grammars included" in TESTING
    paragraph = _line(TESTING, "The timing tests (")
    assert ("The C# timing tests follow the PHP ones: `tests/test_csharp_symbols.py::test_recognizer_is_linear` and "
            "`test_referenced_names_are_linear` in the same file take the fastest of 5 runs and compare 64K with 256K "
            "at a ratio of at most 8 (with the baseline counted as at least 100 milliseconds), and "
            "`test_open_blocks_take_memory_linear_in_their_depth` there compares the memory peak (`tracemalloc`) of "
            "2,000 unclosed blocks with 8,000 at a ratio of at most 8 (with the baseline counted as at least 1 MB); "
            "`tests/test_csharp_masking.py::test_csharp_masking_is_linear` takes the fastest of 5 runs and compares 64K "
            "with 256K on the same terms as the recognizer; these four have no absolute bound.") in paragraph
    symbols = (ROOT / "tests" / "test_csharp_symbols.py").read_text(encoding="utf-8")
    assert "from _timing import" in symbols
    assert symbols.count("large < 8 * max(small, 0.1)") == 2 and "large < 8 * max(small, 1 << 20)" in symbols
    assert "peak(2000), peak(8000)" in symbols
    masking = (ROOT / "tests" / "test_csharp_masking.py").read_text(encoding="utf-8")
    assert "from _timing import" in masking and "large < 8 * max(small, 0.1)" in masking


def test_contributing_names_the_csharp_modules():
    section = _section(CONTRIBUTING, "## Adding or changing language support")
    for phrase in ("`PHP_SUFFIXES`, `CSHARP_SUFFIXES`, `SWIFT_SUFFIXES`, and `EXTENSION_MAP`",
                   "`rust_symbols.py`, `php_symbols.py`, `csharp_symbols.py`, and `swift_symbols.py` only `source_masking.py`",
                   "as `jvm_symbols.py`, `rust_symbols.py`, `php_symbols.py`, `csharp_symbols.py`, and `swift_symbols.py` do",
                   "as Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ files get theirs",
                   "`bin` and `obj` next to a `*.csproj`", "`CSHARP_OUTPUT_DIRS`",
                   "a build file named by its suffix, such as `*.csproj`, matches by name or suffix",
                   "or a `*.sln` that names a `.csproj`", "`DETECTION_ORDER`, a predicate per language",
                   "the C# projects in `csharp_projects.py`", "`php_standard`, `csharp_standard`, and `swift_standard` do",
                   "`tests/test_php_docs.py`, `tests/test_csharp_docs.py`, and `tests/test_swift_docs.py` do"):
        assert phrase in section, phrase
    from headrace import source_walk
    assert hasattr(source_walk, "CSHARP_OUTPUT_DIRS") and hasattr(source_walk, "matches_build_file")


# ---------- the guard itself ----------

@pytest.mark.parametrize("wrong", [
    "C# constants in `UPPER_SNAKE_CASE`", "`.csx`", "`.cshtml` files are", "`.razor` files are",
    "`packages` directory next to a solution is skipped", "C#, then Python", "`.slnf` solution filters are read",
    "declares, or one below it, is the project's own", "declares, at or below it, is external",
])
def test_wrong_variants_are_absent(wrong):
    for name, text in (("README", README), ("CONFIG", CONFIG), ("API", API), ("CHANGELOG", CHANGELOG)):
        assert wrong not in text, (name, wrong)


def test_api_documents_the_project_map_of_forbidden_patterns():
    bullet = _line(API, "- `ForbiddenPatternChecker(config)`")
    assert ('`check(code, language, tree=None, file_path="", project_map=None)`' in bullet
            and "for a C# file `project_map` (the scan results) gives the global usings of the file's project" in bullet)


def test_forbidden_patterns_take_the_project_map():
    """The signature the API documents, and the exported_types shape (cluster C)"""
    import inspect
    assert list(inspect.signature(ForbiddenPatternChecker.check).parameters) == \
        ["self", "code", "language", "tree", "file_path", "project_map"]
