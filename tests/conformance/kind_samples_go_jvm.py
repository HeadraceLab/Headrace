"""The samples of the kinds of Go, Java and Kotlin function that function length does not measure (queue row KN-1),
read from the tree of the parse that measures the file (headrace.ts_kinds): for each row, positive, broken-line and
negative samples, and the matrix's sample (two of the kind with one body beside two plain functions with one body)."""
from typing import Dict, List, Tuple

Rows = Dict[Tuple[str, str], Tuple[dict, str, Dict[str, List[Tuple[str, str]]]]]

_GO = ({"go.mod": "module a\n"}, "src/a.go")
_JAVA = ({"pom.xml": ""}, "src/main/java/A.java")
_KT = ({"build.gradle.kts": ""}, "src/main/kotlin/A.kt")
_P = "package a\n\n"

_GO_LITERAL = {
    "positive": [("one line", _P + "var F = func() int { return 1 }\n"),
                 ("in a call", _P + "var F = wrap(func() {})\n"),
                 ("in a var block", _P + "var (\n\tF = func() {}\n)\n"),
                 ("a space before the parameters", _P + "var F = func (v int) int { return v }\n")],
    "broken": [("next line", _P + "var F =\n\tfunc() int {\n\t\treturn 1\n\t}\n"),
               ("comment between", _P + "var F = /* f */ func() int {\n\treturn 1\n}\n")],
    "negative": [("string", _P + "var S = \"var F = func() {}\"\n"),
                 ("comment", _P + "// var F = func() {}\nvar F = 1\n"),
                 ("identifier", _P + "var funcs = 1\n"),
                 ("call", _P + "func G() {\n\tf := func() {}\n\tf()\n}\n"),
                 ("a function type", _P + "var F func() int\n"),
                 ("in a composite literal", _P + "var T = []func(){func() {}}\n")],
}
_GO_COMPOSITE = {
    "positive": [("map", _P + "var T = map[string]func(){\n\t\"a\": func() {},\n}\n"),
                 ("slice", _P + "var T = []func(){func() {}}\n"),
                 ("struct field", _P + "var T = S{F: func() {}}\n")],
    "broken": [("next line", _P + "var T = []func(){\n\tfunc() {\n\t},\n}\n"),
               ("comment between", _P + "var T = []func(){ /* c */ func() {}}\n")],
    "negative": [("string", _P + "var S = \"[]func(){func() {}}\"\n"),
                 ("comment", _P + "// var T = []func(){func() {}}\nvar T = 1\n"),
                 ("identifier", _P + "var compositeFunc = 1\n"),
                 ("call", _P + "func G() {\n\t_ = []func(){func() {}}\n}\n"),
                 ("a literal alone", _P + "var F = func() {}\n"),
                 ("a function type in a composite", _P + "var T = map[string]func(){}\n")],
}

_JAVA_STATIC = {
    "positive": [("one line", "class A {\n    static int x;\n    static { x = 1; }\n}\n"),
                 ("in an enum", "enum E {\n    X;\n    static {\n        init();\n    }\n}\n")],
    "broken": [("next line", "class A {\n    static int x;\n    static\n    {\n        x = 1;\n    }\n}\n"),
               ("comment between", "class A {\n    static int x;\n    static /* init */ {\n        x = 1;\n    }\n}\n")],
    "negative": [("string", "class A {\n    String s = \"static { }\";\n}\n"),
                 ("comment", "class A {\n    // static { }\n    int x;\n}\n"),
                 ("identifier", "class A {\n    int staticValue = 1;\n}\n"),
                 ("call", "class A {\n    void m() {\n        run();\n        { int y = 1; }\n    }\n}\n"),
                 ("a static method", "class A {\n    static void m() {\n    }\n}\n"),
                 ("an instance initializer", "class A {\n    int x;\n    { x = 1; }\n}\n")],
}
_JAVA_INSTANCE = {
    "positive": [("one line", "class A {\n    int x;\n    { x = 1; }\n}\n"),
                 ("first in the body", "class A {\n    {\n        init();\n    }\n}\n")],
    "broken": [("next line", "class A {\n    int x\n        = 1;\n    {\n        x = 2;\n    }\n}\n"),
               ("comment between", "class A {\n    int x; // the value\n    { x = 1; }\n}\n")],
    "negative": [("string", "class A {\n    String s = \"{ x = 1; }\";\n}\n"),
                 ("comment", "class A {\n    // { x = 1; }\n    int x;\n}\n"),
                 ("identifier", "class A {\n    int block = 1;\n}\n"),
                 ("call", "class A {\n    void m() {\n        { run(); }\n    }\n}\n"),
                 ("a static initializer", "class A {\n    static int x;\n    static { x = 1; }\n}\n")],
}
_JAVA_LAMBDA = {
    "positive": [("one line", "class A {\n    Runnable r = () -> {};\n}\n"),
                 ("in a call", "class A {\n    Object o = java.util.stream.Stream.of(1).map(x -> x);\n}\n"),
                 ("an interface constant", "interface I {\n    Runnable R = () -> {};\n}\n")],
    "broken": [("next line", "class A {\n    Runnable r =\n        () -> {\n        };\n}\n"),
               ("comment between", "class A {\n    Runnable r = /* run */ () -> {};\n}\n")],
    "negative": [("string", "class A {\n    String s = \"() -> {}\";\n}\n"),
                 ("comment", "class A {\n    // Runnable r = () -> {};\n    int x;\n}\n"),
                 ("identifier", "class A {\n    int lambda = 1;\n}\n"),
                 ("call", "class A {\n    void m() {\n        Runnable r = () -> {};\n    }\n}\n"),
                 ("a switch rule", "class A {\n    int y = switch (1) { case 1 -> 2; default -> 3; };\n}\n")],
}
_JAVA_ANONYMOUS = {
    "positive": [("one line", "class A {\n    Runnable r = new Runnable() { public void run() { } };\n}\n"),
                 ("in a call", "class A {\n    Object o = wrap(new Object() {\n        int m() { return 1; }\n    });\n}\n")],
    "broken": [("next line", "class A {\n    Runnable r = new Runnable()\n    {\n        public void run()\n        {\n"
                             "        }\n    };\n}\n"),
               ("comment between", "class A {\n    Runnable r = new Runnable() /* r */ {\n        public void run() {\n"
                                   "        }\n    };\n}\n")],
    "negative": [("string", "class A {\n    String s = \"new Runnable() { public void run() { } }\";\n}\n"),
                 ("comment", "class A {\n    // Runnable r = new Runnable() { public void run() { } };\n    int x;\n}\n"),
                 ("identifier", "class A {\n    int anonymous = 1;\n}\n"),
                 ("call", "class A {\n    void m() {\n        Runnable r = new Runnable() {\n            public void run() {\n"
                          "            }\n        };\n    }\n}\n"),
                 ("an anonymous class without a method", "class A {\n    Object o = new Object() {\n        int x = 1;\n"
                                                         "    };\n}\n")],
}

_KT_SECONDARY = {
    "positive": [("delegating", "class A(val v: Int) {\n    constructor(s: String) : this(s.length) {\n        println(s)\n"
                                "    }\n}\n"),
                 ("alone", "class A {\n    constructor(v: Int) {\n        println(v)\n    }\n}\n")],
    "broken": [("next line", "class A(val v: Int) {\n    constructor(s: String) : this(s.length)\n    {\n        println(s)\n"
                             "    }\n}\n"),
               ("comment between", "class A(val v: Int) {\n    constructor(s: String) : this(s.length) /* c */ {\n"
                                   "        println(s)\n    }\n}\n")],
    "negative": [("string", "class A {\n    val s = \"constructor(v: Int) { }\"\n}\n"),
                 ("comment", "class A {\n    // constructor(v: Int) { }\n    val x = 1\n}\n"),
                 ("identifier", "class A {\n    val constructorCount = 1\n}\n"),
                 ("call", "class A(val v: Int) {\n    constructor(s: String) : this(s.length)\n}\n"),
                 ("a primary constructor", "class A constructor(val v: Int)\n")],
}
_KT_INIT = {
    "positive": [("one line", "class A {\n    init { println(1) }\n}\n"),
                 ("in an object", "object O {\n    init {\n        println(1)\n    }\n}\n")],
    "broken": [("next line", "class A {\n    init\n    {\n        println(1)\n    }\n}\n"),
               ("comment between", "class A {\n    init /* c */ {\n        println(1)\n    }\n}\n")],
    "negative": [("string", "class A {\n    val s = \"init { }\"\n}\n"),
                 ("comment", "class A {\n    // init { }\n    val x = 1\n}\n"),
                 ("identifier", "class A {\n    val initial = 1\n}\n"),
                 ("call", "fun init(f: () -> Unit) = f()\nfun g() {\n    init {\n        println(1)\n    }\n}\n")],
}


def _kt_accessor(word: str, head: str, call: str) -> Dict[str, List[Tuple[str, str]]]:
    body = "field = v" if word == "set" else "return 1"
    parameter = "v" if word == "set" else ""
    return {
        "positive": [("block", f"class A {{\n    {head}\n        {word}({parameter}) {{\n            {body}\n        }}\n}}\n"),
                     ("expression", f"class A {{\n    {head}\n        {word}({parameter}) = {call}\n}}\n"),
                     ("top level", f"{head}\n    {word}({parameter}) = {call}\n")],
        "broken": [("next line", f"class A {{\n    {head}\n        {word}(\n            {parameter}\n        ) {{\n"
                                 f"            {body}\n        }}\n}}\n"),
                   ("comment between", f"class A {{\n    {head}\n        {word}({parameter}) /* c */ = {call}\n}}\n")],
        "negative": [("string", f"class A {{\n    val s = \"{word}() = 1\"\n}}\n"),
                     ("comment", f"class A {{\n    // {word}() = 1\n    val x = 1\n}}\n"),
                     ("identifier", f"class A {{\n    val {word}ter = 1\n}}\n"),
                     ("call", f"class A {{\n    fun f() = {word}(1)\n    fun {word}(v: Int) = v\n}}\n"),
                     ("without a body", f"class A {{\n    {head}\n        private {word}\n}}\n")],
    }


_KT_GETTER = _kt_accessor("get", "var x: Int = 0", "1")
_KT_SETTER = _kt_accessor("set", "var x: Int = 0", "println(v)")
_KT_STORED = {
    "positive": [("one line", "class A {\n    val f = { x: Int -> x }\n}\n"),
                 ("typed", "class A {\n    val f: (Int) -> Int = { it }\n}\n"),
                 ("in a companion", "class A {\n    companion object {\n        val f = { 1 }\n    }\n}\n")],
    "broken": [("next line", "class A {\n    val f =\n        { x: Int -> x }\n}\n"),
               ("comment between", "class A {\n    val f = /* f */ { x: Int -> x }\n}\n")],
    "negative": [("string", "class A {\n    val s = \"{ x: Int -> x }\"\n}\n"),
                 ("comment", "class A {\n    // val f = { 1 }\n    val x = 1\n}\n"),
                 ("identifier", "class A {\n    val lambda = 1\n}\n"),
                 ("call", "class A {\n    val f = run { 1 }\n}\n"),
                 ("in a function", "fun g() {\n    val f = { 1 }\n    f()\n}\n"),
                 ("at top level", "val f = { 1 }\n")],
}
_KT_TOP = {
    "positive": [("one line", "val f = { x: Int -> x }\n"),
                 ("typed", "val f: (Int) -> Int = { it }\n")],
    "broken": [("next line", "val f =\n    { x: Int -> x }\n"),
               ("comment between", "val f = /* f */ { x: Int -> x }\n")],
    "negative": [("string", "val s = \"{ x: Int -> x }\"\n"),
                 ("comment", "// val f = { 1 }\nval x = 1\n"),
                 ("identifier", "val lambda = 1\n"),
                 ("call", "val f = run { 1 }\n"),
                 ("in a function", "fun g() {\n    val f = { 1 }\n    f()\n}\n"),
                 ("in a class", "class A {\n    val f = { 1 }\n}\n")],
}
_KT_ANONYMOUS = {
    "positive": [("top level", "val f = fun(x: Int): Int { return x }\n"),
                 ("in a class", "class A {\n    val f = fun(x: Int) = x\n}\n"),
                 ("in a call", "val f = wrap(fun(x: Int) = x)\n")],
    "broken": [("next line", "val f =\n    fun(x: Int): Int {\n        return x\n    }\n"),
               ("comment between", "val f = /* f */ fun(x: Int) = x\n")],
    "negative": [("string", "val s = \"fun(x: Int) = x\"\n"),
                 ("comment", "// val f = fun(x: Int) = x\nval x = 1\n"),
                 ("identifier", "val funValue = 1\n"),
                 ("call", "fun g() {\n    val f = fun(x: Int) = x\n    f(1)\n}\n"),
                 ("a named function", "fun f(x: Int) = x\n")],
}

GO_JVM_SAMPLES: Rows = {
    ("go", "function literal at package level"): (*_GO, _GO_LITERAL),
    ("go", "function literal in a composite literal at package level"): (*_GO, _GO_COMPOSITE),
    ("java", "static initializer"): (*_JAVA, _JAVA_STATIC),
    ("java", "instance initializer"): (*_JAVA, _JAVA_INSTANCE),
    ("java", "lambda in a field initialiser"): (*_JAVA, _JAVA_LAMBDA),
    ("java", "method of an anonymous class in a field initialiser"): (*_JAVA, _JAVA_ANONYMOUS),
    ("kotlin", "secondary constructor"): (*_KT, _KT_SECONDARY),
    ("kotlin", "init block"): (*_KT, _KT_INIT),
    ("kotlin", "property getter"): (*_KT, _KT_GETTER),
    ("kotlin", "property setter"): (*_KT, _KT_SETTER),
    ("kotlin", "lambda stored in a property"): (*_KT, _KT_STORED),
    ("kotlin", "lambda at top level"): (*_KT, _KT_TOP),
    ("kotlin", "anonymous function in a property"): (*_KT, _KT_ANONYMOUS),
}

# ---------- the matrix's samples ----------

_GO_BODY = "".join(f"\ta{index} := compute({index}, []int{{1, 2, 3}})\n\t_ = a{index}\n" for index in range(5))
_GO_PLAIN = "func f1() {\n" + _GO_BODY + "}\n\nfunc f2() {\n" + _GO_BODY + "}\n"
_JAVA_BODY = "".join(f"        int a{index} = compute({index}, new int[] {{1, 2, 3}});\n" for index in range(6))
_JAVA_PLAIN = "    void f1() {\n" + _JAVA_BODY + "    }\n    void f2() {\n" + _JAVA_BODY + "    }\n"
_KT_BODY = "".join(f"        val a{index} = compute({index}, listOf(1, 2, 3))\n" for index in range(6))
_KT_PLAIN = "    fun f1() {\n" + _KT_BODY + "    }\n    fun f2() {\n" + _KT_BODY + "    }\n"
_GO_TWO = {"function literal at package level": "var G1 = func() {}\nvar G2 = func() {}\n",
           "function literal in a composite literal at package level": "var T = []func(){func() {}, func() {}}\n"}
_JAVA_TWO = {"static initializer": "    static { init(); }\n    static { init(); }\n",
             "instance initializer": "    { init(); }\n    { init(); }\n",
             "lambda in a field initialiser": "    Runnable g1 = () -> {};\n    Runnable g2 = () -> {};\n",
             "method of an anonymous class in a field initialiser":
                 "    Runnable g1 = new Runnable() { public void run() { } };\n"
                 "    Runnable g2 = new Runnable() { public void run() { } };\n"}
_KT_TWO = {"secondary constructor": "    constructor(a: String) : this() { println(a) }\n"
                                    "    constructor(a: Long) : this() { println(a) }\n",
           "init block": "    init { println(1) }\n    init { println(1) }\n",
           "property getter": "    val g1: Int get() = 1\n    val g2: Int get() = 1\n",
           "property setter": "    var g1: Int = 0\n        set(v) { field = v }\n    var g2: Int = 0\n        set(v) { field = v }\n",
           "lambda stored in a property": "    val g1 = { 1 }\n    val g2 = { 1 }\n",
           "lambda at top level": None, "anonymous function in a property": "    val g1 = fun() = 1\n    val g2 = fun() = 1\n"}

GO_JVM_MATRIX = {
    **{("go", kind): (*_GO, _P + two + _GO_PLAIN) for kind, two in _GO_TWO.items()},
    **{("java", kind): (*_JAVA, "class A {\n" + two + _JAVA_PLAIN + "}\n") for kind, two in _JAVA_TWO.items()},
    **{("kotlin", kind): (*_KT, "class A() {\n" + two + _KT_PLAIN + "}\n") for kind, two in _KT_TWO.items() if two},
    ("kotlin", "lambda at top level"): (*_KT, "val g1 = { 1 }\nval g2 = { 1 }\nclass A {\n" + _KT_PLAIN + "}\n"),
}
