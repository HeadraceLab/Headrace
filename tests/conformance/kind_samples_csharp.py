"""The samples of the kinds of C# function that function length does not measure (queue row KN-1), read from the tree
of the parse that measures the file (headrace.ts_kinds; the review's H3): for each row positive, broken-line and
negative samples, and the matrix's sample."""
from typing import Dict, List, Tuple

Rows = Dict[Tuple[str, str], Tuple[dict, str, Dict[str, List[Tuple[str, str]]]]]

_CS = ({"A.csproj": "<Project/>\n"}, "src/A.cs")
_TOP_CS = ({"A.csproj": "<Project/>\n"}, "src/Program.cs")
_F = "System.Func<int, int>"

_FIELD = {
    "positive": [("block", f"class A\n{{\n    {_F} f = v =>\n    {{\n        return v;\n    }};\n}}\n"),
                 ("expression", f"class A\n{{\n    static readonly {_F} f = v => v + 1;\n}}\n"),
                 ("in a call", "class A\n{\n    System.Lazy<int> f = new System.Lazy<int>(() => 1);\n}\n"),
                 ("parenthesised parameters", f"struct A\n{{\n    {_F} f = (int v) => v;\n}}\n"),
                 ("a field-like event", "class A\n{\n    event System.Action E = () => { };\n}\n"),
                 ("in a collection initialiser", "class A\n{\n    System.Collections.Generic.Dictionary<int, System.Func<int, int>> "
                                                 "d = new() { [1] = v => v };\n}\n")],
    "broken": [("next line", f"class A\n{{\n    {_F} f =\n        v => v;\n}}\n"),
               ("comment between", f"class A\n{{\n    {_F} f = /* f */ v => v;\n}}\n")],
    "negative": [("string", "class A\n{\n    string s = \"f = v => v\";\n}\n"),
                 ("comment", "class A\n{\n    // Func f = v => v;\n    int x;\n}\n"),
                 ("identifier", "class A\n{\n    int lambda = 1;\n}\n"),
                 ("call", f"class A\n{{\n    int M()\n    {{\n        {_F} f = v => v;\n        return f(1);\n    }}\n}}\n"),
                 ("an expression-bodied member", "class A\n{\n    int P => 1;\n    int M(int a = 1) => a;\n}\n"),
                 ("a switch expression", "class A\n{\n    static int y = 1;\n    int x = y switch { 1 => 2, _ => 3 };\n}\n"),
                 ("a switch expression in an argument", "class A\n{\n    static int y = 1;\n"
                                                        "    int x = System.Math.Abs(y switch { 1 => 2, _ => 3 });\n}\n"),
                 ("a property initialiser", f"class A\n{{\n    {_F} P {{ get; }} = v => v;\n}}\n"),
                 ("an anonymous method", f"class A\n{{\n    {_F} f = delegate (int v) {{ return v; }};\n}}\n")],
}
_PROPERTY = {
    "positive": [("one line", f"class A\n{{\n    {_F} P {{ get; }} = v => v;\n}}\n"),
                 ("block", f"class A\n{{\n    {_F} P {{ get; set; }} = v =>\n    {{\n        return v;\n    }};\n}}\n")],
    "broken": [("next line", f"class A\n{{\n    {_F} P {{ get; }} =\n        v => v;\n}}\n"),
               ("comment between", f"class A\n{{\n    {_F} P {{ get; }} = /* p */ v => v;\n}}\n")],
    "negative": [("string", "class A\n{\n    string P { get; } = \"v => v\";\n}\n"),
                 ("comment", "class A\n{\n    // Func P { get; } = v => v;\n    int x;\n}\n"),
                 ("identifier", "class A\n{\n    int Lambda { get; } = 1;\n}\n"),
                 ("call", f"class A\n{{\n    {_F} P\n    {{\n        get {{ return v => v; }}\n    }}\n}}\n"),
                 ("an expression-bodied property", f"class A\n{{\n    {_F} P => v => v;\n}}\n"),
                 ("a field", f"class A\n{{\n    {_F} f = v => v;\n}}\n")],
}
_ANONYMOUS = {
    "positive": [("block", f"class A\n{{\n    {_F} f = delegate (int v)\n    {{\n        return v;\n    }};\n}}\n"),
                 ("without parameters", "class A\n{\n    System.Action a = delegate { };\n}\n")],
    "broken": [("next line", f"class A\n{{\n    {_F} f =\n        delegate (int v) {{ return v; }};\n}}\n"),
               ("comment between", f"class A\n{{\n    {_F} f = /* f */ delegate (int v) {{ return v; }};\n}}\n")],
    "negative": [("string", "class A\n{\n    string s = \"delegate { }\";\n}\n"),
                 ("comment", "class A\n{\n    // System.Action a = delegate { };\n    int x;\n}\n"),
                 ("identifier", "class A\n{\n    int delegateCount = 1;\n}\n"),
                 ("call", "class A\n{\n    void M()\n    {\n        System.Action a = delegate { };\n        a();\n    }\n}\n"),
                 ("a delegate type", "public delegate int D(int v);\nclass A\n{\n    D d;\n}\n"),
                 ("a lambda", f"class A\n{{\n    {_F} f = v => v;\n}}\n")],
}
_TOP_LAMBDA = {
    "positive": [("one line", f"{_F} f = v => v;\nSystem.Console.WriteLine(f(1));\n"),
                 ("in a call", "var xs = new[] { 1, 2 };\nSystem.Console.WriteLine(System.Linq.Enumerable.Select(xs, x => x + 1));\n"),
                 ("in a block", "if (args.Length > 0)\n{\n    System.Action a = () => { };\n    a();\n}\n")],
    "broken": [("next line", f"{_F} f =\n    v => v;\nSystem.Console.WriteLine(f(1));\n"),
               ("comment between", f"{_F} f = /* f */ v => v;\nSystem.Console.WriteLine(f(1));\n")],
    "negative": [("string", "System.Console.WriteLine(\"v => v\");\n"),
                 ("comment", "// var f = v => v;\nSystem.Console.WriteLine(1);\n"),
                 ("identifier", "var lambda = 1;\nSystem.Console.WriteLine(lambda);\n"),
                 ("call", "System.Console.WriteLine(Twice(1));\nint Twice(int v)\n{\n    System.Func<int, int> f = x => x;\n"
                          "    return f(v);\n}\n"),
                 ("in a type", f"class A\n{{\n    {_F} f = v => v;\n}}\n")],
}
_TOP = {
    "positive": [("a call", "System.Console.WriteLine(1);\n"),
                 ("a variable", "var x = 1;\nSystem.Console.WriteLine(x);\n"),
                 ("a control statement", "if (args.Length == 0)\n{\n    return;\n}\n")],
    "broken": [("next line", "System.Console.WriteLine(\n    1);\n"),
               ("comment between", "System.Console /* out */ .WriteLine(1);\n")],
    "negative": [("string", "class A\n{\n    string s = \"System.Console.WriteLine(1);\";\n}\n"),
                 ("comment", "// System.Console.WriteLine(1);\nclass A\n{\n}\n"),
                 ("identifier", "class Statements\n{\n}\n"),
                 ("call", "class A\n{\n    void M()\n    {\n        System.Console.WriteLine(1);\n    }\n}\n"),
                 ("declarations", "using System;\nnamespace N\n{\n    class A\n    {\n    }\n}\n"),
                 ("a file-scoped namespace", "namespace N;\npublic record R(int X);\nenum E { A }\n"),
                 ("a local function alone", "int Twice(int v)\n{\n    return v * 2;\n}\n"),
                 ("an extern alias", "extern alias Legacy;\nnamespace N\n{\n    class A\n    {\n    }\n}\n"),
                 ("a namespace body", "namespace N\n{\n    delegate void D();\n    class A\n    {\n    }\n}\n")],
}

CSHARP_SAMPLES: Rows = {
    ("csharp", "lambda in a field initialiser"): (*_CS, _FIELD),
    ("csharp", "lambda in a property initialiser"): (*_CS, _PROPERTY),
    ("csharp", "anonymous method in a field initialiser"): (*_CS, _ANONYMOUS),
    ("csharp", "lambda in top-level statements"): (*_TOP_CS, _TOP_LAMBDA),
    ("csharp", "top-level statements"): (*_TOP_CS, _TOP),
}

_BODY = "".join(f"        var a{index} = Compute({index}, new[] {{ 1, 2, 3 }});\n" for index in range(6))
_PLAIN = "    public void F1()\n    {\n" + _BODY + "    }\n    public void F2()\n    {\n" + _BODY + "    }\n"
_TWO = {"lambda in a field initialiser": f"    {_F} g1 = v => v;\n    {_F} g2 = v => v;\n",
        "lambda in a property initialiser": f"    {_F} G1 {{ get; }} = v => v;\n    {_F} G2 {{ get; }} = v => v;\n",
        "anonymous method in a field initialiser": f"    {_F} g1 = delegate (int v) {{ return v; }};\n"
                                                   f"    {_F} g2 = delegate (int v) {{ return v; }};\n"}
CSHARP_MATRIX = {
    **{("csharp", kind): (*_CS, "public class A\n{\n" + two + _PLAIN.replace("F1", "f1").replace("F2", "f2") + "}\n")
       for kind, two in _TWO.items()},
    **{("csharp", kind): (*_TOP_CS, f"{_F} g1 = v => v;\n{_F} g2 = v => v;\nSystem.Console.WriteLine(1);\n"
                          "public class A\n{\n" + _PLAIN.replace("F1", "f1").replace("F2", "f2") + "}\n")
       for kind in ("lambda in top-level statements", "top-level statements")},
}
