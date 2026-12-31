"""The function_exists guards of the PHP walk (php_guards.py; self-compliance design C-recognizers, the module that
holds the guard state of the walk of php_symbols): the patterns of the guard and of an if statement's condition, moved
out of php_walk.py unchanged, and _Guards, the guards open at a point of the walk. php_walk and php_symbols re-export
the moved patterns. Each docstring of a behaviour names the planted change its test fails on."""
from headrace.php_guards import _Guards
from headrace.source_masking import mask_source

from _split import assert_moved, headrace_imports

MOVED = ("_GUARD_CONJUNCT", "_GUARD", "_IF_CONDITION", "_ALTERNATIVE_COLON")


def _read(code: str, depth: int = 1, namespace: str = "", guards: _Guards = None, last: bool = False) -> _Guards:
    """The guards after the walk reads the first if (the last with last) of the PHP code at stack depth depth"""
    guards = _Guards() if guards is None else guards
    masked = mask_source(code, "php")
    guards.read_if(code, masked, masked.rindex("if") if last else masked.index("if"), namespace, depth)
    return guards


def test_the_patterns_moved_unchanged_and_php_walk_reexports_them():
    assert_moved("headrace.php_walk", "headrace.php_guards", MOVED)


def test_the_module_imports_only_php_syntax():
    import headrace.php_guards as module
    assert headrace_imports(module.__file__) == {"php_syntax"}


def test_a_guard_name_stays_open_while_any_block_adds_it():
    """Planted change: release drops a name at its first release, whatever its count"""
    guards = _Guards()
    guards.hold("f")
    guards.hold("f")
    guards.release("f")
    assert guards.open == {"f": 1}
    guards.release("f")
    guards.release(None)
    assert guards.open == {}


def test_a_guard_of_a_block_opens_at_its_brace():
    """Planted change: the guard of a block is held when the if is read, not when its { is reached"""
    code = "<?php\nif (!function_exists('App\\\\f')) { }"
    guards = _read(code)
    assert guards.open == {} and guards.brace == (code.index("{"), "app\\f")
    assert guards.hold_brace() == "app\\f" and guards.open == {"app\\f": 1}
    assert guards.covers(("f", "app\\f"), 0) and not guards.covers(("g", "app\\g"), 0)


def test_a_guard_of_the_alternative_syntax_is_held_up_to_its_endif():
    """Planted change: an alternative-syntax guard is listed but not held"""
    guards = _read("<?php\nif (!function_exists(__NAMESPACE__ . '\\f')):", depth=2, namespace="App")
    assert guards.alternative == [(2, "app\\f")] and guards.open == {"app\\f": 1}
    guards.endif(1)
    assert guards.open == {"app\\f": 1}
    guards.endif(2)
    assert guards.alternative == [] and guards.open == {}


def test_a_guard_of_one_statement_covers_only_the_statement_after_it():
    """Planted change: covers ignores where the guarded statement starts"""
    code = "<?php\nif (!function_exists('f')) function f() {}"
    guards = _read(code)
    k = code.index("function f")
    assert guards.statement == (k, "f") and guards.open == {}
    assert guards.covers(("f", "\\f"), k) and not guards.covers(("f", "\\f"), k + 1)
    assert not guards.covers(("g", "\\g"), k)


def test_the_alternative_ifs_opened_inside_a_closing_block_end_with_it():
    """Planted change: block_closed ends only the alternative ifs opened at the depth it leaves open"""
    guards = _read("<?php\nif (!function_exists('f')):", depth=1)
    _read("<?php\nif (!function_exists('g')):", depth=2, guards=guards)
    _read("<?php\nif ($x):", depth=3, guards=guards)
    assert guards.alternative == [(1, "f"), (2, "g"), (3, None)]
    guards.block_closed(None, 1)
    assert guards.alternative == [(1, "f")] and guards.open == {"f": 1}
    guards.hold("h")
    guards.block_closed("h", 1)
    assert guards.open == {"f": 1}


def test_the_closing_parentheses_are_found_when_the_first_if_needs_them():
    """Planted change: the closing parentheses start as an empty table, not as None until the first if"""
    guards = _Guards()
    assert guards.closing is None
    _read("<?php\nif ($x) { }", guards=guards)
    assert guards.alternative == [] and guards.closing is not None
    assert _read("<?php\nif (f($x)):\nendif;").alternative == [(1, None)]


def test_an_else_if_inside_an_alternative_chain_opens_no_if_of_its_own():
    """Planted change: the if after an unbraced else is read as an if of its own"""
    assert _read("<?php\nif ($a): else if ($c):", last=True).alternative == []
    assert _read("<?php\nif ($a) { } else if ($c):", last=True).alternative == [(1, None)]
