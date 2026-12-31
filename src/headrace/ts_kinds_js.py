"""
Tree-sitter kinds of JavaScript and TypeScript - the twelve kinds of function that function length does not measure,
read from the syntax tree of the parse that measures a .js, .jsx, .mjs, .cjs, .ts, .mts, .cts or .tsx file (the stream
js-kinds; queue row AZ14-1, the designer's answer 1 of 2026-12-04: with the tree-sitter extra they are exact)

A kind is an outermost function of the file (no function holds it: what a function holds counts toward it) that the
tree records no length for. A function declaration, a named function expression and a function assigned to a const,
let or var get their length where the rules declare them (ts_visit, ts_extract), and a method of a class is the class
method note's (ts_class_walk): none of them is a kind. Every other outermost function is named by where it stands
(KINDS_BY_PLACE): a method of an object literal, a class's static block, a function that is a class field's value,
one called where it stands (through parentheses, or by .call or .apply), one that is an object property's value, the
value of export default (or of TypeScript's export =), one assigned to module.exports or to another member (through a
chain of assignments), one passed to a call or to new outside every class body. A function anywhere else (in an array,
a condition, a JSX attribute, a plain variable's assignment) is named by no row of the twelve.

The forms of valid JavaScript the grammars read wrongly while they mark no error are the rows of JS_MISREADINGS: the
reader names no kind in such a file (the caller's UNREAD_TREE, of which the file's note speaks), as in a tree with an
error.
"""
import re
from typing import Callable, List, NamedTuple, Optional, Tuple

from .ts_visit import holds_unread_error

# The node types of a function: what one holds counts toward it
_FUNCTIONS = frozenset({"arrow_function", "function_expression", "function", "generator_function",
                        "function_declaration", "generator_function_declaration", "method_definition",
                        "class_static_block"})
_EXPRESSIONS = frozenset({"function_expression", "function", "generator_function"})
_DECLARATIONS = frozenset({"function_declaration", "generator_function_declaration"})
_FIELDS = frozenset({"field_definition", "public_field_definition"})
_MEMBERS = frozenset({"member_expression", "subscript_expression"})
_CALLS = frozenset({"call_expression", "new_expression"})
# The children ts_extract reads the name of a function expression from (a named one gets a length)
_NAME_TYPES = frozenset({"identifier", "name", "field_identifier"})
# The expressions the grammars continue a statement into when the next line starts with ( [ or a template
_CONTINUED = frozenset({"call_expression", "member_expression", "subscript_expression"})

# The kinds, as the rows of language_checks.UNMEASURED_SHAPES name them for JavaScript and TypeScript
OBJECT_METHOD, ARROW_FIELD, FUNCTION_FIELD = ("object literal method", "arrow function in a class field",
                                              "function expression in a class field")
STATIC_BLOCK, CALLBACK, MEMBER = "class static block", "callback at module level", "anonymous function assigned to a member"
ARROW_EXPORTS, FUNCTION_EXPORTS = ("arrow function assigned to module.exports",
                                   "anonymous function assigned to module.exports")
DEFAULT_ARROW, DEFAULT_FUNCTION = "export default arrow", "export default anonymous function"
PROPERTY, IIFE = "function in an object property", "immediately invoked function"
KINDS_BY_PLACE = (OBJECT_METHOD, ARROW_FIELD, FUNCTION_FIELD, STATIC_BLOCK, CALLBACK, MEMBER, ARROW_EXPORTS,
                  FUNCTION_EXPORTS, DEFAULT_ARROW, DEFAULT_FUNCTION, PROPERTY, IIFE)

Chain = Optional[Tuple[object, "Chain"]]  # the ancestors of a node, nearest first: (parent, (grandparent, ...))


# What leaves a function where it stands: parentheses, and TypeScript's type wrappers (as, satisfies, !, <T>), whose
# type is no value
_WRAPPERS = frozenset({"parenthesized_expression", "as_expression", "satisfies_expression", "non_null_expression",
                       "type_assertion"})


def _unwrapped(node, chain: Chain):
    """The node a function stands for (itself, or the parentheses and type wrappers around it) and the chain above
    that"""
    while chain and chain[0].type in _WRAPPERS:
        node, chain = chain[0], chain[1]
    return node, chain


def _named(node) -> bool:
    return any(child.type in _NAME_TYPES for child in node.children)


def _tokens(node) -> set:
    return {child.type for child in node.children if not child.is_named}


def _module_exports(node) -> bool:
    if node is None or node.type != "member_expression":
        return False
    owner, name = node.child_by_field_name("object"), node.child_by_field_name("property")
    return owner is not None and name is not None and owner.type == "identifier" and owner.text == b"module" \
        and name.text == b"exports"


# A logical assignment (||=, &&=, ??=) assigns its value as = does, when its condition holds; += and the others do not
# assign a function
_LOGICAL_ASSIGNMENTS = frozenset({b"||=", b"&&=", b"??="})


def _assigns(node) -> bool:
    if node.type == "assignment_expression":
        return True
    operator = node.child_by_field_name("operator") if node.type == "augmented_assignment_expression" else None
    return operator is not None and operator.text in _LOGICAL_ASSIGNMENTS


def _assigned(node, chain: Chain, arrow: bool) -> Optional[str]:
    """A function that is the value of an assignment (=, ||=, &&=, ??=), through a chain of them (exports =
    module.exports = ...)"""
    lefts = []
    while chain and _assigns(chain[0]) and chain[0].child_by_field_name("right") == node:
        lefts.append(chain[0].child_by_field_name("left"))
        node, chain = _unwrapped(chain[0], chain[1])
    if any(_module_exports(left) for left in lefts):
        return ARROW_EXPORTS if arrow else FUNCTION_EXPORTS
    return MEMBER if any(left is not None and left.type in _MEMBERS for left in lefts) else None


def _exported(parent, arrow: bool) -> Optional[str]:
    tokens = _tokens(parent)
    if "default" in tokens:
        return DEFAULT_ARROW if arrow else DEFAULT_FUNCTION
    if "=" in tokens:  # TypeScript's export =, its module.exports
        return ARROW_EXPORTS if arrow else FUNCTION_EXPORTS
    return None


def _called(node, parent, chain: Chain) -> bool:
    """A function called where it stands: the callee of a call, or the object of .call or .apply called"""
    if parent.type == "call_expression":
        return parent.child_by_field_name("function") == node
    if parent.type != "member_expression" or parent.child_by_field_name("object") != node or not chain:
        return False
    name = parent.child_by_field_name("property")
    return name is not None and name.text in (b"call", b"apply") and chain[0].type == "call_expression" \
        and chain[0].child_by_field_name("function") == parent


def _outside_class_bodies(node, chain: Chain) -> Optional[str]:
    """Where a function stands that no nearer place names: the type of the class field whose value holds it (the nearest),
    None inside a class body elsewhere, CALLBACK outside every class body (a callback where its parent is a call's or a
    new's arguments)"""
    below, link = node, chain
    while link:
        ancestor = link[0]
        if ancestor.type in _FIELDS and ancestor.child_by_field_name("value") == below:
            return ancestor.type
        if ancestor.type == "class_body":
            return None
        below, link = ancestor, link[1]
    return CALLBACK


def kind_of(node, chain: Chain) -> Optional[str]:
    """The kind of an outermost function (chain: its ancestors, nearest first), None for a function the tree measures,
    a class's method, or a function in a place no kind names"""
    kind = node.type
    parent = chain[0] if chain else None
    if kind == "class_static_block":
        return STATIC_BLOCK
    if kind == "method_definition":
        return OBJECT_METHOD if parent is not None and parent.type == "object" else None
    if kind in _DECLARATIONS or (kind in _EXPRESSIONS and _named(node)):
        return None  # a function the tree records: measured where the rules declare it
    arrow = kind == "arrow_function"
    node, chain = _unwrapped(node, chain)
    if not chain:
        return None
    parent = chain[0]
    if _called(node, parent, chain[1]):
        return IIFE
    if parent.type == "pair" and parent.child_by_field_name("value") == node:
        return PROPERTY
    if parent.type == "export_statement":
        return _exported(parent, arrow)
    if _assigns(parent):
        return _assigned(node, chain, arrow)
    placed = _outside_class_bodies(node, chain)
    if placed in _FIELDS:
        return ARROW_FIELD if arrow else FUNCTION_FIELD
    if placed == CALLBACK and parent.type == "arguments" and chain[1] and chain[1][0].type in _CALLS:
        return CALLBACK
    return None


# ---------- the forms the grammars read wrongly without an error ----------

def _arrow_continued(node) -> bool:
    """A call, member or index whose first child is an arrow function with a block body: JavaScript ends the arrow
    function there (no call or index of it is valid), the grammars continue it into the next line"""
    first = node.children[0] if node.type in _CONTINUED and node.children else None
    body = first.child_by_field_name("body") if first is not None and first.type == "arrow_function" else None
    return body is not None and body.type == "statement_block"


def _default_declaration_continued(node) -> bool:
    """A default export whose value starts with a function or class declaration but is a call, member or index of
    it: JavaScript ends the declaration at its }, the grammars continue it into the next line"""
    if node.type != "export_statement" or "default" not in _tokens(node):
        return False
    value = next((child for child in node.named_children if child.type not in ("decorator", "comment")), None)
    if value is None or value.type not in _CONTINUED:
        return False
    while value.type in _CONTINUED and value.children:
        value = value.children[0]
    return value.type in _EXPRESSIONS or value.type == "class"


class JsMisreading(NamedTuple):
    """A form of valid JavaScript that tree-sitter-javascript and tree-sitter-typescript read wrongly while they mark no
    error: what the grammar gives, what the reader does about it (applies: whether a node is the misread node), its
    samples and, for each, the kinds the grammar's reading alone would name (tests/test_ts_kinds_js.py runs both;
    docs/GUIDE.md names every row)"""
    form: str
    grammar: str
    reader: str
    applies: Callable
    samples: Tuple[str, ...]
    grammar_names: Tuple[Tuple[str, ...], ...]


JS_MISREADINGS: Tuple[JsMisreading, ...] = (
    JsMisreading("an arrow function with a block body followed by a line that starts with `(`, `[` or a template",
                 "a call or an index of the arrow function", "the file names no kind and says so", _arrow_continued,
                 ("const f = () => {\n  return 1;\n}\n(function () {})();\n",), ((CALLBACK, IIFE),)),
    JsMisreading("a default export of a function or class declaration followed by a line that starts with `(`, `[` "
                 "or a template", "a call or an index of the function or class", "the file names no kind and says so",
                 _default_declaration_continued,
                 ("export default function () {}\n(function () {})();\n",
                  "export default class {}\n[1, 2].forEach((x) => x);\n"), ((CALLBACK, IIFE), (CALLBACK,))),
)


def js_kinds(root, misreadings: Tuple[JsMisreading, ...]) -> Optional[List[str]]:
    """The kinds the tree holds outside every function the tree measures, sorted; None where the reader cannot trust
    the tree: an error in it that no reader reads as a form (ts_visit.holds_unread_error), or a form of misreadings"""
    if holds_unread_error(root):
        return None
    found = set()
    pending: List[Tuple[object, Chain]] = [(root, None)]
    while pending:  # the ancestors are carried down: node.parent is looked up from the root (class-walk, fact 5)
        node, chain = pending.pop()
        if any(row.applies(node) for row in misreadings):
            return None
        if node.type == "ambient_declaration":
            continue  # TypeScript's declare: no code of it runs (as the class walk's ambient classes, rule T2)
        if node.type in _FUNCTIONS:
            kind = kind_of(node, chain)
            if kind is not None:
                found.add(kind)
            continue
        link = (node, chain)
        pending.extend((child, link) for child in reversed(node.named_children))
    return sorted(found)


# A test on a file's text without which none of the twelve can occur (a superset): an arrow, the word function or
# class (a static block, a class field), or a ) followed somewhere by a { (an object literal's method)
_WORDS = re.compile(r"=>|\b(?:function|class)\b")


def may_hold(text: str) -> bool:
    if _WORDS.search(text):
        return True
    paren = text.find(")")
    return paren >= 0 and text.rfind("{") > paren
