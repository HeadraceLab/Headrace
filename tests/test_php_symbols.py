"""The PHP symbol recognizer (headrace.php_symbols).

One regex recognizer on the masked source serves the scan and the single-file checks, with or without tree-sitter:
named functions at every level with the line of their name and what holds them (namespace level, a class-like type,
another function or a closure), with the namespace, the modifiers, the attributes, the function_exists guard and the
test marker of a method; class-like types (class, interface, trait, enum; no anonymous class) with their kind and
modifiers; constants (namespace-level const, class constants, define with a literal name); use imports at namespace
level (\\ kept, groups expanded, aliases dropped from the path and kept on the record, the kind as a function: or
const: prefix; never a trait use nor a closure use); require and include with a literal path, recorded relative to
the file (./x.php, ../x.php); the namespaces of the file, braced blocks included; the phpcs suppressions on each item.
"""
import ast
from pathlib import Path

import pytest

from headrace import php_symbols as ps
from headrace.php_symbols import php_symbols
from _timing import fastest as _best


def names(records):
    return [record.name for record in records]


def line_of(text: str, needle: str) -> int:
    return text.count("\n", 0, text.index(needle)) + 1


# The modules of the PHP recognizer: php_symbols and the modules split out of it
RECOGNIZER_MODULES = ("php_symbols.py", "php_syntax.py", "php_guards.py", "php_walk.py")


def test_module_imports_only_the_masking():
    """The recognizer imports only the masking from the package (checkers.base asks it whether a file is generated),
    besides the modules split out of php_symbols, the table of languages for PHP_TEST_DIR_NAMES, which it
    re-exports (lang-guard-family cluster C9; CONTRIBUTING says so), and budgets (the weight of the namespaces it
    records: repair line R-E)"""
    family = {name[:-3] for name in RECOGNIZER_MODULES}
    for name in RECOGNIZER_MODULES:
        tree = ast.parse((Path(ps.__file__).parent / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level:
                assert node.module in ("source_masking", "language_table", "budgets") or node.module in family, (
                    name, ast.dump(node))
            elif isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("headrace"), (name, ast.dump(node))


def test_the_scanner_re_exports_the_moved_patterns():
    from headrace import scanner
    for name in ("_PHP_FUNCTION", "_PHP_TYPE", "_PHP_USE", "_PHP_INCLUDE", "_php_use_paths"):
        assert getattr(scanner, name) is getattr(ps, name), name


# ---------- functions ----------

FUNCTIONS = '''<?php
// function in_comment() {}
namespace App\\Support;

function helper(): void {}
function &by_ref() {}

if (!function_exists('guarded')) {
    function guarded() {}
}
if (! \\function_exists("App\\\\Support\\\\other_guard")) {
    function other_guard() {}
}

final class Widget extends Base implements Shape
{
    public const SIZE = 3;

    public function __construct(private int $x = 1) {}

    #[Pure]
    #[\\JetBrains\\PhpStorm\\Deprecated('x')]
    public static function
        make(): static { return new static(); }

    abstract protected function area(): float;

    private function inner()
    {
        $f = function ($a) use ($x) { return $a; };
        $g = fn($a) => $a * 2;
        function nested_named() {}
        $s = "function in_string() {}";
        return array_map(function ($y) { function in_closure() {} return $y; }, []);
    }
}

interface Shape { public function area(): float; }
trait Greets { public function greet() {} }
enum Suit: string { case Hearts = 'H'; public function label(): string { return 'x'; } }

$anonymous = new class(1) extends Base { public function anonMethod() {} };
'''


def test_functions_at_every_level_in_source_order():
    assert names(php_symbols(FUNCTIONS).functions) == [
        "helper", "by_ref", "guarded", "other_guard", "__construct", "make", "area", "inner", "nested_named",
        "in_closure", "area", "greet", "label", "anonMethod"]


def test_function_lines_are_the_line_of_the_name():
    functions = php_symbols(FUNCTIONS).functions
    lines = {f.name: f.line for f in functions}
    assert lines["helper"] == line_of(FUNCTIONS, "function helper")
    # The modifiers and the function keyword on earlier lines, and the attributes before them, are not the name line
    assert lines["make"] == line_of(FUNCTIONS, "make(): static")
    assert lines["nested_named"] == line_of(FUNCTIONS, "function nested_named")


def test_function_containers_and_owners():
    records = {(f.name, f.line): f for f in php_symbols(FUNCTIONS).functions}
    by_name = {}
    for (name, _), record in records.items():
        by_name.setdefault(name, []).append(record)
    assert [(f.container, f.owner) for f in by_name["helper"]] == [("", "")]
    assert [(f.container, f.owner) for f in by_name["make"]] == [("class", "Widget")]
    assert [(f.container, f.owner) for f in by_name["area"]] == [("class", "Widget"), ("interface", "Shape")]
    assert [(f.container, f.owner) for f in by_name["greet"]] == [("trait", "Greets")]
    assert [(f.container, f.owner) for f in by_name["label"]] == [("enum", "Suit")]
    assert [(f.container, f.owner) for f in by_name["anonMethod"]] == [("anonymous", "")]
    assert [(f.container, f.owner) for f in by_name["nested_named"]] == [("function", "inner")]
    assert [(f.container, f.owner) for f in by_name["in_closure"]] == [("function", "inner")]
    assert [f.top_level for f in by_name["guarded"]] == [True]
    assert [f.top_level for f in by_name["make"]] == [False]


def test_functions_carry_the_namespace_modifiers_and_attributes():
    functions = {}
    for function in php_symbols(FUNCTIONS).functions:
        functions.setdefault(function.name, function)
    assert {f.namespace for f in functions.values()} == {"App\\Support"}
    assert functions["make"].modifiers == ("public", "static")
    assert functions["area"].modifiers == ("abstract", "protected")
    assert functions["helper"].modifiers == ()
    assert functions["make"].attributes == ("Pure", "\\JetBrains\\PhpStorm\\Deprecated('x')")



def test_an_unclosed_attribute_records_nothing_and_the_walk_goes_on():
    """An #[ that no ] closes records no attribute and the walk goes on after the #[ (it used to swallow the rest of
    the file): the functions after it are read, and a closed attribute after it is read as usual"""
    code = ("<?php\n#[A(\nfunction f() {}\n#[Test]\nfunction g() {}\n"
            "class T {\n    #[Broken(\n    #[Test] public function a() {}\n    #[Test] public function b() {}\n}\n")
    by_name = {f.name: f for f in php_symbols(code).functions}
    assert list(by_name) == ["f", "g", "a", "b"]
    assert by_name["f"].attributes == () and by_name["f"].line == 3  # review round 1, tdd L2
    assert by_name["g"].attributes == ("Test",)
    assert by_name["b"].test and by_name["b"].attributes == ("Test",)
    assert [t.name for t in php_symbols(code).types] == ["T"]

def test_the_function_exists_guard():
    functions = {f.name: f for f in php_symbols(FUNCTIONS).functions}
    assert functions["guarded"].guarded and functions["other_guard"].guarded
    assert not functions["helper"].guarded
    code = "<?php\nif (!function_exists('a')) {\n    function b() {}\n}\nif (function_exists('c')) {\n    function c() {}\n}\n"
    assert [(f.name, f.guarded) for f in php_symbols(code).functions] == [("b", False), ("c", False)]
    nested = "<?php\nif (!function_exists('d')) {\n    if (PHP_VERSION_ID > 80000) {\n        function d() {}\n    }\n}\n"
    assert [(f.name, f.guarded) for f in php_symbols(nested).functions] == [("d", True)]
    # A guard ends with its block; the same guard twice, one inside the other, still guards after the inner closes
    after = ("<?php\nif (!function_exists('e')) {\n}\nfunction e() {}\nif (!function_exists('g')) {\n"
             "    if (!function_exists('g')) {}\n    function g() {}\n}\nfunction g() {}\n")
    assert [(f.name, f.guarded) for f in php_symbols(after).functions] == [("e", False), ("g", True), ("g", False)]


@pytest.mark.parametrize("code", [
    # WordPress pluggable functions and themes: the alternative syntax, with statements before the function
    "<?php\nif ( ! function_exists( 'theme_setup' ) ) :\n    /** Docs. */\n    function theme_setup() {}\nendif;\n",
    "<?php\nif (!function_exists('theme_setup')):\n    $x = 1;\n    if ($x) { $y = 2; }\n    function theme_setup() {}\nendif;\n",
    # An endif at a deeper brace depth (in a closure) does not end the guard; nor does endif as a named argument
    "<?php\nif (!function_exists('theme_setup')):\n    $c = function () { if ($x): endif; };\n    function theme_setup() {}\nendif;\n",
    "<?php\nif (!function_exists('theme_setup')):\n    g(endif: 1);\n    function theme_setup() {}\nendif;\n",
    # Each endif ends its own if: an alternative-syntax if nested in the guard, at the same depth or in a closure, with
    # its else and elseif branches, leaves the guard open
    "<?php\nif (!function_exists('theme_setup')):\n    if ($x):\n        $y = 1;\n    endif;\n    function theme_setup() {}\nendif;\n",
    "<?php\nif (!function_exists('theme_setup')):\n    if ($a): $b = 1; elseif ($c): $d = 2; else: $e = 3; endif;\n"
    "    function theme_setup() {}\nendif;\n",
    # An endif at a deeper brace depth (in a closure) ends an if of that depth and leaves the guard open
    "<?php\nif (!function_exists('theme_setup')):\n    $c = function () { if ($a) {} else if ($b): endif; };\n"
    "    function theme_setup() {}\nendif;\n",
    # A braced else followed by an alternative-syntax if opens an if that its own endif closes
    "<?php\nif (!function_exists('theme_setup')):\n    if ($a) { $b = 1; } else if ($c):\n        $d = 2;\n    endif;\n"
    "    function theme_setup() {}\nendif;\n",
    "<?php\nif (!function_exists('theme_setup')):\n    if ($a) {\n    }\n    else\n    if ($c): $d = 2; endif;\n"
    "    function theme_setup() {}\nendif;\n",
    "<?php\nif (!function_exists('theme_setup')):\n    $c = function () {\n        if ($x):\n            if ($y): endif;\n"
    "        endif;\n    };\n    function theme_setup() {}\nendif;\n",
    # A one-statement body without braces
    "<?php\nif (!function_exists('theme_setup')) function theme_setup() {}\n",
    "<?php\nif (!function_exists('theme_setup'))\n    // the helper\n    function theme_setup() {}\n",
    # A namespaced guard built from __NAMESPACE__
    "<?php\nnamespace App\\Support;\nif (!function_exists(__NAMESPACE__ . '\\theme_setup')) {\n    function theme_setup() {}\n}\n",
    "<?php\nnamespace App\\Support;\nif (!\\function_exists(__NAMESPACE__.\"\\\\theme_setup\")):\n    function theme_setup() {}\nendif;\n",
    # The polyfill style: the guard as one && conjunct of the condition
    "<?php\nif (\\PHP_VERSION_ID < 80000 && !function_exists('theme_setup')) {\n    function theme_setup() {}\n}\n",
    "<?php\nif (!function_exists('theme_setup') && version_compare(PHP_VERSION, '8.0', '<')) {\n    function theme_setup() {}\n}\n",
    "<?php\nif (A::ON && !function_exists('theme_setup') && defined('X')) {\n    function theme_setup() {}\n}\n",
])
def test_the_function_exists_guard_in_its_other_forms(code):
    assert [(f.name, f.guarded) for f in php_symbols(code).functions] == [("theme_setup", True)]


@pytest.mark.parametrize("code", [
    # The alternative-syntax guard ends at its endif, the one-statement guard at its statement
    "<?php\nif (!function_exists('theme_setup')):\nendif;\nfunction theme_setup() {}\n",
    # ... at its own endif, whatever alternative-syntax ifs it holds (inside an alternative-syntax chain, else if opens
    # no if of its own; after a braced else, the if opens one that its own endif closes)
    "<?php\nif (!function_exists('theme_setup')):\n    if ($x):\n    endif;\nendif;\nfunction theme_setup() {}\n",
    "<?php\nif (!function_exists('theme_setup')):\n    if ($a): $b = 1; else if ($c): $d = 2; endif;\nendif;\n"
    "function theme_setup() {}\n",
    "<?php\nif (!function_exists('theme_setup')):\n    if ($a) {} else if ($c): $d = 2; endif;\nendif;\n"
    "function theme_setup() {}\n",
    "<?php\nif (!function_exists('theme_setup')) $x = 1;\nfunction theme_setup() {}\n",
    "<?php\nif (!function_exists('theme_setup')) function other() {}\nfunction theme_setup() {}\n",
    # A guard that is not the whole condition's conjunct, or tests another namespace's name
    "<?php\nif ($a || !function_exists('theme_setup')) {\n    function theme_setup() {}\n}\n",
    "<?php\nif (function_exists('theme_setup') && $a) {\n    function theme_setup() {}\n}\n",
    "<?php\nnamespace App;\nif (!function_exists(__NAMESPACE__ . '\\Other\\theme_setup')) {\n    function theme_setup() {}\n}\n",
    "<?php\nnamespace App;\nif (!function_exists(__NAMESPACE__ . 'theme_setup')) {\n    function theme_setup() {}\n}\n",
    # An alternative-syntax guard opened inside a block ends with the block
    "<?php\n{\n    if (!function_exists('theme_setup')):\n}\nfunction theme_setup() {}\n",
])
def test_what_the_function_exists_guard_does_not_cover(code):
    assert [(f.name, f.guarded) for f in php_symbols(code).functions if f.name == "theme_setup"][-1] == (
        "theme_setup", False)


def test_closures_and_arrow_functions_are_no_functions():
    code = "<?php\n$a = function () {};\n$b = function &() use ($x) {};\n$c = fn() => 1;\n$d = static fn($x) => $x;\n"
    assert php_symbols(code).functions == []


@pytest.mark.parametrize("code, tests", [
    ("<?php class FooTest { public function testAdds() {} public function test_snake() {} "
     "public function helper() {} }", ["testAdds", "test_snake"]),
    ("<?php class FooTest {\n#[Test]\npublic function adds() {}\n"
     "#[\\PHPUnit\\Framework\\Attributes\\Test, Group('x')]\npublic function subtracts() {}\n"
     "#[DataProvider('cases')]\npublic function divides() {}\n}", ["adds", "subtracts"]),
    ("<?php class FooTest {\n    /**\n     * @test\n     */\n    public function adds() {}\n"
     "    /** @testdox Adds */\n    public function notATest() {}\n"
     "    /** @test */\n    #[Group('x')]\n    public function withAttribute() {}\n}", ["adds", "withAttribute"]),
    ("<?php function testFree() {}", []),
])
def test_test_methods(code, tests):
    assert [f.name for f in php_symbols(code).functions if f.test] == tests


def test_a_test_docblock_far_above_marks_nothing():
    code = "<?php class A {\n    /** @test */\n\n    public function apart() {}\n}\n"
    assert [f.test for f in php_symbols(code).functions] == [False]


# ---------- linear time ----------


def _repeat(unit, size, head="<?php\n", tail=""):
    return head + unit * max(1, (size - len(head) - len(tail)) // len(unit)) + tail


LARGE = {
    "functions": lambda n: _repeat("function f() {}\n", n),
    "open-functions": lambda n: _repeat("function ", n),
    "open-function-headers": lambda n: _repeat("function f(", n),
    "closures": lambda n: _repeat("$f = function ($x) use ($y) { return 1; };\n", n),
    "nested-blocks": lambda n: _repeat("function f() { ", n),
    "open-braces": lambda n: _repeat("{", n),
    "close-braces": lambda n: _repeat("}", n),
    "semicolons": lambda n: _repeat(";", n),
    "classes": lambda n: _repeat("final class A extends B implements C { public function m() {} }\n", n),
    "open-classes": lambda n: _repeat("class A ", n),
    "anonymous-classes": lambda n: _repeat("new class ", n),
    "uses": lambda n: _repeat("use A\\{B, C as D, function e};\n", n),
    "open-use-groups": lambda n: _repeat("use A\\{", n),
    "attributes": lambda n: _repeat("#[Attr(1)] ", n, tail="function F() {}"),
    "open-attributes": lambda n: _repeat("#[", n),
    "functions-after-open-attributes": lambda n: _repeat("#[A( function f() {} ", n),
    "modifiers": lambda n: _repeat("public ", n, tail="function f() {}"),
    "constants": lambda n: _repeat("const A = 1, B = [2, 3];\n", n),
    "open-constants": lambda n: _repeat("const ", n),
    "enum-cases": lambda n: _repeat("case A = 1;\n", n, head="<?php\nenum E {\n", tail="}"),
    "open-enum-cases": lambda n: _repeat("case ", n, head="<?php\nenum E {\n"),
    "switch-cases": lambda n: _repeat("case 1: break; ", n, head="<?php\nfunction f($x) { switch ($x) { "),
    "defines": lambda n: _repeat("define('A', 1);\n", n),
    "defines-on-one-line": lambda n: _repeat("define('A', 1);", n),
    "open-defines-on-one-line": lambda n: _repeat("define('A,", n),
    "includes": lambda n: _repeat("require __DIR__ . '/a.php';\n", n),
    "include-whitespace": lambda n: _repeat(" ", n, head="<?php\nrequire", tail="x"),
    "guards": lambda n: _repeat("if (!function_exists('f')) { function f() {} }\n", n),
    "alternative-guards": lambda n: _repeat("if (!function_exists('f')): function f() {} endif;\n", n),
    "open-alternative-guards": lambda n: _repeat("if (\\X < 1 && !function_exists(__NAMESPACE__ . '\\f')): ", n),
    "open-ifs": lambda n: _repeat("if (", n),
    "open-conditions": lambda n: _repeat("if (a && b(c) && ", n),
    "endifs": lambda n: _repeat("endif;", n),
    "alternative-ifs": lambda n: _repeat("if (a): if (b(c)): endif; ", n),
    "open-alternative-ifs": lambda n: _repeat("if (a): ", n),
    "else-ifs": lambda n: _repeat("else  if (a): ", n),
    "condition-whitespace": lambda n: _repeat(" ", n, head="<?php\nif (a && ", tail="x"),
    "guard-whitespace": lambda n: _repeat(" ", n, head="<?php\nif (a && ! function_exists(", tail="x"),
    "condition-parentheses": lambda n: _repeat("(a) ", n, head="<?php\nif (", tail="x"),
    "open-guards": lambda n: _repeat("if (!function_exists('f')) { ", n),
    "functions-under-open-guards": lambda n: _repeat("if (!function_exists('f')) { function f() {} ", n),
    "namespaces": lambda n: _repeat("namespace A\\B;\n", n),
    "braced-namespaces": lambda n: _repeat("namespace A { function f() {} }\n", n),
    "suppressions": lambda n: _repeat("// phpcs:disable\nclass a {}\n// phpcs:enable\n", n),
    "trailing-ignores-on-one-line": lambda n: _repeat("const a = 1; /* phpcs:ignore */ ", n),
    "test-docblocks": lambda n: _repeat("/** @test */ public function t() {}\n", n, head="<?php class A {\n"),
}


@pytest.mark.parametrize("kind", sorted(LARGE))
def test_recognizer_is_linear(kind):
    """Four times the input takes at most eight times as long (a quadratic recognizer takes sixteen), the fastest of
    five runs each, with the baseline counted as at least 100 milliseconds"""
    make = LARGE[kind]
    small, large = _best(php_symbols, make(1 << 16)), _best(php_symbols, make(1 << 18))
    assert large < 8 * max(small, 0.1), f"{kind}: 64K took {small:.4f}s, 256K took {large:.4f}s"


class _CountingText(str):
    """A masked text that counts the characters its find method reads (up to the match, or the whole range)"""
    read = 0

    def find(self, sub, start=0, end=None):
        end = len(self) if end is None else end
        found = super().find(sub, start, end)
        type(self).read += (found if found >= 0 else end) - start
        return found


@pytest.mark.parametrize("unit", ["define('A', 1);", "define('A,"])
def test_defines_on_one_line_do_not_read_the_rest_of_the_line(unit):
    """Each define reads up to its closing quote, not to the end of its line: the searches of 4000 defines on one
    line read no more than the length of the text (reading the rest of the line each time reads 2000 times as much)"""
    from headrace.source_masking import mask_source
    code = "<?php\n" + unit * 4000
    masked = _CountingText(mask_source(code, "php"))
    _CountingText.read = 0
    assert len(php_symbols(code, masked).constants) == (4000 if unit.endswith(";") else 0)
    assert _CountingText.read <= len(code), _CountingText.read


@pytest.mark.parametrize("unit", ["if (!function_exists('f')) { ", "if (!function_exists('f')) { function f() {} "])
def test_open_guards_take_memory_linear_in_their_depth(unit):
    """Four times the depth of unclosed function_exists guards takes at most eight times the memory (copying the
    chain of guards into every block takes sixteen); small depths, so a quadratic recognizer stays in megabytes"""
    import tracemalloc

    def peak(depth):
        code = "<?php\n" + unit * depth
        tracemalloc.start()
        try:
            php_symbols(code)
            return tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    small, large = peak(500), peak(2000)
    assert large < 8 * small, f"depth 500 took {small // 1024} KB, depth 2000 took {large // 1024} KB"


@pytest.mark.parametrize("unit", ["// @generated\n", "/*", "// DO NOT EDIT\n"])
def test_generated_check_is_linear(unit):
    small = _best(ps.is_generated_php, "<?php\n" + unit * (1 << 14))
    large = _best(ps.is_generated_php, "<?php\n" + unit * (1 << 16))
    assert large < 8 * max(small, 0.1)
