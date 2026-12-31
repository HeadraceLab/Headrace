"""CONFIG.md sections 2 to 6, 10 and 11 describe the C# layers, forbidden packages, naming rules, generated files,
function length, duplicates, test-file check, scan scope and dangerous calls the way the code behaves (split out of
tests/test_csharp_docs.py, which keeps the GUIDE "Supported languages" part)."""
from headrace import Headrace
from headrace.checkers.base import is_generated, is_test_path
from headrace.checkers.naming import NamingChecker
from headrace.checkers.patterns import ForbiddenPatternChecker
from headrace.checkers.coverage import TestCoverageChecker
from headrace.core import GENERATED_FILE_SKIPS
from headrace.csharp_symbols import GENERATED_HEADER_LINES, TEST_ATTRIBUTES, csharp_symbols, is_csharp_test_path

from _csharp_docs import (CONFIG, OUTSIDE_NOTE, INSTALL_NOTE, UNREADABLE_NOTE, SHELL_SUGGESTION, FORMATTER_SUGGESTION,
                          ASSEMBLY_SUGGESTION, SCRIPT_SUGGESTION, SQL_SUGGESTION, CSPROJ, _section, _cells, _write,
                          _config_section)
from test_csharp_docs import _line


# ---------- CONFIG.md section 2 ----------

def test_config_layers_section_covers_csharp():
    block = _config_section(2)
    assert "The layer dependency check applies to Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files." in block
    bullet = _line(block, "   - C# `using` directives name")
    for phrase in ("resolve through the namespaces and types that the project's scanned `.cs` files declare and the "
                   "project files (`*.csproj`) that own them",
                   "Each `.cs` file belongs to the project of the nearest `*.csproj` on the way up to the project root",
                   "a file with none belongs to an implicit project of the root",
                   "when two project files share a directory, the one named like the directory owns the files, else the "
                   "first in name order",
                   "transitively when it is an SDK-style project (`<Project Sdk=\"...\">`), whatever its "
                   "`DisableTransitiveProjectReferences`, and directly when it is an old-style one",
                   "a file of a non-test project never resolves into test code",
                   "`using A.B;` points to the visible files that declare namespace `A.B` and a type whose name the "
                   "importing file uses as an identifier",
                   "`using static A.B.C;` and an alias `using X = A.B.C;` point to the visible files that declare type "
                   "`C` in namespace `A.B` (every part of a `partial` type), else to those of the type `B` of namespace "
                   "`A` that holds a nested `C` (for `using static`, the holding type any number of levels out, such as "
                   "`A` of namespace `App` for `using static App.A.B.Level;` with "
                   "`class A { class B { enum Level { ... } } }`), else to namespace `A.B.C` as a using does",
                   "a `global using`, and a `<Using Include>` item (with `Static` and `Alias`) of the project file or of "
                   "the nearest `Directory.Build.props` at or above its directory, applies to every file of the project",
                   "the enclosing namespaces of the file are searched innermost first (the file's own namespace "
                   "included), then the global namespace, then the file's usings and the project's global usings (an "
                   "alias before a namespace using), and the first level that declares the name gives the edges",
                   "a project file larger than 1 MB, one holding `<!DOCTYPE` or `<!ENTITY`, and one that is not XML or "
                   "not an MSBuild project (its root is no `Project` element, or it names an encoding that does not "
                   "exist), is read as an empty project, and named in the result's `skipped_checks`"):
        assert phrase in bullet, phrase
    external = _line(block, "3. In Python, imports whose top-level name")
    assert ("In C#, a namespace that no visible scanned file declares exactly, and that neither equals nor is a "
            "`.`-segment prefix of the `RootNamespace` or `AssemblyName` of a visible project (each defaulting to the "
            "project file name), is external (the .NET libraries, NuGet packages, and the namespaces of the SDK's "
            "implicit usings, and also a namespace above one the project declares, such as `System` above a "
            "`System.Diagnostics.CodeAnalysis` polyfill) and belongs to no layer.") in external


def test_config_forbidden_packages_cover_csharp():
    block = _section(CONFIG, "### Forbidden packages")
    assert "applies to every Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R file" in block
    bullet = _line(block, "- C#:")
    for phrase in ("the entry is a namespace or a prefix of one, matched on `.` segments",
                   "`Newtonsoft.Json` matches `using Newtonsoft.Json;` and `using Newtonsoft.Json.Linq;`, and leaves "
                   "`Newtonsoft.JsonX` to other entries",
                   "a `using static` is matched on the path of its type (`System.Console` matches "
                   "`using static System.Console;`), an alias on its target (`Newtonsoft` matches "
                   "`using Json = Newtonsoft.Json;`), and a `global using` in the file that writes it, and `global::` is "
                   "dropped",
                   "A namespace the project declares a type in (`Microsoft.Extensions.DependencyInjection` extension "
                   "hosts, `System.*` polyfills) counts as the project's own for every using of it, and a dependency "
                   "used only through extension methods gives no edge."):
        assert phrase in bullet, phrase


def test_config_forbidden_packages_match_csharp_usings(tmp_path):
    """The prefix rule of the C# bullet, run (cluster B: forbidden_packages for C#)"""
    _write(tmp_path, {"App.csproj": CSPROJ, ".headrace/rules.yaml": "forbidden_packages: [Newtonsoft.Json]\n",
                      "src/A.cs": "using Newtonsoft.Json.Linq;\nusing Newtonsoft.JsonX;\nnamespace App;\nclass A { }\n"})
    result = Headrace(str(tmp_path)).check_file("src/A.cs")
    assert [v.line for v in result.violations if v.type == "dependency"] == [1]


# ---------- CONFIG.md section 3 ----------

def test_config_naming_fields_and_defaults_have_csharp():
    block = _config_section(3)
    assert "The naming check applies to Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files." in block
    assert "for C#, classes, structs, records, interfaces, enums, and delegates, nested ones included;" in \
        _line(block, "| `classes` | Class names")
    assert "for C#, methods and local functions: constructors, destructors, and operators are not checked;" in \
        _line(block, "| `functions` | Function names")
    assert "for C#, `const` fields of a type at every visibility;" in _line(block, "| `constants` | Module-level")
    header = _cells(_line(block, "| Item | Python projects |"))
    assert header[-2] == "C# projects"
    assert _cells(_line(block, "| `files` | `snake_case`"))[-2] == "Not checked (checked only when configured)"
    assert _cells(_line(block, "| `classes` | `PascalCase`"))[-2] == "`PascalCase` (an interface: `I` followed by `PascalCase`)"
    assert _cells(_line(block, "| `functions` | `snake_case`"))[-2] == "`PascalCase` (methods and local functions)"
    assert _cells(_line(block, "| `constants` | `UPPER_SNAKE_CASE`"))[-2] == "`PascalCase` (`const` fields)"


def test_config_naming_section_gives_the_csharp_rules():
    bullet = _line(_config_section(3), "- C# names are taken from the source")
    for phrase in ("an interface name is `I` followed by a `PascalCase` name (`IStore`, not `Store`)",
                   "reported as `class name '...'`", "as `function name '...'`", "`const` fields as `constant name '...'`",
                   "a method with a `[Fact]`, `[Theory]`, `[Test]`, `[TestCase]`, `[TestCaseSource]`, `[TestMethod]`, or "
                   "`[DataTestMethod]` attribute",
                   "every function of a test file by the C# path rule",
                   "naming reads the file's content and path alone and never the project index",
                   "`[DllImport]`, `[LibraryImport]`, and `extern` methods carry the name of the native entry point and "
                   "are not checked",
                   "`#pragma warning disable` with no id, or with a comma-separated list that holds `IDE1006` (the naming "
                   "rule), `CA1707` (underscores), or `CA1715` (the `I` prefix)",
                   "(to the end of the file without one)",
                   "a `[SuppressMessage]` attribute that names one of those ids, written on the item or on a type that "
                   "holds it",
                   "an id that names another rule exempts nothing",
                   "Verbatim identifiers (`@class`) are checked without the `@`."):
        assert phrase in bullet, phrase
    assert TEST_ATTRIBUTES == {"Fact", "Theory", "Test", "TestCase", "TestCaseSource", "TestMethod", "DataTestMethod"}
    checker = NamingChecker({}, "csharp")
    code = "class C {\n  [Fact] public void adds_two() { }\n  [Xunit.FactAttribute] public void adds_three() { }\n}\n"
    assert checker.check(code, "src/C.cs") == []
    assert checker.check("class C { void adds_two() { } }\n", "src/App.Tests/C.cs") == []
    assert len(checker.check("class C { void adds_two() { } }\n", "src/App/C.cs")) == 1
    unrestored = "#pragma warning disable IDE1006\nclass lower { }\nclass lower2 { }\n"
    assert checker.check(unrestored, "src/A.cs") == []
    assert [t.name for t in csharp_symbols("class @class { }\n").types] == ["class"]


def test_config_file_name_rule_covers_csharp():
    rule = _line(_section(CONFIG, "### File name rules"), "- For Python, the stem")
    assert "for JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++, it is the part before the first dot" in rule
    assert "and of `Form1.Designer.cs` is `Form1`" in rule
    checker = NamingChecker({"files": "PascalCase"}, "csharp")
    assert checker.check("class C { }\n", "src/Order.Extensions.cs") == []
    assert len(checker.check("class C { }\n", "src/order_extensions.cs")) == 1


def test_config_describes_generated_csharp_files():
    block = _section(CONFIG, "### Generated C# files")
    for phrase in ("A C# file is generated when its name ends in `.g.cs`, `.g.i.cs`, `.Designer.cs`, or "
                   "`.AssemblyInfo.cs` (in any case",
                   f"when a comment within its first {GENERATED_HEADER_LINES} lines holds `<auto-generated`",
                   "or when a type that no other type holds carries a `[GeneratedCode(...)]` attribute "
                   "(`GeneratedCodeAttribute` and the qualified `System.CodeDom.Compiler.GeneratedCode` included)",
                   "Text in strings is no marker.",
                   '"naming (generated file)", "file length (generated file)", "function length (generated file)", and '
                   '"test file check (generated file)"',
                   "layer dependencies and forbidden patterns still run, and a generated C# file takes no "
                   "part in duplicate detection (section 5)",
                   "Every check reads the name rule from the path of the file"):
        assert phrase in block, phrase
    assert GENERATED_FILE_SKIPS == ("naming (generated file)", "file length (generated file)",
                                    "function length (generated file)", "test file check (generated file)")
    assert is_generated("class C { }\n", "csharp", "src/Resources.DESIGNER.CS")
    assert is_generated("[System.CodeDom.Compiler.GeneratedCode(\"t\", \"1\")]\nclass C { }\n", "csharp", "src/C.cs")
    assert is_generated("[GeneratedCodeAttribute(\"t\", \"1\")]\nclass C { }\n", "csharp", "src/C.cs")
    assert not is_generated("class O { [GeneratedCode(\"t\", \"1\")] class I { } }\n", "csharp", "src/C.cs")
    assert not is_generated("\n" * GENERATED_HEADER_LINES + "// <auto-generated/>\nclass C { }\n", "csharp", "src/C.cs")


# ---------- CONFIG.md sections 4 to 6 ----------

def test_config_size_section_gives_the_csharp_function_length_rules():
    block = _config_section(4)
    assert "| `max_file_lines` | the file's language family's (Built-in limits by language below) | Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R (the file's lines) |" in block
    assert "| `max_function_lines` | the file's language family's (Built-in limits by language below) | Python (Python's `ast`) and R (Headrace's own reader); JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra |" \
        in block
    for phrase in ("For C#, the functions the C# rules recognize (see \"C# recognition is approximate\" in docs/GUIDE.md) are "
                   "measured with tree-sitter when they have a body: methods (the members of a C# 14 `extension(...)` "
                   "block included), constructors, destructors, and local functions, from the line of their name to the "
                   "end of the body (the closing brace of a block body, or the end of the expression of an "
                   "expression-bodied `=>` member), attributes and doc comments excluded",
                   "operators, conversion operators, the accessors of properties, indexers, and events (`get`, `set`, "
                   "`init`, `add`, and `remove` with a body or an expression, an expression-bodied property or indexer "
                   "included), and lambdas are not measured",
                   "a declaration that `#if` directives split, for example between its signature and its body, is such "
                   "a part",
                   f'`{INSTALL_NOTE}`', f'"{UNREADABLE_NOTE}"',
                   "the other notes read as the Go ones with `C#` in place of `Go`",
                   "Every C# function is a leaf as well: a lambda counts toward the function that holds it, and a local "
                   "function is measured on its own and counts toward the function that holds it.",
                   "for C# with tree-sitter installed, so do the functions the C# rules recognize, every one of them a "
                   "leaf"):
        assert phrase in block, phrase


def test_config_csharp_skip_sentences_are_real():
    """The sentences of section 4, as core writes them (cluster C: C# function length)"""
    from headrace import core, tree_sitter_parser
    assert core.function_length_skip("C#", tree_sitter_parser.NOT_INSTALLED) == INSTALL_NOTE
    assert core.function_length_skip("C#", tree_sitter_parser.UNREADABLE, 2) == UNREADABLE_NOTE.replace("N", "2", 1)
    assert core.FUNCTION_LENGTH_LABELS["csharp"] == "C#"


def test_config_duplicates_section_covers_csharp():
    block = _config_section(5)
    assert "(for Java, Kotlin, Rust, PHP, and C#, types as well; for Swift, types alone)" in block
    bullet = _line(block, "- C#: the check compares types")
    for phrase in ("the classes, structs, records, interfaces, enums, and delegates that no other type holds, by their "
                   "fully qualified names, the namespace and the name with its generic arity",
                   "case-sensitively, as the compiler does",
                   "Two files of one project that declare one name clash (a compile error), and so do two files of "
                   "projects where one references the other, transitively, when the declaration in the referenced "
                   "project is `public` (the compiler then warns with CS0436 and takes the referencing project's own)",
                   "an `internal` type, such as a polyfill copied into several projects, never clashes across projects",
                   "projects that do not reference each other are never compared",
                   "`partial` types (every part of them), nested types, file-local types (`file class`), methods (C# "
                   "has no free functions, and extension methods are not compared), generated files, and test files "
                   "(the files of a test project, or by their path, as section 6 counts them) take no part",
                   "`skip_common_names` skips no C# name, and `duplication.ignore` matches a C# type name without its "
                   "arity, case-sensitively",
                   "A duplicate is reported as `class name '...'` with the name the scan results record "
                   "(`` Result`1 ``)."):
        assert phrase in bullet, phrase
    assert "(Python, JS/TS, Go, Java and Kotlin, Rust, PHP, C#, or Swift)" in block
    assert "a PHP file with the other PHP files, a C# file with the other C# files, and a Swift file" in block
    assert "for C#: none, since the namespace tells apart the names the other languages list here" in \
        _line(block, "| `skip_common_names` |")


def test_csharp_duplicate_fields_follow_the_documented_rule(tmp_path):
    """The scan entry holds the types that take part, with the CLR arity (the foundation's half of section 5)"""
    _write(tmp_path, {"App.csproj": CSPROJ,
                      "src/Result.cs": "namespace App.Models;\npublic class Result<T> { public class Inner { } }\n"
                                       "public partial class Order { }\n",
                      "tests/ResultTests.cs": "namespace App.Tests;\npublic class ResultTests { }\n"})
    entries = {e["path"]: e for e in Headrace(str(tmp_path)).scan_project()["files"]}
    assert [item[:2] for item in entries["src/Result.cs"]["exported_types"]] == [["Result`1", "App.Models"]]
    assert entries["tests/ResultTests.cs"]["exported_types"] == []


def test_csharp_duplicates_are_reported_by_fully_qualified_name(tmp_path):
    """The duplicate rule of section 5, run (cluster C: C# in DuplicationChecker)"""
    _write(tmp_path, {"App.csproj": CSPROJ,
                      "src/A/User.cs": "namespace App.Models;\npublic class User { }\n",
                      "src/B/User.cs": "namespace App.Models;\npublic class User { }\n",
                      "src/C/User.cs": "namespace App.Dto;\npublic class User { }\n",
                      "src/D/Part.cs": "namespace App.Models;\npublic partial class Part { }\n",
                      "src/E/Part.cs": "namespace App.Models;\npublic partial class Part { }\n"})
    guard = Headrace(str(tmp_path))
    for path, expected in (("src/A/User.cs", 1), ("src/B/User.cs", 1), ("src/C/User.cs", 0), ("src/D/Part.cs", 0)):
        found = [v for v in guard.check_file(path).violations if v.type == "duplication"]
        assert len(found) == expected, path


CSHARP_TEST_FILE_PHRASES = (
                   "a C# file that declares no method with a body in a class, struct, record, or C# 14 `extension` "
                   "block (a file of interfaces, enums, delegates, records and classes without methods, whose properties "
                   "are no methods, or of nothing but `using` directives and attributes, such as `GlobalUsings.cs` and "
                   "`AssemblyInfo.cs`, and a `Program.cs` of top-level statements, whose local functions are no "
                   "methods), and the C# files below a `Migrations` directory (the migrations Entity Framework Core "
                   "writes)",
                   "generated Java, Kotlin, Rust, PHP, C#, Swift, and C++ files (section 3)",
                   "A C# file counts when it lies below a directory named `tests`, `test`, `Tests`, or `Test`, or below "
                   "one whose name ends in `Tests`, `Test`, or `Specs` (the test projects `App.Tests`, `UnitTests`, "
                   "`IntegrationTests`, `App.Specs`), at any depth and matched as written, or when its stem ends in "
                   "`Tests`, `Test`, or `Specs` (`OrderServiceTests.cs`)",
                   "a C# file also counts when its project (section 2) is a test project: "
                   "`<IsTestProject>true</IsTestProject>` in the project file or in its `Directory.Build.props`, a "
                   "`<PackageReference>` to `Microsoft.NET.Test.Sdk`, `xunit`, `xunit.core`, `xunit.v3`, "
                   "`xunit.runner.visualstudio`, `NUnit`, `NUnit3TestAdapter`, `MSTest`, `MSTest.TestFramework`, "
                   "`MSTest.TestAdapter`, or `TUnit` (compared without regard to case, with or without a `Version`), or "
                   "a project directory or file name ending in `.Tests`, `.Test`, `.UnitTests`, `.IntegrationTests`, or "
                   "`.Specs`",
                   "One predicate decides what is test code for the test-file check, duplicate detection (section 5), "
                   "and import resolution (section 2), while the naming check reads the path rule alone (section 3)",
                   "a PHP file follows the PHP rule above, and a C# file the C# rule",
                   "  - C#: `<Stem>Tests.cs`, `<Stem>Test.cs`, or `<Stem>Specs.cs` (the xUnit, NUnit, and MSTest "
                   "names, and the name of a specification-style test), in any test location or next to the source: "
                   "`src/App/Services/OrderService.cs` is tested by `tests/App.Tests/Services/OrderServiceTests.cs`",
                   "For a C# file, it names `tests/<Stem>Tests.cs`, for example `tests/OrderServiceTests.cs` for "
                   "`OrderService.cs`",
                   "for Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R source files")


def test_config_test_file_section_covers_csharp(tmp_path):
    block = _config_section(6)
    assert "`.rs` for Rust; `.php` for PHP; `.cs` for C#;" in block
    for phrase in CSHARP_TEST_FILE_PHRASES:
        assert phrase in block, phrase
    # The rules, run
    assert is_csharp_test_path(["src", "App.UnitTests"], "Helper.cs") and is_csharp_test_path([], "OrderServiceTests.cs")
    assert not is_csharp_test_path(["TESTS"], "Helper.cs") and not is_csharp_test_path(["testdata"], "Helper.cs")
    assert is_test_path("src/App.Specs/Helper.cs") and not is_test_path("testdata/Helper.cs")
    assert TestCoverageChecker.example_test_name("OrderService.cs") == "tests/OrderServiceTests.cs"
    _write(tmp_path, {"App.csproj": CSPROJ,
                      "src/Services/OrderService.cs": "namespace App;\npublic class OrderService { public void Run() { } }\n",
                      "src/Services/Plain.cs": "namespace App;\npublic class Plain { public void Run() { } }\n",
                      "tests/App.Tests/Services/OrderServiceTests.cs": "public class OrderServiceTests { }\n",
                      "src/IStore.cs": "namespace App;\npublic interface IStore { void Save(); }\n",
                      "src/GlobalUsings.cs": "global using System;\n",
                      "src/Program.cs": "var x = 1;\nint Twice(int y) => y * 2;\nSystem.Console.WriteLine(Twice(x));\n",
                      "src/Migrations/Initial.cs": "public class Initial { public void Up() { } }\n"})
    guard = Headrace(str(tmp_path))
    for path, findings in (("src/Services/OrderService.cs", 0), ("src/Services/Plain.cs", 1), ("src/IStore.cs", 0),
                           ("src/GlobalUsings.cs", 0), ("src/Program.cs", 0), ("src/Migrations/Initial.cs", 0)):
        found = [v for v in guard.check_file(path).violations if v.type == "test_presence"]
        assert len(found) == findings, path
        if found:
            assert "tests/PlainTests.cs" in found[0].suggestion


# ---------- CONFIG.md sections 10 and 11 ----------

def test_config_scope_section_names_the_csharp_build_files():
    block = _config_section(10)
    assert ("For Java and Kotlin, Rust, PHP, C#, Swift, and C++, the imports resolve through an index of every source file of the "
            "language family in the project and of its build files on disk (`settings.gradle`, `settings.gradle.kts`, "
            "`build.gradle`, `build.gradle.kts`, and `pom.xml`; `Cargo.toml`; `composer.json`; the `*.csproj`, `*.sln`, "
            "`*.slnx`, and `Directory.Build.props` files;") in block


def test_config_patterns_section_covers_csharp():
    block = _config_section(11)
    assert "It covers Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files" in block
    assert f'and a `.cs` file of a project whose language is not `csharp` lists `{OUTSIDE_NOTE}`' in block
    row = _line(block, "| `languages` |")
    assert "`rust`, `php`, `csharp`, `swift`, `cpp`, `r`, or a list of them" in row and "`csharp` covers `.cs` in a C# project" in row
    calls = _section(block, "### Built-in dangerous calls")
    intro = _line(calls, "C# calls are recognized")
    # answer 5 of 2026-12-12: the code of a hole is read (it was "their holes included")
    for phrase in ("comments, the contents of strings (verbatim, raw, and interpolated strings; the code of an "
                   "interpolated string's holes is read as code, its format clauses are not) and character literals, "
                   "and the text of preprocessor directives masked",
                   "the qualified name (such as `System.Diagnostics.Process`) anywhere, and the simple name where a "
                   "`using` of its namespace brings it in",
                   "a `using static` of the class and an alias such as `using P = System.Diagnostics.Process;` bind "
                   "names too, and the global usings of the file's project, read from the scan results, count as the "
                   "file's own",
                   "a declaration of a method of the same name (`void Start(`) and a call inside `nameof(...)` are no "
                   "calls"):
        assert phrase in intro, phrase
    for start, phrase in (
            ("- `Process.Start`", f'reported as `Process.Start with a shell`, with the suggestion "{SHELL_SUGGESTION}"'),
            ("- `Process.Start`", "`FileName` and `Arguments` set in separate statements are not followed, nor is "
                                  "`Process.Start(psi)` with `psi` built elsewhere, and `pwsh` and `powershell -Command` "
                                  "are not counted as shells here"),
            ("- every construction of a `BinaryFormatter`", "each reported as `BinaryFormatter.Deserialize`, with the "
                                                            f'suggestion "{FORMATTER_SUGGESTION}"'),
            ("- `Assembly.Load`", "`Assembly.UnsafeLoadFrom`, and `Assembly.LoadWithPartialName`"),
            ("- `Assembly.Load`", f'each reported under the name of the call, such as `Assembly.LoadFrom`, with the '
                                  f'suggestion "{ASSEMBLY_SUGGESTION}"'),
            ("- `CSharpScript.EvaluateAsync`", f'each reported under the name of the call, such as '
                                               f'`CSharpScript.RunAsync`, with the suggestion "{SCRIPT_SUGGESTION}"'),
            ("- `new SqlCommand(<text>)`", "`string.Format` and `string.Concat` are not read as text built from "
                                           "values"),
            ("- `new SqlCommand(<text>)`", f'reported as `SqlCommand with concatenated text`, with the suggestion '
                                           f'"{SQL_SUGGESTION}"'),
            ("- `new SqlCommand(<text>)`", "`.CommandText` counts in a file whose usings bind `System.Data.SqlClient`, "
                                           "`Microsoft.Data.SqlClient`, or `System.Data.Common`, or that constructs a "
                                           "`SqlCommand`")):
        assert phrase in _line(calls, start), phrase
    assert "A C# finding reads, for example, `forbidden pattern 'Process.Start with a shell': dangerous call`." in calls
    custom = _section(block, "### Custom patterns")
    assert ("and for C#, comments, the contents of strings and character literals, apart from the code of the "
            "holes of interpolated strings (a hole's format clause takes no part), and the text of preprocessor "
            "directives") in custom  # answer 5 of 2026-12-12
    assert "the `.php` files of a PHP project, the `.cs` files of a C# project, and the `.swift` files" in custom


def test_config_csharp_dangerous_calls_are_real(tmp_path):
    """The calls, messages and suggestions of section 11, run (cluster C: C# in ForbiddenPatternChecker)"""
    code = ("using System.Diagnostics;\nusing System.Reflection;\nusing System.Data.SqlClient;\n"
            "using System.Runtime.Serialization.Formatters.Binary;\nusing Microsoft.CodeAnalysis.CSharp.Scripting;\n"
            "class C {\n  void M(string x, System.IO.Stream s) {\n"
            "    Process.Start(\"cmd.exe\", \"/c \" + x);\n"
            "    var f = new BinaryFormatter();\n"
            "    Assembly.LoadFrom(x);\n"
            "    CSharpScript.EvaluateAsync(x);\n"
            "    var c = new SqlCommand(\"select * from t where a = \" + x);\n"
            "    var safe = new SqlCommand(\"select 1\");\n"
            "    Process.Start(\"pwsh\", \"-Command \" + x);\n"
            "    var n = nameof(Process.Start);\n  }\n}\n")
    found = ForbiddenPatternChecker({"dangerous_calls": True}).check(code, "csharp", file_path="src/C.cs")
    by_line = {v.line: (v.message, v.suggestion) for v in found}
    assert by_line == {
        8: ("forbidden pattern 'Process.Start with a shell': dangerous call", SHELL_SUGGESTION),
        9: ("forbidden pattern 'BinaryFormatter.Deserialize': dangerous call", FORMATTER_SUGGESTION),
        10: ("forbidden pattern 'Assembly.LoadFrom': dangerous call", ASSEMBLY_SUGGESTION),
        11: ("forbidden pattern 'CSharpScript.EvaluateAsync': dangerous call", SCRIPT_SUGGESTION),
        12: ("forbidden pattern 'SqlCommand with concatenated text': dangerous call", SQL_SUGGESTION)}
