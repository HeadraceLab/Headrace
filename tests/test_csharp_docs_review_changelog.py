"""Round 1 of the milestone review, the rest: the key of an implicit project, solution entries, the cross-language
CHANGELOG lines, the test-file suggestion, the recognizer changes and the message form of group 2 (split out of
tests/test_csharp_docs.py, which keeps the GUIDE "Supported languages" part)."""
from _size_limits import FUNCTION, limit, over
from headrace import Headrace
from headrace.checkers.coverage import CSHARP_TEST_NAMES, TestCoverageChecker
from headrace.csharp_symbols import csharp_symbols

from _csharp_docs import API, CSPROJ, SLN, _write, _unreleased, _config_section
from test_csharp_docs import _line


def test_api_gives_the_key_of_the_implicit_project_beside_a_root_project(tmp_path):
    """B-5 (amendments after verify-B-tdd), run: the signatures, the names, and the key of the implicit project"""
    paragraph = _line(API, "`csharp_projects` is the project model")
    assert "`projects` maps the directory of each project file (project-relative, `\"\"` for the project root) to its `name`" in paragraph
    assert "The project directory is `\"\"` for the implicit project of the root; when a project file lies in the root, that project keeps `\"\"` and the implicit project (the files its `Compile Remove` leaves out) takes the key `\".\"`." in paragraph
    projects = _line(API, "`headrace.csharp_projects` holds the C# project index.")
    assert "With the scan entries and their imports as well, `CsharpProjectIndex(model, entries, imports)` resolves the usings: `links(importer, namespaces=None, usings=None, names=None, aliases=None, scopes=None)` gives the links of a file (each a `CsharpLink` with the using that gives a type name, `\"\"` for the enclosing namespaces and the project's global usings, and the type's namespace, name, and files), from its scan entry or, for a file being written, from the facts passed (`scopes` as `import_scopes`); `resolve_using(path, importer, scope=None, aliases=None)` gives a using in its resolved form (section 2 of CONFIG.md), and `is_external(path, importer, aliases=None, scope=None)` says whether a using lies outside the project, judged in that form. `using_scopes(symbols, code)` gives the `import_scopes` of a file, `platform_folder(path)` names the platform of a file below a `Platforms/<name>/` directory whose name `PLATFORM_FOLDERS` holds, `different_platforms(a, b)` says whether two files lie below the folders of two different platforms (section 5 of CONFIG.md), and `IMPLICIT_BESIDE_A_ROOT_PROJECT` is `\".\"`, the key of the implicit project beside a root project file." in projects
    import inspect
    from headrace import csharp_projects
    from headrace.csharp_projects import CsharpProjectIndex
    parameters = {name: list(inspect.signature(getattr(CsharpProjectIndex, name)).parameters)[1:]
                  for name in ("links", "resolve_using", "is_external")}
    assert parameters == {"links": ["importer", "namespaces", "usings", "names", "aliases", "scopes"],
                          "resolve_using": ["path", "importer", "scope", "aliases"],
                          "is_external": ["path", "importer", "aliases", "scope"]}
    assert csharp_projects.IMPLICIT_BESIDE_A_ROOT_PROJECT == "."
    assert csharp_projects.platform_folder("a/Platforms/iOS/X.cs") == "iOS" and "Tizen" in csharp_projects.PLATFORM_FOLDERS
    csproj = CSPROJ.replace("</Project>", '<ItemGroup><Compile Remove="tools/**" /></ItemGroup></Project>')
    _write(tmp_path, {"App.csproj": csproj, "A.cs": "class A { }\n", "tools/T.cs": "class T { }\n"})
    assert Headrace(str(tmp_path)).scan_project()["csharp_projects"]["files"] == {"A.cs": "", "tools/T.cs": "."}


BOM_LINE = ("- A leading byte order mark in content passed as a string through the MCP tools and the Python API "
            "(`check_new_code`, `check_naming`, and `skipped_checks`) is stripped in every language, as it was for Python, so a directive or a "
            "declaration on the first line, such as a C# `#pragma warning disable`, is read as in a file on disk.")
RELATIVE_ROOT_LINE = ("- The .NET build output rule holds for a relative project root as for an absolute one: `Headrace(\".\")` "
                      "and an MCP server started with `HEADRACE_PROJECT=.` skip `artifacts/bin` and `artifacts/obj` next to "
                      "a root `*.sln` or `*.slnx`, and a `*.csproj` directly in either directory keeps it scanned (this "
                      "holds for every output rule of two directories, PHP's `var/cache` included).")
SOLUTION_LINE = ("- Language detection reads a root `*.sln` or `*.slnx` file in time linear in its size, a corrupted file "
                 "included, and finds a `.slnx` project entry written over several lines; a `.sln` project entry is read "
                 "on its own line, as Visual Studio reads it, so an entry split across two lines marks no C# project.")


def test_a_sln_entry_split_across_two_lines_marks_no_csharp_project(tmp_path):
    """R2R-4: the `.sln` side of the solution line, run"""
    from headrace.utils import _names_csproj
    one_line = _write(tmp_path / "one", {"App.sln": SLN}) / "App.sln"
    split = _write(tmp_path / "split", {"App.sln": SLN.replace('"App", ', '"App",\r\n ')}) / "App.sln"
    assert _names_csproj(one_line.parent, str(one_line)) and not _names_csproj(split.parent, str(split))


def test_changelog_records_the_cross_language_changes_of_the_review(tmp_path, monkeypatch):
    """A-8, R-1/R-2 and RB-3 (no Security section in [Unreleased], so under Changed), run: a byte order mark changes
    nothing where the first line decides the result, a relative root skips the output directories, and a `.slnx`
    entry over several lines is found"""
    changed = _unreleased("Changed")
    for line in (BOM_LINE, RELATIVE_ROOT_LINE, SOLUTION_LINE):
        assert _line(changed, line[:40]) == line, line[:40]
    lines = changed.splitlines()
    assert lines.index(RELATIVE_ROOT_LINE) == lines.index(_line(changed, "- .NET build output in every project:")) + 1
    assert lines.index(SOLUTION_LINE) == lines.index(_line(changed, "- Detection of C# projects:")) + 1
    for marker, rel, code in (
            ("App.csproj", "src/New.cs", "#pragma warning disable\nclass bad_c { }\n"),
            ("App.csproj", "src/New.cs", "// <auto-generated />\nclass bad_c { void x() { } }\n"),
            ("go.mod", "a.go", "// Code generated by x. DO NOT EDIT.\n\npackage a\n\nfunc bad_name() {}\n"),
            ("package.json", "src/a.js", "function Bad_Name() {}\n")):
        root = tmp_path / marker.replace(".", "_") / str(len(code))
        _write(root, {marker: CSPROJ if marker == "App.csproj" else "module x\n\ngo 1.21\n" if marker == "go.mod" else "{}"})
        guard = Headrace(str(root))

        def results(text):
            return ([v.message for v in guard.check_new_code(rel, text).violations],
                    [v.message for v in guard.check_naming(text, rel)], guard.skipped_checks(rel, text))

        assert results("\ufeff" + code) == results(code), code
        if not marker == "package.json":   # the first line decides: without it the result differs
            assert results(code) != results(code.split("\n", 1)[1]), code
    from headrace.source_walk import walk_source_files
    from headrace.utils import _names_csproj
    _write(tmp_path / "rel", {"App.sln": "", "artifacts/bin/A.cs": "", "artifacts/bin/Direct.csproj": "",
                              # Follow-up item 8: a *.csproj two levels down keeps artifacts/obj output
                              "artifacts/obj/Keep/sub/Keep.csproj": "", "artifacts/obj/Keep/K.cs": "", "src/A.cs": ""})
    _write(tmp_path / "php", {"composer.json": "{}", "var/cache/C.php": "<?php\n", "src/A.php": "<?php\n"})
    monkeypatch.chdir(tmp_path / "rel")
    assert walk_source_files(".", {".cs"}, gitignore=None) == ["artifacts/bin/A.cs", "src/A.cs"]
    monkeypatch.chdir(tmp_path / "php")
    assert walk_source_files(".", {".php"}, gitignore=None) == ["src/A.php"]
    slnx = _write(tmp_path / "slnx", {"App.slnx": '<Solution>\n<Project\n  Path="a/A.csproj"\n/>\n</Solution>\n'})
    assert _names_csproj(slnx, str(slnx / "App.slnx"))


SUGGESTION = ("For a C# file, it names `tests/<Stem>Tests.cs`, for example `tests/OrderServiceTests.cs` for "
              "`OrderService.cs`, and for a stem that holds a `.` it names the test of the stem before its first `.`, "
              "for example `tests/CheckoutTests.cs` for `Checkout.cshtml.cs`.")


def test_config_suggestion_names_the_base_name_of_a_dotted_stem(tmp_path):
    """A-7 (amendments after verify-A-realrepos: `example_test_name` suggests the base-stem name), run through
    `check_file`"""
    assert SUGGESTION in _line(_config_section(6), "- **Suggested test file**:")
    assert "the suggestion names `tests/<Stem>Tests.cs`, and `tests/CheckoutTests.cs` for `Checkout.cshtml.cs`" in \
        _line(_unreleased("Added"), "- C# test-file check:")
    _write(tmp_path, {"App.csproj": CSPROJ,
                      "src/Web/Pages/Checkout.cshtml.cs": "namespace W;\npublic class Checkout { public void Get() { } }\n"})
    result = Headrace(str(tmp_path)).check_file("src/Web/Pages/Checkout.cshtml.cs")
    suggestions = [v.suggestion for v in result.violations if v.type == "test_presence"]
    assert len(suggestions) == 1 and "tests/CheckoutTests.cs" in suggestions[0], suggestions


def test_csharp_test_names_and_suggestion_are_real():
    """A-6 and A-7, run"""
    assert TestCoverageChecker.LANGUAGE_TEST_PATTERNS["csharp"] == ["{stem}Tests.cs", "{stem}Test.cs", "{stem}Specs.cs"] \
        == list(CSHARP_TEST_NAMES)
    assert TestCoverageChecker.example_test_name("Checkout.cshtml.cs") == "tests/CheckoutTests.cs"
    assert TestCoverageChecker.example_test_name("OrderService.cs") == "tests/OrderServiceTests.cs"


RECOGNIZER = ("A method, local function, or delegate whose return type is a tuple is recorded, named, measured, and "
              "counted by the test-file check (`(int, string) A()`, `(int, int)? B()`, `(int, int)[] E()`, "
              "`(T, U) Pair<T, U>()`, `(int, int) IFoo.M()`, `ref readonly (int, int) R()`); `operator <`, `<=`, and "
              "`<<` and the conversion operators to a spaced generic type or a tuple are recorded (`operator V<T1,T2>`, "
              "`operator (T1,T2)`); a block opened inside a statement that is neither a declaration head nor a control "
              "statement (`if`, `for`, `while`, `switch`, `using`, `catch`, and the like) is an expression block (a "
              "property pattern, `with`, a switch expression, an initializer), so expression bodies, property "
              "bodies, and field initializers record no function of their own; and the recognizer takes time linear in "
              "the input on a long dotted head and on statements that open with an unclosed `[`.")
REFERENCED = ("`referenced_names` leaves out only the recorded using directives and namespace declarations, so the type "
              "names of `using (...)` statements, `using var` declarations, and a one-line `using (...) X();` are "
              "referenced names; an identifier after `.` is no referenced name unless the identifier before the `.` is "
              "one of the file's aliases (`M.Order`), and a name after `::` is kept.")


def test_a_control_statement_opens_a_statement_block_and_an_expression_opens_none():
    """R2B-1 (round-2 decisions): the CHANGELOG names control statements beside declaration heads, run: the local
    functions after an `if`, a `for`, and a `foreach` body are recorded, and expression bodies record none"""
    code = ("class K\n{\n    void M()\n    {\n        if (x) { Use(); }\n        int A() { return 1; }\n"
            "        for (int i = 0; i < 9; i++) { Use(i); }\n        int B() { return 2; }\n"
            "        foreach (var v in xs) { }\n        int C() { return 3; }\n    }\n"
            "    public int P => this is { Length: 3 } ? 1 : Make();\n    public object W = new[] { 1 } ?? Make();\n}\n")
    assert [(f.name, f.kind) for f in csharp_symbols(code).functions] == [
        ("M", "method"), ("A", "local"), ("B", "local"), ("C", "local")]


def test_changelog_gives_the_recognizer_changes_of_the_review(tmp_path):
    """Group 1's CHANGELOG lines (A-1 = C-1 = RR-1, A-2, RR-2, RR-6, A-4, A-5, B-1 = A-3, B-8, RB-1, RB-2, RB-3, A-8,
    R-1, R-2), amended into the unreleased C# entries, run: a long method with a tuple return type is named, counted
    by the test-file check, and measured where tree-sitter reads C#, and a verbatim using segment loses its `@`"""
    changed = _unreleased("Changed")
    entries = _line(changed, "- C# scan entries")
    assert RECOGNIZER in entries and REFERENCED in entries
    assert "`using @namespace.Foo;` is recorded as `namespace.Foo`, without the `@`" in \
        _line(changed, "- C# imports record the `using` directives")
    assert "a `.slnx` whose `Path` attribute is single-quoted included" in _line(_unreleased("Added"), "- C# support:")
    assert "(`check_new_code`, `check_naming`, and `skipped_checks`)" in _line(changed, "- A leading byte order mark")
    assert ("(this holds for every output rule of two directories, PHP's `var/cache` included)"
            in _line(changed, "- The .NET build output rule holds"))
    body = "        int x = 1;\n" * (over("csharp", FUNCTION) - 2)  # past the range of C#'s function limit (design A)
    _write(tmp_path, {"App.csproj": CSPROJ, "src/Pairs.cs": "namespace A;\npublic class Pairs\n{\n"
                      "    public (int, int) Bad_Pair()\n    {\n" + body + "        return (x, x);\n    }\n}\n"})
    result = Headrace(str(tmp_path), language="csharp").check_file("src/Pairs.cs")
    messages = [v.message for v in result.violations]
    assert "function name 'Bad_Pair' does not follow the naming convention" in messages
    assert "test_presence" in {v.type for v in result.violations}
    from headrace import tree_sitter_parser
    if "c_sharp" in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        assert any("'Bad_Pair'" in m and f"exceeds {limit('csharp', FUNCTION)} lines ({over('csharp', FUNCTION) + 2} lines)" in m for m in messages), messages
    assert [using.path for using in csharp_symbols("using @namespace.Foo;\n").usings] == ["namespace.Foo"]


MESSAGE_FORM = "; for C# files, it is the `using` directive as the scan records it, or the form it resolves to when it is written inside a namespace (`App.Repositories`;"


def test_config_message_and_entries_follow_group_2(tmp_path):
    """B-7 message form, `import_scopes` (group 2), run: the entry fields are present only when needed"""
    assert MESSAGE_FORM in _line(_config_section(2), "When a rule is violated, an error-level `dependency` violation")
    assert "`use_aliases` (present only for a file with a using alias, each as `[target, alias]`), `import_scopes` (present only for a file with a using inside a namespace, each as `[index, namespace]`), `enum_members` (present only for a file that declares an enum, each as `[qualified name, [members]]`), and the" in _line(_unreleased("Changed"), "- C# scan entries take")
    # the Go scan entries of [0.1.2] say what v0.1.2 shipped (45 and 44): tests/test_changelog_dated_sections.py
    _write(tmp_path, {"App.csproj": CSPROJ,
                      "A.cs": "using J = N.Json;\nnamespace N\n{\n    using Models;\n    class A { }\n}\n",
                      "B.cs": "using System;\nnamespace N;\nclass B { }\n"})
    entries = {e["path"]: e for e in Headrace(str(tmp_path)).scan_project()["files"]}
    assert entries["A.cs"]["import_scopes"] == [[1, "N"]] and entries["A.cs"]["use_aliases"] == [["N.Json", "J"]]
    assert "import_scopes" not in entries["B.cs"] and "use_aliases" not in entries["B.cs"]
