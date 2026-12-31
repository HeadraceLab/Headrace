"""docs/API.md describes the C# scan entry, the projects, the modules and the skip sentences, and the [Unreleased]
section of docs/CHANGELOG.md records each C# check and each changed behaviour (split out of
tests/test_csharp_docs.py, which keeps the GUIDE "Supported languages" part)."""
import pytest

from headrace import Headrace
from headrace.checkers.naming import NamingChecker
from headrace.core import GENERATED_FILE_SKIPS
from headrace.rule_ui import RuleUI

from _csharp_docs import API, OUTSIDE_NOTE, INSTALL_NOTE, UNREADABLE_NOTE, CSPROJ, _section, _write, _index, _unreleased
from test_csharp_docs import _line


# ---------- docs/API.md ----------

def test_api_values_and_entry_points_name_csharp():
    assert ("| `language` | str or list, optional | Project language: `python`, `javascript`, `typescript`, `go`, `java`, "
            "`kotlin`, `rust`, `php`, `csharp`, `swift`, `cpp`, or `r`, or several of them") in API
    assert "a generated Java, Kotlin, Rust, PHP, C#, or Swift file (section 3 of CONFIG.md)" in _line(API, "- `check_naming(")
    assert "each Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, or Swift file" in _line(API, "| `suggest_refactoring() ->")
    scope = _line(API, "The scan covers the Python and JS/TS files of every project")
    assert "in a PHP project the `.php` files, in a C# project the `.cs` files, and in a Swift project" in scope
    assert "(`python`, `javascript`, `typescript`, `go`, `java`, `kotlin`, `rust`, `php`, `csharp`, or `swift`)" in scope


REFERENCED_NAMES_FIELD = (
    "`referenced_names` (the distinct names starting with an upper-case letter that the file uses outside comments, "
    "strings, and its using directives and namespace declarations, a verbatim identifier without its `@`, the names the "
    "file declares left out, and a name after a `.` left out unless the name before the `.` is one of the file's "
    "aliases, as `Json.SerializeObject` above; a name after `::` is kept; none above 10,000)")


def test_api_referenced_names_follow_the_using_and_dot_rules():
    """R2D-7 (B-1 and B-8), run: using statements count, a name after `.` only after an alias, a name after `::`"""
    from headrace.csharp_symbols import referenced_names
    code = ("using M = App.Models;\nusing A.B;\nnamespace N\n{\n    class C\n    {\n        M.Order o;\n"
            "        Q.Hidden p;\n        Ext::Other u;\n        void F()\n        {\n"
            "            using (var x = new Foo()) { }\n            using var y = new Bar();\n"
            "            using (Qq.Make()) Baz.Run();\n            var n = x.Name;\n        }\n    }\n}\n")
    assert referenced_names(code) == ["Bar", "Baz", "Ext", "Foo", "M", "Order", "Other", "Q", "Qq"]


def test_api_documents_the_csharp_scan_entry(tmp_path):
    assert ('        {"path": "src/Services/OrderService.cs", "language": "csharp", "namespace": "App.Services", '
            '"lines": 19,') in API
    assert ('         "functions": ["Total", "Total", "Place"], "classes": ["IOrderService", "OrderService"], '
            '"top_level_functions": [],') in API
    assert ('         "constants": ["OrderService.MaxItems"], "exported_types": [["IOrderService", "App.Services"], '
            '["OrderService`1", "App.Services"]],') not in API
    assert ('"exported_types": [["IOrderService", "App.Services", "public"], ["OrderService`1", "App.Services", '
            '"public"]],') in API
    assert ("# C# entries also record namespace, constants, exported_types, exported_functions, referenced_names, "
            "generated, top_level_types, and, when the file has them, use_aliases, import_scopes and enum_members") in API
    assert ('         "top_level_types": ["App.Services.IOrderService", "App.Services.OrderService"], '
            '"use_aliases": [["Newtonsoft.Json.JsonConvert", "Json"]],') in API
    fields = _line(API, "The scan covers the Python and JS/TS files of every project")
    for phrase in ("`constants` (the `const` fields as `Type.Name`)",
                   "`exported_types` (the types that take part in duplicate detection, each as `[name, namespace, "
                   "visibility]`, a generic type with its CLR arity suffix, `` Result`1 ``, and the visibility `public` "
                   "for a public type and `internal` for any other)",
                   "`exported_functions` (empty: C# has no free functions)",
                   REFERENCED_NAMES_FIELD,
                   "`functions` lists every function kind, a destructor as `~Name` and an operator as `operator+` and "
                   "the like, and `top_level_functions` stays empty",
                   "C# imports are the `using` directives (`System.Linq`, `static:System.Math` for `using static`, an "
                   "alias as its target, `global:A.B` for a `global using`)",
                   "none above 10,000), `generated`, `top_level_types` (the fully qualified names of the types no other "
                   "type holds, `partial` ones included, such as `App.Services.OrderService`, through which the usings "
                   "of other files resolve), "
                   "`use_aliases` (present only for a file with a using alias whose target is a name: each as `[target, alias]`, as in the example above), `import_scopes` (present only for a file with a using written inside a namespace block or after a file-scoped namespace: each as `[index, namespace]`, the using's index in `imports` and the namespace that encloses it, as for Rust; a using that holds `global::` left out), and `enum_members` (present only for a file that declares an enum: each as `[qualified name, [members]]`, the qualified name such as `App.Events.Level`, a nested enum qualified by every type that holds it, outermost first, such as `App.A.B.Level`, up to 16 holding types, and beyond that by the type that holds it directly); `functions` lists every function kind"):
        assert phrase in fields, phrase
    # The example entry, run
    _write(tmp_path, {"App.csproj": CSPROJ, "src/Services/OrderService.cs": (
        "using System.Linq;\nusing static System.Math;\nusing Json = Newtonsoft.Json.JsonConvert;\n\n"
        "namespace App.Services;\n\npublic interface IOrderService { int Total(); }\n\n"
        "public class OrderService<T> : IOrderService\n{\n    public const int MaxItems = 100;\n\n"
        "    public int Total() => Max(1, 2);\n\n    public string Place(T item)\n    {\n"
        "        return Json.SerializeObject(item);\n    }\n}\n")})
    scan = Headrace(str(tmp_path)).scan_project()
    entry = next(e for e in scan["files"] if e["path"] == "src/Services/OrderService.cs")
    assert (entry["namespace"], entry["lines"], entry["functions"], entry["classes"], entry["top_level_functions"],
            entry["constants"], [item[:2] for item in entry["exported_types"]], entry["exported_functions"], entry["generated"]) == (
        "App.Services", 19, ["Total", "Total", "Place"], ["IOrderService", "OrderService"], [],
        ["OrderService.MaxItems"], [["IOrderService", "App.Services"], ["OrderService`1", "App.Services"]], [], False)
    assert [item[2] for item in entry["exported_types"]] == ["public", "public"]
    assert entry["referenced_names"] == ["Json", "Max", "SerializeObject", "T"]
    assert entry["top_level_types"] == ["App.Services.IOrderService", "App.Services.OrderService"]
    assert entry["use_aliases"] == [["Newtonsoft.Json.JsonConvert", "Json"]]
    assert scan["imports"]["src/Services/OrderService.cs"] == ["System.Linq", "static:System.Math",
                                                               "Newtonsoft.Json.JsonConvert"]


def test_api_documents_csharp_projects():
    assert ('    "csharp_projects": {"projects": {"src/App": {"name": "App", "references": [], "test": false, '
            '"global_usings": [], "sdk": true, "root_namespaces": ["App"]}},') in API
    paragraph = _line(API, "`csharp_projects` is the project model of the scanned `.cs` files")
    for phrase in ("`projects` maps the directory of each project file", "`name` (the project file name without its "
                   "extension), `references` (the directories of the projects it references), `test` (whether it is a "
                   "test project, section 6 of CONFIG.md), `global_usings`",
                   "`sdk` (whether it is an SDK-style project, whose project references are followed transitively",
                   "`root_namespaces` (its `RootNamespace` and `AssemblyName`, each defaulting to the project file name",
                   "`files` maps each scanned `.cs` file to the directory of the project that owns it",
                   "`\"\"` for the implicit project of the root",
                   "every scan result carries it, read again on every scan, and it is empty when the scan holds no `.cs` "
                   "file"):
        assert phrase in paragraph, phrase


def test_api_csharp_projects_are_in_every_scan(tmp_path):
    """Every scan result carries csharp_projects, the empty model without .cs files (cluster B)"""
    (tmp_path / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    assert not Headrace(str(tmp_path)).scan_project()["csharp_projects"]["projects"]
    _write(tmp_path / "cs", {"src/App/App.csproj": CSPROJ, "src/App/Order.cs": "namespace App;\nclass Order { }\n"})
    model = Headrace(str(tmp_path / "cs")).scan_project()["csharp_projects"]
    assert model["files"] == {"src/App/Order.cs": "src/App"}
    assert model["projects"]["src/App"] == {"name": "App", "references": [], "test": False, "global_usings": [],
                                            "sdk": True, "root_namespaces": ["App"]}


COMPILE_TOGETHER = ("`compile_together(a, b)` says whether two files compile together (one project, unless they lie "
                    "below the `Platforms/<name>/` directories of two different platforms, or one project referencing the "
                    "other)")


def test_api_compile_together_keeps_two_platforms_apart(tmp_path):
    """R2D-6 (RR-3), run"""
    files = {"App.csproj": CSPROJ, "Platforms/Android/MainApplication.cs": "namespace App;\nclass MainApplication { }\n",
             "Platforms/iOS/MainApplication.cs": "namespace App;\nclass MainApplication { }\n",
             "Services/MainApplication.cs": "namespace App;\nclass MainApplication { }\n"}
    index = _index(tmp_path, files)
    assert not index.compile_together("Platforms/Android/MainApplication.cs", "Platforms/iOS/MainApplication.cs")
    assert index.compile_together("Platforms/Android/MainApplication.cs", "Services/MainApplication.cs")


def test_api_documents_the_csharp_modules():
    symbols = _line(API, "`headrace.csharp_symbols` holds the C# recognizer.")
    for phrase in ("`csharp_symbols(code)` returns a `CsharpSymbols` with `namespace`, `namespaces`, `functions`, "
                   "`types`, `constants`, and `usings`",
                   "`CsharpFunction` (name, line, kind: `method`, `constructor`, `destructor`, `operator`, or `local`",
                   "`is_csharp_test_path(directories, name)` is the test-path rule of section 6 of CONFIG.md",
                   "`takes_part_in_duplicates(item, generated, path)` the rule of section 5",
                   "`is_generated_csharp(code, path)` the generated-file rule of section 3, which "
                   "`checkers.base.is_generated(code, \"csharp\", path)` applies"):
        assert phrase in symbols, phrase
    projects = _line(API, "`headrace.csharp_projects` holds the C# project index.")
    for phrase in ("`CsharpProjectIndex(model)`", "`project_of(path)`", "`is_test(path)`", "`visible(importer)`",
                   COMPILE_TOGETHER, "`test_projects`",
                   "the one test predicate that import resolution, duplicate detection, and the test-file check share"):
        assert phrase in projects, phrase


def test_api_csharp_example_runs():
    """Each commented line of the csharp_symbols example gives the value its comment names"""
    block = API[API.index("from headrace.csharp_symbols import"):]
    block = block[:block.index("```")]
    namespace = {}
    checked = 0
    for line in block.splitlines():
        if "#" not in line:
            exec(line, namespace)
            continue
        expression, expected = line.split("  #", 1)
        assert repr(eval(expression.strip(), namespace)).replace("'", '"') == expected.strip(), line
        checked += 1
    assert checked >= 4


def test_api_skipped_checks_quote_the_csharp_sentences():
    block = _section(API, "### CheckResult")
    assert (f'- `{OUTSIDE_NOTE}`: the file is a `.cs` file of a project whose language is not `csharp`, so no check ran, '
            "on the same terms as the Go sentence above; the file is checked once the project language is `csharp`;") \
        in block
    assert ("or a C# file whose name ends in `.g.cs`, `.g.i.cs`, `.Designer.cs`, or `.AssemblyInfo.cs`, with "
            "`<auto-generated` in a comment in its first 20 lines, or with `[GeneratedCode]` on a top-level type") in block
    assert "neither does a generated Rust, PHP, C#, or Swift file" in block
    assert (f'- `{INSTALL_NOTE}`: a C# file with functions that have a body, on the same terms as the Go sentences; the '
            'other seven Go sentences have a C# form as well, with `C#` in place of `Go`, for example "function length for '
            'C# (file larger than HEADRACE_TREE_SITTER_MAX_KB)";') in block
    assert f'- "{UNREADABLE_NOTE}": a C# file with syntax the grammar of the extra does not read' in block
    for sentence in ("for a source file of a language other than Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R, one",
                     "a source file of a language other than Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R, when"):
        assert sentence in block, sentence


def test_api_quotes_the_csharp_skip_sentences_of_the_code():
    """The C# function length sentences are written out in core.FUNCTION_LENGTH_SKIPS (cluster C)"""
    from headrace import core, tree_sitter_parser
    assert core.function_length_skip("C#", tree_sitter_parser.NOT_INSTALLED) == INSTALL_NOTE
    assert core.function_length_skip("C#", tree_sitter_parser.TOO_LARGE) == \
        "function length for C# (file larger than HEADRACE_TREE_SITTER_MAX_KB)"
    assert '`core.FUNCTION_LENGTH_SKIPS["C#"]`' in API


def test_api_function_lines_and_tree_sitter_helpers_name_csharp():
    lines = _line(API, "In `function_lines`, 0 means the line count is unknown")
    assert ("For C# with the `tree-sitter` extra, every method, constructor, destructor, and local function the C# rules "
            "recognize that has a body has a line count on the same terms, from the line of its name to the end of the "
            "body (attributes left out), a lambda counting toward the function that holds it and a local function "
            "measured on its own; operators, accessors, and declarations without a body have none, and the functions "
            "of a generated C# file keep 0 as well.") in lines
    assert "Checks use it for JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ function length." in API
    assert "For a Go, Java, Kotlin, Rust, PHP, C#, or Swift file, when some declarations match no tree-sitter record" in API
    assert "when tree-sitter could not read some functions of a Go, Java, Kotlin, Rust, PHP, C#, or Swift file" in API
    assert ("or the C# methods, constructors, destructors, and local functions with a body (as recognized by "
            "`csharp_symbols.csharp_symbols`)") in API
    assert "The skipped-check notes of C# files are `core.FUNCTION_LENGTH_SKIPS[\"C#\"]`, on the same terms." in API


def test_api_scan_scope_and_template_name_csharp():
    scope = _line(API, "When `root` is not given, `should_skip_dir` behaves conservatively")
    assert ("`bin` and `obj` next to a `*.csproj`, `TestResults` next to a `*.sln`, `*.slnx`, or `*.csproj`, and "
            "`artifacts/bin` and `artifacts/obj` next to a `Directory.Build.props`, `*.sln`, or `*.slnx` are skipped at "
            "any depth with or without `root` as well, unless the directory holds a `*.csproj` of its own") in scope
    assert "`csharp_standard`" in API
    assert RuleUI(".").get_template_config("csharp_standard")["naming"] == NamingChecker.default_naming("csharp")
    assert any(t.name == "csharp_standard" and t.description == "C# standard - follows the .NET naming guidelines"
               for t in RuleUI.TEMPLATES)


# ---------- docs/CHANGELOG.md ----------

ADDED_ENTRIES = ("- C# support:", "- C# naming rules:", "- C# test-file check:", "- Generated C# files:",
                 "- C# layer dependencies and import resolution:", "- C# function length:",
                 "- C# duplicate detection:", "- C# forbidden patterns:", "- C# files in other projects:",
                 "- C# modules:")
CHANGED_ENTRIES = ("- C# scan entries", "- C# imports record the `using` directives", "- The `csharp_standard` template",
                   "- Detection of C# projects:", "- .NET build output in every project:",
                   "- Layer inference (`generate_rules`, `headrace init`) matches directory names without regard to case")


@pytest.mark.parametrize("start", ADDED_ENTRIES)
def test_changelog_adds_one_entry_per_csharp_check(start):
    _line(_unreleased("Added"), start)


@pytest.mark.parametrize("start", CHANGED_ENTRIES)
def test_changelog_records_the_changed_csharp_behaviour(start):
    _line(_unreleased("Changed"), start)


def test_changelog_entries_give_the_csharp_rules():
    added = _unreleased("Added")
    support = _line(added, "- C# support:")
    for phrase in ("C# joins Python, JavaScript/TypeScript, Go, Java, Kotlin, Rust, and PHP, as a language family of "
                   "its own", "a `*.sln` or `*.slnx` whose project entries name a `.csproj`",
                   "directly after the Python project marker files", "`--language csharp` (whose help now lists it)",
                   "`HEADRACE_LANGUAGE=csharp`", "a `*.csproj` lies one or two directory levels below the root",
                   "`global.json` and `Directory.Build.props` mark no project", "(for example `{\"csharp\": 52}`)"):
        assert phrase in support, phrase
    naming = _line(added, "- C# naming rules:")
    for phrase in ("the .NET naming guidelines", "interface names as `I` followed by `PascalCase`",
                   "`const` fields in `PascalCase`", "reported as `class name '...'`, `function name '...'`, "
                   "`constant name '...'`, and `file name '...'`", "`IDE1006`, `CA1707`, or `CA1715`",
                   "`[DllImport]`, `[LibraryImport]`, and `extern` methods", "read from the file's content and path alone"):
        assert phrase in naming, phrase
    tests = _line(added, "- C# test-file check:")
    for phrase in ("`<Stem>Tests.cs`, `<Stem>Test.cs`, or `<Stem>Specs.cs`", "`Migrations`", "`csharp_projects`",
                   "the suggestion names `tests/<Stem>Tests.cs`"):
        assert phrase in tests, phrase
    generated = _line(added, "- Generated C# files:")
    for note in GENERATED_FILE_SKIPS:  # the entry of 0.1.2: file length joined the notes later ([Unreleased], Changed)
        assert f'"{note}"' in generated or note.startswith("file length"), note
    assert "Every caller of `checkers.base.is_generated` now passes the file's path" in generated
    assert f'`{OUTSIDE_NOTE}`' in _line(added, "- C# files in other projects:")
    length = _line(added, "- C# function length:")
    assert "`tree-sitter-c-sharp`" in length and f'"{UNREADABLE_NOTE}"' in length and f'`{INSTALL_NOTE}`' in length
    duplicates = _line(added, "- C# duplicate detection:")
    for phrase in ("fully qualified name and generic arity", "the declaration in the referenced project is `public`",
                   "`internal` types never clash across projects", "`skip_common_names` skips no C# name"):
        assert phrase in duplicates, phrase
    patterns = _line(added, "- C# forbidden patterns:")
    assert "`forbidden pattern 'Process.Start with a shell': dangerous call`" in patterns
    assert "A custom pattern without `languages` now applies to the `.cs` files of a C# project as well" in patterns
    assert "and `languages` accepts `csharp`" in patterns
    resolution = _line(added, "- C# layer dependencies and import resolution:")
    for phrase in ("so C# file cycles include references within one namespace", "`forbidden_packages` matches C# "
                   "namespaces by prefix on `.` segments", "an edit of a `.csproj` changes the scan cache key",
                   "a file of a non-test project never resolves into test code"):
        assert phrase in resolution, phrase
    modules = _line(added, "- C# modules:")
    for phrase in ("`headrace.csharp_symbols`", "`headrace.csharp_projects`", "`CsharpProjectIndex`",
                   "`headrace.languages.CSHARP_SUFFIXES`", "`CSPROJ_SUFFIX`", "`source_walk.CSHARP_OUTPUT_DIRS`",
                   "`utils.DETECTION_ORDER`", "`checkers.base.is_generated(code, \"csharp\", path)`",
                   "scan results of every project carry `csharp_projects`"):
        assert phrase in modules, phrase


def test_changelog_changed_entries_give_the_csharp_rules():
    changed = _unreleased("Changed")
    entries = _line(changed, "- C# scan entries")
    for field in ("namespace", "constants", "exported_types", "exported_functions", "generated", "top_level_functions",
                  "referenced_names"):
        assert f"`{field}`" in entries, field
    for field in ("top_level_types", "use_aliases"):
        assert f"`{field}`" in entries, field
    # The numbers stay in the one entry that names them (tests/test_wl_batch_review_docs.py)
    assert "The scan cache formats moved on, so the first scan after the upgrade parses every file again." in entries
    imports = _line(changed, "- C# imports record the `using` directives")
    for phrase in ("`static:A.B.C`", "`global:A.B`", "`global::` dropped", "tree-sitter no longer extracts C# imports"):
        assert phrase in imports, phrase
    template = _line(changed, "- The `csharp_standard` template")
    assert '"C# standard - follows the .NET naming guidelines"' in template and "reads the C# naming defaults" in template
    detection = _line(changed, "- Detection of C# projects:")
    for phrase in ("now comes directly after the Python project marker files and before the Composer autoload rule",
                   "an ASP.NET application, which ships a `package.json` for its assets, is detected as C# where it was "
                   "detected as JavaScript"):
        assert phrase in detection, phrase
    from headrace.utils import DETECTION_ORDER
    # Swift joined directly after C# in the Swift milestone (tests/test_swift_detection.py)
    order = [language for language, _ in DETECTION_ORDER]
    assert order[:2] == ["python", "csharp"] and order.index("php") > 1
