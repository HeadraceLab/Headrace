"""The Rust item walk (rust_walk.py), pinned before rust_symbols is cut into a class (self-compliance design
C-recognizers, the characterization tests of section 6): three control-flow details that no other test pinned; every
input is followed by a function at file level that must still be recorded there. Then the units of the cut: the
readers of the item keywords, the state of the walk, the attributes it keeps, and its two states. Each docstring
names the planted change its test fails on."""
import re

from headrace import rust_walk
from headrace.rust_symbols import rust_symbols

AFTER = "\nfn after() {}\n"


def test_a_close_brace_inside_parentheses_leaves_the_walk_between_items():
    """Planted change: after a `}` in the walk between items, `at_item = stack[-1].parens == 0` becomes
    `at_item = True`"""
    symbols = rust_symbols("m!({ 1 } struct B;);" + AFTER)
    assert [t.name for t in symbols.types] == []
    assert [f.name for f in symbols.functions] == ["after"]


def test_a_semicolon_inside_parentheses_leaves_the_walk_between_items():
    """Planted change: after a `;` in the walk between items, `at_item = stack[-1].parens == 0` becomes
    `at_item = True`"""
    symbols = rust_symbols("m!(a; struct B;);" + AFTER)
    assert [t.name for t in symbols.types] == []
    assert [f.name for f in symbols.functions] == ["after"]


def test_a_use_cut_short_by_a_close_brace_leaves_it_to_close_the_block():
    """Planted change: the end of a `use` item, `self.after(end, ch, ";")`, becomes `self.after(end, ch, ";", "}")`
    (pos = end + 1 at a `}` as well)"""
    symbols = rust_symbols("mod a { use b::c }" + AFTER)
    assert [(f.name, f.container, f.scope) for f in symbols.functions] == [("after", "", ())]
    assert [i.path for i in symbols.imports] == []


def test_a_constant_cut_short_by_a_close_brace_leaves_it_to_close_the_block():
    """Planted change: the end of a `const` or `static` item, `self.after(end, ch, ";")`, becomes
    `self.after(end, ch, ";", "}")` (pos = end + 1 at a `}` as well)"""
    symbols = rust_symbols("mod a { const X: u8 = 1 }" + AFTER)
    assert [(f.name, f.container, f.scope) for f in symbols.functions] == [("after", "", ())]
    assert [c.name for c in symbols.constants] == ["X"]


# The cut of rust_symbols into the class _Walk: a driver over two states (an item position, the brackets between
# two of them), one reader per item keyword, and the attributes of the last item position kept by the walk

# The item keywords of _ITEM that declare a name: read by named_item, every other one by its entry of _READERS
NAMED = {"fn", "struct", "enum", "union", "trait", "type", "const", "static", "mod"}


def _walk(code: str):
    from headrace.source_masking import mask_source
    return rust_walk._Walk(code, mask_source(code, "rust"))


def test_the_readers_and_named_item_cover_every_item_keyword():
    """Planted change: the entry "macro_rules !" (the spaced form) leaves _READERS"""
    written = re.search(r"\(\?P<kw>(.*?)\)\(\?!", rust_walk._ITEM.pattern).group(1).split("|")
    keywords = set()
    for alternative in written:
        samples = {r"extern\s+crate": ("extern crate", "extern  crate"),
                   r"macro_rules\s*!": ("macro_rules!", "macro_rules !")}.get(alternative, (alternative,))
        for sample in samples:
            found = rust_walk._ITEM.match(sample + " x")
            keywords.add(" ".join(found.group("kw").split()))
    assert len(written) == 13
    assert set(rust_walk._READERS) | NAMED == keywords
    assert not set(rust_walk._READERS) & NAMED


def test_the_walk_keeps_its_state_in_slots_and_reads_the_callers_masked_text():
    """Planted change: _Walk loses its __slots__"""
    masked = "fn a() {}"
    walk = rust_walk._Walk("fn a() {}", masked)
    assert not hasattr(walk, "__dict__")
    assert walk.masked is masked and walk.attributes is rust_walk._NO_ATTRIBUTES


def test_a_block_after_attributes_that_name_no_item_is_read_under_them_until_the_next_item_position():
    """Planted changes: push no longer reads the requires_test of the walk's attributes; an item position without
    attributes keeps those of the one before"""
    symbols = rust_symbols("#[cfg(test)] { use a::b; }\nuse c::d;\n")
    assert [(i.path, i.test) for i in symbols.imports] == [("a::b", True), ("c::d", False)]


def test_the_three_exits_that_read_no_item_leave_the_walk_between_items():
    """Planted changes: no item at the position, no name after the keyword, or a union that is no item, ends with
    the walk at an item position"""
    for code, pos in (("x = 1;", 0), ("fn (a);", 2), ("union x = 1;", 7)):
        walk = _walk(code)
        walk.item_position(None, rust_walk._ITEM.match(walk.masked, 0))
        assert (walk.at_item, walk.pos) == (False, pos), code


def test_the_brackets_pass_item_positions_that_hold_nothing_and_read_the_first_that_holds_an_item():
    """Planted changes: pass_brackets returns at every item position, or reads none, or keeps the attributes of an
    item position before"""
    symbols = rust_symbols("#[cfg(test)] x; y { use a::b; }\n")
    assert [(i.path, i.test) for i in symbols.imports] == [("a::b", False)]
    walk = _walk("x; y; fn a() {} z")
    walk.at_item = False
    walk.pass_brackets()
    assert [f.name for f in walk.functions] == ["a"] and walk.pos == walk.masked.index("{") + 1
    assert walk.at_item and walk.attributes is rust_walk._NO_ATTRIBUTES


def test_the_brackets_end_at_the_end_of_the_text_when_no_token_is_left():
    """Planted change: pass_brackets leaves pos where it was when no token is left"""
    walk = _walk("a b c")
    walk.at_item = False
    walk.pass_brackets()
    assert (walk.pos, walk.at_item) == (5, False)


def test_a_block_between_items_hands_on_the_lints_of_the_block_it_is_in():
    """Planted change: the { read between two items pushes a copy of the enclosing frame's lints"""
    walk = _walk("x { y")
    walk.run()
    assert len(walk.stack) == 2 and walk.stack[1].allowed is walk.stack[0].allowed
