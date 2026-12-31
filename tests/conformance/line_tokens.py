"""The token classes at a line break inside a Swift property's head (queue row SR-1, round 3; the lead's ruling on H3):
whether the head goes on over a line break depends on the class of the last token before it and the class of the first
token after it, so the generated pairs of tests/conformance/shape_pairs.py cross a sample of every class that can end
a head's line (SWIFT_ENDS) with a sample of every class that can start the next line (SWIFT_STARTS), in a struct and a
protocol.

Every anonymous token kind of tree-sitter's swift grammar (Language.node_kind_for_id, the kinds that are not named and
are visible) has its role at a line break (swift_role); tests/test_shape_pairs.py fails on a token kind of the grammar
without a role."""
from typing import Dict, Iterator, List, Tuple

_WORD = "a word: the end of a name (after . any word is one) and the start of a member named by it"

# ---------- Swift: the line break inside a property's head (var x: <type> ... {) ----------

# The last token of the line, by class: (class, the head's text after "var x")
SWIFT_ENDS: List[Tuple[str, str]] = [
    ("type name", ": Int"), ("optional", ": Int?"), ("implicitly unwrapped", ": Int!"), ("array type", ": [Int]"),
    ("tuple type", ": (Int, Int)"), ("generic type", ": A<B>"), ("dotted type", ": A.B"), ("some", ": some"),
    ("any", ": any"), ("some type", ": some View"), ("function type", ": (Int) -> Int"), ("metatype", ": A.Type"),
    ("open: :", ":"), ("open: <", ": A<"), ("open: ,", ": A<B,"), ("open: &", ": A &"), ("open: ->", ": (Int) ->"),
    ("open: .", ": A."), ("open: = (a value)", " ="), ("attribute type", ": @Sendable () -> Int"),
]
# The first token of the next line: (class, the line's text, whether the line holds the property's body)
SWIFT_STARTS: List[Tuple[str, str, bool]] = [
    ("brace", "{ 1 }", True), ("brace alone", "{\n        1\n    }", True), ("arrow", "-> Int { 1 }", True),
    ("where", "where T: P { 1 }", True), ("throws", "throws { 1 }", True), ("async", "async { 1 }", True),
    ("dot", ".B { 1 }", True), ("ampersand", "& B { 1 }", True), ("closing angle", "> { 1 }", True),
    ("type name", "Int { 1 }", True), ("question mark", "? { 1 }", True), ("bracket", "[Int] { 1 }", True),
    ("parenthesis", "(Int) { 1 }", True), ("another property", "var y: Int", False),
    ("a function", "func f() {}", False), ("an initializer", "init() {}", False), ("an attribute", "@State var y = 1", False),
    ("a directive", "#if X\n    #endif", False), ("a let", "let y = 1", False), ("a value", "1", False),
    ("a closure", "{ 1 }()", False),
]
SWIFT_CONTAINERS = [("struct", "struct A {\n    ", "\n}"), ("protocol", "protocol P {\n    ", "\n}")]


def swift_boundary_pairs() -> Iterator[Tuple[Tuple[str, ...], str]]:
    """Every container x end class x start class of a Swift property head broken over two lines"""
    for container, before, after in SWIFT_CONTAINERS:
        for end, head in SWIFT_ENDS:
            for start, line, _ in SWIFT_STARTS:
                yield ("boundary", container, end, start), f"{before}var x{head}\n        {line}{after}\n"


_SWIFT_PUNCTUATION: Dict[str, str] = {
    **{op: "an operator: a head goes on after it where the recognizer's rule or a type's says so" for op in
       ("!", "!=", "!==", "%", "&", "&&", "*", "+", "-", "->", ".", "...", "..<", "/", "<", "<<", "<=", "=", "==", "===",
        ">", ">=", ">>", "?", "??", "^", "|", "||", "~", ":", ",", "++", "--", "as!", "as?")},
    **{op: "an assignment operator: inside a value, after the head" for op in ("%=", "*=", "+=", "-=", "/=")},
    "(": "an opening bracket", ")": "a closing bracket: ends a tuple or function type", "[": "an opening bracket",
    "]": "a closing bracket: ends an array or dictionary type", "{": "the body's brace", "}": "the end of a body",
    ";": "the separator", "@": "an attribute", "#": "a directive or a raw string", "#if": "a directive",
    "#else": "a directive", "#elseif": "a directive", "#endif": "a directive", "\"": "a string",
    '"""': "a multi-line string", "\\": "a key path", "\\(": "a string's interpolation", "^{": "a regex literal",
    "@autoclosure": "an attribute of a parameter's type", "@escaping": "an attribute of a parameter's type",
    "getter:": "an attribute's argument", "setter:": "an attribute's argument",
    "unowned(safe)": "a modifier", "unowned(unsafe)": "a modifier",
}


def swift_role(token: str) -> str:
    if token.replace(" ", "").replace("_", "").isalpha():
        return _WORD
    return _SWIFT_PUNCTUATION.get(token, "")


def swift_grammar_tokens() -> List[str]:
    import tree_sitter
    import tree_sitter_swift as module
    language = tree_sitter.Language(module.language())
    return sorted({language.node_kind_for_id(i) for i in range(language.node_kind_count)
                   if not language.node_kind_is_named(i) and language.node_kind_is_visible(i)})
