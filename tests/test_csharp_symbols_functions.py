"""The C# recognizer (csharp_symbols): the functions, with the tuple sample that tests/test_csharp_sizes_check.py
reads (split out of tests/test_csharp_symbols.py, whose docstring describes the rules)."""
import pytest

from headrace.csharp_symbols import TEST_ATTRIBUTES, csharp_symbols

from _csharp_symbols import _functions, _types


# ---------- functions ----------

CLASS = '''namespace N;

public class K : IFoo
{
    private const string Text = "class NotAClass";

    public int Count { get; set; }

    public K() : base()
    {
    }

    static K() {}

    ~K()
    {
    }

    [Obsolete("x")]
    public async Task<int> EvaluateAsync()
    {
        using (var s = new MemoryStream()) { }
        using var d = new Disposable();
        if (s != null) { Helper(1); } else { Helper(2); }
        foreach (var x in xs) { }
        var f = new Foo(1) { X = 1 };
        xs.ForEach(x => { Log(x); });
        int Local(int a) => a + 1;
        static void Nested() { int Deeper() { return 1; } }
        return 1;
    }

    public string? Describe() => null;

    public T Pick<U>(List<Dictionary<string, U>> source) where U : class
    {
        return default;
    }

    void IFoo.Explicit() {}

    public static K operator +(K a, K b) => a;
    public static bool operator ==(K a, K b) { return true; }
    public static implicit operator int(K k) => 1;

    public abstract void Abstract();
    public extern void Native();
    partial void Partial();

    public int this[int i] => i;
    public event EventHandler Changed;
    public delegate void Handler(int x);
}
'''


def test_the_function_kinds_and_their_name_lines():
    assert _functions(CLASS) == [
        ("K", 9, "constructor", "class", "K"), ("K", 13, "constructor", "class", "K"),
        ("~K", 15, "destructor", "class", "K"), ("EvaluateAsync", 20, "method", "class", "K"),
        ("Local", 28, "local", "function", "EvaluateAsync"), ("Nested", 29, "local", "function", "EvaluateAsync"),
        ("Deeper", 29, "local", "function", "Nested"),
        ("Describe", 33, "method", "class", "K"), ("Pick", 35, "method", "class", "K"),
        ("Explicit", 40, "method", "class", "K"), ("operator+", 42, "operator", "class", "K"),
        ("operator==", 43, "operator", "class", "K"), ("operator int", 44, "operator", "class", "K"),
        ("Abstract", 46, "method", "class", "K"), ("Native", 47, "method", "class", "K"),
        ("Partial", 48, "method", "class", "K"),
    ]


def test_operators_whose_symbol_opens_with_a_less_than_and_conversions_to_a_spaced_generic_or_a_tuple():
    """Mutants: every < counted as an angle bracket drops operator <, <= and <<; a target type read up to the first
    space drops a conversion to V<T1, T2>; the tuple of a conversion to (T1, T2) read as the parameters records a
    method named operator"""
    code = ("class V<T1, T2>\n{\n"
            "    public static bool operator <(V<T1, T2> a, V<T1, T2> b) => true;\n"
            "    public static bool operator <=(V<T1, T2> a, V<T1, T2> b) => true;\n"
            "    public static V<T1, T2> operator <<(V<T1, T2> a, int b) => a;\n"
            "    public static bool operator >(V<T1, T2> a, V<T1, T2> b) => true;\n"
            "    public static implicit operator V<T1, T2>((T1, T2) t) => new V<T1, T2>();\n"
            "    public static explicit operator Dictionary<string, List<int>>(V<T1, T2> v) => null;\n"
            "    public static implicit operator (T1, T2)(V<T1, T2> v) => default;\n"
            "    public static (int, int) operator +(V<T1, T2> a, V<T1, T2> b) => default;\n"
            "    void After() { }\n}\n")
    assert [(f.name, f.line, f.kind) for f in csharp_symbols(code).functions] == [
        ("operator<", 3, "operator"), ("operator<=", 4, "operator"), ("operator<<", 5, "operator"),
        ("operator>", 6, "operator"), ("operator V<T1,T2>", 7, "operator"),
        ("operator Dictionary<string,List<int>>", 8, "operator"), ("operator (T1,T2)", 9, "operator"),
        ("operator+", 10, "operator"), ("After", 11, "method")]


def test_a_method_whose_name_starts_with_operator_is_a_method():
    """Follow-up item 3. Mutant: operator read without a word boundary records operatorX as an operator named
    operatorX (exempt from naming, left out of function_lines and of the length check)"""
    code = ("class C\n{\n    int operatorX() => 1;\n    T operatorX<T>() => default;\n"
            "    public static C operator +(C a, C b) => a;\n    public static bool operator true(C c) => true;\n"
            "    public static implicit operator T(C c) => default;\n    void operator_y() { }\n}\n")
    assert [(f.name, f.line, f.kind) for f in csharp_symbols(code).functions] == [
        ("operatorX", 3, "method"), ("operatorX", 4, "method"), ("operator+", 5, "operator"),
        ("operator true", 6, "operator"), ("operator T", 7, "operator"), ("operator_y", 8, "method")]


def test_the_word_operators_true_and_false_keep_the_space_before_their_name():
    """Follow-up item 5: operator true and operator false are named like conversion operators, with a space after
    operator (the source spelling), while symbol operators keep none (mutant: operator glued to the word)"""
    code = ("class C\n{\n    public static bool operator true(C c) => true;\n"
            "    public static bool operator  false (C c) => false;\n    public static C operator !(C c) => c;\n"
            "    public static C operator checked -(C c) => c;\n}\n")
    assert [(f.name, f.line, f.kind) for f in csharp_symbols(code).functions] == [
        ("operator true", 3, "operator"), ("operator false", 4, "operator"), ("operator!", 5, "operator"),
        ("operator-", 6, "operator")]


def test_has_body_modifiers_and_attributes():
    by_name = {f.name: f for f in csharp_symbols(CLASS).functions}
    assert by_name["EvaluateAsync"].has_body and by_name["Describe"].has_body and by_name["operator+"].has_body
    assert by_name["Local"].has_body and by_name["Nested"].has_body
    assert not by_name["Abstract"].has_body and not by_name["Native"].has_body and not by_name["Partial"].has_body
    assert by_name["EvaluateAsync"].modifiers == ("public", "async")
    assert by_name["EvaluateAsync"].attributes == ('Obsolete("x")',)
    assert by_name["Native"].modifiers == ("public", "extern")
    assert by_name["Nested"].modifiers == ("static",)
    assert by_name["Partial"].modifiers == ("partial",)
    assert by_name["Abstract"].modifiers == ("public", "abstract")
    assert by_name["~K"].modifiers == () and by_name["operator+"].modifiers == ("public", "static")


def test_interface_members_have_a_body_only_when_written():
    code = "interface IFoo\n{\n    void A();\n    int B() => 1;\n    void C() { }\n    static abstract void D();\n}\n"
    assert [(f.name, f.container, f.owner, f.has_body) for f in csharp_symbols(code).functions] == [
        ("A", "interface", "IFoo", False), ("B", "interface", "IFoo", True), ("C", "interface", "IFoo", True),
        ("D", "interface", "IFoo", False)]


def test_struct_record_and_extension_members():
    code = ("struct S { void M() {} }\nrecord R(int X) { void N() {} }\nrecord struct RS { void O() {} }\n"
            "static class Ext\n{\n    extension(string s)\n    {\n        public bool IsEmpty() => s.Length == 0;\n"
            "        public int Len { get; }\n    }\n    static void P() {}\n}\n")
    assert _functions(code) == [("M", 1, "method", "struct", "S"), ("N", 2, "method", "record", "R"),
                                ("O", 3, "method", "record struct", "RS"),
                                ("IsEmpty", 8, "method", "extension", "Ext"), ("P", 11, "method", "class", "Ext")]


# Members and local functions whose return type is a tuple, after the modifiers (ref and readonly counted among them),
# beside constructor initializers and a catch filter, which must stay what they are
TUPLES = (
    "class C : IFoo\n{\n"                                                                # 1-2
    "    public (int, string) A() { return (1, \"\"); }\n"                                  # 3
    "    public (int a, int b)? B() => null;\n"                                           # 4
    "    public (int, int)[] E() => null;\n"                                              # 5
    "    public (T, U) Pair<T, U>() where T : new() => default;\n"                        # 6
    "    (int X, int Y) IFoo.M() => (1, 2);\n"                                            # 7
    "    public ref readonly (int, int) R() => ref _h;\n"                                 # 8
    "    (int, int) Plain()\n    {\n"                                                     # 9-10
    "        (int, int) Local() => (1, 2);\n"                                             # 11
    "        static (int, int) Other() { return (1, 2); }\n"                              # 12
    "        return Local();\n    }\n"                                                    # 13-14
    "    public C(int x) : base(x) { }\n"                                                 # 15
    "    public C() : this(1) { }\n"                                                      # 16
    "    void Catch() { try { } catch (Exception e) when (e.Data != null) { } }\n"        # 17
    "    public delegate (int, int) Pairing();\n"                                         # 18
    "    unsafe void Pointer(S** pp) { (*pp)->Run(() => { Use(); }); }\n"                 # 19
    "    (int, int) global::N.IBar.M() { return default; }\n"                            # 20
    "}\n"
)


def test_a_tuple_return_type_after_the_modifiers_is_part_of_the_head():
    """Mutant: the parameter list taken as the first ( of the head drops A, B, E, Pair, M, Plain, Local and Other and
    records R as a method named readonly; a tuple taken without the name-then-( check (R2B-4) reads the
    parenthesised pointer of (*pp)->Run(() => { }) as a return type and records a local function Run"""
    assert _functions(TUPLES) == [
        ("A", 3, "method", "class", "C"), ("B", 4, "method", "class", "C"), ("E", 5, "method", "class", "C"),
        ("Pair", 6, "method", "class", "C"), ("M", 7, "method", "class", "C"), ("R", 8, "method", "class", "C"),
        ("Plain", 9, "method", "class", "C"), ("Local", 11, "local", "function", "Plain"),
        ("Other", 12, "local", "function", "Plain"), ("C", 15, "constructor", "class", "C"),
        ("C", 16, "constructor", "class", "C"), ("Catch", 17, "method", "class", "C"),
        ("Pointer", 19, "method", "class", "C"), ("M", 20, "method", "class", "C")]
    by_name = {f.name: f for f in csharp_symbols(TUPLES).functions}
    assert by_name["R"].modifiers == ("public",) and by_name["Other"].modifiers == ("static",)
    assert all(by_name[name].has_body for name in ("A", "B", "E", "Pair", "M", "R", "Local", "Other"))
    assert ("Pairing", 18, "delegate", 0, "class", "C") in _types(TUPLES)


def test_local_functions_without_an_enclosing_function():
    code = ("Console.WriteLine(Helper());\nstatic int Helper() => 1;\n"
            "class C\n{\n    int P { get { int Local() { return 1; } return Local(); } }\n}\n")
    assert _functions(code) == [("Helper", 2, "local", "", ""), ("Local", 5, "local", "class", "C")]


def test_a_declaration_in_both_branches_of_an_if_directive_is_recorded_once_per_branch():
    code = ("class C\n{\n#if NET\n    public void M() {}\n#else\n    public void M() { int x = 1; }\n#endif\n"
            "#if A\n#if B\n    void N() {}\n#else\n    void N() {}\n#endif\n#endif\n    void O() {}\n}\n")
    assert _functions(code) == [("M", 4, "method", "class", "C"), ("M", 6, "method", "class", "C"),
                                ("N", 10, "method", "class", "C"), ("N", 12, "method", "class", "C"),
                                ("O", 15, "method", "class", "C")]


@pytest.mark.parametrize("statement", [
    "if (x) { }", "else if (y) { }", "for (int i = 0; i < n; i++) { }", "foreach (var x in xs) { }",
    "while (x) { }", "do { } while (x);", "switch (x) { case 1: Foo(); break; default: break; }",
    "try { } catch (Exception e) { } finally { }", "lock (x) { }", "using (var d = new D()) { }",
    "fixed (int* p = a) { }", "checked { }", "unsafe { }", "var f = new Foo(1) { X = 1 };",
    "xs.ForEach(x => { Log(x); });", "Func<int, int> g = (a) => { return a; };",
    "var o = new { A = 1 };", "int[] arr = { 1, 2 };", "Foo(1);", "await Bar(2);", "return Baz(3);",
    "var r = x switch { 1 => Foo(1), _ => Bar(2) };", "label: Foo(1);", "C(1);",
    "button.Click += delegate (object s, EventArgs e) { };", "int y = Compute(() => { return 1; });",
    "var v = o is Foo { } f ? Make(f) : Run(x => x);", "return o is Foo { } f ? Make(f) : Run(x => x);",
])
def test_statements_inside_a_method_are_no_functions(statement):
    code = "class C\n{\n    void M()\n    {\n        " + statement + "\n    }\n}\n"
    assert [f.name for f in csharp_symbols(code).functions] == ["M"]


@pytest.mark.parametrize("member", [
    "public int Count { get; set; }", "public int Total => _total;", "public int this[int i] => i;",
    "public event EventHandler Changed;", "public event EventHandler Other { add { } remove { } }",
    "private readonly Foo _f = new Foo(1);", "private static readonly int[] X = { 1, 2 };",
    "private Func<int> _g = () => 1;", "public int Prop { get => Get(); set => Set(value); }",
    "public required string Name { get; init; }", "private Dictionary<string, int> _m = new() { [\"a\"] = 1 };",
    # An expression block (a property pattern, a with expression, an initializer, a switch expression): the text
    # after its } up to the ; continues the member and is no head
    "public bool IsX => o is Foo { A: 1 } ? Check() : false;",
    "public int P => o is Ghost { } g ? g.helper() : 0;",
    "private static readonly Bar B = Bar.Get() is { } b ? Make(b) : null;",
    "public R Next => r with { A = 1 } ?? Make(r);",
    "private int[] Xs = new[] { 1 } ?? Make();",
    "public Foo F { get; } = o is Foo { } f ? Make(f) : null;",
    "public int S => x switch { Foo { } f => Make(f), _ => 0 } + Other(y => y);",
    "public object O => new Foo { A = new Bar { } } ?? Make(z => z);",
])
def test_members_that_are_no_functions(member):
    code = "class C\n{\n    " + member + "\n    void M() {}\n}\n"
    assert [f.name for f in csharp_symbols(code).functions] == ["M"]


def test_a_method_name_may_be_a_verbatim_identifier_and_modifiers_include_new():
    code = "class C { public new void @event() {} public unsafe int* P() => null; public override string ToString() => \"\"; }"
    by_name = {f.name: f for f in csharp_symbols(code).functions}
    assert set(by_name) == {"event", "P", "ToString"}
    assert by_name["event"].modifiers == ("public", "new")
    assert by_name["ToString"].modifiers == ("public", "override")


def test_attribute_targets_and_test_markers():
    code = ('class T\n{\n    [Fact]\n    public void A() {}\n    [Theory, InlineData(1)]\n    public void B(int x) {}\n'
            '    [Test] public void C() {}\n    [TestCase(1)] public void D(int x) {}\n    [TestMethod] public void E() {}\n'
            '    [Xunit.FactAttribute] public void F() {}\n    [return: MaybeNull] public string G() => null;\n'
            '    [Obsolete] public void H() {}\n    [Fact] void I() { void Local() {} }\n'
            '    void J() { [Fact] void Marked() {} }\n}\n')
    by_name = {f.name: f for f in csharp_symbols(code).functions}
    assert [name for name in "ABCDEFGHIJ" if by_name[name].test] == ["A", "B", "C", "D", "E", "F", "I"]
    assert by_name["B"].attributes == ("Theory", "InlineData(1)")
    assert by_name["G"].attributes == ("MaybeNull",)
    # A local function is no test, whatever its attributes (the frameworks discover methods)
    assert not by_name["Local"].test and not by_name["Marked"].test and by_name["Marked"].attributes == ("Fact",)
    assert TEST_ATTRIBUTES == frozenset({"Fact", "Theory", "Test", "TestCase", "TestCaseSource", "TestMethod",
                                         "DataTestMethod"})


def test_an_assembly_attribute_belongs_to_no_item():
    code = '[assembly: AssemblyTitle("x")]\n[module: Foo]\n[Serializable] class A {}\n'
    assert csharp_symbols(code).types[0].attributes == ("Serializable",)


def test_a_lambda_block_inside_an_expression_body_belongs_to_the_member():
    code = "class C\n{\n    public int X() => Run(() => { int Inner() => 1; return Inner(); });\n    void Y() {}\n}\n"
    assert _functions(code) == [("X", 3, "method", "class", "C"), ("Inner", 3, "local", "function", "X"),
                                ("Y", 4, "method", "class", "C")]


def test_the_text_after_an_expression_block_of_an_expression_body_is_no_function():
    """RR-2: a property pattern in an expression-bodied method opens no new statement; mutant: the text after its }
    read as a head records a second FromVersion and a GetLocation that do not exist"""
    code = ("class C\n{\n    private static int F(Assembly assembly)\n        => Helper.Get(assembly) is { } version\n"
            "            ? FromVersion(version, assembly)\n            : Fallback();\n"
            "    private static int FromVersion(Version v, Assembly a) => 1;\n"
            "    private static Location G(SyntaxNode n)\n"
            "        => n is InvocationExpressionSyntax { Expression: MemberAccessExpressionSyntax m }\n"
            "            ? m.Name.GetLocation()\n            : n.GetLocation();\n}\n")
    assert _functions(code) == [("F", 3, "method", "class", "C"), ("FromVersion", 7, "method", "class", "C"),
                                ("G", 8, "method", "class", "C")]


def test_a_block_lambda_after_an_expression_block_belongs_to_the_member():
    code = ("class C\n{\n    public int X() => o is Foo { } f ? Run(() => { int Inner() => 1; return Inner(); }) : 0;\n"
            "    void Y() {}\n}\n")
    assert _functions(code) == [("X", 3, "method", "class", "C"), ("Inner", 3, "local", "function", "X"),
                                ("Y", 4, "method", "class", "C")]


def test_a_block_lambda_after_an_expression_block_holds_statements():
    """R2B-2: a lambda body after a property pattern holds statements, so a block-bodied local function in it is
    recorded; mutant (_lambda_body always False): Inner and Second are lost"""
    code = ("class C\n{\n    void M()\n    {\n"
            "        var v = o is Foo { A: 1 } f ? Run(() => { int Inner() { return 1; } return Inner(); }) : 0;\n"
            "        Run(o is Bar { } b, w => { int Second() { return 2; } return Second(); });\n"
            "    }\n    void N() { }\n}\n")
    assert _functions(code) == [("M", 3, "method", "class", "C"), ("Inner", 5, "local", "function", "M"),
                                ("Second", 6, "local", "function", "M"), ("N", 8, "method", "class", "C")]


@pytest.mark.parametrize("before", [
    "public int this[int i = 0] { get { return i; } }", "public C() : base(x => x) { }",
    "public int P { get; set; } = 1;", "public Foo F { get; } = new Foo { A = 1 };",
    "void M() { using (var x = Make()) { } int Local() => 1; if (o is Foo { A: 1 } f) { } int Other() => 2; }",
    "void M() { for (var n = h; n != null; n = n.Next) { } int Local() { return 1; } }",
    "void M() { for (int i = 0; i < 9; i += 2) { } if (x) { } int Local() { return 1; } }",
    "void M() { for (int i = 1; i < 9; i = i * 2) { } while (x) { } int Local() { return 1; } int Other() => 2; }",
])
def test_a_statement_block_is_no_expression_block(before):
    """The members and local functions after a block that is no expression block (an indexer with a default
    argument, a constructor initializer with a lambda, a property, a using or if statement) are still read"""
    names = [f.name for f in csharp_symbols("class C\n{\n    " + before + "\n    void N() { }\n}\n").functions]
    assert names[-1] == "N" and ("Local" in names) == ("Local" in before) and ("Other" in names) == ("Other" in before)


@pytest.mark.parametrize("iterator", ["n = n.Next", "i += 2", "i = i * 2", "i++"])
def test_a_for_header_whose_iterator_assigns_opens_a_statement_block(iterator):
    """R2B-1: the ; of a for header split it, so the iterator tail (n = n.Next)) read as an assignment opened the loop
    body as an expression block and swallowed the block statements after the loop; a statement whose ) outnumber
    its ( is the tail of a control header. Mutant (no such rule): Local, InIf, InLoop and Last are lost"""
    loop = "for (var n = h; n != null; " + iterator + ")"
    code = ("class C\n{\n    void M()\n    {\n"
            "        " + loop + " { Use(n); }\n"                                          # 5
            "        int Local() { return 1; }\n"                                         # 6
            "        " + loop + " { }\n"                                                  # 7
            "        if (x) { int InIf() { return 2; } }\n"                               # 8
            "        " + loop + " { }\n"                                                  # 9
            "        for (int j = 0; j < 9; j = j + 1) { int InLoop() { return 3; } }\n"  # 10
            "        int Last() { return 4; }\n"                                          # 11
            "    }\n    void N() { }\n}\n")
    assert _functions(code) == [
        ("M", 3, "method", "class", "C"), ("Local", 6, "local", "function", "M"),
        ("InIf", 8, "local", "function", "M"), ("InLoop", 10, "local", "function", "M"),
        ("Last", 11, "local", "function", "M"), ("N", 13, "method", "class", "C")]
    # A statement between the loop and the function changes nothing
    between = code.replace("        int Local()", "        return Local();\n        int Local()")
    assert [f.name for f in csharp_symbols(between).functions] == ["M", "Local", "InIf", "InLoop", "Last", "N"]


@pytest.mark.parametrize("header", [
    "for (var p = P0; p.X < 9; p = new P { X = p.X + 1 })",
    "for (Func<int> f = () => { return 1; }; f() < 3; f = () => { return 2; })",
    "for (var p = new P { X = 1 }; p.X < 9; p = new P { X = p.X + 1 })",
    "for(int i = 0; i < 9; i++)",
])
def test_a_for_header_is_kept_together_so_a_block_in_its_iterator_leaves_the_loop_body_a_statement_block(header):
    """Follow-up item 4 (R3-1): the header of a for is one statement up to its closing ), found in a paren-pair map
    built once, so a { in the iterator no longer turns the loop body into an expression block. Mutant (no header
    rule): In and Local are lost"""
    code = ("class C\n{\n    void M()\n    {\n"
            "        " + header + " { int In() { return 1; } }\n"   # 5
            "        int Local() { return 2; }\n"                      # 6
            "    }\n    void N() { }\n}\n")
    assert _functions(code) == [
        ("M", 3, "method", "class", "C"), ("In", 5, "local", "function", "M"),
        ("Local", 6, "local", "function", "M"), ("N", 8, "method", "class", "C")]


def test_a_call_of_a_name_ending_in_for_is_no_for_header():
    """Review round 1, tdd L3: RunFor(...) holding a lambda block is an ordinary statement; the local functions in the
    lambda and after the call are found. (The mutant the review named, \\w*for, gives the same records on every
    shape tried: the walk reaches the same functions whether or not it jumps over the call's parentheses)"""
    code = ("class C\n{\n    void M()\n    {\n"
            "        RunFor(() => { int Local() { return 1; } return Local(); });\n"   # 5
            "        int After() { return 2; }\n    }\n}\n")
    assert _functions(code) == [
        ("M", 3, "method", "class", "C"), ("Local", 5, "local", "function", "M"),
        ("After", 6, "local", "function", "M")]


def test_a_for_whose_header_nothing_closes_reads_as_before():
    """An unclosed ( of a for header is left out of the paren-pair map: the walker goes on token by token"""
    code = "class C\n{\n    void M()\n    {\n        for (int i = 0; i < 9;\n    }\n    void N() { }\n}\n"
    assert _functions(code) == [("M", 3, "method", "class", "C"), ("N", 7, "method", "class", "C")]


def test_an_unbalanced_if_branch_desyncs_the_walker_to_the_end_of_the_file():
    """The documented limitation: a branch pair whose braces do not balance nests what follows"""
    code = ("class C\n{\n#if A\n    void M() {\n#else\n    void M() { int x = 1;\n#endif\n    }\n    void N() {}\n}\n"
            "class D { void O() {} }\n")
    symbols = csharp_symbols(code)
    assert [(f.name, f.container, f.owner) for f in symbols.functions] == [
        ("M", "class", "C"), ("M", "function", "M"), ("N", "function", "M"), ("O", "class", "D")]
    assert [(t.name, t.container, t.owner) for t in symbols.types] == [("C", "", ""), ("D", "class", "C")]
