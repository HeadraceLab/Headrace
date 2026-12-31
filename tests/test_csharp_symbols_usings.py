"""The C# recognizer (csharp_symbols): constants, usings, suppressions, referenced names, the names-only
form the scanner re-exports, test paths, duplicates, generated files and CLR names (split out of
tests/test_csharp_symbols.py, whose docstring describes the rules)."""
import pytest

from headrace.csharp_symbols import (CSHARP_TEST_DIR_NAMES, CSHARP_TEST_SUFFIXES, GENERATED_NAME_SUFFIXES,
                                   MAX_REFERENCED_NAMES, NAMING_SUPPRESSION_IDS, clr_name, csharp_constant_entry,
                                   csharp_symbols, is_csharp_test_path, is_generated_csharp, parse_csharp_source,
                                   reference_lines, referenced_names, takes_part_in_duplicates)
from headrace.source_masking import mask_source

from _csharp_symbols import _usings


# ---------- constants ----------

def test_const_fields_at_every_visibility_and_no_local_constant():
    code = ("class C\n{\n    public const int A = 1, B = 2;\n    const string C1 = \"x\";\n    private static readonly int D = 3;\n"
            "    void M() { const int local = 4; }\n}\nenum E { X = 1 }\n")
    symbols = csharp_symbols(code)
    assert [(c.name, c.line, c.container, c.owner, c.modifiers) for c in symbols.constants] == [
        ("A", 3, "class", "C", ("public",)), ("B", 3, "class", "C", ("public",)), ("C1", 4, "class", "C", ())]
    assert [csharp_constant_entry(c) for c in symbols.constants] == ["C.A", "C.B", "C.C1"]


def test_a_const_in_an_interface_or_struct_belongs_to_it():
    code = "interface I { const int A = 1; }\nstruct S { internal const int B = 2; }\n"
    assert [csharp_constant_entry(c) for c in csharp_symbols(code).constants] == ["I.A", "S.B"]


# ---------- usings ----------

def test_the_using_kinds_and_their_entry_form():
    code = ("using System;\nusing System.Collections.Generic;\nusing static System.Math;\n"
            "using SB = System.Text.StringBuilder;\nglobal using System.Linq;\nglobal using static System.Console;\n"
            "using global::System.IO;\nusing IntList = System.Collections.Generic.List<int>;\n"
            "using static System.Linq.Enumerable;\nglobal using Json = Newtonsoft.Json;\n"
            "using unsafe P = int*;\n")
    assert _usings(code) == [
        ("System", "System", "namespace", None, False),
        ("System.Collections.Generic", "System.Collections.Generic", "namespace", None, False),
        ("static:System.Math", "System.Math", "static", None, False),
        ("System.Text.StringBuilder", "System.Text.StringBuilder", "alias", "SB", False),
        ("global:System.Linq", "System.Linq", "namespace", None, True),
        ("global:static:System.Console", "System.Console", "static", None, True),
        ("System.IO", "System.IO", "namespace", None, False),
        ("System.Collections.Generic.List", "System.Collections.Generic.List", "alias", "IntList", False),
        ("static:System.Linq.Enumerable", "System.Linq.Enumerable", "static", None, False),
        ("global:Newtonsoft.Json", "Newtonsoft.Json", "alias", "Json", True),
        ("", "int*", "alias", "P", False),
    ]


@pytest.mark.parametrize("target", ["(int x, int y)", "byte[]", "int*", "int?", "string", "List<int>[]", "object"])
def test_an_alias_of_a_type_that_is_no_name_is_not_recorded_in_imports(target):
    using = csharp_symbols(f"using X = {target};\n").usings[0]
    assert using.path == "" and using.kind == "alias" and using.alias == "X"
    assert using.name == "".join(target.split())
    assert parse_csharp_source(f"using X = {target};\n")[2] == []


def test_a_using_whose_name_holds_verbatim_identifiers_is_recorded_without_the_at():
    """A-4; mutant: no @ allowed in a segment drops the directive"""
    code = "using @namespace.Foo;\nusing static @class.@Bar;\nusing X = @event.Y;\n"
    assert _usings(code) == [("namespace.Foo", "namespace.Foo", "namespace", None, False),
                             ("static:class.Bar", "class.Bar", "static", None, False),
                             ("event.Y", "event.Y", "alias", "X", False)]


def test_using_statements_are_no_directives():
    code = ("using System;\nusing var d = new D();\nusing (var e = new E()) { }\nusing D f = new D();\n"
            "class C { void M() { using (var s = new S()) { } using var t = new T(); } }\n")
    assert _usings(code) == [("System", "System", "namespace", None, False)]


def test_a_using_inside_a_namespace_block_records_that_namespace_and_its_line():
    code = "namespace A\n{\n    using B.C;\n    namespace D { using E; }\n}\n"
    assert [(u.path, u.namespace, u.line) for u in csharp_symbols(code).usings] == [("B.C", "A", 3), ("E", "A.D", 4)]


def test_an_extern_alias_is_no_using():
    assert csharp_symbols("extern alias GridV1;\nusing GridV1::Grid;\n").usings[0].path == "GridV1::Grid"


# ---------- suppressions ----------

def test_the_naming_suppression_ids():
    assert NAMING_SUPPRESSION_IDS == ("IDE1006", "CA1707", "CA1715")


@pytest.mark.parametrize("disable, restore, allowed", [
    ("#pragma warning disable IDE1006", "#pragma warning restore IDE1006", True),
    ("#pragma warning disable", "#pragma warning restore", True),
    ("#pragma warning disable CS0168, CA1707", "#pragma warning restore CA1707", True),
    ("#pragma warning disable CA1715 // reason", "#pragma warning restore CA1715", True),
    ("#pragma warning disable CS0168", "#pragma warning restore CS0168", False),
    ("#pragma warning disable CA1710", "#pragma warning restore", False),
])
def test_pragma_warning_ranges(disable, restore, allowed):
    code = f"class a {{}}\n{disable}\nclass b {{ void c() {{}} const int d = 1; }}\n{restore}\nclass e {{}}\n"
    symbols = csharp_symbols(code)
    assert [t.allowed for t in symbols.types] == [False, allowed, False]
    assert symbols.functions[0].allowed is allowed and symbols.constants[0].allowed is allowed


def test_a_disable_without_a_restore_runs_to_the_end_of_the_file():
    code = "class a {}\n#pragma warning disable IDE1006\nclass b {}\nclass c {}\n"
    assert [t.allowed for t in csharp_symbols(code).types] == [False, True, True]


def test_restoring_the_ids_one_by_one_after_a_disable_of_every_warning_closes_the_range():
    """TDD-10: a restore of one naming id after a bare disable leaves the other two disabled, and restoring those
    closes the range; mutant: the bare disable kept as every warning, so the range never closes"""
    code = ("#pragma warning disable\n#pragma warning restore CA1707\nclass b {}\n"
            "#pragma warning restore IDE1006, CA1715\nclass c {}\n")
    assert [t.allowed for t in csharp_symbols(code).types] == [True, False]


def test_a_disable_without_a_restore_covers_the_last_line_of_a_file_without_a_final_line_break():
    """TDD-11; mutant: the open range ending one line short drops class c"""
    code = "class a {}\n#pragma warning disable IDE1006\nclass b {}\nclass c {}"
    assert [t.allowed for t in csharp_symbols(code).types] == [False, True, True]


def test_a_restore_of_another_id_keeps_the_naming_suppression():
    code = "#pragma warning disable IDE1006, CS0168\n#pragma warning restore CS0168\nclass b {}\n#pragma warning restore IDE1006\nclass c {}\n"
    assert [t.allowed for t in csharp_symbols(code).types] == [True, False]


def test_a_pragma_in_a_comment_or_string_is_no_suppression():
    code = '// #pragma warning disable IDE1006\nstring s = "#pragma warning disable";\nclass b {}\n'
    assert csharp_symbols(code).types[0].allowed is False


@pytest.mark.parametrize("attribute, allowed", [
    ('[SuppressMessage("Style", "IDE1006:Naming rule violation")]', True),
    ('[System.Diagnostics.CodeAnalysis.SuppressMessage("Naming", "CA1707")]', True),
    ('[SuppressMessageAttribute("Naming", "CA1715:Identifiers should have correct prefix")]', True),
    ('[SuppressMessage("Performance", "CA1810")]', False),
    ('[Obsolete("IDE1006")]', False),
])
def test_suppress_message_on_an_item(attribute, allowed):
    code = f"class C\n{{\n    {attribute}\n    public void bad_name() {{}}\n    public void other() {{}}\n}}\n"
    functions = csharp_symbols(code).functions
    assert functions[0].allowed is allowed and functions[1].allowed is False


def test_suppress_message_and_generated_code_on_a_container_cover_its_members():
    code = ('[SuppressMessage("Style", "IDE1006")]\nclass a { void b() {} const int c = 1; class d { void e() {} } }\n'
            '[GeneratedCode("tool", "1")]\nclass f { void g() {} }\nclass h { void i() {} }\n')
    symbols = csharp_symbols(code)
    assert [(t.name, t.allowed) for t in symbols.types] == [("a", True), ("d", True), ("f", True), ("h", False)]
    assert [(f.name, f.allowed) for f in symbols.functions] == [("b", True), ("e", True), ("g", True), ("i", False)]
    assert symbols.constants[0].allowed is True


# ---------- referenced names ----------

def test_referenced_names_are_the_upper_case_identifiers_minus_the_declared_ones():
    code = ("using System.Text;\nnamespace App.Models;\nclass Order : Entity<Guid>\n{\n    public const int Max = 1;\n"
            "    public Customer Owner { get; }\n    void Ship() { var s = new StringBuilder(); Log.Info(@Item.Name); }\n"
            "    string Note = \"Quoted\";\n}\n")
    # Properties and fields are not recorded, so Owner and Note stay among the names; a member after a . (Log.Info,
    # @Item.Name) is no type name
    assert referenced_names(code) == ["Customer", "Entity", "Guid", "Item", "Log", "Note", "Owner", "StringBuilder"]


def test_a_name_after_a_dot_is_referenced_only_after_an_alias_of_the_file():
    """B-8: x.Name and a.b.Count name members, not types; M.Order names the type Order through the alias M, and
    global::App names App; mutant: every name after a . kept (the files link to a type Name they never use), or none
    kept (the alias-qualified Order is lost)"""
    code = ("using M = App.Models;\nnamespace App.Web;\nclass Page\n{\n    M.Order o;\n    void Show(Item x)\n    {\n"
            "        Log(x.Name, x . Count, x?.Total, global::Root.Thing.Deep);\n    }\n}\n")
    assert referenced_names(code) == ["Item", "Log", "M", "Order", "Root"]
    masked = mask_source(code, "csharp")
    assert reference_lines(masked, ["Order", "Name", "Count", "Root"]) == {"Order": 5, "Root": 8}


USING_STATEMENTS = (
    "using System;\n"                                                       # 1
    "#if NET\nusing Foo.Bar;\n#endif\n"                                     # 2-4
    "global using Glob.Al;\nusing Alias = Some.Where;\nusing static Stat.Ic;\n"   # 5-7
    "namespace N\n{\n    using Inner.Space;\n"                            # 8-10
    "    class C\n    {\n        void M()\n        {\n"                    # 11-14
    "            using (var x = new Disposable1()) { }\n"                  # 15
    "            using var y = new Disposable2();\n"                       # 16
    "            using Disposable3 z = new();\n"                           # 17
    "            using (Foo.Bar()) Baz.Qux();\n"                           # 18
    "            var a = new Plain();\n"                                   # 19
    "        }\n    }\n}\n"
)


def test_using_statements_keep_their_names_and_directives_do_not():
    """A-3 = B-1: only the using directives and namespace declarations csharp_symbols records are left out, so the
    names of a using statement, a using declaration and a one-line using (...) statement are referenced names;
    mutant: every line that starts with using left out"""
    names = referenced_names(USING_STATEMENTS)
    assert names == ["Baz", "Disposable1", "Disposable2", "Disposable3", "Foo", "Plain"]
    masked = mask_source(USING_STATEMENTS, "csharp")
    assert reference_lines(masked, ["Disposable1", "Disposable2", "Disposable3", "Foo", "Baz", "System", "Inner"]) == {
        "Disposable1": 15, "Disposable2": 16, "Disposable3": 17, "Foo": 18, "Baz": 18}
    symbols = csharp_symbols(USING_STATEMENTS, masked)
    assert reference_lines(masked, ["Foo", "Glob"], symbols) == {"Foo": 18}


def test_a_directive_and_a_using_declaration_on_one_line_blank_only_the_directive():
    """R2B-6: on a line that holds a directive, only the statements the recognizer reads as directives are left out;
    mutant (every using ...; on a directive line left out): Bar and Baz are lost"""
    code = "using System; class C { void M() { using var y = new Bar(); using Baz z = Q(); } }\n"
    assert referenced_names(code) == ["Bar", "Baz", "Q"]
    masked = mask_source(code, "csharp")
    assert reference_lines(masked, ["Bar", "Baz", "System"], csharp_symbols(code, masked)) == {"Bar": 1, "Baz": 1}


def test_referenced_names_take_a_masking_and_symbols_to_reuse():
    code = "class A { B b; }\n"
    masked = mask_source(code, "csharp")
    assert referenced_names(code, masked, csharp_symbols(code, masked)) == ["B"]


def test_referenced_names_above_the_bound_are_none():
    names = " ".join(f"N{i}" for i in range(MAX_REFERENCED_NAMES + 1))
    assert referenced_names("class A { void M() { " + names + " } }") is None
    assert referenced_names("class A { void M() { " + names[:-7] + " } }") is not None


# ---------- the names-only form the scanner re-exports ----------

def test_parse_csharp_source_gives_names_only():
    code = ("using System;\nusing static System.Math;\nglobal using System.Linq;\nnamespace N;\n"
            "class K { K() {} ~K() {} void M() {} static K operator +(K a, K b) => a; }\ndelegate void H();\n")
    assert parse_csharp_source(code) == (["K", "~K", "M", "operator+"], ["K", "H"],
                                         ["System", "static:System.Math", "global:System.Linq"])


# ---------- test paths, duplicates, generated files, CLR names ----------

@pytest.mark.parametrize("path, expected", [
    ("tests/App.Tests/ServiceTests.cs", True), ("test/Foo.cs", True), ("Tests/Foo.cs", True), ("Test/Foo.cs", True),
    ("src/App.Tests/ServiceTests.cs", True), ("src/App.UnitTests/Foo.cs", True), ("src/IntegrationTests/Foo.cs", True),
    ("src/App.Specs/Foo.cs", True), ("src/App.Test/Foo.cs", True), ("src/App/FooTests.cs", True),
    ("src/App/FooTest.cs", True), ("src/App/FooSpecs.cs", True),
    ("src/App/Foo.cs", False), ("src/Testing/Foo.cs", False), ("src/Latest/Foo.cs", False),
    ("src/App/Contest.cs", False), ("testdata/Foo.cs", False), ("spec/Foo.cs", False), ("TESTS/Foo.cs", False),
    ("src/App/TestFoo.cs", False), ("src/App/Tests.cs", True),
])
def test_csharp_test_paths(path, expected):
    parts = path.split("/")
    assert is_csharp_test_path(parts[:-1], parts[-1]) is expected


def test_the_test_path_tables():
    assert CSHARP_TEST_DIR_NAMES == frozenset({"tests", "test", "Tests", "Test"})
    assert CSHARP_TEST_SUFFIXES == ("Tests", "Test", "Specs")


def test_types_that_take_part_in_duplicates():
    code = ("namespace N;\nclass A {}\npartial class B {}\nclass C { class D {} }\ndelegate void E();\n"
            "public interface IF {}\nenum G {}\nstruct H { void M() {} }\n")
    symbols = csharp_symbols(code)
    assert [t.name for t in symbols.types if takes_part_in_duplicates(t)] == ["A", "C", "E", "IF", "G", "H"]
    assert not any(takes_part_in_duplicates(f) for f in symbols.functions)
    assert not takes_part_in_duplicates(symbols.types[0], generated=True)


@pytest.mark.parametrize("path, expected", [("src/App/A.cs", True), ("test/TestDummies/A.cs", False),
                                            ("src/App.Tests/A.cs", False), ("src/App/ATests.cs", False), ("", True)])
def test_a_type_of_a_test_file_takes_no_part_in_duplicates(path, expected):
    """Test code by the C# path rule (is_csharp_test_path) takes no part, as the test-file check counts it a test
    (the project part of the predicate comes from the project index, csharp_projects); mutant: ignore path"""
    declared = csharp_symbols("class A {}\n").types[0]
    assert takes_part_in_duplicates(declared, path=path) is expected


def test_clr_names_carry_the_arity():
    code = "class A {}\nclass B<T> {}\ninterface IC<T, U> {}\n"
    assert [clr_name(t) for t in csharp_symbols(code).types] == ["A", "B`1", "IC`2"]


@pytest.mark.parametrize("code", [
    "// <auto-generated/>\nclass a {}\n",
    "//------------------------------------------------------------------------------\n// <auto-generated>\n"
    "//     This code was generated by a tool.\n// </auto-generated>\n"
    "//------------------------------------------------------------------------------\nclass a {}\n",
    "/* <AUTO-GENERATED> */\nclass a {}\n",
    'using System;\n[GeneratedCode("tool", "1.0")]\npublic class a {}\n',
    'namespace N { [System.CodeDom.Compiler.GeneratedCodeAttribute("tool", "1.0")] class a {} }\n',
    'namespace N;\n[Serializable, GeneratedCodeAttribute("t", "1")]\npartial class a {}\n',
])
def test_generated_csharp_files(code):
    assert is_generated_csharp(code)


@pytest.mark.parametrize("code", [
    'string s = "<auto-generated>";\nclass a {}\n',
    "class a {}\n" + "\n" * 20 + "// <auto-generated/>\n",
    "// written by hand\nclass a {}\n",
    'class a { [GeneratedCode("t", "1")] class b {} }\n',
    'class a { [GeneratedCode("t", "1")] void M() {} }\n',
    "// generated by a tool\nclass a {}\n",
])
def test_hand_written_csharp_files(code):
    assert not is_generated_csharp(code)


@pytest.mark.parametrize("path", ["Form1.Designer.cs", "src/App/Form1.designer.cs", "obj/App.AssemblyInfo.cs",
                                  "Resources.g.cs", "Page.g.i.cs", "a/b/App.AssemblyInfo.cs"])
def test_generated_file_names(path):
    assert is_generated_csharp("class a {}\n", path)
    assert GENERATED_NAME_SUFFIXES == (".g.cs", ".g.i.cs", ".Designer.cs", ".AssemblyInfo.cs")


@pytest.mark.parametrize("path", ["Form1.cs", "src/Designer.cs", "Info.cs", "g.cs", "App.AssemblyInfo.cs.bak"])
def test_other_file_names_are_not_generated(path):
    assert not is_generated_csharp("class a {}\n", path)
