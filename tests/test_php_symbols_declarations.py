"""The PHP symbol recognizer (headrace.php_symbols): types and constants, imports, namespaces, suppressions,
duplicate detection and generated files (split out of tests/test_php_symbols.py, whose docstring describes the
recognizer)."""
import pytest

from headrace import php_symbols as ps
from headrace.php_symbols import php_symbols

from test_php_symbols import names


# ---------- types and constants ----------

def test_types_of_every_kind_with_their_modifiers():
    code = ("<?php\nnamespace N;\nabstract class A {}\nfinal readonly class B {}\ninterface I {}\ntrait T {}\n"
            "enum E: int implements I { case X = 1; }\nenum Plain { case Y; }\n$x = new class {};\n"
            "$y = new readonly class() {};\n$z = Foo::class;\n$w = $obj->class;\nfunction f() { class Local {} }\n")
    types = php_symbols(code).types
    assert [(t.name, t.kind, t.modifiers) for t in types] == [
        ("A", "class", ("abstract",)), ("B", "class", ("final", "readonly")), ("I", "interface", ()),
        ("T", "trait", ()), ("E", "enum", ()), ("Plain", "enum", ()), ("Local", "class", ())]
    assert [t.line for t in types[:2]] == [3, 4]
    assert {t.namespace for t in types} == {"N"}
    assert [t.container for t in types] == ["", "", "", "", "", "", "function"]


def test_constants():
    code = ("<?php\nnamespace App;\nconst LIMIT = 10, OTHER = [1, 2];\ndefine('GLOBAL_NAME', 1);\n"
            "define(\"App\\\\QUALIFIED\", 2);\ndefine($dynamic, 3);\ndefine(\"A$b\", 4);\n"
            "class C {\n    const PLAIN = 1;\n    final public const string TYPED = 'x', SECOND = 2;\n"
            "    private const ARR = ['a' => 1, 'b' => 2];\n    public function f() { define('IN_FUNCTION', 1); }\n}\n"
            "interface I { const ON_INTERFACE = 1; }\nenum E { const ON_ENUM = 1; case Hearts; }\n"
            "$x = new class { const ANON = 1; };\n")
    constants = php_symbols(code).constants
    assert [(c.name, c.kind, c.container, c.owner, c.namespace) for c in constants] == [
        ("LIMIT", "const", "", "", "App"), ("OTHER", "const", "", "", "App"),
        ("GLOBAL_NAME", "define", "", "", ""), ("QUALIFIED", "define", "", "", "App"),
        ("PLAIN", "const", "class", "C", "App"), ("TYPED", "const", "class", "C", "App"),
        ("SECOND", "const", "class", "C", "App"), ("ARR", "const", "class", "C", "App"),
        ("ON_INTERFACE", "const", "interface", "I", "App"), ("ON_ENUM", "const", "enum", "E", "App"),
        ("Hearts", "case", "enum", "E", "App"), ("ANON", "const", "anonymous", "", "App")]
    assert constants[5].modifiers == ("final", "public")
    assert [c.line for c in constants[:4]] == [3, 3, 4, 5]


def test_enum_cases_are_their_own_kind():
    """An enum case is recorded with the kind case (a pure and a backed case, with attributes and on lines of their
    own), in the enum that declares it; a switch label (in an enum's method too, and one ended by ; as PHP allows) and
    a case in a class body are none"""
    code = ("<?php\nnamespace App;\nenum Suit: string {\n    case Hearts = 'H';\n    #[Deprecated]\n    case\n"
            "        Spades = 'S';\n    case lower_case;\n    const Wild = self::Spades;\n"
            "    public function color(): string {\n        switch ($this) { case self::Hearts: return 'Red'; }\n"
            "        return 'Black';\n    }\n}\nfunction f($x) { switch ($x) { case 1: break; case FOO; break; } }\n"
            "class C { const A = 1; case Stray; }\n")
    symbols = php_symbols(code)
    assert [(c.name, c.line, c.kind, c.container, c.owner, c.namespace, c.modifiers) for c in symbols.constants] == [
        ("Hearts", 4, "case", "enum", "Suit", "App", ()), ("Spades", 7, "case", "enum", "Suit", "App", ()),
        ("lower_case", 8, "case", "enum", "Suit", "App", ()), ("Wild", 9, "const", "enum", "Suit", "App", ()),
        ("A", 16, "const", "class", "C", "App", ())]
    assert [f.name for f in symbols.functions] == ["color", "f"]
    assert ps.php_constant_entry(symbols.constants[0]) == "Suit::Hearts"


def test_a_phpcs_ignore_covers_an_enum_case():
    code = "<?php\nenum E {\n    case bad_one; // phpcs:ignore\n    case bad_two;\n}\n"
    assert [(c.name, c.allowed) for c in php_symbols(code).constants] == [("bad_one", True), ("bad_two", False)]

@pytest.mark.parametrize("code, names", [
    # The name is recorded only when one string literal is the whole first argument
    ("<?php\ndefine('A' . 'B', 1); define('OK', 2);\n", ["OK"]),
    ("<?php\ndefine('A'.'B',1);\n", []),
    ("<?php\ndefine('A' . $x, 1);\n", []),
    ("<?php\ndefine(CONST_NAME, 1);\n", []),
    ("<?php\ndefine( 'C' /* the name */ , 1);\ndefine(\"D\"\n    , 2);\n", ["C", "D"]),
])
def test_a_define_records_a_literal_name_followed_by_a_comma(code, names):
    assert [c.name for c in php_symbols(code).constants] == names


# ---------- imports ----------

@pytest.mark.parametrize("statement, recorded", [
    ("use App\\Models\\User;", [("App\\Models\\User", "class", None)]),
    ("use \\App\\Models\\User;", [("App\\Models\\User", "class", None)]),
    ("use App\\Models\\User as Account, Psr\\Log\\LoggerInterface;",
     [("App\\Models\\User", "class", "Account"), ("Psr\\Log\\LoggerInterface", "class", None)]),
    ("use App\\Models\\{User, Post as Article, Sub\\Comment};",
     [("App\\Models\\User", "class", None), ("App\\Models\\Post", "class", "Article"),
      ("App\\Models\\Sub\\Comment", "class", None)]),
    ("use function App\\Support\\helper;", [("function:App\\Support\\helper", "function", None)]),
    ("use function App\\Support\\{a, b as c};",
     [("function:App\\Support\\a", "function", None), ("function:App\\Support\\b", "function", "c")]),
    ("use const App\\LIMIT;", [("const:App\\LIMIT", "const", None)]),
    ("use App\\{Models\\User, function helpers\\format, const config\\DEBUG};",
     [("App\\Models\\User", "class", None), ("function:App\\helpers\\format", "function", None),
      ("const:App\\config\\DEBUG", "const", None)]),
    ("use App\\Upper AS Alias;", [("App\\Upper", "class", "Alias")]),
])
def test_use_imports(statement, recorded):
    imports = php_symbols("<?php\n" + statement + "\n").imports
    assert [(i.path, i.kind, i.alias) for i in imports] == recorded
    assert {i.line for i in imports} == {2}


def test_trait_uses_and_closure_uses_are_no_imports():
    code = ("<?php\nuse App\\Real;\nclass A {\n    use Greets, Logs { Greets::hi insteadof Logs; }\n    use Other;\n"
            "    public function f() { $g = function () use ($x) { return $x; }; }\n}\n"
            "$h = function () use ($y) {};\ntrait T { use Inner; }\n")
    assert [i.path for i in php_symbols(code).imports] == ["App\\Real"]


def test_commented_quoted_and_heredoc_imports_are_no_imports():
    code = "<?php\n// use Fake\\One;\n$a = 'use Fake\\Two;';\n$b = <<<EOT\nuse Fake\\Three;\nEOT;\n/* use Fake\\Four; */\n"
    assert php_symbols(code).imports == []


def test_an_unterminated_use_records_nothing():
    assert php_symbols("<?php\nuse App\\{A, B\n").imports == []


def test_imports_carry_their_namespace():
    code = "<?php\nnamespace A;\nuse X\\One;\nnamespace B;\nuse X\\Two;\n"
    assert [(i.path, i.namespace) for i in php_symbols(code).imports] == [("X\\One", "A"), ("X\\Two", "B")]


@pytest.mark.parametrize("statement, path", [
    ("require 'lib/util.php';", "./lib/util.php"),
    ("require_once './a.php';", "./a.php"),
    ("include('../b.php');", "../b.php"),
    ("include_once \"c.php\";", "./c.php"),
    ("require __DIR__ . '/d.php';", "./d.php"),
    ("require_once __DIR__ . '/../bootstrap.php';", "../bootstrap.php"),
    ("require_once(__DIR__.'/sub/e.php');", "./sub/e.php"),
    ("require dirname(__FILE__) . '/f.php';", "./f.php"),
    ("require dirname(__DIR__) . '/vendor/autoload.php';", "../vendor/autoload.php"),
    ("require dirname(__DIR__, 2) . '/g.php';", "../../g.php"),
    ("require dirname(__FILE__, 2) . '/h.php';", "../h.php"),
    ("require 'lib/../i.php';", "./i.php"),
    # Backslash separators, read as /; a single-quoted literal unescapes \\ and \' as PHP does
    ("require 'lib\\y.php';", "./lib/y.php"),
    ("require 'lib\\\\z.php';", "./lib/z.php"),
    ("require \"lib\\\\w.php\";", "./lib/w.php"),
    ("require __DIR__ . '\\lib\\x.php';", "./lib/x.php"),
    ("require dirname(__DIR__) . '\\\\up\\\\v.php';", "../up/v.php"),
    ("require 'it\\'s.php';", "./it's.php"),
])
def test_includes_are_recorded_relative_to_the_file(statement, path):
    imports = php_symbols("<?php\n" + statement + "\n").imports
    assert [(i.path, i.kind) for i in imports] == [(path, "include")]


@pytest.mark.parametrize("statement", [
    "require $path;", "require \"$dir/x.php\";", "require __DIR__ . $name;", "require __DIR__ . '/x' . $ext;",
    "require '/etc/abs.php';", "require 'phar://x.phar/a.php';", "require __DIR__ . 'nosep.php';",
    "$this->require('x.php');", "Loader::include('x.php');",
    # Absolute Windows paths: a drive letter or a UNC share
    "require 'c:\\abs\\x.php';", "require 'C:\\x.php';", "require 'e:/abs/p.php';", "require \"d:\\\\abs\\\\q.php\";",
    "require '\\\\server\\share\\u.php';", "require '\\\\\\server\\share\\u.php';", "require '\\rooted.php';",
])
def test_non_literal_and_absolute_includes_are_dropped(statement):
    assert php_symbols("<?php\n" + statement + "\n").imports == []


def test_uses_and_includes_in_source_order():
    code = "<?php\nrequire __DIR__ . '/a.php';\nuse App\\B;\nfunction f() { require 'c.php'; }\n"
    assert [i.path for i in php_symbols(code).imports] == ["./a.php", "App\\B", "./c.php"]


# ---------- namespaces ----------

def test_namespaces_plain_and_braced():
    code = ("<?php\nnamespace App\\First {\n    function a() {}\n    class A {}\n}\nnamespace App\\Second {\n"
            "    use X\\Y;\n    function b() {}\n}\nnamespace {\n    function c() {}\n}\n")
    symbols = php_symbols(code)
    assert symbols.namespace == "App\\First"
    assert [(n.name, n.line, n.braced) for n in symbols.namespaces] == [
        ("App\\First", 2, True), ("App\\Second", 6, True), ("", 10, True)]
    assert [(f.name, f.namespace) for f in symbols.functions] == [("a", "App\\First"), ("b", "App\\Second"), ("c", "")]
    assert [(f.name, f.top_level) for f in symbols.functions] == [("a", True), ("b", True), ("c", True)]
    assert [(i.path, i.namespace) for i in symbols.imports] == [("X\\Y", "App\\Second")]


def test_a_file_without_a_namespace_is_in_the_global_namespace():
    symbols = php_symbols("<?php\nfunction f() {}\n$x = namespace\\g();\n")
    assert symbols.namespace == "" and symbols.namespaces == [] and [f.namespace for f in symbols.functions] == [""]


def test_a_template_without_an_open_tag_declares_nothing():
    symbols = php_symbols("<?php if (false): ?>\n<p>function f() {}</p>\n")
    assert symbols.functions == [] and symbols.types == []
    symbols = php_symbols("<p>class NoTag {}</p>\nfunction g() {}\n")
    assert symbols.functions == [] and symbols.types == [] and symbols.imports == []


def test_items_after_a_close_and_open_tag_are_found():
    code = "<?php function a() {} ?>\n<p>html</p>\n<?php function b() {}\nclass C {} ?>\n"
    symbols = php_symbols(code)
    assert names(symbols.functions) == ["a", "b"] and names(symbols.types) == ["C"]


def test_a_lone_cr_keeps_the_line_numbers():
    code = "<?php\rnamespace A;\r\rfunction f() {}\r"
    assert [f.line for f in php_symbols(code).functions] == [4]


def test_a_file_opened_by_the_bare_short_open_tag_has_its_symbols():
    symbols = php_symbols("<p>class Html {}</p>\n<? function f() {}\nclass Real {}\n")
    assert names(symbols.functions) == ["f"] and names(symbols.types) == ["Real"]
    assert php_symbols("<?xml version='1.0'?>\nfunction fake() {}\n").functions == []


def test_nothing_after_a_halt_compiler_call_is_a_symbol():
    symbols = php_symbols("<?php\nnamespace App;\nfunction before() {}\n__halt_compiler();\x00\x01function after_halt() {}"
                          " class Junk {} const NOPE = 1; use Foo\\Bar; require 'x.php';\n")
    assert names(symbols.functions) == ["before"]
    assert symbols.types == [] and symbols.constants == [] and symbols.imports == []


def test_a_leading_byte_order_mark_hides_nothing():
    assert names(php_symbols("﻿<?php\nfunction f() {}\n").functions) == ["f"]


# ---------- suppressions ----------

def test_phpcs_ignore_on_the_line_or_the_line_above():
    code = ("<?php\nclass bad_one {} // phpcs:ignore\n// phpcs:ignore Squiz.Classes.ValidClassName\n"
            "class bad_two {}\n// phpcs:ignore\n\nclass bad_three {}\n"
            "/** @codingStandardsIgnoreLine */\nclass bad_four {}\n")
    assert [(t.name, t.allowed) for t in php_symbols(code).types] == [
        ("bad_one", True), ("bad_two", True), ("bad_three", False), ("bad_four", True)]


def test_phpcs_disable_and_enable_ranges():
    code = ("<?php\nclass A {}\n// phpcs:disable Generic.NamingConventions\nclass B {}\nfunction c() {}\n"
            "// phpcs:enable\nclass D {}\n// @codingStandardsIgnoreStart\nconst E = 1;\n// @codingStandardsIgnoreEnd\n"
            "class F {}\n/* phpcs:disable */\nclass G {}\n")
    symbols = php_symbols(code)
    allowed = {r.name: r.allowed for r in symbols.types + symbols.functions + symbols.constants}
    assert allowed == {"A": False, "B": True, "c": True, "D": False, "E": True, "F": False, "G": True}
    assert symbols.file_allowed is False


def test_phpcs_ignore_file():
    for marker in ("// phpcs:ignoreFile", "// @codingStandardsIgnoreFile"):
        symbols = php_symbols("<?php\n" + marker + "\nclass bad_name {}\n\n\n\nclass other_bad {}\n")
        assert symbols.file_allowed is True, marker


def test_suppressions_in_strings_are_no_suppressions():
    symbols = php_symbols("<?php\n$a = '// phpcs:disable';\nclass bad_name {}\n")
    assert [t.allowed for t in symbols.types] == [False]


def test_suppressions_are_read_when_the_masked_source_is_passed():
    from headrace.source_masking import mask_source
    code = "<?php\nclass Plain {}\n// phpcs:ignore\nclass bad_name {}\n/** @test */\n"
    code += "class T { /** @test */\n public function adds() {} }\n"
    symbols = php_symbols(code, mask_source(code, "php"))
    assert [t.allowed for t in symbols.types] == [False, True, False]
    assert [f.test for f in symbols.functions] == [True]


# ---------- duplicate detection and generated files ----------

def test_takes_part_in_duplicates():
    code = ("<?php\nnamespace App;\nfunction free() {}\nif (!function_exists('helper')) { function helper() {} }\n"
            "class Model { public function method() {} }\ninterface Contract {}\nfunction outer() { function inner() {} "
            "class Local {} }\n$x = new class {};\n")
    symbols = php_symbols(code)
    taking = [r.name for r in symbols.functions + symbols.types if ps.takes_part_in_duplicates(r, "src/Model.php")]
    assert taking == ["free", "outer", "Model", "Contract"]
    for path in ("tests/ModelTest.php", "src/Tests/Model.php", "src/ModelTest.php", "spec/a.php", "a.test.php"):
        assert not any(ps.takes_part_in_duplicates(r, path) for r in symbols.functions + symbols.types), path
    assert all(not ps.takes_part_in_duplicates(c, "src/a.php") for c in symbols.constants)


@pytest.mark.parametrize("path, expected", [
    ("tests/Unit/UserTest.php", True), ("test/a.php", True), ("src/Tests/a.php", True), ("src/Test/a.php", True),
    ("spec/a.php", True), ("app/__tests__/a.php", True), ("src/UserTest.php", True), ("src/user.test.php", True),
    ("src/User.php", False), ("src/Testing/a.php", False), ("testdata/a.php", False), ("TESTS/a.php", False),
    ("src/Contest.php", False), ("src/tests.php", False),
])
def test_php_test_paths(path, expected):
    parts = path.split("/")
    assert ps.is_php_test_path(parts[:-1], parts[-1]) is expected


@pytest.mark.parametrize("code, expected", [
    ("<?php\n// @generated by protoc\nclass A {}\n", True),
    ("<?php\n/**\n * DO NOT EDIT! Generated by Doctrine.\n */\nclass A {}\n", True),
    ("<?php\n# This file is auto-generated.\n", True),
    ("<?php\n/* Auto-Generated */\n", True),
    ("<?php\n$a = '@generated';\nclass A {}\n", False),
    ("<?php\nclass A {}\n" + "\n" * 25 + "// @generated\n", False),
    ("<?php\nclass A {}\n", False),
    ("<p>@generated</p>\n", False),
])
def test_generated_markers(code, expected):
    assert ps.is_generated_php(code) is expected
