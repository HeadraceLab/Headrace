"""A line break at every token boundary of a Swift declaration head (queue row SW-1): the class guard of the Swift
recognizer's heads. Whether a head goes on over a line break is the grammar's rule, not the reader's choice of the
breaks it has met: so every form of FORMS is broken at each of its token boundaries in turn (the boundaries are the
spaces of its text), in each container it may stand in, and the recognizer's reading of the file (swift_walk's
function and type records, core_shapes_swift's computed property) must be the form's own reading (what the form
declares). Where tree-sitter is installed, the grammar's reading of every broken file is held to the same reading,
so that the forms say what the grammar says; the breaks the grammar reads with an error are recorded in
swift_head_breaks_errors.json beside this file (left out in both environments) and written again by this module:

    python tests/conformance/swift_head_breaks.py

A break whose new line starts with <, > or & (a type's generic argument list or composition goes on) is tried a second
time with that token written against the next one (`>.C`, `&Q`, `<B`): with a space after it such a token is also a
binary operator, so only the written-against form holds the grammar's own rule for a type that goes on (the
independent look's M1 of 2026-12-06).

A new kind of head is a new row of FORMS: its every break is then compared at once (tests/test_swift_head_breaks.py)."""
import json
import sys
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

FILE = Path(__file__).with_name("swift_head_breaks_errors.json")
# The containers a head may stand in: (name, the text before it, the text after it)
CONTAINERS: Dict[str, Tuple[str, str]] = {"type": ("struct A {\n    ", "\n}\n"), "class": ("class A {\n    ", "\n}\n"),
                                          "file": ("", "\n"), "protocol": ("protocol P {\n    ", "\n}\n")}
BREAK = "\n        "
# A reading: (functions with a body, functions without one, types, whether a computed property is held: 1 or 0)
Reading = Tuple[int, int, int, int]
FUNCTION, REQUIREMENT, TYPE, COMPUTED = (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)
NOTHING = (0, 0, 0, 0)
# (the head with a space at each token boundary, the containers it is broken in, its reading)
FORMS: List[Tuple[str, Tuple[str, ...], Reading]] = [
    ("func f ( x : Int ) -> Int { x }", ("type", "file"), FUNCTION),
    ("func g < T > ( x : T ) throws -> T where T : P { x }", ("type", "file"), FUNCTION),
    ("func h ( ) async throws { }", ("type", "file"), FUNCTION),
    ("func e < T > ( x : T ) where T . E == Int , T : P { x }", ("type", "file"), FUNCTION),
    ("init ( ) where K == Key { }", ("type",), FUNCTION),
    ("@inlinable public func f ( ) { }", ("type", "file"), FUNCTION),
    # a return type over lines: a generic argument list, a member type, an opaque or existential type, a composition
    ("func f ( ) -> A < B , C > { x }", ("type", "file"), FUNCTION),
    ("func f ( ) -> A . B { x }", ("type", "file"), FUNCTION),
    ("func f ( ) -> A < B > . C { x }", ("type", "file"), FUNCTION),
    ("func f ( ) -> some View { x }", ("type", "file"), FUNCTION),
    ("func f ( ) -> any P & Q { x }", ("type", "file"), FUNCTION),
    ("mutating func m ( _ x : inout Int ) { }", ("type",), FUNCTION),
    ("static func + ( l : A , r : A ) -> A { l }", ("type",), FUNCTION),
    ("static func == < T > ( l : A , r : A ) -> Bool { true }", ("type",), FUNCTION),
    ("prefix static func - ( a : A ) -> A { a }", ("type",), FUNCTION),
    ("init ( x : Int ) { }", ("type",), FUNCTION),
    ("init? ( x : Int ) { nil }", ("type",), FUNCTION),
    ("init < T > ( x : T ) { }", ("type",), FUNCTION),
    ("convenience init ( ) { self.init ( x : 1 ) }", ("class",), FUNCTION),
    ("deinit { }", ("class",), FUNCTION),
    ("subscript ( i : Int ) -> Int { i }", ("type",), FUNCTION),
    ("subscript < T > ( i : T ) -> Int { 1 }", ("type",), FUNCTION),
    ("func f ( ) -> Int", ("protocol",), REQUIREMENT),
    ("static func + ( l : Self , r : Self ) -> Self", ("protocol",), REQUIREMENT),
    ("init ( x : Int )", ("protocol",), REQUIREMENT),
    ("var x : Int { 1 }", ("type", "file"), COMPUTED),
    ("static var x : Int { 1 }", ("type",), COMPUTED),
    ("var x : [ Int ] { [ ] }", ("type", "file"), COMPUTED),
    ("var x : Int { get }", ("type",), COMPUTED),
    ("var x : A < B > . C { y }", ("type", "file"), COMPUTED),
    ("var x : some P & Q { y }", ("type", "file"), COMPUTED),
    ("var x : Int { get }", ("protocol",), NOTHING),
    ("var x : Int = 0", ("type", "file"), NOTHING),
    ("class B : C { }", ("type", "file"), TYPE),
    ("struct B : P , Q { }", ("type", "file"), TYPE),
    ("enum E : Int { case a }", ("type", "file"), TYPE),
    # a type's body found after its head (an init is a function only in a type body)
    ("class B : C , P { init ( ) { } }", ("type", "file"), (1, 0, 1, 0)),
    ("class B : C < D > . E { init ( ) { } }", ("type", "file"), (1, 0, 1, 0)),
    ("extension B : P where T : Q { init ( ) { } }", ("file",), (1, 0, 1, 0)),
]


# The tokens that, at the start of a line, go on with a type (written against the next token they are no binary operator)
TYPE_GOES_ON = ("<", ">", "&")


def breaks() -> Iterator[Tuple[Tuple[str, str, str], str, Reading]]:
    """Every broken file: ((the container, the form, the boundary broken: its index, and "N joined" for the break whose
    leading <, > or & is written against the next token), its code, its reading)"""
    for form, containers, reading in FORMS:
        parts = form.split(" ")
        for container in containers:
            before, after = CONTAINERS[container]
            for index in range(1, len(parts)):
                code = before + " ".join(parts[:index]) + BREAK + " ".join(parts[index:]) + after
                yield (container, form, str(index)), code, reading
                if parts[index].startswith(TYPE_GOES_ON) and index + 1 < len(parts):
                    joined = " ".join([parts[index] + parts[index + 1]] + parts[index + 2:])
                    yield (container, form, f"{index} joined"), before + " ".join(parts[:index]) + BREAK + joined + \
                        after, reading


def _key(key: Tuple[str, str, str]) -> str:
    return f"{key[0]} | {key[1]} | {key[2]}"


def reader_reading(code: str, container: str) -> Reading:
    """The recognizer's reading of a broken file (the container's own type not counted)"""
    from headrace.core_shapes_swift import swift_shapes
    from headrace.source_masking import mask_source
    from headrace.swift_walk import _Walk, _tokens
    walk = _Walk(_tokens(mask_source(code, "swift")))
    walk.run()
    functions = [record for record in walk.records if record.kind == "func"]
    types = sum(1 for record in walk.records if record.kind == "type") - (container != "file")
    return (sum(1 for record in functions if record.fields["has_body"]),
            sum(1 for record in functions if not record.fields["has_body"]), types,
            int("computed property" in swift_shapes.__wrapped__(code)))


_FUNCTIONS = ("function_declaration", "init_declaration", "deinit_declaration", "subscript_declaration",
              "protocol_function_declaration")
_TYPES = ("class_declaration", "protocol_declaration")


def grammar_reading(code: str, parser, container: str) -> Optional[Reading]:
    """The grammar's reading of a broken file (the container's own type not counted), or None when tree-sitter
    reads it with an error"""
    tree = parser.parse(code.encode("utf-8"))
    if tree.root_node.has_error:
        return None
    from conformance.shape_pairs import _swift_computed, walk
    body = bare = types = computed = 0
    for node, ancestors in walk(tree.root_node):
        if node.type in _FUNCTIONS:
            if any(child.type in ("function_body", "computed_property") for child in node.children):
                body += 1
            else:
                bare += 1
        elif node.type in _TYPES:
            types += 1
        computed = computed or int(_swift_computed(node, ancestors))
    return body, bare, types - (container != "file"), computed


def parser():
    from headrace import tree_sitter_parser
    return tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers["swift"]


def recorded_errors() -> List[str]:
    return json.loads(FILE.read_text(encoding="utf-8"))["read with an error"] if FILE.exists() else []


def live_errors() -> List[str]:
    found = parser()
    return [_key(key) for key, code, _ in breaks() if grammar_reading(code, found, key[0]) is None]


def write() -> int:
    errors = live_errors()
    FILE.write_text(json.dumps({"why": "written by tests/conformance/swift_head_breaks.py: the breaks tree-sitter "
                                       "reads with an error, left out of tests/test_swift_head_breaks.py",
                                "breaks": sum(1 for _ in breaks()), "read with an error": errors}, indent=1) + "\n",
                    encoding="utf-8")
    print(f"{sum(1 for _ in breaks())} breaks, {len(errors)} read with an error")
    return 0


if __name__ == "__main__":
    sys.path[:0] = [str(Path(__file__).resolve().parents[2] / "src"), str(Path(__file__).resolve().parents[1])]
    sys.exit(write())
