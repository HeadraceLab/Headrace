"""swift_heads: the reader of the parts of a Swift declaration head, which the declaration walker extends
(self-compliance design B-swift, section 3). Each reader answers from the tokens alone: a _HeadReader built on the
tokens of a masked source, without a walk, holds no frame, no #if stack and no record, so a reader that touched the
state of the walk would raise here."""
from pathlib import Path

import pytest

from _split import assert_moved, headrace_imports
from headrace import swift_heads
from headrace.swift_heads import _HeadReader
from headrace.swift_tokens import _tokens


def _reader(source: str) -> _HeadReader:
    return _HeadReader(_tokens(source))


def _index(reader: _HeadReader, text: str, occurrence: int = 0) -> int:
    return [i for i, token in enumerate(reader.tokens) if token.text == text][occurrence]


def test_the_generic_stop_words_moved_out_of_the_walk_and_the_recognizer():
    assert_moved("headrace.swift_walk", "headrace.swift_heads", ("_GENERIC_STOP_WORDS",))
    assert_moved("headrace.swift_symbols", "headrace.swift_heads", ("_GENERIC_STOP_WORDS",))


def test_the_module_imports_only_the_records_and_the_tokens():
    assert headrace_imports(Path(swift_heads.__file__)) == {"swift_records", "swift_tokens"}


def test_the_reader_holds_the_tokens_their_pairs_and_the_next_token_after_line_breaks():
    reader = _reader("f(a)\n\n{ }")
    assert vars(reader).keys() == {"tokens", "n", "pairs", "after_lines"}
    assert reader.n == len(reader.tokens) == 8
    assert reader.pairs == [-1, 3, -1, -1, -1, -1, 7, -1]
    assert reader.after_lines == [0, 1, 2, 3, 6, 6, 6, 7, 8]
    assert reader.next_index(4) == 4 and reader.next_index(4, True) == 6 and reader.next_index(8, True) == 8


def test_the_token_questions():
    reader = _reader("func f(x) `g` (")
    assert reader.is_word(0, "class", "func") and not reader.is_word(0, "class")
    assert not reader.is_word(reader.n, "func")
    assert reader.is_p(2, "(") and not reader.is_p(2, ")") and not reader.is_p(reader.n, "(")
    assert reader.adjacent_paren(2) and not reader.adjacent_paren(reader.n - 1)
    assert reader.name_at(1) == "f" and reader.name_at(5) == "g" and reader.name_at(2) is None
    assert reader.name_at(reader.n) is None


@pytest.mark.parametrize("source, continues", [
    ("func f() ->\nInt", True),           # the line ends in ->
    ("struct S<\nT>", True),             # an open generic argument list
    ("struct S: A,\nB", True),            # a comma
    ("struct S:\nA", True),               # a colon
    ("func f()\n{ }", True),               # the next line starts with {
    ("func f()\n-> Int", True),           # with ->
    ("func f()\nthrows", True),           # with a tail word
    ("let x = a\n.b", True),              # with a dot
    ("func f()\nlet x", False),
    ("func f()\n", False),                # nothing after the line break
    # queue row SW-1: what the grammar requires next goes on over the line break
    ("var\nx: Int", True),                # a binding's keyword ends the line: its pattern follows
    ("static let\nx = 1", True),
    ("var x\n: Int", True),              # the next line starts with : (no statement starts with one)
    ("class B\n: C", True),
    ("class B: C\n, P", True),           # with , (nor with one)
    ("func f() -> A\n<B>", True),         # a type's generic argument list on the next line
    ("func f() -> A<B\n>", True),         # its closing >
    ("func f() -> P\n& Q", True),         # a composition's &
    ("func f() -> some\nP", True),        # some or any ends the line: a type follows
    ("func f() -> any\nP", True),
    ("func f() -> A.\nB", True),          # a . ends the line: a member's name follows
    ("init() where K\n== Key", True),     # a binary operator (whitespace after it) starts the next line
    ("func f()\n!x", False),              # a prefix operator does not
    ("var x = y\nvar z", False),         # a name ends a line and a keyword starts the next
    ("f(x)\n(y)", False),                # a ( on the next line starts a statement of its own
])
def test_whether_a_line_break_continues_a_head(source, continues):
    reader = _reader(source)
    assert reader.continues(_index(reader, "\n")) is continues


@pytest.mark.parametrize("source, end, names", [
    ("<T, U: Equatable> (", 7, ["T", "U"]),
    ("<T: P<Int>> (", 7, ["T"]),                  # nested <> counted
    ("<let count: Int, T> (", 8, ["count", "T"]),  # a value generic: let is skipped, its name collected
    ("<T> -> (", 3, ["T"]),
    ("<F: (A) -> B> {", 9, ["F"]),                  # -> left alone inside a parenthesised type
    ("<T { }", -1, []),                             # a { before the list closes
    ("<T, func", -1, []),                           # a declaration keyword
    ("<T", -1, []),                                 # the end
])
def test_the_end_of_a_generic_parameter_list(source, end, names):
    reader = _reader(source)
    collected = []
    assert reader.generic_end(0, collected) == end
    assert collected == names
    assert reader.generic_end(0) == end


@pytest.mark.parametrize("source, start, after", [
    ("f\n(x: Int)", 1, 2),                # a parameter list on the line after a function's name
    ("f\n\n  <T>(x: T)", 1, 3),           # a generic parameter list
    ("f <T>(x: T)", 1, 1),                 # on the same line: nothing to step over
    ("f\n{ }", 1, 1),                     # a { is the body's (body_start reads it), not a list
    ("f\nx", 1, 1),                       # a name starts a statement
    ("f\n", 1, 1),                        # the end
])
def test_a_function_head_goes_on_over_a_line_break_before_its_parameter_lists(source, start, after):
    """Queue row SW-1: after a function's name (and after its generic parameter list) the grammar requires a
    parameter list, so a line break before a ( or a < goes on"""
    assert _reader(source).parameters_at(start) == after


@pytest.mark.parametrize("source, keyword, labels", [
    ("(a b: Int, _ c: (Int, Int), d: [String: Int])", "func", ["a", "_", "d"]),
    ("()", "func", []),
    ("(\n)", "init", []),
    ("(x: Int)", "subscript", ["_"]),             # a single name in a subscript has no label
    ("(for x: Int)", "subscript", ["for"]),
    ("(: Int, y: Int)", "func", ["_", "y"]),
])
def test_the_argument_labels_of_a_parameter_list(source, keyword, labels):
    assert _reader(source).labels(0, keyword) == labels


def test_the_label_of_one_parameter():
    assert _HeadReader.label_of([], "func") == "_"
    assert _HeadReader.label_of(["x"], "func") == "x" and _HeadReader.label_of(["x"], "subscript") == "_"
    assert _HeadReader.label_of(["at", "index"], "subscript") == "at"


# ---------- the readers of a function head and a type head (design commit 3) ----------

@pytest.mark.parametrize("source, keyword, named, generics", [
    ("func f(x: Int)", "func", ("f", "func", 1, 2), []),
    ("func `f`()", "func", ("f", "func", 1, 2), []),                      # a backticked name
    ("func\n  f()", "func", ("f", "func", 2, 3), []),                    # the line of the name
    ("func ==(a: A, b: A)", "func", ("==", "operator", 1, 2), []),        # an operator
    ("func +<T>(a: T)", "func", ("+", "operator", 1, 4), ["T"]),         # its < opens the generic parameters
    ("init(x: Int)", "init", ("init", "init", 1, 1), []),
    ("init?(x: Int)", "init", ("init", "init", 1, 2), []),
    ("init!()", "init", ("init", "init", 1, 2), []),
    ("init?<T>(x: T)", "init", ("init", "init", 1, 4), ["T"]),
    ("init<T>(x: T)", "init", ("init", "init", 1, 1), []),               # the generic list is read after the name
    ("deinit {", "deinit", ("deinit", "deinit", 1, 1), []),
    ("subscript(i: Int)", "subscript", ("subscript", "subscript", 1, 1), []),
    ("func", "func", None, []),                                          # nothing
    ("func (x)", "func", None, []),
    ("func = 1", "func", None, []),
    ("func +<T (", "func", None, []),                                    # a generic list that never closes
    ("init?<T (", "init", None, []),
])
def test_the_name_of_a_function_head(source, keyword, named, generics):
    collected = []
    assert _reader(source).function_name(0, keyword, collected) == named
    assert collected == generics


@pytest.mark.parametrize("source, start, body, stop", [
    ("func f() -> (A, B) { }", "->", "{", "{"),          # the { after a parenthesised result
    ("func f() -> [Int] { }", "->", "{", "{"),
    ("func f()\n  throws { }", ")", "{", "{"),          # a line break that continues
    ("func f()\nlet x", ")", None, "\n"),               # one that does not
    ("func f(); g()", ")", None, ";"),
    ("func f() ->\n#if X\n{ }", "->", None, "if\x00X"),  # a directive
    ("func f() -> g(", "->", None, "("),                 # a ( never closed
    ("func f() }", ")", None, "}"),
])
def test_the_body_of_a_function_head(source, start, body, stop):
    reader = _reader(source)
    found, k = reader.body_start(_index(reader, start) + 1)
    assert found == (-1 if body is None else _index(reader, body))
    assert reader.tokens[k].text == stop


def test_the_body_search_reaches_the_end():
    reader = _reader("func f() -> Int")
    assert reader.body_start(4) == (-1, reader.n)


@pytest.mark.parametrize("source, keyword, name, after", [
    ("extension A.B.C: P {", "extension", "A.B.C", ":"),     # an extension's dotted name
    ("struct A.B {", "struct", "A", "."),                    # only an extension reads the dots
    ("extension [Element] {", "extension", "Array", "{"),    # the sugared Array
    ("extension [Key: Value] {", "extension", "Dictionary", "{"),
    ("struct S<T> {", "struct", "S", "<"),
    ("class\n`C` {", "class", "C", "{"),
])
def test_the_name_of_a_type_head(source, keyword, name, after):
    reader = _reader(source)
    found, line, k = reader.type_name(0, keyword)
    assert found == name and reader.tokens[k].text == after
    assert line == (2 if "\n" in source else 1)


@pytest.mark.parametrize("source, keyword", [
    ("actor in", "actor"),           # a closure parameter named actor
    ("struct {", "struct"),
    ("struct [Element] {", "struct"),  # only an extension is named by the sugar
    ("extension [Element", "extension"),
])
def test_a_type_head_without_a_name(source, keyword):
    assert _reader(source).type_name(0, keyword) is None


@pytest.mark.parametrize("source, inherits, body, stop", [
    (": A.B, C<D, E>, F where T: G { }", ["A.B", "C", "F"], "{", "{"),  # dotted, generic arguments, a where clause
    (": A,\n  B { }", ["A", "B"], "{", "{"),                          # a line break that continues
    (": A\nfunc f()", ["A"], None, "\n"),                               # one that does not
    (": (A) -> B, C { }", ["B", "C"], "{", "{"),                        # a parenthesised part is skipped
    (": A; let x", ["A"], None, ";"),
    (": A\n#if X\n{ }", ["A"], None, "\n"),
    ("<T> { }", [], "{", "{"),                                           # no colon: no inherited name
])
def test_the_inheritance_of_a_type_head(source, inherits, body, stop):
    reader = _reader(source)
    found, at, k = reader.inheritance(0)
    assert found == inherits
    assert at == (-1 if body is None else _index(reader, body))
    assert reader.tokens[k].text == stop


def test_the_inheritance_reading_reaches_the_end():
    reader = _reader(": A, B")
    assert reader.inheritance(0) == (["A", "B"], -1, reader.n)


def test_a_dotted_name():
    reader = _reader("A.B.`C`.d e")
    assert reader.dotted_name(0) == ("A.B.C.d", 6)
    assert reader.dotted_name(7) == ("e", 7)
    assert _reader("A. B").dotted_name(0) == ("A.B", 2)
    assert _reader("A.").dotted_name(0) == ("A", 0)


def test_a_dotted_name_holds_at_most_64_parts():
    reader = _reader(".".join(f"N{part}" for part in range(65)))
    assert reader.dotted_name(0) == (".".join(f"N{part}" for part in range(64)), 126)


# ---------- the attributes and modifiers a statement starts with (design commit 4) ----------

@pytest.mark.parametrize("source, start, attributes, modifiers", [
    ("let x", "let", [], []),
    ("@objc(name) @MainActor\npublic func f()", "func", ["objc", "MainActor"], ["public"]),  # arguments, a line break
    ("public private(set) var x", "var", [], ["public", "private"]),        # private(set)
    ("nonisolated(unsafe) var x", "var", [], ["nonisolated"]),
    ("private(get) var x", "(", [], ["private"]),                          # only set, unsafe and safe are read
    ("class func f()", "func", [], ["class"]),                             # class before func is a modifier
    ("class final func f()", "func", [], ["class", "final"]),              # and before another modifier
    ("class C {}", "class", [], []),                                       # before a name it is the head
    ("final class C {}", "class", [], ["final"]),
    ("public", None, [], ["public"]),                                      # the end
])
def test_the_prefix_of_a_statement(source, start, attributes, modifiers):
    reader = _reader(source)
    j, found_attributes, found_modifiers = reader.prefix(0)
    assert j == (reader.n if start is None else _index(reader, start))
    assert (found_attributes, found_modifiers) == (attributes, modifiers)


def test_a_prefix_holds_at_most_64_attributes_and_64_modifiers():
    reader = _reader("@a " * 64 + "func f()")
    assert reader.prefix(0) == (64, ["a"] * 64, [])
    assert _reader("@a " * 65 + "func f()").prefix(0) is None
    reader = _reader("public " * 64 + "func f()")
    assert reader.prefix(0) == (64, [], ["public"] * 64)
    assert _reader("public " * 65 + "func f()").prefix(0) is None


def test_a_prefix_whose_attribute_arguments_never_close():
    assert _reader("@available(iOS 13, *\nfunc f()").prefix(0) is None
