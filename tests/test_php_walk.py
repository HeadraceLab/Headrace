"""The statement walker of the PHP recognizer (php_walk.py) as a class (self-compliance design C-recognizers, the cut
of php_symbols): the driver run reads the braces, the semicolons, if and endif, and hands every other token of _WALK to
its reader in _READERS; each reader records what its token declares and moves the walk on. Each docstring names the
planted change its test fails on."""
import re

import pytest

from headrace.php_symbols import php_symbols
from headrace.php_syntax import php_lower
from headrace.php_walk import _READERS, _WALK, _Walk
from headrace.source_masking import mask_source

# Each reader's early exits and its usual path: a keyword that declares nothing, a block or statement that never
# ends, and the declaration itself
READER_INPUTS = [
    "<?php #[", "<?php #[Test] function f() {}", "<?php namespace", "<?php namespace A;", "<?php namespace A { }",
    "<?php use", "<?php use A\\B;", "<?php class A { use T { } }", "<?php function f() { use; }", "<?php function",
    "<?php function f();", "<?php $f = function () { };", "<?php class", "<?php class A {", "<?php interface I;",
    "<?php trait T {}", "<?php enum E: int { case A = 1; }", "<?php new X;", "<?php new class {};",
    "<?php new class", "<?php const", "<?php const A = 1;", "<?php function f() { const A = 1; }", "<?php case",
    "<?php class A { case B; }", "<?php enum E { case", "<?php define", "<?php define('A\n', 1);",
    "<?php define('A', 1);", "<?php function f() { define('A', 1); }", "<?php require $x;",
    "<?php require 'a.php';", "<?php include_once __DIR__ . '/a.php';", "<?php require_once(dirname(__FILE__) . 'b');",
    "<?php include", "<?php new",
]


def _walk(code: str) -> _Walk:
    return _Walk(code, mask_source(code, "php"), [])


def test_the_readers_cover_every_token_of_the_walk_that_run_does_not_read():
    """Planted change: include_once left out of _READERS (run would raise KeyError on it)"""
    keywords = re.search(r"\(\?:([a-z_|]+)\)", _WALK.pattern).group(1).split("|")
    tokens = set(keywords) | {";", "{", "}", "#["}
    assert set(_READERS) == tokens - {";", "{", "}", "if", "endif"}
    assert all(_WALK.fullmatch(token) for token in _READERS)


@pytest.mark.parametrize("code", READER_INPUTS)
def test_every_reader_moves_the_walk_past_its_token(code):
    """Planted change: a case outside an enum leaves the walk at its keyword (the walk would loop for ever)"""
    walk = _walk(code)
    found = _WALK.search(walk.masked)
    while found is not None and found.group() not in _READERS:
        found = _WALK.search(walk.masked, found.end())
    assert found is not None, code
    _READERS[found.group()](walk, found.start(), found)
    assert walk.pos > found.start(), code


def test_the_walk_keeps_its_state_in_slots_and_reads_the_callers_masked_text():
    """Planted change: _Walk without __slots__ (a misspelt attribute would pass unnoticed)"""

    class Masked(str):
        pass

    code = "<?php define('A', 1);"
    masked = Masked(mask_source(code, "php"))
    walk = _Walk(code, masked, [])
    assert walk.masked is masked and not hasattr(walk, "__dict__")
    with pytest.raises(AttributeError):
        walk.position = 0


def test_a_statement_boundary_starts_a_new_attribute_list():
    """Planted change: boundary clears the attribute list in place instead of binding a new one"""
    walk = _walk("<?php #[A] function f() {}")
    before = walk.attributes
    before.append("A")
    walk.attributes_start = 6
    walk.boundary(10)
    assert (walk.pos, walk.statement, walk.attributes, walk.attributes_start) == (10, 10, [], -1)
    assert before == ["A"]


def test_the_square_brackets_are_found_when_the_first_attribute_needs_them():
    """Planted change: the closing square brackets are found when the walk starts"""
    assert _walk("<?php $a[1] = 2;").square is None
    walk = _walk("<?php #[A] #[B] function f() {}")
    walk.run()
    assert walk.square is not None and walk.functions[0].attributes == ("A", "B")


def test_a_test_docblock_marks_the_line_of_the_first_word_of_the_statement():
    """Planted change: after_test_docblock reads the line where the statement starts, not of its first word"""
    code = "<?php class A {\n    /** @test */\n    function check() {}\n    function other() {}\n}"
    assert [(f.name, f.test) for f in php_symbols(code).functions] == [("check", True), ("other", False)]
    code = "<?php class A {\n    /** @test */\n    #[Group('a')]\n    function check() {}\n}"
    assert [(f.name, f.test) for f in php_symbols(code).functions] == [("check", True)]


def test_php_symbols_reads_the_records_of_its_walk():
    """Planted change: php_symbols gives the file the last namespace declared, not the first"""
    symbols = php_symbols("<?php namespace A; function f() {} namespace B; class C {} const D = 1;")
    assert symbols.namespace == "A" and [n.name for n in symbols.namespaces] == ["A", "B"]
    assert [(f.name, f.namespace) for f in symbols.functions] == [("f", "A")]
    assert [(t.name, t.namespace) for t in symbols.types] == [("C", "B")]
    assert [c.name for c in symbols.constants] == ["D"]


def test_keywords_are_recognized_in_any_case():
    """PHP keywords are case-insensitive (survey row 20: FUNCTION upper_fn() was no function). Planted change: the
    walk's keywords match in lower case only"""
    code = ("<?php\nNAMESPACE App;\nUSE Lib\\Thing;\nUSE FUNCTION Lib\\helper;\nREQUIRE_ONCE __DIR__ . '/x.php';\n"
            "Include 'y.php';\nDEFINE('LIMIT', 1);\nCONST TOP = 1;\nFUNCTION upper_fn() { $f = FUNCTION () {}; "
            "return NEW CLASS { FUNCTION inner() {} }; }\nfunction lower_fn() {}\nABSTRACT CLASS Base {\n"
            "    PUBLIC STATIC FUNCTION make() {}\n}\nInterface Shape {}\nTRAIT Helps {}\nENUM Suit { CASE Hearts; }\n")
    symbols = php_symbols(code)
    assert symbols.namespace == "App"
    assert [i.path for i in symbols.imports] == ["Lib\\Thing", "function:Lib\\helper", "./x.php", "./y.php"]
    assert [(f.name, f.container) for f in symbols.functions] == [
        ("upper_fn", ""), ("inner", "anonymous"), ("lower_fn", ""), ("make", "class")]
    assert symbols.functions[-1].modifiers == ("public", "static")
    assert [(t.name, t.kind, t.modifiers) for t in symbols.types] == [
        ("Base", "class", ("abstract",)), ("Shape", "interface", ()), ("Helps", "trait", ()), ("Suit", "enum", ())]
    assert [(c.name, c.kind) for c in symbols.constants] == [("LIMIT", "define"), ("TOP", "const"),
                                                            ("Hearts", "case")]


def test_guards_and_alternative_ifs_are_recognized_in_any_case():
    """The if and endif of the walk pair up in any case. Planted change: the guard patterns match in lower case only"""
    code = ("<?php\nIF (!FUNCTION_EXISTS('helper')) { FUNCTION helper() {} }\nIF ($a): ELSE IF ($b): ENDIF; ENDIF;\n"
            "function plain() {}\n")
    assert [(f.name, f.guarded) for f in php_symbols(code).functions] == [("helper", True), ("plain", False)]


def _guarded(code: str):
    return [(f.name, f.guarded) for f in php_symbols(code).functions]


@pytest.mark.parametrize("code, expected", [
    # A mixed-case alternative if inside a guard closes at its own ENDIF, not at the guard's (review M1, M25)
    ("<?php\nif (!function_exists('a')):\n  IF ($x): ENDIF;\n  function a() {}\nendif;\n", [("a", True)]),
    ("<?php\nif (!function_exists('a')):\n  IF ($x): y(); ElseIf ($z): w(); Else: v(); ENDIF;\n  function a() {}\n"
     "endif;\n", [("a", True)]),
    # An unbraced ELSE IF opens no if of its own (M21)
    ("<?php\nif (!function_exists('a')):\n  function a() {}\n  x();\nELSE IF ($b):\nendif;\nfunction a() {}\n",
     [("a", True), ("a", False)]),
    # __namespace__ in any case (M24)
    ("<?php\nnamespace N;\nif (!function_exists(__namespace__ . '\\h')) { function h() {} }\n", [("h", True)]),
])
def test_the_if_and_endif_pairing_holds_in_mixed_case(code, expected):
    """Planted change: _IF_CONDITION, the else of an else if or __NAMESPACE__ read in lower case only"""
    assert _guarded(code) == expected


@pytest.mark.parametrize("code, imports", [
    ("<?php\nrequire __dir__ . '/c.php';\n", ["./c.php"]),
    ("<?php\ninclude DIRNAME(__FILE__) . '/b.php';\n", ["./b.php"]),
    ("<?php\nrequire dirname(__dir__, 2) . '/a.php';\n", ["../../a.php"]),
])
def test_the_directory_includes_are_read_in_any_case(code, imports):
    """Planted change: __DIR__, dirname or __FILE__ matched in upper or lower case only (review L1)"""
    assert [i.path for i in php_symbols(code).imports] == imports


def test_closures_anonymous_classes_and_type_heads_are_read_in_any_case():
    """Planted change: _CLOSURE, readonly of _NEW_CLASS or extends of _PHP_TYPE matched in lower case only"""
    symbols = php_symbols("<?php\n$f = FUNCTION () { function inner() {} };\n"
                          "$o = new READONLY class { function m() {} };\nNEW #[A] CLASS EXTENDS B {};\n")
    assert [(f.name, f.container) for f in symbols.functions] == [("inner", "function"), ("m", "anonymous")]
    assert symbols.types == []


@pytest.mark.parametrize("code, expected", [
    ("<?php\nif (!function_exists('a')):\n  $v = Foo:: ENDIF;\n  function a() {}\nendif;\n", [("a", True)]),
    ("<?php\nif (!function_exists('a')):\n  $v = $o -> ENDIF;\n  function a() {}\nendif;\n", [("a", True)]),
    ("<?php\nif (!function_exists('a')):\n  $v = Endif(1);\n  function a() {}\nendif;\n", [("a", True)]),
])
def test_a_name_spelled_like_endif_is_no_endif(code, expected):
    """A name after :: or -> (whitespace between) or before ( is no token (the lead's ruling, review L2). Planted
    change: the walk takes every spelling of endif as the token"""
    assert _guarded(code) == expected


@pytest.mark.parametrize("code", ["<?php\nnamespace App;\nuse App\\Define;\n$d = new Define('max_items', 1);\n",
                                  "<?php\n$d = new define('MAX', 1);\n", "<?php\n$d = new \\Define('MAX', 1);\n"])
def test_a_class_after_new_is_no_define(code):
    """Planted change: the walk reads the class name after new as the token it spells"""
    assert php_symbols(code).constants == []


def test_the_walk_lowers_ascii_letters_only_and_keeps_the_offsets():
    """str.lower turns İ into two characters and the Kelvin sign into k; the walk's search text keeps every
    offset (php_syntax.php_lower, the one comparison of PHP names). Planted change: php_lower lowers the text with
    str.lower whatever it holds"""
    assert php_lower("AİKÉz") == "aİKÉz"
    symbols = php_symbols("<?php\n$İİİ = 1;\nFUNCTION f() {}\nCLASS K {}\n")
    assert [(f.name, f.line) for f in symbols.functions] == [("f", 3)] and [t.name for t in symbols.types] == ["K"]
