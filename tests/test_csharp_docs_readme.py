"""The GUIDE "Features" rows, directory mode, scan scope, known limitations and project layout describe the C#
support the way the code behaves (split out of tests/test_csharp_docs.py, which keeps the GUIDE "Supported
languages" part)."""
from headrace.checkers.naming import NamingChecker
from headrace.checkers.coverage import CSHARP_EXEMPT_DIRECTORY
from headrace.csharp_symbols import CSHARP_TEST_DIR_NAMES, CSHARP_TEST_SUFFIXES, NATIVE_ATTRIBUTES, csharp_symbols

from _csharp_docs import ROOT, README, OUTSIDE_NOTE, UNREADABLE_NOTE, _section
from test_csharp_docs import _line, _feature_row


# ---------- GUIDE: Features ----------

def test_applies_to_cells_name_csharp():
    for row in ("Layer dependencies", "Naming", "Duplicate detection", "Test-file check", "Forbidden patterns",
                "Circular dependencies", "Skipped checks"):
        assert _feature_row(row)[-1] == "Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R", row
    assert _feature_row("Size limits")[-1] == (
        "File length (lines): Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R; function length (lines): Python and R, and "
        "JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra; "
        "methods per class: Python, and JS/TS, Java, Kotlin, PHP, C#, Swift, and C++ with the `tree-sitter` extra (off by default: set `size.max_class_methods`; test code left out)"
        "; nesting depth: Python and R, and JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra")


def test_naming_row_gives_the_csharp_defaults():
    defaults = NamingChecker.LANGUAGE_DEFAULTS["csharp"]
    assert defaults == {"files": None, "classes": "PascalCase", "functions": "PascalCase", "constants": "PascalCase"}
    row = _feature_row("Naming")[1]
    assert ("for C#, type names (classes, structs, records, enums, and delegates) in `PascalCase` and interface names "
            "as `I` followed by `PascalCase`, method and local function names in `PascalCase`, and constants (`const` "
            "fields) in `PascalCase` by default, as the .NET naming guidelines have them, with file names checked only "
            "when configured, and a `#pragma warning disable` range or a `[SuppressMessage]` attribute for `IDE1006`, "
            "`CA1707`, or `CA1715` exempts a name") in row
    # Wrong variants: constants in UPPER_SNAKE_CASE, or method names in camelCase
    assert "constants (`const` fields) in `UPPER_SNAKE_CASE`" not in row
    assert "method and local function names in `camelCase`" not in row
    violations = NamingChecker({}, "csharp").check(
        "interface Store { }\ninterface IStore { }\nclass C { const int max_size = 1; const int MaxSize = 2; "
        "void run() { } void Run() { } }\n", "src/C.cs")
    assert sorted(v.message for v in violations) == [
        "class name 'Store' does not follow the naming convention",
        "constant name 'max_size' does not follow the naming convention",
        "function name 'run' does not follow the naming convention"]


def test_test_file_row_gives_the_csharp_rule():
    row = _feature_row("Test-file check")[1]
    assert ("for C#, the default test names are `<Stem>Tests.cs`, `<Stem>Test.cs`, and `<Stem>Specs.cs`, in any test "
            "location (below a directory named `tests`, `test`, `Tests`, or `Test`, or one whose name ends in `Tests`, "
            "`Test`, or `Specs`, or in a test project) or next to the source; a source whose stem holds a `.` "
            "(`JArray.Async.cs`, `Checkout.cshtml.cs`) is also tested by the test names of the stem before its first "
            "`.` (`JArrayTests.cs`, `CheckoutTests.cs`); and a file that declares no method with a body in a class, "
            "struct, or record (interfaces, enums, delegates, `GlobalUsings.cs`, a `Program.cs` of top-level "
            "statements) and the files below a `Migrations` directory need no test") in row
    assert CSHARP_EXEMPT_DIRECTORY == "Migrations"
    assert CSHARP_TEST_DIR_NAMES == {"tests", "test", "Tests", "Test"}
    assert CSHARP_TEST_SUFFIXES == ("Tests", "Test", "Specs")


def test_skipped_checks_row_quotes_the_csharp_sentence():
    row = _feature_row("Skipped checks")[1]
    assert f'a `.cs` file of a project whose language is not `csharp` lists `{OUTSIDE_NOTE}`' in row
    assert "(the Kotlin, Rust, PHP, C#, Swift, and C++ sentences name their language)" in row
    assert "a generated Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, or R file" in row
    assert OUTSIDE_NOTE == "all checks (the project language is <language>; set --language csharp to check C# files)"


def test_layer_duplicate_pattern_and_cycle_rows_describe_csharp():
    layers = _feature_row("Layer dependencies")[1]
    assert ("by namespace prefix on `.` segments in C#, for example `Newtonsoft.Json` or `System.Data`, where the "
            "namespaces and types the project's files declare map each `using` directive, and each type name a file "
            "uses from its enclosing namespaces, to the files that declare them") in layers
    assert ("and so does C# function length, for methods, constructors, destructors, and local functions from the line "
            "of their name to the end of the body, attributes and doc comments excluded, each a leaf") in \
        _feature_row("Size limits")[1]
    duplicates = _feature_row("Duplicate detection")[1]
    for phrase in ("In C#, the check compares types (classes, structs, records, interfaces, enums, and delegates) by "
                   "their fully qualified names and generic arity, case-sensitively",
                   "within one project, and across two projects where one references the other when the type in the "
                   "referenced project is `public`, so `internal` types of different projects never clash",
                   "`partial` types, nested types, file-local types (`file class`), methods (extension methods "
                   "included), and generated files do not participate, the files of test projects and test paths are "
                   "test files, C# has no common names, and `duplication.ignore` matches a C# type name without its "
                   "arity, case-sensitively"):
        assert phrase in duplicates, phrase
    patterns = _feature_row("Forbidden patterns")[1]
    assert ("in C# `Process.Start` that runs a shell (`cmd`, `cmd.exe`, `sh`, `bash`, `/bin/sh`, or `/bin/bash` with "
            "`/c`, `/C`, or `-c`), with the program and its arguments, through `new ProcessStartInfo(...)`, or through "
            "a `ProcessStartInfo` whose initializer sets `FileName` and `Arguments`, every construction of a "
            "`BinaryFormatter` and `.Deserialize(` in a file that constructs one (a receiver the file declares only "
            "with other types, such as a `JsonSerializer`, excepted), `Assembly.Load`, `LoadFrom`, "
            "`LoadFile`, `UnsafeLoadFrom`, and `LoadWithPartialName`, `CSharpScript.EvaluateAsync`, `RunAsync`, and "
            "`Create`, and SQL text built with `+` or an interpolated string with holes in `new SqlCommand(...)`, "
            "`.CommandText = ...`, or `.CommandText += ...`, a class matched through its namespace and the usings of the file and the global "
            "usings of its project, qualified or not, while a declaration and `nameof(...)` are no calls;") in patterns
    cycles = _feature_row("Circular dependencies")[1]
    assert ("in C#, the types a file uses from its own namespace and the enclosing ones are dependencies too, so "
            "file-level cycles include files of one namespace, which Java and Kotlin do not record") in cycles


# ---------- GUIDE: directory mode, environment, scan scope, known limitations, layout ----------

def test_directory_mode_and_language_variable_name_csharp_files():
    assert ("in a PHP project the `.php` files, in a C# project the `.cs` files, in a Swift project the `.swift` files "
            "(`check` lists the package manifests with their note alone, and `report` leaves them out), and in a C++ "
            "project the C++ files, headers and parts included; when they find no such file"
            in README)
    assert ("the `.php` files when it is `php`, the `.cs` files when it is `csharp`, the `.swift` files when it is "
            "`swift`, and the C++ files, headers and parts included, when it is `cpp` (for values, see \"Supported "
            "languages\")") in README
    for variable in ("HEADRACE_TREE_SITTER_MAX_KB", "HEADRACE_TREE_SITTER_TIMEOUT"):
        assert "function length (lines) for JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ is recorded as 0" in \
            _line(README, f"| `{variable}` |")


def test_scan_scope_names_the_dotnet_build_output():
    scope = _line(README, "- **Scan scope**:")
    assert ("Next to a `*.csproj` project file (the project root's or a nested project's), `bin` and `obj` (the build "
            "output and intermediate files of the .NET SDK) are skipped at any depth, and so are `TestResults` next to a "
            "`*.sln`, `*.slnx`, or `*.csproj` (the test runner's results) and `artifacts/bin` and `artifacts/obj` next "
            "to a `Directory.Build.props`, `*.sln`, or `*.slnx` (the SDK's artifacts output layout), unless the "
            "directory holds a `*.csproj` of its own; a `packages` directory next to a solution is scanned.") in scope


def test_regex_bullet_names_csharp_with_the_measured_languages():
    bullet = _line(README, "- **Regex-based parsing is approximate**")
    assert "JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ functions is likewise recorded as 0" in bullet


def test_known_limitations_give_the_csharp_rules():
    item = _line(README, "- **C# recognition is approximate**:")
    for phrase in ("scan results, naming, duplicate detection, the test-file check, and the function length check share "
                   "the same set of regex rules, with or without tree-sitter",
                   "a lone CR counts as a line break",
                   "a declaration written in both an `#if` and an `#else` branch is recorded once per branch, and a "
                   "branch pair whose braces do not balance leaves the rest of the file inside the block it opens",
                   "destructors (recorded as `~Name`), operators (recorded as `operator+` and the like)",
                   "properties, indexers, events, and accessors are no functions, and fields other than `const` fields "
                   "are no constants",
                   "a `const` inside a function body is a local constant and is not recorded",
                   "the members of a C# 14 `extension(...)` block are methods of the static class that holds it",
                   "`using A.B;` recorded as `A.B`, `using static A.B.C;` as `static:A.B.C`, an alias "
                   "`using X = A.B.C;` as its target `A.B.C`, and a `global using` with the prefix `global:` "
                   "(`global:A.B`)",
                   "operators, conversion operators, accessors, indexers, and lambdas are not measured",
                   UNREADABLE_NOTE,
                   "the file is parsed a second time with each directive line blanked", "a declaration whose "
                   "alternative heads or bodies sit in different `#if` branches",
                   "`FileName` and `Arguments` set in separate statements, and `Process.Start(psi)` with `psi` built "
                   "elsewhere, are not followed",
                   "a `using` directive written inside a namespace block applies to the whole file",
                   "a global using alias binds no name",
                   "`string.Format` and `string.Concat` are not read as text built from values",
                   "Duplicate detection compares types, and extension methods are not compared.",
                   "`.editorconfig` naming rules are not read",
                   "assembly-level suppressions (`[assembly: SuppressMessage(...)]`, as `GlobalSuppressions.cs` holds "
                   "them) are not read",
                   "`[DllImport]`, `[LibraryImport]`, and `extern` methods keep their native names and are not checked",
                   "`.slnf` solution filters are not read",
                   "a `<Compile Remove>` pattern other than a plain directory or a `**` glob is ignored",
                   "a `<Compile Include>` that reaches outside the project directory is not followed",
                   "a property or item with a `Condition` attribute is read only when the condition is `true` or "
                   "`$(MSBuildProjectName.EndsWith('X'))`, optionally negated with `!`"):
        assert phrase in item, phrase
    assert NATIVE_ATTRIBUTES == {"DllImport", "LibraryImport"}
    native = ("using System.Runtime.InteropServices;\nstatic class N {\n  [DllImport(\"u\")] static extern int msg_box();\n"
              "  [LibraryImport(\"u\")] static partial int get_tick();\n  static extern int raw_call();\n}\n")
    assert NamingChecker({}, "csharp").check(native, "src/N.cs") == []
    assigned = csharp_symbols("[assembly: SuppressMessage(\"Style\", \"IDE1006\")]\nclass lower { }\n")
    assert not assigned.types[0].allowed


def test_dependency_item_states_the_csharp_lookup_and_its_limits():
    item = _line(README, "- **Recognition of dependencies between files**:")
    for phrase in ("Rust `use` paths, PHP `use` imports and includes, C# `using` directives and the type names a C# "
                   "file uses from its enclosing namespaces,",
                   "each `.cs` file belongs to the project of the nearest `*.csproj` above it",
                   "a project sees its own files and those of the projects it references with `<ProjectReference>`, "
                   "transitively for an SDK-style project",
                   "a file of a non-test project never links to test code",
                   "`using A.B;` links to the visible files that declare namespace `A.B` and a type whose name the "
                   "importing file uses as an identifier",
                   "the enclosing namespaces innermost first, the file's own included, then the global namespace, then "
                   "the file's and the project's usings (an alias before a namespace using), and the first level that "
                   "declares the name gives the edges",
                   "so C# file cycles include references within one namespace, which Java and Kotlin do not record",
                   "A namespace the project declares a type in (`Microsoft.Extensions.DependencyInjection` extension "
                   "hosts, `System.*` polyfills) counts as the project's own for every using of it, and a dependency "
                   "used only through extension methods gives no edge."):
        assert phrase in item, phrase
    assert "every Go function, Java method, Rust function, PHP function, C# function, Swift function, and R function is a leaf" in \
        _line(README, "- **Container and leaf functions**:")


def test_project_layout_lists_the_csharp_modules():
    layout = _section(README, "## Project layout")
    assert "│   ├── csharp_projects.py     # C# projects from .csproj files, the project that owns each file, and the " \
           "test projects" in layout
    assert "│   ├── csharp_symbols.py      # C# functions, types, constants, using directives, and namespaces, with " \
           "lines" in layout
    assert (ROOT / "src" / "headrace" / "csharp_symbols.py").is_file()
    assert (ROOT / "src" / "headrace" / "csharp_projects.py").is_file()


def test_rule_inference_row_matches_directories_without_regard_to_case():
    row = _feature_row("Rule inference")[1]
    assert "matched without regard to case, so the `Controllers`, `Models`, and `Services` of an ASP.NET application " \
           "make layers" in row
