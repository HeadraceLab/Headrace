"""The C# recognizer (csharp_symbols): the records the scan and the single-file checks read.

One linear walk over the masked source with a stack of the blocks it is in records the namespaces (block-scoped,
nested and file-scoped; the first is the file's), the types (class, struct, record, record struct, interface, enum,
delegate, with their generic arity, modifiers, attributes and the type that holds a nested one), the functions
(methods, constructors, destructors as ~Name, operators as operator+ and the like, local functions with the enclosing
function as container, each with the line of its name, its kind, modifiers, attributes, whether it has a body and
whether a test attribute marks it), the const fields (never a local constant), and the using directives through one
parser (namespace, static and alias usings, the global: and static: prefixes of the entry form, the alias on the
record, global:: dropped). Suppressions (#pragma warning disable with no id or one of IDE1006, CA1707, CA1715 up to
the restore, [SuppressMessage] with one of those ids on the item or its container) and a [GeneratedCode] attribute on
a type are attached to each record as allowed. Declarations repeated in #if/#else branches are recorded once per
branch. referenced_names gives the upper-case identifiers a file uses, minus the names it declares;
is_generated_csharp, is_csharp_test_path and takes_part_in_duplicates are the shared rules of the checks.
"""
import time

import pytest

from headrace.csharp_symbols import csharp_symbols, referenced_names
from _timing import fastest as _best, in_turn
from _csharp_symbols import _types
import _cache_tokens


# ---------- namespaces ----------

def test_block_nested_and_file_scoped_namespaces():
    code = "namespace A.B\n{\n    namespace C { class X {} }\n    class Y {}\n}\nclass Z {}\n"
    symbols = csharp_symbols(code)
    assert symbols.namespace == "A.B"
    assert [(n.name, n.line, n.braced) for n in symbols.namespaces] == [("A.B", 1, True), ("C", 3, True)]
    assert [(t.name, t.namespace) for t in symbols.types] == [("X", "A.B.C"), ("Y", "A.B"), ("Z", "")]


def test_a_file_scoped_namespace_holds_the_rest_of_the_file():
    code = "using System;\n\nnamespace App.Models;\n\npublic class User { void M() {} }\n"
    symbols = csharp_symbols(code)
    assert symbols.namespace == "App.Models"
    assert [(n.name, n.line, n.braced) for n in symbols.namespaces] == [("App.Models", 3, False)]
    assert [(t.name, t.namespace) for t in symbols.types] == [("User", "App.Models")]
    assert [(f.name, f.namespace) for f in symbols.functions] == [("M", "App.Models")]


def test_a_file_without_a_namespace_is_in_the_global_namespace():
    assert csharp_symbols("class A {}\n").namespace == ""


# ---------- types ----------

def test_every_type_kind_with_its_arity_and_modifiers():
    code = ("public sealed class A<T, U> : Base<T>, IFoo where T : class { }\n"
            "internal readonly struct B { }\n"
            "public record C(string Name);\n"
            "public readonly record struct D<T>(T X);\n"
            "public record class E { }\n"
            "public interface IF<in T> { }\n"
            "public enum G : byte { X, Y }\n"
            "public delegate TResult H<T, TResult>(T x);\n"
            "file static partial class I;\n"
            "abstract class J(int x) : Base(x) { }\n")
    symbols = csharp_symbols(code)
    assert _types(code) == [("A", 1, "class", 2, "", ""), ("B", 2, "struct", 0, "", ""), ("C", 3, "record", 0, "", ""),
                            ("D", 4, "record struct", 1, "", ""), ("E", 5, "record", 0, "", ""),
                            ("IF", 6, "interface", 1, "", ""), ("G", 7, "enum", 0, "", ""),
                            ("H", 8, "delegate", 2, "", ""), ("I", 9, "class", 0, "", ""),
                            ("J", 10, "class", 0, "", "")]
    assert symbols.types[0].modifiers == ("public", "sealed")
    assert symbols.types[1].modifiers == ("internal", "readonly")
    assert symbols.types[8].modifiers == ("file", "static", "partial")
    assert symbols.types[9].modifiers == ("abstract",)
    assert symbols.functions == []  # The primary constructors and the delegate are no functions


def test_nested_types_record_the_type_that_holds_them():
    code = "class Outer {\n    struct Inner { enum Deep { A } }\n    class Other {}\n}\n"
    assert _types(code) == [("Outer", 1, "class", 0, "", ""), ("Inner", 2, "struct", 0, "class", "Outer"),
                            ("Deep", 2, "enum", 0, "struct", "Inner"), ("Other", 3, "class", 0, "class", "Outer")]


def test_attributes_on_types_are_recorded_as_written():
    code = "[Serializable]\n[Obsolete(\"use B\"), GeneratedCode(\"tool\", \"1.0\")]\npublic class A {}\n"
    symbols = csharp_symbols(code)
    assert symbols.types[0].attributes == ("Serializable", 'Obsolete("use B")', 'GeneratedCode("tool", "1.0")')
    assert symbols.types[0].line == 3


def test_a_type_name_may_be_a_verbatim_identifier():
    assert [t.name for t in csharp_symbols("class @class {}\ninterface @event {}\n").types] == ["class", "event"]


def test_look_alike_text_in_comments_strings_and_directives_is_no_type():
    code = ('// class Commented {}\n/* struct Blocked {} */\nstring s = "class Quoted {}";\n'
            '#region class Region\nclass Real {}\n#endregion\n')
    assert [t.name for t in csharp_symbols(code).types] == ["Real"]


def test_the_members_of_an_enum_are_recorded_as_plain_names():
    """Follow-up item 6: an enum records its members (attributes, initializers, a verbatim @ and a trailing comma
    left out; both branches of an #if); every other type kind records none. Mutant: no members read"""
    code = ("namespace N\n{\n    public enum Level { [Description(\"low\")] Low, Mid = 2, @High = Mid << 1, }\n"
            "    class Outer { internal enum Inner : byte { A = (byte)'a', [Obsolete] B } }\n"
            "    public enum Empty { }\n    class NotEnum { int X; }\n"
            "    enum Gated\n    {\n#if A\n        First,\n#else\n        Second,\n#endif\n        Last\n    }\n}\n")
    assert [(t.name, t.members) for t in csharp_symbols(code).types] == [
        ("Level", ("Low", "Mid", "High")), ("Outer", ()), ("Inner", ("A", "B")), ("Empty", ()), ("NotEnum", ()),
        ("Gated", ("First", "Second", "Last"))]


# ---------- linear time and memory ----------


def _repeat(unit, size, head="", tail=""):
    return head + unit * (size // len(unit)) + tail


LARGE = {
    "usings": lambda n: _repeat("using A.B;\n", n),
    "usings-on-one-line": lambda n: _repeat("using A.B; ", n),
    "aliases": lambda n: _repeat("using X = A.B<C, D>; ", n),
    "classes": lambda n: _repeat("class A { }\n", n),
    "classes-on-one-line": lambda n: _repeat("class A { } ", n),
    "methods": lambda n: _repeat("void M() { }\n", n, head="class A {\n", tail="}\n"),
    "methods-on-one-line": lambda n: _repeat("void M() { } ", n, head="class A { ", tail="}"),
    "expression-bodied": lambda n: _repeat("int M() => 1; ", n, head="class A { ", tail="}"),
    "attributes": lambda n: _repeat("[A(1)] [B] ", n, head="class A { ", tail="void M() {} }"),
    "attributes-one-group": lambda n: _repeat("A, ", n, head="class A { [", tail="] void M() {} }"),
    "nested-blocks": lambda n: _repeat("{ ", n, head="class A { void M() "),
    "unclosed-types": lambda n: _repeat("class A { ", n),
    "closing-braces": lambda n: _repeat("} ", n),
    "constants": lambda n: _repeat("const int A = 1; ", n, head="class A { ", tail="}"),
    "declarators": lambda n: _repeat("A = 1, ", n, head="class A { const int ", tail="Z = 1; }"),
    "long-head": lambda n: _repeat("a ", n, head="class A { ", tail="M() {} }"),
    "long-head-no-paren": lambda n: _repeat("a ", n, head="class A { ", tail="; }"),
    "generic-head": lambda n: _repeat("<", n, head="class A { void M", tail="() {} }"),
    "whitespace-head": lambda n: _repeat(" ", n, head="class A { void", tail="M() {} }"),
    "pragmas": lambda n: _repeat("#pragma warning disable IDE1006\nclass a {}\n#pragma warning restore IDE1006\n", n),
    "pragma-ids": lambda n: _repeat("CS0168, ", n, head="#pragma warning disable ", tail="\nclass a {}\n"),
    "if-branches": lambda n: _repeat("#if A\nvoid M() {}\n#else\nvoid M() {}\n#endif\n", n, head="class A {\n", tail="}\n"),
    "namespaces": lambda n: _repeat("namespace A.B { }\n", n),
    "file-scoped-namespaces": lambda n: _repeat("namespace A.B;\n", n),
    "suppress-messages": lambda n: _repeat('[SuppressMessage("S", "IDE1006")] class a {}\n', n),
    "references": lambda n: _repeat("Foo.Bar(Baz); ", n, head="class A { void M() { ", tail="} }"),
    "holes": lambda n: _repeat("{a}", n, head='class A { string s = $"', tail='"; void M() {} }'),
    "calls": lambda n: _repeat("Foo(1); ", n, head="class A { void M() { ", tail="} }"),
    "operators": lambda n: _repeat("static A operator +(A a, A b) => a; ", n, head="class A { ", tail="}"),
    "less-than-operators": lambda n: _repeat("static A<B, C> operator <(A a, A b) => a; ", n, head="class A { ",
                                             tail="}"),
    "operator-words": lambda n: _repeat("operator a< ", n, head="class A { static A ", tail="() => a; }"),
    "tuple-heads": lambda n: _repeat("(int, int) M() => (1, 2); ", n, head="class A { ", tail="}"),
    "for-headers": lambda n: _repeat("for (i = 0; i < 9; p = new P { X = 1 }) { } ", n, head="class A { void M() { ",
                                     tail="} }"),
    "unclosed-for-headers": lambda n: _repeat("for (i = 0; ", n, head="class A { void M() { ", tail="} }"),
    "for-headers-nested-parens": lambda n: _repeat("for (", n, head="class A { void M() { ", tail="} }"),
    "enum-members": lambda n: _repeat("[A] M = 1 << 2, ", n, head="enum E { ", tail="}"),
    "enums": lambda n: _repeat("enum E { A, B } ", n, head="class C { ", tail="}"),
}


@pytest.mark.parametrize("kind", sorted(LARGE))
def test_recognizer_is_linear(kind):
    """Four times the input takes at most eight times as long (a quadratic recognizer takes sixteen), the fastest of
    five runs each, with the baseline counted as at least 100 milliseconds"""
    make = LARGE[kind]
    small, large = _best(csharp_symbols, make(1 << 16)), _best(csharp_symbols, make(1 << 18))
    assert large < 8 * max(small, 0.1), f"{kind}: 64K took {small:.4f}s, 256K took {large:.4f}s"


@pytest.mark.parametrize("make, small", [
    (lambda n: "class C { " + "A." * (n // 2) + "Y : Z() { } }", 1 << 13),
    (lambda n: "class C { x " + "a." * (n // 2) + " . M() { } }", 1 << 13),
])
def test_a_long_dotted_head_the_qualifier_rule_cannot_consume_is_linear(make, small):
    """RB-1: the explicit-interface qualifier is stripped with a bounded repetition, so a head of k dotted segments
    that ends in a lone : or a stray . costs k, not k squared, at each of its start positions; four times the input
    takes at most eight times as long, the fastest of five runs, the baseline counted as at least 100 milliseconds"""
    short, long = _best(csharp_symbols, make(small)), _best(csharp_symbols, make(4 * small))
    assert long < 8 * max(short, 0.1), f"{small}: {short:.4f}s, {4 * small}: {long:.4f}s"


@pytest.mark.parametrize("make, small", [
    (lambda n: "class C { " + ";[" * (n // 2), 1 << 13),
    (lambda n: "class C { " + "[A void M() { } " * (n // 16), 1 << 15),
])
def test_statements_that_open_with_an_unclosed_bracket_are_linear(make, small):
    """RB-2: the bracket pairs are found once per file, so a statement that opens with a [ that nothing closes does
    not scan to the end of the file for its attributes (same bound as above)"""
    short, long = _best(csharp_symbols, make(small)), _best(csharp_symbols, make(4 * small))
    assert long < 8 * max(short, 0.1), f"{small}: {short:.4f}s, {4 * small}: {long:.4f}s"


def test_an_attribute_after_an_unclosed_one_is_still_read():
    """The bracket pairs of the whole file: a [Fact] after an attribute that is never closed keeps its test marker
    (refusing every lookup after the first unclosed [ would drop it)"""
    code = "class T\n{\n    [Obsolete(\n    [Fact] public void A() { }\n    [Fact] public void B() { }\n}\n"
    by_name = {f.name: f for f in csharp_symbols(code).functions}
    assert by_name["B"].test and by_name["B"].attributes == ("Fact",)


@pytest.mark.parametrize("make", [
    LARGE["references"], LARGE["usings"], LARGE["usings-on-one-line"], LARGE["namespaces"],
    lambda n: _repeat("using var a = new B(); ", n, head="using A;\nclass A { void M() { ", tail="} }"),
    lambda n: _repeat("using ", n, head="using A; ", tail=";"),
])
def test_referenced_names_are_linear(make):
    small, large = _best(referenced_names, make(1 << 16)), _best(referenced_names, make(1 << 18))
    assert large < 8 * max(small, 0.1), f"64K took {small:.4f}s, 256K took {large:.4f}s"


def test_nested_types_each_holding_an_enum_are_linear():
    """Leftover row 10, review M2: every enum keeps the chain of its holding types, which a frame takes once when it
    opens (its parent's chain plus its parent's name), not rebuilt per enum from the stack; four times the input
    in at most eight times the time, measured in turn, the baseline counted as at least 100 ms (AZL-41).
    Mutant: the chain rebuilt from the whole stack for every enum"""
    quarter, whole = _repeat("class A { enum E { X } ", 1 << 16), _repeat("class A { enum E { X } ", 1 << 18)
    took_quarter, took_whole = in_turn(lambda: csharp_symbols(quarter), lambda: csharp_symbols(whole))
    assert took_whole < 8 * max(took_quarter, 0.1), f"64K took {took_quarter:.4f}s, 256K took {took_whole:.4f}s"


def test_nested_types_each_holding_an_enum_take_memory_linear_in_their_depth():
    """Leftover row 10, review M2 (10 MB at 64K, 36 MB at 128K before the repair): the chain an enum keeps holds at
    most 16 holding types, so four times the depth takes at most eight times the memory. Mutant: no bound"""
    import tracemalloc

    def peak(depth):
        code = "class A { enum E { X } " * depth
        tracemalloc.start()
        try:
            csharp_symbols(code)
            return tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    small, large = peak(2000), peak(8000)
    assert large < 8 * max(small, 1 << 20), f"depth 2000 took {small} bytes, 8000 took {large}"


def test_an_enum_keeps_at_most_16_holding_types():
    """Leftover row 10, review M2: up to 16 holding types the enum keeps them all, outermost first; deeper, its
    immediate holder only (as before the chain was kept). Mutants: no bound; the bound off by one"""
    def holders(depth):
        code = "".join(f"class T{i} {{ " for i in range(depth)) + "enum E { X }" + " }" * depth
        return next(t.holders for t in csharp_symbols(code).types if t.kind == "enum")
    assert holders(16) == ".".join(f"T{i}" for i in range(16))
    assert holders(17) == "T16"
    assert holders(1) == "T0"


@pytest.mark.parametrize("unit", ["{ ", "class A { ", "void M() { "])
def test_open_blocks_take_memory_linear_in_their_depth(unit):
    """Four times the depth of unclosed blocks takes at most eight times the memory (copying the chain of frames
    into every block takes sixteen); small depths, so a quadratic recognizer stays in megabytes"""
    import tracemalloc

    def peak(depth):
        code = "class Outer { void M() { " + unit * depth
        tracemalloc.start()
        try:
            csharp_symbols(code)
            return tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    small, large = peak(2000), peak(8000)
    assert large < 8 * max(small, 1 << 20), f"depth 2000 took {small} bytes, 8000 took {large}"


def test_entries_naming_operator_true_without_the_space_are_parsed_again(tmp_path):
    """Follow-up item 5: an entry an earlier program wrote records operatortrue, and is not reused"""
    import os

    from headrace import scanning
    from headrace.scanner import FileInfo
    (tmp_path / "App.csproj").write_text('<Project Sdk="Microsoft.NET.Sdk"></Project>\n', encoding="utf-8")
    source = tmp_path / "src" / "C.cs"
    source.parent.mkdir()
    source.write_text("namespace N;\nclass C\n{\n    public static bool operator true(C c) => true;\n"
                      "    public static bool operator false(C c) => false;\n}\n", encoding="utf-8")
    past = time.time() - 3600
    os.utime(source, (past, past))
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry["functions"] = [name.replace("operator ", "operator") for name in entry["functions"]]
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        scanning.ProjectScanning(tmp_path, "csharp", gitignore=None).project_map
        scanning.ProjectScanning(tmp_path, "csharp", gitignore=None).scan_parallel()
    for project_map in (scanning.ProjectScanning(tmp_path, "csharp", gitignore=None).project_map,
                        scanning.ProjectScanning(tmp_path, "csharp", gitignore=None).scan_parallel()):
        entry = next(e for e in project_map["files"] if e["path"] == "src/C.cs")
        assert entry["functions"] == ["operator true", "operator false"]
