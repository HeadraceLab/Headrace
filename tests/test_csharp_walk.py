"""The C# declaration walk (csharp_walk.py), pinned before csharp_symbols is cut into a class (self-compliance design
C-recognizers, the characterization tests of section 6): one control-flow detail that no other test pinned; and the
cut itself: the walk's state in a _Walk class with slots, a driver that reads every token and hands it to the reader
of its grammar area, and the directives blanked before the walk. Each docstring names the planted change its test
fails on."""
from headrace.csharp_symbols import csharp_symbols
from headrace.csharp_walk import _directives_blanked, _Walk
from headrace.source_masking import mask_source


def test_every_close_brace_ends_the_statement_an_expression_block_continues():
    """Planted change: `continued = None` at the start of the `}` branch is deleted, so the object initializer that
    closes without a ; carries its statement past the method body and the next method is not read"""
    symbols = csharp_symbols("class A { void M() { var x = new B { P = 1 } } int N() { return 1; } }")
    assert [(f.name, f.owner) for f in symbols.functions] == [("M", "A"), ("N", "A")]


def _walked(code: str) -> _Walk:
    walk = _Walk(code, mask_source(code, "csharp"), [])
    walk.run()
    return walk


def test_the_walk_keeps_its_state_in_slots():
    """Planted change: the __slots__ of _Walk are deleted"""
    walk = _walked("class A { void M() { } }")
    assert not hasattr(walk, "__dict__")
    assert [(f.name, f.owner) for f in walk.functions] == [("M", "A")]
    assert [frame.kind for frame in walk.stack] == ["file"]


def test_the_directives_are_blanked_with_their_names():
    """Planted change: _directives_blanked drops the text after the last directive"""
    assert _directives_blanked("a\n#if X\nclass B {}\n#endif\n", [(2, 7), (19, 25)]) == "a\n     \nclass B {}\n      \n"


def test_an_enum_body_is_read_at_its_close_brace_before_the_next_statement_starts():
    """Planted change: the driver ends the statement (boundary) before close_block reads the enum body"""
    assert [t.members for t in csharp_symbols("enum E { [X] A, B = 2 } class C { }").types] == [("A", "B"), ()]


def test_each_statement_gets_an_offset_map_of_its_own():
    """Planted change: boundary keeps the offset map of the statement before (self.offsets is not reset)"""
    symbols = csharp_symbols("class C {\n const int\n\n A = 1;\n const int B = 2;\n}")
    assert [(c.name, c.line) for c in symbols.constants] == [("A", 4), ("B", 5)]


def test_the_statement_an_expression_block_continues_ends_at_its_semicolon():
    """Planted change: expression_block leaves continued set, so the body of the next method is read as another block
    of the expression"""
    symbols = csharp_symbols("class A { object M() => x is Foo { } f ? Make(f) : null; void N() { } }")
    assert [(f.name, f.kind) for f in symbols.functions] == [("M", "method"), ("N", "method")]


def test_the_bracket_and_paren_pairs_are_built_on_first_need():
    """Planted change: _Walk.__init__ builds the bracket pairs at once"""
    walk = _walked("class A { void M() { } }")
    assert (walk.brackets, walk.parens) == (None, None)
    walk = _walked("class A { [Fact] void M() { for (;;) { } } }")
    assert walk.brackets is not None and walk.parens is not None
