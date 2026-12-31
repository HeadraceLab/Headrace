"""Symbol extraction for the seven regex languages and the tree-sitter path (round-4 re-review FB-1…FB-9, FB-12, FB-13).

Each language has a realistic sample with the expected functions, classes and dependencies spelled out:
- the tree-sitter path (when the language package is installed) must give the same results, with node types following each language's real grammar;
- when tree-sitter yields no symbols at all (an empty result), it falls back to regex;
- the regex path first masks comments and strings, then matches each language's declaration and import forms.

Without tree-sitter installed, the tree-sitter cases check "fall back to regex when the parser is unavailable, with results identical to pure regex";
environments in the internal test matrix that have tree-sitter check the results on real syntax trees.
"""
from pathlib import Path

import pytest

from headrace.scanner import ProjectScanner
from headrace.tree_sitter_parser import LANGUAGE_MAP, TSFileResult, TreeSitterParser

from _review4_k4_samples import SAMPLES, TOP_LEVEL_FUNCTIONS, TREE_SITTER_LANGUAGES


def _symbols(entry):
    return entry["functions"], entry["classes"]


def _scan_entry(tmp_path, key, use_tree_sitter):
    filename, language, source, *_ = SAMPLES[key]
    (tmp_path / filename).write_text(source, encoding="utf-8")
    scanner = ProjectScanner(tmp_path, language, gitignore=None)
    scanner._use_tree_sitter = use_tree_sitter and scanner._use_tree_sitter
    result = scanner.scan()
    entry = result["files"][0]
    return entry, result["imports"][filename]


# ---------- FB-12: the tree-sitter path ----------

@pytest.mark.parametrize("key", TREE_SITTER_LANGUAGES)
def test_tree_sitter_extracts_real_declarations(tmp_path, key):
    filename, _, source, functions, classes, imports = SAMPLES[key]
    parser = TreeSitterParser()
    ts_language = LANGUAGE_MAP[filename[filename.rindex("."):]]
    if ts_language not in parser.get_supported_languages():
        # No parser for this language: parse_file returns None, the scanner falls back to regex, and the results match pure regex
        assert parser.parse_file(filename, source) is None
        with_ts = _scan_entry(tmp_path, key, True)
        assert with_ts == _scan_entry(tmp_path, key, False)
        return
    result = parser.parse_file(filename, source)
    assert result is not None
    assert [f["name"] for f in result.functions] == functions
    assert [c["name"] for c in result.classes] == classes
    assert [i["module"] for i in result.imports] == imports
    entry, scanned_imports = _scan_entry(tmp_path, key, True)
    assert _symbols(entry) == (functions, classes)
    assert entry["top_level_functions"] == TOP_LEVEL_FUNCTIONS.get(key, functions)
    assert scanned_imports == imports
    assert all(isinstance(n, int) and n >= 1 for n in entry["function_lines"].values())


class _EmptyTreeSitter:
    """When the grammar does not match, tree-sitter recognizes nothing: an empty result is returned"""

    def is_available(self):
        return True

    def parse_file(self, path, content):
        return TSFileResult(path=path, language="cpp")


def test_cpp_entries_come_from_the_recognizer_whatever_tree_sitter_gives(tmp_path):
    # Since the C++ milestone no language takes its symbols from tree-sitter (the generic branch is gone): an empty
    # tree-sitter result changes nothing
    (tmp_path / "lib.cpp").write_text("#include \"io.h\"\nclass S {\npublic:\n    void run();\n};\n", encoding="utf-8")
    scanner = ProjectScanner(tmp_path, "cpp", gitignore=None)
    scanner._ts_parser, scanner._use_tree_sitter = _EmptyTreeSitter(), True
    entry = scanner.scan()["files"][0]
    assert entry["functions"] == ["run"] and entry["classes"] == ["S"]
    assert scanner.scan()["imports"]["lib.cpp"] == ["local:io.h"]


def test_header_files_use_the_cpp_grammar():
    """.h and .cpp both belong to a C++ project: they use the same tree-sitter language (the optional dependency installs only tree-sitter-cpp)"""
    assert LANGUAGE_MAP[".h"] == LANGUAGE_MAP[".hpp"] == LANGUAGE_MAP[".cpp"] == "cpp"
    parser = TreeSitterParser()
    if "cpp" in parser.get_supported_languages():
        header = parser.parse_file("box.h", "#include <vector>\nclass Box {\npublic:\n    int size() const;\n};\n")
        assert header is not None
        assert [c["name"] for c in header.classes] == ["Box"]
        # Since the C++ milestone tree-sitter measures function definitions only (a prototype has no record, R1) and
        # extracts no include (cpp_symbols records them)
        assert header.functions == [] and header.imports == []


# ---------- FB-1…FB-9: the regex path ----------

def _regex(language, code):
    """(functions, classes, imports), without tree-sitter"""
    scanner = ProjectScanner(Path("."), language, gitignore=None)
    scanner._use_tree_sitter = False
    return scanner._parse_by_language(code)


@pytest.mark.parametrize("key", sorted(SAMPLES))
def test_regex_parser_matches_sample(tmp_path, key):
    _, _, _, functions, classes, imports = SAMPLES[key]
    entry, scanned_imports = _scan_entry(tmp_path, key, False)
    assert _symbols(entry) == (functions, classes)
    assert entry["top_level_functions"] == TOP_LEVEL_FUNCTIONS.get(key, functions)
    assert scanned_imports == imports


@pytest.mark.parametrize("key", TREE_SITTER_LANGUAGES)
def test_tree_sitter_and_regex_agree_on_samples(tmp_path, key):
    """For the same file, functions, classes and dependencies are the same with or without tree-sitter (line information aside)"""
    with_ts, ts_imports = _scan_entry(tmp_path, key, True)
    plain, plain_imports = _scan_entry(tmp_path, key, False)
    assert _symbols(with_ts) == _symbols(plain) and ts_imports == plain_imports


# FB-1: look-alike text in comments, doc comments and strings does not count
HOMOGRAPHS = [
    ("rust", "/// fn documented_only()\n/* struct InBlock /* nested */ fn in_nested() */\n"
             "const S: &str = \"struct StrStruct\";\nlet r = r#\"fn raw() \"quoted\" struct Raw\"#;\nfn real() {}\n",
     ["real"]),
    ("go", "// func CommentFunc()\nvar s = \"type StrType struct\"\nvar r = `func Raw() type Raw struct`\nfunc real() {}\n",
     ["real"]),
    ("java", "/** public void javadocMethod() {} */\nString s = \"class StringClass\";\n"
             "String t = \"\"\"\n    class TextBlock { void block() {} }\n    \"\"\";\npublic void real() {}\n",
     ["real"]),
    ("swift", "/// func docFunc()\nlet s = \"class StringClass\"\nlet m = \"\"\"\nfunc multi() class Multi\n\"\"\"\n"
              "let r = #\"func raw() \"x\" class Raw\"#\nfunc real() {}\n",
     ["real"]),
    ("kotlin", "/** fun docFun() */\nval s = \"class StringClass\"\nval r = \"\"\"class Raw fun raw()\"\"\"\nfun real() {}\n",
     ["real"]),
    ("csharp", "/// public void DocMethod() {}\nstring s = \"class StringClass\";\n"
               "string v = @\"class Verbatim \"\" void Fake() {}\";\npublic void Real() {}\n",
     ["Real"]),
    ("cpp", "// void commentFunc();\nconst char* s = \"class StringClass\";\n"
            "const char* r = R\"x(class Raw { void raw(); })x\";\nchar c = '{';\nvoid real();\n",
     ["real"]),
    ("php", "<?php\n// function commentFunc() {}\n# class HashComment {}\n$s = \"class StringClass\";\n"
            "$h = <<<EOT\nclass Heredoc {}\nfunction heredoc() {}\nEOT;\n$n = <<<'NOW'\ninterface Nowdoc {}\nNOW;\n"
            "function real() {}\n",
     ["real"]),
]


@pytest.mark.parametrize("language,code,functions", HOMOGRAPHS, ids=[c[0] for c in HOMOGRAPHS])
def test_comments_and_strings_are_not_symbols(language, code, functions):
    found_functions, classes, imports = _regex(language, code)
    assert found_functions == functions
    assert classes == []
    assert imports == []


# FB-2…FB-9: common declaration and import forms of each language. (language, source, expected functions, classes, imports); None means not checked
CASES = [
    # FB-2 Java
    ("java", "class K {\n    public final void a() {}\n    public synchronized void b() {}\n    public abstract void c();\n"
             "    public String[] d() { return null; }\n    public <T> T e(T t) { return t; }\n"
             "    public List<Map<String, Integer>> f() { return null; }\n    static native void g();\n}\n",
     ["a", "b", "c", "d", "e", "f", "g"], ["K"], []),
    ("java", "import static java.util.Collections.emptyList;\nimport java.util.*;\n",
     [], [], ["java.util.Collections.emptyList", "java.util.*"]),
    ("java", "enum Planet {\n    EARTH(1.0), MARS(2.0);\n    private final double m;\n"
             "    Planet(double m) { this.m = m; }\n    double mass() { return m; }\n}\n",
     ["Planet", "mass"], ["Planet"], []),
    ("java", "public @interface Audit {\n    String value() default \"\";\n}\n"
             "public sealed interface Shape permits Circle {}\n",
     ["value"], ["Audit", "Shape"], []),
    # FB-3 C#
    ("csharp", "class K {\n    public async Task A() {}\n    public async Task<int> B() { return 1; }\n"
               "    public int[] C() { return null; }\n    public string? D() { return null; }\n"
               "    public T E<T>() { return default; }\n    public List<Dictionary<string, int>> F() { return null; }\n"
               "    public unsafe void G() {}\n    public new void H() {}\n    public extern void I();\n}\n",
     ["A", "B", "C", "D", "E", "F", "G", "H", "I"], ["K"], []),
    ("csharp", "using static System.Math;\nusing SB = System.Text.StringBuilder;\n"
               "class K {\n    void M() { using (var s = new X()) {} using var d = new Y(); }\n}\n",
     ["M"], ["K"], ["static:System.Math", "System.Text.StringBuilder"]),
    ("csharp", "public struct V {}\npublic record R(string N);\npublic enum E { A }\npublic readonly record struct P(int X);\n",
     [], ["V", "R", "E", "P"], []),
    # An operator is a function, a delegate a type (csharp_symbols)
    ("csharp", "namespace N {\n    public class K {\n        public int Count { get; set; } = Compute();\n"
               "        public int this[int i] => i;\n        public event EventHandler Changed;\n"
               "        public delegate void Handler(int x);\n        public static K operator +(K a, K b) => a;\n"
               "        static K() {}\n    }\n}\n",
     ["operator+", "K"], ["K", "Handler"], []),
    # FB-4 Go
    ("go", 'package m\nimport alias "github.com/pkg/errors"\nimport _ "embed"\nimport (\n\t"fmt" // (see docs)\n'
           '\t"os"\n\tlog "log"\n\t. "math"\n)\n',
     [], [], ["github.com/pkg/errors", "embed", "fmt", "os", "log", "math"]),
    ("go", "package m\ntype (\n\tA struct{}\n\tB interface{}\n\tC int\n)\ntype G[T any] struct{}\ntype Alias = int\n"
           "func (g *G[T]) Get() T { var z T; return z }\nfunc Map[K comparable, V any](m map[K]V) {}\n"
           "var f = func(x int) int { return x }\n",
     ["Get", "Map"], ["A", "B", "G"], []),
    # FB-5 Rust
    ("rust", "use std::collections::{HashMap, HashSet};\nuse std::{fs, io};\nuse super::*;\npub trait Runner {}\n",
     [], ["Runner"], ["std::collections::HashMap", "std::collections::HashSet", "std::fs", "std::io", "super::*"]),
    ("rust", "pub use a::{b::{c, d}, e as f, self};\nuse ::std::fmt;\npub(crate) union U { x: u32 }\n"
             "pub(crate) fn scoped() {}\nasync fn later() {}\nlet set = a.union(&b);\n",
     ["scoped", "later"], ["U"], ["a::b::c", "a::b::d", "a::e", "a", "::std::fmt"]),
    # FB-6 Swift
    ("swift", "class A {\n    class func make() {}\n    class var shared: A { A() }\n}\n", ["make"], ["A"], []),
    ("swift", "import class UIKit.UIView\nimport struct Swift.Int\nimport func Darwin.sqrt\n",
     [], [], ["class:UIKit.UIView", "struct:Swift.Int", "func:Darwin.sqrt"]),
    ("swift", "struct Point {}\nenum Dir {}\nactor Counter {}\nfinal class Box<T> {}\nindirect enum Tree {}\n",
     [], ["Point", "Dir", "Counter", "Box", "Tree"], []),
    # FB-7 Kotlin
    ("kotlin", "fun interface Callback { fun call() }\n", ["call"], ["Callback"], []),
    ("kotlin", "fun String.ext() {}\nfun <T> List<T>.gen() {}\nprivate inline fun <reified R> rf(): R? = null\n"
               "fun <T : Comparable<T>> Map<String, List<T>>.deep() {}\n",
     ["ext", "gen", "rf", "deep"], [], []),
    ("kotlin", "object Singleton { fun f() {} }\ncompanion object Factory {}\nval anon = object : Runnable {}\n",
     ["f"], ["Singleton", "Factory"], []),
    ("kotlin", "import kotlinx.coroutines.flow.*\nimport a.b.C as D\n", [], [], ["kotlinx.coroutines.flow.*", "a.b.C"]),
    # FB-8 C++
    ("cpp", "class RateEstimator {\npublic:\n    RateEstimator();\n    ~RateEstimator();\n    std::vector<int> a();\n"
            "    const char* b();\n    long long c();\n    size_t d();\n    template <typename T> T e(T t);\n"
            "    void real();\n    unsigned int* f(int n) const;\n};\n",
     ["RateEstimator", "RateEstimator", "a", "b", "c", "d", "e", "real", "f"], ["RateEstimator"], []),
    ("cpp", "template <class T> class Box {};\nclass Fwd;\nstruct Holder { friend class Other; };\n",
     [], ["Box", "Holder"], []),
    ("cpp", '#  include <a.h>\n#include"b.h"\n#include <c.h>\n', [], [], ["a.h", "b.h", "c.h"]),
    ("cpp", "#define MAX(a, b) ((a) > (b) ? (a) : (b))\nvoid (*fp)(int);\ntypedef void (*Callback)(int);\n"
            "extern \"C\" {\n    void c_api(void);\n}\ntypedef struct Node { int v; } Node_t;\nstruct P { int x; } p;\n"
            "RateEstimator::RateEstimator(int x) : rate_(x) {}\nRateEstimator::~RateEstimator() {}\n"
            "int compute(int x) {\n    if (x) { helper(x); }\n    return call(x);\n}\n",
     ["c_api", "RateEstimator", "RateEstimator", "compute"], ["Node", "P"], []),
    # FB-9 PHP
    ("php", "<?php\nuse function App\\Helpers\\format;\nuse const App\\Helpers\\VERSION;\n",
     [], [], ["function:App\\Helpers\\format", "const:App\\Helpers\\VERSION"]),
    ("php", "<?php\nuse App\\Models\\{User, Order};\nuse A\\B, C\\D;\nuse \\E\\F;\n",
     [], [], ["App\\Models\\User", "App\\Models\\Order", "A\\B", "C\\D", "E\\F"]),
    ("php", "<?php\n$x = new class extends Base { public function m() {} };\n$k = Foo::class;\n", ["m"], [], []),
    ("php", "<?php\ntrait T {}\nenum Suit: string { case H = 'h'; }\n", [], ["T", "Suit"], []),
    ("php", "<?php\nrequire 'a.php';\nrequire_once(\"b/c.php\");\ninclude_once 'd.php';\ninclude $dynamic;\n"
            "require __DIR__ . '/e.php';\n",
     [], [], ["./a.php", "./b/c.php", "./d.php", "./e.php"]),
    ("php", "<p>class Fake function fake()</p>\n<?php function real() {} ?>\n<p>interface Nope {}</p>\n"
            "<?php // a single-line comment ends at ?>, then HTML: class Html function html() {}\n<?php function other() {}\n",
     ["real", "other"], [], []),
    # A trait use is no import (php_symbols)
    ("php", "<?php\nclass K {\n    use A, B {\n        A::hello insteadof B;\n    }\n}\n", [], ["K"], []),
]


@pytest.mark.parametrize("language,code,functions,classes,imports", CASES,
                         ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)])
def test_regex_declarations_and_imports(language, code, functions, classes, imports):
    found_functions, found_classes, found_imports = _regex(language, code)
    assert found_functions == functions
    assert found_classes == classes
    assert found_imports == imports


def test_regex_parsers_are_linear_on_large_inputs():
    """Pathological input (many unclosed parentheses, angle brackets and quotes) is still fast"""
    import time
    nasty = "class A {\n" + "void f(" * 3000 + "\n" + "<" * 5000 + "\n" + "'\"" * 3000 + "\n}\n"
    long_head = "A<B> " * 10000 + "f();\n"  # a very long declaration head: the name is only searched for at the end
    started = time.perf_counter()
    for language in ("rust", "go", "java", "swift", "kotlin", "csharp", "cpp", "php"):
        _regex(language, nasty)
        _regex(language, "fn x() {}\n" * 2000)
        _regex(language, long_head)
    # Statements without a terminator (a use without a semicolon, an unclosed group, a very long extension-function receiver)
    unterminated = {
        "kotlin": ["fun a." * 8000, "fun <" * 8000, "fun " * 8000],
        "rust": ["use a::" * 8000, "use a::" * 8000 + ";"],
        "php": ["<?php\n" + "use a\\" * 8000, "<?php\n" + "use a\\{" * 8000, "<?php\n" + "use a\\" * 8000 + ";"],
        "go": ["import (" * 8000, "type (" * 8000, "func (" * 8000, "type a[" * 8000],
        "java": ["import a." * 8000],
    }
    for language, codes in unterminated.items():
        for code in codes:
            _regex(language, code)
    assert time.perf_counter() - started < 3


_FUZZ_TOKENS = ["fn", "func", "fun", "function", "class", "struct", "enum", "trait", "interface", "object", "record",
                "use", "import", "using", "#include", "require", "namespace", "template", "<", ">", "(", ")", "{", "}",
                "[", "]", ";", ",", "::", "=", "=>", "~", "*", "&", "?", "@", "$", "#", "\\", "'", '"', '"""', "`",
                "/*", "*/", "//", "\n", " ", 'r#"', 'R"x(', ')x"', '@"', "<<<EOT\n", "EOT;", "<?php", "?>", "Foo",
                "1'000", "'a'", "static", "void", "operator", "friend", "typedef", 'extern "C"', "#define X(a) {",
                "\\\n", "#[", '#"', '"#']


def test_masking_keeps_offsets_and_parsers_never_raise():
    """Source assembled from random tokens: masking keeps the length and newline positions, and no language's parser raises"""
    import random
    from headrace.scanner import mask_source
    rng = random.Random(20261021)
    languages = ["rust", "go", "java", "swift", "kotlin", "csharp", "cpp", "php"]
    for round_number in range(1600):
        code = "".join(rng.choice(_FUZZ_TOKENS) + rng.choice(["", " "]) for _ in range(rng.randint(0, 50)))
        language = languages[round_number % len(languages)]
        masked = mask_source(code, language)
        assert len(masked) == len(code)
        assert [i for i, ch in enumerate(masked) if ch == "\n"] == [i for i, ch in enumerate(code) if ch == "\n"]
        functions, classes, imports = _regex(language, code)
        assert all(isinstance(name, str) and name for name in functions + classes + imports)


# Closing delimiters of literals: code after the end on the same line is recognized as usual
CLOSINGS = [
    ("csharp", 'class K {\n    string s = """"\n    class Fake { """ }\n    """"; public void Real() {}\n}\n', ["Real"], ["K"]),
    ("csharp", 'class K {\n    string s = $"""\n    {x} class Fake\n    """; public void Real() {}\n}\n', ["Real"], ["K"]),
    ("kotlin", 'val s = """quoted at the end: x""""; fun real() {}\n', ["real"], []),
    ("java", 'class K {\n    String s = """\n        class Fake \\""" inner\n        """; void real() {}\n}\n', ["real"], ["K"]),
    ("swift", 'let s = #"""\nclass Fake "quoted"\n"""#; func real() {}\n', ["real"], []),
    ("rust", 'let s = r##"fn fake() "# still inside"##; fn real() {}\n', ["real"], []),
    ("cpp", 'const char* s = R"sep(class Fake { )" still inside })sep"; void real();\n', ["real"], []),
]


@pytest.mark.parametrize("language,code,functions,classes", CLOSINGS, ids=[c[0] for c in CLOSINGS])
def test_code_after_a_literal_on_the_same_line_is_seen(language, code, functions, classes):
    found_functions, found_classes, _ = _regex(language, code)
    assert found_functions == functions
    assert found_classes == classes
