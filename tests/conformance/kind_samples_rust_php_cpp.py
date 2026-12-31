"""The samples of the kinds of Rust, PHP and C++ function that function length does not measure (queue row KN-1),
read from the tree of the parse that measures the file (headrace.ts_kinds): for each row, positive, broken-line and
negative samples, and the matrix's sample (two of the kind with one body beside two plain functions with one body)."""
from typing import Dict, List, Tuple

Rows = Dict[Tuple[str, str], Tuple[dict, str, Dict[str, List[Tuple[str, str]]]]]

_RS = ({"Cargo.toml": "[package]\nname = \"a\"\n"}, "src/lib.rs")
_PHP = ({"composer.json": "{}\n"}, "src/a.php")
_CPP = ({"CMakeLists.txt": ""}, "src/a.cpp")
_O = "<?php\n"


def _rust_item(item: str, other: str) -> Dict[str, List[Tuple[str, str]]]:
    upper = item.upper()
    return {
        "positive": [("one line", f"{item} F: fn(i32) -> i32 = |x| x;\n"),
                     ("in a call", f"{item} L: LazyLock<i32> = LazyLock::new(|| 1);\n")],
        "broken": [("next line", f"{item} L: LazyLock<i32> = LazyLock::new(\n    || 1,\n);\n"),
                   ("comment between", f"{item} L: LazyLock<i32> = LazyLock::new(/* f */ || 1);\n")],
        "negative": [("string", f"{item} S: &str = \"|| 1\";\n"),
                     ("comment", f"// {item} F: fn() -> i32 = || 1;\n{item} X: i32 = 1;\n"),
                     ("identifier", f"{item} CLOSURE_{upper}: i32 = 1;\n"),
                     ("call", "fn f() -> i32 {\n    let g = || 1;\n    g()\n}\n"),
                     ("a bitwise or", f"{item} X: i32 = 1 | 2;\n"),
                     ("the other item", f"{other} F: fn() -> i32 = || 1;\n")],
    }


_RS_STATIC = _rust_item("static", "const")
_RS_CONST = _rust_item("const", "static")
_RS_CONST["positive"].append(("in an impl", "struct S;\nimpl S {\n    const F: fn() -> i32 = || 1;\n}\n"))
_RS_MACRO = {
    "positive": [("braces", "wrap! {\n    fn f() -> i32 {\n        1\n    }\n}\n"),
                 ("parentheses", "wrap!(\n    pub fn f() {}\n);\n")],
    "broken": [("next line", "wrap! {\n    fn f() -> i32\n    {\n        1\n    }\n}\n"),
               ("comment between", "wrap! {\n    fn f() /* f */ {}\n}\n")],
    "negative": [("string", "wrap!(\"fn f() {}\");\n"),
                 ("comment", "// wrap! { fn f() {} }\nconst X: i32 = 1;\n"),
                 ("identifier", "wrap! { fn_count }\n"),
                 ("call", "fn g() {\n    wrap! {\n        fn f() {}\n    }\n}\n"),
                 ("a declaration without a body", "wrap! {\n    fn f();\n}\n"),
                 ("a macro's template", "macro_rules! m {\n    () => {\n        fn f() {}\n    };\n}\n")],
}

_PHP_CLOSURE = {
    "positive": [("assigned", _O + "$f = function ($x) {\n    return $x;\n};\n"),
                 ("static", _O + "$f = static function () {\n};\n"),
                 ("returned", _O + "return function () {\n};\n")],
    "broken": [("next line", _O + "$f = function ($x)\n{\n    return $x;\n};\n"),
               ("comment between", _O + "$f = function ($x) /* f */ {\n    return $x;\n};\n")],
    "negative": [("string", _O + "$s = 'function () {}';\n"),
                 ("comment", _O + "// $f = function () {};\n$x = 1;\n"),
                 ("identifier", _O + "$functionName = 1;\n"),
                 ("call", _O + "function g()\n{\n    return function () {\n    };\n}\n"),
                 ("passed to a call", _O + "run(function () {\n});\n"),
                 ("a method", _O + "class A\n{\n    public function m()\n    {\n    }\n}\n")],
}
_PHP_PASSED = {
    "positive": [("a call", _O + "run(function () {\n});\n"),
                 ("a static call", _O + "Route::get('/', function () {\n});\n")],
    "broken": [("next line", _O + "run(\n    function ()\n    {\n    }\n);\n"),
               ("comment between", _O + "run(/* f */ function () {\n});\n")],
    "negative": [("string", _O + "run('function () {}');\n"),
                 ("comment", _O + "// run(function () {});\n$x = 1;\n"),
                 ("identifier", _O + "run($functionName);\n"),
                 ("call", _O + "function g()\n{\n    run(function () {\n    });\n}\n"),
                 ("assigned", _O + "$f = function () {\n};\n")],
}
_PHP_ARROW = {
    "positive": [("assigned", _O + "$f = fn ($x) => $x;\n"),
                 ("passed to a call", _O + "run(fn () => 1);\n")],
    "broken": [("next line", _O + "$f = fn ($x)\n    => $x;\n"),
               ("comment between", _O + "$f = fn ($x) /* f */ => $x;\n")],
    "negative": [("string", _O + "$s = 'fn () => 1';\n"),
                 ("comment", _O + "// $f = fn () => 1;\n$x = 1;\n"),
                 ("identifier", _O + "$fn = 1;\n"),
                 ("call", _O + "function g()\n{\n    return fn () => 1;\n}\n"),
                 ("an array's arrow", _O + "$a = ['k' => 1];\n")],
}

_CPP_NAMESPACE = {
    "positive": [("one line", "auto f = [](int x) { return x; };\n"),
                 ("in a namespace", "namespace n {\nauto f = [] { return 1; };\n}\n"),
                 ("called", "int v = [] { return 1; }();\n")],
    "broken": [("next line", "auto f = [](int x)\n{\n    return x;\n};\n"),
               ("comment between", "auto f = [](int x) /* f */ { return x; };\n")],
    "negative": [("string", "const char* s = \"[](){}\";\n"),
                 ("comment", "// auto f = [](){};\nint x;\n"),
                 ("identifier", "int lambda = 1;\n"),
                 ("call", "int g() {\n    auto f = [] { return 1; };\n    return f();\n}\n"),
                 ("an array", "int a[2] = {1, 2};\nint b = a[1];\n"),
                 ("an attribute", "[[nodiscard]] int g();\n"),
                 ("a member initialiser", "struct S {\n    int (*f)() = [] { return 1; };\n};\n")],
}
_CPP_MEMBER = {
    "positive": [("one line", "struct S {\n    int (*f)() = [] { return 1; };\n};\n"),
                 ("braces", "struct S {\n    std::function<int()> f{[] { return 1; }};\n};\n")],
    "broken": [("next line", "struct S {\n    int (*f)() = []\n    {\n        return 1;\n    };\n};\n"),
               ("comment between", "struct S {\n    int (*f)() = [] /* f */ { return 1; };\n};\n")],
    "negative": [("string", "struct S {\n    const char* s = \"[] {}\";\n};\n"),
                 ("comment", "struct S {\n    // int (*f)() = [] { return 1; };\n    int x;\n};\n"),
                 ("identifier", "struct S {\n    int lambda = 1;\n};\n"),
                 ("call", "struct S {\n    int m() {\n        auto f = [] { return 1; };\n        return f();\n    }\n};\n"),
                 ("at namespace level", "auto f = [] { return 1; };\n")],
}

RUST_PHP_CPP_SAMPLES: Rows = {
    ("rust", "closure in a static initialiser"): (*_RS, _RS_STATIC),
    ("rust", "closure in a const"): (*_RS, _RS_CONST),
    ("rust", "function in a macro invocation"): (*_RS, _RS_MACRO),
    ("php", "closure at file level"): (*_PHP, _PHP_CLOSURE),
    ("php", "closure passed to a call at file level"): (*_PHP, _PHP_PASSED),
    ("php", "arrow function at file level"): (*_PHP, _PHP_ARROW),
    ("cpp", "lambda at namespace level"): (*_CPP, _CPP_NAMESPACE),
    ("cpp", "lambda in a default member initialiser"): (*_CPP, _CPP_MEMBER),
}

# ---------- the matrix's samples ----------

_RS_BODY = "".join(f"    let a{index} = compute({index}, &[1, 2, 3]);\n" for index in range(6))
_RS_PLAIN = "pub fn f1() {\n" + _RS_BODY + "}\npub fn f2() {\n" + _RS_BODY + "}\n"
_PHP_BODY = "".join(f"    $a{index} = compute({index}, [1, 2, 3]);\n" for index in range(6))
_PHP_PLAIN = "function f1()\n{\n" + _PHP_BODY + "}\nfunction f2()\n{\n" + _PHP_BODY + "}\n"
_CPP_BODY = "".join(f"    int a{index} = compute({index}, 1, 2, 3);\n" for index in range(6))
_CPP_PLAIN = "void f1() {\n" + _CPP_BODY + "}\nvoid f2() {\n" + _CPP_BODY + "}\n"
_RS_TWO = {"closure in a static initialiser": "static G1: fn() -> i32 = || 1;\nstatic G2: fn() -> i32 = || 1;\n",
           "closure in a const": "const G1: fn() -> i32 = || 1;\nconst G2: fn() -> i32 = || 1;\n",
           "function in a macro invocation": "wrap! {\n    fn g1() -> i32 { 1 }\n    fn g2() -> i32 { 1 }\n}\n"}
_PHP_TWO = {"closure at file level": "$g1 = function () { return 1; };\n$g2 = function () { return 1; };\n",
            "closure passed to a call at file level": "run(function () { return 1; });\nrun(function () { return 1; });\n",
            "arrow function at file level": "$g1 = fn () => 1;\n$g2 = fn () => 1;\n"}
_CPP_TWO = {"lambda at namespace level": "auto g1 = [] { return 1; };\nauto g2 = [] { return 1; };\n",
            "lambda in a default member initialiser": "struct S {\n    int (*g1)() = [] { return 1; };\n"
                                                      "    int (*g2)() = [] { return 1; };\n};\n"}

RUST_PHP_CPP_MATRIX = {
    **{("rust", kind): (*_RS, two + _RS_PLAIN) for kind, two in _RS_TWO.items()},
    **{("php", kind): (*_PHP, _O + two + _PHP_PLAIN) for kind, two in _PHP_TWO.items()},
    **{("cpp", kind): (*_CPP, two + _CPP_PLAIN) for kind, two in _CPP_TWO.items()},
}
